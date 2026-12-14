#!/usr/bin/env python3
"""python bench/compare.py vA vB  → per-file and total differences of two bench result tags."""
import csv, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load(tag):
    p = tag if os.path.isfile(tag) else os.path.join(ROOT, f"bench/results/{tag}.csv")
    return {r["file"]: r for r in csv.DictReader(open(p))}

a, b = load(sys.argv[1]), load(sys.argv[2])
common = sorted(set(a) & set(b))
better = worse = 0
print(f"{'file':40s} {'A':>4s} {'B':>4s} {'ub':>4s} {'Δ':>4s}")
for f in common:
    na, nb = int(a[f]["n"]), int(b[f]["n"])
    if na != nb:
        print(f"{f:40s} {na:4d} {nb:4d} {a[f]['n_ub']:>4s} {nb - na:+4d}")
    better += nb > na; worse += nb < na
sa = sum(int(a[f]["n"]) for f in common); sb = sum(int(b[f]["n"]) for f in common); su = sum(int(a[f]["n_ub"]) for f in common)
va = sum(a[f]["valid"] == "True" for f in common); vb = sum(b[f]["valid"] == "True" for f in common)
ta = max(float(a[f]["time_s"]) for f in common); tb = max(float(b[f]["time_s"]) for f in common)
print(f"\nfiles {len(common)} | sum n: A={sa} B={sb} (Δ {sb - sa:+d}) | n_ub={su} | ratio A={sa/su:.4f} B={sb/su:.4f}")
print(f"valid A={va} B={vb} | max time A={ta:.1f}s B={tb:.1f}s | B better on {better}, worse on {worse}")
