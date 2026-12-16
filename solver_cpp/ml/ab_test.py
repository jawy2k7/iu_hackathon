#!/usr/bin/env python3
"""So sánh A/B nhiều biến thể harness trên các file holdout (set_i với i % 5 == 0): mật độ trung bình.

Mỗi biến thể là danh sách key=value truyền cho bin/harness, phân tách bằng dấu cách; "" là mặc định.
Riêng tile=MM không truyền cho harness: chọn số bộ của khối theo chiều dài mục tiêu MM (mặc định 800).
--raw FILE ghi kết quả từng lượt (biến thể, file, seed) ra JSONL, đọc bằng ml/best_of_n.py.

Ví dụ:
    python solver_cpp/ml/ab_test.py --data ../ITHackathon/train --variants "" "ml=1" "ph=0.5" --files 40
"""
from __future__ import annotations

import argparse
import json
import os
import statistics as st
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from gen_data import run, tile_sets


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--variants", nargs="+", required=True)
    ap.add_argument("--files", type=int, default=40, help="số file holdout")
    ap.add_argument("--first", type=int, default=0, help="bỏ qua FIRST file holdout đầu")
    ap.add_argument("--secs", type=float, default=8.0)
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--field", default="density",
                    help="density (theo chiều dài đã dùng) hoặc eff (chiều dài hiệu dụng khi lặp khối)")
    ap.add_argument("--raw", type=Path, help="ghi kết quả từng lượt ra file JSONL")
    a = ap.parse_args()
    files = [f for f in sorted(a.data.glob("set_*.json")) if int(f.stem.split("_")[1]) % 5 == 0]
    files = files[a.first:a.first + a.files]
    jobs = [(f, v, s) for f in files for s in range(101, 101 + a.seeds) for v in a.variants]

    def work(job: tuple[Path, str, int]) -> tuple[str, str, int, dict | None]:
        f, v, s = job
        inst = json.loads(f.read_text(encoding="utf-8-sig"))
        keys = v.split()
        target = next((float(k[5:]) for k in keys if k.startswith("tile=")), 800.0)
        return v, f.name, s, run(f, tile_sets(inst, target), a.secs, s, [k for k in keys if not k.startswith("tile=")])

    with ThreadPoolExecutor(a.jobs) as ex:
        runs = list(ex.map(work, jobs))
    if a.raw:
        with a.raw.open("w", encoding="utf-8") as fh:
            for v, f, s, res in runs:
                row = {"variant": v, "file": f, "seed": s, "secs": a.secs}
                row.update({k: res[k] for k in ("n", "density", "eff", "used", "moves")} if res else {})
                fh.write(json.dumps(row) + "\n")
    out = [(v, f, res[a.field] if res else float("nan")) for v, f, _, res in runs]
    base = {}
    failed = {f for _, f, d in out if d != d}  # NaN: bỏ cả file khỏi mọi biến thể để so cặp
    if failed:
        print(f"bỏ {len(failed)} file có lần chạy lỗi: {sorted(failed)[:5]}")
    for v in a.variants:
        rows = [(f, d) for vv, f, d in out if vv == v and f not in failed]
        per_file = {f: st.mean(d for ff, d in rows if ff == f) for f, _ in rows}
        if not base:
            base = per_file
        diffs = [per_file[f] - base[f] for f in per_file]
        wins = sum(d > 0 for d in diffs)
        se = st.stdev(diffs) / len(diffs) ** 0.5 if len(diffs) > 1 else float("nan")
        print(f"{v or '(default)':28s} {a.field} {st.mean(per_file.values()):.4f}  "
              f"vs first {st.mean(diffs):+.4f} +- {se:.4f}  wins {wins}/{len(diffs)}")


if __name__ == "__main__":
    main()
