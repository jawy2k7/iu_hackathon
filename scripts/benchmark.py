"""Chạy solver trên nhiều file train, ghi CSV vào results/.

Chạy:
    uv run python scripts/benchmark.py --files 20 --time 30 --jobs 8
    uv run python scripts/benchmark.py --files 1000 --time 105 --jobs 8 --out results/v0_full.csv
    uv run python scripts/benchmark.py --list results/eval_files.txt --time 105 --jobs 3
    uv run python scripts/benchmark.py --data tests/stress --files 100 --time 105 --jobs 3
    uv run python scripts/benchmark.py --shard 0/4 --time 105 --jobs 1 --resume --out results/m0.csv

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

FIELDS = ["file", "n_ub", "time_s", "n", "valid", "utilization", "WA", "error"]


def parse_shard(spec: str) -> tuple[int, int] | None:
    """Đọc chuỗi k/m (vd '0/4') -> (0, 4); chuỗi rỗng -> None."""
    if not spec:
        return None
    parts = spec.split("/")
    if len(parts) != 2:
        raise ValueError(f"--shard không hợp lệ: '{spec}' (đúng dạng k/m, vd 0/4)")
    k, m = int(parts[0]), int(parts[1])
    if m < 1 or not (0 <= k < m):
        raise ValueError(f"--shard ngoài phạm vi: '{spec}' (cần 0 <= k < m)")
    return k, m


def select_files(data: str, list_path: str, n_files: int, shard_spec: str = "", files_explicit: bool = True) -> list[str]:
    """Chọn danh sách file theo --list hoặc --data/--files, rồi cắt lát theo --shard k/m."""
    shard = parse_shard(shard_spec)
    if list_path:
        with open(list_path, encoding="utf-8") as f:
            names = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
        files = [n if os.path.isfile(n) else os.path.join(data, n if n.endswith(".json") else n + ".json")
                 for n in names]
    else:
        files = sorted(p for p in glob.glob(os.path.join(data, "*.json"))
                       if os.path.basename(p) != "manifest.json")
        if n_files > 0 and (files_explicit or shard is None):
            step = max(1, len(files) // n_files)
            files = files[::step][: n_files]
    if shard is not None:
        k, m = shard
        files = files[k::m]
    return files


def load_resumed(csv_path: str, target_stems: set[str]) -> list[dict]:
    """Đọc lại các dòng hợp lệ đã chạy xong từ csv_path (chỉ giữ file thuộc target_stems)."""
    if not os.path.isfile(csv_path):
        return []
    kept: dict[str, dict] = {}
    with open(csv_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            name = r.get("file", "")
            if not name or name not in target_stems:
                continue
            if r.get("valid") != "True" or r.get("error"):
                continue
            try:
                kept[name] = {
                    "file": name,
                    "n_ub": int(r["n_ub"]),
                    "time_s": float(r["time_s"]),
                    "n": int(r["n"]),
                    "valid": True,
                    "utilization": float(r["utilization"]),
                    "WA": float(r["WA"]),
                    "error": "",
                }
            except (KeyError, ValueError, TypeError):
                continue
    return list(kept.values())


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


def _tsv_line(row: dict) -> str:
    return (f"{row['file']}\t{row['n']}\t{row['n_ub']}\t{row['utilization']:.3f}\t"
            f"{row['time_s']}\t{'OK' if row['valid'] else 'ERR'}\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Benchmark solver trên dữ liệu train")
    ap.add_argument("--data", default=os.path.join(ROOT, "..", "ITHackathon", "train"))
    ap.add_argument("--files", type=int, default=20, help="số file (lấy đều trên toàn bộ dataset; 0 = toàn bộ)")
    ap.add_argument("--shard", default="", help="chỉ chạy phần k/m (vd 0/4 là các file vị trí 0, 4, 8, ...)")
    ap.add_argument("--resume", action="store_true", help="nếu --out đã tồn tại, bỏ qua các file đã chạy hợp lệ")
    ap.add_argument("--time", type=float, default=105.0, help="ngân sách giây cho mỗi file")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "benchmark.csv"))
    ap.add_argument("--list", default="", help="file danh sách tên file (mỗi dòng một tên, # là chú thích)")
    ap.add_argument("--tsv", default="", help="ghi thêm TSV cột: file, n, n_ub, tỉ lệ dùng vải, thời gian, trạng thái")
    ap.add_argument("--trial-dir", default="", help="thư mục ghi log lượt thử: mỗi file một <tên>.jsonl (solve.py --trial-log)")
    ap.add_argument("--solver-args", default="", help='tham số thêm cho solve.py; giá trị bắt đầu bằng "--" phải viết liền dấu =, vd --solver-args="--ml-oof --verbose"')
    raw_argv = sys.argv[1:] if argv is None else list(argv)
    files_explicit = any(t == "--files" or t.startswith("--files=") for t in raw_argv)
    a = ap.parse_args(argv)

    try:
        files = select_files(a.data, a.list, a.files, a.shard, files_explicit=files_explicit)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    if not files:
        print(f"không thấy file nào trong {a.data}", file=sys.stderr)
        return 1

    out_abs = os.path.abspath(a.out)
    out_parent = os.path.dirname(out_abs)
    os.makedirs(out_parent, exist_ok=True)
    # mỗi lần chạy một thư mục riêng, để chạy song song nhiều benchmark không ghi đè lẫn nhau
    out_dir = os.path.join(out_parent, "outputs", os.path.splitext(os.path.basename(out_abs))[0])
    os.makedirs(out_dir, exist_ok=True)

    stem_of = lambda p: os.path.splitext(os.path.basename(p))[0]
    rows: list[dict] = load_resumed(out_abs, {stem_of(p) for p in files}) if a.resume else []
    done_stems = {r["file"] for r in rows}
    todo = [p for p in files if stem_of(p) not in done_stems]
    if a.resume and rows:
        print(f"tiếp tục (--resume): giữ {len(rows)} file đã xong, còn {len(todo)} file", flush=True)

    if a.tsv:
        os.makedirs(os.path.dirname(os.path.abspath(a.tsv)), exist_ok=True)
        with open(a.tsv, "w", encoding="utf-8") as ft:
            for r in rows:
                ft.write(_tsv_line(r))

    with open(out_abs, "w", newline="", encoding="utf-8") as f, ThreadPoolExecutor(a.jobs) as ex:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow(r)
        f.flush()
        for row in ex.map(lambda p: run_one(p, out_dir, a.time, a.solver_args.split(), a.trial_dir), todo):
            rows.append(row)
            w.writerow(row)
            f.flush()  # ghi ngay từng dòng: bị ngắt giữa chừng vẫn còn kết quả
            if a.tsv:
                with open(a.tsv, "a", encoding="utf-8") as ft:
                    ft.write(_tsv_line(row))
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
