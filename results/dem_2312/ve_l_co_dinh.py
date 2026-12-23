"""Hình L cố định: phần L được phủ khi chỉ xếp cỡ M và khi trộn S/M/L; mỗi ô đọc một hay nhiều CSV của thu_l_co_dinh.py.

python results/dem_2312/ve_l_co_dinh.py <ra.png> "tên ô=a.csv,b.csv" ...
"""
import csv
import statistics as st
import sys

import matplotlib.pyplot as plt

cac = [x.split("=", 1) for x in sys.argv[2:]]
fig, truc = plt.subplots(1, len(cac), figsize=(7.4 * len(cac), 8.6), sharex=True, squeeze=False)
for ax, (ten_o, tep) in zip(truc[0], cac):
    r: dict[tuple[str, float], dict[str, float]] = {}
    for d in (x for t in tep.split(",") for x in csv.DictReader(open(t, encoding="utf-8"))):
        r.setdefault((d["de"], float(d["L"])), {})[d["cach"]] = float(d["phu_L"])
    k = sorted((x for x in r if len(r[x]) == 2), key=lambda x: r[x]["tron_co"] - r[x]["mot_co"])
    for i, x in enumerate(k):
        ax.plot([r[x]["mot_co"], r[x]["tron_co"]], [i, i], color="#e1e0d9", lw=2, zorder=1)
    for c, mau, m, ten in (("mot_co", "#898781", "o", "Chỉ cỡ M"), ("tron_co", "#2a78d6", "D", "Trộn S, M, L")):
        v = [r[x][c] for x in k]
        ax.scatter(v, range(len(k)), color=mau, marker=m, s=46, edgecolor="white", zorder=3, label=f"{ten}: {st.mean(v):.1f}%")
    h = [r[x]["tron_co"] - r[x]["mot_co"] for x in k]
    # Sai số tính theo rập: hai mức L của cùng một rập không độc lập.
    rap = [st.mean(v for x, v in zip(k, h) if x[0] == s) for s in {x[0] for x in k}]
    se = st.stdev(rap) / len(rap) ** 0.5
    print(f"{ten_o}: {st.mean(h):+.2f} ± {se:.2f} điểm, hơn {sum(x > 0 for x in h)}/{len(h)}, tệ nhất {min(h):+.2f}")
    ax.set_yticks(range(len(k)), [f"rập {a}, L = {b / 1000:.0f} m" for a, b in k])
    ax.set_title(f"{ten_o}\ntrộn cỡ hơn {st.mean(h):.2f} ± {se:.2f} điểm".replace(".", ","), fontsize=11)
    ax.set_xlabel("Phần diện tích của L được phủ (%)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.15), ncol=2, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(sys.argv[1], dpi=130)
