#!/usr/bin/env python3
"""Independent re-implementation of the IT Hackathon 2026 checker (see 'Cách checker kiểm tra' in the
problem statement): rigid-body fit per piece, containment in the sheet, 1 mm gap between all pieces,
complete sets.

Usage: python checker.py input.json output.json [--json]
"""
import argparse
import cmath
import json
import math
import sys
from collections import Counter, defaultdict

import numpy as np

GAP = 1.0
EPS = 1e-6


def rigid_fit(P, Q):
    """Best rotation+translation of P onto Q (vertex means + complex rotation); returns fitted, max error, angle_deg."""
    pc, qc = P.mean(axis=0), Q.mean(axis=0)
    p = (P[:, 0] - pc[0]) + 1j * (P[:, 1] - pc[1])
    q = (Q[:, 0] - qc[0]) + 1j * (Q[:, 1] - qc[1])
    z = np.sum(q * np.conj(p))
    rot = z / abs(z) if abs(z) > 0 else 1.0 + 0j
    f = rot * p + (qc[0] + 1j * qc[1])
    F = np.column_stack([f.real, f.imag])
    ang_deg = math.degrees(cmath.phase(rot))
    return F, float(np.max(np.hypot(F[:, 0] - Q[:, 0], F[:, 1] - Q[:, 1]))), ang_deg


def axis_tilt_deg(ang_deg):
    """Smallest angular deviation (degrees) from 0/90/180/270 deg."""
    r = ang_deg % 90.0
    return min(r, 90.0 - r)


def segments(P):
    return np.concatenate([P, np.roll(P, -1, axis=0)], axis=1)  # (n, 4): x0 y0 x1 y1


def point_seg_dist(px, py, S):
    """Distances from points (k,) to segments S (m,4) -> (k, m)."""
    ax, ay, bx, by = (S[None, :, i] for i in range(4))
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    t = ((px[:, None] - ax) * dx + (py[:, None] - ay) * dy) / np.where(l2 > 0, l2, 1.0)
    t = np.clip(np.where(l2 > 0, t, 0.0), 0.0, 1.0)
    return np.hypot(px[:, None] - (ax + t * dx), py[:, None] - (ay + t * dy))


def any_crossing(A, B):
    """True if some segment of A (n,4) intersects some segment of B (m,4) (touching included)."""
    def orient(ax, ay, bx, by, cx, cy):
        return np.sign((bx - ax) * (cy - ay) - (by - ay) * (cx - ax))

    a0x, a0y, a1x, a1y = (A[:, None, i] for i in range(4))
    b0x, b0y, b1x, b1y = (B[None, :, i] for i in range(4))
    o1 = orient(a0x, a0y, a1x, a1y, b0x, b0y)
    o2 = orient(a0x, a0y, a1x, a1y, b1x, b1y)
    o3 = orient(b0x, b0y, b1x, b1y, a0x, a0y)
    o4 = orient(b0x, b0y, b1x, b1y, a1x, a1y)
    return bool(np.any((o1 != o2) & (o3 != o4)))  # collinear touching implies distance 0 below anyway


