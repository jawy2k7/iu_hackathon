"""So hai công cụ lập kế hoạch cắt trên cùng đơn, cùng ràng buộc: `giac` (nhánh giac-so-do) và `ke_hoach` (nhánh ke-hoach-cat).

Cả hai nhận rập đã bù co, cùng khổ vải, maxL, maxN, số lớp, hao đầu bàn, số lần cắt tối đa, không cắt dư, cùng số luồng.
Thước đo chung: chi phí quy ra mét vải = tổng vải + 8,333 m cho mỗi lần cắt (500.000 đ / 60.000 đ mỗi mét, mặc định của `giac`).
Tên công cụ có đuôi `@1m` là cùng cấu hình nhưng quy đổi 1 m cho mỗi lần cắt (mặc định của `ke_hoach`).
`giac` không có chế độ xoay tự do nên đơn `free` được so ở chế độ mỗi bộ một chiều.

`ghep` = bộ lập kế hoạch của `giac` + lõi xếp `nest so-do` của `ke-hoach-cat`, để biết phần nào của mỗi bản đang tạo ra khác biệt.

Chạy (trong giac_so_do/, dùng .venv có ortools):
    .venv/bin/python -m benchmarks.train_v1.so_hai_nhanh DU_LIEU --repo-khc ../../khc --ra kehoach.csv --tap train --cau-hinh khc,giac_doc
    ... --tat-ca --manh 0/20    # mọi đơn đo được, phần 0 trong 20 phần
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from benchmarks.train_v1.do_chuan import chon_don, dung_duoc, nhom  # noqa: E402
from benchmarks.train_v1.sinh_train import dien_tich_bo, rap_cat  # noqa: E402

M_MOI_LAN_CAT = 500_000 / 60_000
TOI_DA_GIAY = 600  # quá giờ này thì coi như công cụ không trả lời
CAU_HINH_GIAC: dict[str, dict[str, Any]] = {
    # theo ví dụ trong README của giac: hai pha, ước tính thông minh
    "giac_doc": {"giay_moi_so_do": 2.0, "giay_nhanh": 1.0, "dung_uoc_tinh_thong_minh": True, "song_song_so_do": 2},
    "giac_ky": {"giay_moi_so_do": 8.0, "giay_nhanh": 2.0, "dung_uoc_tinh_thong_minh": True, "song_song_so_do": 2},
    "giac_nhieu": {"giay_moi_so_do": 6.0, "giay_nhanh": 1.0, "dung_uoc_tinh_thong_minh": False, "song_song_so_do": 2},
    "giac_dai": {"giay_moi_so_do": 24.0, "giay_nhanh": 6.0, "dung_uoc_tinh_thong_minh": True, "song_song_so_do": 2},
    # đơn cỡ xưởng cho tới 60 bộ mỗi sơ đồ: giới hạn 12 bộ và cho bộ chọn nhiều giờ hơn thì `giac` đỡ báo hết giờ
    "giac_12": {"giay_moi_so_do": 8.0, "giay_nhanh": 2.0, "dung_uoc_tinh_thong_minh": True, "song_song_so_do": 2, "giay_chon": 40.0, "bo_toi_da": 12},
    "ghep": {"giay_moi_so_do": 8.0, "giay_nhanh": 2.0, "dung_uoc_tinh_thong_minh": True, "song_song_so_do": 2, "bien_khe": 1.0},
}
GIAY_KHC = {"khc_dai": 240, "khc_5p": 300}  # các cấu hình khác theo --giay
COT = ["id", "split", "nhom", "che_do", "cong_cu", "giay_that", "tong_vai_m", "so_lan_cat", "chi_phi_m", "do_phu", "trang_thai", "ghi_chu"]


def quy_doi(cong_cu: str) -> float:
    """Số mét vải tính cho một lần cắt."""
    return 1.0 if cong_cu.endswith("@1m") else M_MOI_LAN_CAT


def bai_chung(don: dict[str, Any]) -> dict[str, Any]:
    """Đơn ở dạng trung gian, giống hệt nhau cho cả hai công cụ. Đơn cỡ xưởng đã được đổi sẵn khi đọc."""
    if "bai" in don:
        return don["bai"]
    c = don["constraints"]
    sizes = [{"size": s["name"], "sl": s["demand"], "pieces": _bo_tron(rap_cat(don, s))} for s in don["sizes"]]
    W, D = don["fabric"]["width_W_mm"], c["max_length_mm"] - c["end_loss_mm"]
    dt = sum(s["sl"] * dien_tich_bo(s["pieces"]) for s in sizes)
    max_n = c["max_sets_per_marker"] or 12
    it_nhat = max(math.ceil(dt / (W * D * 0.75 * c["max_layers"])), math.ceil(sum(s["sl"] for s in sizes) / (max_n * c["max_layers"])))
    return {"W": W, "maxL": c["max_length_mm"], "dau_ban": c["end_loss_mm"], "lop": c["max_layers"], "max_n": max_n,
            "max_cat": min(60, max(6, it_nhat + 4)), "dien_tich": dt, "sizes": sizes,
            "huong": "mot_chieu" if c["rotation_mode"] == "all_one_way" else "moi_bo"}


def _bo_tron(manh: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Hình tròn đổi thành đa giác bao ngoài 48 cạnh, vì `giac` chỉ nhận đa giác."""
    ra = []
    for p in manh:
        if "radius" in p:
            r = p["radius"] / math.cos(math.pi / 48)
            p = {"id": p["id"], "quantity": p["quantity"],
                 "vertices": [[round(r * math.cos(math.pi * i / 24), 6), round(r * math.sin(math.pi * i / 24), 6)] for i in range(48)]}
        ra.append(p)
    return ra


