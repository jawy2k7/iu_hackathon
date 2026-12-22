"""So riêng hai LÕI XẾP trên cùng một sơ đồ: cùng tỷ lệ size, cùng khổ vải, cùng số giây, 1 luồng.

`giac`: `giac_co_quy_tac` + `nest` của nhánh giac-so-do. `khc`: `nest so-do` của nhánh ke-hoach-cat.
Chiều dài của cả hai đều được đo lại từ đỉnh thật và qua bộ kiểm của chính bản đó.

    .venv/bin/python -m benchmarks.train_v1.so_loi DU_LIEU --repo-khc ../../khc --ra so_loi.csv --giay 20 --manh 0/20
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from benchmarks.train_v1.do_chuan import nhom, ti_le_so_do  # noqa: E402
from benchmarks.train_v1.so_hai_nhanh import bai_chung, moi_don  # noqa: E402

COT = ["id", "split", "nhom", "che_do", "so_bo", "loi", "giay_that", "dai_mm", "do_phu", "trang_thai"]


def con(viec: dict[str, Any], loi: str, repo: Path, giay: float) -> dict[str, Any]:
    """Xếp một sơ đồ bằng một lõi (chạy trong tiến trình con)."""
    bai, tl = viec["bai"], viec["ti_le"]
    if loi == "khc":
        sys.path.insert(0, str(repo))
        from src.so_do import giai
        kq = giai({"W": bai["W"], "huong": bai["huong"], "sizes": [{"size": s["size"], "sets": tl[s["size"]], "pieces": s["pieces"]}
                                                                    for s in bai["sizes"] if s["size"] in tl]},
                  giay, 1, 1, nest=str(repo / "solver_cpp" / "bin" / "nest"))
        return {"dai_mm": kq["length"], "do_phu": kq["density"], "trang_thai": "ok"}
    from giac.cau_hinh import CauHinh
    from giac.doc_rap import ChiTiet
    from giac.kiem_tra import kiem_so_do
    from giac.quy_tac import giac_co_quy_tac
    rap = {s["size"]: [ChiTiet(p["id"], s["size"], tuple(map(tuple, p["vertices"])), p["quantity"]) for p in s["pieces"]] for s in bai["sizes"]}
    cfg = CauHinh(don_hang={s["size"]: s["sl"] for s in bai["sizes"]}, kho_vai=bai["W"], dai_toi_da=60_000.0, luong=1, giay_moi_so_do=giay,
                  che_do_canh_soi="mot_chieu" if bai["huong"] == "mot_chieu" else "cung_chieu_ao")
    sd = giac_co_quy_tac(rap, tuple(tl.get(s, 0) for s in cfg.sizes), cfg)
    sai = kiem_so_do(rap, sd, cfg)
    return {"trang_thai": "sai: " + sai[0][:120]} if sai else {"dai_mm": sd.dai, "do_phu": sd.hieu_suat, "trang_thai": "ok"}


def mot(don: dict[str, Any], loi: str, repo: Path, giay: float) -> dict[str, Any]:
    """Gọi `con` trong tiến trình riêng, vì hai nhánh cùng có gói tên `src`."""
    bai, tl = bai_chung(don), ti_le_so_do(don)
    dong = {"id": don["id"], "split": don["split"], "nhom": nhom(don), "che_do": bai["huong"], "so_bo": sum(tl.values()), "loi": loi}
    t0 = time.monotonic()
    try:
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--con", loi, "--repo-khc", str(repo), "--giay", str(giay)],
                           input=json.dumps({"bai": bai, "ti_le": tl}), capture_output=True, text=True, timeout=giay * 3 + 120)
        kq = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {"trang_thai": "lỗi: " + r.stderr.strip()[-150:].replace("\n", " ")}
    except subprocess.TimeoutExpired:
        kq = {"trang_thai": "quá giờ"}
    return {**dong, "giay_that": round(time.monotonic() - t0, 1), **kq}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path, nargs="?")
    ap.add_argument("--repo-khc", type=Path, required=True)
    ap.add_argument("--ra", type=Path)
    ap.add_argument("--giay", type=float, default=20.0)
    ap.add_argument("--manh", default="0/1")
    ap.add_argument("--song-song", type=int, default=4)
    ap.add_argument("--con", help=argparse.SUPPRESS)
    a = ap.parse_args()
    repo = a.repo_khc.resolve()
    if a.con:
        print(json.dumps(con(json.load(sys.stdin), a.con, repo, a.giay), ensure_ascii=False))
        return
    i, n = map(int, a.manh.split("/"))
    viec = [(d, loi) for d in moi_don(a.thu_muc)[i::n] for loi in ("giac", "khc")]
    with a.ra.open("w", newline="", encoding="utf-8") as fh, ThreadPoolExecutor(a.song_song) as ex:
        w = csv.DictWriter(fh, fieldnames=COT)
        w.writeheader()
        for t in as_completed([ex.submit(mot, d, loi, repo, a.giay) for d, loi in viec]):
            w.writerow(t.result())
            fh.flush()
    print(f"Đã xếp {len(viec)} sơ đồ, ghi vào {a.ra}")


if __name__ == "__main__":
    main()
