"""Quick EDA Check for Gate 1/2: convexity distribution & robust mirror-pair analysis."""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon

TRAIN_DIR = Path(r"c:\ITHackathon2026\dataset\train")
OUT_PATH = Path(r"c:\ITHackathon2026\gate0\eda_quick_check.json")


def procrustes_mirror_err(pts_a: np.ndarray, pts_b: np.ndarray) -> float:
    """Exact mirror Procrustes error (reflect x -> -x, reverse for CCW, try all cyclic shifts)."""
    if len(pts_a) != len(pts_b):
        return float("inf")
    ref = pts_a.copy()
    ref[:, 0] = -ref[:, 0]
    ref = ref[::-1]
    p = ref - ref.mean(axis=0)
    q = pts_b - pts_b.mean(axis=0)
    r_p = np.linalg.norm(p, axis=1)
    r_q0 = np.linalg.norm(q[0])
    best = float("inf")
    n = len(ref)
    for shift in range(n):
        if abs(r_p[shift] - r_q0) > max(5.0, 0.05 * r_q0):
            continue
        p_s = np.roll(p, -shift, axis=0)
        re = float(np.sum(p_s[:, 0] * q[:, 0] + p_s[:, 1] * q[:, 1]))
        im = float(np.sum(p_s[:, 0] * q[:, 1] - p_s[:, 1] * q[:, 0]))
        norm = math.hypot(re, im)
        if norm <= 1e-12:
            continue
        c, s = re / norm, im / norm
        rx = c * p_s[:, 0] - s * p_s[:, 1]
        ry = s * p_s[:, 0] + c * p_s[:, 1]
        err = float(np.max(np.hypot(rx - q[:, 0], ry - q[:, 1])))
        if err < best:
            best = err
    return best


def shape_mirror_iou(poly_a: Polygon, poly_b: Polygon) -> tuple[float, float]:
    """Compare reflected poly_a vs poly_b independent of vertex count using OBBox alignment.

    Returns (best_sym_diff_ratio, best_hausdorff).
    """
    ca = poly_a.centroid
    cb = poly_b.centroid
    pa0 = affinity.translate(poly_a, -ca.x, -ca.y)
    pb0 = affinity.translate(poly_b, -cb.x, -cb.y)
    pa_ref = affinity.scale(pa0, xfact=-1.0, yfact=1.0, origin=(0, 0))

    def obbox_ang(p: Polygon) -> float:
        coords = list(p.minimum_rotated_rectangle.exterior.coords)
        return math.atan2(coords[1][1] - coords[0][1], coords[1][0] - coords[0][0])

    ang_a = obbox_ang(pa_ref)
    ang_b = obbox_ang(pb0)
    base_rot = math.degrees(ang_b - ang_a)

    best_ratio = 1.0
    best_haus = float("inf")
    area_avg = 0.5 * (poly_a.area + poly_b.area)
    for k in range(4):
        cand = affinity.rotate(pa_ref, base_rot + 90.0 * k, origin=(0, 0))
        sd = cand.symmetric_difference(pb0).area / area_avg
        if sd < best_ratio:
            best_ratio = sd
            best_haus = cand.hausdorff_distance(pb0)
    return best_ratio, best_haus


