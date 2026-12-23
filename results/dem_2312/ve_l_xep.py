"""Hai sơ đồ thật trên cùng khúc vải dài L: chỉ cỡ M và trộn S/M/L.

python results/dem_2312/ve_l_xep.py <nest> <đề> <L mm> <ra.png>
"""
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Patch, Polygon, Rectangle

sys.path.insert(0, ".")
from scripts.tao_don import tao_don  # noqa: E402
from src.day_l import lap_day  # noqa: E402

nest, so, L, ra = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
de = json.loads(Path(f"F:/CODING/first hackathon/ITHackathon/train/set_{so:06d}.json").read_text(encoding="utf-8-sig"))
MAU = {"S": "#eb6834", "M": "#2a78d6", "L": "#1baf7a"}
fig, truc = plt.subplots(2, 1, figsize=(12, 8.2))
for ax, (ten, co) in zip(truc, (("Chỉ cỡ M", {"M": 60}), ("Trộn S, M, L", {"S": 60, "M": 60, "L": 60}))):
    k = lap_day(tao_don(de, co, "moi_bo", L), 40, 20 if len(co) == 1 else 13, 8, nest=nest)
    for p in k["placements"]:
        ax.add_patch(Polygon(p["vertices"], facecolor=MAU[p["size"]], edgecolor="white", lw=0.5))
    ax.add_patch(Rectangle((k["length"], 0), L - k["length"], k["W"], facecolor="#f3d9d9", edgecolor="none", zorder=0))
    ax.add_patch(Rectangle((0, 0), L, k["W"], fill=False, edgecolor="#52514e", lw=1))
    bo = ", ".join(f"{n} bộ {t}" for t, n in k["bo"].items() if n)
    ax.set_title(f"{ten}: {bo}. Phủ {100 * k['phu_L']:.1f}% của L, thừa cuối {L - k['length']:.0f} mm", loc="left", fontsize=11)
    ax.set(xlim=(-20, L + 20), ylim=(-20, k["W"] + 20), aspect="equal")
    ax.axis("off")
    print(ten, bo, k["length"], k["phu_L"])
fig.legend(handles=[Patch(color=m, label=f"Cỡ {t}") for t, m in MAU.items()] + [Patch(color="#f3d9d9", label="Vải thừa cuối")],
           loc="lower center", ncol=4, frameon=False)
fig.suptitle(f"Rập {so}, vải dài cố định {L / 1000:.0f} m", x=0.02, ha="left", fontsize=13)
fig.tight_layout(rect=(0, 0.04, 1, 0.98))
fig.savefig(ra, dpi=130)
