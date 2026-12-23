"""v18 so với v17 trên 24 đơn: chấm từng đơn, và hai sơ đồ thật của đơn có mức chênh gần trung bình nhất.

python results/dem_2312/ve_v18.py <thư mục ra_*.json của do.py>
"""
import csv
import json
import statistics as st
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

v: dict[str, dict[str, float]] = {}
for r in csv.DictReader(open("results/so_do_v18_xac_nhan_30s.csv", encoding="utf-8")):
    v.setdefault(r["don"], {})[r["cau_hinh"]] = float(r["do_phu"])
h = {x: d["v18"] - d["v17"] for x, d in v.items()}
tb, se = st.mean(h.values()), st.stdev(h.values()) / len(h) ** 0.5
k = sorted(h, key=h.get)
x = min(h, key=lambda q: abs(h[q] - tb))
bv = {c: json.loads((Path(sys.argv[1]) / f"ra_{x}_{c}_2.json").read_text(encoding="utf-8")) for c in ("v17", "v18")}
fig = plt.figure(figsize=(18, 8))
g = fig.add_gridspec(2, 2, width_ratios=(1, 2))
ax = fig.add_subplot(g[:, 0])
for y, q in enumerate(k):
    ax.plot([v[q]["v17"], v[q]["v18"]], [y, y], color="#e1e0d9", lw=2, zorder=1)
for c, mau, m, ten in (("v17", "#898781", "o", "v17"), ("v18", "#2a78d6", "D", "v18")):
    ax.scatter([v[q][c] for q in k], range(len(k)), color=mau, marker=m, s=42, edgecolor="white", zorder=3,
               label=f"{ten}: {st.mean(d[c] for d in v.values()):.1f}%".replace(".", ","))
ax.set_yticks(range(len(k)), [f"đơn {q}" for q in k], fontsize=8)
ax.set_title(f"24 đơn, mỗi bộ một chiều, 30 giây\nv18 hơn {tb:.2f} ± {se:.2f} điểm".replace(".", ","), fontsize=11)
ax.set_xlabel("Độ phủ vải (%)")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.17), ncol=2, frameon=False)
ax.spines[["top", "right"]].set_visible(False)
co = sorted({p["size"] for p in bv["v17"]["placements"]}, key="XS S M L XL".split().index)
mau = dict(zip(co, ("#eb6834", "#2a78d6", "#1baf7a", "#8a63d2")))
dai = max(b["length"] for b in bv.values())
for i, c in enumerate(bv):
    a = fig.add_subplot(g[i, 1])
    for p in bv[c]["placements"]:
        if "vertices" in p:
            a.add_patch(Polygon(p["vertices"], facecolor=mau[p["size"]], edgecolor="white", lw=0.4))
    a.axvline(bv[c]["length"], color="#52514e", lw=1)
    a.set(xlim=(-10, dai + 10), ylim=(-5, bv[c]["W"] + 5), aspect="equal")
    a.set_title(f"Đơn {x}, {c}: dài {bv[c]['length'] / 1000:.3f} m, phủ {v[x][c]:.2f}%".replace(".", ","), loc="left", fontsize=11)
    a.axis("off")
fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=mau[c], label=f"Cỡ {c}") for c in co], loc="lower right", ncol=4, frameon=False)
fig.tight_layout()
fig.savefig("results/fig/v18_v17.png", dpi=120)
print(x, tb, se)
