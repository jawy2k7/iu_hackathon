"""Tính bảng đặc trưng cho các file train: đặc trưng tĩnh + lượt BLF xen kẽ đầu tiên của solver.

Chỉ chạy solver tới hết lượt xen kẽ (không chạy tiếp pha tìm mục tiêu và GLS).
Chạy:
    uv run python scripts/make_features.py --jobs 3 --out results/features_1000.csv
    uv run python scripts/make_features.py --files 5 --out /tmp/f.csv      # thử nhanh
"""
from __future__ import annotations

import argparse
import csv
import glob
import os
import sys
import time
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.features import RUNTIME_NAMES, STATIC_NAMES, runtime_features, static_features  # noqa: E402
from src.io_json import read_problem  # noqa: E402
from src.placer import interleave_pass, prepare, warmup  # noqa: E402
from src.timer import Deadline  # noqa: E402

# giống solve.py: hạn 95 s, pha BLF được 60% phần còn lại
IL_BUDGET = 0.6 * 95.0


def one(path: str) -> dict:
    """Đặc trưng của một file (chạy trong tiến trình con)."""
    _, L, W, types = read_problem(path)
    row = {"file": os.path.splitext(os.path.basename(path))[0]}
    t0 = time.perf_counter()
    st = static_features(L, W, types)
    row["t_feat_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    t0 = time.monotonic()
    p = prepare(L, W, types)
    t_prep = time.monotonic() - t0
    n_il, t_il = 0, 0.0
    if p.n_ub > 0:
        t0 = time.monotonic()
        n_il, _ = interleave_pass(p, L, W, 8.0, Deadline(IL_BUDGET))
        t_il = time.monotonic() - t0
    f = runtime_features(st, n_il, t_il)
    row.update({k: round(f[k], 6) for k in STATIC_NAMES + RUNTIME_NAMES})
    row["t_prep"] = round(t_prep, 3)
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description="Bảng đặc trưng cho mô hình dự đoán số bộ")
    ap.add_argument("--data", default=os.path.join(ROOT, "..", "ITHackathon", "train"))
    ap.add_argument("--files", type=int, default=0, help="0 = mọi file")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "features_1000.csv"))
    ap.add_argument("--resume", action="store_true", help="giữ các dòng đã có trong --out, chỉ tính file còn thiếu")
    a = ap.parse_args()
    files = sorted(glob.glob(os.path.join(a.data, "set_*.json")))
    if a.files:
        files = files[: a.files]
    fields = ["file"] + STATIC_NAMES + RUNTIME_NAMES + ["t_prep", "t_feat_ms"]
    done: list[dict] = []
    if a.resume and os.path.exists(a.out):
        with open(a.out, encoding="utf-8") as f:
            done = [r for r in csv.DictReader(f) if r.get("t_feat_ms")]  # bỏ dòng ghi dở
        have = {r["file"] for r in done}
        files = [p for p in files if os.path.splitext(os.path.basename(p))[0] not in have]
        print(f"chạy tiếp: đã có {len(done)} dòng, còn {len(files)} file", flush=True)
    t0 = time.monotonic()
    with Pool(a.jobs, initializer=warmup) as pool, open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(done)
        for k, row in enumerate(pool.imap(one, files), 1):
            w.writerow(row)
            f.flush()
            if k % 20 == 0 or k == len(files):
                print(f"{k}/{len(files)} {row['file']} n_il={row['n_il']} t_il={row['t_il']:.1f}s "
                      f"({time.monotonic() - t0:.0f}s)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
