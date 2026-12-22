"""Vẽ kết quả của do_ke_hoach.py: số lần cắt của cách thường và của công cụ (mức 1 m vải cho một lần cắt), kèm chênh vải.

Ví dụ: uv run --with matplotlib python scripts/ve_ke_hoach.py results/ke_hoach_60s_8don.csv results/ke_hoach_60s_8don.png
"""
from __future__ import annotations

import csv
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

TEN = {"le": "3 cỡ, 181 bộ", "5co": "5 cỡ, 336 bộ", "chan": "3 cỡ, 400 bộ"}
MUC, NHAT, LUOI = "#0b0b0b", "#52514e", "#e1e0d9"
THUONG, CONG_CU = "#a9a89f", "#2a78d6"


def ghi_vai(vai: float) -> str:
    """Chênh vải dạng chữ; dưới 0,05% ghi là như nhau."""
    return "vải như nhau" if abs(vai) < 0.05 else f"vải {vai:+.1f}%".replace(".", ",").replace("-", "−")


def main(vao: str, ra: str) -> None:
    """Đọc CSV, vẽ PNG."""
    nhom: dict[tuple[str, str], list[dict]] = {}
    for r in csv.DictReader(open(vao, encoding="utf-8")):
        nhom.setdefault((r["de"], r["don"]), []).append(r)
    dong = []
    for (de, don), ds in nhom.items():
        r = next(p for p in ds if p["phuong_an"] == "rieng")
        p = min((p for p in ds if p is not r), key=lambda p: float(p["tong_vai_m"]) + int(p["so_lan_cat"]))
        dong.append((f"Đề {de}, {TEN[don]}", int(r["so_lan_cat"]), int(p["so_lan_cat"]), 100 * (float(p["tong_vai_m"]) / float(r["tong_vai_m"]) - 1)))
    dong.reverse()
    fig, ax = plt.subplots(figsize=(9, 0.62 * len(dong) + 1.7), dpi=160)
    fig.patch.set_facecolor("#fcfcfb")
    ax.set_facecolor("#fcfcfb")
    for i, (_, r, p, vai) in enumerate(dong):
        ax.barh(i + 0.19, r, 0.32, color=THUONG, label="Cách thường: mỗi cỡ cắt riêng" if i == 0 else None)
        ax.barh(i - 0.19, p, 0.32, color=CONG_CU, label="Công cụ: các cỡ cắt chung" if i == 0 else None)
        ax.text(r + 0.1, i + 0.19, str(r), va="center", color=NHAT, fontsize=9)
        ax.text(p + 0.1, i - 0.19, f"{p}   ({ghi_vai(vai)})", va="center", color=MUC, fontsize=9)
    ax.set_yticks(range(len(dong)), [d[0] for d in dong], color=MUC, fontsize=9)
    ax.set_xlim(0, max(d[1] for d in dong) + 1)
    ax.set_xlabel("Số lần cắt", color=NHAT, fontsize=9)
    ax.tick_params(length=0, colors=NHAT)
    ax.xaxis.grid(True, color=LUOI, linewidth=0.8)
    ax.set_axisbelow(True)
    for c in ax.spines.values():
        c.set_visible(False)
    h, n = ax.get_legend_handles_labels()
    fig.legend(h, n, loc="upper left", bbox_to_anchor=(0.01, 0.93), ncols=2, frameon=False, fontsize=9, labelcolor=MUC)
    tb = [sum(d[k] for d in dong) / len(dong) for k in (1, 2, 3)]
    tieu_de = f"Số lần cắt giảm từ {tb[0]:.1f} còn {tb[1]:.1f}, vải {tb[2]:+.1f}% (trung bình {len(dong)} đơn)".replace(".", ",")
    fig.suptitle(tieu_de, x=0.015, ha="left", color=MUC, fontsize=12, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(ra)


if __name__ == "__main__":
    main(*sys.argv[1:3])
