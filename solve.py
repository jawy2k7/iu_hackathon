"""Chạy: uv run python solve.py input.json output.json [--time 105] [--verbose] [--ml on|off] [--ml-oof]
          [--portfolio on|off] [--gls-share 0.4] [--no-gls] [--retry cu|moi|khampha|tanso|ai] [--no-m6]
          [--trial-log f.jsonl]
          [--goc-mbr duoi8|duoi5|tatca] [--thu-tu area|rect] [--cap-khac-loai] [--gls-mode cu|chonglap|tat] [--pa-moi]
          [--gls-gan 25 --gls-gan-du 0.02 --gls-gan-nguon ban_sua|bo_moi] [--gls-sua-co mot|nhieu|ai]
          [--gls-chuyen co_dinh|ai] [--gls on|off] [--luong N] [--cpp ghep|tat|chi]

Mặc định (chạy không tham số) = bản nộp ghép:
- Song song (N - 1) luồng C++ (solver_cpp/bin/nest: ghép khối tuần hoàn + cặp keyhole + GLS kiểu sparrow, kGap = 1,00055 mm)
  và 1 tiến trình Python (--portfolio on --portfolio-set =xk_mbr --gls off --retry moi --goc-mbr duoi8 --gls-gan 25
  --gls-gan-du 0.02 --gls-gan-nguon ban_sua).
- Cả hai cùng tuân thủ giới hạn góc MBR ≤ 8° (--goc-mbr duoi8) và cùng đi qua verifier độc lập (SAFE_GAP = 1,0005 mm).
- Thuần Python: --cpp tat. Chỉ C++ (lỗi tự lùi về Python): --cpp chi."""
from __future__ import annotations

import time

START = time.monotonic()  # tính giờ từ lúc khởi động, trước khi nạp Numba

import argparse
import sys
from dataclasses import replace
from typing import Any

from src.io_json import read_problem, to_placements, write_output
from src.placer import (GLS_GAN_DU, PORTFOLIO, PORTFOLIO_GLS_SHARE, cap_mbr, portfolio_from_names, solve_layout,
                        upper_bound, warmup)
from src.timer import Deadline
from src.verifier import verify

