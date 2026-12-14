"""Chạy: uv run python solve.py input.json output.json [--time 105] [--verbose] [--ml on|off] [--ml-oof]
          [--portfolio on|off] [--gls-share 0.4] [--no-gls] [--retry cu|moi|khampha|tanso|ai] [--no-m6]
          [--trial-log f.jsonl]
          [--goc-mbr duoi8|duoi5|tatca] [--thu-tu area|rect] [--cap-khac-loai] [--gls-mode cu|chonglap|tat] [--pa-moi]
          [--gls-gan 25 --gls-gan-du 0.02 --gls-gan-nguon ban_sua|bo_moi] [--gls-sua-co mot|nhieu|ai]
          [--gls-chuyen co_dinh|ai] [--luong N]"""
from __future__ import annotations

import time

START = time.monotonic()  # tính giờ từ lúc khởi động, trước khi nạp Numba

import argparse
import sys
from dataclasses import replace
from typing import Any

from src.io_json import read_problem, to_placements, write_output
from src.placer import (GLS_GAN_DU, PORTFOLIO, PORTFOLIO_GLS_SHARE, cap_mbr, portfolio_from_names, solve_layout,
                        warmup)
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
          trial_log=None, order_base: str = "area", cross_pairs: bool = False,
          gls_mode: str = "cu", gls_gan: float = 0.0,
          gls_gan_du: float = GLS_GAN_DU, gls_gan_nguon: str = "ban_sua",
          m6: bool = True, policy=None, gls_sua_co: str = "mot",
          gls_chuyen: str = "co_dinh", luong: int = 1) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Xếp rồi tự kiểm tra; bỏ các bộ lỗi (nếu có) cho tới khi sạch. Trả về (placements, báo cáo).

    luong > 1 (src/song_song.py): chạy luong tiến trình, tiến trình 0 đúng cấu hình như luong = 1, các tiến trình phụ
    khác seed, dùng chung số bộ tốt nhất; giữ bố cục nhiều bộ nhất qua kiểm tra.
    """
    kw = dict(tile_share=tile_share, interleave=interleave, predict=predict, gls_share=gls_share,
              proven_ub=proven_ub, use_gls=use_gls, retry=retry, order_base=order_base, cross_pairs=cross_pairs,
              gls_mode=gls_mode, gls_gan=gls_gan, gls_gan_du=gls_gan_du, gls_gan_nguon=gls_gan_nguon, m6=m6,
              policy=policy, gls_sua_co=gls_sua_co, gls_chuyen=gls_chuyen)
    if luong <= 1:
        n, layout = solve_layout(L, W, types, deadline, log=log, portfolio=portfolio, trial_log=trial_log, **kw)
        cands = [(n, 0, layout)]
    else:
        from src.song_song import chay_song_song

        def chay(i: int, chung) -> tuple[int, list]:
            pf = portfolio if i == 0 or portfolio is None else tuple(replace(c, seed=c.seed + 1000 * i)
                                                                     for c in portfolio)
            lg = log if log is None or i == 0 else (lambda m, _i=i: log(f"[luồng {_i}] {m}"))
            tl = trial_log if trial_log is None or i == 0 else (lambda d, _i=i: trial_log({"w": _i, **d}))
            return solve_layout(L, W, types, deadline, log=lg, portfolio=pf, trial_log=tl, seed=i, chung=chung,
                                bo_goc=i > 0, **kw)
        cands = chay_song_song(luong, chay, deadline, log=log)
    placements, report, chon = pick_verified(inp, types, cands, log)
    if luong > 1:
        if log:
            log(f"luồng: {', '.join(f'{i}={n}' for n, i, _ in sorted(cands, key=lambda e: e[1]))}; chọn luồng {chon}")
        if trial_log is not None:
            trial_log({"cfg": "luong", "ns": [[i, n] for n, i, _ in sorted(cands, key=lambda e: e[1])],
                       "chon": chon, "n": report["n"]})
    return placements, report


def pick_verified(inp: dict[str, Any], types: list, cands: list[tuple[int, int, list]],
                  log=None) -> tuple[list[dict[str, Any]], dict[str, Any], int]:
    """cands = [(n, luồng, layout)] sắp n giảm dần. Kiểm tra lần lượt (bỏ bộ lỗi tới khi sạch), dừng khi bản sau
    không thể hơn bản tốt nhất đã kiểm. Trả về (placements, báo cáo, luồng được chọn)."""
    best = None
    for n, i, layout in cands:
        if best is not None and n <= best[1]["n"]:
            break
        placements = to_placements(types, layout)
        report = verify(inp, {"placements": placements}, gap=SAFE_GAP)
        while not report["valid"]:
            bad = set(report["bad_sets"])
            if log:
                log(f"verifier báo lỗi ở bộ {sorted(bad)} (luồng {i}) -> bỏ các bộ này")
            if not bad:  # lỗi không gắn với bộ nào: trả về rỗng cho chắc
                placements = []
            else:
                placements = [p for p in placements if p["set_id"] not in bad]
            report = verify(inp, {"placements": placements}, gap=SAFE_GAP)
        if best is None or report["n"] > best[1]["n"]:
            best = (placements, report, i)
    return best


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
    # phương án mới (team chốt 11/12/2026); mặc định giữ hành vi cũ cho tới khi đo xong theo QUY_TRINH_DO.md
    ap.add_argument("--goc-mbr", choices=("tatca", "duoi5", "duoi8"), default="duoi8",
                    help="góc MBR: chỉ loại lệch trục ≤ 8° (duoi8, mặc định: ràng buộc thực tiễn doanh nghiệp, team "
                         "chốt 12/12), < 5° (duoi5, ý 4), hay mọi loại (tatca, chỉ để so sánh)")
    ap.add_argument("--thu-tu", choices=("area", "rect"), default="area",
                    help="ý 2: thứ tự gốc của loại mảnh: to trước (area) hay gần chữ nhật và to trước (rect)")
    ap.add_argument("--cap-khac-loai", action="store_true", help="ý 3: ghép thêm cặp khác loại (mảnh lồi + mảnh lõm)")
    ap.add_argument("--gls-mode", choices=("cu", "chonglap", "tat"), default="cu",
                    help="ý 5/6: GLS như cũ, GLS chống lặp (rồi trả giờ cho BLF), hoặc tắt GLS nhưng giữ cách dừng của các cấu hình")
    ap.add_argument("--gls-gan", type=float, default=0.0,
                    help="phương án (a), dùng với --no-gls: chừa bấy nhiêu giây cuối cho GLS co dải best+1 khi suýt được "
                         "(0 = tắt)")
    ap.add_argument("--gls-gan-du", type=float, default=GLS_GAN_DU,
                    help="phương án (a): chỉ chạy GLS khi dải dư không quá tỉ lệ này của L (mặc định 0,02)")
    ap.add_argument("--gls-gan-nguon", choices=("ban_sua", "bo_moi"), default="ban_sua",
                    help="phương án (a): GLS co bản sửa tốt nhất do chính sách thử lại chọn (ban_sua) "
                         "hay bố cục tốt nhất + 1 bộ mới (bo_moi)")
    ap.add_argument("--gls-sua-co", choices=("mot", "nhieu", "ai"), default="mot",
                    help="GLS bản sửa: co bản dư ít nhất (mot), co lần lượt các bản dư ≤ ngưỡng (nhieu), hay co lần "
                         "lượt theo xác suất của mô hình học trên dữ liệu Kaggle (ai, phương án A)")
    ap.add_argument("--gls-chuyen", choices=("co_dinh", "ai"), default="co_dinh",
                    help="bước 3: co_dinh = BLF dừng khi còn --gls-gan giây; ai = AI (mô hình q_blf) chọn lúc chuyển "
                         "sớm sang GLS theo từng đề, sớm nhất khi còn 45 s (cần --gls-gan-nguon ban_sua)")
    ap.add_argument("--luong", type=int, default=1,
                    help="số tiến trình cho mỗi đề (src/song_song.py): 1 = như cũ; 0 = theo số nhân CPU; luôn không quá "
                         "số nhân. Các tiến trình phụ khác seed, dùng chung số bộ tốt nhất")
    ap.add_argument("--pa-moi", action="store_true", help="bật cả ý 2, 3, 4 (= --goc-mbr duoi5 --thu-tu rect --cap-khac-loai)")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args(argv)
    if a.pa_moi:
        a.goc_mbr, a.thu_tu, a.cap_khac_loai = "duoi5", "rect", True
    luong = 1
    if a.luong != 1:
        from src.song_song import so_luong
        luong = so_luong(a.luong)
    log = (lambda m: print(m, file=sys.stderr)) if a.verbose else None
    inp, L, W, types = read_problem(a.input)
    # biên dịch Numba ngay từ đầu (nhanh nếu đã có cache); thời gian này đã nằm trong ngân sách
    t_warm = warmup()
    if log:
        log(f"khởi động: nạp + biên dịch {time.monotonic() - START:.1f}s (biên dịch {t_warm:.1f}s), {luong} tiến trình")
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
    portfolio = ((portfolio_from_names(a.portfolio_set) if a.portfolio_set else
                  PORTFOLIO[: max(1, a.portfolio_size)]) if a.portfolio == "on" else None)
    if portfolio is not None and a.goc_mbr == "duoi5":  # ý 4: góc MBR chỉ cho loại lệch trục < 5°
        portfolio = tuple(replace(c, angles="mbr5") if c.angles == "mbr" else c for c in portfolio)
    elif portfolio is not None and a.goc_mbr == "duoi8":  # thực tiễn doanh nghiệp: MBR chỉ khi lệch ≤ 8°
        portfolio = tuple(replace(c, angles=cap_mbr(c.angles)) for c in portfolio)
    placements, rep = solve(inp, L, W, types, deadline, log=log, tile_share=a.tile_share,
                            interleave=not a.no_interleave, predict=predict, portfolio=portfolio,
                            gls_share=a.gls_share, proven_ub=proven_ub, use_gls=not a.no_gls,
                            retry=a.retry, trial_log=trial_log, order_base=a.thu_tu,
                            cross_pairs=a.cap_khac_loai, gls_mode=a.gls_mode, gls_gan=a.gls_gan,
                            gls_gan_du=a.gls_gan_du, gls_gan_nguon=a.gls_gan_nguon, m6=not a.no_m6, policy=policy,
                            gls_sua_co=a.gls_sua_co, gls_chuyen=a.gls_chuyen, luong=luong)
    write_output(a.output, placements)
    print(f"n={rep['n']} WA={rep['WA']:.4f} tỉ lệ dùng vải={rep['utilization']:.4f} "
          f"thời gian={time.monotonic() - START:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
