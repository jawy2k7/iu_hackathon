"""Đặc trưng của một đề để mô hình dự đoán số bộ (thành phần AI "vai trò 1").

Chỉ dùng hình học rẻ (bao lồi, hình chữ nhật bao nhỏ nhất), mỗi đề < 50 ms.
Đặc trưng tĩnh: tính từ đề. Đặc trưng lúc chạy (n_il, t_il): lấy từ lượt BLF xen kẽ của solver.

Chạy thử:
    uv run python -m src.features ../ITHackathon/train/set_000000.json
"""
from __future__ import annotations

import math
import sys

import numpy as np

from src import geometry as G
from src.placer import upper_bound
from src.verifier import PieceType

GAP = 1.001  # khe solver dùng khi xếp (để n_ub khớp với solve_layout)

# Thứ tự cột cố định (mô hình và bảng CSV dùng đúng thứ tự này)
STATIC_NAMES = [
    "n_ub", "ub_real", "ub_frac", "n_types", "pieces_per_set", "set_area_frac",
    "big_area_frac", "area_ratio_max_min", "max_diam_L", "max_diam_W", "max_minwidth_W",
    "max_h0_W", "convexity_wmean", "convexity_min", "rect_wmean", "rect_min",
    "aspect_wmean", "aspect_max", "verts_total", "verts_max", "has_circle", "circle_area_frac",
    "perim_area_ratio",
]
RUNTIME_NAMES = ["n_il", "il_ratio", "t_il"]


def _hull_stats(pts: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    """Trả về (diện tích bao lồi, đường kính, bề rộng nhỏ nhất, diện tích hình chữ nhật bao nhỏ nhất).

    Hình chữ nhật bao nhỏ nhất có một cạnh trùng một cạnh bao lồi (tính vector hóa bằng numpy).
    """
    hull = G.convex_hull(pts)
    if len(hull) < 3:
        return 0.0, 0.0, 0.0, 0.0
    h = np.asarray(hull, dtype=np.float64)
    hull_area = abs(G.polygon_area(hull))
    e = np.roll(h, -1, axis=0) - h
    ln = np.hypot(e[:, 0], e[:, 1])
    keep = ln > 1e-12
    u = e[keep] / ln[keep, None]                       # hướng các cạnh (k, 2)
    a = h @ u.T                                         # chiếu lên hướng cạnh (m, k)
    b = h @ np.stack([-u[:, 1], u[:, 0]], axis=1).T     # chiếu lên pháp tuyến (m, k)
    wa = a.max(0) - a.min(0)
    wb = b.max(0) - b.min(0)
    rect = float((wa * wb).min())
    min_width = float(wb.min())
    d = h[:, None, :] - h[None, :, :]
    diam = float(np.sqrt((d ** 2).sum(-1)).max())
    return hull_area, diam, min_width, rect


def static_features(L: float, W: float, types: list[PieceType]) -> dict[str, float]:
    """Đặc trưng tĩnh của đề (không chạy solver).

    >>> f = static_features(100.0, 50.0, [PieceType("a", 2, pts=[(0, 0), (10, 0), (10, 5), (0, 5)])])
    >>> f["n_ub"], f["pieces_per_set"], round(f["rect_wmean"], 3)
    (39.0, 2.0, 1.0)
    """
    gap = GAP
    r = gap / 2.0
    per_set = 0.0
    areas, conv, rect, aspect, weights, perim = [], [], [], [], [], 0.0
    max_diam = max_minw = max_h0 = 0.0
    verts_total = verts_max = 0
    circle_area = 0.0
    for t in types:
        q = t.quantity
        if t.pts is None:
            a = math.pi * t.radius ** 2
            per_set += q * math.pi * (t.radius + r) ** 2
            circle_area += q * a
            areas.append(a)
            conv.append(1.0)
            rect.append(math.pi / 4)
            aspect.append(1.0)
            weights.append(q * a)
            d = 2 * t.radius
            max_diam, max_minw, max_h0 = max(max_diam, d), max(max_minw, d), max(max_h0, d)
            perim += q * 2 * math.pi * t.radius
            continue
        a = t.area
        p = G.perimeter(t.pts)
        per_set += q * (a + p * r + math.pi * r * r)
        perim += q * p
        hull_area, diam, minw, rect_area = _hull_stats(t.pts)
        ys = [y for _, y in t.pts]
        xs = [x for x, _ in t.pts]
        h0 = min(max(ys) - min(ys), max(xs) - min(xs))  # chiều cao nhỏ hơn trong 2 góc 0°/90°
        areas.append(a)
        conv.append(a / hull_area if hull_area > 0 else 1.0)
        rect.append(a / rect_area if rect_area > 0 else 1.0)
        aspect.append(diam / minw if minw > 1e-9 else 1e3)
        weights.append(q * a)
        max_diam, max_minw, max_h0 = max(max_diam, diam), max(max_minw, minw), max(max_h0, h0)
        verts_total += len(t.pts)
        verts_max = max(verts_max, len(t.pts))
    set_area = sum(weights)
    wsum = set_area if set_area > 0 else 1.0
    ub_real = (L + gap) * (W + gap) / per_set if per_set > 0 else 0.0
    n_ub = float(upper_bound(L, W, types, gap))
    amin = min(areas) if areas else 0.0
    return {
        "n_ub": n_ub,
        "ub_real": ub_real,
        "ub_frac": ub_real - math.floor(ub_real),
        "n_types": float(len(types)),
        "pieces_per_set": float(sum(t.quantity for t in types)),
        "set_area_frac": set_area / (L * W),
        "big_area_frac": max(weights) / wsum if weights else 0.0,
        "area_ratio_max_min": max(areas) / amin if amin > 0 else 1e6,
        "max_diam_L": max_diam / L,
        "max_diam_W": max_diam / W,
        "max_minwidth_W": max_minw / W,
        "max_h0_W": max_h0 / W,
        "convexity_wmean": sum(c * w for c, w in zip(conv, weights)) / wsum,
        "convexity_min": min(conv) if conv else 1.0,
        "rect_wmean": sum(c * w for c, w in zip(rect, weights)) / wsum,
        "rect_min": min(rect) if rect else 1.0,
        "aspect_wmean": sum(c * w for c, w in zip(aspect, weights)) / wsum,
        "aspect_max": max(aspect) if aspect else 1.0,
        "verts_total": float(verts_total),
        "verts_max": float(verts_max),
        "has_circle": 1.0 if circle_area > 0 else 0.0,
        "circle_area_frac": circle_area / wsum,
        "perim_area_ratio": perim / math.sqrt(wsum) if wsum > 0 else 0.0,
    }


def runtime_features(static: dict[str, float], n_il: int, t_il: float) -> dict[str, float]:
    """Thêm đặc trưng lúc chạy: số bộ lượt BLF xen kẽ và thời gian của lượt đó."""
    f = dict(static)
    f["n_il"] = float(n_il)
    f["il_ratio"] = n_il / static["n_ub"] if static["n_ub"] > 0 else 0.0
    f["t_il"] = float(t_il)
    return f


if __name__ == "__main__":
    import time

    from src.io_json import read_problem

    for path in sys.argv[1:]:
        t0 = time.perf_counter()
        _, L, W, types = read_problem(path)
        f = static_features(L, W, types)
        ms = (time.perf_counter() - t0) * 1000
        print(path, f"{ms:.1f} ms")
        for k in STATIC_NAMES:
            print(f"  {k:20s} {f[k]:.4f}")
