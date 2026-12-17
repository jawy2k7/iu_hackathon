"""Chạy giải MR1 đơn lẻ hoặc benchmark hàng loạt (Bước 0 + 3 kịch bản S1/S2/S3 trên 50 đề).

Xuất CSV chuẩn cột của benchmark.py (file,n_ub,time_s,n,valid,utilization,WA,error)
cùng bảng tổng hợp MR1 chi tiết (n_nosplit, n_split, delta, split_sets, ub_split, min_gap).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
MR1_ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
if MR1_ROOT not in sys.path:
    sys.path.insert(0, MR1_ROOT)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from make_multi import build_multi_problem  # noqa: E402
from src.ext.multi_sheet import GAP_DEFAULT, solve_multi_sheet  # noqa: E402


def _find_train_dir(user_dir: str | None) -> str:
    if user_dir and os.path.isdir(user_dir):
        return user_dir
    cands = [
        os.path.join("dataset", "train"),
        os.path.join(MR1_ROOT, "..", "dataset", "train"),
        r"C:\ITHackathon2026\own_verse_hackathon\dataset\train",
        r"C:\ITHackathon2026\ITHackathon\train",
    ]
    for c in cands:
        if os.path.isfile(os.path.join(c, "set_000000.json")):
            return os.path.abspath(c)
    raise FileNotFoundError("Không tìm thấy thư mục train chứa set_000000.json")


def _load_split_files(split_name: str, count: int, splits_json: str) -> list[str]:
    with open(splits_json, "r", encoding="utf-8") as f:
        sp = json.load(f)
    if split_name == "eval20":
        return list(sp["dev30"])[:count]
    if split_name == "val50":
        return list(sp["holdout100"])[:count]
    raise ValueError(f"Unknown split_name={split_name}")


def _write_bench_csv(path: str, rows: list[dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    cols = ["file", "n_ub", "time_s", "n", "valid", "utilization", "WA", "error"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r[c] for c in cols})


def _write_mr1_csv(path: str, rows: list[dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    cols = [
        "file", "scenario", "sheets", "ub_nosplit", "ub_split",
        "n_nosplit", "n_split", "delta", "split_sets_count",
        "util_nosplit", "util_split", "ratio_ub_split",
        "valid_nosplit", "valid_split", "min_gap", "time_s",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r[c] for c in cols})


def run_batch(
    files: list[str],
    train_dir: str,
    scenarios: list[str],
    out_dir: str,
    tag: str,
    time_s1: float,
    time_s2: float,
    time_s3: float,
    threads: int,
    seed: int,
    backend: str,
    gap_safe: float = GAP_DEFAULT,
    enable_step_d: bool = True,
    save_sample_dir: str | None = None,
) -> dict[str, Any]:
    """Chạy benchmark hàng loạt cho các kịch bản và tái dùng nghiệm 6000x1500 giữa S1 và S2 để tiết kiệm giờ."""
    os.makedirs(out_dir, exist_ok=True)
    if save_sample_dir:
        os.makedirs(save_sample_dir, exist_ok=True)

    full_sheet_cache: dict[str, list[dict[str, Any]]] = {}
    summary: dict[str, Any] = {"tag": tag, "num_files": len(files), "scenarios": {}}

    # Giữ lại kết quả kịch bản cũ trong summary nếu chỉ chạy lại một tập con kịch bản
    summary_path = os.path.join(out_dir, f"mr1_{tag}_summary.json")
    if os.path.isfile(summary_path):
        try:
            with open(summary_path, "r", encoding="utf-8") as f:
                prev = json.load(f)
            if prev.get("num_files") == len(files):
                summary["scenarios"].update(prev.get("scenarios", {}))
        except Exception:
            pass

    time_map = {"S1": time_s1, "S2": time_s2, "S3": time_s3}

    for sc in scenarios:
        mr1_rows: list[dict[str, Any]] = []
        csv_nosplit: list[dict[str, Any]] = []
        csv_split: list[dict[str, Any]] = []
        best_sample_delta = -1
        best_sample_bundle: tuple[str, dict[str, Any], dict[str, Any], dict[str, Any]] | None = None

        print(f"\n=== MR1 [{tag}] | Kịch bản {sc} | {len(files)} file | time={time_map[sc]}s | backend={backend} ===", flush=True)
        for idx, fn in enumerate(files, 1):
            with open(os.path.join(train_dir, fn), "r", encoding="utf-8") as f:
                base_inp = json.load(f)
            prob = build_multi_problem(base_inp, sc, fn, split_sets=True, seed=seed)

            # Nếu S1 đã giải 6000x1500 thì tái dùng đúng bố cục tấm S1 cho S2 để cùng mốc Bước A & tiết kiệm giờ
            pre_a = None
            if sc == "S1" and fn in full_sheet_cache:
                pre_a = {s["id"]: full_sheet_cache[fn] for s in prob["sheets"]}
            elif sc == "S2" and fn in full_sheet_cache:
                pre_a = {"S1": full_sheet_cache[fn]}

            t_lim = time_map[sc]
            res = solve_multi_sheet(
                prob, time_limit=t_lim, threads=threads, seed=seed,
                backend=backend, gap_safe=gap_safe, precomputed_step_a=pre_a,
                enable_step_d=enable_step_d,
            )
            if sc == "S1" and fn not in full_sheet_cache:
                full_sheet_cache[fn] = res["step_a_by_sheet"]["S1"]

            v_no = res["nosplit_verify"]
            v_sp = res["verify"]
            ub = res["ub"]
            n_no = res["n_nosplit"]
            n_sp = res["n_split"]
            delta = res["delta"]
            mg = v_sp["min_gap"]
            err_sp = "" if v_sp["valid"] else "; ".join(e["message"] for e in v_sp["errors"][:2])
            err_no = "" if v_no["valid"] else "; ".join(e["message"] for e in v_no["errors"][:2])

            dims_str = ";".join(f"{s['L']:.0f}x{s['W']:.0f}" for s in prob["sheets"])
            mr1_rows.append({
                "file": fn,
                "scenario": sc,
                "sheets": dims_str,
                "ub_nosplit": ub["ub_nosplit"],
                "ub_split": ub["ub_split"],
                "n_nosplit": n_no,
                "n_split": n_sp,
                "delta": delta,
                "split_sets_count": v_sp["split_sets_count"],
                "util_nosplit": round(v_no["utilization"], 6),
                "util_split": round(v_sp["utilization"], 6),
                "ratio_ub_split": round(n_sp / max(1, ub["ub_split"]), 4),
                "valid_nosplit": v_no["valid"],
                "valid_split": v_sp["valid"],
                "min_gap": round(mg, 6) if mg is not None else "",
                "time_s": round(res["time_s"], 3),
            })
            csv_nosplit.append({
                "file": fn, "n_ub": ub["ub_nosplit"], "time_s": round(res["time_s"], 3),
                "n": n_no, "valid": v_no["valid"], "utilization": round(v_no["utilization"], 6),
                "WA": round(v_no["WA"], 2), "error": err_no,
            })
            csv_split.append({
                "file": fn, "n_ub": ub["ub_split"], "time_s": round(res["time_s"], 3),
                "n": n_sp, "valid": v_sp["valid"], "utilization": round(v_sp["utilization"], 6),
                "WA": round(v_sp["WA"], 2), "error": err_sp,
            })

            # Lưu lại ca đại diện có delta đẹp nhất (ưu tiên có cả bộ trọn & bộ tách cho S2, hoặc delta cao cho S3)
            score_sample = delta * 10 + (2 if v_sp["split_sets_count"] > 0 else 0) + (1 if n_no > 0 else 0)
            if save_sample_dir and v_sp["valid"] and score_sample > best_sample_delta:
                best_sample_delta = score_sample
                best_sample_bundle = (fn, prob, res["output"], {
                    "n_nosplit": n_no, "n_split": n_sp, "delta": delta,
                    "ub_split": ub["ub_split"], "verify": v_sp,
                })

            if idx <= 5 or idx % 10 == 0 or idx == len(files) or not v_sp["valid"]:
                print(
                    f"  [{idx:2d}/{len(files)}] {fn:16s} | no={n_no:2d} -> sp={n_sp:2d} (Δ=+{delta:2d}, "
                    f"tách={v_sp['split_sets_count']:2d}) / UB={ub['ub_split']:2d} | "
                    f"util={v_no['utilization']*100:5.1f}%->{v_sp['utilization']*100:5.1f}% | "
                    f"ok={v_sp['valid']} ({res['time_s']:.2f}s)",
                    flush=True,
                )

        sc_low = sc.lower()
        _write_mr1_csv(os.path.join(out_dir, f"mr1_{tag}_{sc_low}_detail.csv"), mr1_rows)
        _write_bench_csv(os.path.join(out_dir, f"mr1_{tag}_{sc_low}_nosplit.csv"), csv_nosplit)
        _write_bench_csv(os.path.join(out_dir, f"mr1_{tag}_{sc_low}_split.csv"), csv_split)

        if save_sample_dir and best_sample_bundle is not None:
            s_fn, s_prob, s_out, s_meta = best_sample_bundle
            with open(os.path.join(save_sample_dir, f"sample_{sc_low}_in.json"), "w", encoding="utf-8") as f:
                json.dump(s_prob, f)
            with open(os.path.join(save_sample_dir, f"sample_{sc_low}_out.json"), "w", encoding="utf-8") as f:
                json.dump(s_out, f)
            with open(os.path.join(save_sample_dir, f"sample_{sc_low}_meta.json"), "w", encoding="utf-8") as f:
                json.dump({"file": s_fn, **s_meta}, f, indent=2)

        nf = len(mr1_rows)
        sum_no = sum(r["n_nosplit"] for r in mr1_rows)
        sum_sp = sum(r["n_split"] for r in mr1_rows)
        sum_delta = sum(r["delta"] for r in mr1_rows)
        sum_ub_no = sum(r["ub_nosplit"] for r in mr1_rows)
        sum_ub_sp = sum(r["ub_split"] for r in mr1_rows)
        improved = sum(1 for r in mr1_rows if r["delta"] > 0)
        valid_all = sum(1 for r in mr1_rows if r["valid_nosplit"] and r["valid_split"])
        mean_u_no = sum(r["util_nosplit"] for r in mr1_rows) / max(1, nf)
        mean_u_sp = sum(r["util_split"] for r in mr1_rows) / max(1, nf)
        mean_split_cnt = sum(r["split_sets_count"] for r in mr1_rows) / max(1, nf)
        mean_t = sum(r["time_s"] for r in mr1_rows) / max(1, nf)
        sc_sum = {
            "files": nf,
            "valid_both": valid_all,
            "sum_n_nosplit": sum_no,
            "sum_n_split": sum_sp,
            "sum_delta": sum_delta,
            "mean_delta": round(sum_delta / max(1, nf), 3),
            "improved_files": improved,
            "sum_ub_nosplit": sum_ub_no,
            "sum_ub_split": sum_ub_sp,
            "pct_ub_split": round(100.0 * sum_sp / max(1, sum_ub_sp), 2),
            "mean_util_nosplit_pct": round(100.0 * mean_u_no, 2),
            "mean_util_split_pct": round(100.0 * mean_u_sp, 2),
            "delta_util_pp": round(100.0 * (mean_u_sp - mean_u_no), 2),
            "mean_split_sets": round(mean_split_cnt, 2),
            "mean_time_s": round(mean_t, 2),
        }
        summary["scenarios"][sc] = sc_sum
        print(
            f"--> TỔNG {sc}: valid={valid_all}/{nf} | n: {sum_no} -> {sum_sp} (Δ=+{sum_delta}, TB +{sc_sum['mean_delta']}/đề, "
            f"thắng {improved}/{nf}) | UB_split={sum_ub_sp} ({sc_sum['pct_ub_split']}%) | "
            f"util: {sc_sum['mean_util_nosplit_pct']}% -> {sc_sum['mean_util_split_pct']}% (+{sc_sum['delta_util_pp']} pp)",
            flush=True,
        )

    with open(os.path.join(out_dir, f"mr1_{tag}_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="MR1 multi-sheet solver & benchmark runner.")
    ap.add_argument("--mode", choices=["single", "step0", "bench"], required=True)
    ap.add_argument("--input", help="File đề MR1 (mode=single)")
    ap.add_argument("--output", help="File output JSON (mode=single)")
    ap.add_argument("--train-dir", default=None)
    ap.add_argument("--splits", default=os.path.join(HERE, "benchmark_splits.json"))
    ap.add_argument("--out-dir", default=os.path.join(MR1_ROOT, "results"))
    ap.add_argument("--scenarios", nargs="+", choices=["S1", "S2", "S3"], default=["S1", "S2", "S3"])
    ap.add_argument("--count", type=int, default=0, help="Ghi đè số lượng file (0 = mặc định 20/50)")
    ap.add_argument("--time-s1", type=float, default=6.0)
    ap.add_argument("--time-s2", type=float, default=9.0)
    ap.add_argument("--time-s3", type=float, default=7.0)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--backend", choices=["auto", "gate3", "nest", "python"], default="auto")
    ap.add_argument("--gap", type=float, default=GAP_DEFAULT, help="Ngưỡng kiểm định khe hở mm (mặc định 1.0 đồng bộ với nest)")
    ap.add_argument("--no-step-d", action="store_true", help="Tắt Bước D xếp toàn cục (dùng đo A/B)")
    ap.add_argument("--tag", default="", help="Nhãn tiền tố file báo cáo (mặc định step0 / val50)")
    args = ap.parse_args()
    use_d = not args.no_step_d

    if args.mode == "single":
        if not args.input or not args.output:
            ap.error("mode=single cần --input và --output")
        with open(args.input, "r", encoding="utf-8") as f:
            inp = json.load(f)
        res = solve_multi_sheet(
            inp, time_limit=args.time_s1, threads=args.threads, seed=args.seed,
            backend=args.backend, gap_safe=args.gap, enable_step_d=use_d,
        )
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(res["output"], f)
        v = res["verify"]
        print(
            f"Valid={v['valid']} | n_nosplit={res['n_nosplit']} -> n_split={res['n_split']} (Δ=+{res['delta']}, "
            f"split_sets={v['split_sets_count']}, step_d={res.get('step_d_used', False)}) | util={v['utilization']*100:.2f}% | "
            f"min_gap={v['min_gap']} | time={res['time_s']:.2f}s"
        )
        sys.exit(0 if v["valid"] else 1)

    train_dir = _find_train_dir(args.train_dir)
    if args.mode == "step0":
        n_files = args.count if args.count > 0 else 20
        files = _load_split_files("eval20", n_files, args.splits)
        run_batch(
            files, train_dir, ["S1"], args.out_dir, args.tag or "step0",
            time_s1=args.time_s1, time_s2=args.time_s2, time_s3=args.time_s3,
            threads=args.threads, seed=args.seed, backend=args.backend, gap_safe=args.gap,
            enable_step_d=use_d,
        )
    else:
        n_files = args.count if args.count > 0 else 50
        files = _load_split_files("val50", n_files, args.splits)
        tag = args.tag or "val50"
        run_batch(
            files, train_dir, args.scenarios, args.out_dir, tag,
            time_s1=args.time_s1, time_s2=args.time_s2, time_s3=args.time_s3,
            threads=args.threads, seed=args.seed, backend=args.backend, gap_safe=args.gap,
            enable_step_d=use_d,
            save_sample_dir=os.path.join(args.out_dir, f"samples_{tag}" if args.tag else "samples"),
        )


if __name__ == "__main__":
    main()
