import argparse
import glob
import json
import math
import os
import platform
import random
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from shapely.geometry import Point, Polygon
from shapely.strtree import STRtree

DEFAULT_MODES = ["portfolio", "gls"]

DEV_30_DEFAULT = [
    "set_000742.json", "set_000864.json", "set_000793.json", "set_000697.json", "set_000157.json",
    "set_000842.json", "set_000825.json", "set_000059.json", "set_000459.json", "set_000443.json",
    "set_000503.json", "set_000055.json", "set_000283.json", "set_000132.json", "set_000494.json",
    "set_000453.json", "set_000276.json", "set_000979.json", "set_000246.json", "set_000532.json",
    "set_000010.json", "set_000244.json", "set_000309.json", "set_000078.json", "set_000215.json",
    "set_000479.json", "set_000792.json", "set_000107.json", "set_000114.json", "set_000329.json",
]


def find_train_dir(user_dir=None):
    if user_dir and os.path.isdir(user_dir):
        return user_dir
    candidates = [
        os.path.join("dataset", "train"),
        os.path.join("..", "dataset", "train"),
        os.path.join("..", "..", "dataset", "train"),
        r"C:\ITHackathon2026\tuki\dataset\train",
        r"C:\ITHackathon2026\dataset\train",
        "/kaggle/working/dataset/train",
    ]
    for c in candidates:
        if os.path.isfile(os.path.join(c, "set_000000.json")):
            return c
    return os.path.join("dataset", "train")


def find_suites_dir():
    for c in ["suites", os.path.join("..", "suites"), os.path.join("..", "..", "suites")]:
        if os.path.isdir(c):
            return c
    return "suites"


def compute_n_ub_exact(inp, g=1.0):
    L = float(inp.get("L", 6000.0))
    W = float(inp.get("W", 1500.0))
    half_g = 0.5 * g
    total_offset_area = 0.0
    for sp in inp["pieces"]:
        q = int(sp.get("quantity", 1))
        if "radius" in sp:
            r = float(sp["radius"]) + half_g
            a_off = math.pi * r * r
        else:
            poly = Polygon(sp["vertices"])
            a_off = float(poly.buffer(half_g, join_style=1, quad_segs=32).area)
        total_offset_area += q * a_off
    if total_offset_area <= 0.0:
        return 0
    return int(math.floor(((L + g) * (W + g)) / total_offset_area))


def check_rigid_procrustes(orig_pts, placed_pts, tol=1e-6):
    m = len(orig_pts)
    if len(placed_pts) != m or m == 0:
        return False, float("inf")
    cx = sum(p[0] for p in orig_pts) / m
    cy = sum(p[1] for p in orig_pts) / m
    ux = sum(q[0] for q in placed_pts) / m
    uy = sum(q[1] for q in placed_pts) / m

    re_sum = 0.0
    im_sum = 0.0
    for (x, y), (u, v) in zip(orig_pts, placed_pts):
        px, py = x - cx, y - cy
        qx, qy = u - ux, v - uy
        re_sum += px * qx + py * qy
        im_sum += px * qy - py * qx

    theta = 0.0 if (abs(re_sum) + abs(im_sum) < 1e-18) else math.atan2(im_sum, re_sum)
    c, s = math.cos(theta), math.sin(theta)
    max_err = 0.0
    for (x, y), (u, v) in zip(orig_pts, placed_pts):
        px, py = x - cx, y - cy
        fx = ux + c * px - s * py
        fy = uy + s * px + c * py
        err = math.hypot(fx - u, fy - v)
        if err > max_err:
            max_err = err
    return (max_err <= tol), max_err


