"""Vẽ bộ hình chuẩn cho báo cáo so sánh benchmark: mốc so với một hay nhiều bản thử (luật trong scripts/QUY_TRINH_DO.md).

Ba ô trong một ảnh PNG:
  1. Δ bộ/đề so với mốc, có khoảng tin cậy 95 % và vạch ngưỡng đổi mặc định;
  2. số đề hơn / kém so với mốc (không tính đề bằng nhau);
  3. thời gian chạy: trung vị, P99, lớn nhất, có vạch 100 s.

Chạy (matplotlib không nằm trong phụ thuộc mặc định):
  uv run --with matplotlib python scripts/plot_compare.py results/kaggle_nogls_1000.csv a.csv b.csv \\
      --labels nogls,a,b --out results/fig/so_sanh.png [--bo results/eval_files.txt] [--nguong 0.03]
"""
from __future__ import annotations

import argparse
import csv
import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402

# bảng màu chuẩn đã kiểm (dataviz reference palette, nền sáng)
TEXT, TEXT2, GRID = "#191919", "#666666", "#e5e5e5"
POS, NEG = "#257de0", "#ec4647"  # cặp phân kỳ xanh <-> đỏ
SEQ = ("#84b9f3", "#257de0", "#0f4a96")  # dải xanh có thứ tự: trung vị, P99, lớn nhất


def load(path: str) -> dict[str, dict]:
    """Đọc CSV của scripts/benchmark.py thành {tên file: dòng}."""
    with open(path, encoding="utf-8") as f:
        return {r["file"]: r for r in csv.DictReader(f)}


def read_list(path: str) -> set[str]:
    """Đọc danh sách tên file (mỗi dòng một tên, # là chú thích)."""
    with open(path, encoding="utf-8") as f:
        return {s for s in (ln.split("#")[0].strip() for ln in f) if s}


def vn(x: float, nd: int = 3, sign: bool = True) -> str:
    """Số kiểu Việt Nam: dấu phẩy thập phân."""
    return (f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}").replace(".", ",").replace("-", "−")


