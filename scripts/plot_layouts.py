"""Vẽ sơ đồ xếp THẬT trên tấm vải của bản mốc và các bản thử, cạnh nhau, ra một ảnh PNG.

Dùng cho báo cáo hiệu quả (luật "báo cáo có hình", scripts/QUY_TRINH_DO.md): bên cạnh hình số liệu
của plot_compare.py, phải có hình sơ đồ cắt thật để người đọc thấy bản thử xếp khác mốc ở đâu.

Chạy (CSV do scripts/benchmark.py ghi; file kết quả lấy ở <thư mục CSV>/outputs/<tên CSV>/<đề>.out.json):
    uv run --with matplotlib python scripts/plot_layouts.py results/val100_nogls.csv results/val100_x.csv \
        --labels "nogls,x" --out results/fig/val100_x_xep.png [--files set_000502,set_000285] [--data ../ITHackathon/train]

Không có --files thì tự chọn tối đa 3 đề: bản thử cuối hơn mốc nhiều nhất, kém mốc nhiều nhất, và một đề bằng mốc.
Mỗi bộ một màu; mảnh thuộc bộ bị verifier loại thì viền đỏ.
"""
from __future__ import annotations

import argparse
import colorsys
import csv
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.verifier import load_problem, verify  # noqa: E402

TEXT, MUTED, FABRIC, BAD = "#191919", "#666666", "#f6f3ea", "#ec4647"


def _color(set_id) -> tuple:
    """Màu nền và viền cho một bộ (góc vàng để các bộ cạnh nhau khác màu)."""
    h = ((set_id if isinstance(set_id, int) else 0) * 137.508 % 360) / 360
    return colorsys.hls_to_rgb(h, 0.74, 0.50), colorsys.hls_to_rgb(h, 0.32, 0.50)


def _vn(x: float, nd: int = 1) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def _rows(path: str) -> dict[str, dict]:
    with open(path, encoding="utf-8") as f:
        return {r["file"]: r for r in csv.DictReader(f)}


def _out_path(csv_path: str, name: str) -> str:
    stem = os.path.splitext(os.path.basename(csv_path))[0]
    return os.path.join(os.path.dirname(os.path.abspath(csv_path)), "outputs", stem, name + ".out.json")


def pick_files(csvs: list[str], k: int = 3) -> list[str]:
    """Đề bản thử cuối hơn mốc nhiều nhất, kém nhiều nhất, và một đề bằng mốc (có đủ file kết quả)."""
    base, cand = _rows(csvs[0]), _rows(csvs[-1])
    ok = [f for f in base if f in cand and all(os.path.exists(_out_path(c, f)) for c in csvs)]
    if not ok:
        return []
    d = sorted(ok, key=lambda f: (int(cand[f]["n"]) - int(base[f]["n"]), f))
    tie = [f for f in d if cand[f]["n"] == base[f]["n"]]
    picks = [d[-1], d[0]] + ([tie[len(tie) // 2]] if tie else [])
    return list(dict.fromkeys(picks))[:k]


def draw(ax, inp: dict, out: dict, title: str) -> dict:
    L, W, types = load_problem(inp)
    rep = verify(inp, out)
    bad = set(rep["bad_placements"]) | {i for i, p in enumerate(out.get("placements", []))
                                         if isinstance(p, dict) and p.get("set_id") in set(rep["bad_sets"])}
    ax.add_patch(Rectangle((0, 0), L, W, facecolor=FABRIC, edgecolor=TEXT, lw=0.8))
    for i, p in enumerate(out.get("placements", [])):
        t = types.get(p.get("piece_id")) if isinstance(p, dict) else None
        if t is None:
            continue
        fc, ec = _color(p.get("set_id"))
        lw = 0.35
        if i in bad:
            ec, lw = BAD, 1.0
        if t.pts is not None and isinstance(p.get("vertices"), list):
            ax.add_patch(Polygon(p["vertices"], closed=True, facecolor=fc, edgecolor=ec, lw=lw))
        elif t.radius is not None and isinstance(p.get("center"), list):
            ax.add_patch(Circle(p["center"], t.radius, facecolor=fc, edgecolor=ec, lw=lw))
    ax.set_xlim(-L * 0.005, L * 1.005)
    ax.set_ylim(-W * 0.02, W * 1.02)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=9, color=TEXT, loc="left")
    return rep


def main() -> int:
    ap = argparse.ArgumentParser(description="Vẽ sơ đồ xếp thật của mốc và các bản thử, cạnh nhau")
    ap.add_argument("csv", nargs="+", help="CSV của benchmark.py: mốc trước, rồi các bản thử")
    ap.add_argument("--labels", default="", help="nhãn, cách nhau dấu phẩy")
    ap.add_argument("--files", default="", help="tên đề, cách nhau dấu phẩy (mặc định tự chọn)")
    ap.add_argument("--data", default=os.path.join(ROOT, "..", "ITHackathon", "train"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="")
    a = ap.parse_args()

    labels = a.labels.split(",") if a.labels else [os.path.splitext(os.path.basename(c))[0] for c in a.csv]
    files = [f.strip() for f in a.files.split(",") if f.strip()] or pick_files(a.csv)
    if not files:
        print("không có đề nào đủ file kết quả (results/outputs/...) cho mọi CSV", file=sys.stderr)
        return 1
    tables = [_rows(c) for c in a.csv]
    ncol, nrow = len(a.csv), len(files)
    fig, axes = plt.subplots(nrow, ncol, figsize=(6.4 * ncol, 2.15 * nrow + 0.5), dpi=150, squeeze=False)
    for r, name in enumerate(files):
        with open(os.path.join(a.data, name + ".json"), encoding="utf-8") as f:
            inp = json.load(f)
        base_n = None
        for c, (path, lab, tab) in enumerate(zip(a.csv, labels, tables)):
            op = _out_path(path, name)
            ax = axes[r][c]
            if not os.path.exists(op):
                ax.axis("off")
                ax.set_title(f"{name} · {lab}: thiếu {os.path.basename(op)}", fontsize=9, color=MUTED, loc="left")
                continue
            with open(op, encoding="utf-8") as f:
                out = json.load(f)
            row = tab.get(name, {})
            ub = row.get("n_ub", "?")
            rep = draw(ax, inp, out, "")
            delta = "" if base_n is None else f"  (Δ {rep['n'] - base_n:+d})".replace("-", "−")
            if base_n is None:
                base_n = rep["n"]
            err = "" if rep["valid"] else f"  · {len(rep['errors'])} LỖI"
            ax.set_title(f"{name} · {lab}: {rep['n']} bộ / cận trên {ub}{delta} · dùng vải "
                         f"{_vn(rep['utilization'] * 100)} %{err}", fontsize=9,
                         color=BAD if err else TEXT, loc="left")
    if a.title:
        fig.suptitle(a.title, fontsize=11, color=TEXT, x=0.01, ha="left")
    fig.text(0.01, 0.005, "Mỗi bộ một màu; viền đỏ = mảnh thuộc bộ bị verifier loại. Tấm vải 6000 × 1500 mm.",
             fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0.02, 1, 0.97 if a.title else 1))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    fig.savefig(a.out)
    print(f"đã ghi {a.out}: {nrow} đề × {ncol} bản")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
