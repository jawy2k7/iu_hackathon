"""Standalone float64 Exact Vector Verifier for IT Hackathon 2026."""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.strtree import STRtree

KERF_G = 1.0
EPS = 1e-6


@dataclass
class VerifyResult:
    valid: bool
    n: int
    wa: float
    util: float
    errors: list[str] = field(default_factory=list)
    valid_sets: int = 0
    bad_sets: list[int] = field(default_factory=list)


def polygon_area(pts: np.ndarray) -> float:
    x = pts[:, 0]
    y = pts[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


def procrustes_fit(src: np.ndarray, dst: np.ndarray) -> tuple[np.ndarray, float, float]:
    """Fit proper rigid transform (rotation + translation, no flip) from src to dst.

    Uses vertex means and complex rotation as specified by the official checker.
    Returns (fitted_vertices, max_err, theta_rad).
    """
    p_mean = src.mean(axis=0)
    q_mean = dst.mean(axis=0)
    p = src - p_mean
    q = dst - q_mean

    re = float(np.sum(p[:, 0] * q[:, 0] + p[:, 1] * q[:, 1]))
    im = float(np.sum(p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]))
    norm = math.hypot(re, im)
    if norm <= 1e-15:
        return dst.copy(), float("inf"), 0.0

    c = re / norm
    s = im / norm
    rot_p = np.empty_like(p)
    rot_p[:, 0] = c * p[:, 0] - s * p[:, 1]
    rot_p[:, 1] = s * p[:, 0] + c * p[:, 1]
    fitted = q_mean + rot_p
    err = float(np.max(np.linalg.norm(dst - fitted, axis=1)))
    return fitted, err, math.atan2(s, c)


