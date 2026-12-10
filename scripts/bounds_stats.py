"""Kiểm tra thực nghiệm các cận trên đã chứng minh (src/bounds.py) trên 1000 file train.

Chạy: uv run python scripts/bounds_stats.py [--out results/bounds_1000.csv] [kết_quả.tsv|csv ...]
Mỗi file kết quả: TSV (file, n, ...) như results/kaggle_v1_1000x105s.tsv hoặc CSV benchmark (cột file, n).
In: số file vi phạm (n > cận: cận SAI), số file cận mới chặt hơn cận diện tích Steiner, số file đạt cận.
"""
from __future__ import annotations

import argparse
import csv
import glob
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.bounds import proven_upper_bound  # noqa: E402
from src.io_json import read_problem  # noqa: E402
from src.placer import upper_bound  # noqa: E402


def load_n(path: str) -> dict[str, int]:
    """Đọc n theo tên file từ TSV (cột 1, 2) hoặc CSV benchmark (cột file, n); bỏ dòng lỗi."""
    out: dict[str, int] = {}
    with open(path, encoding="utf-8") as f:
        if path.endswith(".csv"):
            for r in csv.DictReader(f):
                if r.get("valid", "True") == "True":
                    out[r["file"]] = int(r["n"])
        else:
            for ln in f:
                c = ln.rstrip("\n").split("\t")
                if len(c) >= 2 and (len(c) < 6 or c[5] == "OK"):
                    out[c[0]] = int(c[1])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="*")
    ap.add_argument("--data", default=os.path.join(ROOT, "..", "ITHackathon", "train"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "bounds_1000.csv"))
    a = ap.parse_args()
    files = sorted(p for p in glob.glob(os.path.join(a.data, "set_*.json")))
    res = {os.path.basename(p): load_n(p) for p in a.results}
    rows = []
    t_max = 0.0
    for p in files:
        name = os.path.splitext(os.path.basename(p))[0]
        _, L, W, types = read_problem(p)
        t0 = time.monotonic()
        b = proven_upper_bound(L, W, types)
        t_max = max(t_max, time.monotonic() - t0)
        rows.append({"file": name, "ub_steiner": upper_bound(L, W, types, 1.0), "ub_area": b["area"],
                     "ub_width": b["width"], "ub_disk": b["disk"], "ub_proven": b["best"],
                     **{k: v.get(name) for k, v in res.items()}})
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} file, thời gian tính cận max {t_max * 1000:.0f} ms/file")
    print(f"cận chặt chẽ < Steiner: {sum(r['ub_proven'] < r['ub_steiner'] for r in rows)} file, "
          f"tổng {sum(r['ub_steiner'] - r['ub_proven'] for r in rows)} bộ; "
          f"> Steiner: {sum(r['ub_proven'] > r['ub_steiner'] for r in rows)} file")
    print(f"cận đĩa áp dụng: {sum(r['ub_disk'] is not None for r in rows)} file; "
          f"cận bề rộng (=0): {sum(r['ub_width'] is not None for r in rows)} file")
    for k in res:
        have = [r for r in rows if r[k] is not None]
        bad = [r["file"] for r in have if r[k] > r["ub_proven"]]
        eq = [r["file"] for r in have if r[k] == r["ub_proven"]]
        gap = sum(r["ub_proven"] - r[k] for r in have) / max(1, len(have))
        print(f"{k}: {len(have)} file, VI PHẠM (n > cận) {len(bad)} {bad[:5]}, đạt cận {len(eq)} {eq[:5]}, "
              f"cận − n tb {gap:.2f}, n/cận tb {sum(r[k] / r['ub_proven'] for r in have if r['ub_proven']) / max(1, len(have)):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
