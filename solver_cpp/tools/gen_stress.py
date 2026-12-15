#!/usr/bin/env python3
"""Generate out-of-distribution stress inputs (circles, 256-vertex stars, 30 types, huge/tiny pieces,
diagonal-only fits, clockwise input, collinear vertices) to exercise the solver beyond the train set.

Usage: python gen_stress.py OUT_DIR
"""
import json
import math
import os
import random
import sys


def star(n_tips: int, r_out: float, r_in: float, n_vertices: int) -> list:
    pts = []
    for k in range(n_vertices):
        a = 2 * math.pi * k / n_vertices
        r = r_in + (r_out - r_in) * (0.5 + 0.5 * math.cos(n_tips * a))
        pts.append([round(r * math.cos(a) + r_out, 6), round(r * math.sin(a) + r_out, 6)])
    return pts


def rect(w: float, h: float) -> list:
    return [[0, 0], [w, 0], [w, h], [0, h]]


def l_shape(w: float, h: float, t: float) -> list:
    return [[0, 0], [w, 0], [w, t], [t, t], [t, h], [0, h]]


def cases() -> dict:
    rnd = random.Random(7)
    c = {}
    c["example"] = [{"id": "R1", "quantity": 2, "vertices": rect(60, 80)}, {"id": "C1", "quantity": 1, "radius": 50}]
    c["circles"] = [{"id": f"C{k}", "quantity": q, "radius": r} for k, (q, r) in enumerate([(2, 120), (3, 45), (4, 17)])]
    c["stars256_30types"] = [
        {"id": f"S{k}", "quantity": 2 if k < 10 else 1,
         "vertices": star(rnd.randint(3, 9), rnd.uniform(60, 220), rnd.uniform(20, 55), 256)}
        for k in range(30)
    ]
    c["l_shapes_and_circles"] = [
        {"id": "L1", "quantity": 3, "vertices": l_shape(400, 300, 60)},
        {"id": "L2", "quantity": 2, "vertices": l_shape(250, 500, 40)},
        {"id": "Ring", "quantity": 4, "radius": 35},
    ]
    c["huge_n1"] = [{"id": "Big", "quantity": 1, "vertices": rect(5000, 1400)}, {"id": "s", "quantity": 1, "vertices": rect(50, 50)}]
    c["no_fit_n0"] = [{"id": "Too long", "quantity": 1, "vertices": rect(7000, 100)}]
    c["diagonal_only"] = [{"id": "Rod", "quantity": 1, "vertices": rect(6100, 40)}]
    c["tiny_pieces"] = [{"id": "t1", "quantity": 4, "vertices": rect(30, 20)}, {"id": "dot", "quantity": 1, "radius": 6}]
    cw = l_shape(300, 200, 50)[::-1]
    collinear = [[0, 0], [100, 0], [200, 0], [300, 0], [300, 100], [150, 100], [0, 100], [0, 50]]
    c["clockwise_collinear"] = [{"id": "CW", "quantity": 2, "vertices": cw}, {"id": "COL", "quantity": 3, "vertices": collinear}]
    return c


def main() -> None:
    out = sys.argv[1] if len(sys.argv) > 1 else "stress"
    os.makedirs(out, exist_ok=True)
    for name, pieces in cases().items():
        with open(os.path.join(out, f"{name}.json"), "w", encoding="utf-8") as f:
            json.dump({"L": 6000, "W": 1500, "pieces": pieces}, f)
    print(f"wrote {len(cases())} files to {out}")


if __name__ == "__main__":
    main()
