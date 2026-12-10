"""Huấn luyện LightGBM dự đoán số bộ n solver đạt được (thành phần AI "vai trò 1").

Cần nhóm phụ thuộc train:  uv sync --group train
Chạy (huấn luyện lại bằng TSV Kaggle mới chỉ cần đổi đường dẫn):
    uv run --group train python scripts/train_target.py results/kaggle_v1_1000x105s.tsv
    uv run --group train python scripts/train_target.py new.tsv --features results/features_1000.csv --target auto

TSV: cột file, n, n_ub, tỉ lệ dùng vải, thời gian, trạng thái (như scripts/benchmark.py --tsv).
Nhiều TSV → nhãn là trung bình n của các TSV.

Xuất: models/target_lgbm.json (mô hình đủ), models/target_lgbm_fold{k}.json (mô hình fold k,
huấn luyện KHÔNG có các file của fold k), models/folds.json (tên file → fold), và in bảng CV.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.features import STATIC_NAMES  # noqa: E402

TARGETS = ("ratio_ub", "ratio_il", "diff_il")
# t_il (thời gian) phụ thuộc máy: không dùng làm đặc trưng để mô hình chạy giống nhau trên mọi máy
RUNTIME_USED = ["n_il", "il_ratio"]


def load_labels(paths: list[str]) -> dict[str, float]:
    """Nhãn n theo tên file (trung bình nếu nhiều TSV); bỏ dòng lỗi/không OK."""
    acc: dict[str, list[float]] = {}
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for ln in f:
                c = ln.rstrip("\n").split("\t")
                if len(c) < 6 or c[5] != "OK":
                    continue
                acc.setdefault(c[0], []).append(float(c[1]))
    return {k: sum(v) / len(v) for k, v in acc.items()}


def to_y(target: str, n: np.ndarray, X: dict[str, np.ndarray]) -> np.ndarray:
    if target == "ratio_ub":
        return n / X["n_ub"]
    if target == "ratio_il":
        return n / X["n_il"]
    return n - X["n_il"]


def from_y(target: str, y: np.ndarray, X: dict[str, np.ndarray]) -> np.ndarray:
    if target == "ratio_ub":
        return y * X["n_ub"]
    if target == "ratio_il":
        return y * X["n_il"]
    return X["n_il"] + y


def metrics(pred: np.ndarray, n: np.ndarray) -> dict[str, float]:
    e = np.abs(pred - n)
    return {"MAE": float(e.mean()), "lt0.5": float((e < 0.5).mean()), "lt1": float((e < 1.0).mean()),
            "bias": float((pred - n).mean())}


def main() -> int:
    import lightgbm as lgb

    ap = argparse.ArgumentParser(description="Huấn luyện mô hình dự đoán số bộ")
    ap.add_argument("tsv", nargs="+", help="TSV kết quả (cùng định dạng kaggle_v1_1000x105s.tsv)")
    ap.add_argument("--features", default=os.path.join(ROOT, "results", "features_1000.csv"))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "models"))
    ap.add_argument("--target", default="auto", choices=("auto",) + TARGETS)
    ap.add_argument("--static-only", action="store_true", help="không dùng đặc trưng lúc chạy (n_il)")
    ap.add_argument("--trees", type=int, default=150)
    ap.add_argument("--leaves", type=int, default=7)
    ap.add_argument("--lr", type=float, default=0.05)
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()

    labels = load_labels(a.tsv)
    with open(a.features, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["file"] in labels and float(r["n_il"]) > 0]
    names = STATIC_NAMES + ([] if a.static_only else RUNTIME_USED)
    files = [r["file"] for r in rows]
    X = {k: np.array([float(r[k]) for r in rows]) for k in STATIC_NAMES + ["n_il", "il_ratio"]}
    n = np.array([labels[f] for f in files])
    M = np.stack([X[k] for k in names], axis=1)
    print(f"{len(rows)} file có nhãn + đặc trưng; {len(names)} đặc trưng")

    rng = np.random.default_rng(a.seed)
    fold = np.empty(len(rows), dtype=int)
    fold[rng.permutation(len(rows))] = np.arange(len(rows)) % a.folds
    params = dict(objective="regression_l1", num_leaves=a.leaves, learning_rate=a.lr, min_data_in_leaf=20,
                  feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0,
                  seed=a.seed, verbose=-1, deterministic=True, num_threads=1)

    def fit(idx: np.ndarray, target: str):
        ds = lgb.Dataset(M[idx], label=to_y(target, n[idx], {k: v[idx] for k, v in X.items()}),
                         feature_name=names, free_raw_data=False)
        return lgb.train(params, ds, num_boost_round=a.trees)

    # cross-validation cho mỗi cách chọn nhãn
    targets = TARGETS if a.target == "auto" else (a.target,)
    if a.static_only:
        targets = tuple(t for t in targets if t == "ratio_ub") or ("ratio_ub",)
    oof: dict[str, np.ndarray] = {}
    for t in targets:
        pred = np.zeros(len(rows))
        for k in range(a.folds):
            tr, te = fold != k, fold == k
            b = fit(np.where(tr)[0], t)
            pred[te] = from_y(t, b.predict(M[te]), {kk: v[te] for kk, v in X.items()})
        oof[t] = pred
    base_08 = np.floor(0.8 * X["n_ub"])
    print("\nCV 5-fold (chia theo file), sai số trên n:")
    print("| Cách | MAE | |sai| < 0,5 | |sai| < 1 | lệch tb |")
    print("|---|---|---|---|---|")
    table = {"int(0.8*n_ub)": metrics(base_08, n), "n_il": metrics(X["n_il"], n)}
    for t in targets:
        table[f"LGBM ({t})"] = metrics(oof[t], n)
    for k, m in table.items():
        print(f"| {k} | {m['MAE']:.3f} | {m['lt0.5']:.1%} | {m['lt1']:.1%} | {m['bias']:+.3f} |")
    best_t = min(targets, key=lambda t: table[f"LGBM ({t})"]["MAE"])
    print(f"\nChọn nhãn: {best_t}")

    # xuất mô hình đủ + mô hình theo fold
    os.makedirs(a.out_dir, exist_ok=True)
    ranges = {k: [float(X[k].min()), float(X[k].max())] for k in names}

    def save(b, path: str, extra: dict) -> None:
        spec = {"version": 1, "features": names, "target": best_t, "ranges": ranges,
                "bias": 0.0, "hi_margin": 1.0, "train_tsv": [os.path.basename(p) for p in a.tsv],
                "booster": b.dump_model(), **extra}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(spec, f, separators=(",", ":"))

    cv = {k: {kk: round(vv, 4) for kk, vv in m.items()} for k, m in table.items()}
    full = fit(np.arange(len(rows)), best_t)
    save(full, os.path.join(a.out_dir, "target_lgbm.json"), {"cv": cv})
    for k in range(a.folds):
        save(fit(np.where(fold != k)[0], best_t), os.path.join(a.out_dir, f"target_lgbm_fold{k}.json"),
             {"fold": k})
    with open(os.path.join(a.out_dir, "folds.json"), "w", encoding="utf-8") as f:
        json.dump({"n_folds": a.folds, "seed": a.seed, "folds": dict(zip(files, map(int, fold)))}, f, indent=0)
    imp = full.feature_importance("gain")
    print("\nĐộ quan trọng (gain, mô hình đủ):")
    for k, v in sorted(zip(names, imp), key=lambda kv: -kv[1]):
        print(f"  {k:20s} {v / imp.sum():.1%}")
    print(f"\nĐã lưu {a.out_dir}/target_lgbm.json, 5 mô hình fold, folds.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
