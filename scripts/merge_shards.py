import argparse
import glob
import json
import sys


def percentile(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return s[idx]


def main():
    ap = argparse.ArgumentParser(description="Merge sharded Gate 3 JSON reports.")
    ap.add_argument("inputs", nargs="+", help="Report JSON paths or glob patterns")
    ap.add_argument("--out", required=True, help="Merged output JSON path")
    ap.add_argument("--expected", type=int, default=0, help="Expected total file count (e.g. 1000)")
    args = ap.parse_args()

    paths = []
    for pat in args.inputs:
        matched = sorted(glob.glob(pat))
        paths.extend(matched if matched else [pat])
    if not paths:
        print("No input files found.", file=sys.stderr)
        sys.exit(1)

    merged = {}
    for path in paths:
        with open(path, "r", encoding="utf-8") as f:
            rep = json.load(f)
        for mode, mdata in rep.items():
            if mode not in merged:
                merged[mode] = {
                    "seeds": mdata.get("seeds", []),
                    "threads": mdata.get("threads", 1),
                    "by_file": {},
                }
            for item in mdata.get("details", []):
                fn = item["file"]
                if fn in merged[mode]["by_file"]:
                    print(f"[WARN] Duplicate file {fn} in {path} (overwriting)", file=sys.stderr)
                merged[mode]["by_file"][fn] = item

    out_report = {}
    for mode, acc in merged.items():
        details = [acc["by_file"][fn] for fn in sorted(acc["by_file"])]
        nf = len(details)
        total_n_min = sum(d["n_min"] for d in details)
        total_n_avg = sum(d["n_avg"] for d in details)
        total_n_max = sum(d["n_max"] for d in details)
        total_ub = sum(d["n_ub"] for d in details)
        total_ub_ex = sum(d["n_ub_exact"] for d in details)
        valid_files = sum(1 for d in details if d["valid"])
        valid_runs = sum(sum(1 for r in d["runs"] if r["ok"]) for d in details)
        total_runs = sum(len(d["runs"]) for d in details)
        sol_times = [r["solver_s"] for d in details for r in d["runs"]]
        ver_times = [r["verify_s"] for d in details for r in d["runs"]]

        out_report[mode] = {
            "seeds": acc["seeds"],
            "threads": acc["threads"],
            "num_files": nf,
            "total_n_min": total_n_min,
            "total_n_avg": round(total_n_avg, 3),
            "total_n_max": total_n_max,
            "total_n": total_n_max,
            "total_ub": total_ub,
            "total_ub_exact": total_ub_ex,
            "pct_ub_exact": round(100.0 * total_n_avg / max(1, total_ub_ex), 3),
            "pct_ub_raw": round(100.0 * total_n_avg / max(1, total_ub), 3),
            "valid_files": valid_files,
            "valid_runs": valid_runs,
            "total_runs": total_runs,
            "solver_s_avg": round(sum(sol_times) / max(1, len(sol_times)), 3),
            "solver_s_p50": round(percentile(sol_times, 50), 3),
            "solver_s_p90": round(percentile(sol_times, 90), 3),
            "solver_s_max": round(max(sol_times) if sol_times else 0.0, 3),
            "verify_s_avg": round(sum(ver_times) / max(1, len(ver_times)), 3),
            "details": details,
        }

        print(
            f"[{mode}] files={nf} | valid={valid_runs}/{total_runs} | "
            f"sum_n={total_n_min}/{total_n_avg:.1f}/{total_n_max} | "
            f"UB_ex={total_ub_ex} ({out_report[mode]['pct_ub_exact']:.2f}%) | "
            f"solver P50/P90/Max={out_report[mode]['solver_s_p50']:.2f}/"
            f"{out_report[mode]['solver_s_p90']:.2f}/{out_report[mode]['solver_s_max']:.2f}s"
        )
        if args.expected > 0 and nf != args.expected:
            print(f"[ERROR] Expected {args.expected} files for mode '{mode}', got {nf}", file=sys.stderr)
            sys.exit(2)

    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out_report, f, indent=2)
    print(f"Merged {len(paths)} shards -> {args.out}")


if __name__ == "__main__":
    main()