SAFE_GAP = 1.0001  # biên an toàn khi tự kiểm tra (đề: 1 mm, sai số checker 1e-6 -> vẫn dư 100 lần)
TIME_DEFAULT = 115.0  # ngân sách mặc định Kịch bản 3 (chạy nội bộ 110 s, chừa 10 s trước hạn 120 s)
GOC_MBR_DEFAULT = "duoi8"  # ràng buộc thực tiễn xưởng may: chỉ xoay MBR khi mảnh lệch trục ≤ 8° (mở tự do: --goc-mbr tatca)
ML_DEFAULT = "on"  # mô hình dự đoán số bộ (src/ml.py); xem results/lgbm_report.md
PORTFOLIO_DEFAULT = "on"  # nhiều cấu hình BLF trong cùng ngân sách; xem results/portfolio_report.md, results/angles_report.md
PORTFOLIO_SET_DEFAULT = "=xk_mbr"  # bản nộp: một cấu hình góc MBR (chỉ loại lệch trục ≤ 8°)
GLS_DEFAULT = "off"  # tắt GLS chừa giờ cố định; dùng GLS bản sửa 25 s cuối
RETRY_DEFAULT = "moi"  # thử lại không lặp trạng thái (+ M6)
GLS_GAN_DEFAULT = 25.0  # GLS bản sửa 25 s cuối
CPP_DEFAULT = "ghep"  # mặc định ghép C++ + Python (tự dồn hết sang C++ khi n_ub < 16)
PY_MIN_UB_DEFAULT = 28  # trên ≤ 4 nhân: dồn 4/4 C++ trừ phân khúc n_ub ≥ 28, aspect ≥ 2,8, ≥ 18 mảnh/bộ; trên ≥ 5 nhân tự hạ về 16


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
          gls_chuyen: str = "co_dinh", luong: int = 1,
          cpp: str = "tat", goc_mbr: str = GOC_MBR_DEFAULT, input_path: str = "",
          luong_dat_tay: bool = True, py_min_ub: int = PY_MIN_UB_DEFAULT) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Xếp rồi tự kiểm tra; bỏ các bộ lỗi (nếu có) cho tới khi sạch. Trả về (placements, báo cáo).

    cpp = "tat": thuần Python (luong > 1 dùng src/song_song.py).
    cpp = "ghep" / "chi": điều phối C++ solver_cpp/bin/nest + Python qua src/ghep_cpp.py; thiếu binary tự lùi về Python.
    """
    kw = dict(tile_share=tile_share, interleave=interleave, predict=predict, gls_share=gls_share,
              proven_ub=proven_ub, use_gls=use_gls, retry=retry, order_base=order_base, cross_pairs=cross_pairs,
              gls_mode=gls_mode, gls_gan=gls_gan, gls_gan_du=gls_gan_du, gls_gan_nguon=gls_gan_nguon, m6=m6,
              policy=policy, gls_sua_co=gls_sua_co, gls_chuyen=gls_chuyen)
    used_cpp = False
    if cpp in ("ghep", "chi"):
        from src.ghep_cpp import chay_ghep_cpp, phan_chia_nhan, tim_hoac_build_cpp
        cpp_bin = tim_hoac_build_cpp(log=log)
        if cpp_bin is not None:
            used_cpp = True
            n_ub_est = proven_ub if proven_ub is not None else upper_bound(L, W, types, 1.001)
            aspect_wm = None
            try:
                from src.features import static_features
                aspect_wm = float(static_features(L, W, types)["aspect_wmean"])
            except Exception:
                aspect_wm = None
            pcs_per_set = sum(int(t.quantity) for t in types)
            cpp_th, py_pr, chia_gio = phan_chia_nhan(
                cpp, luong, luong_dat_tay, n_ub=n_ub_est, py_min_ub=py_min_ub,
                aspect_wmean=aspect_wm, pieces_per_set=pcs_per_set,
            )
            if log:
                che_do = "1 nhân chia giờ" if chia_gio else ("chỉ C++" if py_pr <= 0 else "song song")
                log(f"ghép C++/Python ({che_do}): C++ {cpp_th} luồng, Python {py_pr} tiến trình, góc {goc_mbr}")

            def _chay_py_1(dl: Deadline, chung_obj) -> tuple[int, list]:
                warmup()
                return solve_layout(L, W, types, dl, log=log, portfolio=portfolio, trial_log=trial_log,
                                    chung=chung_obj, **kw)

            cands = chay_ghep_cpp(inp, input_path, cpp_bin, cpp_th, py_pr, goc_mbr, proven_ub, deadline,
                                  _chay_py_1, log=log, chia_gio=chia_gio)
        elif not luong_dat_tay:
            from src.song_song import so_luong
            luong = so_luong(0)

    if not used_cpp:
        if luong > 1:
            from src.song_song import so_luong
            luong = so_luong(luong)
        warmup()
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
    if used_cpp or luong > 1:
        pairs_ns = sorted(((e[1], e[0]) for e in cands), key=lambda x: x[0])
        if log:
            nhan_luong = lambda k: "cpp" if k == -1 else str(k)
            log(f"luồng: {', '.join(f'{nhan_luong(i)}={n}' for i, n in pairs_ns)}; chọn {nhan_luong(chon)}")
        if trial_log is not None:
            trial_log({"cfg": "luong", "ns": [[i, n] for i, n in pairs_ns],
                       "chon": chon, "n": report["n"]})
    return placements, report


def pick_verified(inp: dict[str, Any], types: list, cands: list,
                  log=None) -> tuple[list[dict[str, Any]], dict[str, Any], int]:
    """cands = [(n, luồng, layout)] hoặc [(n, luồng, kind, data)] sắp n giảm dần.
    Kiểm tra lần lượt ở khe SAFE_GAP (bỏ bộ lỗi tới khi sạch), dừng khi bản sau không thể hơn bản tốt nhất đã kiểm.
    """
    best = None
    for entry in cands:
        if len(entry) == 4:
            n, i, kind, data = entry
        else:
            n, i, data = entry
            kind = "py"
        if best is not None and n <= best[1]["n"]:
            break
        placements = list(data) if kind == "pls" else to_placements(types, data)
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
    if best is None:
        return [], verify(inp, {"placements": []}, gap=SAFE_GAP), 0
    return best


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Xếp mảnh rập lên tấm vải")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--time", type=float, default=TIME_DEFAULT, help="ngân sách giây (tính từ lúc khởi động; mặc định 115 s)")
    ap.add_argument("--tile-share", type=float, default=0.0, help="phần thời gian cho lặp khối (0 = tắt)")
    ap.add_argument("--no-interleave", action="store_true", help="tắt lượt BLF xếp xen kẽ từng bộ (như v1)")
    ap.add_argument("--ml", choices=("on", "off"), default=ML_DEFAULT,
                    help="dùng mô hình dự đoán số bộ để chọn mục tiêu BLF")
    ap.add_argument("--ml-oof", action="store_true",
                    help="benchmark trung thực: dùng mô hình fold KHÔNG chứa file này (models/folds.json)")
    ap.add_argument("--portfolio", choices=("on", "off"), default=PORTFOLIO_DEFAULT,
                    help="chạy lần lượt nhiều cấu hình BLF (src/placer.py PORTFOLIO), giữ bố cục tốt nhất rồi GLS")
    ap.add_argument("--portfolio-size", type=int, default=len(PORTFOLIO), help="số cấu hình đầu danh mục được dùng")
    ap.add_argument("--portfolio-set", default=PORTFOLIO_SET_DEFAULT,
                    help='danh sách tên cấu hình (src/placer.py CONFIGS), vd "xao1,dai"; "=" đầu = đúng danh sách đó;'
                         ' "" = danh mục PORTFOLIO (--portfolio-size cấu hình đầu)')
    ap.add_argument("--gls-share", type=float, default=PORTFOLIO_GLS_SHARE,
                    help="phần thời gian luôn chừa cho GLS khi --portfolio on")
    ap.add_argument("--gls", choices=("on", "off"), default=GLS_DEFAULT,
                    help="pha GLS chừa giờ cố định (cả --portfolio on/off); off: cấu hình đầu chạy BLF tới hạn")
    ap.add_argument("--no-gls", action="store_true", help="như --gls off (giữ cho các lệnh cũ)")
    ap.add_argument("--bound-stop", choices=("on", "off"), default="on",
                    help="dừng mọi pha ngay khi n đạt cận trên ĐÃ CHỨNG MINH (src/bounds.py)")
    ap.add_argument("--no-m6", action="store_true", help="tắt nước đi M6 (đổi tập góc theo loại) của --retry moi/khampha/ai")
    ap.add_argument("--retry", choices=("cu", "moi", "khampha", "tanso", "ai"), default=RETRY_DEFAULT,
                    help="cách thử lại khi lượt BLF thất bại: cu (như cũ), moi (không lặp trạng thái), khampha (nước đi ngẫu nhiên, thu dữ liệu)")
    ap.add_argument("--trial-log", default="", help="ghi mỗi lượt tìm mục tiêu một dòng JSON vào file này (mặc định tắt)")
    # phương án mới (team chốt 11/12/2026); mặc định giữ hành vi cũ cho tới khi đo xong theo QUY_TRINH_DO.md
    ap.add_argument("--goc-mbr", choices=("tatca", "duoi5", "duoi8"), default=GOC_MBR_DEFAULT,
                    help="góc MBR: chỉ loại lệch trục ≤ 8° (duoi8, mặc định theo chuẩn xưởng may), < 5° (duoi5), hay mọi loại (tatca)")
    ap.add_argument("--thu-tu", choices=("area", "rect"), default="area",
                    help="ý 2: thứ tự gốc của loại mảnh: to trước (area) hay gần chữ nhật và to trước (rect)")
    ap.add_argument("--cap-khac-loai", action="store_true", help="ý 3: ghép thêm cặp khác loại (mảnh lồi + mảnh lõm)")
    ap.add_argument("--gls-mode", choices=("cu", "chonglap", "tat"), default="cu",
                    help="ý 5/6: GLS như cũ, GLS chống lặp (rồi trả giờ cho BLF), hoặc tắt GLS nhưng giữ cách dừng của các cấu hình")
    ap.add_argument("--gls-gan", type=float, default=GLS_GAN_DEFAULT,
                    help="phương án (a), dùng với --no-gls: chừa bấy nhiêu giây cuối cho GLS co dải best+1 khi suýt được "
                         "(0 = tắt; mặc định 25 = bản nộp)")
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
                    help="số tiến trình / tổng nhân cho mỗi đề: với --cpp tat là số tiến trình Python (1 = như cũ, 0 = theo số nhân); "
                         "với --cpp ghep là tổng số nhân dùng cho C++ + Python (không truyền hoặc 0 = dùng hết số nhân hiện có)")
    ap.add_argument("--cpp", choices=("ghep", "tat", "chi"), default=CPP_DEFAULT,
                    help="chế độ ghép solver C++ (solver_cpp/bin/nest): ghep = (N-1) luồng C++ + 1 tiến trình Python (mặc định); "
                         "tat = thuần Python; chi = chỉ C++ (lỗi tự lùi về Python)")
    ap.add_argument("--py-min-ub", type=int, default=PY_MIN_UB_DEFAULT,
                    help="ngưỡng n_ub tối thiểu để chạy thêm Python trong chế độ --cpp ghep "
                         "(n_ub < ngưỡng và ≥ 2 nhân sẽ dồn hết sang C++; 0 = luôn chạy Python)")
    ap.add_argument("--pa-moi", action="store_true", help="bật cả ý 2, 3, 4 (= --goc-mbr duoi5 --thu-tu rect --cap-khac-loai)")
    # Mở rộng 1 (MR1 — nhiều tấm vải): chỉ kích hoạt khi file input có khóa "sheets"; đề 1 tấm gốc giữ nguyên 100%
    ap.add_argument("--split-sets", choices=("auto", "on", "off"), default="auto",
                    help="MR1: cho phép tách bộ qua nhiều tấm (auto = đọc từ JSON, mặc định on)")
    ap.add_argument("--target-sets", type=int, default=None,
                    help="MR1 (Q3): chế độ đơn hàng D bộ, ưu tiên tổng diện tích tấm nhỏ nhất")
    ap.add_argument("--mr1-gap", type=float, default=1.0005,
                    help="MR1: biên an toàn khe cắt khi kiểm định đa tấm (mặc định 1,0005 mm)")
    ap.add_argument("--no-step-d", action="store_true",
                    help="MR1: tắt Bước D (xếp lại toàn cục đa tấm), chỉ chạy Bước A + Bước B")
    ap.add_argument("--verbose", action="store_true")
    raw_argv = sys.argv[1:] if argv is None else list(argv)
    luong_dat_tay = any(tok == "--luong" or tok.startswith("--luong=") for tok in raw_argv)
    a = ap.parse_args(argv)
    if a.pa_moi:
        a.goc_mbr, a.thu_tu, a.cap_khac_loai = "duoi5", "rect", True
    luong = 1
    if a.luong != 1:
        if a.cpp == "tat":
            from src.song_song import so_luong
            luong = so_luong(a.luong)
        else:
            from src.song_song import so_nhan
            nhan = so_nhan()
            luong = max(1, nhan if a.luong <= 0 else min(a.luong, nhan))
    t_main = START if argv is None else time.monotonic()
    log = (lambda m: print(m, file=sys.stderr)) if a.verbose else None
    import json as _json
    with open(a.input, encoding="utf-8") as _f:
        _raw_inp = _json.load(_f)
    if isinstance(_raw_inp, dict) and "sheets" in _raw_inp:
        from src.ext.multi_sheet import solve_multi
        from src.song_song import so_nhan

        split_opt = None if a.split_sets == "auto" else (a.split_sets == "on")
        mr1_backend = "py" if a.cpp == "tat" else ("cpp" if a.cpp == "chi" else "auto")
        mr1_threads = luong if luong_dat_tay else max(1, min(4, so_nhan()))
        rem_time = max(0.5, a.time - (time.monotonic() - t_main))
        placements, rep, _ = solve_multi(
            _raw_inp,
            time_budget=rem_time,
            split_sets=split_opt,
            target_sets=a.target_sets,
            backend=mr1_backend,
            goc_mbr=a.goc_mbr,
            threads=mr1_threads,
            gap=a.mr1_gap,
            use_step_d=not a.no_step_d,
            log=log,
        )
        write_output(a.output, placements)
        print(
            f"n={rep['n']} bộ_tách={rep['split_count']} "
            f"tấm_dùng={rep['num_sheets_used']}/{rep['num_sheets_total']} "
            f"WA={rep['WA']:.4f} tỉ lệ dùng vải={rep['utilization']:.4f} "
            f"thời gian={time.monotonic() - t_main:.1f}s"
        )
        return 0
    inp, L, W, types = read_problem(a.input)
    # Chỉ biên dịch Numba ngay từ đầu khi chạy thuần Python (--cpp tat); ở chế độ C++ thì đẩy vào nhánh Python
    # để tiến trình C++ khởi chạy sớm hơn ~0,5 s (và không tốn công warmup trên 86,4 % đề chạy thuần C++).
    t_warm = warmup() if a.cpp == "tat" else 0.0
    if log:
        log(f"khởi động: nạp + biên dịch {time.monotonic() - t_main:.1f}s (biên dịch {t_warm:.1f}s), {luong} tiến trình")
    # Chừa biên an toàn tỷ lệ theo ngân sách (1,5..3,5 s): ở --time 115 s chạy nội bộ 111,5 s (tổng ~112 s < 120 s).
    reserve_s = min(3.5, max(1.5, 0.03 * a.time))
    deadline = Deadline(max(0.5, a.time - reserve_s), start=t_main)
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
    try:
        placements, rep = solve(inp, L, W, types, deadline, log=log, tile_share=a.tile_share,
                                interleave=not a.no_interleave, predict=predict, portfolio=portfolio,
                                gls_share=a.gls_share, proven_ub=proven_ub, use_gls=a.gls == "on" and not a.no_gls,
                                retry=a.retry, trial_log=trial_log, order_base=a.thu_tu,
                                cross_pairs=a.cap_khac_loai, gls_mode=a.gls_mode, gls_gan=a.gls_gan,
                                gls_gan_du=a.gls_gan_du, gls_gan_nguon=a.gls_gan_nguon, m6=not a.no_m6, policy=policy,
                                gls_sua_co=a.gls_sua_co, gls_chuyen=a.gls_chuyen, luong=luong,
                                cpp=a.cpp, goc_mbr=a.goc_mbr, input_path=a.input, luong_dat_tay=luong_dat_tay,
                                py_min_ub=a.py_min_ub)
    finally:
        if fh is not None:
            fh.close()
    write_output(a.output, placements)
    print(f"n={rep['n']} WA={rep['WA']:.4f} tỉ lệ dùng vải={rep['utilization']:.4f} "
          f"thời gian={time.monotonic() - t_main:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
