#!/usr/bin/env python3
"""Independent verifier (shapely) — second opinion on the web-checker port.

Usage: python checker/verify.py <input.json> <output.json>
Prints JSON {valid, n, errors:[...]}. Geometry via shapely (GEOS), NOT a port of the web code:
- pose → vertices with the web convention (area centroid G, R = max|v-G|, (x+R,y+R)+Rot(θ)(v-G))
- inside sheet: bbox within [0,L]x[0,W] (tol 1e-6)
- gap: shapely distance >= g - 1e-6 (no intersection), circles analytic (shapely buffer-free)
- kits: each set_id has exactly quantity of each piece.
"""
import json, math, sys
from shapely.geometry import Polygon, Point, box
from shapely.strtree import STRtree


def area_centroid(v):
    a = cx = cy = 0.0
    n = len(v)
    for i in range(n):
        x0, y0 = v[i]; x1, y1 = v[(i + 1) % n]
        m = x0 * y1 - x1 * y0
        a += m; cx += (x0 + x1) * m; cy += (y0 + y1) * m
    return (0.0, 0.0) if a == 0 else (cx / (3 * a), cy / (3 * a))


def pose_vertices(v, rot, x, y):
    gx, gy = area_centroid(v)
    R = max(math.hypot(px - gx, py - gy) for px, py in v)
    t = math.radians(rot); c, s = math.cos(t), math.sin(t)
    return [(x + R + (px - gx) * c - (py - gy) * s, y + R + (px - gx) * s + (py - gy) * c) for px, py in v]


def load_input(path_or_obj):
    d = json.load(open(path_or_obj)) if isinstance(path_or_obj, str) else path_or_obj
    pieces = {}
    for p in d["pieces"]:
        q = p.get("quantity", p.get("count", 1))
        if p.get("radius") is not None or p.get("shape") == "circle":
            pieces[p["id"]] = {"q": q, "r": p["radius"]}
        else:
            v = [tuple(map(float, xy[:2])) for xy in p["vertices"]]
            v = [pt for i, pt in enumerate(v) if i == 0 or pt != v[i - 1]]
            if len(v) > 1 and v[0] == v[-1]:
                v.pop()
            pieces[p["id"]] = {"q": q, "v": v}
    return d.get("L", 6000), d.get("W", 1500), d.get("g", 1), pieces


def match_piece(pieces, pid):
    if pid in pieces:
        return pid
    ids = list(pieces)
    for i, k in enumerate(ids):  # displayCode A,B,..,Z,AA.. + digits
        code, t = "", i + 1
        while t > 0:
            t -= 1; code = chr(65 + t % 26) + code; t //= 26
        if pid.startswith(code) and pid[len(code):].isdigit():
            return k
    return None


def verify(inp, out, tol=1e-6):
    L, W, g, pieces = load_input(inp)
    errs = []
    shapes = []
    kits = {}
    for i, pl in enumerate(out["placements"]):
        pid = match_piece(pieces, pl.get("piece_id"))
        if pid is None:
            errs.append(("UNKNOWN_PIECE", i)); continue
        sid = pl.get("set_id")
        if not isinstance(sid, int) or sid < 0:
            errs.append(("BAD_SET", i)); continue
        kits.setdefault(sid, {}).setdefault(pid, 0)
        kits[sid][pid] += 1
        P = pieces[pid]
        if "r" in P:
            cx, cy = pl["center"]
            geom = Point(cx, cy); r = P["r"]
            bb = (cx - r, cy - r, cx + r, cy + r)
        else:
            rot = pl["rotation"]
            if not (0 <= rot < 360):
                errs.append(("BAD_ROTATION", i)); continue
            vv = pose_vertices(P["v"], rot, pl["x"], pl["y"])
            geom = Polygon(vv); r = 0.0
            xs = [a for a, _ in vv]; ys = [b for _, b in vv]
            bb = (min(xs), min(ys), max(xs), max(ys))
        if bb[0] < -tol or bb[1] < -tol or bb[2] > L + tol or bb[3] > W + tol:
            errs.append(("OUT_OF_SHEET", i))
        shapes.append((i, geom, r, bb))
    tree = STRtree([box(*s[3]) for s in shapes])
    for a, (ia, ga, ra, bba) in enumerate(shapes):
        x0, y0, x1, y1 = bba
        e = g + 1.0
        for b in tree.query(box(x0 - e, y0 - e, x1 + e, y1 + e)):
            b = int(b)
            if b <= a:
                continue
            ib, gb, rb, _ = shapes[b]
            need = g - tol + ra + rb
            if ga.intersects(gb) and not (ra or rb):
                errs.append(("GAP_VIOLATION", ia, ib)); continue
            if ga.distance(gb) < need:
                errs.append(("GAP_VIOLATION", ia, ib))
    for sid, cnt in kits.items():
        if any(cnt.get(k, 0) != P["q"] for k, P in pieces.items()):
            errs.append(("INCOMPLETE_KIT", sid))
    valid = not errs
    return {"valid": valid, "n": len(kits) if valid else 0, "errors": errs[:50]}


if __name__ == "__main__":
    r = verify(sys.argv[1], json.load(open(sys.argv[2])))
    print(json.dumps(r))
    sys.exit(0 if r["valid"] else 1)
