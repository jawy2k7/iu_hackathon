"""Chạy: uv run python solve.py input.json output.json [--time 105] [--verbose]"""
from __future__ import annotations

import time

START = time.monotonic()  # tính giờ từ lúc khởi động, trước khi nạp Numba

import argparse
import sys
from typing import Any

from src.io_json import read_problem, to_placements, write_output
from src.placer import solve_layout, warmup
from src.timer import Deadline
from src.verifier import verify

SAFE_GAP = 1.0005  # biên an toàn khi tự kiểm tra (đề: 1 mm)


def solve(inp: dict[str, Any], L: float, W: float, types: list, deadline: Deadline,
          log=None, tile_share: float = 0.0, interleave: bool = True) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Xếp rồi tự kiểm tra; bỏ các bộ lỗi (nếu có) cho tới khi sạch. Trả về (placements, báo cáo)."""
    n, layout = solve_layout(L, W, types, deadline, tile_share=tile_share, interleave=interleave, log=log)
    placements = to_placements(types, layout)
    report = verify(inp, {"placements": placements}, gap=SAFE_GAP)
    while not report["valid"]:
        bad = set(report["bad_sets"])
        if log:
            log(f"verifier báo lỗi ở bộ {sorted(bad)} -> bỏ các bộ này")
        if not bad:  # lỗi không gắn với bộ nào: trả về rỗng cho chắc
            placements = []
        else:
            placements = [p for p in placements if p["set_id"] not in bad]
        report = verify(inp, {"placements": placements}, gap=SAFE_GAP)
    return placements, report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Xếp mảnh rập lên tấm vải")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--time", type=float, default=105.0, help="ngân sách giây (tính từ lúc khởi động)")
    ap.add_argument("--tile-share", type=float, default=0.0, help="phần thời gian cho lặp khối (0 = tắt)")
    ap.add_argument("--no-interleave", action="store_true", help="tắt lượt BLF xếp xen kẽ từng bộ (như v1)")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args(argv)
    log = (lambda m: print(m, file=sys.stderr)) if a.verbose else None
    inp, L, W, types = read_problem(a.input)
    # biên dịch Numba ngay từ đầu (nhanh nếu đã có cache); thời gian này đã nằm trong ngân sách
    t_warm = warmup()
    if log:
        log(f"khởi động: nạp + biên dịch {time.monotonic() - START:.1f}s (biên dịch {t_warm:.1f}s)")
    # chừa thời gian cho verifier và ghi file
    deadline = Deadline(a.time - 10.0, start=START)
    placements, rep = solve(inp, L, W, types, deadline, log=log, tile_share=a.tile_share, interleave=not a.no_interleave)
    write_output(a.output, placements)
    print(f"n={rep['n']} WA={rep['WA']:.4f} tỉ lệ dùng vải={rep['utilization']:.4f} "
          f"thời gian={time.monotonic() - START:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
