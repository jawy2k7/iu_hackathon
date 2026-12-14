#!/usr/bin/env python3
"""Rebuild a bench CSV from GitHub Actions job logs (used when the merge job or artifact download is unavailable).

usage: python3 bench/logs_to_csv.py <job.log>... -o out.csv
Each log line `…Z data/x.json: n=A/B valid=True 12.3s strategy` becomes one row; t_best is left empty
(it is only in the artifact CSV). A file seen twice keeps the row with the larger valid n.
"""
import csv, re, sys

LINE = re.compile(r"(data/\S+\.json): n=(\d+)/(\d+) valid=(\w+) ([\d.]+)s (.*)$")

def main():
    args = sys.argv[1:]
    if "-o" not in args: sys.exit(__doc__)
    i = args.index("-o"); out = args[i + 1]; logs = args[:i] + args[i + 2:]
    best = {}
    for lg in logs:
        for line in open(lg, encoding="utf-8", errors="replace"):
            m = LINE.search(line.rstrip())
            if not m: continue
            f, n, ub, valid, t, strat = m.groups()
            row = {"file": f, "n": int(n), "n_ub": int(ub), "valid": valid, "time_s": float(t), "strategy": strat.strip(), "t_best": ""}
            old = best.get(f)
            key = lambda r: (r["valid"] == "True", r["n"])
            if old is None or key(row) > key(old): best[f] = row
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, ["file", "n", "n_ub", "valid", "time_s", "strategy", "t_best"])
        w.writeheader()
        for f in sorted(best): w.writerow(best[f])
    rows = list(best.values())
    print(f"{len(rows)} files, valid {sum(r['valid'] == 'True' for r in rows)}, sum n {sum(r['n'] for r in rows)}/{sum(r['n_ub'] for r in rows)} -> {out}")

if __name__ == "__main__":
    main()
