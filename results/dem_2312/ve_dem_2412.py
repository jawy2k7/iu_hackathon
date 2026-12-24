"""Hình đêm 23-24/12: (1) v17 trên 24 đơn mới, (2) so với sparrow, (3) hai sơ đồ thật cùng đơn.

python results/dem_2312/ve_dem_2412.py <thư mục ra_*.json của do.py>
"""
import csv
import json
import statistics as st
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

XAM, XANH, DUONG = "#898781", "#2a78d6", "#e1e0d9"


def cap(ax, nhan, a, b, ten_a, ten_b, tieu_de):
    """Mỗi dòng một đơn: chấm xám là mốc, chấm xanh là bản mới."""
    k = sorted(range(len(a)), key=lambda i: b[i] - a[i])
    for y, i in enumerate(k):
        ax.plot([a[i], b[i]], [y, y], color=DUONG, lw=2, zorder=1)
    ax.scatter([a[i] for i in k], range(len(k)), color=XAM, s=42, edgecolor="white", zorder=3, label=f"{ten_a}: {st.mean(a):.1f}%".replace(".", ","))
    ax.scatter([b[i] for i in k], range(len(k)), color=XANH, marker="D", s=42, edgecolor="white", zorder=3, label=f"{ten_b}: {st.mean(b):.1f}%".replace(".", ","))
    d = [y - x for x, y in zip(a, b)]
    se = st.stdev(d) / len(d) ** 0.5
    print(f"{tieu_de}: {st.mean(d):+.2f} ± {se:.2f}, hơn {sum(x > 0 for x in d)}/{len(d)}, từ {min(d):+.2f} đến {max(d):+.2f}")
    ax.set_yticks(range(len(k)), [nhan[i] for i in k], fontsize=8)
    ax.set_title(f"{tieu_de}\nhơn {st.mean(d):.2f} ± {se:.2f} điểm".replace(".", ","), fontsize=11)
    ax.set_xlabel("Độ phủ vải (%)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.19), ncol=2, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)


def doc(tep, khoa, cot):
    r = {}
    for d in csv.DictReader(open(tep, encoding="utf-8")):
        if not d["loi"]:
            r.setdefault(khoa(d), {})[d[cot]] = float(d["do_phu"])
    return r


xn = doc("results/so_do_v17_xac_nhan_30s.csv", lambda d: d["don"], "cau_hinh")
sp = doc("results/so_sparrow_30s.csv", lambda d: (d["huong"], d["don"]), "loi_xep")
fig, ax = plt.subplots(1, 3, figsize=(16, 7.4))
k = list(xn)
cap(ax[0], [f"đơn {x}" for x in k], [xn[x]["v16"] for x in k], [xn[x]["v17"] for x in k], "Bản gộp trước", "v17", "24 đơn mới, mỗi bộ một chiều, 30 giây")
for a, h, t in ((ax[1], "mot_chieu", "tất cả một chiều"), (ax[2], "manh_180", "từng mảnh 0/180 độ")):
    k = [x for x in sp if x[0] == h]
    cap(a, [f"đơn {x[1]}" for x in k], [sp[x]["sparrow"] for x in k], [sp[x]["nest"] for x in k], "sparrow", "v17", f"So với sparrow, {t}, 30 giây")
fig.tight_layout()
fig.savefig("results/fig/v17_dem_2412.png", dpi=130)

d = {x: xn[x]["v17"] - xn[x]["v16"] for x in xn}
x = min(d, key=lambda q: abs(d[q] - st.mean(d.values())))  # đơn có mức chênh gần trung bình nhất
bv = {c: json.loads((Path(sys.argv[1]) / f"ra_{x}_{c}_1.json").read_text(encoding="utf-8")) for c in ("v16", "v17")}
dai = max(b["length"] for b in bv.values())
fig, truc = plt.subplots(2, 1, figsize=(13, 2 * 13 * bv["v16"]["W"] / dai + 1.3))
co = sorted({p["size"] for p in bv["v16"]["placements"]})
mau = dict(zip(co, ("#eb6834", XANH, "#1baf7a", "#8a63d2")))
for a, (c, ten) in zip(truc, (("v16", "Bản gộp trước"), ("v17", "v17"))):
    for p in bv[c]["placements"]:
        if "vertices" in p:
            a.add_patch(Polygon(p["vertices"], facecolor=mau[p["size"]], edgecolor="white", lw=0.4))
    a.axvline(bv[c]["length"], color="#52514e", lw=1)
    a.set(xlim=(-10, dai + 10), ylim=(-5, bv[c]["W"] + 5), aspect="equal")
    a.set_title(f"{ten}: dài {bv[c]['length'] / 1000:.3f} m, phủ {xn[x][c]:.2f}%".replace(".", ","), loc="left", fontsize=11)
    a.axis("off")
fig.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=mau[c], label=f"Cỡ {c}") for c in co], loc="lower center", ncol=4, frameon=False)
fig.suptitle(f"Đơn {x}: mức chênh gần trung bình nhất trong 24 đơn", x=0.02, ha="left")
fig.tight_layout(rect=(0, 0.05, 1, 0.98))
fig.savefig("results/fig/v17_dem_2412_xep.png", dpi=130)