def loi_khc(repo: Path):
    """Hàm giác theo giao diện `ham_giac` của `giac`, nhưng gọi lõi `nest so-do` của nhánh `ke-hoach-cat`."""
    from giac.giac import SoDo, dien_tich, dinh_dat, hinh_theo_ma, tu_dinh
    nest = repo / "solver_cpp" / "bin" / "nest"

    def giac(rap, ty_le, cfg):
        de = {"W": cfg.kho_vai, "max_L": cfg.dai_toi_da, "huong": "mot_chieu" if cfg.che_do_canh_soi == "mot_chieu" else "moi_bo",
              "sizes": [{"size": s, "sets": n, "pieces": [{"id": ct.ma, "quantity": ct.so_luong, "vertices": [list(p) for p in ct.hinh]}
                                                           for ct in rap[s]]} for s, n in zip(cfg.sizes, ty_le) if n]}
        with tempfile.TemporaryDirectory() as tam:
            vao, ra = Path(tam) / "don.json", Path(tam) / "ra.json"
            vao.write_text(json.dumps(de), encoding="utf-8")
            r = subprocess.run([str(nest), "so-do", str(vao), str(ra), "--time", str(cfg.giay_moi_so_do), "--threads", str(cfg.luong),
                                "--seed", str(cfg.seed)], capture_output=True, text=True, timeout=cfg.giay_moi_so_do + 60)
            if r.returncode or not ra.exists():
                return SoDo(ty_le, math.inf, 0.0, ())
            dat = json.loads(ra.read_text(encoding="utf-8"))["placements"]
        hinh = hinh_theo_ma(rap)
        vi_tri = tuple(tu_dinh(p["piece_id"], hinh[p["piece_id"]], p["vertices"]) for p in dat)
        dai = max(x for vt in vi_tri for x, _ in dinh_dat(hinh[vt.ma], vt))
        if dai > cfg.dai_toi_da + 1e-6:
            return SoDo(ty_le, math.inf, 0.0, ())
        return SoDo(ty_le, dai, dien_tich(rap, ty_le, cfg) / (dai * cfg.kho_vai), vi_tri)
    return giac


def chay_giac(bai: dict[str, Any], cau_hinh: dict[str, Any], luong: int, quy: float, ham_giac=None) -> dict[str, Any]:
    """Chạy trong tiến trình con (xem `main`): lập kế hoạch bằng `giac`, kiểm bằng `giac.kiem_tra`."""
    from giac.cau_hinh import CauHinh
    from giac.doc_rap import ChiTiet
    from giac.kiem_tra import kiem_tra
    from giac.vong_lap import toi_uu
    cau_hinh = dict(cau_hinh)
    max_n = min(bai["max_n"], cau_hinh.pop("bo_toi_da", bai["max_n"]))
    rap = {s["size"]: [ChiTiet(p["id"], s["size"], tuple(map(tuple, p["vertices"])), p["quantity"]) for p in s["pieces"]]
           for s in bai["sizes"]}
    cfg = CauHinh(don_hang={s["size"]: s["sl"] for s in bai["sizes"]}, kho_vai=bai["W"], dai_toi_da=bai["maxL"] - bai["dau_ban"],
                  lop_toi_da=bai["lop"], buoc_lop=1, ban_toi_da=bai["max_cat"], ao_toi_da=max_n, dau_ban=bai["dau_ban"], luong=luong,
                  chi_phi_ban=round(60_000 * quy), gia_vai=60_000,
                  che_do_canh_soi="mot_chieu" if bai["huong"] == "mot_chieu" else "cung_chieu_ao", **cau_hinh)
    # `giac` dừng hẳn khi sơ đồ thử đầu tiên dài quá bàn và bảo người dùng giảm ao_toi_da: làm đúng như vậy và ghi lại số lần giảm
    while True:
        try:
            kh, da_giac, _ = toi_uu(rap, cfg, "re_nhat", in_ra=lambda s: None, **({"ham_giac": ham_giac} if ham_giac else {}))
            break
        except ValueError as e:
            if "giảm ao_toi_da" not in str(e) or cfg.ao_toi_da <= 1:
                raise
            cfg = replace(cfg, ao_toi_da=cfg.ao_toi_da - 1)
    ghi_chu = f"phải tự giảm ao_toi_da {max_n} -> {cfg.ao_toi_da}" if cfg.ao_toi_da < max_n else ""
    if not kh:
        return {"trang_thai": "không có kế hoạch"}
    loi = kiem_tra(rap, kh, da_giac, cfg)
    if loi:
        return {"trang_thai": "sai: " + loi[0][:120]}
    return {"tong_vai_m": sum(lop * (da_giac[r].dai + cfg.dau_ban) for r, (lop, _) in kh.items()) / 1000,
            "so_lan_cat": sum(b for _, b in kh.values()), "trang_thai": "ok", "ghi_chu": ghi_chu}


