"""Đo cả đơn hàng (ke_hoach) khi đổi lõi: tổng mét vải, số lần cắt, chi phí = mét vải + 8 m mỗi lần cắt. 8 luồng, lần lượt.

python results/dem_2312/do_ca_don.py <ra.csv> --giay 90 --don 12 ten=nest.exe ...
"""
import argparse
import csv
import json
import math
import random
import statistics as st
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, ".")
import ke_hoach.chay as chay  # noqa: E402
from scripts.do_ke_hoach import DON  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("ra")
ap.add_argument("loi_xep", nargs="+")
ap.add_argument("--data", default="F:/CODING/first hackathon/ITHackathon/train")
ap.add_argument("--don", type=int, default=12)
ap.add_argument("--giay", type=float, default=90)
a = ap.parse_args()
loi_xep = [x.split("=", 1) for x in a.loi_xep]
de = sorted(random.Random(4112).sample(range(1000), a.don))
gia: dict[tuple[int, str], tuple[float, float, int]] = {}
with open(a.ra, "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["de", "don", "loi_xep", "vai_m", "lan_cat", "chi_phi", "do_phu", "it_vai_nhat_m", "loi"])
    for i, f in enumerate(de):
        ten_don = list(DON)[i % len(DON)]
        manh = json.loads((Path(a.data) / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))["pieces"]
        vao = {"ten": str(f), "rap": {"pieces": manh}, "co": [{"ten": t, "so_luong": n} for t, n in DON[ten_don].items()],
               "cai_dat": {"giay": a.giay, "huong": "moi_bo"}}
        for j in range(len(loi_xep)):
            ten, exe = loi_xep[(i + j) % len(loi_xep)]
            chay.tim_hoac_build_cpp = lambda log=None, e=exe: e
            try:
                with tempfile.TemporaryDirectory() as tam:
                    ds = chay.lap_ke_hoach(vao, Path(tam), 8)["phuong_an"]
            except (RuntimeError, OSError, ValueError) as e:
                w.writerow([f, ten_don, ten, "", "", "", "", "", str(e)[:200]])
                fh.flush()
                continue
            p = min(ds, key=lambda p: p["tong_vai_m"] + 8 * p["so_lan_cat"])
            c = p["tong_vai_m"] + 8 * p["so_lan_cat"]
            gia[f, ten] = (c, p["tong_vai_m"], p["so_lan_cat"])
            w.writerow([f, ten_don, ten, p["tong_vai_m"], p["so_lan_cat"], round(c, 3), p["do_phu"], min(q["tong_vai_m"] for q in ds), ""])
            fh.flush()
goc = loi_xep[0][0]
for ten, _ in loi_xep[1:]:
    for k, nhan in enumerate(("chi phí", "mét vải")):
        d = [100 * (gia[f, ten][k] / gia[f, goc][k] - 1) for f in de if (f, ten) in gia and (f, goc) in gia]
        if len(d) > 1:
            print(f"{ten} so với {goc}, {nhan}: {st.mean(d):+.2f}% ± {st.stdev(d) / math.sqrt(len(d)):.2f}, rẻ hơn {sum(x < 0 for x in d)}/{len(d)}")
