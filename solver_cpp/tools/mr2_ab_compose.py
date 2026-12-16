#!/usr/bin/env python3
"""A/B tren tap phat trien: ghep khoi (DP tren khoi 1..K) vs chay thang (--sets N), cung ngan sach/de.
Moi de chay khoi 1..K mot lan, DP cho nhieu N. Ghi CSV: de,N,L_thang,L_ghep. Co the chay lai (bo qua de da xong)."""
import argparse, csv, json, os, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
GAP = 1.001


def run(nest, inst, k, secs, tmp):
    r = f"{tmp}/r{k}.json"
    subprocess.run([nest, inst, f"{tmp}/o{k}.json", "--sets", str(k), "--time", str(secs), "--quiet", "--report", r],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        j = json.load(open(r))
    except Exception:
        return None
    return j["length"] if j.get("status") == "ok" else None


def job(a, de):
    inst = os.path.join(a.data, f"set_{de:06d}.json")
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        blk = {k: run(a.nest, inst, k, a.bt, tmp) for k in range(1, a.K + 1)}
        blk = {k: v for k, v in blk.items() if v}
        for N in a.N:
            direct = run(a.nest, inst, N, a.dt, tmp)
            best = {0: 0.0}
            for n in range(1, N + 1):
                c = [best[n - k] + L + (GAP if n - k else 0) for k, L in blk.items() if k <= n and n - k in best]
                if c: best[n] = min(c)
            out.append((de, N, direct, best.get(N)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/home/user/ds/train"); ap.add_argument("--group", default="phat_trien")
    ap.add_argument("--limit", type=int, default=100); ap.add_argument("--N", type=int, nargs="+", default=[10, 20])
    ap.add_argument("--K", type=int, default=6); ap.add_argument("--bt", type=float, default=5); ap.add_argument("--dt", type=float, default=10)
    ap.add_argument("--jobs", type=int, default=2); ap.add_argument("--out", required=True)
    ap.add_argument("--nest", default=os.path.join(HERE, "..", "bin", "nest"))
    a = ap.parse_args()
    ids = json.load(open(os.path.join(HERE, "mr2_split.json")))[a.group][:a.limit]
    done = set()
    if os.path.exists(a.out):
        done = {int(r["de"]) for r in csv.DictReader(open(a.out))}
    with open(a.out, "a", newline="") as f, ThreadPoolExecutor(a.jobs) as ex:
        w = csv.writer(f)
        if not done: w.writerow(["de", "N", "L_thang", "L_ghep"])
        for res in ex.map(lambda d: job(a, d), [i for i in ids if i not in done]):
            for r in res: w.writerow(r)
            f.flush()


if __name__ == "__main__":
    main()