def chay_khc(bai: dict[str, Any], giay: int, luong: int, quy: float) -> dict[str, Any]:
    """Chạy trong tiến trình con: `ke_hoach` trả nhiều phương án, lấy phương án có chi phí chung thấp nhất."""
    from ke_hoach.chay import lap_ke_hoach
    vao = {"rap": {"sizes": [{"size": s["size"], "pieces": s["pieces"]} for s in bai["sizes"]]},
           "co": [{"ten": s["size"], "so_luong": s["sl"]} for s in bai["sizes"]],
           "cai_dat": {"kho_mm": bai["W"], "dai_ban_mm": bai["maxL"], "max_lop": bai["lop"], "max_bo": bai["max_n"],
                       "max_lan_cat": bai["max_cat"], "dau_ban_mm": bai["dau_ban"], "huong": bai["huong"], "giay": giay}}
    with tempfile.TemporaryDirectory() as tam:
        kq = lap_ke_hoach(vao, Path(tam), luong)
    pa = [{"tong_vai_m": p["tong_vai_m"], "so_lan_cat": p["so_lan_cat"], "trang_thai": "ok"} for p in kq["phuong_an"] if p["so_lan_cat"] <= bai["max_cat"]]
    chon = lambda q: min(pa, key=lambda p: p["tong_vai_m"] + q * p["so_lan_cat"])  # noqa: E731
    return {**chon(quy), "gia_1m": chon(1.0)}  # cùng một lần chạy cho được cả hai mức giá


def mot_don(don: dict[str, Any], cong_cu: str, repo: Path, giay: int, luong: int) -> list[dict[str, Any]]:
    """Chạy một công cụ trên một đơn trong tiến trình riêng, đo giờ thật. `ke_hoach` cho thêm một dòng `@1m` từ cùng lần chạy."""
    bai = bai_chung(don)
    dong = {"id": don["id"], "split": don["split"], "nhom": don.get("nhom") or nhom(don), "che_do": bai["huong"], "cong_cu": cong_cu}
    lenh = [sys.executable, str(Path(__file__).resolve()), "--con", cong_cu, "--repo-khc", str(repo), "--giay", str(giay), "--luong", str(luong)]
    t0 = time.monotonic()
    try:
        r = subprocess.run(lenh, input=json.dumps(bai), capture_output=True, text=True, timeout=TOI_DA_GIAY)
        kq = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {"trang_thai": "lỗi: " + r.stderr.strip()[-150:].replace("\n", " ")}
    except subprocess.TimeoutExpired:
        kq = {"trang_thai": f"quá {TOI_DA_GIAY} giây"}
    dong["giay_that"] = round(time.monotonic() - t0, 1)
    ra, gia_1m = [(cong_cu, kq)], kq.pop("gia_1m", None)
    if cong_cu.startswith("khc") and "@" not in cong_cu:
        ra.append((cong_cu + "@1m", gia_1m or kq))
    return [{**dong, "cong_cu": ten, **_tinh(bai, ten, k)} for ten, k in ra]


def _tinh(bai: dict[str, Any], cong_cu: str, kq: dict[str, Any]) -> dict[str, Any]:
    """Thêm chi phí quy đổi và độ phủ cho một kết quả hợp lệ."""
    if kq["trang_thai"] != "ok":
        return kq
    v = kq["tong_vai_m"]
    return {**kq, "tong_vai_m": round(v, 3), "chi_phi_m": round(v + quy_doi(cong_cu) * kq["so_lan_cat"], 3),
            "do_phu": round(bai["dien_tich"] / (v * 1000 * bai["W"]), 4)}


