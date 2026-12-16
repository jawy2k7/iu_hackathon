import argparse
import json
import math
import os
import random
from shapely.geometry import Polygon

DEV_30 = [
    "set_000742.json", "set_000864.json", "set_000793.json", "set_000697.json", "set_000157.json",
    "set_000842.json", "set_000825.json", "set_000059.json", "set_000459.json", "set_000443.json",
    "set_000503.json", "set_000055.json", "set_000283.json", "set_000132.json", "set_000494.json",
    "set_000453.json", "set_000276.json", "set_000979.json", "set_000246.json", "set_000532.json",
    "set_000010.json", "set_000244.json", "set_000309.json", "set_000078.json", "set_000215.json",
    "set_000479.json", "set_000792.json", "set_000107.json", "set_000114.json", "set_000329.json",
]

def compute_n_ub_exact(din, g=1.0):
    L = float(din.get("L", 6000.0))
    W = float(din.get("W", 1500.0))
    half_g = 0.5 * g
    total_offset_area = 0.0
    for sp in din["pieces"]:
        q = int(sp["quantity"])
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

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-dir", default=r"C:\ITHackathon2026\tuki\dataset\train")
    ap.add_argument("--out", default=os.path.join("suites", "benchmark_splits.json"))
    ap.add_argument("--split-seed", type=int, default=2026)
    ap.add_argument("--holdout-size", type=int, default=100)
    args = ap.parse_args()

    all_files = sorted(
        f for f in os.listdir(args.train_dir)
        if f.startswith("set_") and f.endswith(".json")
    )
    dev_set = set(DEV_30)
    missing_dev = sorted(dev_set - set(all_files))
    if missing_dev:
        raise FileNotFoundError(f"Missing Dev-30 files: {missing_dev}")

    pool_970 = [f for f in all_files if f not in dev_set]
    rng = random.Random(args.split_seed)
    holdout_100 = sorted(rng.sample(pool_970, args.holdout_size))

    ub_exact_map = {}
    for fname in DEV_30 + holdout_100:
        with open(os.path.join(args.train_dir, fname), "r", encoding="utf-8") as f:
            din = json.load(f)
        ub_exact_map[fname] = compute_n_ub_exact(din, g=1.0)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    payload = {
        "split_seed": args.split_seed,
        "dev30": DEV_30,
        "holdout100": holdout_100,
        "ub_exact": ub_exact_map,
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)

    print(f"Saved {args.out}: dev30={len(DEV_30)} (sum_ub_exact={sum(ub_exact_map[k] for k in DEV_30)}), "
          f"holdout100={len(holdout_100)} (sum_ub_exact={sum(ub_exact_map[k] for k in holdout_100)})")

if __name__ == "__main__":
    main()