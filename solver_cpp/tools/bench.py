#!/usr/bin/env python3
"""Run the solver on several inputs, verify every output with checker.py and summarise.

Usage: python bench.py FILE... [--solver PATH] [--time SEC] [--jobs N] [--out DIR] [-- extra solver args]
Example: python solver_cpp/tools/bench.py ../ITHackathon/train/set_00000*.json --time 30 --jobs 2 -- --threads 8
"""
import argparse
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from checker import check  # noqa: E402

DEFAULT_SOLVER = os.path.join(HERE, "..", "bin", "nest.exe" if os.name == "nt" else "nest")
DEFAULT_OUT = os.path.join(HERE, "..", "out", "bench")


def set_area(inst: dict) -> float:
    total = 0.0
    for p in inst["pieces"]:
        if "radius" in p:
            total += p["quantity"] * math.pi * p["radius"] ** 2
        else:
            v = p["vertices"]
            a = sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))
            total += p["quantity"] * abs(a) / 2
    return total


def run_one(path: str, args: argparse.Namespace, extra: list) -> dict:
    out = os.path.join(args.out, os.path.basename(path))
    cmd = [args.solver, path, out, "--time", str(args.time), "--quiet"] + extra
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1.5 * args.time + 30)
    except subprocess.TimeoutExpired:
        proc = subprocess.CompletedProcess(cmd, -1, "", "timeout")
    elapsed = time.perf_counter() - t0
    with open(path, encoding="utf-8") as f:
        inst = json.load(f)
    n_ub = int(inst["L"] * inst["W"] // set_area(inst))
    if proc.returncode != 0 or not os.path.exists(out):
        return {"file": path, "n": 0, "n_ub": n_ub, "valid": False, "time": elapsed, "err": proc.stderr.strip()[-200:]}
    with open(out, encoding="utf-8") as f:
        rep = check(inst, json.load(f), max_tilt=args.max_tilt)
    return {"file": path, "n": rep["n"], "n_ub": n_ub, "valid": rep["valid"], "util": rep["utilization"],
            "tilt": rep["max_tilt_deg"], "time": elapsed, "err": "; ".join(rep["errors"][:2])}


def main() -> None:
    argv = sys.argv[1:]
    extra = []
    if "--" in argv:
        k = argv.index("--")
        argv, extra = argv[:k], argv[k + 1:]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--solver", default=DEFAULT_SOLVER)
    ap.add_argument("--time", type=float, default=30)
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--max-tilt", type=float, default=None, help="verify max polygon axial tilt (deg)")
    args = ap.parse_args(argv)
    os.makedirs(args.out, exist_ok=True)

    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        rows = list(ex.map(lambda p: run_one(p, args, extra), args.files))
    print(f"{'file':<20} {'n':>4} {'n_ub':>5} {'util':>7} {'time':>7}  valid  tilt")
    for r in rows:
        print(f"{os.path.basename(r['file']):<20} {r['n']:>4} {r['n_ub']:>5} {r.get('util', 0):>7.4f} "
              f"{r['time']:>7.1f}  {str(r['valid']):<5}  {r.get('tilt', 0.0):5.2f}deg {r['err']}")
    tot_n, tot_ub = sum(r["n"] for r in rows), sum(r["n_ub"] for r in rows)
    mean_util = sum(r.get("util", 0) for r in rows) / len(rows)
    max_tilt = max(r.get("tilt", 0.0) for r in rows)
    print(f"TOTAL n={tot_n} / n_ub={tot_ub}  mean util={mean_util:.4f}  max_tilt={max_tilt:.2f}deg  invalid={sum(not r['valid'] for r in rows)}")


if __name__ == "__main__":
    main()
