"""Đo cả đơn hàng (ke_hoach): tổng mét vải, số lần cắt, chi phí = mét vải + 8 m mỗi lần cắt. 8 luồng, lần lượt từng lượt.

python results/dem_2312/do_ca_don.py <ra.csv> --giay 90 --don 12 "ten=<thư mục repo>|<nest.exe>|KH_CO=..." ...
Mỗi bản chạy trong tiến trình riêng ở thư mục repo của nó, nên so được cả hai bản mã lập kế hoạch khác nhau. Bản đầu là mốc.
"""
import argparse
import csv
import json
import math
import os
import random
import statistics as st
import subprocess
import sys
import tempfile
from pathlib import Path

DON = {"chan": {"S": 100, "M": 200, "L": 100}, "le": {"S": 37, "M": 83, "L": 61}, "5co": {"XS": 31, "S": 72, "M": 109, "L": 83, "XL": 41}}
MOT = """import json, sys
sys.path.insert(0, ".")
from pathlib import Path
import ke_hoach.chay as c
c.tim_hoac_build_cpp = lambda log=None: sys.argv[2]
ds = c.lap_ke_hoach(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), Path(sys.argv[1]).parent / "ra", 8)["phuong_an"]
print("KQ" + json.dumps([[p["tong_vai_m"], p["so_lan_cat"], p["do_phu"]] for p in ds]))"""

ap = argparse.ArgumentParser()
ap.add_argument("ra")
ap.add_argument("ban", nargs="+")
ap.add_argument("--data", default="F:/CODING/first hackathon/ITHackathon/train")
ap.add_argument("--don", type=int, default=12)
ap.add_argument("--hat", type=int, default=4112)
ap.add_argument("--giay", type=float, default=90)
a = ap.parse_args()
ban = [(t, *(x.split("|") + [""])[:3]) for t, x in (b.split("=", 1) for b in a.ban)]
de = sorted(random.Random(a.hat).sample(range(1000), a.don))
gia: dict[tuple[int, str], tuple[float, float, float]] = {}
with open(a.ra, "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["de", "don", "ban", "vai_m", "lan_cat", "chi_phi", "do_phu", "it_vai_nhat_m", "loi"])
    for i, f in enumerate(de):
        td = list(DON)[i % len(DON)]
        manh = json.loads((Path(a.data) / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))["pieces"]
        vao = {"ten": str(f), "rap": {"pieces": manh}, "co": [{"ten": t, "so_luong": n} for t, n in DON[td].items()],
               "cai_dat": {"giay": a.giay, "huong": "moi_bo"}}
        for j in range(len(ban)):
            ten, repo, exe, bien = ban[(i + j) % len(ban)]
            env = {**os.environ, **(dict([bien.split("=", 1)]) if bien else {})}
            with tempfile.TemporaryDirectory() as tam:
                (Path(tam) / "don.json").write_text(json.dumps(vao), encoding="utf-8")
                p = subprocess.run([sys.executable, "-c", MOT, str(Path(tam) / "don.json"), exe], cwd=repo, env=env,
                                   capture_output=True, text=True, encoding="utf-8")
            dong = [x for x in p.stdout.splitlines() if x.startswith("KQ")]
            if p.returncode or not dong:
                w.writerow([f, td, ten, "", "", "", "", "", (p.stderr or "không có kết quả").strip()[-200:].replace("\n", " ")])
                fh.flush()
                continue
            ds = json.loads(dong[0][2:])
            v, c, phu = min(ds, key=lambda q: q[0] + 8 * q[1])
            gia[f, ten] = (v + 8 * c, v, c)
            w.writerow([f, td, ten, v, c, round(v + 8 * c, 3), phu, min(q[0] for q in ds), ""])
            fh.flush()
goc = ban[0][0]
for ten, *_ in ban[1:]:
    chung = [f for f in de if (f, ten) in gia and (f, goc) in gia]
    for k, nhan in enumerate(("chi phí", "mét vải")):
        d = [100 * (gia[f, ten][k] / gia[f, goc][k] - 1) for f in chung]
        if len(d) > 1:
            print(f"{ten} so với {goc}, {nhan}: {st.mean(d):+.2f}% ± {st.stdev(d) / math.sqrt(len(d)):.2f}, rẻ hơn {sum(x < 0 for x in d)}/{len(d)}")
