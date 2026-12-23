"""Hình độ phủ theo số giây chạy: v17, 24 đơn mới, 8 luồng. Gộp các CSV của do.py thành một file rồi vẽ.

python results/dem_2312/ve_thoi_gian.py <thư mục có tg_*.csv và xn1.csv>
"""
import csv
import statistics as st
import sys
from pathlib import Path

import matplotlib.pyplot as plt

d = Path(sys.argv[1])
r = [x for f in ("tg_10", "tg_20", "xn1", "tg_30h", "tg_60", "tg_120") for x in csv.DictReader(open(d / f"{f}.csv", encoding="utf-8"))
     if x["cau_hinh"] in ("v17", "v17h")]
with open("results/so_do_thoi_gian.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, list(r[0]))
    w.writeheader()
    w.writerows(r)
v = {(x["cau_hinh"], float(x["time"]), x["don"]): float(x["do_phu"]) for x in r if not x["loi"]}
don = sorted({k[2] for k in v})
giay = sorted({k[1] for k in v if k[0] == "v17"})
tb, se = [], []
for g in giay:
    h = [v["v17", g, x] - v["v17", 30.0, x] for x in don]
    tb.append(st.mean(v["v17", g, x] for x in don))
    se.append(st.stdev(h) / len(h) ** 0.5)
    print(f"{g:.0f} s: {tb[-1]:.2f}%, so với 30 s {st.mean(h):+.2f} ± {se[-1]:.2f}, hơn {sum(q > 0 for q in h)}/{len(h)}")
for a, b in zip(giay, giay[1:]):
    h = [v["v17", b, x] - v["v17", a, x] for x in don]
    print(f"{a:.0f} -> {b:.0f} s: {st.mean(h):+.2f} ± {st.stdev(h) / len(h) ** 0.5:.2f}")
h = [v["v17h", 30.0, x] - v["v17", 30.0, x] for x in don]
print(f"b70h so với mặc định, 30 s: {st.mean(h):+.2f} ± {st.stdev(h) / len(h) ** 0.5:.2f}, hơn {sum(q > 0 for q in h)}/{len(h)}")
fig, ax = plt.subplots(figsize=(8, 4.8))
ax.errorbar(giay, tb, yerr=se, color="#2a78d6", lw=2, marker="o", ms=8, capsize=4)
for g, t, s in zip(giay, tb, se):
    ax.annotate(f"{t:.1f}%".replace(".", ","), (g, t + s), textcoords="offset points", xytext=(0, 8), ha="center")
ax.set_xscale("log")
ax.set_xticks(giay, [f"{g:.0f}" for g in giay])
ax.minorticks_off()
ax.set_ylim(min(tb) - 0.5, max(tb) + 0.6)
ax.set_xlabel("Số giây chạy cho mỗi sơ đồ (8 luồng)")
ax.set_ylabel("Độ phủ vải trung bình (%)")
ax.set_title("Độ phủ theo thời gian chạy, 24 đơn mới, mỗi bộ một chiều")
ax.grid(axis="y", color="#e1e0d9", lw=0.8)
ax.spines[["top", "right"]].set_visible(False)
fig.text(0.01, 0.01, "Thanh dọc: sai số chuẩn của chênh lệch từng đơn so với mức 30 giây.", fontsize=8, color="#52514e")
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig("results/fig/v17_thoi_gian.png", dpi=130)
