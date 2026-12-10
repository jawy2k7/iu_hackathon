"""Thống kê log --verbose của một lần benchmark: số lượt BLF, lượt hỏng, thời gian còn lại cho GLS.

Chạy: uv run python scripts/log_stats.py results/outputs/eval40_mloff results/outputs/eval40_mlon ...
Lượt BLF "hỏng" = lượt nhắm mục tiêu T nhưng ra < T bộ.
"""
from __future__ import annotations

import glob
import os
import re
import sys

RE_BLF = re.compile(r"BLF lượt \d+: mục tiêu (\d+) -> (\d+) bộ .*còn ([\d.]+)s")
RE_IL = re.compile(r"BLF xen kẽ.*?: (\d+) bộ.*còn ([\d.]+)s")
RE_GLS = re.compile(r"GLS lượt \d+: .*-> được")


def stats(log_dir: str) -> dict[str, float]:
    turns = fails = gls_ok = 0
    left = []
    files = sorted(glob.glob(os.path.join(log_dir, "*.log")))
    for p in files:
        last_left = None
        with open(p, encoding="utf-8") as f:
            for ln in f:
                m = RE_BLF.search(ln)
                if m:
                    turns += 1
                    fails += int(m.group(2)) < int(m.group(1))
                    last_left = float(m.group(3))
                    continue
                m = RE_IL.search(ln)
                if m:
                    last_left = float(m.group(2))
                gls_ok += bool(RE_GLS.search(ln))
        if last_left is not None:
            left.append(last_left)
    k = max(1, len(files))
    return {"files": len(files), "blf_turns": turns / k, "blf_fails": fails / k,
            "gls_left": sum(left) / max(1, len(left)), "gls_sets": gls_ok / k}


def main(dirs: list[str]) -> int:
    print("| Lần chạy | Số log | Lượt BLF tb | Lượt BLF hỏng tb | Thời gian còn cho GLS tb (s) | Bộ GLS thêm tb |")
    print("|---|---|---|---|---|---|")
    for d in dirs:
        s = stats(d)
        print(f"| {os.path.basename(d.rstrip('/'))} | {s['files']} | {s['blf_turns']:.2f} | {s['blf_fails']:.2f} | "
              f"{s['gls_left']:.1f} | {s['gls_sets']:.2f} |")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
