"""Vẽ số liệu thử của web: hiệu suất từng đơn theo ba chế độ hướng, và phần tăng khi tính lâu hơn.

    uv run --with matplotlib python -m tro_ly.ve_do_web ../results/fig/do_web_chung_ket.png
"""
from __future__ import annotations

import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from tro_ly.so_lieu import TEN_HUONG  # noqa: E402
from tro_ly.thu_nghiem import IT_NHAT, LAU, MAC_DINH, _dat, doc  # noqa: E402

MAU = {"mot_chieu": "#257de0", "moi_bo": "#f47230", "tu_do": "#00b894"}
CHU, PHU, NEN = "#1f1f1e", "#6b6a66", "#fcfcfb"


def main() -> None:
    bang = {(d["de"], d["huong"], (d["giay_moi_so_do"], d["so_lan"]), d["seed"]): float(d["hieu_suat_pct"]) for d in doc() if _dat(d)}
    de = sorted({k[0] for k in bang}, key=lambda t: max(v for k, v in bang.items() if k[0] == t))
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": CHU, "axes.labelcolor": PHU, "xtick.color": PHU, "ytick.color": CHU, "font.size": 9})
    du = all(sum((t, h, LAU, "1") in bang for t in de) >= IT_NHAT for h in TEN_HUONG)  # lượt tính lâu chưa đo đủ thì chỉ vẽ khung trái
    fig, o = plt.subplots(1, 1 + du, figsize=(11 if du else 8, 5.4), sharey=True, squeeze=False, facecolor=NEN, gridspec_kw={"width_ratios": [3, 2][:1 + du], "wspace": 0.06})
    a, b = o[0][0], o[0][-1]
    for i, t in enumerate(de):
        for j, h in enumerate(TEN_HUONG):
            y = i + (j - 1) * 0.24
            x = [v for (d, k, m, _), v in bang.items() if (d, k, m) == (t, h, MAC_DINH)]
            if x:
                a.plot([min(x), max(x)], [y, y], color=MAU[h], lw=2, solid_capstyle="round")
                a.scatter(x, [y] * len(x), s=34, color=MAU[h], edgecolor=NEN, lw=1, zorder=3, label=TEN_HUONG[h] if i == len(de) - 1 else None)
            if du and (n := bang.get((t, h, MAC_DINH, "1"))) and (l := bang.get((t, h, LAU, "1"))):
                b.barh(y, l - n, height=0.2, color=MAU[h])
    a.set_yticks(range(len(de)), de)
    a.set_xlabel("Hiệu suất cả đơn (%), mỗi chấm là một lần chạy")
    a.set_title(f"Mức điền sẵn: {MAC_DINH[0]} giây mỗi sơ đồ, {MAC_DINH[1]} lượt tính", loc="left", fontsize=10)
    if du:
        b.set_xlabel("Điểm phần trăm tăng thêm")
        b.set_title(f"Tính lâu hơn: {LAU[0]} giây, {LAU[1]} lượt tính", loc="left", fontsize=10)
        b.axvline(0, color=PHU, lw=0.8)
    for t in o[0]:
        t.set_facecolor(NEN)
        t.grid(axis="x", color="#e6e5e1", lw=0.8)
        t.set_axisbelow(True)
        t.tick_params(length=0)
        for c in t.spines.values():
            c.set_visible(False)
    a.legend(loc="lower center", bbox_to_anchor=(0.5, 1.07), ncol=3, frameon=False)
    fig.savefig(sys.argv[1], dpi=170, bbox_inches="tight", facecolor=NEN)


if __name__ == "__main__":
    main()
