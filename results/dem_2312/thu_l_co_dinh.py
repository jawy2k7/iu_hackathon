"""L cố định: chỉ một cỡ M so với trộn S/M/L, cùng rập, cùng L, cùng số giây (src/day_l.py). moi_bo, 8 luồng.

python results/dem_2312/thu_l_co_dinh.py <ra.csv> <nest> --de 17 124 ... --L 5000 6000 --time 40
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from scripts.tao_don import tao_don  # noqa: E402
from src.day_l import lap_day  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("ra")
ap.add_argument("nest")
ap.add_argument("--data", default="F:/CODING/first hackathon/ITHackathon/train")
ap.add_argument("--de", type=int, nargs="+", required=True)
ap.add_argument("--L", type=float, nargs="+", default=[5000, 6000])
ap.add_argument("--time", type=float, default=40)
ap.add_argument("--moi-lan", type=float, default=5)
ap.add_argument("--cach", nargs="+", default=["mot_co", "tron_co"])
a = ap.parse_args()
with open(a.ra, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["de", "L", "cach", "bo", "dai", "phu_L", "phu_so_do", "lan_xep"])
    for so in a.de:
        de = json.loads((Path(a.data) / f"set_{so:06d}.json").read_text(encoding="utf-8-sig"))
        for L in a.L:
            for cach, co in (("mot_co", {"M": 60}), ("tron_co", {"S": 60, "M": 60, "L": 60})):
                if cach not in a.cach:
                    continue
                d = tao_don(de, co, "moi_bo", L)
                try:
                    k = lap_day(d, a.time, a.moi_lan, 8, nest=a.nest)
                except RuntimeError as loi:  # không ra bản nào thì tính là phủ 0, không bỏ qua
                    print(so, L, cach, loi, file=sys.stderr)
                    w.writerow([so, L, cach, "", 0, 0, 0, 0])
                    continue
                that = {**d, "sizes": [{**c, "sets": k["bo"][c["size"]]} for c in d["sizes"] if k["bo"][c["size"]]]}
                assert not kiem_tra(that, k)["errors"] and k["length"] <= L
                w.writerow([so, L, cach, "-".join(f"{n}{t}" for t, n in k["bo"].items()), round(k["length"], 1),
                            round(100 * k["phu_L"], 3), round(100 * k["density"], 3), len(k["nhat_ky"])])
                f.flush()
