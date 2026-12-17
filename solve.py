"""Điểm vào chính của bộ giải IT Hackathon 2026 (hỗ trợ cả đề gốc 1 tấm và MR1 nhiều tấm).

Chạy:
    python solve.py input.json output.json
    python solve.py input.json output.json --time 105 --threads 4 --seed 2026
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from typing import Any

from src.ext.multi_sheet import GAP_DEFAULT, _find_nest_bin, solve_multi_sheet, solve_single_sheet, verify_multi
from src.verifier import verify


def _solve_legacy_single(
    inp: dict[str, Any],
    time_limit: float,
    threads: int,
    seed: int,
    gap: float,
    backend: str,
) -> dict[str, Any]:
    """Giải đề gốc 1 tấm (L, W) bằng lõi C++17 (mihu/nest), kiểm định chặt bằng src/verifier.py."""
    nest_bin = _find_nest_bin() if backend in ("auto", "nest") else None
    out: dict[str, Any] = {"placements": []}

    if nest_bin is not None:
        with tempfile.TemporaryDirectory(prefix="solve1_") as td:
            in_p = os.path.join(td, "in.json")
            out_p = os.path.join(td, "out.json")
            with open(in_p, "w", encoding="utf-8") as f:
                json.dump(inp, f)
            cmd = [
                nest_bin, in_p, out_p,
                "--time", f"{max(0.5, time_limit):.2f}",
                "--threads", str(max(1, threads)),
                "--seed", str(seed),
                "--quiet",
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            if proc.returncode == 0 and os.path.isfile(out_p):
                with open(out_p, "r", encoding="utf-8") as f:
                    cand = json.load(f)
                if verify(inp, cand, gap=gap)["valid"]:
                    out = cand

    # Dự phòng nếu thiếu binary hoặc lỗi hiếm gặp -> lùi về nghiệm Python hợp lệ (không trả output lỗi)
    if not out["placements"]:
        pls = solve_single_sheet(
            float(inp["L"]), float(inp["W"]), inp["pieces"],
            time_limit=min(time_limit, 10.0), threads=threads, seed=seed,
            backend="python" if backend == "python" else "auto", gap_safe=gap,
        )
        # Giữ đúng schema đề gốc 1 tấm (không gắn khóa "sheet")
        clean_pls = [{k: v for k, v in p.items() if k != "sheet"} for p in pls]
        cand = {"placements": clean_pls}
        if verify(inp, cand, gap=gap)["valid"]:
            out = cand
    return out


def solve_problem(
    inp: dict[str, Any],
    time_limit: float = 105.0,
    threads: int = 4,
    seed: int = 2026,
    gap: float = GAP_DEFAULT,
    backend: str = "auto",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Tự nhận diện đề 1 tấm hoặc đề MR1 nhiều tấm ('sheets'), trả về (output_json, verify_report)."""
    budget = min(max(1.0, time_limit), 108.0)  # Q2: luôn dừng an toàn dưới trần 120s
    if isinstance(inp.get("sheets"), list) and len(inp["sheets"]) > 0:
        res = solve_multi_sheet(
            inp, time_limit=budget, threads=threads, seed=seed,
            backend=backend, gap_safe=gap, enable_step_d=True,
        )
        return res["output"], res["verify"]

    out = _solve_legacy_single(inp, time_limit=budget, threads=threads, seed=seed, gap=gap, backend=backend)
    rep = verify(inp, out, gap=gap)
    if not rep["valid"]:
        out = {"placements": []}
        rep = verify(inp, out, gap=gap)
    return out, rep


def main() -> None:
    ap = argparse.ArgumentParser(description="Bộ giải IT Hackathon 2026 (1 tấm + MR1 nhiều tấm).")
    ap.add_argument("input_json", help="Đường dẫn file JSON đầu vào")
    ap.add_argument("output_json", help="Đường dẫn file JSON kết quả")
    ap.add_argument("--time", type=float, default=105.0, help="Ngân sách thời gian giây (mặc định 105s, trần 108s)")
    ap.add_argument("--threads", type=int, default=4, help="Số luồng CPU")
    ap.add_argument("--seed", type=int, default=2026, help="Seed ngẫu nhiên")
    ap.add_argument("--gap", type=float, default=GAP_DEFAULT, help="Khe kiểm định mm (mặc định 1.0 khớp solver_cpp)")
    ap.add_argument("--backend", choices=["auto", "nest", "gate3", "python"], default="auto")
    args = ap.parse_args()

    with open(args.input_json, "r", encoding="utf-8") as f:
        inp = json.load(f)

    out, rep = solve_problem(
        inp, time_limit=args.time, threads=args.threads, seed=args.seed,
        gap=args.gap, backend=args.backend,
    )
    os.makedirs(os.path.dirname(os.path.abspath(args.output_json)), exist_ok=True)
    with open(args.output_json, "w", encoding="utf-8") as f:
        json.dump(out, f)

    is_multi = isinstance(inp.get("sheets"), list) and len(inp["sheets"]) > 0
    if is_multi:
        rep_chk = verify_multi(inp, out, gap=args.gap)
        print(
            f"[MR1] valid={rep_chk['valid']} | n={rep_chk['n']} | split_sets={rep_chk['split_sets_count']} | "
            f"util={rep_chk['utilization']*100:.2f}% | sheets_used={len(rep_chk['sheets_used'])}/{len(inp['sheets'])}"
        )
        sys.exit(0 if rep_chk["valid"] else 1)

    print(f"[1-SHEET] valid={rep['valid']} | n={rep['n']} | util={rep['utilization']*100:.2f}% | min_gap={rep['min_gap']}")
    sys.exit(0 if rep["valid"] else 1)


if __name__ == "__main__":
    main()
