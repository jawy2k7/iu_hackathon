#!/usr/bin/env python3
"""Synthetic out-of-distribution instances (hidden-test simulation).

python tools/gen_synth.py --n 500 --seed 42 --out data/synth
Categories: rect, trapezoid, circle, circle_mix, ltu, star, poly256, many_types (20-30 types),
huge (n_UB 0/1/2, incl. pieces larger than the sheet), train_mix (pieces from several train files).
Every polygon is simple and CCW; circles have integer radius. Writes MANIFEST.json.
"""
import argparse, glob, json, math, os, random

L, W = 6000, 1500


def area(v):
    return 0.5 * sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))


def norm(v, nd=3):
    v = [[round(x, nd), round(y, nd)] for x, y in v]
    out = []
    for p in v:
        if not out or p != out[-1]:
            out.append(p)
    if out[0] == out[-1]:
        out.pop()
    if area(out) < 0:
        out.reverse()
    mx, my = min(p[0] for p in out), min(p[1] for p in out)
    return [[round(x - mx, nd), round(y - my, nd)] for x, y in out]


def scale(v, s):
    return [[x * s, y * s] for x, y in v]


def shape_rect(rng):
    w, h = rng.uniform(0.3, 3), 1.0
    return [[0, 0], [w, 0], [w, h], [0, h]]


def shape_trap(rng):
    n = rng.randint(4, 8)
    w = rng.uniform(1, 3)
    top = sorted(rng.uniform(0, w) for _ in range(2))
    pts = [[0, 0], [w, 0], [top[1], 1], [top[0], 1]]
    if n > 4:  # cut corners → up to 8 vertices, still convex
        c = rng.uniform(0.05, 0.2)
        pts = [[c, 0], [w - c, 0], [w, c], [top[1] + c * 0.5, 1], [top[0] - c * 0.5 if top[0] > c else top[0], 1], [0, c]]
    return pts


def shape_ltu(rng):
    k = rng.choice("LTU")
    a, b, t = rng.uniform(1, 3), rng.uniform(1, 3), rng.uniform(0.2, 0.45)
    if k == "L":
        return [[0, 0], [a, 0], [a, t], [t, t], [t, b], [0, b]]
    if k == "T":
        s = (a - t) / 2
        return [[s, 0], [s + t, 0], [s + t, b - t], [a, b - t], [a, b], [0, b], [0, b - t], [s, b - t]]
    return [[0, 0], [a, 0], [a, b], [a - t, b], [a - t, t], [t, t], [t, b], [0, b]]


def shape_star(rng):
    n = rng.randint(4, 12)
    r1, r2 = 1.0, rng.uniform(0.3, 0.7)
    rot = rng.uniform(0, math.pi)
    return [[(r1 if i % 2 == 0 else r2) * math.cos(rot + math.pi * i / n), (r1 if i % 2 == 0 else r2) * math.sin(rot + math.pi * i / n)] for i in range(2 * n)]


def shape_blob(rng, nv=256):
    harm = [(k, rng.uniform(0, 0.25 / k), rng.uniform(0, 2 * math.pi)) for k in range(2, 7)]
    ax = rng.uniform(1, 2.5)
    pts = []
    for i in range(nv):
        t = 2 * math.pi * i / nv
        r = 1 + sum(a * math.cos(k * t + p) for k, a, p in harm)
        pts.append([ax * r * math.cos(t), r * math.sin(t)])
    return pts


def train_pool(root):
    pool = []
    for f in sorted(glob.glob(os.path.join(root, "data/train/*.json")))[::7]:
        pool += [p["vertices"] for p in json.load(open(f))["pieces"]]
    return pool


def make(cat, rng, pool):
    """returns list of (kind, data, qty); polygons unscaled."""
    if cat == "many_types":
        ntypes = rng.randint(20, 30)
    elif cat in ("circle",):
        ntypes = rng.randint(1, 6)
    else:
        ntypes = rng.randint(3, 16)
    gens = {
        "rect": [shape_rect], "trapezoid": [shape_trap], "ltu": [shape_ltu], "star": [shape_star],
        "poly256": [shape_blob], "many_types": [shape_rect, shape_trap, shape_ltu, shape_star, shape_blob],
        "huge": [shape_rect, shape_ltu, shape_blob], "train_mix": None, "circle_mix": [shape_rect, shape_ltu, shape_star],
    }
    items = []
    for i in range(ntypes):
        q = rng.choice([1, 1, 1, 2, 2, 3, 4])
        if cat == "circle" or (cat == "circle_mix" and i % 2 == 0):
            items.append(("circle", rng.uniform(0.3, 1.5), q))
        elif cat == "train_mix":
            items.append(("poly", [list(map(float, p)) for p in rng.choice(pool)], q))
        else:
            items.append(("poly", rng.choice(gens[cat])(rng), q))
        # random per-type size factor
        items[-1] = items[-1] + (rng.uniform(0.3, 1.5) if cat != "train_mix" else 1.0,)
    return items


def build(cat, rng, pool, idx):
    items = make(cat, rng, pool)
    if cat == "huge":
        n_target = rng.choice([0, 1, 1, 2, 2])
    else:
        n_target = rng.choice([2, 3, 5, 8, 12, 20, 30, 45, 60])
    # base areas
    base = []
    for kind, d, q, f in items:
        if kind == "circle":
            base.append(math.pi * (d * f) ** 2 * q)
        else:
            base.append(abs(area(d)) * f * f * q)
    target_set_area = L * W * (0.55 if n_target else 1.3) / max(n_target, 1)
    s = math.sqrt(target_set_area / sum(base))
    pieces = []
    for i, (kind, d, q, f) in enumerate(items):
        pid = f"P{i}" if rng.random() < 0.5 else f"piece_{i}"
        if kind == "circle":
            r = max(1, int(round(d * f * s)))
            pieces.append({"id": pid, "quantity": q, "radius": r})
        else:
            pieces.append({"id": pid, "quantity": q, "vertices": norm(scale(d, f * s), rng.choice([0, 1, 3]))})
    if cat == "huge" and n_target == 0:
        # one piece wider than the sheet in every orientation
        pieces[0] = {"id": pieces[0]["id"], "quantity": 1, "vertices": [[0, 0], [1700, 0], [1700, 1700], [0, 1700]]}
    inst = {"pieces": pieces}
    if rng.random() < 0.7:
        inst = {"L": L, "W": W, **inst}
    return inst, n_target


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="data/synth")
    a = ap.parse_args()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, a.out) if not os.path.isabs(a.out) else a.out
    os.makedirs(out, exist_ok=True)
    rng = random.Random(a.seed)
    pool = train_pool(root)
    cats = ["rect", "trapezoid", "circle", "circle_mix", "ltu", "star", "poly256", "many_types", "huge", "train_mix"]
    manifest = []
    for i in range(a.n):
        cat = cats[i % len(cats)]
        inst, nt = build(cat, rng, pool, i)
        name = f"synth_{i:06d}.json"
        with open(os.path.join(out, name), "w") as fh:
            json.dump(inst, fh, separators=(",", ":"))
        manifest.append({"file": name, "category": cat, "n_types": len(inst["pieces"]),
                         "pieces_per_set": sum(p["quantity"] for p in inst["pieces"]), "design_n": nt})
    json.dump({"seed": a.seed, "n": a.n, "files": manifest}, open(os.path.join(out, "MANIFEST.json"), "w"), indent=1)
    print(f"wrote {a.n} files to {out}")


if __name__ == "__main__":
    main()
