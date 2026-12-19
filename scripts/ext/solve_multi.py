"""Chạy đơn lẻ hoặc benchmark hàng loạt MR1 (nhiều tấm vải) với kiểm chứng 1,0005 mm.

Hỗ trợ 2 chế độ:
1. Giải 1 đề:
   uv run python scripts/ext/solve_multi.py input_mr1.json output_mr1.json --time 30 --backend auto
2. Benchmark 3 kịch bản (S1, S2, S3) so sánh:
   - Không tách (Bước A)
   - Tách cơ bản (Bước A + Bước B mặc định: area + most_free)
   - Tách cải tiến (Bước A + Bước B đa chiến lược + Bước D toàn cục)
   Xuất CSV chi tiết MR1 và CSV chuẩn cùng cột với benchmark.py (dùng lại được cho scripts/plot_compare.py).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from scripts.ext.make_multi import load_file_list, make_multi_problem  # noqa: E402
from src.ext.multi_bounds import multi_upper_bounds  # noqa: E402
from src.ext.multi_sheet import solve_multi  # noqa: E402
from src.ext.multi_verifier import SAFE_GAP_MR1, load_multi_problem, verify_multi  # noqa: E402
from src.io_json import write_output  # noqa: E402


BENCH_COLS = ["file", "n_ub", "time_s", "n", "valid", "utilization", "WA", "error"]
MR1_COLS = [
    "scenario",
    "file",
    "ub_nosplit",
    "ub_split",
    "n_nosplit",
    "n_step_a_imp",
    "n_split_b",
    "n_split_imp",
    "delta_b",
    "delta_imp",
    "delta_over_a_imp",
    "gain_imp_vs_b",
    "split_sets_b",
    "split_sets_imp",
    "sheets_used_nosplit",
    "sheets_used_imp",
    "sheets_total",
    "used_area_nosplit",
    "used_area_imp",
    "total_area",
    "util_nosplit",
    "util_split_b",
    "util_split_imp",
    "wa_nosplit",
    "wa_split_imp",
    "ratio_ub_nosplit",
    "ratio_ub_imp",
    "step_d_used",
    "benders_used",
    "valid_nosplit",
    "valid_b",
    "valid_imp",
    "min_gap_imp",
    "time_nosplit_s",
    "time_b_s",
    "time_imp_s",
]


def _eval_one_task(task: dict[str, Any]) -> dict[str, Any]:
    """Chạy so sánh 3 chế độ (không tách / Bước B cơ bản / Bước B+D cải tiến) trên cùng 1 đề & kịch bản."""
    stem = task["stem"]
    scenario = task["scenario"]
    data_dir = task["data_dir"]
    seed = task["seed"]
    budget_s = task["time_s"]
    backend = task["backend"]
    goc_mbr = task["goc_mbr"]
    threads = task["threads"]
    gap = task["gap"]
    save_layout_dir = task.get("save_layout_dir", "")

    src = os.path.join(data_dir, f"{stem}.json")
    with open(src, encoding="utf-8") as f:
        base = json.load(f)

    prob = make_multi_problem(base, scenario, stem, seed=seed, split_sets=True)
    sheets, _, _, types_dict = load_multi_problem(prob)
    types = list(types_dict.values())
    bounds = multi_upper_bounds(sheets, types)

    # 1. Không tách (Bước A)
    t0 = time.monotonic()
    pls_no, rep_no, _ = solve_multi(
        prob,
        time_budget=budget_s,
        split_sets=False,
        backend=backend,
        goc_mbr=goc_mbr,
        threads=threads,
        gap=gap,
        step_b_mode="basic",
        use_step_d=False,
    )
    t_no = time.monotonic() - t0

    # 2. Tách cơ bản (Bước A + Bước B cơ bản theo giả mã 2.4)
    t1 = time.monotonic()
    pls_b, rep_b, _ = solve_multi(
        prob,
        time_budget=budget_s,
        split_sets=True,
        backend=backend,
        goc_mbr=goc_mbr,
        threads=threads,
        gap=gap,
        step_b_mode="basic",
        use_step_d=False,
    )
    t_b = time.monotonic() - t1

    # 3. Tách cải tiến (Bước A + Bước B đa chiến lược + Bước D toàn cục)
    t2 = time.monotonic()
    pls_imp, rep_imp, meta_imp = solve_multi(
        prob,
        time_budget=budget_s,
        split_sets=True,
        backend=backend,
        goc_mbr=goc_mbr,
        threads=threads,
        gap=gap,
        step_b_mode="improved",
        use_step_d=True,
    )
    t_imp = time.monotonic() - t2

    # Xác minh độc lập cuối cùng ở biên gap (1.0005 mm)
    v_no = verify_multi(prob, {"placements": pls_no}, gap=gap, split_sets=False)
    v_b = verify_multi(prob, {"placements": pls_b}, gap=gap, split_sets=True)
    v_imp = verify_multi(prob, {"placements": pls_imp}, gap=gap, split_sets=True)

    if save_layout_dir:
        os.makedirs(save_layout_dir, exist_ok=True)
        with open(os.path.join(save_layout_dir, f"{stem}_{scenario}_in.json"), "w", encoding="utf-8") as f:
            json.dump(prob, f)
        write_output(os.path.join(save_layout_dir, f"{stem}_{scenario}_nosplit.json"), pls_no)
        write_output(os.path.join(save_layout_dir, f"{stem}_{scenario}_imp.json"), pls_imp)

    return {
        "scenario": scenario,
        "file": stem,
        "ub_nosplit": bounds.ub_nosplit,
        "ub_split": bounds.ub_split,
        "n_nosplit": v_no["n"],
        "n_step_a_imp": int(meta_imp.get("n_step_a", 0)),
        "n_split_b": v_b["n"],
        "n_split_imp": v_imp["n"],
        "delta_b": v_b["n"] - v_no["n"],
        "delta_imp": v_imp["n"] - v_no["n"],
        "delta_over_a_imp": v_imp["n"] - int(meta_imp.get("n_step_a", 0)),
        "gain_imp_vs_b": v_imp["n"] - v_b["n"],
        "split_sets_b": v_b["split_count"],
        "split_sets_imp": v_imp["split_count"],
        "sheets_used_nosplit": v_no["num_sheets_used"],
        "sheets_used_imp": v_imp["num_sheets_used"],
        "sheets_total": v_imp["num_sheets_total"],
        "used_area_nosplit": round(v_no["used_sheet_area"], 2),
        "used_area_imp": round(v_imp["used_sheet_area"], 2),
        "total_area": round(v_imp["total_sheet_area"], 2),
        "util_nosplit": round(v_no["utilization"], 6),
        "util_split_b": round(v_b["utilization"], 6),
        "util_split_imp": round(v_imp["utilization"], 6),
        "wa_nosplit": round(v_no["WA"], 2),
        "wa_split_imp": round(v_imp["WA"], 2),
        "ratio_ub_nosplit": round(v_no["n"] / bounds.ub_nosplit, 6) if bounds.ub_nosplit > 0 else 1.0,
        "ratio_ub_imp": round(v_imp["n"] / bounds.ub_split, 6) if bounds.ub_split > 0 else 1.0,
        "step_d_used": int(bool(meta_imp.get("step_d_used", False))),
        "benders_used": int(bool(meta_imp.get("benders_used", False))),
        "valid_nosplit": int(bool(v_no["valid"])),
        "valid_b": int(bool(v_b["valid"])),
        "valid_imp": int(bool(v_imp["valid"])),
        "min_gap_imp": round(v_imp["min_gap"], 6) if v_imp["min_gap"] is not None else "",
        "time_nosplit_s": round(t_no, 3),
        "time_b_s": round(t_b, 3),
        "time_imp_s": round(t_imp, 3),
        "_err_no": "" if v_no["valid"] else (v_no["errors"][0]["message"] if v_no["errors"] else "invalid"),
        "_err_b": "" if v_b["valid"] else (v_b["errors"][0]["message"] if v_b["errors"] else "invalid"),
        "_err_imp": "" if v_imp["valid"] else (v_imp["errors"][0]["message"] if v_imp["errors"] else "invalid"),
    }


def _write_standard_csv(path: str, rows: list[dict[str, Any]], variant: str) -> None:
    """Xuất CSV cùng định dạng với scripts/benchmark.py để tái sử dụng scripts/plot_compare.py."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=BENCH_COLS)
        w.writeheader()
        for r in rows:
            tag = f"{r['file']}_{r['scenario']}"
            if variant == "nosplit":
                w.writerow({
                    "file": tag,
                    "n_ub": r["ub_nosplit"],
                    "time_s": r["time_nosplit_s"],
                    "n": r["n_nosplit"],
                    "valid": r["valid_nosplit"],
                    "utilization": r["util_nosplit"],
                    "WA": r["wa_nosplit"],
                    "error": r["_err_no"],
                })
            elif variant == "step_b":
                w.writerow({
                    "file": tag,
                    "n_ub": r["ub_split"],
                    "time_s": r["time_b_s"],
                    "n": r["n_split_b"],
                    "valid": r["valid_b"],
                    "utilization": r["util_split_b"],
                    "WA": round(r["total_area"] - r["n_split_b"] * (r["util_split_b"] * r["total_area"] / max(1, r["n_split_b"])), 2)
                    if r["n_split_b"] > 0 else r["total_area"],
                    "error": r["_err_b"],
                })
            else:
                w.writerow({
                    "file": tag,
                    "n_ub": r["ub_split"],
                    "time_s": r["time_imp_s"],
                    "n": r["n_split_imp"],
                    "valid": r["valid_imp"],
                    "utilization": r["util_split_imp"],
                    "WA": r["wa_split_imp"],
                    "error": r["_err_imp"],
                })