def main() -> None:
    files = sorted(TRAIN_DIR.glob("set_*.json"))
    convexities: list[float] = []
    b_exact = 0          # == 1.0 (within 1e-9)
    b_micro = 0          # [0.995, 1.0)
    b_mild = 0           # [0.95, 0.995)
    b_mod = 0            # [0.85, 0.95)
    b_strong = 0         # < 0.85
    micro_max_depths: list[float] = []

    exact_mirror_005 = 0
    exact_mirror_05 = 0
    exact_mirror_20 = 0
    shape_mirror_2pct = 0
    shape_mirror_5pct = 0
    files_with_shape_mirror_5pct = 0
    self_sym_qty_ge2 = 0
    total_qty_ge2 = 0

    for fp in files:
        data = json.loads(fp.read_text(encoding="utf-8"))
        items = []
        for p in data["pieces"]:
            pts = np.asarray(p["vertices"], dtype=np.float64)
            poly = Polygon(pts)
            hull = poly.convex_hull
            conv = poly.area / hull.area if hull.area > 0 else 1.0
            convexities.append(conv)
            if conv >= 1.0 - 1e-9:
                b_exact += 1
            elif conv >= 0.995:
                b_micro += 1
                # Max distance of any polygon vertex from hull boundary (approx concavity depth)
                hb = hull.boundary
                depth = max(hb.distance(pt) for pt in [poly.exterior.interpolate(0)] + [Polygon([pts[i], pts[i], pts[i]]).centroid for i in range(len(pts))])
                micro_max_depths.append(depth)
            elif conv >= 0.95:
                b_mild += 1
            elif conv >= 0.85:
                b_mod += 1
            else:
                b_strong += 1

            q = int(p["quantity"])
            if q >= 2:
                total_qty_ge2 += 1
                sd_self, _ = shape_mirror_iou(poly, poly)
                if sd_self < 0.02:
                    self_sym_qty_ge2 += 1
            items.append((p["id"], q, pts, poly))

        # Pairwise mirror check within file
        used_shape = set()
        file_mirrors = 0
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                _, qi, pts_i, poly_i = items[i]
                _, qj, pts_j, poly_j = items[j]
                if len(pts_i) == len(pts_j):
                    err = procrustes_mirror_err(pts_i, pts_j)
                    if err <= 0.05:
                        exact_mirror_005 += 1
                    if err <= 0.5:
                        exact_mirror_05 += 1
                    if err <= 2.0:
                        exact_mirror_20 += 1
                area_rel = abs(poly_i.area - poly_j.area) / max(poly_i.area, poly_j.area)
                if area_rel < 0.06 and i not in used_shape and j not in used_shape:
                    sd, _ = shape_mirror_iou(poly_i, poly_j)
                    if sd < 0.02:
                        shape_mirror_2pct += 1
                    if sd < 0.05:
                        shape_mirror_5pct += 1
                        file_mirrors += 1
                        used_shape.add(i)
                        used_shape.add(j)
        if file_mirrors > 0:
            files_with_shape_mirror_5pct += 1

    n_types = len(convexities)
    lt_0995 = b_mild + b_mod + b_strong
    ge_0995 = b_exact + b_micro
    res = {
        "total_piece_types": n_types,
        "convexity_buckets": {
            "exact_1_000": {"count": b_exact, "pct": round(100 * b_exact / n_types, 2)},
            "micro_0_995_to_1_0": {"count": b_micro, "pct": round(100 * b_micro / n_types, 2)},
            "mild_0_95_to_0_995": {"count": b_mild, "pct": round(100 * b_mild / n_types, 2)},
            "moderate_0_85_to_0_95": {"count": b_mod, "pct": round(100 * b_mod / n_types, 2)},
            "strong_lt_0_85": {"count": b_strong, "pct": round(100 * b_strong / n_types, 2)},
        },
        "convexity_lt_0_995_pct": round(100 * lt_0995 / n_types, 2),
        "convexity_ge_0_995_pct": round(100 * ge_0995 / n_types, 2),
        "convexity_p10_p50_p90": [
            round(float(np.percentile(convexities, 10)), 4),
            round(float(np.percentile(convexities, 50)), 4),
            round(float(np.percentile(convexities, 90)), 4),
        ],
        "micro_concave_depth_mm_p50_p90_max": [
            round(float(np.percentile(micro_max_depths, 50)), 3),
            round(float(np.percentile(micro_max_depths, 90)), 3),
            round(float(max(micro_max_depths)), 3),
        ] if micro_max_depths else [],
        "mirror_analysis": {
            "procrustes_same_vert_count_le_0_05mm": exact_mirror_005,
            "procrustes_same_vert_count_le_0_5mm": exact_mirror_05,
            "procrustes_same_vert_count_le_2_0mm": exact_mirror_20,
            "shape_sym_diff_lt_2pct_pairs": shape_mirror_2pct,
            "shape_sym_diff_lt_5pct_pairs": shape_mirror_5pct,
            "files_with_shape_mirror_lt_5pct": files_with_shape_mirror_5pct,
            "qty_ge2_total_types": total_qty_ge2,
            "qty_ge2_self_symmetric_lt_2pct": self_sym_qty_ge2,
        },
    }
    OUT_PATH.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
