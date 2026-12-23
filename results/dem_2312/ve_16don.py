"""Hình tổng kết: 16 đơn mới ở 60 s (mới − gốc) và độ phủ theo thời gian chạy.

Chạy từ gốc repo: uv run --with matplotlib python results/dem_2312/ve_16don.py
"""
import csv
import statistics as s

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def doc(p, ch):
    with open(p, encoding="utf-8") as f:
        r = [x for x in csv.DictReader(f) if x["cau_hinh"] == ch]
    return {(x["don"], x["seed"]): float(x["do_phu"]) for x in r}


def vn(x, n=2, dau=True):
    return (f"{x:+.{n}f}" if dau else f"{x:.{n}f}").replace(".", ",").replace("-", "−")


D = "results/dem_2312/"
f16 = "results/so_do_moi_bo_moi16_60s.csv"
g, m = doc(f16, "goc"), doc(f16, "moi")
don = sorted(g, key=lambda k: m[k] - g[k])
lech = [m[k] - g[k] for k in don]
fig, (a, b) = plt.subplots(1, 2, figsize=(12, 5.4), facecolor="#fcfcfb", gridspec_kw={"width_ratios": [1.25, 1]})
a.barh(range(16), lech, height=0.55, color="#2a78d6", zorder=2)
for y, v in enumerate(lech):
    a.text(v + (0.03 if v >= 0 else -0.03), y, vn(v), va="center", ha="left" if v >= 0 else "right", fontsize=9)
a.set_yticks(range(16), [f"đề {k[0]}" for k in don])
a.set_xlim(-0.8, 1.8)
a.axvline(0, color="#52514e", lw=1)
a.grid(axis="x", color="#e1e0d9", lw=0.7, zorder=0)
a.set_xlabel("Độ phủ mới − gốc (điểm %)", color="#52514e")
a.set_title(f"16 đơn chưa từng dùng, 60 giây\nTrung bình {vn(s.mean(lech))} ± {vn(s.stdev(lech) / 4, 2, False)} điểm %",
            loc="left", fontsize=11)
t = [12, 30, 75]
y = [s.mean(doc(D + "i2.csv", "v7").values()), s.mean(doc(D + "i1.csv", "v7").values()), s.mean(doc(D + "h2.csv", "nd").values())]
b.plot(t, y, "-o", color="#2a78d6", lw=2, ms=8)
for x, v in zip(t, y):
    b.annotate(f"{x} giây: {vn(v, 2, False)}%", (x, v), xytext=(8, -14), textcoords="offset points", fontsize=9)
b.set_xlim(0, 95)
b.set_ylim(80, 82)
b.grid(axis="y", color="#e1e0d9", lw=0.7)
b.set_xlabel("Thời gian chạy (giây, 8 luồng)", color="#52514e")
b.set_title("Bản mới: chạy lâu hơn được thêm rất ít\nĐộ phủ trung bình 8 đơn dùng để chỉnh (%)", loc="left", fontsize=11)
for ax in (a, b):
    ax.set_facecolor("#fcfcfb")
    ax.tick_params(length=0, colors="#52514e")
    for sp in ax.spines.values():
        sp.set_visible(False)
fig.tight_layout()
fig.savefig("results/fig/moi_bo_16don.png", dpi=130)
print(t, y)