def verify_solution(problem: dict[str, Any], solution: dict[str, Any], eps: float = EPS) -> VerifyResult:
    """Verify a placement solution against all problem constraints in float64."""
    L = float(problem["L"])
    W = float(problem["W"])
    pieces_spec = {p["id"]: p for p in problem["pieces"]}
    req_counts = {p["id"]: int(p["quantity"]) for p in problem["pieces"]}

    a_set = 0.0
    src_verts: dict[str, np.ndarray] = {}
    for p in problem["pieces"]:
        q = int(p["quantity"])
        if "radius" in p:
            r = float(p["radius"])
            a_set += q * math.pi * r * r
        else:
            pts = np.asarray(p["vertices"], dtype=np.float64)
            src_verts[p["id"]] = pts
            a_set += q * polygon_area(pts)

    placements = solution.get("placements")
    if not isinstance(placements, list):
        return VerifyResult(False, 0, L * W, 0.0, ["Missing or non-list 'placements'"])

    if len(placements) == 0:
        return VerifyResult(True, 0, L * W, 0.0, [], 0, [])

    errors: list[str] = []
    sets_items: dict[int, list[int]] = {}
    set_piece_counts: dict[int, Counter[str]] = {}
    bad_set_ids: set[int] = set()

    # Geometries for spatial index: either Polygon or (cx, cy, r)
    geoms: list[Any] = []
    geom_meta: list[tuple[int, str, bool, tuple[float, float, float] | None]] = []

    for idx, item in enumerate(placements):
        sid = item.get("set_id")
        pid = item.get("piece_id")
        if not isinstance(sid, int) or isinstance(sid, bool):
            errors.append(f"placement[{idx}]: invalid set_id {sid!r}")
            continue
        if pid not in pieces_spec:
            errors.append(f"placement[{idx}]: unknown piece_id {pid!r}")
            bad_set_ids.add(sid)
            continue

        spec = pieces_spec[pid]
        sets_items.setdefault(sid, []).append(len(geoms))
        set_piece_counts.setdefault(sid, Counter())[pid] += 1

        if "radius" in spec:
            center = item.get("center")
            if not isinstance(center, (list, tuple)) or len(center) != 2:
                errors.append(f"set {sid} {pid}: invalid center {center!r}")
                bad_set_ids.add(sid)
                continue
            cx, cy = float(center[0]), float(center[1])
            r = float(spec["radius"])
            if cx - r < -eps or cx + r > L + eps or cy - r < -eps or cy + r > W + eps:
                errors.append(f"set {sid} {pid}: circle out of bounds center=({cx:.6f},{cy:.6f}), r={r}")
                bad_set_ids.add(sid)
            # Use Point for STRtree bounding box via buffer(r) ONLY for broadphase index; exact math uses (cx, cy, r).
            geoms.append(Point(cx, cy).buffer(r, quad_segs=16))
            geom_meta.append((sid, pid, True, (cx, cy, r)))
        else:
            raw_v = item.get("vertices")
            src = src_verts[pid]
            if not isinstance(raw_v, list) or len(raw_v) != len(src):
                errors.append(
                    f"set {sid} {pid}: vertex count mismatch (got {0 if not isinstance(raw_v, list) else len(raw_v)}, expected {len(src)})"
                )
                bad_set_ids.add(sid)
                continue
            dst = np.asarray(raw_v, dtype=np.float64)
            if dst.shape != src.shape or not np.all(np.isfinite(dst)):
                errors.append(f"set {sid} {pid}: non-finite or malformed vertices")
                bad_set_ids.add(sid)
                continue
            fitted, err, _ = procrustes_fit(src, dst)
            if err > eps:
                errors.append(f"set {sid} {pid}: Procrustes rigid error {err:.3e} > {eps:.1e}")
                bad_set_ids.add(sid)
            min_x, min_y = fitted.min(axis=0)
            max_x, max_y = fitted.max(axis=0)
            if min_x < -eps or max_x > L + eps or min_y < -eps or max_y > W + eps:
                errors.append(
                    f"set {sid} {pid}: OOB bbox=({min_x:.6f},{min_y:.6f})..({max_x:.6f},{max_y:.6f})"
                )
                bad_set_ids.add(sid)
            poly = Polygon(fitted)
            if not poly.is_valid:
                errors.append(f"set {sid} {pid}: invalid fitted polygon")
                bad_set_ids.add(sid)
            geoms.append(poly)
            geom_meta.append((sid, pid, False, None))

    # Check set completeness
    for sid, counts in set_piece_counts.items():
        if dict(counts) != req_counts:
            errors.append(f"set {sid}: piece counts {dict(counts)} != required {req_counts}")
            bad_set_ids.add(sid)

    # Broadphase + exact pairwise distance >= g - eps
    if len(geoms) > 1:
        tree = STRtree(geoms)
        # Query with buffered bounds to catch all pairs within distance < g
        min_req = KERF_G - eps
        for i in range(len(geoms)):
            env_i = geoms[i].buffer(KERF_G + 1e-3).envelope
            candidates = tree.query(env_i)
            for j in candidates:
                j = int(j)
                if j <= i:
                    continue
                sid_i, pid_i, is_c_i, c_i = geom_meta[i]
                sid_j, pid_j, is_c_j, c_j = geom_meta[j]

                if is_c_i and is_c_j:
                    assert c_i is not None and c_j is not None
                    dist = math.hypot(c_i[0] - c_j[0], c_i[1] - c_j[1]) - (c_i[2] + c_j[2])
                elif is_c_i and not is_c_j:
                    assert c_i is not None
                    dist = geoms[j].distance(Point(c_i[0], c_i[1])) - c_i[2]
                elif not is_c_i and is_c_j:
                    assert c_j is not None
                    dist = geoms[i].distance(Point(c_j[0], c_j[1])) - c_j[2]
                else:
                    dist = geoms[i].distance(geoms[j])

                if dist < min_req:
                    errors.append(
                        f"kerf violation: ({sid_i}:{pid_i}) vs ({sid_j}:{pid_j}) dist={dist:.8f} < {min_req:.8f}"
                    )
                    bad_set_ids.add(sid_i)
                    bad_set_ids.add(sid_j)

    all_sids = set(sets_items.keys())
    valid_sets = len(all_sids - bad_set_ids)
    # Conservative local rule: valid only if zero errors (matches Strict Guardrail: 100% pass rate, 0 violations)
    is_valid = len(errors) == 0
    n_out = len(all_sids) if is_valid else 0
    wa = L * W - n_out * a_set
    util = (n_out * a_set) / (L * W) if L * W > 0 else 0.0
    return VerifyResult(
        valid=is_valid,
        n=n_out,
        wa=wa,
        util=util,
        errors=errors,
        valid_sets=valid_sets,
        bad_sets=sorted(bad_set_ids),
    )


def main() -> None:
    import sys

    if len(sys.argv) != 3:
        print("Usage: python verifier.py <problem.json> <solution.json>")
        sys.exit(2)
    problem = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    solution = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    res = verify_solution(problem, solution)
    print(json.dumps({
        "valid": res.valid,
        "n": res.n,
        "wa": round(res.wa, 6),
        "util": round(res.util, 6),
        "valid_sets": res.valid_sets,
        "bad_sets": res.bad_sets,
        "error_count": len(res.errors),
        "errors": res.errors[:10],
    }, indent=2))
    sys.exit(0 if res.valid else 1)


if __name__ == "__main__":
    main()
