"""Vẽ bản vẽ nhiều cỡ (kết quả của src/so_do.py): mỗi cỡ một độ đậm, mũi tên chỉ chiều của mảnh lớn.

Ví dụ: uv run --with matplotlib python scripts/ve_so_do.py don.json ra1.json ra2.json --labels "Mỗi bộ,Tự do" --out hinh.png
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon, Rectangle

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.so_do import _loai_manh  # noqa: E402
from src.verifier import fit_rigid  # noqa: E402

MAU = ["#a9cdf6", "#5b9fe8", "#1f66bd", "#0d3a73", "#f0a35e", "#8a5a2b"]


def ve(ax: Any, don: dict[str, Any], kq: dict[str, Any], tieu_de: str, dai: float) -> None:
    """Vẽ một bản vẽ lên trục ax; mọi bản dùng chung chiều dài hiển thị `dai`."""
    loai = _loai_manh(don)
    co = {c["size"]: i for i, c in enumerate(don["sizes"])}
    lon = max(t.area for t in loai.values())
    W = don["W"]
    for p in kq["placements"]:
        mau = MAU[co[p["size"]] % len(MAU)]
        t = loai[(p["size"], p["piece_id"])]
        if t.pts is None:
            ax.add_patch(Circle(p["center"], t.radius, fc=mau, ec="white", lw=0.4))
            continue
        ax.add_patch(Polygon(p["vertices"], fc=mau, ec="white", lw=0.4))
        if t.area > 0.25 * lon:
            _, _, goc = fit_rigid(t, [tuple(v) for v in p["vertices"]])
            xs, ys = [v[0] for v in p["vertices"]], [v[1] for v in p["vertices"]]
            cx, cy, r = sum(xs) / len(xs), sum(ys) / len(ys), 45
            dx, dy = r * math.cos(goc), r * math.sin(goc)
            ax.annotate("", (cx + dx, cy + dy), (cx - dx, cy - dy),
                        arrowprops={"arrowstyle": "->", "color": "white" if co[p["size"]] else "#0d3a73", "lw": 1})
    ax.add_patch(Rectangle((0, 0), kq["length"], W, fill=False, ec="#222", lw=1))
    ax.set_xlim(-10, dai + 10)
    ax.set_ylim(-10, W + 10)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"{tieu_de}: dài {kq['length']:.0f} mm, độ phủ {100 * kq['density']:.1f} %".replace(".", ","),
                 loc="left", fontsize=10)


def main() -> None:
    """Đọc đơn và các kết quả, ghi ảnh."""
    ap = argparse.ArgumentParser()
    ap.add_argument("don")
    ap.add_argument("ket_qua", nargs="+")
    ap.add_argument("--labels", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    don = json.loads(Path(a.don).read_text(encoding="utf-8"))
    kqs = [json.loads(Path(f).read_text(encoding="utf-8")) for f in a.ket_qua]
    ten = a.labels.split(",") if a.labels else [Path(f).stem for f in a.ket_qua]
    dai = max(k["length"] for k in kqs)
    cao = 11 * don["W"] / dai + 0.45
    fig, axs = plt.subplots(len(kqs), 1, figsize=(11, cao * len(kqs) + 0.4), squeeze=False, constrained_layout=True)
    for ax, k, t in zip(axs[:, 0], kqs, ten):
        ve(ax, don, k, t, dai)
    fig.legend(handles=[Rectangle((0, 0), 1, 1, fc=MAU[i % len(MAU)], label=f"Cỡ {c['size']} ({c['sets']} bộ)")
                        for i, c in enumerate(don["sizes"])], loc="outside lower left", ncols=6, frameon=False)
    fig.savefig(a.out, dpi=130)


if __name__ == "__main__":
    main()