def verify_solution_independent(in_path, out_path):
    t0 = time.perf_counter()
    with open(in_path, "r", encoding="utf-8") as f:
        inp = json.load(f)
    with open(out_path, "r", encoding="utf-8") as f:
        out = json.load(f)

    L = float(inp.get("L", 6000.0))
    W = float(inp.get("W", 1500.0))
    spec_map = {p["id"]: p for p in inp["pieces"]}
    req_qty = {p["id"]: int(p.get("quantity", 1)) for p in inp["pieces"]}
    placed = out.get("pieces", out.get("placements", []))

    if not placed:
        return True, 0, time.perf_counter() - t0, "empty"

    cnt = Counter(p.get("id", p.get("piece_id")) for p in placed)
    if any(pid not in req_qty for pid in cnt):
        return False, 0, time.perf_counter() - t0, "unknown_piece_id"

    n_sets = min(cnt.get(pid, 0) // q for pid, q in req_qty.items())
    for pid, q in req_qty.items():
        if cnt.get(pid, 0) != n_sets * q:
            return False, 0, time.perf_counter() - t0, f"qty_mismatch:{pid}"

    geoms, is_circle, circles = [], [], []
    for p in placed:
        pid = p.get("id", p.get("piece_id"))
        sp = spec_map[pid]
        if "radius" in sp:
            if "center" not in p:
                return False, 0, time.perf_counter() - t0, "missing_center"
            cx, cy = float(p["center"][0]), float(p["center"][1])
            r = float(sp["radius"])
            if cx - r < -1e-6 or cx + r > L + 1e-6 or cy - r < -1e-6 or cy + r > W + 1e-6:
                return False, 0, time.perf_counter() - t0, "oob_circle"
            geoms.append(Point(cx, cy).buffer(r, resolution=32))
            is_circle.append(True)
            circles.append((cx, cy, r))
        else:
            verts = p.get("vertices", [])
            ok_rig, err_rig = check_rigid_procrustes(sp["vertices"], verts, tol=1e-6)
            if not ok_rig:
                return False, 0, time.perf_counter() - t0, f"procrustes:{err_rig:.2e}"
            xs = [v[0] for v in verts]
            ys = [v[1] for v in verts]
            if min(xs) < -1e-6 or max(xs) > L + 1e-6 or min(ys) < -1e-6 or max(ys) > W + 1e-6:
                return False, 0, time.perf_counter() - t0, "oob_poly"
            poly = Polygon(verts)
            if not poly.is_valid:
                return False, 0, time.perf_counter() - t0, "invalid_poly"
            geoms.append(poly)
            is_circle.append(False)
            circles.append(None)

    tree = STRtree(geoms)
    for i, g in enumerate(geoms):
        for j in tree.query(g.buffer(1.01)):
            j = int(j)
            if j <= i:
                continue
            if is_circle[i] and is_circle[j]:
                ax, ay, ar = circles[i]
                bx, by, br = circles[j]
                d = math.hypot(ax - bx, ay - by) - (ar + br)
            elif is_circle[i]:
                ax, ay, ar = circles[i]
                d = geoms[j].distance(Point(ax, ay)) - ar
            elif is_circle[j]:
                bx, by, br = circles[j]
                d = geoms[i].distance(Point(bx, by)) - br
            else:
                d = g.distance(geoms[j])
            if d < 1.0 - 1e-6:
                return False, 0, time.perf_counter() - t0, f"kerf_violation:{d:.6f}"

    return True, n_sets, time.perf_counter() - t0, "ok"


def resolve_suite(suite_name, train_dir, splits_path):
    suites_dir = find_suites_dir()
    if suite_name == "ood5":
        return sorted(glob.glob(os.path.join(suites_dir, "ood_5", "*.json")))

    if os.path.exists(splits_path):
        with open(splits_path, "r", encoding="utf-8") as f:
            sp = json.load(f)
        if suite_name in sp:
            return [os.path.join(train_dir, fn) for fn in sp[suite_name] if os.path.exists(os.path.join(train_dir, fn))]

    if suite_name == "dev30":
        dev_list = os.path.join(suites_dir, "dev_30.json")
        if os.path.exists(dev_list):
            with open(dev_list, "r", encoding="utf-8") as f:
                data = json.load(f)
            files = []
            items = data if isinstance(data, list) else data.get("files", [])
            for item in items:
                fname = item if isinstance(item, str) else item.get("file", item.get("path", ""))
                if os.path.exists(fname):
                    files.append(fname)
                else:
                    cand = os.path.join(train_dir, os.path.basename(fname))
                    if os.path.exists(cand):
                        files.append(cand)
            if files:
                return files
        return [os.path.join(train_dir, fn) for fn in DEV_30_DEFAULT if os.path.exists(os.path.join(train_dir, fn))]

    if suite_name == "holdout100":
        all_files = sorted(f for f in os.listdir(train_dir) if f.startswith("set_") and f.endswith(".json"))
        dev_set = set(DEV_30_DEFAULT)
        pool_970 = [f for f in all_files if f not in dev_set]
        holdout = sorted(random.Random(2026).sample(pool_970, min(100, len(pool_970))))
        return [os.path.join(train_dir, fn) for fn in holdout]

    if suite_name == "all1000":
        all_files = sorted(f for f in os.listdir(train_dir) if f.startswith("set_") and f.endswith(".json"))
        return [os.path.join(train_dir, fn) for fn in all_files]

    raise ValueError(f"Unknown suite: {suite_name}")


def slice_shard(files, shard_spec):
    if not shard_spec:
        return files
    parts = shard_spec.split("/")
    if len(parts) != 2:
        raise ValueError(f"Invalid --shard format '{shard_spec}', expected k/M (e.g. 1/5)")
    k, m = int(parts[0]), int(parts[1])
    if m < 1 or k < 1 or k > m:
        raise ValueError(f"Invalid --shard range '{shard_spec}', expected 1 <= k <= M")
    n = len(files)
    start = ((k - 1) * n) // m
    end = (k * n) // m
    return files[start:end]


def run_one_file(args_tuple):
    fpath, modes, time_limit, angle_mode, bin_path, seeds, threads, cleanup_out = args_tuple
    fname = os.path.basename(fpath)
    env = os.environ.copy()
    if platform.system() == "Windows" and os.path.isdir(r"C:\msys64\ucrt64\bin"):
        env["PATH"] = env.get("PATH", "") + r";C:\msys64\ucrt64\bin"

    with open(fpath, "r", encoding="utf-8") as f:
        inp = json.load(f)
    L_sheet = float(inp.get("L", 6000.0))
    n_ub_exact = compute_n_ub_exact(inp, g=1.0)

    results = {}
    for m in modes:
        seed_runs = []
        for sd in seeds:
            out_json = os.path.join("tmp_out", f"{m}_s{sd}_{fname}")
            cmd = [
                bin_path,
                "--input", fpath,
                "--output", out_json,
                "--mode", m,
                "--angle-mode", angle_mode,
                "--time-limit", str(time_limit),
                "--seed", str(sd),
                "--threads", str(threads),
                "--ub-exact", str(n_ub_exact),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
            if proc.returncode != 0:
                seed_runs.append({
                    "seed": sd, "ok": False, "n_sets": 0, "n_portfolio": 0,
                    "gls_gains": 0, "n_ub": 0, "solver_s": 0.0, "verify_s": 0.0,
                    "L_seed": 0.0, "L_final": 0.0, "delta_pct": None,
                    "edges": 0, "evals_s": 0.0, "reason": "crash",
                })
                continue

            res = json.loads(proc.stdout.strip().splitlines()[-1])
            ok, v_n, v_t, reason = verify_solution_independent(fpath, out_json)
            if cleanup_out and ok and os.path.exists(out_json):
                os.remove(out_json)
            eff_n = v_n if ok else 0
            l_final = res.get("gls_final_L", 0.0)
            if not ok:
                run_delta = None
            elif n_ub_exact > 0 and eff_n >= n_ub_exact:
                run_delta = 0.0
            elif l_final > L_sheet:
                run_delta = ((l_final - L_sheet) / (L_sheet / (eff_n + 1))) * 100.0
            else:
                run_delta = None
            seed_runs.append({
                "seed": sd,
                "ok": ok,
                "n_sets": eff_n,
                "n_portfolio": res.get("n_portfolio", 0),
                "gls_gains": res.get("gls_gains", 0),
                "n_ub": res["n_ub"],
                "solver_s": res["solver_time_s"],
                "verify_s": v_t,
                "L_seed": res.get("L_used_seed", 0.0),
                "L_final": l_final,
                "delta_pct": round(run_delta, 2) if run_delta is not None else None,
                "edges": res.get("gls_final_edges", 0),
                "evals_s": res.get("gls_evals_per_s", 0.0),
                "restarts": res.get("gls_restarts", 0),
                "best_port_order": res.get("best_port_order", ""),
                "best_unb_order": res.get("best_unb_order", ""),
                "reason": reason,
            })

        valid_ns = [r["n_sets"] for r in seed_runs if r["ok"]]
        all_ok = all(r["ok"] for r in seed_runs) and len(seed_runs) > 0
        n_min = min(valid_ns) if valid_ns else 0
        n_max = max(valid_ns) if valid_ns else 0
        n_avg = (sum(valid_ns) / len(valid_ns)) if valid_ns else 0.0

        # Compute L_final, edges, and delta_pct strictly from runs achieving n_max (avoid cross-seed mismatch)
        runs_at_max = [r for r in seed_runs if r["ok"] and r["n_sets"] == n_max]
        cand_max = [r for r in runs_at_max if r["L_final"] > L_sheet]
        if n_ub_exact > 0 and n_max >= n_ub_exact:
            best_L_final = 0.0
            best_edges = 0
            delta_pct = 0.0
        elif cand_max:
            best_r = min(cand_max, key=lambda r: r["L_final"])
            best_L_final = best_r["L_final"]
            best_edges = best_r["edges"]
            delta_pct = best_r["delta_pct"]
        else:
            best_L_final = 0.0
            best_edges = 0
            delta_pct = -1.0
        best_L_seed = min((r["L_seed"] for r in runs_at_max if r["L_seed"] > 0.0), default=0.0)

        bad_reasons = [f"s{r['seed']}:{r['reason']}" for r in seed_runs if not r["ok"]]
        results[m] = {
            "ok": all_ok,
            "valid_cnt": sum(1 for r in seed_runs if r["ok"]),
            "total_cnt": len(seed_runs),
            "n_min": n_min,
            "n_avg": n_avg,
            "n_max": n_max,
            "n_sets": n_max,
            "n_portfolio": max((r["n_portfolio"] for r in seed_runs), default=0),
            "gls_gains": max((r["gls_gains"] for r in seed_runs), default=0),
            "n_ub": max((r["n_ub"] for r in seed_runs), default=0),
            "n_ub_exact": n_ub_exact,
            "solver_s": sum(r["solver_s"] for r in seed_runs) / max(1, len(seed_runs)),
            "verify_s": sum(r["verify_s"] for r in seed_runs) / max(1, len(seed_runs)),
            "L_seed": best_L_seed,
            "L_final": best_L_final,
            "delta_pct": delta_pct,
            "edges": best_edges,
            "evals_s": sum(r["evals_s"] for r in seed_runs) / max(1, len(seed_runs)),
            "restarts": sum(r.get("restarts", 0) for r in seed_runs),
            "reason": "ok" if all_ok else ",".join(bad_reasons),
            "runs": seed_runs,
        }
    return fname, results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=["ood5", "dev30", "holdout100", "all1000"], required=True)
    ap.add_argument("--modes", nargs="+", default=DEFAULT_MODES)
    ap.add_argument("--time-limit", type=float, default=15.0)
    ap.add_argument("--angle-mode", default="free")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--threads", type=int, default=1)
    ap.add_argument("--seeds", type=int, nargs="+", default=[2026])
    ap.add_argument("--train-dir", default=None)
    ap.add_argument("--splits", default=os.path.join("suites", "benchmark_splits.json"))
    ap.add_argument("--shard", default=None, help="1-indexed shard k/M, e.g. 1/5")
    ap.add_argument("--cleanup-out", action="store_true", help="Remove valid tmp_out JSON after verifying")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    train_dir = find_train_dir(args.train_dir)
    files = resolve_suite(args.suite, train_dir, args.splits)
    if args.shard:
        files = slice_shard(files, args.shard)
    if not files:
        print("Khong tim thay file nao trong suite:", args.suite, "train_dir=", train_dir)
        sys.exit(1)

    os.makedirs("tmp_out", exist_ok=True)
    bin_path = ".\\gate3_compactor.exe" if platform.system() == "Windows" else "./gate3_compactor"

    report = {
        m: {
            "seeds": args.seeds,
            "threads": args.threads,
            "total_n_min": 0,
            "total_n_avg": 0.0,
            "total_n_max": 0,
            "total_n": 0,
            "total_ub": 0,
            "total_ub_exact": 0,
            "valid_files": 0,
            "valid_runs": 0,
            "total_runs": 0,
            "solver_s": 0.0,
            "verify_s": 0.0,
            "details": [],
        }
        for m in args.modes
    }
    tasks = [(f, args.modes, args.time_limit, args.angle_mode, bin_path, args.seeds, args.threads, args.cleanup_out) for f in files]

    if args.workers > 1 and args.threads > 1:
        print(
            f"[WARN] workers={args.workers} x threads={args.threads} = {args.workers * args.threads} concurrent threads; "
            "use --workers 1 for clean OpenMP timing."
        )
    shard_tag = f" | shard={args.shard}" if args.shard else ""
    print(
        f"=== GATE 3 BENCH | suite={args.suite} ({len(files)} files){shard_tag} | "
        f"limit={args.time_limit}s | workers={args.workers} | threads={args.threads} | seeds={args.seeds} ===",
        flush=True,
    )
    out_rep = args.out if args.out else os.path.join("results", f"report_{args.suite}.json")
    os.makedirs(os.path.dirname(out_rep) or ".", exist_ok=True)
    multi_seed = len(args.seeds) > 1

    def iter_rows():
        if args.workers > 1:
            with ProcessPoolExecutor(max_workers=args.workers) as ex:
                for row in ex.map(run_one_file, tasks):
                    yield row
        else:
            for t in tasks:
                yield run_one_file(t)

    for fname, res_map in iter_rows():
        row_str = f"{fname:20s}"
        for m in args.modes:
            r = res_map[m]
            rep = report[m]
            rep["total_ub"] += r["n_ub"]
            rep["total_ub_exact"] += r["n_ub_exact"]
            rep["solver_s"] += r["solver_s"]
            rep["verify_s"] += r["verify_s"]
            rep["valid_runs"] += r["valid_cnt"]
            rep["total_runs"] += r["total_cnt"]
            if r["ok"]:
                rep["valid_files"] += 1
            rep["total_n_min"] += r["n_min"]
            rep["total_n_avg"] += r["n_avg"]
            rep["total_n_max"] += r["n_max"]
            rep["total_n"] += r["n_max"]

            rep["details"].append({
                "file": fname,
                "n_min": r["n_min"],
                "n_avg": round(r["n_avg"], 3),
                "n_max": r["n_max"],
                "n_portfolio": r["n_portfolio"],
                "gls_gains": r["gls_gains"],
                "n_ub": r["n_ub"],
                "n_ub_exact": r["n_ub_exact"],
                "valid": r["ok"],
                "reason": r["reason"],
                "solver_s": round(r["solver_s"], 3),
                "L_seed": round(r["L_seed"], 1),
                "L_final": round(r["L_final"], 1),
                "delta_pct": round(r["delta_pct"], 2) if (r["delta_pct"] is not None and r["delta_pct"] >= 0) else None,
                "edges": r["edges"],
                "evals_s": round(r["evals_s"], 1),
                "restarts": r.get("restarts", 0),
                "runs": r["runs"],
            })

            flag = "" if r["ok"] else f"(!{r['reason']})"
            n_disp = f"{r['n_min']}/{r['n_avg']:.1f}/{r['n_max']}" if multi_seed else f"{r['n_max']:2d}"
            extra = ""
            if m == "gls" and r["L_seed"] > 0:
                d_str = f" d={r['delta_pct']:.1f}%" if (r["delta_pct"] is not None and r["delta_pct"] >= 0) else ""
                extra = f" [L:{r['L_seed']:.0f}->{r['L_final']:.0f}{d_str} e={r['edges']}]"
            row_str += f" | {m[:4]}={n_disp}/{r['n_ub_exact']:2d} ({r['solver_s']:.2f}s){extra}{flag}"
        print(row_str, flush=True)
        with open(out_rep, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)

    print("\n=== TONG HOP GATE 3 ===", flush=True)
    print(f"{'Mode':12s} | {'ValidRuns':11s} | {'Sum n(min/avg/max)':20s} | {'UB_ex / UB_raw':15s} | {'Avg Solver':10s} | {'Avg Verify':10s}", flush=True)
    for m in args.modes:
        r = report[m]
        nf = max(1, len(files))
        n_sum_str = f"{r['total_n_min']}/{r['total_n_avg']:.1f}/{r['total_n_max']}"
        ub_str = f"{r['total_ub_exact']} / {r['total_ub']}"
        print(
            f"{m:12s} | {r['valid_runs']:3d}/{r['total_runs']:3d}     | {n_sum_str:20s} | "
            f"{ub_str:15s} | {r['solver_s']/nf:8.2f}s  | {r['verify_s']/nf:8.2f}s",
            flush=True,
        )

    with open(out_rep, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    print(f"Da luu bao cao chi tiet tai: {out_rep}", flush=True)


if __name__ == "__main__":
    main()