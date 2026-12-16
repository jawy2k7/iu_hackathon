"""Dataset audit (1,000 train files) + freeze Dev-30 & Synthetic OOD-5 suites."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from shapely.geometry import Polygon

ROOT = Path(r"c:\ITHackathon2026")
TRAIN_DIR = ROOT / "dataset" / "train"
SUITES_DIR = ROOT / "suites"
OOD_DIR = SUITES_DIR / "ood_5"
AUDIT_OUT = ROOT / "gate0" / "audit_summary.json"

L = 6000
W = 1500
G = 1.0


def min_rect_dims(poly: Polygon) -> tuple[float, float]:
    """Return (length, width) with length >= width of minimum rotated rectangle."""
    rect = poly.minimum_rotated_rectangle
    coords = list(rect.exterior.coords)
    d1 = math.hypot(coords[1][0] - coords[0][0], coords[1][1] - coords[0][1])
    d2 = math.hypot(coords[2][0] - coords[1][0], coords[2][1] - coords[1][1])
    return (max(d1, d2), min(d1, d2))


def count_collinear(pts: np.ndarray, tol: float = 1e-7) -> int:
    n = len(pts)
    cnt = 0
    for i in range(n):
        a = pts[(i - 1) % n]
        b = pts[i]
        c = pts[(i + 1) % n]
        v1 = b - a
        v2 = c - b
        l1 = math.hypot(v1[0], v1[1])
        l2 = math.hypot(v2[0], v2[1])
        if l1 < 1e-12 or l2 < 1e-12:
            cnt += 1
            continue
        cross = abs(v1[0] * v2[1] - v1[1] * v2[0]) / (l1 * l2)
        if cross < tol and (v1[0] * v2[0] + v1[1] * v2[1]) > 0:
            cnt += 1
    return cnt


def is_mirror_match(pts_a: np.ndarray, pts_b: np.ndarray, tol: float = 0.05) -> bool:
    """Check if polygon B is a rigid match of reflected polygon A (testing reversed winding)."""
    if len(pts_a) != len(pts_b):
        return False
    # Reflect A across x-axis and reverse vertex order to preserve CCW orientation
    ref = pts_a.copy()
    ref[:, 0] = -ref[:, 0]
    ref = ref[::-1]

    p_mean = ref.mean(axis=0)
    q_mean = pts_b.mean(axis=0)
    p = ref - p_mean
    q = pts_b - q_mean

    # Try cyclic shifts since starting vertex can differ
    n = len(ref)
    # Fast filter on area and bbox aspect
    if abs(Polygon(ref).area - Polygon(pts_b).area) > 1.0:
        return False

    # Compare distances from centroid to find candidate shifts
    r_p = np.linalg.norm(p, axis=1)
    r_q = np.linalg.norm(q, axis=1)
    r_q0 = r_q[0]
    for shift in range(n):
        if abs(r_p[shift] - r_q0) > tol:
            continue
        p_rot_idx = np.roll(p, -shift, axis=0)
        re = float(np.sum(p_rot_idx[:, 0] * q[:, 0] + p_rot_idx[:, 1] * q[:, 1]))
        im = float(np.sum(p_rot_idx[:, 0] * q[:, 1] - p_rot_idx[:, 1] * q[:, 0]))
        norm = math.hypot(re, im)
        if norm <= 1e-12:
            continue
        c, s = re / norm, im / norm
        rx = c * p_rot_idx[:, 0] - s * p_rot_idx[:, 1]
        ry = s * p_rot_idx[:, 0] + c * p_rot_idx[:, 1]
        err = np.max(np.hypot(rx - q[:, 0], ry - q[:, 1]))
        if err <= tol:
            return True
    return False


def audit_dataset() -> list[dict[str, Any]]:
    files = sorted(TRAIN_DIR.glob("set_*.json"))
    records: list[dict[str, Any]] = []

    total_types = 0
    total_concave = 0
    total_edges = 0
    total_short_edges = 0
    total_circles = 0
    total_collinear_verts = 0
    files_with_mirrors = 0
    total_mirror_pairs = 0

    widths_all: list[float] = []
    lengths_all: list[float] = []
    width_gt_750 = 0
    width_500_750 = 0

    for fp in files:
        data = json.loads(fp.read_text(encoding="utf-8"))
        pieces = data["pieces"]
        n_types = len(pieces)
        n_pcs = sum(int(p["quantity"]) for p in pieces)

        a_set = 0.0
        a_set_inf = 0.0
        verts_counts = []
        type_pts: list[tuple[int, np.ndarray]] = []

        for p in pieces:
            q = int(p["quantity"])
            if "radius" in p:
                total_circles += 1
                r = float(p["radius"])
                a_set += q * math.pi * r * r
                a_set_inf += q * math.pi * (r + G / 2) ** 2
                continue
            pts = np.asarray(p["vertices"], dtype=np.float64)
            type_pts.append((q, pts))
            verts_counts.append(len(pts))
            total_types += 1
            poly = Polygon(pts)
            area = poly.area
            hull_area = poly.convex_hull.area
            if area < hull_area - 1e-4:
                total_concave += 1
            a_set += q * area
            a_set_inf += q * poly.buffer(G / 2, join_style=1, quad_segs=24).area

            diffs = np.roll(pts, -1, axis=0) - pts
            elens = np.hypot(diffs[:, 0], diffs[:, 1])
            total_edges += len(elens)
            total_short_edges += int(np.sum(elens < 5.0))
            total_collinear_verts += count_collinear(pts)

            ob_l, ob_w = min_rect_dims(poly)
            lengths_all.append(ob_l)
            widths_all.append(ob_w)
            if ob_w > 750.0:
                width_gt_750 += 1
            elif ob_w > 500.0:
                width_500_750 += 1

        # Mirror pairs check within file
        used = set()
        m_pairs = 0
        for i in range(len(type_pts)):
            if i in used:
                continue
            for j in range(i + 1, len(type_pts)):
                if j in used:
                    continue
                if is_mirror_match(type_pts[i][1], type_pts[j][1]):
                    m_pairs += 1
                    used.add(i)
                    used.add(j)
                    break
        if m_pairs > 0:
            files_with_mirrors += 1
            total_mirror_pairs += m_pairs

        n_ub_exact = int(math.floor(((L + G) * (W + G)) / a_set_inf))
        records.append({
            "file": fp.name,
            "num_types": n_types,
            "pieces_per_set": n_pcs,
            "min_verts": min(verts_counts) if verts_counts else 0,
            "max_verts": max(verts_counts) if verts_counts else 0,
            "a_set": round(a_set, 4),
            "a_set_inf": round(a_set_inf, 4),
            "n_ub_exact": n_ub_exact,
            "mirror_pairs": m_pairs,
        })

    n_ubs = [r["n_ub_exact"] for r in records]
    pcs_list = [r["pieces_per_set"] for r in records]
    types_list = [r["num_types"] for r in records]
    summary = {
        "num_files": len(records),
        "num_types_min": min(types_list),
        "num_types_max": max(types_list),
        "pieces_per_set_min": min(pcs_list),
        "pieces_per_set_max": max(pcs_list),
        "verts_min": min(r["min_verts"] for r in records),
        "verts_max": max(r["max_verts"] for r in records),
        "total_piece_types": total_types,
        "circles": total_circles,
        "concave_pct": round(100.0 * total_concave / total_types, 2),
        "short_edges_lt5mm_pct": round(100.0 * total_short_edges / total_edges, 2),
        "total_collinear_verts": total_collinear_verts,
        "n_ub_exact_min": min(n_ubs),
        "n_ub_exact_median": int(np.median(n_ubs)),
        "n_ub_exact_max": max(n_ubs),
        "n_ub_exact_sum": sum(n_ubs),
        "files_with_mirror_pairs": files_with_mirrors,
        "total_mirror_pairs": total_mirror_pairs,
        "obbox_width_p50": round(float(np.median(widths_all)), 2),
        "obbox_width_p90": round(float(np.percentile(widths_all, 90)), 2),
        "obbox_width_max": round(float(max(widths_all)), 2),
        "obbox_width_gt_750_count": width_gt_750,
        "obbox_width_500_to_750_count": width_500_750,
        "obbox_length_p50": round(float(np.median(lengths_all)), 2),
        "obbox_length_max": round(float(max(lengths_all)), 2),
    }
    AUDIT_OUT.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_OUT.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print("AUDIT SUMMARY:")
    print(json.dumps(summary, indent=2))
    return records


def freeze_dev_30(records: list[dict[str, Any]]) -> None:
    """Select 30 stratified files evenly across (n_ub_exact, pieces_per_set) quantiles."""
    # Sort lexicographically by (n_ub_exact, pieces_per_set, file) and take evenly spaced 30
    ordered = sorted(records, key=lambda r: (r["n_ub_exact"], r["pieces_per_set"], r["file"]))
    m = len(ordered)
    indices = [int(round((i + 0.5) * m / 30 - 0.5)) for i in range(30)]
    selected = [ordered[idx] for idx in indices]
    SUITES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = SUITES_DIR / "dev_30.json"
    out_path.write_text(json.dumps({
        "description": "Frozen 30-file stratified Dev Suite from train/set_000000..000999",
        "count": len(selected),
        "sum_n_ub_exact": sum(r["n_ub_exact"] for r in selected),
        "files": selected,
    }, indent=2), encoding="utf-8")
    print(f"Froze dev_30.json: sum_n_ub_exact={sum(r['n_ub_exact'] for r in selected)}")


def make_star_256() -> list[list[float]]:
    """Create a 256-vertex CCW concave star polygon (~220 mm diameter)."""
    verts = []
    n_pts = 256
    for k in range(n_pts):
        ang = 2.0 * math.pi * k / n_pts
        # 16-pointed scalloped star: radius oscillates between 45 and 110 mm
        r = 77.5 + 32.5 * math.cos(16 * ang)
        verts.append([round(120.0 + r * math.cos(ang), 4), round(120.0 + r * math.sin(ang), 4)])
    return verts


def make_l_256() -> list[list[float]]:
    """Create a 256-vertex CCW concave L-bracket with scalloped inner fillet (~300x200 mm)."""
    # Bottom edge (1), right edge (1), top-right inner corner, 250-pt concave fillet along inner L, top-left, left
    verts = [[0.0, 0.0], [300.0, 0.0], [300.0, 60.0]]
    # 251 points along a smooth concave transition from (300, 60) -> (60, 60) -> (60, 220)
    # Build an inward-curved L elbow using 251 points
    n_arc = 251
    for i in range(n_arc):
        t = i / (n_arc - 1)
        if t < 0.45:
            u = t / 0.45
            x = 290.0 - 200.0 * u
            y = 60.0 + 12.0 * math.sin(math.pi * u)
        elif t < 0.55:
            u = (t - 0.45) / 0.10
            ang = -math.pi / 2 + u * (-math.pi / 2)
            x = 90.0 + 30.0 * math.cos(ang)
            y = 90.0 + 30.0 * math.sin(ang)
        else:
            u = (t - 0.55) / 0.45
            x = 60.0 + 12.0 * math.sin(math.pi * u)
            y = 90.0 + 130.0 * u
        verts.append([round(x, 4), round(y, 4)])
    verts.extend([[60.0, 220.0], [0.0, 220.0]])
    assert len(verts) == 256, f"Expected 256 verts, got {len(verts)}"
    return verts


def build_ood_5() -> None:
    OOD_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Pure circles
    ood1 = {
        "L": L,
        "W": W,
        "pieces": [
            {"id": "c_180", "quantity": 1, "radius": 180},
            {"id": "c_120", "quantity": 2, "radius": 120},
            {"id": "c_90", "quantity": 2, "radius": 90},
            {"id": "c_65", "quantity": 3, "radius": 65},
            {"id": "c_40", "quantity": 4, "radius": 40},
            {"id": "c_25", "quantity": 6, "radius": 25},
        ],
    }

    # 2. Mixed circles + concave polygons
    ood2 = {
        "L": L,
        "W": W,
        "pieces": [
            {"id": "c_110", "quantity": 2, "radius": 110},
            {"id": "c_55", "quantity": 3, "radius": 55},
            {"id": "c_30", "quantity": 4, "radius": 30},
            {"id": "L_big", "quantity": 2, "vertices": [[0, 0], [320, 0], [320, 80], [80, 80], [80, 260], [0, 260]]},
            {"id": "C_ch", "quantity": 2, "vertices": [[0, 0], [220, 0], [220, 50], [50, 50], [50, 150], [220, 150], [220, 200], [0, 200]]},
            {"id": "tri", "quantity": 4, "vertices": [[0, 0], [110, 0], [45, 95]]},
        ],
    }

    # 3. Max complexity: 30 types, 40 pieces per set
    pieces3 = []
    for i in range(28):
        q = 2 if i < 10 else 1
        w = 70.0 + (i % 7) * 18.0
        h = 45.0 + (i % 5) * 14.0
        if i % 3 == 0:
            # Concave notch
            verts = [[0, 0], [w, 0], [w, h], [w * 0.65, h], [w * 0.5, h * 0.45], [w * 0.35, h], [0, h]]
        elif i % 3 == 1:
            # L-shape
            verts = [[0, 0], [w, 0], [w, h * 0.4], [w * 0.4, h * 0.4], [w * 0.4, h], [0, h]]
        else:
            # Trapezoid
            verts = [[0, 0], [w, 0], [w * 0.85, h], [w * 0.15, h]]
        pieces3.append({"id": f"p_{i:02d}", "quantity": q, "vertices": [[round(x, 3), round(y, 3)] for x, y in verts]})
    pieces3.append({"id": "c_28", "quantity": 1, "radius": 35})
    pieces3.append({"id": "c_29", "quantity": 1, "radius": 22})
    assert len(pieces3) == 30 and sum(p["quantity"] for p in pieces3) == 40
    ood3 = {"L": L, "W": W, "pieces": pieces3}

    # 4. 256-vertex concave star + 256-vertex L
    ood4 = {
        "L": L,
        "W": W,
        "pieces": [
            {"id": "star_256", "quantity": 2, "vertices": make_star_256()},
            {"id": "L_256", "quantity": 2, "vertices": make_l_256()},
            {"id": "core_rect", "quantity": 4, "vertices": [[0, 0], [45, 0], [45, 45], [0, 45]]},
            {"id": "c_20", "quantity": 2, "radius": 20},
        ],
    }

    # 5. n = 1 boundary case: giant concave U-frame + internal blocks so n_UB_exact = 1 and n=1 fits
    ood5 = {
        "L": L,
        "W": W,
        "pieces": [
            {
                "id": "u_giant",
                "quantity": 1,
                "vertices": [[0, 0], [5800, 0], [5800, 1450], [5400, 1450], [5400, 400], [400, 400], [400, 1450], [0, 1450]],
            },
            {"id": "infill_rect", "quantity": 2, "vertices": [[0, 0], [2200, 0], [2200, 900], [0, 900]]},
            {"id": "infill_circle", "quantity": 1, "radius": 350},
        ],
    }

    ood_files = [
        ("ood_01_pure_circles.json", ood1),
        ("ood_02_mixed_circles_polys.json", ood2),
        ("ood_03_max_30types_40pcs.json", ood3),
        ("ood_04_256vert_concave.json", ood4),
        ("ood_05_n1_boundary.json", ood5),
    ]
    meta = []
    for fname, obj in ood_files:
        p = OOD_DIR / fname
        p.write_text(json.dumps(obj, indent=2), encoding="utf-8")
        a_set = 0.0
        a_inf = 0.0
        for pc in obj["pieces"]:
            q = pc["quantity"]
            if "radius" in pc:
                r = pc["radius"]
                a_set += q * math.pi * r * r
                a_inf += q * math.pi * (r + G / 2) ** 2
            else:
                poly = Polygon(pc["vertices"])
                assert poly.is_valid and poly.is_simple, f"Invalid OOD poly in {fname}: {pc['id']}"
                a_set += q * poly.area
                a_inf += q * poly.buffer(G / 2, join_style=1, quad_segs=24).area
        n_ub = int(math.floor(((L + G) * (W + G)) / a_inf))
        meta.append({"file": fname, "num_types": len(obj["pieces"]), "pieces_per_set": sum(p["quantity"] for p in obj["pieces"]), "a_set": round(a_set, 2), "n_ub_exact": n_ub})
    (SUITES_DIR / "ood_5.json").write_text(json.dumps({"files": meta}, indent=2), encoding="utf-8")
    print("OOD-5 SUMMARY:")
    print(json.dumps(meta, indent=2))


def main() -> None:
    records = audit_dataset()
    freeze_dev_30(records)
    build_ood_5()


if __name__ == "__main__":
    main()
