"""GĐ 2, bước cuối (chạy trên máy): phân tích gd2.csv của kernel Kaggle và vẽ hình.

    uv run --with matplotlib python kaggle/phan_tich_gd2.py kaggle/gd2/ket_qua \
        --out ../results/fig/giac_so_do_gd2.png --out-xep ../results/fig/giac_so_do_gd2_xep.png

Chỉ số chính: với mỗi đề, L_tot = sơ đồ ngắn nhất trong mọi lượt (mọi mức giây, mọi seed);
"dư" = dai / L_tot - 1. Lợi khi tăng giây được so theo cặp: cùng đề, cùng seed, cùng máy (một kernel).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics as st
import zipfile
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

XANH, CAM, CHU, CHU_PHU, LUOI, VIEN = "#257de0", "#f47230", "#191919", "#666666", "#e5e5e5", "#b3b3b3"
NHOM = {"rap_mau": ("áo thun mẫu, 20 tỷ lệ size", XANH), "train": ("quần (đề train), 10 đề", CAM)}


def so(x: float, k: int = 2) -> str:
    """Số kiểu Việt Nam."""
    return f"{x:.{k}f}".replace(".", ",")


def tb_se(xs: list[float]) -> tuple[float, float]:
    """Trung bình và sai số chuẩn."""
    return st.mean(xs), (st.stdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else 0.0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path, help="thư mục có gd2.csv và ra.zip")
    ap.add_argument("--de", type=Path, default=Path(__file__).resolve().parent / "gd2" / "de")
    ap.add_argument("--out", required=True)
    ap.add_argument("--out-xep", required=True)
    a = ap.parse_args()
    dong = list(csv.DictReader((a.thu_muc / "gd2.csv").open(encoding="utf-8")))
    ok = [d for d in dong if d["status"] == "ok"]
    hop_le = [d for d in ok if d["valid"] == "True"]
    print(f"{len(dong)} lượt, {len(ok)} status ok, {len(hop_le)} hợp lệ (verifier, khe 1,0005)")
    for d in dong:
        if d["status"] != "ok" or d["valid"] != "True":
            print(f"  KHÔNG ĐẠT: {d['ten']} g{d['giay']} s{d['seed']} status={d['status']} lỗi={d['so_loi']}")
    giay = sorted({int(d["giay"]) for d in dong})
    dai = {(d["ten"], int(d["giay"]), int(d["seed"])): float(d["dai"]) for d in hop_le}
    hs = {(d["ten"], int(d["giay"]), int(d["seed"])): float(d["hieu_suat"]) for d in hop_le}
    lb = {(d["ten"], int(d["giay"]), int(d["seed"])): float(d["lower_bound"]) for d in hop_le}
    nguon = {d["ten"]: d["nguon"] for d in dong}
    tot = defaultdict(lambda: math.inf)
    for (ten, _, _), v in dai.items():
        tot[ten] = min(tot[ten], v)

    print("\nDư so với sơ đồ ngắn nhất của chính đề (%), trung bình ± SE theo đề; hiệu suất TB; dài/cận diện tích")
    ve = {}
    for ng in NHOM:
        ten_nhom = sorted(t for t in tot if nguon[t] == ng)
        ve[ng] = []
        for g in giay:
            du_de = [st.mean(100 * (dai[(t, g, s)] / tot[t] - 1) for s in (1, 2, 3) if (t, g, s) in dai) for t in ten_nhom]
            hs_de = [st.mean(100 * hs[(t, g, s)] for s in (1, 2, 3) if (t, g, s) in hs) for t in ten_nhom]
            lb_de = [st.mean(dai[(t, g, s)] / lb[(t, g, s)] for s in (1, 2, 3) if (t, g, s) in dai) for t in ten_nhom]
            m, se = tb_se(du_de)
            ve[ng].append((g, m, se))
            print(f"  {ng:8} {g:3} s: dư {so(m)} ± {so(se)} %  hiệu suất {so(st.mean(hs_de))} %  "
                  f"dài/cận {so(st.mean(lb_de), 3)}")
        nhieu = [st.stdev([100 * hs[(t, g, s)] for s in (1, 2, 3)]) for t in ten_nhom for g in giay
                 if all((t, g, s) in hs for s in (1, 2, 3))]
        print(f"  {ng:8} độ lệch hiệu suất giữa 3 seed (cùng đề, cùng giây): TB {so(st.mean(nhieu))} điểm %")

    print("\nLợi theo cặp khi tăng giây (điểm % hiệu suất, cùng đề + seed): TB ± SE theo đề, số đề tốt hơn/kém hơn")
    for ng in NHOM:
        ten_nhom = sorted(t for t in tot if nguon[t] == ng)
        for g0, g1 in zip(giay, giay[1:]):
            loi = [st.mean(100 * (hs[(t, g1, s)] - hs[(t, g0, s)]) for s in (1, 2, 3)
                           if (t, g0, s) in hs and (t, g1, s) in hs) for t in ten_nhom]
            m, se = tb_se(loi)
            print(f"  {ng:8} {g0:2} -> {g1:2} s: {so(m)} ± {so(se)}  ({sum(x > 0 for x in loi)}/{sum(x < 0 for x in loi)})")

    # Hình 1: dư theo giây
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for ng, (nhan, mau) in NHOM.items():
        xs = [g for g, _, _ in ve[ng]]
        ax.errorbar(xs, [m for _, m, _ in ve[ng]], yerr=[se for _, _, se in ve[ng]], color=mau, lw=2,
                    marker="o", ms=6, capsize=3, label=nhan)
        g, m, _ = ve[ng][-1]
        ax.annotate(f"{so(m)} %", (g, m), xytext=(8, 0), textcoords="offset points", va="center",
                    fontsize=9, color=CHU)
        g, m, _ = ve[ng][0]
        ax.annotate(f"{so(m)} %", (g, m), xytext=(-8, 0), textcoords="offset points", va="center", ha="right",
                    fontsize=9, color=CHU)
    ax.set_xscale("log")
    ax.set_xticks(giay)
    ax.set_xticklabels([f"{g} s\n({so(g * 30 / 60, 0 if g * 30 % 60 == 0 else 1)} phút / 30 lượt)" for g in giay])
    ax.set_xlim(giay[0] / 1.35, giay[-1] * 1.35)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("dài hơn sơ đồ ngắn nhất (%)", color=CHU_PHU, fontsize=9)
    ax.grid(axis="y", color=LUOI, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(VIEN)
    ax.tick_params(colors=CHU_PHU, labelsize=8)
    ax.legend(loc="upper right", frameon=False, fontsize=9)
    ax.set_title("nest --grain --gap 1.0005 trên Kaggle (4 luồng): thời gian giác mỗi sơ đồ và chiều dài",
                 loc="left", fontsize=10, color=CHU)
    fig.tight_layout()
    fig.savefig(a.out, dpi=150, facecolor="white")
    print(f"\nĐã ghi {a.out}")

    # Hình 2: sơ đồ xếp thật, giây ít nhất và nhiều nhất, seed 1
    chon = ["ao_1-0-4-1", "quan_000000"]
    fig, axs = plt.subplots(len(chon), 2, figsize=(12, 6.4))
    with zipfile.ZipFile(a.thu_muc / "ra.zip") as zf:
        for hang, ten in zip(axs, chon):
            de = json.loads((a.de / f"{ten}.json").read_text(encoding="utf-8"))
            dai_max = max(dai[(ten, g, 1)] for g in (giay[0], giay[-1]))
            for ax, g in zip(hang, (giay[0], giay[-1])):
                out = json.loads(zf.read(f"{ten}_g{g}_s1.json"))
                mau = NHOM[nguon[ten]][1]
                for p in out["placements"]:
                    ax.add_patch(Polygon(p["vertices"], closed=True, facecolor=mau, edgecolor="white", lw=0.5))
                L = dai[(ten, g, 1)]
                ax.add_patch(Polygon([(0, 0), (L, 0), (L, de["W"]), (0, de["W"])], closed=True, fill=False,
                                     edgecolor=CHU_PHU, lw=0.8))
                ax.set_title(f"{ten}, {g} s: dài {so(L / 1000, 3)} m, hiệu suất {so(100 * hs[(ten, g, 1)], 1)} %",
                             loc="left", fontsize=9, color=CHU)
                ax.set_xlim(-20, dai_max + 20)
                ax.set_ylim(-20, de["W"] + 20)
                ax.set_aspect("equal")
                ax.axis("off")
    fig.suptitle("Sơ đồ thật, seed 1: ít giây nhất (trái) và nhiều giây nhất (phải)", x=0.01, ha="left",
                 fontsize=11, color=CHU)
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    fig.savefig(a.out_xep, dpi=150, facecolor="white")
    print(f"Đã ghi {a.out_xep}")


if __name__ == "__main__":
    main()
