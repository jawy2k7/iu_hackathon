"""Bộ đo chuẩn: 60 đơn đại diện (24 train, 16 val, 20 holdout), mỗi đơn một sơ đồ NHIỀU SIZE, đo đủ 3 chế độ xoay.

Lõi xếp là `nest so-do` của nhánh `ke-hoach-cat` (có chế độ "mỗi bộ một chiều" thật), kết quả nào cũng qua `src.so_do.kiem_tra`.

Chuẩn bị:  git worktree add ../khc origin/ke-hoach-cat && sh ../khc/solver_cpp/build.sh
Chạy (trong giac_so_do/):
    python -m benchmarks.train_v1.do_chuan DU_LIEU --repo-khc ../../khc --ra sodo.csv --giay 60 --tap train,val
    python -m benchmarks.train_v1.do_chuan DU_LIEU --repo-khc ../../khc --ra nhan.csv --giay 5 --moi-don 240 --tap train,val   # nhãn nhanh
Chạy lại thì bỏ qua các dòng đã có.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from benchmarks.train_v1.sinh_train import _hop, dien_tich_bo, rap_cat  # noqa: E402

HUONG = {"all_one_way": "mot_chieu", "per_set_one_way": "moi_bo", "free": "tu_do"}
SO_DON = {"train": 24, "val": 16, "holdout": 20}
COT = ["id", "split", "nhom", "che_do", "giay", "so_bo", "ti_le", "W", "dai_mm", "do_phu", "trang_thai"]


def nhom(don: dict[str, Any]) -> str:
    """Nhóm để lấy mẫu đều: họ sản phẩm, hoặc loại đơn bổ sung."""
    return don["meta"].get("bo_sung") or don["family"]


def dung_duoc(don: dict[str, Any]) -> bool:
    """Đơn đo được ở cả ba chế độ: giải được và mọi mảnh lọt khổ vải khi không xoay."""
    W = don["fabric"]["width_W_mm"]
    return not don["meta"].get("du_kien_khong_giai_duoc") and all(_hop(p)[1] <= W - 2 for s in don["sizes"] for p in rap_cat(don, s))


def chon_don(thu_muc: Path) -> list[dict[str, Any]]:
    """60 đơn cố định: trong mỗi tập, lần lượt mỗi nhóm một đơn theo thứ tự id cho đến khi đủ số."""
    theo: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for f in sorted((thu_muc / "orders").glob("*.json")):
        don = json.loads(f.read_text(encoding="utf-8"))
        if dung_duoc(don):
            theo[don["split"]][nhom(don)].append(don)
    ra = []
    for tap, can in SO_DON.items():
        luot = [ds[i] for i in range(can) for _, ds in sorted(theo[tap].items()) if i < len(ds)]
        ra += luot[:can]
    return ra


def ti_le_so_do(don: dict[str, Any], dai_muc_tieu: float = 5000.0, toi_da: int = 12) -> dict[str, int]:
    """Số bộ từng size của sơ đồ đo: theo tỷ trọng đơn hàng (Sainte-Laguë), dài khoảng 5 m, không quá maxN và maxL."""
    c, W = don["constraints"], don["fabric"]["width_W_mm"]
    dt = {s["name"]: dien_tich_bo(rap_cat(don, s)) for s in don["sizes"]}
    can = {s["name"]: s["demand"] for s in don["sizes"]}
    dai = min(dai_muc_tieu, c["max_length_mm"] - c["end_loss_mm"])
    ra = dict.fromkeys(can, 0)
    while sum(ra.values()) < min(toi_da, c["max_sets_per_marker"] or toi_da):
        con = [t for t in can if ra[t] < can[t]]
        if not con:
            break
        t = max(con, key=lambda t: can[t] / (2 * ra[t] + 1))
        if sum(ra.values()) and sum(n * dt[k] for k, n in ra.items()) + dt[t] > 0.8 * W * dai:
            break
        ra[t] += 1
    return {t: n for t, n in ra.items() if n}


def mot_so_do(v: tuple[str, str, str, float]) -> dict[str, Any]:
    """Xếp một sơ đồ ở một chế độ; lỗi thì ghi vào `trang_thai` thay vì dừng cả lượt đo."""
    file, repo, che_do, giay = v
    if repo not in sys.path:
        sys.path.insert(0, repo)
    from src.so_do import giai
    don = json.loads(Path(file).read_text(encoding="utf-8"))
    tl = ti_le_so_do(don)
    de = {"W": don["fabric"]["width_W_mm"], "huong": HUONG[che_do],
          "sizes": [{"size": s["name"], "sets": tl[s["name"]], "pieces": rap_cat(don, s)} for s in don["sizes"] if s["name"] in tl]}
    dong = {"id": don["id"], "split": don["split"], "nhom": nhom(don), "che_do": che_do, "giay": giay, "so_bo": sum(tl.values()),
            "ti_le": "+".join(f"{n}x{t}" for t, n in tl.items()), "W": de["W"]}
    try:
        kq = giai(de, giay, 1, 1, nest=str(Path(repo) / "solver_cpp" / "bin" / "nest"))
        return {**dong, "dai_mm": round(kq["length"], 2), "do_phu": round(kq["density"], 4), "trang_thai": "ok"}
    except Exception as e:  # một đơn hỏng không được làm mất kết quả các đơn khác
        return {**dong, "dai_mm": "", "do_phu": "", "trang_thai": str(e)[:150].replace("\n", " ")}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--repo-khc", type=Path, required=True)
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--giay", type=float, default=60.0)
    ap.add_argument("--tap", default="train,val")
    ap.add_argument("--moi-don", type=int, default=0, help="thay vì bộ 60 đơn: lấy chừng này đơn đầu tiên đo được")
    ap.add_argument("--song-song", type=int, default=4)
    a = ap.parse_args()
    tap = a.tap.split(",")
    if a.moi_don:
        ds = (json.loads(f.read_text(encoding="utf-8")) for f in sorted((a.thu_muc / "orders").glob("*.json")))
        dons = [d for d in ds if d["split"] in tap and dung_duoc(d)][:a.moi_don]
    else:
        dons = [d for d in chon_don(a.thu_muc) if d["split"] in tap]
    xong = {(r["id"], r["che_do"]) for r in csv.DictReader(a.ra.open(encoding="utf-8"))} if a.ra.exists() else set()
    viec = [(str(a.thu_muc / "orders" / f"{d['id']}.json"), str(a.repo_khc.resolve()), c, a.giay) for d in dons for c in HUONG
            if (d["id"], c) not in xong]
    moi = not a.ra.exists()
    with a.ra.open("a", newline="", encoding="utf-8") as fh, ProcessPoolExecutor(a.song_song) as ex:
        w = csv.DictWriter(fh, fieldnames=COT)
        if moi:
            w.writeheader()
        for t in as_completed([ex.submit(mot_so_do, v) for v in viec]):
            w.writerow(t.result())
            fh.flush()
    print(f"Đã đo {len(viec)} sơ đồ, ghi vào {a.ra}")


if __name__ == "__main__":
    main()
