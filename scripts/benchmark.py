"""Chạy solver trên nhiều file train, ghi CSV vào results/.

Chạy:
    uv run python scripts/benchmark.py --files 20 --time 30 --jobs 8
    uv run python scripts/benchmark.py --files 1000 --time 105 --jobs 8 --out results/v0_full.csv
    uv run python scripts/benchmark.py --list results/eval_files.txt --time 105 --jobs 3
    uv run python scripts/benchmark.py --data tests/stress --files 100 --time 105 --jobs 3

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


def run_one(path: str, out_dir: str, budget: float, extra: list[str] = (), trial_dir: str = "") -> dict:
    """Chạy solve.py cho một file, kiểm tra lại bằng verifier (khe 1 mm như đề)."""
    name = os.path.splitext(os.path.basename(path))[0]
    out = os.path.join(out_dir, name + ".out.json")
    extra = list(extra)
    if trial_dir:
        os.makedirs(trial_dir, exist_ok=True)
        tl = os.path.join(trial_dir, name + ".jsonl")
        if os.path.exists(tl):
            os.remove(tl)
        extra += ["--trial-log", tl]
    t0 = time.monotonic()
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "solve.py"), path, out, "--time", str(budget), *extra],
                          capture_output=True, text=True)
    elapsed = time.monotonic() - t0
    if proc.stderr:  # lưu log (vd. khi chạy với --solver-args "--verbose") cạnh output
        with open(os.path.join(out_dir, name + ".log"), "w", encoding="utf-8") as f:
            f.write(proc.stderr)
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
    ap.add_argument("--list", default="", help="file danh sách tên file (mỗi dòng một tên, # là chú thích)")
    ap.add_argument("--tsv", default="", help="ghi thêm TSV cột: file, n, n_ub, tỉ lệ dùng vải, thời gian, trạng thái")
    ap.add_argument("--trial-dir", default="", help="thư mục ghi log lượt thử: mỗi file một <tên>.jsonl (solve.py --trial-log)")
    ap.add_argument("--solver-args", default="", help='tham số thêm cho solve.py; giá trị bắt đầu bằng "--" phải viết liền dấu =, vd --solver-args="--ml-oof --verbose"')
    a = ap.parse_args()

    if a.list:
        with open(a.list, encoding="utf-8") as f:
            names = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
        files = [n if os.path.isfile(n) else os.path.join(a.data, n if n.endswith(".json") else n + ".json")
                 for n in names]
    else:
        files = sorted(p for p in glob.glob(os.path.join(a.data, "*.json"))
                       if os.path.basename(p) != "manifest.json")
        step = max(1, len(files) // a.files)
        files = files[::step][: a.files]
    if not files:
        print(f"không thấy file nào trong {a.data}", file=sys.stderr)
        return 1
    # mỗi lần chạy một thư mục riêng, để chạy song song nhiều benchmark không ghi đè lẫn nhau
    out_dir = os.path.join(os.path.dirname(a.out), "outputs", os.path.splitext(os.path.basename(a.out))[0])
    if a.tsv:
        open(a.tsv, "w").close()
    os.makedirs(out_dir, exist_ok=True)

    rows = []
    fields = ["file", "n_ub", "time_s", "n", "valid", "utilization", "WA", "error"]
    with open(a.out, "w", newline="", encoding="utf-8") as f, ThreadPoolExecutor(a.jobs) as ex:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in ex.map(lambda p: run_one(p, out_dir, a.time, a.solver_args.split(), a.trial_dir), files):
            rows.append(row)
            w.writerow(row)
            f.flush()  # ghi ngay từng dòng: bị ngắt giữa chừng vẫn còn kết quả
            if a.tsv:
                with open(a.tsv, "a", encoding="utf-8") as ft:
                    ft.write(f"{row['file']}\t{row['n']}\t{row['n_ub']}\t{row['utilization']:.3f}\t"
                             f"{row['time_s']}\t{'OK' if row['valid'] else 'ERR'}\n")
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
