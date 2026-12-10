"""Gộp kết quả các mức thời gian (results/ceiling_T.csv) thành bảng markdown cho báo cáo đo trần.

Chạy: uv run python scripts/ceiling_summary.py 105 300 600 [--list results/eval_files.txt]
"""
from __future__ import annotations

import argparse
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(T: str) -> dict[str, dict]:
    """Đọc CSV của một mức thời gian, trả về {file: dòng}."""
    with open(os.path.join(ROOT, "results", f"ceiling_{T}.csv"), encoding="utf-8") as f:
        return {r["file"]: r for r in csv.DictReader(f)}


def fmt(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("levels", nargs="+")
    ap.add_argument("--list", default=os.path.join(ROOT, "results", "eval_files.txt"))
    a = ap.parse_args()
    group, g = {}, "?"
    for ln in open(a.list, encoding="utf-8"):
        ln = ln.strip()
        if ln.startswith("# (a)"):
            g = "a"
        elif ln.startswith("# (b)"):
            g = "b"
        elif ln and not ln.startswith("#"):
            group[ln] = g
    data = {T: load(T) for T in a.levels}
    print("| Mức (s) | Nhóm | Số file | n tb | cận trên tb | n/cận trên (tb theo file) | Σn / Σcận trên | Tỉ lệ vải | Lỗi verifier | t tb (s) | t max (s) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for T in a.levels:
        for gn in ("a", "b", None):
            rs = [r for f, r in data[T].items() if gn is None or group.get(f) == gn]
            if not rs:
                continue
            k = len(rs)
            n = [int(r["n"]) for r in rs]
            ub = [int(r["n_ub"]) for r in rs]
            ts = [float(r["time_s"]) for r in rs]
            print(f"| {T} | {gn or 'tất cả'} | {k} | {fmt(sum(n) / k)} | {fmt(sum(ub) / k)} | "
                  f"{fmt(100 * sum(x / y for x, y in zip(n, ub)) / k, 1)} % | {fmt(100 * sum(n) / sum(ub), 1)} % | "
                  f"{fmt(sum(float(r['utilization']) for r in rs) / k, 4)} | {sum(r['valid'] != 'True' for r in rs)} | "
                  f"{fmt(sum(ts) / k, 1)} | {fmt(max(ts), 1)} |")
    base = a.levels[0]
    print()
    for T in a.levels[1:]:
        common = [f for f in data[T] if f in data[base]]
        d = [int(data[T][f]["n"]) - int(data[base][f]["n"]) for f in common]
        print(f"- {base} → {T} s ({len(common)} file): tăng ≥ 1 bộ: {sum(x >= 1 for x in d)}, ≥ 2 bộ: {sum(x >= 2 for x in d)}, "
              f"giảm: {sum(x < 0 for x in d)}, Δn tb {fmt(sum(d) / len(d))}")
    for P, T in zip(a.levels[1:], a.levels[2:]):
        common = [f for f in data[T] if f in data[P]]
        d = [int(data[T][f]["n"]) - int(data[P][f]["n"]) for f in common]
        print(f"- {P} → {T} s ({len(common)} file): tăng ≥ 1: {sum(x >= 1 for x in d)}, ≥ 2: {sum(x >= 2 for x in d)}, "
              f"giảm: {sum(x < 0 for x in d)}, Δn tb {fmt(sum(d) / len(d))}")
    print()
    print("| File | Nhóm | Cận trên | " + " | ".join(f"n {T}s" for T in a.levels) + " |")
    print("|---|---|---|" + "---|" * len(a.levels))
    for f in data[base]:
        print(f"| {f} | {group.get(f, '?')} | {data[base][f]['n_ub']} | "
              + " | ".join(data[T][f]["n"] if f in data[T] else "–" for T in a.levels) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
