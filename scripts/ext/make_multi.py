"""Sinh đề bài toán nhiều tấm vải (MR1) từ 1 file train gốc với seed cố định.

Ba kịch bản chuẩn (mục 2.5):
  - S1: 3 tấm 6000 x 1500 giống nhau.
  - S2: 1 tấm 6000 x 1500 và 3 khúc tồn dài ngẫu nhiên 800-2500 mm, khổ 1500 mm.
  - S3: 5 khúc tồn nhỏ, dài 600-1500 mm, khổ 1000-1500 mm (nhiều khúc < 1 bộ).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
from typing import Any


def make_scenario_sheets(scenario: str, file_key: str, base_seed: int = 2026) -> list[dict[str, Any]]:
    """Tạo danh sách tấm cho kịch bản S1/S2/S3 cố định theo (scenario, file_key, base_seed)."""
    sc = scenario.upper()
    digest = hashlib.sha256(f"{base_seed}:{sc}:{file_key}".encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(digest[:8], "little"))

    if sc == "S1":
        return [
            {"id": "S1", "L": 6000.0, "W": 1500.0},
            {"id": "S2", "L": 6000.0, "W": 1500.0},
            {"id": "S3", "L": 6000.0, "W": 1500.0},
        ]
    if sc == "S2":
        sheets = [{"id": "S1", "L": 6000.0, "W": 1500.0}]
        for i in range(2, 5):
            L_rem = float(rng.randint(800, 2500))
            sheets.append({"id": f"S{i}", "L": L_rem, "W": 1500.0})
        return sheets
    if sc == "S3":
        sheets = []
        for i in range(1, 6):
            L_rem = float(rng.randint(600, 1500))
            W_rem = float(rng.randint(1000, 1500))
            sheets.append({"id": f"S{i}", "L": L_rem, "W": W_rem})
        return sheets
    raise ValueError(f"Kịch bản không hợp lệ '{scenario}' (chọn S1, S2 hoặc S3)")


def build_multi_problem(
    base_inp: dict[str, Any],
    scenario: str,
    file_key: str,
    split_sets: bool = True,
    seed: int = 2026,
) -> dict[str, Any]:
    """Đóng gói đề MR1 chuẩn JSON từ đề gốc 1 tấm."""
    return {
        "sheets": make_scenario_sheets(scenario, file_key, base_seed=seed),
        "split_sets": bool(split_sets),
        "scenario": scenario.upper(),
        "source_file": file_key,
        "pieces": base_inp["pieces"],
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Sinh file đề MR1 (nhiều tấm vải) từ file train gốc.")
    ap.add_argument("input", help="Đường dẫn file JSON đề gốc")
    ap.add_argument("--scenario", choices=["S1", "S2", "S3"], required=True)
    ap.add_argument("--split-sets", action="store_true", default=True)
    ap.add_argument("--no-split", action="store_true", help="Đặt split_sets=false")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("-o", "--out", required=True, help="File JSON đầu ra")
    args = ap.parse_args()

    with open(args.input, "r", encoding="utf-8") as f:
        base_inp = json.load(f)
    split = False if args.no_split else bool(args.split_sets)
    prob = build_multi_problem(base_inp, args.scenario, os.path.basename(args.input), split_sets=split, seed=args.seed)
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(prob, f, indent=2)
    dims = ", ".join(f"{s['id']}({s['L']:.0f}x{s['W']:.0f})" for s in prob["sheets"])
    print(f"Đã tạo {args.out} [{args.scenario}, split={split}]: {dims}")


if __name__ == "__main__":
    main()