def pct(v: list[float], q: float) -> float:
    s = sorted(v)
    return s[min(len(s) - 1, int(q * len(s)))]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("cands", nargs="+")
    ap.add_argument("--labels", default="", help="tên hiển thị, mốc trước, cách nhau bằng dấu phẩy")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bo", action="append", default=[], help="danh sách file cần bỏ (chỉ vẽ đề sạch)")
    ap.add_argument("--nguong", type=float, default=0.03, help="ngưỡng Δ bộ/đề để đổi mặc định")
    ap.add_argument("--title", default="")
    a = ap.parse_args(argv)

    paths = [a.base] + a.cands
    labels = a.labels.split(",") if a.labels else [os.path.basename(os.path.dirname(p)) or p for p in paths]
    assert len(labels) == len(paths), "--labels phải có đúng một tên cho mốc và mỗi bản thử"
    data = [load(p) for p in paths]
    bo: set[str] = set().union(*(read_list(p) for p in a.bo)) if a.bo else set()
    common = sorted(set.intersection(*(set(d) for d in data)) - bo)
    N = len(common)
    base = data[0]

    rows = []  # (tên, Δ tb, nửa khoảng 95 %, hơn, kém, bằng)
    for lab, d in zip(labels[1:], data[1:]):
        dd = [int(d[f]["n"]) - int(base[f]["n"]) for f in common]
        m = sum(dd) / N
        sd = math.sqrt(sum((x - m) ** 2 for x in dd) / max(1, N - 1))
        rows.append((lab, m, 1.96 * sd / math.sqrt(N), sum(x > 0 for x in dd), sum(x < 0 for x in dd),
                     sum(x == 0 for x in dd)))

    k = len(rows)
    plt.rcParams.update({"font.size": 9, "text.color": TEXT, "axes.labelcolor": TEXT2,
                         "xtick.color": TEXT2, "ytick.color": TEXT, "axes.edgecolor": GRID})
    fig, ax = plt.subplots(1, 3, figsize=(13, 1.9 + 0.42 * (k + 1)), gridspec_kw={"width_ratios": [1.2, 1.1, 1.2]})
    y = list(range(k))[::-1]

    # ô 1: Δ bộ/đề
    a1 = ax[0]
    for yi, (lab, m, ci, *_rest) in zip(y, rows):
        a1.barh(yi, m, height=0.5, color=POS if m >= 0 else NEG)
        a1.errorbar(m, yi, xerr=ci, fmt="none", ecolor=TEXT, elinewidth=1, capsize=3)
        a1.text(m + (ci if m >= 0 else -ci) + (0.004 if m >= 0 else -0.004), yi, vn(m),
                va="center", ha="left" if m >= 0 else "right", color=TEXT)
    a1.axvline(0, color=TEXT, lw=0.8)
    a1.axvline(a.nguong, color=TEXT2, lw=1, ls="--")
    a1.text(a.nguong, -0.55, f" ngưỡng {vn(a.nguong, 2)}", color=TEXT2, va="bottom", ha="left", fontsize=8)
    lo = min(0.0, min(r[1] - r[2] for r in rows))
    hi = max(a.nguong, max(r[1] + r[2] for r in rows))
    pad = 0.3 * (hi - lo)
    a1.set_xlim(lo - 1.6 * pad, hi + pad)
    a1.set_title("Δ bộ/đề so với mốc (khoảng tin cậy 95 %)", loc="left", fontsize=10)

    # ô 2: số đề hơn / kém
    a2 = ax[1]
    mx = max(max(r[3], r[4]) for r in rows) or 1
    for yi, (lab, _m, _ci, hon, kem, bang) in zip(y, rows):
        a2.barh(yi, hon, height=0.5, color=POS)
        a2.barh(yi, -kem, height=0.5, color=NEG)
        a2.text(hon + mx * 0.03, yi, str(hon), va="center", ha="left")
        a2.text(-kem - mx * 0.03, yi, str(kem), va="center", ha="right")
        a2.text(1.0, yi, f"  bằng {bang}", transform=a2.get_yaxis_transform(), va="center", ha="left",
                color=TEXT2, fontsize=8)
    a2.axvline(0, color=TEXT, lw=0.8)
    a2.set_xlim(-mx * 1.35, mx * 1.35)
    a2.set_title("Số đề kém (đỏ) / hơn (xanh) so với mốc", loc="left", fontsize=10)

    # ô 3: thời gian, gồm cả mốc
    a3 = ax[2]
    yt = list(range(k + 1))[::-1]
    for yi, lab, d in zip(yt, labels, data):
        t = [float(d[f]["time_s"]) for f in common]
        vals = (pct(t, 0.5), pct(t, 0.99), max(t))
        for v, c, name in zip(vals, SEQ, ("trung vị", "P99", "lớn nhất")):
            a3.plot(v, yi, "o", ms=7, color=c, mec="white", mew=1.2, label=name if yi == yt[0] else None)
        over = sum(x > 100 for x in t)
        a3.text(1.0, yi, f"  >100 s: {over}", transform=a3.get_yaxis_transform(), va="center", ha="left",
                color=TEXT if over else TEXT2, fontsize=8)
    a3.axvline(100, color=TEXT2, lw=1, ls="--")
    a3.set_yticks(yt, [f"{labels[0]} (mốc)"] + labels[1:])
    a3.legend(loc="upper center", fontsize=8, frameon=False, ncol=3, bbox_to_anchor=(0.5, -0.6 / (k + 2) - 0.04))
    a3.set_title("Thời gian chạy (giây mỗi đề)", loc="left", fontsize=10)

    comma = matplotlib.ticker.FuncFormatter(lambda v, _p: f"{v:g}".replace(".", ",").replace("-", "−"))
    for i, axx in enumerate(ax):
        axx.xaxis.set_major_formatter(comma)
        axx.grid(axis="x", color=GRID, lw=0.6)
        axx.set_axisbelow(True)
        for s in ("top", "right", "left"):
            axx.spines[s].set_visible(False)
        axx.tick_params(axis="y", length=0)
        if i < 2:
            axx.set_yticks(y, [r[0] for r in rows])
            axx.set_ylim(-0.6, k - 0.4)
    a3.set_ylim(-0.6, k + 0.6)

    sach = f", bỏ {len(bo)} đề đã dùng để tinh chỉnh" if bo else ""
    fig.suptitle(a.title or f"So với mốc {labels[0]}: {N} đề chung{sach}", x=0.01, ha="left", fontsize=11,
                 fontweight="bold")
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    fig.savefig(a.out, dpi=150, facecolor="white")
    print(f"đã ghi {a.out}: {N} đề, {k} bản thử")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
