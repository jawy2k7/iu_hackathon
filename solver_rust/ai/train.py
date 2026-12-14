#!/usr/bin/env python3
"""Train M1 (start-point quantile) and M2 (lattice-first?) and export them for Rust (task 5.3).

python ai/train.py --features ai/data/features_rust.csv \
    --default bench/results/v6_train_t10.csv bench/results/v6_synth_t10.csv \
    --lattice bench/results/v6L_train_t10.csv bench/results/v6L_synth_t10.csv \
    [--teacher ai/data/teacher.csv] -o ai/models

Features come from `nest features` (the Rust port), so training and run time see identical numbers.
Labels come from bench CSVs (file,n,n_ub,valid,time_s,strategy):
  M1 target  r = n_best / n_ub, n_best = best valid n over every run given (teacher included);
             LightGBM quantile regression at alpha (default 0.2) → a start point that is usually reachable.
  M2 target  1 if the lattice-first run found a strictly larger n than the default-order run.
Split: train/set_000000..000799 = fit, set_000800..000999 = val, data/synth = OOD (never fitted).
Export: JSON {name, objective, features, base, trees:[{f,t,l,r,v}], checks:[{file, pred}]}; evaluated by
core/src/ai.rs (x ≤ t goes left, raw = base + Σ leaves, sigmoid for binary). No Python at run time.
LightGBM is MIT-licensed and only used offline.
"""
import argparse, csv, json, math, os, sys

import numpy as np
import lightgbm as lgb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_bench(paths):
    out = {}
    for p in paths or []:
        if not os.path.exists(p):
            print(f"warning: {p} missing", file=sys.stderr); continue
        for r in csv.DictReader(open(p)):
            if r["valid"] not in ("True", "true", "1"):
                continue
            k = os.path.basename(r["file"])
            out[k] = max(out.get(k, 0), int(r["n"]))
    return out


def split_of(name):
    if name.startswith("synth_"):
        return "ood"
    if name.startswith("set_"):
        return "fit" if int(name[4:10]) < 800 else "val"
    return "other"


def export(booster, name, objective, feats, checks_x, checks_files):
    d = booster.dump_model()
    trees = []
    for ti in d["tree_info"]:
        f, t, l, r, v = [], [], [], [], []

        def walk(node):
            i = len(f)
            f.append(-1); t.append(0.0); l.append(-1); r.append(-1); v.append(0.0)
            if "leaf_value" in node and "split_feature" not in node:
                v[i] = float(node["leaf_value"]); return i
            assert node["decision_type"] == "<=", node["decision_type"]
            f[i] = int(node["split_feature"]); t[i] = float(node["threshold"])
            l[i] = walk(node["left_child"]); r[i] = walk(node["right_child"])
            return i

        walk(ti["tree_structure"])
        trees.append(dict(f=f, t=t, l=l, r=r, v=v))
    m = dict(name=name, objective=objective, features=feats, base=0.0, trees=trees)
    preds = [predict_json(m, x) for x in checks_x]
    ref = booster.predict(np.array(checks_x))
    assert np.allclose(preds, ref, atol=1e-9), (preds[:3], ref[:3])
    m["checks"] = [dict(file=f, pred=p) for f, p in zip(checks_files, preds)]
    return m


def predict_json(m, x):
    s = m["base"]
    for t in m["trees"]:
        i = 0
        while t["f"][i] >= 0:
            i = t["l"][i] if x[t["f"][i]] <= t["t"][i] else t["r"][i]
        s += t["v"][i]
    return 1 / (1 + math.exp(-s)) if m["objective"] == "binary" else s


