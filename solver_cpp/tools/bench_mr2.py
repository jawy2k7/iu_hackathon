#!/usr/bin/env python3
"""Do L*(N) cho nhieu de, nhieu N, nhieu seed (che do --sets cua bin/nest).

Vi du:
  python solver_cpp/tools/bench_mr2.py --data ../ITHackathon/train --ids 0,46,71 --N 5,10,15 \
      --seeds 1,2 --time 30 --jobs 2 --out results/mr2_demo.csv
Moi dong CSV: de, N, seed, status, sets, L, density, lower_bound, ratio_L_over_lb, valid, secs.
Chay tiep duoc: dong da co trong --out se bi bo qua.
"""
import argparse, csv, json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
NEST = os.path.join(HERE, "..", "bin", "nest")
CHECK = os.path.join(HERE, "checker.py")
COLS = ["de", "N", "seed", "status", "sets", "L", "density", "lower_bound", "ratio", "valid", "secs"]


def nlist(path, spec):
    """'5,10,max': max = so bo toi da theo can dien tich (6000 x W / dien tich 1 bo)."""
    d = json.load(open(path))
    def area(p):
        if "radius" in p: return 3.141592653589793 * p["radius"] ** 2
        v = p["vertices"]; return abs(sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))) / 2
    nmax = max(1, int(d["L"] * d["W"] // sum(area(p) * p["quantity"] for p in d["pieces"])))
    return sorted({nmax if t == "max" else int(t) for t in spec.split(",")})


def one(job):
    path, de, n, seed, secs, threads, extra = job
    with tempfile.TemporaryDirectory() as td:
        out, rep = os.path.join(td, "o.json"), os.path.join(td, "r.json")
        subprocess.run([NEST, path, out, "--sets", str(n), "--time", str(secs), "--seed", str(seed),
                        "--threads", str(threads), "--quiet", "--report", rep] + extra,
                       stderr=subprocess.DEVNULL, timeout=secs * 3 + 30)
        r = json.load(open(rep))
        c = subprocess.run([sys.executable, CHECK, path, out], capture_output=True, text=True).stdout.strip().splitlines()
        valid = bool(c) and c[-1].startswith("valid=True")
    ratio = r["length"] / r["lower_bound"] if r["lower_bound"] > 0 else ""
    return [de, n, seed, r["status"], r["sets"], round(r["length"], 3), r["density"], round(r["lower_bound"], 3),
            round(ratio, 4) if ratio != "" else "", int(valid), round(r["time_s"], 1)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--ids", required=True, help="vd 0,46,71 hoac 0-99")
    ap.add_argument("--N", default="5,10,15")
    ap.add_argument("--seeds", default="1")
    ap.add_argument("--time", type=float, default=30)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--threads", type=int, default=2)
    ap.add_argument("--extra", default="", help="co them cho nest, vd \"--block 5\"")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ids = []
    for p in a.ids.split(","):
        if "-" in p:
            lo, hi = p.split("-"); ids += range(int(lo), int(hi) + 1)
        else:
            ids.append(int(p))
    done = set()
    if os.path.exists(a.out):
        for row in csv.reader(open(a.out)):
            if row and row[0] != "de": done.add((row[0], row[1], row[2]))
    jobs = []
    for i in ids:
        de = f"set_{i:06d}"
        for n in nlist(os.path.join(a.data, de + ".json"), a.N):
            for s in map(int, a.seeds.split(",")):
                if (de, str(n), str(s)) not in done:
                    jobs.append((os.path.join(a.data, de + ".json"), de, n, s, a.time, a.threads, a.extra.split()))
    new = not os.path.exists(a.out)
    with open(a.out, "a", newline="") as f, ThreadPoolExecutor(a.jobs) as ex:
        w = csv.writer(f)
        if new: w.writerow(COLS)
        for row in ex.map(one, jobs):
            w.writerow(row); f.flush()
    print("xong", len(jobs), "luot ->", a.out)


if __name__ == "__main__":
    main()
