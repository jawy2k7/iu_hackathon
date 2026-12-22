"""Đo kế hoạch cắt trên nhiều đơn: phương án của công cụ so với cách thường (mỗi cỡ một sơ đồ), cùng một lần chạy.

Ví dụ: uv run python scripts/do_ke_hoach.py --data ../ITHackathon/train --de 440 447 --giay 60 --out results/ke_hoach.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics as st
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GOC))

from ke_hoach.chay import lap_ke_hoach  # noqa: E402

DON = {"chan": {"S": 100, "M": 200, "L": 100}, "le": {"S": 37, "M": 83, "L": 61}, "5co": {"XS": 31, "S": 72, "M": 109, "L": 83, "XL": 41}}
COT = ["de", "don", "huong", "giay", "phuong_an", "so_lan_cat", "tong_vai_m", "do_phu", "ke_hoach"]


def chay(v: tuple) -> list[dict]:
    """Một đơn -> mỗi phương án một dòng."""
    data, de, don, huong, giay, luong = v
    f = Path(data) / f"set_{de:06d}.json"
    vao = {"ten": f"{de}", "rap": {"pieces": json.loads(f.read_text(encoding="utf-8-sig"))["pieces"]},
           "co": [{"ten": t, "so_luong": n} for t, n in DON[don].items()], "cai_dat": {"giay": giay, "huong": huong}}
    with tempfile.TemporaryDirectory() as tam:
        kq = lap_ke_hoach(vao, Path(tam), luong)
    return [{"de": de, "don": don, "huong": huong, "giay": giay, "phuong_an": p["id"], "so_lan_cat": p["so_lan_cat"],
             "tong_vai_m": p["tong_vai_m"], "do_phu": p["do_phu"],
             "ke_hoach": " + ".join("-".join(f"{n}{t}" for t, n in s["bo"].items()) + f"x{s['tong_lop']}" for s in p["so_do"])}
            for p in kq["phuong_an"]]


def tom_tat(dong: list[dict]) -> str:
    """Chênh so với cách thường, theo từng cách ưu tiên."""
    nhom: dict[tuple, list[dict]] = {}
    for r in dong:
        nhom.setdefault((r["de"], r["don"], r["huong"]), []).append(r)
    chon = {"it vai nhat": lambda p: (p["tong_vai_m"], p["so_lan_cat"]), "it lan cat nhat": lambda p: (p["so_lan_cat"], p["tong_vai_m"]),
            "can bang (1 m/lan)": lambda p: (p["tong_vai_m"] + p["so_lan_cat"], 0)}
    ra = []
    for ten, khoa in chon.items():
        vai, lan, lan_r = [], [], []
        for ds in nhom.values():
            r = next((p for p in ds if p["phuong_an"] == "rieng"), None)
            if r:
                p = min((p for p in ds if p is not r), key=khoa)
                vai.append(100 * (p["tong_vai_m"] / r["tong_vai_m"] - 1))
                lan.append(p["so_lan_cat"])
                lan_r.append(r["so_lan_cat"])
        if len(vai) > 1:
            ra.append(f"{ten:20s} vải {st.mean(vai):+.2f}% ± {st.stdev(vai) / len(vai) ** 0.5:.2f} (thấp {min(vai):+.2f}, cao {max(vai):+.2f}); "
                      f"lần cắt {st.mean(lan):.1f} so với {st.mean(lan_r):.1f}  [{len(vai)} đơn]")
    return "\n".join(ra)


def main() -> None:
    """Dòng lệnh."""
    ap = argparse.ArgumentParser(description="Đo kế hoạch cắt")
    ap.add_argument("--data", default=str(GOC.parent / "ITHackathon" / "train"))
    ap.add_argument("--de", type=int, nargs="+", default=[440, 447, 453, 485])
    ap.add_argument("--don", nargs="+", choices=list(DON), default=["le", "5co"])
    ap.add_argument("--huong", default="moi_bo")
    ap.add_argument("--giay", type=float, default=60)
    ap.add_argument("--luong", type=int, default=2)
    ap.add_argument("--cung-luc", type=int, default=2)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    dong: list[dict] = []
    with ProcessPoolExecutor(a.cung_luc) as ex, open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COT)
        w.writeheader()
        for ds in ex.map(chay, [(a.data, de, d, a.huong, a.giay, a.luong) for de in a.de for d in a.don]):
            w.writerows(ds)
            fh.flush()
            dong += ds
    print(tom_tat(dong))


if __name__ == "__main__":
    main()
