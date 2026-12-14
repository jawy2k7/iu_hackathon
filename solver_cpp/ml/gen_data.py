#!/usr/bin/env python3
"""Sinh dữ liệu huấn luyện cho 2 mô hình LightGBM bằng cách chạy bin/harness trên tập train.

- rot: mỗi file chạy 1 lần với prior xoay đều (ph=0.5), ghi số mảnh của từng loại nằm ngang/dọc.
- cfg: mỗi file chạy mọi cấu hình trong CONFIGS (nhiều seed), ghi mật độ đạt được.

Quy trình đã dùng (máy 16 luồng, khoảng 40 phút):
    sh solver_cpp/build.sh --ml                  # build bin/harness
    python solver_cpp/ml/gen_data.py rot --data ../ITHackathon/train --secs 6 --step 2 --jobs 14
    python solver_cpp/ml/train.py --rot-only     # prior xoay phải có trước khi sinh dữ liệu cfg với --ml
    sh solver_cpp/build.sh --ml                  # build lại harness với prior mới
    python solver_cpp/ml/gen_data.py cfg --data ../ITHackathon/train --secs 8 --seeds 2 --step 3 --offset 1 --ml --jobs 14
    python solver_cpp/ml/train.py                # huấn luyện cả hai, ghi src/ml_trees.inc
    sh solver_cpp/build.sh --ml
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent / "bin" / ("harness.exe" if os.name == "nt" else "harness")

# Cấu hình ứng viên cho bộ chọn theo instance; định nghĩa nằm ở apply_config trong src/learned.cpp
# (harness nhận cfg=TÊN), thứ tự phải khớp kNames ở đó.
CONFIGS: dict[str, list[str]] = {name: [f"cfg={name}"] for name in ["base", "fine", "coarse", "local", "patient"]}


def set_area(inst: dict) -> float:
    """Tổng diện tích một bộ (mm²)."""
    total = 0.0
    for p in inst["pieces"]:
        if "radius" in p:
            total += p["quantity"] * math.pi * p["radius"] ** 2
        else:
            v = p["vertices"]
            a = sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))
            total += p["quantity"] * abs(a) / 2
    return total


def tile_sets(inst: dict, target_mm: float = 800.0) -> int:
    """Số bộ trong một tile, chọn giống tile_sets ưu tiên của solver (dài ~target_mm, <= 400 mảnh)."""
    area = set_area(inst)
    pps = sum(p["quantity"] for p in inst["pieces"])
    n_ub = max(1, int(inst["L"] * inst["W"] // area))
    k_max = max(1, min(n_ub, 400 // max(1, pps)))
    return min(range(1, k_max + 1), key=lambda k: abs(math.log(k * area / (inst["W"] * 0.8) / target_mm)))


def run(path: Path, n: int, secs: float, seed: int, extra: list[str]) -> dict | None:
    """Chạy harness một lần, trả về dict JSON hoặc None nếu lỗi."""
    cmd = [str(HARNESS), str(path), str(n), str(secs), str(seed), *extra]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=secs * 5 + 30)
        if proc.returncode == 0 and proc.stdout.strip():
            return json.loads(proc.stdout.strip().splitlines()[-1])
        err = proc.stderr.strip()[-200:]
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        err = repr(e)
    print(f"FAIL {path.name}: {err}", file=sys.stderr)
    return None


def file_list(data: Path, step: int, offset: int) -> list[Path]:
    """Lấy các file set_*.json theo bước nhảy để phủ đều tập train."""
    files = sorted(data.glob("set_*.json"))
    return files[offset::step]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("mode", choices=["rot", "cfg"])
    ap.add_argument("--data", type=Path, required=True, help="thư mục ITHackathon/train")
    ap.add_argument("--out", type=Path, default=HERE / "data")
    ap.add_argument("--secs", type=float, default=8.0)
    ap.add_argument("--seeds", type=int, default=2)
    ap.add_argument("--step", type=int, default=3, help="lấy 1 file mỗi STEP file")
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--ml", action="store_true", help="cfg: dùng prior xoay đã học (ml=1) cho mọi cấu hình")
    ap.add_argument("--append", action="store_true", help="ghi nối vào file dữ liệu thay vì ghi đè")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    files = file_list(a.data, a.step, a.offset)

    jobs: list[tuple[Path, str, int, list[str]]] = []
    if a.mode == "rot":
        jobs = [(f, "uniform", 1, ["ph=0.5"]) for f in files]
    else:
        ml = ["ml=1"] if a.ml else []
        jobs = [(f, name, s, args + ml) for f in files for name, args in CONFIGS.items()
                for s in range(1, a.seeds + 1)]

    def work(job: tuple[Path, str, int, list[str]]) -> dict | None:
        f, name, seed, extra = job
        inst = json.loads(f.read_text(encoding="utf-8-sig"))
        res = run(f, tile_sets(inst), a.secs, seed, extra)
        if res is not None:
            res.update(file=f.name, cfg=name, seed=seed)
        return res

    out_path = a.out / f"{a.mode}.jsonl"
    done = 0
    with ThreadPoolExecutor(a.jobs) as ex, out_path.open("a" if a.append else "w", encoding="utf-8") as fo:
        for res in ex.map(work, jobs):
            done += 1
            if res is not None:
                fo.write(json.dumps(res) + "\n")
                fo.flush()
            if done % 50 == 0:
                print(f"{done}/{len(jobs)}", file=sys.stderr, flush=True)
    print(f"wrote {out_path} ({done} runs)")


if __name__ == "__main__":
    main()
