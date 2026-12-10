"""Chạy solver trên nhiều file train, ghi CSV vào results/.

Chạy:
    uv run python scripts/benchmark.py --files 20 --time 30 --jobs 8
    uv run python scripts/benchmark.py --files 1000 --time 105 --jobs 8 --out results/v0_full.csv

Mỗi file chạy trong một tiến trình riêng (giống lúc chấm), nên thời gian đo đã gồm
cả lúc nạp Numba.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.io_json import read_problem  # noqa: E402
from src.placer import upper_bound  # noqa: E402
from src.verifier import verify  # noqa: E402


def run_one(path: str, out_dir: str, budget: float, extra: list[str] = ()) -> dict:
    """Chạy solve.py cho một file, kiểm tra lại bằng verifier (khe 1 mm như đề)."""
    name = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(out_dir, name + ".out.json")
    t0 = time.monotonic()
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "solve.py"), path, out, "--time", str(budget), *extra],
                          capture_output=True, text=True)
    elapsed = time.monotonic() - t0
    inp, L, W, types = read_problem(path)
    row = {"file": name, "n_ub": upper_bound(L, W, types, 1.0), "time_s": round(elapsed, 2)}
    if proc.returncode != 0 or not os.path.exists(out):
        row.update(n=0, valid=False, utilization=0.0, WA=L * W, error=proc.stderr.strip()[-200:])
        return row
    with open(out, encoding="utf-8") as f:
        rep = verify(inp, json.load(f))
    row.update(n=rep["n"], valid=rep["valid"], utilization=round(rep["utilization"], 5),
               WA=round(rep["WA"], 4), error="")
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description="Benchmark solver trên dữ liệu train")
    ap.add_argument("--data", default=os.path.join(ROOT, "..", "ITHackathon", "train"))
    ap.add_argument("--files", type=int, default=20, help="số file (lấy đều trên toàn bộ dataset)")
    ap.add_argument("--time", type=float, default=105.0, help="ngân sách giây cho mỗi file")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "benchmark.csv"))
    ap.add_argument("--solver-args", default="", help='tham số thêm cho solve.py, vd "--tile-share 0"')
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(a.data, "*.json")))
    if not files:
        print(f"không thấy file nào trong {a.data}", file=sys.stderr)
        return 1
    step = max(1, len(files) // a.files)
    files = files[::step][: a.files]
    out_dir = os.path.join(os.path.dirname(a.out), "outputs")
    os.makedirs(out_dir, exist_ok=True)

    rows = []
    fields = ["file", "n_ub", "time_s", "n", "valid", "utilization", "WA", "error"]
    with open(a.out, "w", newline="", encoding="utf-8") as f, ThreadPoolExecutor(a.jobs) as ex:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in ex.map(lambda p: run_one(p, out_dir, a.time, a.solver_args.split()), files):
            rows.append(row)
            w.writerow(row)
            f.flush()  # ghi ngay từng dòng: bị ngắt giữa chừng vẫn còn kết quả
            print(f"{row['file']}: n={row['n']}/{row['n_ub']} dùng vải={row['utilization']:.3f} "
                  f"{row['time_s']}s {'OK' if row['valid'] else 'LỖI ' + row['error']}", flush=True)
    times = sorted(r["time_s"] for r in rows)
    print(f"\n{len(rows)} file | n trung bình {sum(r['n'] for r in rows) / len(rows):.2f} "
          f"(cận trên {sum(r['n_ub'] for r in rows) / len(rows):.2f}) | "
          f"dùng vải {sum(r['utilization'] for r in rows) / len(rows):.4f} | "
          f"P90 thời gian {times[int(0.9 * (len(times) - 1))]}s | "
          f"lỗi verifier {sum(not r['valid'] for r in rows)} | CSV: {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
