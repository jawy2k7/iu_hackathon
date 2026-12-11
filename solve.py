"""Chạy: uv run python solve.py input.json output.json [--time 105] [--verbose] [--ml on|off] [--ml-oof]
          [--portfolio on|off] [--gls-share 0.4] [--no-gls] [--retry cu|moi|khampha|tanso|ai] [--no-m6]
          [--trial-log f.jsonl]"""
from __future__ import annotations

import time

START = time.monotonic()  # tính giờ từ lúc khởi động, trước khi nạp Numba

import argparse
import sys
from typing import Any

from src.io_json import read_problem, to_placements, write_output
from src.placer import PORTFOLIO, PORTFOLIO_GLS_SHARE, portfolio_from_names, solve_layout, warmup
from src.timer import Deadline
from src.verifier import verify

SAFE_GAP = 1.0005  # biên an toàn khi tự kiểm tra (đề: 1 mm)
ML_DEFAULT = "on"  # mô hình dự đoán số bộ (src/ml.py); xem results/lgbm_report.md
PORTFOLIO_DEFAULT = "on"  # nhiều cấu hình BLF trong cùng ngân sách; xem results/portfolio_report.md, results/angles_report.md


def make_predictor(input_path: str, L: float, W: float, types: list, oof: bool = False, log=None):
    """Tạo hàm (n_il, t_il) -> n̂ từ mô hình LightGBM đã xuất JSON; lỗi gì cũng trả về None."""
    try:
        from src.features import runtime_features, static_features
        from src.ml import TargetModel, model_path

        path = model_path(input_path, oof=oof)
        model = TargetModel.load(path)
        st = static_features(L, W, types)
        if log:
            log(f"ML: dùng {path}")

        def predict(n_il: int, t_il: float) -> float | None:
            return model.predict_n(runtime_features(st, n_il, t_il))
        return predict
    except Exception as e:  # thiếu file, JSON hỏng, ...: dùng hành vi cũ
        if log:
            log(f"ML: không dùng được mô hình ({type(e).__name__}: {e})")
        return None


def proven_bound(L: float, W: float, types: list, log=None) -> int | None:
    """Cận trên số bộ đã chứng minh (src/bounds.py); lỗi gì cũng trả về None (không dừng sớm)."""
    try:
        from src.bounds import proven_upper_bound
        t0 = time.monotonic()
        b = proven_upper_bound(L, W, types)
        if log:
            log(f"cận đã chứng minh: {b} ({(time.monotonic() - t0) * 1000:.0f} ms)")
        return int(b["best"])
    except Exception as e:
        if log:
            log(f"cận: lỗi ({type(e).__name__}: {e}), không dừng sớm theo cận")
        return None


def solve(inp: dict[str, Any], L: float, W: float, types: list, deadline: Deadline,
          log=None, tile_share: float = 0.0, interleave: bool = True,
          predict=None, portfolio=None, gls_share: float = PORTFOLIO_GLS_SHARE,
          proven_ub: int | None = None, use_gls: bool = True, retry: str = "cu",
          trial_log=None, m6: bool = True, policy=None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Xếp rồi tự kiểm tra; bỏ các bộ lỗi (nếu có) cho tới khi sạch. Trả về (placements, báo cáo)."""
    n, layout = solve_layout(L, W, types, deadline, tile_share=tile_share, interleave=interleave, log=log,
                             predict=predict, portfolio=portfolio, gls_share=gls_share, proven_ub=proven_ub,
                             use_gls=use_gls, retry=retry, trial_log=trial_log, m6=m6, policy=policy)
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
    ap.add_argument("--ml", choices=("on", "off"), default=ML_DEFAULT,
                    help="dùng mô hình dự đoán số bộ để chọn mục tiêu BLF")
    ap.add_argument("--ml-oof", action="store_true",
                    help="benchmark trung thực: dùng mô hình fold KHÔNG chứa file này (models/folds.json)")
    ap.add_argument("--portfolio", choices=("on", "off"), default=PORTFOLIO_DEFAULT,
                    help="chạy lần lượt nhiều cấu hình BLF (src/placer.py PORTFOLIO), giữ bố cục tốt nhất rồi GLS")
    ap.add_argument("--portfolio-size", type=int, default=len(PORTFOLIO), help="số cấu hình đầu danh mục được dùng")
    ap.add_argument("--portfolio-set", default="", help='danh sách tên cấu hình (src/placer.py CONFIGS), vd "xao1,dai"')
    ap.add_argument("--gls-share", type=float, default=PORTFOLIO_GLS_SHARE,
                    help="phần thời gian luôn chừa cho GLS khi --portfolio on")
    ap.add_argument("--no-gls", action="store_true",
                    help="tắt pha GLS (cả --portfolio on/off): cấu hình đầu chạy BLF tới hạn, không chừa giờ cho GLS")
    ap.add_argument("--bound-stop", choices=("on", "off"), default="on",
                    help="dừng mọi pha ngay khi n đạt cận trên ĐÃ CHỨNG MINH (src/bounds.py)")
    ap.add_argument("--no-m6", action="store_true", help="tắt nước đi M6 (đổi tập góc theo loại) của --retry moi/khampha/ai")
    ap.add_argument("--retry", choices=("cu", "moi", "khampha", "tanso", "ai"), default="cu",
                    help="cách thử lại khi lượt BLF thất bại: cu (như cũ), moi (không lặp trạng thái), khampha (nước đi ngẫu nhiên, thu dữ liệu)")
    ap.add_argument("--trial-log", default="", help="ghi mỗi lượt tìm mục tiêu một dòng JSON vào file này (mặc định tắt)")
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
    proven_ub = proven_bound(L, W, types, log) if a.bound_stop == "on" else None
    predict = make_predictor(a.input, L, W, types, oof=a.ml_oof, log=log) if (a.ml == "on" or a.ml_oof) else None
    policy = None
    if a.retry in ("ai", "tanso"):
        try:
            from src.retry_ai import make_policy
            policy = make_policy(a.retry, a.input, L, W, types, oof=a.ml_oof, log=log)
        except Exception as e:  # thiếu mô hình, lỗi nạp: quay về moi
            if log:
                log(f"retry {a.retry}: không dùng được ({type(e).__name__}: {e}), dùng moi")
            policy = None
    trial_log, fh = None, None
    if a.trial_log:
        import json
        import os
        os.makedirs(os.path.dirname(os.path.abspath(a.trial_log)), exist_ok=True)
        fh = open(a.trial_log, "a", encoding="utf-8")
        stem = os.path.splitext(os.path.basename(a.input))[0]

        def trial_log(d: dict) -> None:
            fh.write(json.dumps({"file": stem, "mode": a.retry, **d}, separators=(",", ":")) + "\n")
            fh.flush()
    placements, rep = solve(inp, L, W, types, deadline, log=log, tile_share=a.tile_share,
                            interleave=not a.no_interleave, predict=predict,
                            portfolio=((portfolio_from_names(a.portfolio_set) if a.portfolio_set else
                                        PORTFOLIO[: max(1, a.portfolio_size)]) if a.portfolio == "on" else None),
                            gls_share=a.gls_share, proven_ub=proven_ub, use_gls=not a.no_gls,
                            retry=a.retry, trial_log=trial_log, m6=not a.no_m6, policy=policy)
    write_output(a.output, placements)
    print(f"n={rep['n']} WA={rep['WA']:.4f} tỉ lệ dùng vải={rep['utilization']:.4f} "
          f"thời gian={time.monotonic() - START:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
