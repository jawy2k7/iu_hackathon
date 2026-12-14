#!/usr/bin/env python3
"""python bench/merge.py <dir-with-shard-csvs> <tag> → bench/results/<tag>-{train,synth}.csv + markdown summary."""
import csv, glob, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src, tag = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(ROOT, "bench/results"), exist_ok=True)
for part in ("train", "synth"):
    rows = [r for f in sorted(glob.glob(os.path.join(src, f"{tag}-{part}.shard*.csv"))) for r in csv.DictReader(open(f))]
    if not rows:
        continue
    rows.sort(key=lambda r: r["file"])
    with open(os.path.join(ROOT, f"bench/results/{tag}-{part}.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    n = sum(int(r["n"]) for r in rows); u = sum(int(r["n_ub"]) for r in rows)
    v = sum(r["valid"] == "True" for r in rows)
    ts = sorted(float(r["time_s"]) for r in rows)
    opt = sum(int(r["n"]) == int(r["n_ub"]) for r in rows)
    print(f"### {part}: {len(rows)} files")
    print(f"- valid: {v}/{len(rows)}\n- sum n: {n} / sum n_ub {u} = {n/max(u,1):.4f}\n- proven optimal (n = n_ub): {opt}")
    print(f"- time P50 {ts[len(ts)//2]:.1f}s, P90 {ts[int(len(ts)*0.9)]:.1f}s, max {ts[-1]:.1f}s\n")