def run_benchmark(a: argparse.Namespace) -> int:
    """Chạy benchmark hàng loạt cho MR1 trên các kịch bản S1/S2/S3."""
    if a.split == "eval20":
        stems = load_file_list(os.path.join(ROOT, "results", "eval_files.txt"), limit=a.limit or 20)
    else:
        stems = load_file_list(os.path.join(ROOT, "results", "val100_files.txt"), limit=a.limit or 50)

    scenarios = [s.strip() for s in a.scenarios.split(",") if s.strip()]
    save_stems = set(stems[:2]) if a.save_layouts else set()

    tasks = [
        {
            "stem": stem,
            "scenario": sc,
            "data_dir": a.data_dir,
            "seed": a.seed,
            "time_s": a.time,
            "backend": a.backend,
            "goc_mbr": a.goc_mbr,
            "threads": a.threads,
            "gap": a.gap,
            "save_layout_dir": os.path.join(a.save_layouts, sc) if stem in save_stems else "",
        }
        for sc in scenarios
        for stem in stems
    ]

    t_all = time.monotonic()
    rows: list[dict[str, Any]] = []
    if a.jobs <= 1:
        for idx, t in enumerate(tasks, 1):
            r = _eval_one_task(t)
            rows.append(r)
            if idx % 10 == 0 or idx == len(tasks):
                print(
                    f"[{idx}/{len(tasks)}] {r['scenario']} {r['file']}: "
                    f"no={r['n_nosplit']} b={r['n_split_b']} imp={r['n_split_imp']} "
                    f"(Δ=+{r['delta_imp']}, valid={r['valid_imp']})",
                    flush=True,
                )
    else:
        with ProcessPoolExecutor(max_workers=a.jobs) as ex:
            futs = {ex.submit(_eval_one_task, t): t for t in tasks}
            done = 0
            for fut in as_completed(futs):
                r = fut.result()
                rows.append(r)
                done += 1
                if done % 10 == 0 or done == len(tasks):
                    print(
                        f"[{done}/{len(tasks)}] {r['scenario']} {r['file']}: "
                        f"no={r['n_nosplit']} b={r['n_split_b']} imp={r['n_split_imp']} "
                        f"(Δ=+{r['delta_imp']}, valid={r['valid_imp']})",
                        flush=True,
                    )

    # Sắp xếp ổn định theo (scenario, file)
    sc_rank = {s: i for i, s in enumerate(scenarios)}
    rows.sort(key=lambda r: (sc_rank.get(r["scenario"], 99), r["file"]))

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=MR1_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    stem_out = os.path.splitext(a.out)[0]
    _write_standard_csv(f"{stem_out}_nosplit.csv", rows, "nosplit")
    _write_standard_csv(f"{stem_out}_stepb.csv", rows, "step_b")
    _write_standard_csv(f"{stem_out}_imp.csv", rows, "imp")

    print(f"\n=== TỔNG KẾT MR1 ({len(rows)} ca, {time.monotonic() - t_all:.1f}s) ===")
    for sc in scenarios:
        sub = [r for r in rows if r["scenario"] == sc]
        if not sub:
            continue
        k = len(sub)
        s_no = sum(r["n_nosplit"] for r in sub)
        s_b = sum(r["n_split_b"] for r in sub)
        s_imp = sum(r["n_split_imp"] for r in sub)
        s_ub_no = sum(r["ub_nosplit"] for r in sub)
        s_ub_sp = sum(r["ub_split"] for r in sub)
        v_ok = sum(1 for r in sub if r["valid_nosplit"] and r["valid_b"] and r["valid_imp"])
        d_used = sum(r["step_d_used"] for r in sub)
        sp_avg = sum(r["split_sets_imp"] for r in sub) / k
        u_no = sum(r["util_nosplit"] for r in sub) / k * 100.0
        u_imp = sum(r["util_split_imp"] for r in sub) / k * 100.0
        print(
            f"  {sc} ({k} đề): không_tách={s_no} ({s_no/k:.2f}, {u_no:.2f}%) | "
            f"BướcB={s_b} (Δ=+{s_b-s_no}, +{(s_b-s_no)/k:.2f}/đề) | "
            f"CảiTiến={s_imp} (Δ=+{s_imp-s_no}, +{(s_imp-s_no)/k:.2f}/đề, {u_imp:.2f}%, "
            f"n/UB={s_imp/max(1,s_ub_sp)*100:.1f}%, StepD_win={d_used}, tách_TB={sp_avg:.2f}) | "
            f"valid={v_ok}/{k}"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Chạy đơn lẻ hoặc benchmark hàng loạt MR1")
    ap.add_argument("input", nargs="?", default="", help="file đề MR1 (bỏ trống nếu dùng --bench)")
    ap.add_argument("output", nargs="?", default="", help="file JSON đầu ra khi giải đơn lẻ")
    ap.add_argument("--bench", action="store_true", help="chạy benchmark hàng loạt S1/S2/S3")
    ap.add_argument("--split", choices=("eval20", "val50"), default="val50")
    ap.add_argument("--limit", type=int, default=0, help="giới hạn số đề (0 = toàn bộ split)")
    ap.add_argument("--scenarios", default="S1,S2,S3")
    ap.add_argument("--data-dir", default=os.path.join(os.path.dirname(ROOT), "ITHackathon", "train"))
    ap.add_argument("--seed", type=int, default=20261217)
    ap.add_argument("--time", type=float, default=6.0, help="ngân sách giây cho mỗi đề MR1")
    ap.add_argument("--backend", choices=("auto", "cpp", "py"), default="auto")
    ap.add_argument("--goc-mbr", choices=("duoi8", "duoi5", "tatca"), default="duoi8")
    ap.add_argument("--threads", type=int, default=2, help="số luồng C++ cho mỗi tiến trình")
    ap.add_argument("--jobs", type=int, default=2, help="số tiến trình chạy song song khi --bench")
    ap.add_argument("--gap", type=float, default=SAFE_GAP_MR1)
    ap.add_argument("--split-sets", choices=("auto", "on", "off"), default="auto")
    ap.add_argument("--target-sets", type=int, default=None)
    ap.add_argument("--step-b-mode", choices=("basic", "improved"), default="improved")
    ap.add_argument("--no-step-d", action="store_true")
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "mr1_val50.csv"))
    ap.add_argument("--save-layouts", default="", help="thư mục lưu mẫu đầu ra JSON để vẽ sơ đồ")
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args(argv)

    if a.bench:
        return run_benchmark(a)

    if not a.input or not a.output:
        ap.error("Cần truyền <input> <output> hoặc bật --bench")

    with open(a.input, encoding="utf-8") as f:
        inp = json.load(f)
    split_opt = None if a.split_sets == "auto" else (a.split_sets == "on")
    log = (lambda m: print(m, file=sys.stderr)) if a.verbose else None
    t0 = time.monotonic()
    pls, rep, meta = solve_multi(
        inp,
        time_budget=a.time,
        split_sets=split_opt,
        target_sets=a.target_sets,
        backend=a.backend,
        goc_mbr=a.goc_mbr,
        threads=a.threads,
        gap=a.gap,
        step_b_mode=a.step_b_mode,
        use_step_d=not a.no_step_d,
        log=log,
    )
    write_output(a.output, pls)
    print(
        f"valid={rep['valid']} n={rep['n']} bộ_tách={rep['split_count']} "
        f"tấm_dùng={rep['num_sheets_used']}/{rep['num_sheets_total']} "
        f"util={rep['utilization']*100:.2f}% WA={rep['WA']:.1f} "
        f"min_gap={rep['min_gap']} time={time.monotonic() - t0:.2f}s"
    )
    return 0 if rep["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
