#!/usr/bin/env python3
"""Bao gia nhanh: don N bo can bao nhieu met vai? Dung bang L*(N) (mr2_table.py), noi suy khi N khong co trong bang.

Co khoang tin cay: nhieu seed ~ +-1%, nen tra ve [L*0.99, L*1.01]. Ngoai bang (N lon hon N lon nhat) thi
uoc luong theo hieu suat u trung binh cua cac N lon nhat trong bang va ghi ro la ngoai suy.
  python solver_cpp/tools/mr2_quote.py bang.csv --N 12 --price 85000 --A-bo 0.3
(--A-bo: dien tich 1 bo, m2, chi can khi ngoai suy; --price: gia 1 m dai)
"""
import argparse, csv


def quote(rows, N, area_m2=None):
    L = {r[0]: r[1] for r in rows}; u = {r[0]: r[2] for r in rows}
    if N in L: return L[N], "bang"
    ks = sorted(L)
    lo = max((k for k in ks if k < N), default=None); hi = min((k for k in ks if k > N), default=None)
    if lo is not None and hi is not None:
        return L[lo] + (L[hi] - L[lo]) * (N - lo) / (hi - lo), f"noi suy {lo}-{hi}"
    top = ks[-5:]; ubar = sum(u[k] for k in top) / len(top)
    if area_m2 is None: raise SystemExit("N ngoai bang: can --A-bo (dien tich 1 bo, m2) va W (--W mm) de uoc luong")
    return None, ubar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("table"); ap.add_argument("--N", type=int, required=True)
    ap.add_argument("--price", type=float, default=0.0); ap.add_argument("--A-bo", type=float, dest="A", default=None)
    ap.add_argument("--W", type=float, default=1500.0); a = ap.parse_args()
    rows = [(int(r["N"]), float(r["L_sau_T2"]), float(r["u"])) for r in csv.DictReader(open(a.table))]
    L, how = quote(rows, a.N, a.A)
    if L is None:
        L = a.N * a.A * 1e6 / (a.W * how); how = f"ngoai suy theo u = {how:.3f} (kem chinh xac)"
    lo, hi = L * 0.99, L * 1.01
    print(f"{a.N} bo: khoang {L:.0f} mm ({lo:.0f} den {hi:.0f}), cach tinh: {how}")
    if a.price: print(f"tien vai khoang {L/1000*a.price:,.0f} (cao nhat {hi/1000*a.price:,.0f})")


if __name__ == "__main__":
    main()
