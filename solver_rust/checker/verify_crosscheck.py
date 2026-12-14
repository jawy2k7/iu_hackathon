#!/usr/bin/env python3
"""Cross-check the Node port (web_checker.mjs) against the shapely verifier on random pairs.

python checker/verify_crosscheck.py --n 5000 [--seed 1]
Each case: 2 pieces (train polygons, random convex/concave shapes, circles), random rotations, second
piece pushed to a target distance in [0, 3] mm (plus some overlaps / sheet-edge cases).
Disagreements where the shapely distance is outside [0.999, 1.001] mm are reported (exit 1 if any).
"""
import argparse, glob, json, math, os, random, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from verify import pose_vertices, verify
from shapely.geometry import Polygon, Point

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def rand_shape(rng, pool):
    k = rng.random()
    if k < 0.6:
        return {"vertices": rng.choice(pool)}
    if k < 0.75:
        return {"radius": rng.randint(5, 200)}
    if k < 0.9:  # random star-ish (concave) polygon
        n = rng.randint(5, 30); r0 = rng.uniform(20, 300)
        pts = []
        for i in range(n):
            a = 2 * math.pi * i / n; r = r0 * rng.uniform(0.4, 1.0)
            pts.append([round(r * math.cos(a), rng.choice([0, 3])), round(r * math.sin(a), rng.choice([0, 3]))])
        return {"vertices": pts}
    w, h = rng.randint(5, 400), rng.randint(5, 400)  # integer rectangle (BigInt path when rot 0/90/..)
    return {"vertices": [[0, 0], [w, 0], [w, h], [0, h]]}


def geom(shape, pose):
    if "radius" in shape:
        return Point(pose["center"])  # point; distance handled with radius
    return Polygon(pose_vertices([tuple(v) for v in shape["vertices"]], pose["rotation"], pose["x"], pose["y"]))


def dist(sa, pa, sb, pb):
    ga, gb = geom(sa, pa), geom(sb, pb)
    d = ga.distance(gb)
    if ga.intersects(gb) and not ("radius" in sa or "radius" in sb):
        return -1.0
    return d - sa.get("radius", 0) - sb.get("radius", 0)


def mkpose(shape, rot, x, y):
    if "radius" in shape:
        return {"center": [x + shape["radius"], y + shape["radius"]]}
    return {"rotation": rot, "x": x, "y": y}


def shifted(shape, pose, dx, dy):
    p = dict(pose)
    if "center" in p:
        p["center"] = [p["center"][0] + dx, p["center"][1] + dy]
    else:
        p["x"] += dx; p["y"] += dy
    return p


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=5000); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(); rng = random.Random(a.seed)
    pool = []
    for f in sorted(glob.glob(os.path.join(ROOT, "data/train/*.json")))[:200]:
        pool += [p["vertices"] for p in json.load(open(f))["pieces"]]
    cases, dists = [], []
    while len(cases) < a.n:
        sa, sb = rand_shape(rng, pool), rand_shape(rng, pool)
        ra = rng.choice([0, 90, 180, 270, rng.uniform(0, 360)]); rb = rng.choice([0, 90, 180, 270, rng.uniform(0, 360)])
        pa = mkpose(sa, ra, 2000.0, 600.0)
        pb0 = mkpose(sb, rb, 2000.0, 600.0)
        ang = rng.uniform(0, 2 * math.pi); ux, uy = math.cos(ang), math.sin(ang)
        target = rng.choice([rng.uniform(0, 3), rng.uniform(0.99, 1.01), rng.uniform(-50, 0), rng.uniform(3, 20)])
        lo, hi = 0.0, 2000.0
        if target < 0:
            t = rng.uniform(0, 30)
        else:
            for _ in range(60):
                mid = (lo + hi) / 2
                if dist(sa, pa, sb, shifted(sb, pb0, mid * ux, mid * uy)) < target: lo = mid
                else: hi = mid
            t = hi
        pb = shifted(sb, pb0, t * ux, t * uy)
        d = dist(sa, pa, sb, pb)
        inp = {"L": 6000, "W": 1500, "pieces": [dict(id="P", quantity=1, **sa), dict(id="Q", quantity=1, **sb)]}
        out = {"placements": [dict(set_id=0, piece_id="P", **pa), dict(set_id=0, piece_id="Q", **pb)]}
        cases.append({"input": inp, "output": out}); dists.append(d)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(cases, fh); path = fh.name
    node = json.loads(subprocess.check_output(["node", os.path.join(ROOT, "checker/batch_check.mjs"), path]))
    os.unlink(path)
    bad = border = 0
    for i, (c, d, nr) in enumerate(zip(cases, dists, node)):
        pr = verify(c["input"], c["output"])
        if pr["valid"] != nr["valid"]:
            if 0.999 <= d <= 1.001:
                border += 1
            else:
                bad += 1
                if bad <= 20:
                    print("DISAGREE", i, "dist=%.6f" % d, "node", nr, "py", pr["errors"][:3], json.dumps(c)[:300])
    print(json.dumps({"cases": len(cases), "disagree_outside_border": bad, "disagree_in_border": border,
                      "node_valid": sum(r["valid"] for r in node)}))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
