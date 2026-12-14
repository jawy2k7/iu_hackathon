#!/usr/bin/env python3
"""~40 geometric features per input file (task 5.1).

python ai/features.py data/train data/synth -o ai/data/features.csv
Pure stdlib. Features are order-invariant summaries of the piece multiset of one set.
"""
import argparse, csv, glob, json, math, os


def area(v):
    return abs(sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))) / 2


def perim(v):
    return sum(math.dist(v[i], v[(i + 1) % len(v)]) for i in range(len(v)))


def hull(p):
    p = sorted(set(map(tuple, p)))
    if len(p) < 3:
        return p
    cr = lambda o, a, c: (a[0] - o[0]) * (c[1] - o[1]) - (a[1] - o[1]) * (c[0] - o[0])
    lo, up = [], []
    for q in p:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0: lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(up) >= 2 and cr(up[-2], up[-1], q) <= 0: up.pop()
        up.append(q)
    return lo[:-1] + up[:-1]


def min_width_and_len(v):
    h = hull(v)
    best = (float("inf"), 0.0)
    for i in range(len(h)):
        a, b = h[i], h[(i + 1) % len(h)]
        L = math.dist(a, b)
        if L == 0: continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        ws = [abs((p[0] - a[0]) * uy - (p[1] - a[1]) * ux) for p in h]
        ls = [(p[0] - a[0]) * ux + (p[1] - a[1]) * uy for p in h]
        if max(ws) < best[0]:
            best = (max(ws), max(ls) - min(ls))
    return best


def circle_poly(r):
    return [[r * math.cos(2 * math.pi * k / 64), r * math.sin(2 * math.pi * k / 64)] for k in range(64)]


def features(path):
    d = json.load(open(path))
    L, W, g = d.get("L", 6000), d.get("W", 1500), d.get("g", 1)
    rows = []
    for p in d["pieces"]:
        q = p.get("quantity", p.get("count", 1))
        circ = p.get("radius") is not None or p.get("shape") == "circle"
        v = circle_poly(p["radius"]) if circ else p["vertices"]
        a = math.pi * p["radius"] ** 2 if circ else area(v)
        pe = 2 * math.pi * p["radius"] if circ else perim(v)
        ha = area(hull(v)) if not circ else a
        mw, ml = (2 * p["radius"], 2 * p["radius"]) if circ else min_width_and_len(v)
        xs = [x for x, _ in v]; ys = [y for _, y in v]
        rect = (not circ) and abs(a - (max(xs) - min(xs)) * (max(ys) - min(ys))) < 1e-6 * a
        rows.append(dict(q=q, a=a, p=pe, conv=a / ha if ha else 1, mw=mw, ml=ml, nv=0 if circ else len(v), circ=circ, rect=rect))
    A = sum(r["q"] * r["a"] for r in rows)
    Ak = sum(r["q"] * (r["a"] + 0.5 * g * r["p"] + math.pi * (g / 2) ** 2) for r in rows)
    n_pieces = sum(r["q"] for r in rows)
    areas = sorted([r["a"] for r in rows for _ in range(r["q"])], reverse=True)
    f = {
        "file": os.path.basename(path),
        "n_types": len(rows), "pieces_per_set": n_pieces,
        "set_area": A, "set_area_kerf": Ak, "n_ub_area": math.floor(L * W / A), "n_ub_kerf": math.floor((L + g) * (W + g) / Ak),
        "util_needed_ub": (math.floor(L * W / Ak) * A) / (L * W),
        "pieces_ub": math.floor(L * W / Ak) * n_pieces,
        "top1_share": areas[0] / A, "top4_share": sum(areas[:4]) / A,
        "small_frac": sum(1 for x in areas if x < 0.1 * areas[0]) / len(areas),
        "area_mean": A / n_pieces, "area_cv": (sum((x - A / n_pieces) ** 2 for x in areas) / len(areas)) ** 0.5 / (A / n_pieces),
        "convexity_wmean": sum(r["q"] * r["a"] * r["conv"] for r in rows) / A,
        "convexity_min": min(r["conv"] for r in rows),
        "minwidth_max": max(r["mw"] for r in rows), "minwidth_max_over_W": max(r["mw"] for r in rows) / W,
        "len_max": max(r["ml"] for r in rows), "len_max_over_L": max(r["ml"] for r in rows) / L,
        "elong_wmean": sum(r["q"] * r["a"] * (r["ml"] / max(r["mw"], 1e-9)) for r in rows) / A,
        "elong_max": max(r["ml"] / max(r["mw"], 1e-9) for r in rows),
        "verts_mean": sum(r["nv"] for r in rows) / len(rows), "verts_max": max(r["nv"] for r in rows),
        "has_circle": int(any(r["circ"] for r in rows)), "circle_area_frac": sum(r["q"] * r["a"] for r in rows if r["circ"]) / A,
        "rect_frac": sum(r["q"] * r["a"] for r in rows if r["rect"]) / A,
        "qty_max": max(r["q"] for r in rows), "qty_mean": n_pieces / len(rows),
        "perim_area_ratio": sum(r["q"] * r["p"] for r in rows) / math.sqrt(A) / n_pieces,
        "kerf_overhead": Ak / A - 1,
        "bbox_fill_wmean": None,
        "sheet_L": L, "sheet_W": W, "gap": g,
    }
    # bbox fill (area / min-width-rect area) weighted
    f["bbox_fill_wmean"] = sum(r["q"] * r["a"] * min(1.0, r["a"] / max(r["mw"] * r["ml"], 1e-9)) for r in rows) / A
    f["big_pieces_frac"] = sum(1 for r in rows for _ in range(r["q"]) if r["a"] > 0.05 * L * W / max(f["n_ub_kerf"], 1)) / n_pieces
    f["minwidth_mean"] = sum(r["mw"] for r in rows) / len(rows)
    f["len_mean"] = sum(r["ml"] for r in rows) / len(rows)
    f["types_qty1_frac"] = sum(1 for r in rows if r["q"] == 1) / len(rows)
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="+"); ap.add_argument("-o", default="ai/data/features.csv")
    a = ap.parse_args()
    files = []
    for d in a.dirs:
        files += sorted(glob.glob(os.path.join(d, "set_*.json")) + glob.glob(os.path.join(d, "synth_*.json")))
    rows = [features(f) for f in files]
    os.makedirs(os.path.dirname(a.o) or ".", exist_ok=True)
    with open(a.o, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} files, {len(rows[0]) - 1} features -> {a.o}")


if __name__ == "__main__":
    main()
