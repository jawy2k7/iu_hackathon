import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np, pandas as pd
TEXT, TEXT2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
POS, NEG = "#257de0", "#ec4647"
plt.rcParams.update({"font.size": 9, "text.color": TEXT, "axes.labelcolor": TEXT2, "xtick.color": TEXT2, "ytick.color": TEXT2,
    "axes.edgecolor": BASE, "axes.spines.top": False, "axes.spines.right": False, "axes.titlesize": 9.5,
    "axes.titlelocation": "left", "savefig.facecolor": "white", "savefig.dpi": 150})
m = pd.read_csv("master_y.csv")
n, t, b = m.n_k_angles_g0, m.t_k_angles_g0, m.n_k_nogls
vn = lambda x, nd=1: f"{x:.{nd}f}".replace(".", ",")
fig, axs = plt.subplots(1, 4, figsize=(14, 3.6))
ax = axs[0]
ax.hist(m.util * 100, bins=30, color=POS, edgecolor="white", lw=0.6)
md = m.util.median() * 100
ax.axvline(md, color=TEXT, lw=1, ls="--"); ax.text(md, ax.get_ylim()[1] * 0.95, f" trung vị {vn(md)} %", fontsize=8, va="top")
ax.set_title("Dùng vải mỗi đề (%)"); ax.set_ylabel("số đề"); ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax = axs[1]
g = (m.n_ub - n).value_counts().sort_index()
ax.bar(g.index, g.values, color=POS, width=0.7)
for x, v in zip(g.index, g.values): ax.text(x, v + 4, str(v), ha="center", fontsize=7.5)
ax.set_title("Còn thiếu bao nhiêu bộ so với cận"); ax.set_xlabel("cận − n (bộ)"); ax.set_xticks(g.index)
ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax = axs[2]
d = (n - b).value_counts().sort_index()
ax.bar(d.index, d.values, color=[NEG if k < 0 else ("#c2c2c2" if k == 0 else POS) for k in d.index], width=0.7)
for x, v in zip(d.index, d.values): ax.text(x, v + 8, str(v), ha="center", fontsize=7.5)
ax.set_xticks(d.index, [f"{k:+d}".replace("-", "−") if k else "0" for k in d.index])
ax.set_title("Hơn / kém mốc nogls từng đề (bộ)"); ax.set_xlabel("angles-g0 − nogls"); ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax = axs[3]
ax.hist(t, bins=np.arange(94, 103.5, 0.25), color=POS, edgecolor="white", lw=0.4)
ax.axvline(100, color=TEXT2, lw=1, ls="--"); ax.text(100.1, ax.get_ylim()[1] * 0.9, "100 s", fontsize=7.5, color=TEXT2)
ax.axvline(105, color=NEG, lw=1, ls=":"); ax.text(104.9, ax.get_ylim()[1] * 0.9, "105 s ", fontsize=7.5, color=NEG, ha="right")
ax.set_title(f"Thời gian mỗi đề: max {vn(t.max())} s, {int((t > 100).sum())} đề > 100 s"); ax.set_xlabel("giây")
ax.grid(axis="y", color=GRID, lw=0.6); ax.set_axisbelow(True)
fig.suptitle("angles-g0 trên Kaggle 1000 đề × 105 s: 18,16 bộ/đề, Σn/Σcận 82,0 %, 0 lỗi verifier", x=0.01, ha="left", fontsize=11)
fig.text(0.01, 0.01, "Cấu hình: --portfolio on --gls-share 0 --ml-oof (nhánh cloud-angles). Giới hạn BTC 120 s/đề; ngưỡng max của quy trình đo 105 s.",
         fontsize=7.5, color=TEXT2)
fig.tight_layout(rect=(0, 0.05, 1, 0.93))
fig.savefig("/Users/macc/hackathon/eda/chi_so_angles_g0.png"); print("ok")
