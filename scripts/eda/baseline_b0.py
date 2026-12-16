"""B0 Empirical Floor: OBBox Shelf Packing (0/90 deg) with exact verifier check."""
from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
from shapely.geometry import Polygon

from verifier import verify_solution

ROOT = Path(r"c:\ITHackathon2026")
G_SAFE = 1.0005
EDGE_MARGIN = 1e-4


def obbox_angles(pts: np.ndarray) -> list[float]:
    """Return candidate angles (rad) aligning piece OBBox with axes (0 and 90 deg)."""
    poly = Polygon(pts)
    rect = poly.minimum_rotated_rectangle
    coords = list(rect.exterior.coords)
    dx = coords[1][0] - coords[0][0]
    dy = coords[1][1] - coords[0][1]
    a0 = -math.atan2(dy, dx)
    return [a0, a0 + math.pi / 2.0, 0.0, math.pi / 2.0]


def rotate_pts(pts: np.ndarray, theta: float) -> np.ndarray:
    c, s = math.cos(theta), math.sin(theta)
    out = np.empty_like(pts)
    out[:, 0] = c * pts[:, 0] - s * pts[:, 1]
    out[:, 1] = s * pts[:, 0] + c * pts[:, 1]
    return out


def pack_shelves_horiz(
    items: list[tuple[int, str, list[tuple[float, float, float, np.ndarray | None]]]],
    L: float,
    W: float,
) -> list[dict[str, Any]] | None:
    """Pack items into horizontal shelves along X in [0, L], stacking shelves along Y in [0, W].

    Each item is (set_id, piece_id, [(theta, w, h, rotated_pts_shifted_to_origin_or_None_for_circle), ...]).
    Uses Best-Height-Fit / First-Fit-Decreasing-Height shelf packing.
    """
    # Order by max dimension descending (min height across orientations as tie-break)
    ordered = sorted(
        items,
        key=lambda it: (
            max(min(v[1], v[2]) for v in it[2]),
            max(max(v[1], v[2]) for v in it[2]),
        ),
        reverse=True,
    )

    # Shelves: list of [y_start, shelf_h, next_x]
    shelves: list[list[float]] = []
    placed: list[dict[str, Any]] = []

    for sid, pid, variants in ordered:
        best_choice = None  # (score, shelf_idx, variant_idx, x, y)
        # Prefer orientation that fits existing shelf with smallest wasted height, else opens minimal-height new shelf
        for v_idx, (theta, w, h, pts0) in enumerate(variants):
            if w > L - 2 * EDGE_MARGIN or h > W - 2 * EDGE_MARGIN:
                continue
            for s_idx, (sy, sh, sx) in enumerate(shelves):
                if h <= sh + 1e-9 and sx + w <= L - EDGE_MARGIN + 1e-9:
                    # Existing shelf fit: minimize waste (sh - h), prefer smaller shelf growth
                    score = (0, sh - h, sx)
                    if best_choice is None or score < best_choice[0]:
                        best_choice = (score, s_idx, v_idx, sx, sy)

        if best_choice is None:
            # Open new shelf
            y_new = EDGE_MARGIN if not shelves else shelves[-1][0] + shelves[-1][1] + G_SAFE
            for v_idx, (theta, w, h, pts0) in enumerate(variants):
                if w <= L - 2 * EDGE_MARGIN and y_new + h <= W - EDGE_MARGIN + 1e-9:
                    # New shelf: minimize shelf height h so vertical budget W is conserved
                    score = (1, h, w)
                    if best_choice is None or score < best_choice[0]:
                        best_choice = (score, -1, v_idx, EDGE_MARGIN, y_new)

        if best_choice is None:
            return None

        _, s_idx, v_idx, px, py = best_choice
        theta, w, h, pts0 = variants[v_idx]
        if s_idx == -1:
            shelves.append([py, h, px + w + G_SAFE])
        else:
            shelves[s_idx][2] = px + w + G_SAFE

        if pts0 is None:
            r = w / 2.0
            placed.append({"set_id": sid, "piece_id": pid, "center": [round(px + r, 10), round(py + r, 10)]})
        else:
            verts = [[round(float(x + px), 10), round(float(y + py), 10)] for x, y in pts0]
            placed.append({"set_id": sid, "piece_id": pid, "vertices": verts})

    return placed


