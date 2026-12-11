"""Huấn luyện mô hình chọn nước đi khi thử lại (--retry ai) và chấm chính sách trên fold giữ lại.

    uv run --group train python scripts/train_retry.py                # huấn luyện + chấm + xuất models/retry_ai*.json
    uv run --group train python scripts/train_retry.py --no-export    # chỉ chấm
    uv run --group train --with matplotlib python scripts/train_retry.py --fig   # thêm hình (results/fig/retry_ai_*.png)

Dữ liệu: results/retry_data/trials_mbr.csv.gz (scripts/retry_stats.py collect_mbr). Mỗi dòng là một lượt tìm mục tiêu;
dòng có nước đi (move != none) và loại hỏng ở lượt trước là một mẫu: đặc trưng (trạng thái, nước đã chọn) -> nhãn.

Chấm chính sách (fold giữ lại, chỉ nền mbr, có cột cands = các nước khả dụng):
dữ liệu thu bằng --retry khampha (chọn đều ngẫu nhiên trong các nước khả dụng, xác suất 1/|cands|), nên tỉ lệ thành
công của một chính sách π ước bằng IPS tự chuẩn hóa: tổng(w·success)/tổng(w), w = |cands| nếu π chọn đúng nước đã chạy.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import os
import sys
from collections import defaultdict

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.features import static_features  # noqa: E402
from src.io_json import read_problem  # noqa: E402
from src.retry import POLICY_ORDER  # noqa: E402
from src.retry_ai import FEATURES, MOVES, decision_feats, move_feats, type_geom  # noqa: E402

DATA = os.path.join(ROOT, "results", "retry_data", "trials_mbr.csv.gz")
TRAIN_DIR = os.path.join(ROOT, "..", "ITHackathon", "train")
MODEL_DIR = os.path.join(ROOT, "models")
FIG = os.path.join(ROOT, "results", "fig")
OUT = os.path.join(ROOT, "results", "retry_ai")

PARAMS_REG = dict(objective="regression", learning_rate=0.05, num_leaves=15, min_data_in_leaf=40,
                  feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, verbose=-1, seed=0,
                  num_threads=1)
PARAMS_CLF = dict(PARAMS_REG, objective="binary", min_data_in_leaf=60, learning_rate=0.03)
ROUNDS_REG, ROUNDS_CLF = 300, 150


def problem_info(files: set[str]) -> dict[str, tuple[dict, list]]:
    out = {}
    for f in sorted(files):
        _, L, W, types = read_problem(os.path.join(TRAIN_DIR, f + ".json"))
        out[f] = (static_features(L, W, types), type_geom(types))
    return out


def _num(v: str) -> float | None:
    return None if v == "" else float(v)


def build(rows: list[dict], info: dict) -> tuple[list[dict], list[dict]]:
    """Trả về (mẫu huấn luyện, điểm quyết định). Mẫu: đặc trưng của nước đã chạy + nhãn.
    Điểm quyết định (chỉ nền mbr có cands): đặc trưng của từng nước khả dụng."""
    samples, decisions = [], []
    nxt = {(r["file"], r["cfg"], r["nen"], int(r["attempt"])): r for r in rows}
    for r in rows:
        if r["move"] in ("none", "cu_swap") or r["prev_fail_type"] == "":
            continue
        st, geom = info[r["file"]]
        order = [int(v) for v in r["order"].split()]
        n = len(order)
        ft = int(r["prev_fail_type"])
        ang_new = [int(c) for c in r["ang"]] if r["ang"] else []
        cur_ang = (ang_new[ft] if ang_new else 0)
        if r["move"] == "M6":
            cur_ang = 1 - cur_ang
        pairs = [int(c) for c in r["pairs"]]
        fpair = pairs[ft] if r["move"] != "M4" else 1 - pairs[ft]
        prev = dict(fail_type=ft, fail_pos=int(r["prev_fail_pos"]), placed_frac=float(r["prev_placed_frac"]),
                    n_sets=int(r["prev_n_sets"]), fail_placed=int(r["prev_fail_placed"]),
                    fail_need=int(r["prev_fail_need"]))
        cands = json.loads(r["cands"]) if r.get("cands") else None
        n_c = len(cands) if cands else 0
        base = decision_feats(st, geom, int(r["target"]), int(r["lvl"]), int(r["n_ub"]), prev, int(r["n_tried"]) - 1,
                              float(r["time_left_frac"]), n_c, n, cur_ang, fpair)
        base["nen_mbr"] = 1.0 if r["nen"] == "mbr" else 0.0
        if not cands:
            base["n_cands"] = math.nan
        mp = r["move_param"]
        param = [int(v) for v in mp.split()] if r["move"] == "M5" else (int(mp) if mp != "" else None)
        f = dict(base)
        f.update(move_feats(r["move"], param, order, ft, prev["fail_pos"],
                            (ang_new[ft] if ang_new else None), cur_ang))
        # nhãn phụ "loại hỏng cũ đã đủ mảnh" (công bằng với thứ tự: không phụ thuộc chỗ lượt dừng):
        # thành công, hoặc ở lượt kế tiếp (cùng mục tiêu) loại hỏng mới đứng SAU loại hỏng cũ trong thứ tự vừa chạy.
        fixed = None
        if int(r["success"]):
            fixed = 1
        else:
            r2 = nxt.get((r["file"], r["cfg"], r["nen"], int(r["attempt"]) + 1))
            if r2 is not None and r2["target"] == r["target"] and r2["prev_fail_type"] != "":
                fixed = int(order.index(int(r2["prev_fail_type"])) > order.index(ft))
        lab = dict(pf=float(r["placed_frac"]), success=int(r["success"]), prev_pf=prev["placed_frac"],
                   fixed=fixed)
        samples.append(dict(file=r["file"], fold=int(r["fold"]), nen=r["nen"], move=r["move"], x=f, **lab))
        if cands and r["nen"] == "mbr":
            cf = []
            for name, prm, new_order, nang in cands:
                g = dict(base)
                g.update(move_feats(name, prm, new_order, ft, prev["fail_pos"], nang, cur_ang))
                cf.append((name, g))
            decisions.append(dict(file=r["file"], fold=int(r["fold"]), move=r["move"], cands=cf, **lab))
    return samples, decisions


def mat(xs: list[dict]) -> np.ndarray:
    return np.array([[x.get(k, math.nan) for k in FEATURES] for x in xs], dtype=np.float64)


def train(samples: list[dict], kind: str, label: str = "pf"):
    import lightgbm as lgb
    X = mat([s["x"] for s in samples])
    y = np.array([s[label] for s in samples], dtype=np.float64)
    params, rounds = (PARAMS_REG, ROUNDS_REG) if kind == "reg" else (PARAMS_CLF, ROUNDS_CLF)
    ds = lgb.Dataset(X, y, feature_name=list(FEATURES), free_raw_data=False)
    return lgb.train(params, ds, rounds)


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


def auc(score: np.ndarray, y: np.ndarray) -> float:
    pos, neg = score[y == 1], score[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return math.nan
    r = np.argsort(np.argsort(np.concatenate([pos, neg]))) + 1.0
    return float((r[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def tanso_order(samples: list[dict]) -> list[str]:
    """Thứ tự nước cố định theo tỉ lệ thành công chung (chỉ mẫu nền mbr; hòa thì theo placed_frac)."""
    agg = defaultdict(lambda: [0, 0, 0.0])
    for s in samples:
        if s["nen"] == "mbr":
            a = agg[s["move"]]
            a[0] += 1
            a[1] += s["success"]
            a[2] += s["pf"]
    rate = {m: ((a[1] + 0.5) / (a[0] + 1), a[2] / max(1, a[0])) for m, a in agg.items()}
    return sorted(MOVES, key=lambda m: rate.get(m, (0, 0)), reverse=True)


def evaluate(decisions: list[dict], choose) -> dict:
    """IPS tự chuẩn hóa trên dữ liệu khám phá: tỉ lệ thành công, placed_frac, tỉ lệ chọn M1/M6."""
    sw = sws = swp = 0.0
    n_m1 = n_m6 = 0
    match = 0
    for d in decisions:
        c = choose(d)
        n_m1 += c == "M1"
        n_m6 += c == "M6"
        if c == d["move"]:
            w = len(d["cands"])
            match += 1
            sw += w
            sws += w * d["success"]
            swp += w * d["pf"]
    n = max(1, len(decisions))
    return dict(success=sws / sw if sw else math.nan, pf=swp / sw if sw else math.nan, m1=n_m1 / n, m6=n_m6 / n,
                match=match, n=len(decisions))


def export(booster, kind: str, label: str, path: str, tanso: list[str], extra: dict | None = None) -> None:
    spec = dict(version=1, kind=kind, label=label, features=list(FEATURES), tanso=tanso, booster=booster.dump_model(),
                **(extra or {}))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(spec, f, separators=(",", ":"))
    print(f"  xuất {os.path.relpath(path, ROOT)} ({os.path.getsize(path) / 1e3:.0f} KB)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--nogls", choices=("on", "off"), default="off", help="dùng thêm dữ liệu A1 (nền nogls) khi huấn luyện")
    ap.add_argument("--no-export", action="store_true")
    ap.add_argument("--policy", default="pf", help="mô hình dùng cho --retry ai: pf | succ | mix:<lambda>")
    ap.add_argument("--fig", action="store_true")
    a = ap.parse_args()
    with gzip.open(a.data, "rt", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if a.nogls == "off":
        rows = [r for r in rows if r["nen"] == "mbr"]
    info = problem_info({r["file"] for r in rows})
    samples, decisions = build(rows, info)
    mbr = [s for s in samples if s["nen"] == "mbr"]
    print(f"mẫu: {len(samples)} (mbr {len(mbr)}, thành công {sum(s['success'] for s in mbr)}), "
          f"điểm quyết định có cands: {len(decisions)}")
    folds = sorted({s["fold"] for s in samples})
    oof_pf = {}
    oof_succ = {}
    pols = defaultdict(list)  # tên chính sách -> kết quả từng fold
    imp = np.zeros(len(FEATURES))
    choice_cache = {}
    for k in folds:
        tr = [s for s in samples if s["fold"] != k]
        te_dec = [d for d in decisions if d["fold"] == k]
        te_s = [s for s in mbr if s["fold"] == k]
        reg = train(tr, "reg", "pf")
        clf = train(tr, "clf", "success")
        fix = train([s for s in tr if s["fixed"] is not None], "clf", "fixed")
        imp += reg.feature_importance("gain")
        pr = reg.predict(mat([s["x"] for s in te_s]))
        pc = clf.predict(mat([s["x"] for s in te_s]))
        for s, v, c in zip(te_s, pr, pc):
            oof_pf[id(s)], oof_succ[id(s)] = v, c
        tso = tanso_order(tr)
        # điểm cho từng nước khả dụng
        flat = [g for d in te_dec for _, g in d["cands"]]
        sr = reg.predict(mat(flat)) if flat else []
        sc = clf.predict(mat(flat)) if flat else []
        sf = fix.predict(mat(flat)) if flat else []
        i = 0
        for d in te_dec:
            m = len(d["cands"])
            d["s_pf"], d["s_succ"], d["s_fix"] = list(sr[i: i + m]), list(sc[i: i + m]), list(sf[i: i + m])
            i += m
        names = lambda d: [nm for nm, _ in d["cands"]]
        argmax = lambda d, sc: names(d)[int(np.argmax(sc))]
        choices = {
            "ai_pf": lambda d: argmax(d, d["s_pf"]),
            "ai_succ": lambda d: argmax(d, d["s_succ"]),
            "ai_mix1": lambda d: argmax(d, [p + 1.0 * c for p, c in zip(d["s_pf"], d["s_succ"])]),
            "ai_mix5": lambda d: argmax(d, [p + 5.0 * c for p, c in zip(d["s_pf"], d["s_succ"])]),
            "ai_fix": lambda d: argmax(d, d["s_fix"]),
            "ai_pffix": lambda d: argmax(d, [p + 0.1 * c for p, c in zip(d["s_pf"], d["s_fix"])]),
            "tanso": lambda d: next(m for m in tso if m in names(d)),
            "moi": lambda d: next((m for m in POLICY_ORDER if m in names(d)), sorted(names(d))[0]),
            "ngaunhien": lambda d: d["move"],
        }
        for nm, fn in choices.items():
            pols[nm].append(evaluate(te_dec, fn))
        print(f"fold {k}: {len(te_dec)} quyết định, tanso = {' > '.join(tso)}")
    # gộp theo fold (cộng trọng số theo số quyết định)
    print("\nChính sách (fold giữ lại, IPS tự chuẩn hóa):")
    summary = {}
    for nm, lst in pols.items():
        n = sum(x["n"] for x in lst)
        succ = np.nanmean([x["success"] for x in lst])
        agg = dict(success=sum(x["success"] * x["n"] for x in lst if not math.isnan(x["success"])) / n,
                   pf=sum(x["pf"] * x["n"] for x in lst if not math.isnan(x["pf"])) / n,
                   m1=sum(x["m1"] * x["n"] for x in lst) / n, m6=sum(x["m6"] * x["n"] for x in lst) / n,
                   match=sum(x["match"] for x in lst), n=n, succ_folds=[round(x["success"], 4) for x in lst])
        summary[nm] = agg
        print(f"  {nm:10s} thành công {agg['success'] * 100:5.2f} %  pf {agg['pf']:.4f}  chọn M1 {agg['m1'] * 100:5.1f} %"
              f"  M6 {agg['m6'] * 100:5.1f} %  khớp {agg['match']}/{n}  theo fold {agg['succ_folds']}")
    y = np.array([s["pf"] for s in mbr])
    ys = np.array([s["success"] for s in mbr])
    p = np.array([oof_pf[id(s)] for s in mbr])
    q = np.array([oof_succ[id(s)] for s in mbr])
    base = np.array([s["prev_pf"] for s in mbr])
    met = dict(mae=float(np.abs(p - y).mean()), mae_prev=float(np.abs(base - y).mean()),
               mae_mean=float(np.abs(y.mean() - y).mean()), spearman=spearman(p, y),
               spearman_delta=spearman(p - base, y - base), auc_pf=auc(p, ys), auc_succ=auc(q, ys),
               auc_prev=auc(base, ys), n=len(mbr), n_succ=int(ys.sum()))
    print("\nSai số OOF:", json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in met.items()}))
    order = np.argsort(-imp)
    top = [(FEATURES[i], float(imp[i] / imp.sum())) for i in order[:20]]
    print("Độ quan trọng (gain, top 12):", ", ".join(f"{n} {v:.3f}" for n, v in top[:12]))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"eval_{a.nogls}.json"), "w", encoding="utf-8") as f:
        json.dump(dict(policies=summary, metrics=met, importance=top), f, ensure_ascii=False, indent=1)
    if a.fig:
        plot(y, p, ys, q, top, summary, a.nogls)
    if not a.no_export and a.policy.startswith("mix:"):
        lam = float(a.policy.split(":")[1])
        print(f"\nXuất mô hình mix (placed_frac + {lam} * P(success)):")
        for k in folds + [None]:
            tr = [s for s in samples if s["fold"] != k]
            export(train(tr, "reg", "pf"), "mix", "pf+success", os.path.join(
                MODEL_DIR, "retry_ai.json" if k is None else f"retry_ai_fold{k}.json"), tanso_order(tr),
                dict(lam=lam, booster_clf=train(tr, "clf", "success").dump_model(), nogls=a.nogls))
    elif not a.no_export:
        kind = "clf" if a.policy in ("succ", "fix") else "reg"
        label = {"succ": "success", "fix": "fixed"}.get(a.policy, "pf")
        print(f"\nXuất mô hình ({a.policy}):")
        for k in folds:
            tr = [s for s in samples if s["fold"] != k and (label != "fixed" or s["fixed"] is not None)]
            export(train(tr, kind, label), kind, label, os.path.join(MODEL_DIR, f"retry_ai_fold{k}.json"),
                   tanso_order(tr))
        export(train([s for s in samples if label != "fixed" or s["fixed"] is not None], kind, label), kind, label, os.path.join(MODEL_DIR, "retry_ai.json"), tanso_order(samples))


def plot(y, p, ys, q, top, summary, tag) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(FIG, exist_ok=True)
    fig, ax = plt.subplots(1, 3, figsize=(16, 4.8))
    ax[0].hexbin(y, p, gridsize=40, bins="log", cmap="Blues", mincnt=1)
    ax[0].plot([0, 1], [0, 1], color="#c0392b", lw=1)
    ax[0].set(xlabel="placed_frac thật", ylabel="placed_frac dự đoán (OOF)", title="Dự đoán so với thực tế")
    err = p - y
    ax[1].hist(err, bins=60, color="#4a7bb7")
    ax[1].set(xlabel="dự đoán − thật", ylabel="số lượt", title=f"Phân bố sai số (MAE {np.abs(err).mean():.3f})")
    names = [n for n, _ in top[:15]][::-1]
    ax[2].barh(names, [v for _, v in top[:15]][::-1], color="#4a7bb7")
    ax[2].set(title="Độ quan trọng đặc trưng (gain, mô hình placed_frac)", xlabel="tỉ lệ gain")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, f"retry_ai_model_{tag}.png"), dpi=110)
    plt.close(fig)
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
    pn = [k for k in ("ai_pf", "ai_succ", "ai_mix5", "tanso", "moi", "ngaunhien") if k in summary]
    ax[0].bar(pn, [summary[k]["success"] * 100 for k in pn], color=["#4a7bb7"] * 3 + ["#888"] * 3)
    for i, k in enumerate(pn):
        ax[0].text(i, summary[k]["success"] * 100, f"{summary[k]['success'] * 100:.2f}", ha="center", va="bottom")
    ax[0].set(ylabel="% lượt thành công (IPS, fold giữ lại)", title="Tỉ lệ thành công thật của nước được chọn")
    ax[1].bar(pn, [summary[k]["m1"] * 100 for k in pn], color="#e08e45", label="M1")
    ax[1].bar(pn, [summary[k]["m6"] * 100 for k in pn], bottom=[summary[k]["m1"] * 100 for k in pn],
              color="#59a14f", label="M6")
    ax[1].set(ylabel="% quyết định", title="Tỉ lệ chọn M1 / M6")
    ax[1].legend()
    for a_ in ax:
        a_.tick_params(axis="x", rotation=20)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, f"retry_ai_policies_{tag}.png"), dpi=110)
    plt.close(fig)
    print(f"hình: results/fig/retry_ai_model_{tag}.png, retry_ai_policies_{tag}.png")


if __name__ == "__main__":
    main()
