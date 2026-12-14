#!/usr/bin/env python3
"""Parallel benchmark harness.

python bench/run.py --set train|synth|smoke [--jobs N] [--time T] [--tag vX] [--shard i/k] [--limit N]
For each input: run ./target/release/nest (time budget T), then the Node checker, and write
bench/results/<tag>.csv with columns file,n,n_ub,valid,time_s,strategy,t_best (time the best n was found).
"""
import argparse, csv, glob, json, os, subprocess, sys, time, tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEST = os.environ.get("NEST_BIN", os.path.join(ROOT, "target/release/nest"))


def files_for(name):
    if name == "train":
        return sorted(glob.glob(os.path.join(ROOT, "data/train/set_*.json")))
    if name == "synth":
        return sorted(glob.glob(os.path.join(ROOT, "data/synth/synth_*.json")))
    if name == "smoke":
        return [os.path.join(ROOT, l.split("#")[0].strip()) for l in open(os.path.join(ROOT, "bench/smoke.txt")) if l.strip()]
    if os.path.isfile(name):
        return [os.path.join(ROOT, l.split("#")[0].strip()) for l in open(name) if l.strip()]
    raise SystemExit(f"unknown set {name}")


def bounds(paths):
    out = subprocess.run([NEST, "bound", *paths], capture_output=True, text=True, check=True).stdout
    return {json.loads(l)["file"]: json.loads(l)["n_ub"] for l in out.splitlines() if l.strip()}


def run_one(path, t, extra, save_dir=None):
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "out.json")
        t0 = time.time()
        p = subprocess.run([NEST, path, "-o", out, "--time", str(t), *extra], capture_output=True, text=True, timeout=t * 1.5 + 60)
        dt = time.time() - t0
        strategy, t_best = "", ""
        for line in p.stderr.splitlines()[::-1]:
            try:
                js = json.loads(line)
                strategy, t_best = js.get("strategy", ""), js.get("t_best", ""); break
            except Exception:
                pass
        if not os.path.exists(out):
            return dict(n=0, valid=False, time_s=round(dt, 2), t_best="", strategy="CRASH:" + p.stderr[-200:].replace("\n", " "))
        c = subprocess.run(["node", os.path.join(ROOT, "checker/check.mjs"), path, out], capture_output=True, text=True)
        r = json.loads(c.stdout)
        if save_dir and r["valid"]:
            os.makedirs(save_dir, exist_ok=True)
            import shutil
            shutil.copy(out, os.path.join(save_dir, os.path.basename(path)))
        return dict(n=r["n"], valid=r["valid"], time_s=round(dt, 2), strategy=strategy, t_best=t_best)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="smoke")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--time", type=float, default=100)
    ap.add_argument("--tag", default="dev")
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--extra", default="", help="extra args for nest, e.g. '--strategy grid'")
    ap.add_argument("--save-dir", default="", help="copy every valid output to <dir>/<input name>")
    a = ap.parse_args()
    paths = files_for(a.set)
    i, k = map(int, a.shard.split("/"))
    paths = paths[i::k]
    if a.limit:
        paths = paths[: a.limit]
    nub = bounds(paths)
    rows = []
    with ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(run_one, p, a.time, a.extra.split(), a.save_dir or None): p for p in paths}
        for f in futs:
            p = futs[f]
            r = f.result()
            row = dict(file=os.path.relpath(p, ROOT), n=r["n"], n_ub=nub[p], valid=r["valid"], time_s=r["time_s"], strategy=r["strategy"], t_best=r["t_best"])
            rows.append(row)
            print(f"{row['file']}: n={row['n']}/{row['n_ub']} valid={row['valid']} {row['time_s']}s {row['strategy']}", flush=True)
    os.makedirs(os.path.join(ROOT, "bench/results"), exist_ok=True)
    suffix = "" if a.shard == "0/1" else f".shard{i}of{k}"
    dest = os.path.join(ROOT, f"bench/results/{a.tag}{suffix}.csv")
    with open(dest, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "n", "n_ub", "valid", "time_s", "strategy", "t_best"])
        w.writeheader(); w.writerows(sorted(rows, key=lambda r: r["file"]))
    tn, tu = sum(r["n"] for r in rows), sum(r["n_ub"] for r in rows)
    nv = sum(1 for r in rows if r["valid"])
    print(json.dumps({"tag": a.tag, "files": len(rows), "valid": nv, "sum_n": tn, "sum_n_ub": tu,
                      "ratio": round(tn / tu, 4) if tu else 0, "max_time": max((r["time_s"] for r in rows), default=0),
                      "optimal": sum(1 for r in rows if r["n"] == r["n_ub"])}))
    print("wrote", dest)


if __name__ == "__main__":
    main()
