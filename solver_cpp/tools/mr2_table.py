#!/usr/bin/env python3
"""Bang L*(N), u(N) cho mot de (bai c). Moi N chay nest --sets N, roi sua bang bang T2.

T2: L*(n) khong giam theo n, nen L(n) := min(L(n), L(m)) voi m > n (bo bot bo khoi so do m bo van hop le).
Cot 'nguon' = 'truc_tiep' hoac 'T2:m' (lay tu so do m bo). Chi N nao vua vai 6000 mm moi vao bang.
  python solver_cpp/tools/mr2_table.py ../ITHackathon/train/set_000000.json --N max --time 10 --out results/mr2/bang_000000.csv
"""
import argparse, csv, json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
NEST = os.path.join(HERE, "..", "bin", "nest")


def run(args):
    path, n, secs = args
    with tempfile.TemporaryDirectory() as td:
        rep = os.path.join(td, "r.json")
        subprocess.run([NEST, path, os.path.join(td, "o.json"), "--sets", str(n), "--time", str(secs), "--threads", "2",
                        "--quiet", "--report", rep], stderr=subprocess.DEVNULL)
        return n, json.load(open(rep))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input"); ap.add_argument("--N", default="max", help="vd 1-20, hoac max = toi can dien tich"); ap.add_argument("--time", type=float, default=10)
    ap.add_argument("--jobs", type=int, default=2); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d0 = json.load(open(a.input))
    def area(p):
        if "radius" in p: return 3.141592653589793 * p["radius"] ** 2
        v = p["vertices"]; return abs(sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))) / 2
    nmax = int(d0["L"] * d0["W"] // sum(area(p) * p["quantity"] for p in d0["pieces"]))
    lo, hi = (1, nmax) if a.N == "max" else map(int, a.N.split("-"))
    with ThreadPoolExecutor(a.jobs) as ex:
        res = dict(ex.map(run, [(a.input, n, a.time) for n in range(lo, hi + 1)]))
    ok = {n: r for n, r in res.items() if r["status"] == "ok"}
    d = json.load(open(a.input)); W = d["W"]
    rows, best = [], None
    for n in sorted(ok, reverse=True):   # tu N lon xuong: min cua L(m), m >= n
        r = ok[n]
        if best is None or r["length"] < best[0]: best = (r["length"], n)
        L, src = best[0], ("truc_tiep" if best[1] == n else f"T2:{best[1]}")
        u = n * (r["density"] * W * r["length"] / r["sets"]) / (W * L)   # n*A/(W*L), A = dien tich 1 bo
        rows.append([n, round(r["length"], 2), round(L, 2), src, round(u, 4), round(6000 - L, 1)])
    rows.sort()
    with open(a.out, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["N", "L_truc_tiep", "L_sau_T2", "nguon", "u", "khuc_ton_mm"]); w.writerows(rows)
    bu = max(rows, key=lambda r: r[4])
    print(f"{len(rows)} dong -> {a.out}; u cao nhat {bu[4]} tai N={bu[0]}")


if __name__ == "__main__":
    main()
