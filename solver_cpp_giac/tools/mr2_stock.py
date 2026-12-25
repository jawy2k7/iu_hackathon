#!/usr/bin/env python3
"""Kho khuc ton (noi MR2 voi MR1): gan don hang vao khuc ton, khuc nao vua thi dung, het thi cat cuon moi.

Dau vao: bang L*(N) tu mr2_table.py, danh sach khuc ton (mm), danh sach don (so bo). Cac khuc cung kho vai.
Thuat toan: don lon truoc (L lon truoc); moi don vao khuc ton NGAN NHAT con du dai (best-fit). Khuc du ra thanh khuc ton moi.
Don khong vua khuc nao: cat cuon moi dai --roll mm; phan du cuon cung thanh khuc ton.
  python solver_cpp/tools/mr2_stock.py bang.csv --stock 900,2500,4000 --orders 10,5,3,12 --roll 6000
"""
import argparse, csv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("table"); ap.add_argument("--stock", default=""); ap.add_argument("--orders", required=True)
    ap.add_argument("--roll", type=float, default=6000); ap.add_argument("--gap", type=float, default=1.0)
    a = ap.parse_args()
    L = {int(r["N"]): float(r["L_sau_T2"]) for r in csv.DictReader(open(a.table))}
    stock = sorted(float(x) for x in a.stock.split(",") if x)
    orders = sorted((int(x) for x in a.orders.split(",")), key=lambda n: -L.get(n, 1e18))
    rolls = 0
    for n in orders:
        if n not in L:
            print(f"don {n} bo: khong co trong bang (khong vua {a.roll:.0f} mm)"); continue
        need = L[n] + a.gap
        fit = [s for s in stock if s >= need]
        if fit:
            s = fit[0]; stock.remove(s); left = s - need
            print(f"don {n} bo: dai {L[n]:.0f} mm -> khuc ton {s:.0f} mm, du {left:.0f} mm")
        else:
            rolls += 1; left = a.roll - need
            print(f"don {n} bo: dai {L[n]:.0f} mm -> cat cuon moi {a.roll:.0f} mm, du {left:.0f} mm")
        if left > 0: stock.append(left); stock.sort()
    print(f"cuon moi dung: {rolls}; kho con: {[round(s) for s in stock]}")


if __name__ == "__main__":
    main()
