"""Hình 16 đơn (30 s, 8 luồng): độ phủ từng đơn của ba bản. Đọc results/so_do_moi_bo_gop_30s.csv."""
import csv
import statistics as st

import matplotlib.pyplot as plt

r: dict[str, dict[str, float]] = {}
for d in csv.DictReader(open("results/so_do_moi_bo_gop_30s.csv", encoding="utf-8")):
    r.setdefault(d["don"], {})[d["cau_hinh"]] = float(d["do_phu"])
don = sorted(r, key=lambda k: r[k]["hk"])
kieu = {"cu": ("Bản cũ", "#898781", "o"), "gop": ("Gộp, còn bật ép từng đoạn", "#eb6834", "s"), "hk": ("Bản hackathon", "#2a78d6", "D")}
fig, ax = plt.subplots(figsize=(8, 6))
for i, k in enumerate(don):
    ax.plot([r[k]["cu"], r[k]["hk"]], [i, i], color="#e1e0d9", lw=2, zorder=1)
for c, (ten, mau, m) in kieu.items():
    ax.scatter([r[k][c] for k in don], range(len(don)), color=mau, marker=m, s=42, edgecolor="white", zorder=3,
               label=f"{ten}: trung bình {st.mean(r[k][c] for k in don):.2f}%")
ax.set_yticks(range(len(don)), [f"đơn {k}" for k in don])
ax.set_xlabel("Độ phủ (%)")
ax.set_title("16 đơn, mỗi bộ một hướng, 30 giây: bản hackathon hơn bản cũ 1,47 điểm")
ax.legend(loc="upper left", frameon=False)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig("results/fig/moi_bo_gop_30s.png", dpi=130)
