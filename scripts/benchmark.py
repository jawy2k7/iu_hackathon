#!/usr/bin/env python3
"""Chạy benchmark nhiều file trên solver C++17 (tự động build nếu chưa có binary) và kiểm định bằng checker.py.

Ví dụ:
    python scripts/benchmark.py tests/stress/s*.json --time 4 --jobs 4 --max-tilt 8 -- --threads 4 --max-tilt 8
    python scripts/benchmark.py ../ITHackathon/train/set_00000*.json --time 100 --jobs 2 --max-tilt 8
"""
from __future__ import annotations

import glob
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import solve  # noqa: E402


def main() -> int:
    argv = sys.argv[1:]
    extra: list[str] = []
    if "--" in argv:
        k = argv.index("--")
        argv, extra = argv[:k], argv[k + 1:]

    # Mở rộng wildcard trên Windows PowerShell/CMD nơi shell không tự glob
    expanded: list[str] = []
    skip_next = False
    for tok in argv:
        if skip_next:
            expanded.append(tok)
            skip_next = False
            continue
        if tok in {"--solver", "--time", "--jobs", "--out", "--max-tilt"}:
            expanded.append(tok)
            skip_next = True
            continue
        if any(ch in tok for ch in "*?["):
            matches = sorted(glob.glob(tok))
            expanded.extend(matches if matches else [tok])
        else:
            expanded.append(tok)

    nest_bin = solve.ensure_built()
    cmd = [sys.executable, str(ROOT / "solver_cpp" / "tools" / "bench.py"), "--solver", str(nest_bin), *expanded]
    if extra:
        cmd += ["--", *extra]
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    raise SystemExit(main())
