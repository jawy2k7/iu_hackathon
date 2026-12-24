"""Vẽ chênh lệch độ phủ (mới − gốc) từng đơn "kiem", ở 75 s và 290 s.

Chạy từ gốc repo: uv run --with matplotlib python results/dem_2312/ve_kiem.py
"""
import csv
import statistics as s

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

vn = lambda x, n=2: f"{x:+.{n}f}".replace(".", ",").replace("-", "−")
fig, axs = plt.subplots(1, 2, figsize=(11, 4.6), sharex=True, sharey=True, facecolor="#fcfcfb")
for ax, (t, seeds) in zip(axs, ((75, "2 lần chạy mỗi đơn"), (290, "1 lần chạy mỗi đơn"))):
    with open(f"results/so_do_moi_bo_kiem_{t}s.csv", encoding="utf-8") as f:
        d = {(r["don"], r["seed"], r["cau_hinh"]): float(r["do_phu"]) for r in csv.DictReader(f)}
    don = sorted({k[0] for k in d}, reverse=True)
    lech = [[d[o, sd, "moi"] - v for (oo, sd, c), v in d.items() if oo == o and c == "goc"] for o in don]
    tb = [s.mean(v) for v in lech]
    ax.set_facecolor("#fcfcfb")
    ax.barh(range(len(don)), tb, height=0.45, color="#2a78d6", zorder=2)
    for y, v in enumerate(lech):
        if len(v) > 1:
            ax.plot(v, [y] * len(v), "o", ms=8, color="#0b0b0b", mec="#fcfcfb", mew=1.5, zorder=3)
        x = max(v + [0]) if tb[y] >= 0 else min(v + [0])
        ax.text(x + (0.07 if tb[y] >= 0 else -0.07), y, vn(tb[y]), va="center",
                ha="left" if tb[y] >= 0 else "right", color="#0b0b0b", fontsize=9)
    ax.axvline(0, color="#52514e", lw=1, zorder=1)
    ax.set_yticks(range(len(don)), [f"đơn {o}" for o in don])
    ax.set_xlim(-1.4, 1.8)
    ax.grid(axis="x", color="#e1e0d9", lw=0.7, zorder=0)
    ax.tick_params(length=0, colors="#52514e")
    for sp in ax.spines.values():
        sp.set_visible(False)
    se = s.stdev(tb) / len(tb) ** 0.5
    ax.set_title(f"{t} giây, {seeds}\nTrung bình {vn(s.mean(tb))} ± {vn(se)[1:]} điểm %", loc="left", fontsize=11, color="#0b0b0b")
    ax.set_xlabel("Độ phủ mới − gốc (điểm %)", color="#52514e")
fig.text(0.01, 0.01, "Thanh = trung bình của đơn; chấm đen = từng lần chạy (75 giây). ± là sai số chuẩn giữa 8 đơn.", fontsize=9, color="#52514e")
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig("results/fig/moi_bo_kiem.png", dpi=130)
