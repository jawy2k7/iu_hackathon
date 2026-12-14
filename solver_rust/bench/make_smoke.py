#!/usr/bin/env python3
"""Builds bench/smoke.txt: 10 smallest n_UB, 10 median n_UB, 5 most pieces (n_UB·pieces/set), 5 most concave (incl. set_000902)."""
import csv, json, os
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
b = {r["file"]: int(r["n_ub"]) for r in csv.DictReader(open(os.path.join(root, "bench/bounds_train.csv")))}

def hull(p):
    p = sorted(set(map(tuple, p)))
    cr = lambda o, a, c: (a[0]-o[0])*(c[1]-o[1]) - (a[1]-o[1])*(c[0]-o[0])
    lo, up = [], []
    for q in p:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0: lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(up) >= 2 and cr(up[-2], up[-1], q) <= 0: up.pop()
        up.append(q)
    return lo[:-1] + up[:-1]

def area(v):
    return abs(sum(v[i][0]*v[(i+1)%len(v)][1] - v[(i+1)%len(v)][0]*v[i][1] for i in range(len(v)))) / 2

stats = {}
for f in sorted(b):
    d = json.load(open(os.path.join(root, "data/train", f)))
    a = sum(p["quantity"] * area(p["vertices"]) for p in d["pieces"])
    ha = sum(p["quantity"] * area(hull(p["vertices"])) for p in d["pieces"])
    stats[f] = dict(nub=b[f], pieces=b[f] * sum(p["quantity"] for p in d["pieces"]), concav=1 - a / ha)
files = sorted(stats)
chosen = []
def add(lst, k):
    for f in lst:
        if len([c for c in chosen if c[1] == k]) >= {"small": 10, "median": 10, "many": 5, "concave": 5}[k]: break
        if f not in [c[0] for c in chosen]: chosen.append((f, k))
add(sorted(files, key=lambda f: (stats[f]["nub"], f)), "small")
med = sorted(files, key=lambda f: stats[f]["nub"])[len(files)//2]
add(sorted(files, key=lambda f: (abs(stats[f]["nub"] - stats[med]["nub"]), f)), "median")
add(sorted(files, key=lambda f: -stats[f]["pieces"]), "many")
add(["set_000902.json"] + sorted(files, key=lambda f: -stats[f]["concav"]), "concave")
with open(os.path.join(root, "bench/smoke.txt"), "w") as fh:
    for f, k in chosen:
        fh.write(f"data/train/{f}  # {k} n_ub={stats[f]['nub']} pieces={stats[f]['pieces']} concav={stats[f]['concav']:.3f}\n")
print(len(chosen), "files")
