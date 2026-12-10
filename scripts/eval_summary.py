"""Tóm tắt CSV benchmark trên tập đánh giá cố định, tách theo nhóm trong results/eval_files.txt.

Chạy: uv run python scripts/eval_summary.py results/eval40_baseline.csv [results/eval40_moi.csv ...]
"""
from __future__ import annotations

import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def groups(path: str = os.path.join(ROOT, "results", "eval_files.txt")) -> dict[str, list[str]]:
    """Đọc danh sách file theo nhóm: dòng '# (a) ...' mở nhóm mới."""
    out: dict[str, list[str]] = {}
    cur = "?"
    with open(path, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln.startswith("# ("):
                cur = ln[2:5]
                out[cur] = []
            elif ln and not ln.startswith("#"):
                out.setdefault(cur, []).append(ln)
    return out


def row_stats(rows: list[dict]) -> str:
    """Một dòng bảng markdown: số file, n tb, vải tb, P90, max thời gian, số lỗi."""
    k = len(rows)
    if k == 0:
        return "| 0 | — | — | — | — | — |"
    t = sorted(float(r["time_s"]) for r in rows)
    return (f"| {k} | {sum(int(r['n']) for r in rows) / k:.2f} | {sum(float(r['utilization']) for r in rows) / k:.4f} | "
            f"{t[int(0.9 * (k - 1))]:.1f} | {t[-1]:.1f} | {sum(r['valid'] != 'True' for r in rows)} |")


def main(paths: list[str]) -> int:
    g = groups()
    print("| CSV | Nhóm | Số file | n tb | Tỉ lệ vải | P90 (s) | Max (s) | Lỗi verifier |")
    print("|---|---|---|---|---|---|---|---|")
    for p in paths:
        with open(p, encoding="utf-8") as f:
            rows = {r["file"]: r for r in csv.DictReader(f)}
        for name, files in [*g.items(), ("tất cả", [x for v in g.values() for x in v])]:
            sel = [rows[x] for x in files if x in rows]
            print(f"| {os.path.basename(p)} | {name} " + row_stats(sel))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
