"""Đo ghép cặp kế hoạch theo kho cuộn trên kho GIẢ LẬP: mỗi đơn chạy hai cách, cùng máy, cùng thời gian tính.

- moc: lập kế hoạch cho khổ hẹp nhất trong trọn thời gian, rồi chia lớp cho từng cuộn tối ưu (và cả cách mở cuộn lần lượt).
- kho: đơn có danh sách cuộn, bộ tính tự chia giờ cho các khổ rồi chọn sơ đồ theo cuộn.

Kho cuộn: dài 55–110 m, tổng 110% mức cần; khổ lệch đều quanh 150 cm trong ±`lech` cm, bước 0,5 cm. Đây là số giả định, không
phải số đo của xưởng nào. Chạy: python benchmarks/kho_cuon/do_kho.py ra.jsonl --phan 0/4 --giay 90 [--thu]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import tempfile
import time
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from ke_hoach import kho_cuon as K  # noqa: E402
from ke_hoach.chay import lap_ke_hoach  # noqa: E402
from ke_hoach.don import dien_tich_bo, doc_don, tran_cat  # noqa: E402

RAP = [*(f"denim/{x}" for x in ("ao_khoac", "ong_rong", "short_nam", "short_nu", "so_mi", "tre_em", "vay_chu_a", "yem")),
       *(f"stress/{x}" for x in ("r01_quan_jean", "r02_quan_jean_nho", "r03_quan_short"))]
CO = {"S": 0.18, "M": 0.33, "L": 0.32, "XL": 0.17}
MET, LECH = (700, 3500), (0.0, 1.0, 2.0)
CD = {"dai_ban_mm": 10000, "max_lop": 60, "gia_cat_m": 8, "giu_m": 10}


def tao_don(rap: str, met: float, lech: float) -> dict:
    """Đơn cần chừng `met` mét vải ở độ phủ 85%, kèm kho cuộn ngẫu nhiên (cố định theo tên đơn)."""
    R = random.Random(f"{rap}|{met}|{lech}")
    manh = json.loads((GOC / "tests" / f"{rap}.json").read_text(encoding="utf-8"))["pieces"]
    tong = 0.85 * 1.5e6 * met / dien_tich_bo(manh)
    co = [{"ten": t, "so_luong": max(5, round(tong * p * R.uniform(0.8, 1.2)))} for t, p in CO.items()]
    cuon: list[dict] = []
    while sum(c["met"] for c in cuon) < 1.10 * met * 1.03:
        cuon.append({"ten": f"C{len(cuon) + 1:02d}", "met": round(R.uniform(55, 110), 1), "kho_mm": 1500 + 5 * R.randint(round(-2 * lech), round(2 * lech))})
    return {"ten": rap, "rap": {"pieces": manh}, "co": co, "cuon": cuon}


def moc(don: dict, giay: int, luong: int) -> dict:
    """Cách mốc: kế hoạch rẻ nhất ở khổ hẹp nhất, chia cuộn sau."""
    kho = min(c["kho_mm"] for c in don["cuon"])
    vao = {**don, "cuon": [], "cai_dat": {**CD, "giay": giay, "kho_mm": kho}}
    with tempfile.TemporaryDirectory() as d:
        kq = lap_ke_hoach(vao, Path(d), luong)
    p = min((p for p in kq["phuong_an"] if p["id"] != "rieng"), key=lambda p: p["tong_vai_m"] + CD["gia_cat_m"] * p["so_lan_cat"])
    dd = doc_don({**vao, "cuon": don["cuon"]})
    Q = [s["sets"] for s in dd["sizes"]]
    ck = K.ChonKho(Q, [tran_cat(q, dd["cai_dat"]) for q in Q], [dien_tich_bo(s["pieces"]) for s in dd["sizes"]], dd["cai_dat"], dd["cuon"], CD["giu_m"], luong)
    lop = {K.Cot(tuple(s["bo"].get(t, 0) for t in CO), kho, s["dai_mm"]): s["tong_lop"] for s in p["so_do"]}
    sau = ck.gan(lop, 15)
    return {"chia_sau": ck.tong(sau) if sau else None, "lan_luot": ck.tong(ck.lan_luot(lop)), "vai_m": p["tong_vai_m"], "do_phu": p["do_phu"]}


def theo_kho(don: dict, giay: int, luong: int) -> dict:
    """Cách mới, trọn gói."""
    with tempfile.TemporaryDirectory() as d:
        kq = lap_ke_hoach({**don, "cai_dat": {**CD, "giay": giay}}, Path(d), luong)
    p = next(p for p in kq["phuong_an"] if p["id"] == "kho")
    return {**{k: v for k, v in p["kho_cuon"].items() if k not in ("phieu", "cuon", "moc")}, "do_phu": p["do_phu"],
            "so_do": [[s["kho_mm"], s["bo"], s["tong_lop"], s["dai_mm"]] for s in p["so_do"]]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ra")
    ap.add_argument("--phan", default="0/1")
    ap.add_argument("--giay", type=int, default=90)
    ap.add_argument("--luong", type=int, default=4)
    ap.add_argument("--thu", action="store_true", help="chỉ một đơn, để thử")
    a = ap.parse_args()
    i, n = map(int, a.phan.split("/"))
    viec = [(r, m, l) for r in RAP for m in MET for l in LECH]
    viec = viec[4:5] if a.thu else viec[i::n]
    with open(a.ra, "w", encoding="utf-8") as f:
        for j, (r, m, l) in enumerate(viec):
            don, t = tao_don(r, m, l), time.monotonic()
            kq = {}
            for ten, ham in ((("moc", moc), ("kho", theo_kho)) if j % 2 else (("kho", theo_kho), ("moc", moc))):  # đổi thứ tự để không lệch vì máy nóng
                try:
                    kq[ten] = ham(don, a.giay, a.luong)
                except Exception as e:  # một đơn hỏng thì ghi lại rồi chạy tiếp
                    kq[ten] = {"loi": repr(e)[:300]}
            f.write(json.dumps({"rap": r, "met": m, "lech": l, "so_cuon": len(don["cuon"]), **kq}, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{j + 1}/{len(viec)} {r} {m} ±{l:g} {time.monotonic() - t:.0f}s "
                  + " ".join(f"{k}={(v.get('chia_sau') or v).get('chi_phi_m', v)}" for k, v in kq.items()), flush=True)


if __name__ == "__main__":
    main()
