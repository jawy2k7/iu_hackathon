#!/usr/bin/env python3
"""Kiểm tra cây xuất sang C++ cho kết quả giống LightGBM: chạy bin/harness với ml=1 rồi so prior xoay.

Ví dụ:
    python solver_cpp/ml/check_export.py ../ITHackathon/train/set_000000.json ../ITHackathon/train/set_000611.json
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np

from gen_data import HARNESS

HERE = Path(__file__).resolve().parent


def check(path: str, model: lgb.Booster) -> float:
    """Độ lệch lớn nhất giữa P(nằm ngang) của C++ và của LightGBM trên một file."""
    out = subprocess.run([str(HARNESS), path, "1", "0.2", "1", "ml=1"], capture_output=True, text=True, check=True)
    run = json.loads(out.stdout.strip().splitlines()[-1])
    types = [t for t in run["types"] if t["f"][13] < 0.5]  # hình tròn không có prior
    if not types:
        return 0.0
    want = np.clip(model.predict(np.array([t["f"] for t in types])), 0.1, 0.9)
    return float(np.max(np.abs(want - np.array([t["ph"] for t in types]))))


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    model = lgb.Booster(model_file=str(HERE / "models" / "rot.txt"))
    worst = max(check(p, model) for p in sys.argv[1:])
    print(f"max |C++ - LightGBM| = {worst:.2e}")
    sys.exit(0 if worst < 1e-5 else 1)


if __name__ == "__main__":
    main()
