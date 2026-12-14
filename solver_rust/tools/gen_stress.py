#!/usr/bin/env python3
"""Stress inputs (task 6.3): circles only, 256-vertex blobs, 30 types, n_UB = 0/1/2,
piece larger than the sheet, single tiny piece, L/W/g given explicitly, g = 0 and g = 3.
python tools/gen_stress.py → data/stress/*.json"""
import json, math, os
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.join(root, "data/stress"); os.makedirs(out, exist_ok=True)

def blob(n, a, b, k=5, amp=0.15):
    return [[round(a * (1 + amp * math.cos(k * 2 * math.pi * i / n)) * math.cos(2 * math.pi * i / n) + a * 1.2, 4),
             round(b * (1 + amp * math.cos(k * 2 * math.pi * i / n)) * math.sin(2 * math.pi * i / n) + b * 1.2, 4)] for i in range(n)]

def rect(w, h): return [[0, 0], [w, 0], [w, h], [0, h]]

cases = {
  "circles_only": {"pieces": [{"id": "C1", "quantity": 3, "radius": 120}, {"id": "C2", "quantity": 5, "radius": 37}, {"id": "C3", "quantity": 1, "shape": "circle", "radius": 300, "x0": 10, "y0": 5}]},
  "poly256": {"pieces": [{"id": f"B{i}", "quantity": 2, "vertices": blob(256, 120 + 30 * i, 80 + 10 * i, 3 + i)} for i in range(4)]},
  "types30": {"pieces": [{"id": f"T{i}", "quantity": 1 + i % 3, "vertices": rect(40 + 7 * i, 25 + 3 * (i % 7))} for i in range(30)]},
  "nub0_too_wide": {"pieces": [{"id": "BIG", "quantity": 1, "vertices": rect(1700, 1700)}, {"id": "s", "quantity": 1, "vertices": rect(10, 10)}]},
  "nub0_too_long_circle": {"pieces": [{"id": "C", "quantity": 1, "radius": 800}]},
  "nub1": {"pieces": [{"id": "A", "quantity": 1, "vertices": rect(3500, 1400)}, {"id": "B", "quantity": 2, "vertices": rect(1000, 600)}]},
  "nub2": {"pieces": [{"id": "A", "quantity": 1, "vertices": rect(2900, 1490)}]},
  "exact_fit_4": {"pieces": [{"id": "Q", "quantity": 1, "vertices": rect(1499, 1499)}]},
  "tiny_single": {"pieces": [{"id": "x", "quantity": 1, "vertices": [[0, 0], [1, 0], [0.5, 1]]}]},
  "mixed_circle_concave": {"pieces": [{"id": "C", "quantity": 2, "radius": 90}, {"id": "L", "quantity": 2, "vertices": [[0, 0], [300, 0], [300, 60], [60, 60], [60, 250], [0, 250]]}]},
  "explicit_LWg": {"L": 3000, "W": 1000, "g": 1, "pieces": [{"id": "A", "quantity": 2, "vertices": rect(200, 120)}]},
  "gap3": {"L": 6000, "W": 1500, "g": 3, "pieces": [{"id": "A", "quantity": 2, "vertices": rect(200, 120)}, {"id": "B", "quantity": 1, "radius": 50}]},
  "closing_vertex_dup": {"pieces": [{"id": "A", "quantity": 1, "vertices": [[0, 0], [100, 0], [100, 50], [0, 50], [0, 0]]}]},
  "count_field": {"pieces": [{"id": "A", "count": 3, "vertices": rect(100, 50)}]},
}
for k, v in cases.items():
    json.dump(v, open(os.path.join(out, f"stress_{k}.json"), "w"))
print(len(cases), "stress files")
