"""Sinh bộ dữ liệu thử nghiệm MR1 (nhiều tấm vải) với seed cố định.

3 kịch bản chuẩn theo mo-rong-1-nhieu-tam.md mục 2.5:
- S1: 3 tấm chuẩn 6000 × 1500 mm giống nhau.
- S2: 1 tấm chuẩn 6000 × 1500 mm + 3 khúc tồn dài ngẫu nhiên 800–2500 mm, khổ 1500 mm.
- S3: 5 khúc tồn nhỏ, dài ngẫu nhiên 600–1500 mm, khổ 1000–1500 mm (nhiều khúc không chứa nổi 1 bộ).

Chạy:
    uv run python scripts/ext/make_multi.py --split val50 --scenarios S1,S2,S3 --out-dir results/mr1_inputs
    uv run python scripts/ext/make_multi.py --file ../ITHackathon/train/set_000000.json --scenario S2 -o s2.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)


def load_file_list(path: str, limit: int | None = None) -> list[str]:
    """Đọc danh sách tên đề (bỏ dòng chú thích # và dòng trống)."""
    items: list[str] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            items.append(s)
            if limit is not None and len(items) >= limit:
                break
    return items


def _rng_for(stem: str, scenario: str, seed: int) -> random.Random:
    h = hashlib.sha256(f"{seed}:{scenario}:{stem}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(h[:8], "big"))


def build_sheets(scenario: str, stem: str, seed: int = 20261217) -> list[dict[str, Any]]:
    """Sinh cấu hình danh sách tấm vải cho kịch bản S1 / S2 / S3 (tái lập 100% theo stem + seed)."""
    rng = _rng_for(stem, scenario, seed)
    if scenario == "S1":
        return [
            {"id": "S1", "L": 6000.0, "W": 1500.0},
            {"id": "S2", "L": 6000.0, "W": 1500.0},
            {"id": "S3", "L": 6000.0, "W": 1500.0},
        ]
    if scenario == "S2":
        sheets: list[dict[str, Any]] = [{"id": "S1", "L": 6000.0, "W": 1500.0}]
        for i in range(2, 5):
            # Làm tròn bội số 10 mm cho giống khúc vải cắt thực tế trong xưởng
            L_rem = float(rng.randrange(800, 2501, 10))
            sheets.append({"id": f"S{i}", "L": L_rem, "W": 1500.0})
        return sheets
    if scenario == "S3":
        sheets = []
        for i in range(1, 6):
            L_rem = float(rng.randrange(600, 1501, 10))
            W_rem = float(rng.randrange(1000, 1501, 10))
            sheets.append({"id": f"S{i}", "L": L_rem, "W": W_rem})
        return sheets
    raise ValueError(f"Kịch bản không hợp lệ: {scenario!r} (chỉ nhận S1, S2, S3)")


def make_multi_problem(
    base_inp: dict[str, Any],
    scenario: str,
    stem: str,
    seed: int = 20261217,
    split_sets: bool = True,
    target_sets: int | None = None,
) -> dict[str, Any]:
    """Tạo dict đề MR1 từ đề gốc 1 tấm + kịch bản."""
    out: dict[str, Any] = {
        "sheets": build_sheets(scenario, stem, seed=seed),
        "split_sets": split_sets,
        "pieces": base_inp["pieces"],
        "meta": {"source": stem, "scenario": scenario, "seed": seed},
    }
    if target_sets is not None:
        out["target_sets"] = target_sets
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sinh bộ đề MR1 (S1, S2, S3) với seed cố định")
    ap.add_argument("--data-dir", default=os.path.join(os.path.dirname(ROOT), "ITHackathon", "train"),
                    help="thư mục chứa set_000000.json ...")
    ap.add_argument("--file", default="", help="sinh cho 1 file đề cụ thể")
    ap.add_argument("--scenario", default="S2", choices=("S1", "S2", "S3"))
    ap.add_argument("-o", "--output", default="", help="đường dẫn file JSON đầu ra khi dùng --file")
    ap.add_argument("--split", choices=("eval20", "val50", "val100"), default="val50",
                    help="tập đề: eval20 (20 đề đầu eval_files.txt), val50 (50 đề đầu val100_files.txt)")
    ap.add_argument("--scenarios", default="S1,S2,S3", help="các kịch bản cách nhau bằng dấu phẩy")
    ap.add_argument("--seed", type=int, default=20261217)
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "results", "mr1_inputs"))
    a = ap.parse_args(argv)

    if a.file:
        with open(a.file, encoding="utf-8") as f:
            base = json.load(f)
        stem = os.path.splitext(os.path.basename(a.file))[0]
        prob = make_multi_problem(base, a.scenario, stem, seed=a.seed)
        dst = a.output or f"{stem}_{a.scenario}.json"
        os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        with open(dst, "w", encoding="utf-8") as f:
            json.dump(prob, f, ensure_ascii=False)
        print(f"Đã ghi {dst} ({len(prob['sheets'])} tấm)")
        return 0

    if a.split == "eval20":
        stems = load_file_list(os.path.join(ROOT, "results", "eval_files.txt"), limit=20)
    elif a.split == "val50":
        stems = load_file_list(os.path.join(ROOT, "results", "val100_files.txt"), limit=50)
    else:
        stems = load_file_list(os.path.join(ROOT, "results", "val100_files.txt"), limit=100)

    scenarios = [s.strip() for s in a.scenarios.split(",") if s.strip()]
    count = 0
    for sc in scenarios:
        sc_dir = os.path.join(a.out_dir, a.split, sc)
        os.makedirs(sc_dir, exist_ok=True)
        for stem in stems:
            src = os.path.join(a.data_dir, f"{stem}.json")
            with open(src, encoding="utf-8") as f:
                base = json.load(f)
            prob = make_multi_problem(base, sc, stem, seed=a.seed)
            dst = os.path.join(sc_dir, f"{stem}_{sc}.json")
            with open(dst, "w", encoding="utf-8") as f:
                json.dump(prob, f, ensure_ascii=False)
            count += 1
    print(f"Đã sinh {count} đề MR1 vào {os.path.join(a.out_dir, a.split)} ({', '.join(scenarios)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
