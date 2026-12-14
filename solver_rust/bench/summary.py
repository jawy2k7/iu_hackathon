#!/usr/bin/env python3
"""python bench/summary.py results.csv → one-line markdown summary."""
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1])))
n = sum(int(r["n"]) for r in rows); u = sum(int(r["n_ub"]) for r in rows)
v = sum(r["valid"] == "True" for r in rows); ts = sorted(float(r["time_s"]) for r in rows)
print(f"### {sys.argv[1]}: {len(rows)} files, valid {v}, sum n {n} / n_ub {u} = {n/max(u,1):.4f}, "
      f"P50 {ts[len(ts)//2]:.1f}s, P90 {ts[int(len(ts)*0.9)]:.1f}s, max {ts[-1]:.1f}s")
