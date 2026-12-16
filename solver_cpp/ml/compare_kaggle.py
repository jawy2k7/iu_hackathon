#!/usr/bin/env python3
"""Tải kết quả các kernel Kaggle và so cặp từng file với mốc v4 (18.781 bộ).

Ví dụ:
    python solver_cpp/ml/compare_kaggle.py --fetch --prefix nesting-8deg --shards 5
    python solver_cpp/ml/compare_kaggle.py --prefix nesting-8deg --shards 5
"""
from __future__ import annotations

import argparse
import glob
import re
import statistics as st
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read_shards(pattern: str) -> dict[str, tuple[int, int, float, float, bool, float]]:
    out = {}
    for p in sorted(glob.glob(pattern)):
        for line in Path(p).read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(
                r"(set_\d+\.json)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)\s+(True|False)(?:\s+([\d.]+)deg)?",
                line,
            )
            if m:
                out[m.group(1)] = (
                    int(m.group(2)), int(m.group(3)), float(m.group(4)), float(m.group(5)),
                    m.group(6) == "True", float(m.group(7)) if m.group(7) else 0.0,
                )
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--prefix", default="nesting-8deg")
    ap.add_argument("--shards", type=int, default=5)
    ap.add_argument("--overlay", default="", help="prefix đợt chạy bổ sung (vd nesting-spoon) ghi đè các file trùng tên")
    ap.add_argument("--overlay-shards", type=int, default=5)
    ap.add_argument("--base", default="nesting-v4")
    ap.add_argument("--base-shards", type=int, default=4)
    ap.add_argument("--fetch", action="store_true", help="gọi push.py fetch cho mọi shard trước khi so")
    a = ap.parse_args()

    if a.fetch:
        from kaggle.api.kaggle_api_extended import KaggleApi
        api = KaggleApi()
        api.authenticate()
        user = api.get_config_value("username")
        def fetch_prefix(pref: str, n: int) -> None:
            for k in range(n):
                dest = HERE / f"kaggle_out_{pref}-{k}"
                dest.mkdir(parents=True, exist_ok=True)
                files, _ = api.kernels_output(f"{user}/{pref}-{k}", str(dest), file_pattern=r"^results/", page_size=200, quiet=True)
                print(f"fetched {pref}-{k}: {len(files)} file(s)")
        fetch_prefix(a.prefix, a.shards)
        if a.overlay:
            fetch_prefix(a.overlay, a.overlay_shards)

    cur = {}
    for k in range(a.shards):
        cur.update(read_shards(str(HERE / f"kaggle_out_{a.prefix}-{k}/results/bench_*.txt")))
    if a.overlay:
        ov = {}
        for k in range(a.overlay_shards):
            ov.update(read_shards(str(HERE / f"kaggle_out_{a.overlay}-{k}/results/bench_*.txt")))
        print(f"Gộp {len(ov)} file từ {a.overlay} đè lên {a.prefix}")
        cur.update(ov)
    base = {}
    for k in range(a.base_shards):
        base.update(read_shards(str(HERE / f"kaggle_out_{a.base}-{k}/results/bench_*.txt")))

    if not cur:
        sys.exit(f"Chưa có kết quả cho {a.prefix}-0..{a.shards-1}")

    tot_n = sum(v[0] for v in cur.values())
    tot_ub = sum(v[1] for v in cur.values())
    mean_u = sum(v[2] for v in cur.values()) / len(cur)
    max_t = max(v[3] for v in cur.values())
    inv = sum(not v[4] for v in cur.values())
    max_tilt = max(v[5] for v in cur.values())
    print(f"{a.prefix}: {len(cur)} file | Σn={tot_n} / Σub={tot_ub} ({100*tot_n/tot_ub:.2f}%) | "
          f"util TB={mean_u:.4f} | max_time={max_t:.1f}s | max_tilt={max_tilt:.2f}° | invalid={inv}")

    common = sorted(set(cur) & set(base))
    if common:
        dn = [cur[f][0] - base[f][0] for f in common]
        du = [cur[f][2] - base[f][2] for f in common]
        se_u = st.stdev(du) / len(du) ** 0.5 if len(du) > 1 else 0.0
        print(f"So cặp với {a.base} ({len(common)} file chung): "
              f"Δn={sum(dn):+d} (hơn {sum(d>0 for d in dn)}, kém {sum(d<0 for d in dn)}, bằng {sum(d==0 for d in dn)}) | "
              f"Δutil={100*st.mean(du):+.2f} ± {100*se_u:.2f} điểm %")


if __name__ == "__main__":
    main()