def moi_don(thu_muc: Path) -> list[dict[str, Any]]:
    """Mọi đơn đo được. Bỏ đơn cố ý không giải được và đơn chỉ lọt khổ khi xoay nghiêng (`giac` không xoay tự do)."""
    ds = (json.loads(f.read_text(encoding="utf-8")) for f in sorted((thu_muc / "orders").glob("*.json")))
    return [d for d in ds if dung_duoc(d)]


def don_xuong(thu_muc: Path) -> list[dict[str, Any]]:
    """Đọc bộ 1.000 đơn cỡ xưởng của nhánh ghep-hai-ban (benchmarks/don_xuong).

    Chỉ lấy đơn mà cả hai công cụ hiểu giống nhau: không đòi số lớp tối thiểu, số lớp chẵn hay cắt dư.
    """
    ra = []
    for f in sorted((thu_muc / "orders").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        cd, m = d["cai_dat"], d["meta"]
        if cd["min_lop"] > 1 or cd["lop_chan"] or cd["cat_du"]:
            continue
        sizes = [{"size": s["size"], "sl": c["so_luong"], "pieces": _bo_tron(s["pieces"])} for s, c in zip(d["rap"]["sizes"], d["co"], strict=True)]
        ra.append({"id": m["id"], "split": m["split"], "nhom": m["nhom"], "bai": {
            "W": cd["kho_mm"], "maxL": cd["dai_ban_mm"], "dau_ban": cd["dau_ban_mm"], "lop": cd["max_lop"], "max_n": cd["max_bo"],
            "max_cat": cd["max_lan_cat"], "huong": cd["huong"], "sizes": sizes,
            "dien_tich": sum(s["sl"] * dien_tich_bo(s["pieces"]) for s in sizes)}})
    return ra


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path, nargs="?")
    ap.add_argument("--repo-khc", type=Path, required=True)
    ap.add_argument("--ra", type=Path)
    ap.add_argument("--tap", default="train")
    ap.add_argument("--cau-hinh", default="khc,giac_doc")
    ap.add_argument("--giay", type=int, default=60, help="ngân sách của ke_hoach; giac không có ngân sách tổng nên chỉ ghi giờ thật")
    ap.add_argument("--luong", type=int, default=2)
    ap.add_argument("--song-song", type=int, default=2)
    ap.add_argument("--tat-ca", action="store_true", help="so trên mọi đơn đo được, thay cho bộ 60 đơn")
    ap.add_argument("--don-xuong", action="store_true", help="thư mục là bộ 1.000 đơn cỡ xưởng; lọc theo --tap")
    ap.add_argument("--moi-buoc", type=int, default=1, help="chỉ lấy 1 trong mỗi N đơn")
    ap.add_argument("--manh", default="0/1", help="i/n: chỉ chạy phần i trong n phần")
    ap.add_argument("--con", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.con:
        bai = json.load(sys.stdin)
        ten, quy = a.con.split("@")[0], quy_doi(a.con)
        if ten.startswith("khc"):
            sys.path.insert(0, str(a.repo_khc.resolve()))  # `src` của nhánh kia phải được nạp trước
            kq = chay_khc(bai, GIAY_KHC.get(ten, a.giay), a.luong, quy)
        else:
            kq = chay_giac(bai, CAU_HINH_GIAC[ten], a.luong, quy, loi_khc(a.repo_khc) if ten == "ghep" else None)
        print(json.dumps(kq, ensure_ascii=False))
        return
    if a.don_xuong:
        dons = [d for d in don_xuong(a.thu_muc) if d["split"] in a.tap.split(",")]
    else:
        dons = moi_don(a.thu_muc) if a.tat_ca else [d for d in chon_don(a.thu_muc) if d["split"] in a.tap.split(",")]
    i, n = map(int, a.manh.split("/"))
    dons = dons[::a.moi_buoc][i::n]
    xong = {(r["id"], r["cong_cu"]) for r in csv.DictReader(a.ra.open(encoding="utf-8"))} if a.ra.exists() else set()
    viec = [(d, c) for d in dons for c in a.cau_hinh.split(",") if (d["id"], c) not in xong]
    moi = not a.ra.exists()
    with a.ra.open("a", newline="", encoding="utf-8") as fh, ThreadPoolExecutor(a.song_song) as ex:
        w = csv.DictWriter(fh, fieldnames=COT)
        if moi:
            w.writeheader()
        for t in as_completed([ex.submit(mot_don, d, c, a.repo_khc.resolve(), a.giay, a.luong) for d, c in viec]):
            w.writerows(t.result())
            fh.flush()
    print(f"Đã chạy {len(viec)} lượt, ghi vào {a.ra}")


if __name__ == "__main__":
    main()