def point_in_poly(x, y, P):
    xs, ys = P[:, 0], P[:, 1]
    xj, yj = np.roll(xs, 1), np.roll(ys, 1)
    cond = (ys > y) != (yj > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xint = xj + (y - yj) * (xs - xj) / (ys - yj)
    return bool(np.count_nonzero(cond & (x < xint)) % 2)


def distance(a, b):
    if a["circle"] and b["circle"]:
        return max(0.0, float(np.hypot(*(a["c"] - b["c"]))) - a["r"] - b["r"])
    if a["circle"] or b["circle"]:
        c, p = (a, b) if a["circle"] else (b, a)
        if point_in_poly(c["c"][0], c["c"][1], p["P"]):
            return 0.0
        d = point_seg_dist(np.array([c["c"][0]]), np.array([c["c"][1]]), p["S"]).min()
        return max(0.0, float(d) - c["r"])
    if any_crossing(a["S"], b["S"]):
        return 0.0
    if point_in_poly(a["P"][0, 0], a["P"][0, 1], b["P"]) or point_in_poly(b["P"][0, 0], b["P"][0, 1], a["P"]):
        return 0.0
    d1 = point_seg_dist(a["P"][:, 0], a["P"][:, 1], b["S"]).min()
    d2 = point_seg_dist(b["P"][:, 0], b["P"][:, 1], a["S"]).min()
    return float(min(d1, d2))


def check(inst, sol, max_tilt=None):
    L, W = inst["L"], inst["W"]
    types = {p["id"]: p for p in inst["pieces"]}
    set_area = 0.0
    for p in inst["pieces"]:
        if "radius" in p:
            set_area += p["quantity"] * np.pi * p["radius"] ** 2
        else:
            V = np.asarray(p["vertices"], float)
            set_area += p["quantity"] * 0.5 * abs(np.dot(V[:, 0], np.roll(V[:, 1], -1)) - np.dot(V[:, 1], np.roll(V[:, 0], -1)))

    errors, shapes = [], []
    bad_sets = set()
    max_tilt_seen = 0.0
    for k, pl in enumerate(sol.get("placements", [])):
        sid, pid = pl.get("set_id"), pl.get("piece_id")
        if not isinstance(sid, int) or pid not in types:
            errors.append(f"placement {k}: bad set_id/piece_id")
            bad_sets.add(sid)
            continue
        t = types[pid]
        if "radius" in t:
            c = np.asarray(pl.get("center", []), float)
            if c.shape != (2,):
                errors.append(f"placement {k}: circle without center")
                bad_sets.add(sid)
                continue
            r = float(t["radius"])
            sh = {"circle": True, "c": c, "r": r, "box": (c[0] - r, c[1] - r, c[0] + r, c[1] + r)}
        else:
            P = np.asarray(t["vertices"], float)
            Q = np.asarray(pl.get("vertices", []), float)
            if Q.shape != P.shape:
                errors.append(f"placement {k} ({pid}, set {sid}): {len(Q)} vertices, expected {len(P)}")
                bad_sets.add(sid)
                continue
            F, err, ang_deg = rigid_fit(P, Q)
            if err > EPS:
                errors.append(f"placement {k} ({pid}, set {sid}): not a rigid copy (max deviation {err:.3g} mm)")
                bad_sets.add(sid)
                continue
            tilt = axis_tilt_deg(ang_deg)
            max_tilt_seen = max(max_tilt_seen, tilt)
            if max_tilt is not None and tilt > max_tilt + 1e-4:
                errors.append(f"placement {k} ({pid}, set {sid}): tilt {tilt:.4f} deg > {max_tilt} deg")
                bad_sets.add(sid)
            sh = {"circle": False, "P": F, "S": segments(F),
                  "box": (F[:, 0].min(), F[:, 1].min(), F[:, 0].max(), F[:, 1].max())}
        x0, y0, x1, y1 = sh["box"]
        if x0 < -EPS or y0 < -EPS or x1 > L + EPS or y1 > W + EPS:
            errors.append(f"placement {k} ({pid}, set {sid}): outside the sheet")
            bad_sets.add(sid)
        sh.update(k=k, sid=sid)
        shapes.append(sh)

    # gap check: sweep along x on bounding boxes
    order = sorted(range(len(shapes)), key=lambda i: shapes[i]["box"][0])
    active = []
    min_gap = float("inf")
    for i in order:
        a = shapes[i]
        ax0, ay0, ax1, ay1 = a["box"]
        active = [j for j in active if shapes[j]["box"][2] + GAP >= ax0]
        for j in active:
            b = shapes[j]
            bx0, by0, bx1, by1 = b["box"]
            if by0 > ay1 + GAP or ay0 > by1 + GAP:
                continue
            d = distance(a, b)
            min_gap = min(min_gap, d)
            if d < GAP - EPS:
                errors.append(f"gap {d:.6f} mm between placement {a['k']} (set {a['sid']}) and {b['k']} (set {b['sid']})")
                bad_sets.update((a["sid"], b["sid"]))
        active.append(i)

    by_set = defaultdict(Counter)
    for pl in sol.get("placements", []):
        by_set[pl.get("set_id")][pl.get("piece_id")] += 1
    need = Counter({p["id"]: p["quantity"] for p in inst["pieces"] if p["quantity"] > 0})
    complete = {s for s, c in by_set.items() if c == need}
    for s in by_set:
        if s not in complete:
            errors.append(f"set {s}: incomplete or wrong quantities")
    n_lenient = len(complete - bad_sets)
    geometric_ok = not any(e.startswith(("gap", "placement")) for e in errors)
    n_strict = len(complete) if geometric_ok and len(complete) == len(by_set) else 0
    n = n_strict
    return {
        "valid": not errors,
        "n": n,
        "n_lenient": n_lenient,
        "WA": L * W - n * set_area,
        "utilization": n * set_area / (L * W),
        "min_gap": None if min_gap == float("inf") else min_gap,
        "max_tilt_deg": max_tilt_seen,
        "errors": errors,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--json", action="store_true", help="print the full report as JSON")
    ap.add_argument("--max-tilt", type=float, default=None, help="fail if any polygon tilts more than DEG off 0/90/180/270")
    args = ap.parse_args()
    with open(args.input, encoding="utf-8") as f:
        inst = json.load(f)
    with open(args.output, encoding="utf-8") as f:
        sol = json.load(f)
    rep = check(inst, sol, max_tilt=args.max_tilt)
    if args.json:
        print(json.dumps(rep, indent=1))
    else:
        print(f"valid={rep['valid']} n={rep['n']} WA={rep['WA']:.2f} util={rep['utilization']:.4f} min_gap={rep['min_gap']} max_tilt={rep['max_tilt_deg']:.3f}deg")
        for e in rep["errors"][:20]:
            print("  " + e)
    sys.exit(0 if rep["valid"] else 1)


if __name__ == "__main__":
    main()
