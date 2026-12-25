#!/usr/bin/env python3
"""Ghep khoi (T3): L(a+b) <= L(a)+L(b)+gap. Chay solver cho cac khoi nho 1..K bo,
DP chon cach chia N thanh cac khoi ngan nhat, noi cac khoi theo truc x.
Dung: mr2_compose.py de.json N out.json [--K 8] [--time 10] [--nest bin/nest]"""
import argparse, json, os, subprocess, tempfile

GAP = 1.001


def run_block(nest, inst, k, secs, tmp):
    o, r = f"{tmp}/o{k}.json", f"{tmp}/r{k}.json"
    subprocess.run([nest, inst, o, "--sets", str(k), "--time", str(secs), "--quiet", "--report", r],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rep = json.load(open(r))
    if rep.get("status") != "ok":
        return None
    return rep["length"], json.load(open(o))["placements"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("inst"); ap.add_argument("N", type=int); ap.add_argument("out")
    ap.add_argument("--K", type=int, default=8); ap.add_argument("--time", type=float, default=10)
    ap.add_argument("--nest", default=os.path.join(os.path.dirname(__file__), "..", "bin", "nest"))
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        blk = {}
        for k in range(1, min(a.K, a.N) + 1):
            b = run_block(a.nest, a.inst, k, a.time, tmp)
            if b: blk[k] = b
        best = {0: (0.0, [])}  # DP: n -> (L, danh sach khoi)
        for n in range(1, a.N + 1):
            cand = None
            for k, (L, _) in blk.items():
                if k <= n and n - k in best:
                    v = best[n - k][0] + L + (GAP if n - k else 0.0)
                    if cand is None or v < cand[0]: cand = (v, best[n - k][1] + [k])
            if cand: best[n] = cand
        L, plan = best[a.N]
        out, x, sid = [], 0.0, 0
        for k in plan:
            Lk, pl = blk[k]
            for p in pl:
                q = dict(p); q["set_id"] = p["set_id"] + sid
                q["vertices"] = [[vx + x, vy] for vx, vy in p["vertices"]]
                out.append(q)
            x += Lk + GAP; sid += k
        json.dump({"placements": out}, open(a.out, "w"))
        print(json.dumps({"N": a.N, "plan": plan, "length": round(L, 2)}))


if __name__ == "__main__":
    main()
