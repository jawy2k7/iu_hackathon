#!/usr/bin/env python3
"""Đường "tốt nhất trong N seed": mật độ khối kỳ vọng khi chạy N lượt độc lập rồi giữ lượt tốt nhất.

Đọc các file JSONL do `ab_test.py --raw` ghi (gộp được nhiều kernel). Với mỗi (biến thể, số giây, file):
- tính chính xác kỳ vọng của max khi bốc ngẫu nhiên N trong m seed đã chạy (không hoàn lại);
- cột "chuẩn": cùng đại lượng nhưng giả định mật độ theo seed có phân phối chuẩn, dùng để ngoại suy N > m;
- mục "cùng ngân sách CPU": so N·r lượt dài s giây với N lượt dài r·s giây trên cùng file.

Ví dụ:
    python solver_cpp/ml/best_of_n.py solver_cpp/ml/kaggle_out_nesting-bestn-*/results/ab_*.jsonl
    python -m doctest solver_cpp/ml/best_of_n.py -v
"""
from __future__ import annotations

import argparse
import json
import math
import statistics as st
from collections import defaultdict
from pathlib import Path

Runs = dict[str, list[float]]  # file -> mật độ của từng seed


def expected_max(values: list[float], n: int) -> float:
    """Kỳ vọng của max khi bốc ngẫu nhiên n trong các giá trị (không hoàn lại).

    >>> expected_max([1, 2, 3, 4], 1)
    2.5
    >>> round(expected_max([1, 2, 3, 4], 2), 4)
    3.3333
    >>> expected_max([4, 1, 3, 2], 4)
    4.0
    """
    xs = sorted(values)
    return sum(x * math.comb(i, n - 1) for i, x in enumerate(xs)) / math.comb(len(xs), n)


def normal_max_factor(n: int) -> float:
    """E[max của n biến chuẩn tắc độc lập], tích phân số.

    >>> round(normal_max_factor(1), 4), round(normal_max_factor(2), 4), round(normal_max_factor(3), 4)
    (0.0, 0.5642, 0.8463)
    """
    nd, h = st.NormalDist(), 0.002
    s = h * sum(x * n * nd.pdf(x) * nd.cdf(x) ** (n - 1) for x in (i * h for i in range(-4000, 4001)))
    return max(0.0, s)  # n = 1: tích phân bằng 0, sai số làm tròn có thể ra -0.0


def mean_se(diffs: list[float]) -> str:
    """Trung bình ± sai số chuẩn, đổi sang điểm %."""
    se = st.stdev(diffs) / len(diffs) ** 0.5 if len(diffs) > 1 else float("nan")
    return f"{100 * st.mean(diffs):+.2f} ± {100 * se:.2f}"


def load(paths: list[Path], field: str) -> dict[tuple[str, float], Runs]:
    """Gom mật độ theo (biến thể, số giây) rồi theo file; bỏ lượt lỗi."""
    groups: dict[tuple[str, float], Runs] = defaultdict(lambda: defaultdict(list))
    for p in paths:
        for line in p.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if field in r:
                groups[(r["variant"], float(r["secs"]))][r["file"]].append(r[field])
    return groups


def curve(variant: str, secs: float, runs: Runs, extra: list[int]) -> None:
    """In bảng N, CPU-giây, mật độ kỳ vọng, mức tăng so với N=1 (đo và mô hình chuẩn)."""
    m = min(len(v) for v in runs.values())
    if m < 2:
        print(f"\n{variant or '(mặc định)'} | {secs:g} s: cần ít nhất 2 seed mỗi file, bỏ qua")
        return
    ns = sorted({2 ** k for k in range(m.bit_length()) if 2 ** k <= m} | {m})
    sigma = {f: st.stdev(v) for f, v in runs.items()}
    print(f"\n{variant or '(mặc định)'} | {secs:g} s | {len(runs)} file | {m} seed/file "
          f"| độ lệch chuẩn theo seed TB {100 * st.mean(sigma.values()):.2f} điểm %")
    print(f"{'N':>5} {'CPU-s':>7} {'mật độ':>8}  {'so với N=1 (đo)':>18}  {'mô hình chuẩn':>13}")
    for n in ns + [x for x in extra if x > m]:
        model = 100 * normal_max_factor(n) * st.mean(sigma.values())
        if n <= m:
            best = {f: expected_max(v, n) for f, v in runs.items()}
            diffs = [best[f] - st.mean(v) for f, v in runs.items()]
            print(f"{n:5d} {n * secs:7g} {st.mean(best.values()):8.4f}  {mean_se(diffs):>18}  {model:+13.2f}")
        else:
            print(f"{n:5d} {n * secs:7g} {'':8}  {'(ngoại suy)':>18}  {model:+13.2f}")


def same_budget(variant: str, lo: tuple[float, Runs], hi: tuple[float, Runs]) -> None:
    """So N·r lượt ngắn với N lượt dài (dài gấp r lần) trên các file chung, cùng tổng CPU-giây."""
    (s_lo, r_lo), (s_hi, r_hi) = lo, hi
    ratio = round(s_hi / s_lo)
    files = sorted(set(r_lo) & set(r_hi))
    if abs(ratio * s_lo - s_hi) > 1e-6 or not files:
        return
    m_lo, m_hi = min(len(r_lo[f]) for f in files), min(len(r_hi[f]) for f in files)
    print(f"\n{variant or '(mặc định)'}: cùng ngân sách CPU, {s_lo:g} s × N·{ratio} lượt so với {s_hi:g} s × N lượt")
    n = 1
    while n <= m_hi and n * ratio <= m_lo:
        diffs = [expected_max(r_lo[f], n * ratio) - expected_max(r_hi[f], n) for f in files]
        wins = sum(d > 0 for d in diffs)
        print(f"  N={n:<3d} ({n * s_hi:g} CPU-s): lượt ngắn hơn {mean_se(diffs)} điểm %, thắng {wins}/{len(files)} file")
        n *= 2


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("raw", nargs="+", type=Path, help="file JSONL từ ab_test.py --raw")
    ap.add_argument("--field", default="density", help="density hoặc eff")
    ap.add_argument("--extra", type=int, nargs="*", default=[64, 256, 1024], help="N ngoại suy bằng mô hình chuẩn")
    a = ap.parse_args()
    groups = load(a.raw, a.field)
    for (variant, secs), runs in sorted(groups.items()):
        curve(variant, secs, runs, a.extra)
    for variant in sorted({v for v, _ in groups}):
        by_secs = sorted((s, r) for (v, s), r in groups.items() if v == variant)
        for i, lo in enumerate(by_secs):
            for hi in by_secs[i + 1:]:
                same_budget(variant, lo, hi)


if __name__ == "__main__":
    main()
