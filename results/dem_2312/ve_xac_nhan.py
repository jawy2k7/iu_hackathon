"""Hình xác nhận 24 đơn (30 s, 8 luồng): chênh độ phủ so với bản gốc, từng đơn và trung bình ± 2 sai số chuẩn."""
import csv
import statistics as st

import matplotlib.pyplot as plt

r: dict[str, dict[str, float]] = {}
for d in csv.DictReader(open("results/so_do_moi_bo_xac_nhan_30s.csv", encoding="utf-8")):
    r.setdefault(d["don"], {})[d["cau_hinh"]] = float(d["do_phu"])
ten = {"v8": "Thuật toán mới", "pgo": "Thuật toán mới\n+ PGO", "pgo2800": "Thuật toán mới\n+ PGO + khối 2800 mm"}
fig, ax = plt.subplots(figsize=(8, 4.5))
for i, (k, n) in enumerate(ten.items()):
    x = [v[k] - v["goc"] for v in r.values()]
    tb, se = st.mean(x), st.stdev(x) / len(x) ** 0.5
    ax.scatter([i + (j % 5 - 2) * 0.04 for j in range(len(x))], x, s=22, color="#9ec5f4", zorder=2)
    ax.errorbar(i + 0.2, tb, yerr=2 * se, fmt="o", ms=8, color="#184f95", capsize=4, zorder=3)
    ax.text(i + 0.26, tb, f"{tb:+.2f} ± {se:.2f}", va="center", color="#0b0b0b")
    print(k, round(tb, 3), round(se, 3), len(x))
ax.axhline(0, color="#898781", lw=1)
ax.set_xticks(range(3), list(ten.values()))
ax.set_xlim(-0.4, 2.8)
ax.set_ylabel("Chênh độ phủ so với bản gốc (điểm %)")
ax.set_title("24 đơn xác nhận, 30 giây: mức lợi nhỏ, chỉ PGO nhích thêm")
ax.spines[["top", "right"]].set_visible(False)
ax.grid(axis="y", color="#e1e0d9", lw=0.6)
fig.text(0.01, 0.01, "Chấm nhạt: từng đơn. Chấm đậm: trung bình, vạch ± 2 sai số chuẩn; số ghi ± 1 sai số chuẩn.", fontsize=8, color="#52514e")
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig("results/fig/moi_bo_xac_nhan_30s.png", dpi=130)
