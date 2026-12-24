"""Hình: lợi ích của khe 0,5 mm / mảnh khuất, và số vải của ba cách chia đơn. uv run --with matplotlib python results/dem_2312/ve_tuy_chon.py"""
import csv
import re
import statistics as s

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

vn = lambda x, n=2: f"{x:+.{n}f}".replace(".", ",").replace("-", "−")
r = {}
for x in csv.DictReader(open("results/so_do_tuy_chon_moi16_30s.csv", encoding="utf-8")):
    r.setdefault(x["cau_hinh"], {})[x["don"]] = float(x["do_phu"])
fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.6), facecolor="#fcfcfb")
ten = [("khe05", "Khe 0,5 mm"), ("ca_hai", "Cả hai"), ("khuat", "Mảnh nhỏ khác chiều")][::-1]
for y, (k, t) in enumerate(ten):
    d = [r[k][o] - r["goc"][o] for o in r["goc"]]
    m, se = s.mean(d), s.stdev(d) / len(d) ** 0.5
    a.barh(y, m, height=0.45, color="#2a78d6", zorder=2)
    a.plot([m - se, m + se], [y, y], color="#0b0b0b", lw=2, zorder=3)
    a.text(max(m + se, 0) + 0.03, y, f"{vn(m)} ± {vn(se)[1:]}", va="center", fontsize=9)
a.set_yticks(range(3), [t for _, t in ten])
a.set_xlim(-0.35, 1.0)
a.axvline(0, color="#52514e", lw=1)
a.set_xlabel("Độ phủ so với hiện nay (điểm %), vạch đen = sai số chuẩn", color="#52514e")
a.set_title("Tùy chọn theo xưởng: 16 đơn mới, 30 giây", loc="left", fontsize=11)
# Lần 1: ghép cỡ (2 bản vẽ), khổ 1500. Lần 2: công cụ đầy đủ, ba khổ, có xét mỗi cỡ một bản riêng.
moi = [eval(x) for x in re.findall(r"^\{.*\}$", open("results/dem_2312/ke_hoach_lan2.log", encoding="utf-8").read(), re.M)]
cu = [eval(x) for x in re.findall(r"^\{.*\}$", open("results/dem_2312/ke_hoach_lan1.log", encoding="utf-8").read(), re.M)]
cot = [("Ghép cỡ tùy ý, khổ 1500 (trung bình)", "#b9b7ae", [c["ghep_1500_tb"] for c in cu]),
       ("Mỗi cỡ một bản vẽ, khổ 1500", "#eda100", [c["rieng_tung_co"] for c in cu]),
       ("Công cụ chọn (3 khổ)", "#2a78d6", [m["ba_kho_tot"] for m in moi])]
for i, (t, mau, v) in enumerate(cot):
    p = [100 * (x / g - 1) for x, g in zip(v, cot[0][2])]
    if i:
        b.barh([y - (i - 1.5) * 0.36 for y in range(3)], p, height=0.32, color=mau, label=t, zorder=2)
        for y, q in enumerate(p):
            b.text(q - 0.05, y - (i - 1.5) * 0.36, vn(q, 1) + "%", va="center", ha="right", fontsize=9)
    print(t, [round(x, 1) for x in v], [round(x, 2) for x in p])
b.axvline(0, color="#52514e", lw=1)
b.set_yticks(range(3), [f"đề {c['de']}" for c in cu])
b.set_xlim(-3.8, 0.2)
b.set_xlabel("Lượng vải so với ghép cỡ tùy ý trên khổ 1500 (%)", color="#52514e")
b.set_title("Kế hoạch cắt 560 quần: càng âm càng ít vải", loc="left", fontsize=11)
b.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
for ax in (a, b):
    ax.set_facecolor("#fcfcfb")
    ax.grid(axis="x", color="#e1e0d9", lw=0.7, zorder=0)
    ax.tick_params(length=0, colors="#52514e")
    for sp in ax.spines.values():
        sp.set_visible(False)
fig.tight_layout()
fig.savefig("results/fig/tuy_chon_xuong.png", dpi=130)