def pinball(y, q, a):
    d = y - q
    return float(np.mean(np.maximum(a * d, (a - 1) * d)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", default="ai/data/features_rust.csv")
    ap.add_argument("--default", nargs="+", required=True)
    ap.add_argument("--lattice", nargs="*", default=[])
    ap.add_argument("--teacher", nargs="*", default=[])
    ap.add_argument("--alpha", type=float, default=0.2)
    ap.add_argument("-o", default="ai/models")
    ap.add_argument("--metrics", default="ai/data/train_metrics.json")
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.features)))
    feats = [k for k in rows[0].keys() if k != "file"]
    X = {r["file"]: [float(r[k]) for k in feats] for r in rows}
    nub = {k: v[feats.index("n_ub")] for k, v in X.items()}
    dflt, latt, teach = load_bench(a.default), load_bench(a.lattice), load_bench(a.teacher)
    best = {}
    for src in (dflt, latt, teach):
        for k, n in src.items():
            best[k] = max(best.get(k, 0), n)
    files = sorted(k for k in X if k in best and nub[k] > 0)
    sp = {k: split_of(k) for k in files}
    metrics = dict(alpha=a.alpha, n_files={s: sum(1 for k in files if sp[k] == s) for s in ("fit", "val", "ood")})

    # ---- M1: quantile of r = n_best / n_ub
    def arr(s, keys=None):
        ks = [k for k in files if sp[k] == s and (keys is None or k in keys)]
        return ks, np.array([X[k] for k in ks]), np.array([best[k] / nub[k] for k in ks])

    kf, xf, yf = arr("fit")
    p1 = dict(objective="quantile", alpha=a.alpha, learning_rate=0.05, num_leaves=15, min_data_in_leaf=20,
              feature_fraction=0.9, bagging_fraction=0.9, bagging_freq=1, lambda_l2=1.0, verbose=-1, seed=7)
    m1 = lgb.train(p1, lgb.Dataset(xf, yf), num_boost_round=300)
    const_q = float(np.quantile(yf, a.alpha))
    metrics["m1"] = {}
    for s in ("fit", "val", "ood"):
        ks, xs, ys = arr(s)
        if not len(ks):
            continue
        q = m1.predict(xs)
        metrics["m1"][s] = dict(
            n=len(ks), pinball_model=pinball(ys, q, a.alpha), pinball_const_q=pinball(ys, np.full_like(ys, const_q), a.alpha),
            pinball_const_075=pinball(ys, np.full_like(ys, 0.75), a.alpha),
            coverage=float(np.mean(q <= ys)), mean_r=float(np.mean(ys)), mean_pred=float(np.mean(q)),
            mae_start_vs_best=float(np.mean(np.abs(np.floor(q * np.array([nub[k] for k in ks])) - np.array([best[k] for k in ks])))),
            mae_075_vs_best=float(np.mean(np.abs(np.floor(0.75 * np.array([nub[k] for k in ks])) - np.array([best[k] for k in ks])))))
    metrics["m1"]["const_q"] = const_q
    imp = sorted(zip(feats, m1.feature_importance("gain")), key=lambda t: -t[1])[:8]
    metrics["m1"]["top_features"] = [(f, round(float(g), 3)) for f, g in imp]
    chk = ["set_000000.json", "set_000900.json", "synth_000000.json"]
    chk = [c for c in chk if c in X]
    os.makedirs(a.o, exist_ok=True)
    json.dump(export(m1, f"m1-quantile-a{a.alpha}", "quantile", feats, [X[c] for c in chk], chk), open(os.path.join(a.o, "m1.json"), "w"))

    # ---- M2: lattice-first strictly better than default order?
    both = {k for k in files if k in dflt and k in latt}
    lab = {k: int(latt[k] > dflt[k]) for k in both}
    metrics["m2"] = dict(pairs={s: sum(1 for k in both if sp[k] == s) for s in ("fit", "val", "ood")},
                         positives={s: sum(lab[k] for k in both if sp[k] == s) for s in ("fit", "val", "ood")},
                         negatives_strict={s: sum(1 for k in both if sp[k] == s and latt[k] < dflt[k]) for s in ("fit", "val", "ood")})
    kf2 = [k for k in both if sp[k] == "fit"]
    pos = sum(lab[k] for k in kf2)
    m2path = os.path.join(a.o, "m2.json")
    if pos >= 15 and len(kf2) - pos >= 15:
        p2 = dict(objective="binary", learning_rate=0.05, num_leaves=7, min_data_in_leaf=20, lambda_l2=1.0,
                  feature_fraction=0.9, verbose=-1, seed=7, scale_pos_weight=1.0)
        m2 = lgb.train(p2, lgb.Dataset(np.array([X[k] for k in kf2]), np.array([lab[k] for k in kf2])), num_boost_round=150)
        for s in ("fit", "val", "ood"):
            ks = [k for k in both if sp[k] == s]
            if not ks:
                continue
            pr = m2.predict(np.array([X[k] for k in ks]))
            pick = pr > 0.5
            # n we would get by following M2 vs always default vs oracle
            n_m2 = sum(latt[k] if p else dflt[k] for k, p in zip(ks, pick))
            metrics["m2"][s] = dict(n=len(ks), acc=float(np.mean(pick == np.array([lab[k] for k in ks]))),
                                    majority_acc=float(1 - np.mean([lab[k] for k in ks])), chose_lattice=int(pick.sum()),
                                    sum_n_default=sum(dflt[k] for k in ks), sum_n_lattice=sum(latt[k] for k in ks),
                                    sum_n_m2=int(n_m2), sum_n_oracle=sum(max(dflt[k], latt[k]) for k in ks))
        json.dump(export(m2, "m2-lattice-first", "binary", feats, [X[c] for c in chk], chk), open(m2path, "w"))
    else:
        metrics["m2"]["note"] = f"too few positives/negatives in fit ({pos}/{len(kf2)}): exported a never-lattice stub"
        json.dump(dict(name="m2-stub", objective="binary", features=feats, base=-10.0, trees=[]), open(m2path, "w"))
    json.dump(metrics, open(a.metrics, "w"), indent=1)
    print(json.dumps(metrics, indent=1))


if __name__ == "__main__":
    main()