def pack_shelves_vert(
    items: list[tuple[int, str, list[tuple[float, float, float, np.ndarray | None]]]],
    L: float,
    W: float,
) -> list[dict[str, Any]] | None:
    """Pack items into vertical columns along Y in [0, W], advancing columns along X in [0, L]."""
    ordered = sorted(
        items,
        key=lambda it: (
            max(min(v[1], v[2]) for v in it[2]),
            max(max(v[1], v[2]) for v in it[2]),
        ),
        reverse=True,
    )

    # Columns: [x_start, col_w, next_y]
    cols: list[list[float]] = []
    placed: list[dict[str, Any]] = []

    for sid, pid, variants in ordered:
        best_choice = None
        for v_idx, (theta, w, h, pts0) in enumerate(variants):
            if w > L - 2 * EDGE_MARGIN or h > W - 2 * EDGE_MARGIN:
                continue
            for c_idx, (cx, cw, cy) in enumerate(cols):
                if w <= cw + 1e-9 and cy + h <= W - EDGE_MARGIN + 1e-9:
                    score = (0, cw - w, cy)
                    if best_choice is None or score < best_choice[0]:
                        best_choice = (score, c_idx, v_idx, cx, cy)

        if best_choice is None:
            x_new = EDGE_MARGIN if not cols else cols[-1][0] + cols[-1][1] + G_SAFE
            for v_idx, (theta, w, h, pts0) in enumerate(variants):
                if h <= W - 2 * EDGE_MARGIN and x_new + w <= L - EDGE_MARGIN + 1e-9:
                    score = (1, w, h)
                    if best_choice is None or score < best_choice[0]:
                        best_choice = (score, -1, v_idx, x_new, EDGE_MARGIN)

        if best_choice is None:
            return None

        _, c_idx, v_idx, px, py = best_choice
        theta, w, h, pts0 = variants[v_idx]
        if c_idx == -1:
            cols.append([px, w, py + h + G_SAFE])
        else:
            cols[c_idx][2] = py + h + G_SAFE

        if pts0 is None:
            r = w / 2.0
            placed.append({"set_id": sid, "piece_id": pid, "center": [round(px + r, 10), round(py + r, 10)]})
        else:
            verts = [[round(float(x + px), 10), round(float(y + py), 10)] for x, y in pts0]
            placed.append({"set_id": sid, "piece_id": pid, "vertices": verts})

    return placed


def solve_b0(problem: dict[str, Any], n_ub: int) -> dict[str, Any]:
    L = float(problem["L"])
    W = float(problem["W"])

    # Precompute rotated variants per piece type
    type_variants: dict[str, list[tuple[float, float, float, np.ndarray | None]]] = {}
    type_qty: dict[str, int] = {}
    for p in problem["pieces"]:
        pid = p["id"]
        type_qty[pid] = int(p["quantity"])
        if "radius" in p:
            d = 2.0 * float(p["radius"])
            type_variants[pid] = [(0.0, d, d, None)]
        else:
            pts = np.asarray(p["vertices"], dtype=np.float64)
            vars_list = []
            for th in obbox_angles(pts):
                rpts = rotate_pts(pts, th)
                mn = rpts.min(axis=0)
                rpts0 = rpts - mn
                mx = rpts0.max(axis=0)
                vars_list.append((th, float(mx[0]), float(mx[1]), rpts0))
            type_variants[pid] = vars_list

    def try_n(n_target: int) -> list[dict[str, Any]] | None:
        if n_target <= 0:
            return []
        items = []
        for sid in range(1, n_target + 1):
            for pid, q in type_qty.items():
                v = type_variants[pid]
                for _ in range(q):
                    items.append((sid, pid, v))
        sol_h = pack_shelves_horiz(items, L, W)
        if sol_h is not None:
            return sol_h
        return pack_shelves_vert(items, L, W)

    # Binary search max feasible n in [0, n_ub]
    lo, hi = 0, n_ub
    best_placed: list[dict[str, Any]] = []
    while lo < hi:
        mid = (lo + hi + 1) // 2
        res = try_n(mid)
        if res is not None:
            lo = mid
            best_placed = res
        else:
            hi = mid - 1
    return {"placements": best_placed}


def run_suite(label: str, items: list[tuple[Path, int]]) -> dict[str, Any]:
    results = []
    times = []
    passed = 0
    for fp, n_ub in items:
        prob = json.loads(fp.read_text(encoding="utf-8"))
        t0 = time.perf_counter()
        sol = solve_b0(prob, n_ub)
        dt = time.perf_counter() - t0
        vr = verify_solution(prob, sol)
        if vr.valid:
            passed += 1
        else:
            print(f"[FAIL] {fp.name}: {vr.errors[:3]}")
        times.append(dt)
        results.append({
            "file": fp.name,
            "n_ub": n_ub,
            "n": vr.n,
            "wa": round(vr.wa, 2),
            "util": round(vr.util, 4),
            "valid": vr.valid,
            "time_s": round(dt, 4),
        })

    sum_n = sum(r["n"] for r in results)
    sum_nub = sum(r["n_ub"] for r in results)
    mean_util = float(np.mean([r["util"] for r in results]))
    sum_wa = sum(r["wa"] for r in results)
    summary = {
        "suite": label,
        "count": len(results),
        "pass_rate": round(100.0 * passed / len(results), 2),
        "sum_n": sum_n,
        "sum_n_ub": sum_nub,
        "mean_util": round(mean_util, 4),
        "sum_wa": round(sum_wa, 2),
        "p50_time_s": round(float(np.median(times)), 4),
        "p90_time_s": round(float(np.percentile(times, 90)), 4),
        "max_time_s": round(float(max(times)), 4),
        "per_file": results,
    }
    print(json.dumps({k: v for k, v in summary.items() if k != "per_file"}, indent=2))
    return summary


def main() -> None:
    dev_meta = json.loads((ROOT / "suites" / "dev_30.json").read_text(encoding="utf-8"))["files"]
    ood_meta = json.loads((ROOT / "suites" / "ood_5.json").read_text(encoding="utf-8"))["files"]

    dev_items = [(ROOT / "dataset" / "train" / r["file"], r["n_ub_exact"]) for r in dev_meta]
    ood_items = [(ROOT / "suites" / "ood_5" / r["file"], r["n_ub_exact"]) for r in ood_meta]

    dev_sum = run_suite("Dev-30", dev_items)
    ood_sum = run_suite("OOD-5", ood_items)
    out = ROOT / "gate0" / "b0_results.json"
    out.write_text(json.dumps({"dev_30": dev_sum, "ood_5": ood_sum}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
