#!/usr/bin/env python3
"""Ke hoach cat nhieu lop (cut order planning) tu bang L*(k) cua mr2_table.py.

Xuong trai vai thanh p lop roi cat mot lan, nen don N bo = cac so do (marker) k bo x p lop. Chon cac so do
sao cho tong vai dung nho nhat:  sum_i  p_i * (L(k_i) + hao_dau_cuon)  voi  sum_i k_i*p_i = N,  p_i <= --max-layers,
moi so do dai L(k_i) <= --table (chieu dai ban cat). Quy hoach dong tren N.
  python solver_cpp/tools/mr2_cutplan.py bang.csv --N 100 --max-layers 40 --table 6000 --waste 20
"""
import argparse, csv


def plan(L, N, max_layers, table, waste):
    ks = [k for k, v in L.items() if v <= table]
    INF = 1e18
    best = [INF] * (N + 1); best[0] = 0.0; take = [None] * (N + 1)
    for n in range(1, N + 1):
        for k in ks:
            for p in range(1, max_layers + 1):
                m = k * p
                if m > n: break
                c = best[n - m] + p * (L[k] + waste)
                if c < best[n]: best[n] = c; take[n] = (k, p)
    if best[N] >= INF: return None
    out, n = [], N
    while n > 0:
        k, p = take[n]; out.append((k, p)); n -= k * p
    agg = {}
    for k, p in out: agg[k] = agg.get(k, 0) + p
    return best[N], sorted(agg.items(), key=lambda kp: -kp[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("table"); ap.add_argument("--N", type=int, required=True)
    ap.add_argument("--max-layers", type=int, default=40); ap.add_argument("--table-len", "--table", type=float, default=6000, dest="table_len")
    ap.add_argument("--waste", type=float, default=20.0, help="hao vai moi lop (mm)")
    a = ap.parse_args()
    L = {int(r["N"]): float(r["L_sau_T2"]) for r in csv.DictReader(open(a.table))}
    r = plan(L, a.N, a.max_layers, a.table_len, a.waste)
    if not r: print("khong co ke hoach (N qua nho so voi bang hoac khong chia het)"); return 1
    total, parts = r
    one = None
    if a.N in L: one = L[a.N] + a.waste
    print(f"don {a.N} bo: tong vai {total/1000:.2f} m")
    for k, p in parts: print(f"  so do {k} bo x {p} lop (dai {L[k]:.0f} mm) = {k*p} bo, {p*(L[k]+a.waste)/1000:.2f} m")
    if one: print(f"(so voi 1 so do {a.N} bo x 1 lop: {one/1000:.2f} m)")


if __name__ == "__main__":
    raise SystemExit(main())
