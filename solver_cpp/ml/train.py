#!/usr/bin/env python3
"""Huấn luyện 2 mô hình LightGBM từ dữ liệu của gen_data.py và xuất cây ra C++ (src/ml_trees.inc).

- rot: dự đoán tỉ lệ mảnh của một loại nằm ngang (cạnh dài dọc theo tấm vải) -> prior chọn góc xoay.
- cfg: dự đoán mức tăng mật độ của từng cấu hình so với "base" -> chọn cấu hình theo instance.

Tách tập theo số hiệu file set_i: i % 5 == 0 là holdout (chỉ để báo cáo),
i % 5 == 1 là valid (early stopping), còn lại là train.

Ví dụ:
    python solver_cpp/ml/train.py            # đọc ml/data/{rot,cfg}.jsonl, ghi src/ml_trees.inc
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import lightgbm as lgb
import numpy as np

HERE = Path(__file__).resolve().parent
TYPE_FEATURES = ["w_W", "h_W", "aspect", "rect", "compact", "convex", "area_set", "qty", "share", "w_setlen",
                 "h_maxh", "n_types", "pps", "circle"]
INST_FEATURES = ["n_types", "pps", "set_sheet", "n_ub", "mean_area", "max_area", "rect", "convex", "aspect",
                 "max_w", "max_h", "circles", "verts", "area_cv"]
CONFIGS = ["base", "fine", "coarse", "local", "patient"]  # khớp gen_data.CONFIGS và src/learned.cpp
DEFAULT_PH = 0.7  # prior cũ: 0.35 + 0.35 cho 0° và 180°


def split_of(index: int) -> str:
    """Gán file vào train / valid / holdout theo chỉ số."""
    return "holdout" if index % 5 == 0 else "valid" if index % 5 == 1 else "train"


def file_splits(names: list[str]) -> dict[str, str]:
    """Chia tập theo tên file (ổn định giữa 2 bộ dữ liệu)."""
    return {n: split_of(int(n.split("_")[1].split(".")[0])) for n in sorted(set(names))}


# ---------------------------------------------------------------- xuất cây ra C++

def flatten(model: lgb.Booster) -> tuple[list[tuple[int, float, int, int]], list[int]]:
    """Trải các cây LightGBM thành mảng nút (feature, threshold|leaf, left, right) và danh sách gốc."""
    nodes: list[tuple[int, float, int, int]] = []
    roots: list[int] = []

    def add(t: dict) -> int:
        k = len(nodes)
        if "leaf_value" in t:
            nodes.append((-1, float(t["leaf_value"]), -1, -1))
            return k
        if t.get("decision_type", "<=") != "<=" or t.get("missing_type", "None") not in ("None", "NaN"):
            raise ValueError("chỉ hỗ trợ split số dạng <= không xử lý giá trị thiếu đặc biệt")
        nodes.append((int(t["split_feature"]), float(t["threshold"]), -1, -1))
        left = add(t["left_child"])
        right = add(t["right_child"])
        nodes[k] = (nodes[k][0], nodes[k][1], left, right)
        return k

    for tree in model.dump_model()["tree_info"]:
        roots.append(add(tree["tree_structure"]))
    return nodes, roots


def eval_flat(nodes: list[tuple[int, float, int, int]], roots: list[int], x: np.ndarray) -> float:
    """Đánh giá đúng như code C++ (để kiểm tra bản xuất)."""
    s = 0.0
    for r in roots:
        k = r
        while nodes[k][0] >= 0:
            f, thr, left, right = nodes[k]
            k = left if x[f] <= thr else right
        s += nodes[k][1]
    return s


def emit(name: str, nodes: list[tuple[int, float, int, int]], roots: list[int], n_features: int) -> str:
    """Sinh khai báo mảng C++ cho một rừng cây (kèm số đặc trưng để C++ static_assert)."""
    body = ",\n".join(f"    {{{f}, {thr!r}, {l}, {r}}}" for f, thr, l, r in nodes)
    return (f"constexpr int k{name}NumFeatures = {n_features};\n"
            f"constexpr Node k{name}Nodes[] = {{\n{body}}};\n"
            f"constexpr int k{name}Roots[] = {{{', '.join(map(str, roots))}}};\n"
            f"constexpr int k{name}Trees = {len(roots)};\n")


def check_export(model: lgb.Booster, X: np.ndarray) -> None:
    """So dự đoán raw của LightGBM với bộ đánh giá phẳng; lệch là lỗi xuất."""
    nodes, roots = flatten(model)
    ref = model.predict(X, raw_score=True)
    got = np.array([eval_flat(nodes, roots, x) for x in X])
    err = float(np.max(np.abs(ref - got))) if len(X) else 0.0
    assert err < 1e-9, f"export mismatch {err}"


# ---------------------------------------------------------------- mô hình xoay

def rot_dataset(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, list[str]]:
    """Mỗi dòng: một loại mảnh có thể nằm cả ngang lẫn dọc; nhãn = tỉ lệ nằm ngang, trọng số = số mảnh."""
    X, y, w, files = [], [], [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        run = json.loads(line)
        for t in run["types"]:
            fit, cnt = t["fit"], t["cnt"]
            if t["f"][13] > 0.5 or not ((fit[0] or fit[2]) and (fit[1] or fit[3])) or sum(cnt) == 0:
                continue
            X.append(t["f"])
            y.append((cnt[0] + cnt[2]) / sum(cnt))
            w.append(sum(cnt))
            files.append(run["file"])
    return np.array(X), np.array(y), np.array(w, dtype=float), files


def logloss(y: np.ndarray, p: np.ndarray, w: np.ndarray) -> float:
    """Cross-entropy có trọng số với nhãn mềm."""
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(np.sum(w * -(y * np.log(p) + (1 - y) * np.log(1 - p))) / np.sum(w))


def train_rot(path: Path) -> tuple[lgb.Booster, dict]:
    """Huấn luyện prior xoay, in so sánh với prior hằng số trên holdout."""
    X, y, w, files = rot_dataset(path)
    sp = file_splits(files)
    m = {s: np.array([sp[f] == s for f in files]) for s in ("train", "valid", "holdout")}
    params = dict(objective="cross_entropy", learning_rate=0.05, num_leaves=15, min_data_in_leaf=40,
                  feature_fraction=0.9, bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, verbose=-1, seed=1,
                  deterministic=True, force_row_wise=True)
    dtr = lgb.Dataset(X[m["train"]], y[m["train"]], weight=w[m["train"]], feature_name=TYPE_FEATURES)
    dva = lgb.Dataset(X[m["valid"]], y[m["valid"]], weight=w[m["valid"]], reference=dtr)
    model = lgb.train(params, dtr, num_boost_round=600, valid_sets=[dva],
                      callbacks=[lgb.early_stopping(40, verbose=False)])
    h = m["holdout"]
    p_model = model.predict(X[h], num_iteration=model.best_iteration)
    mean_h = float(np.average(y[m["train"]], weights=w[m["train"]]))
    rep = {
        "rows": {s: int(v.sum()) for s, v in m.items()},
        "trees": model.best_iteration,
        "holdout_logloss": {
            "default_0.7": logloss(y[h], np.full(h.sum(), DEFAULT_PH), w[h]),
            f"const_{mean_h:.3f}": logloss(y[h], np.full(h.sum(), mean_h), w[h]),
            "lightgbm": logloss(y[h], p_model, w[h]),
        },
        "holdout_mean_label": float(np.average(y[h], weights=w[h])),
        "importance": dict(sorted(zip(TYPE_FEATURES, model.feature_importance("gain").round(1).tolist()),
                                  key=lambda kv: -kv[1])[:6]),
    }
    return model, rep


# ---------------------------------------------------------------- mô hình chọn cấu hình

def cfg_dataset(path: Path) -> tuple[dict[str, list[float]], dict[str, dict[str, float]]]:
    """Trả về (đặc trưng instance theo file, mức tăng mật độ trung bình theo seed của từng cấu hình so với base)."""
    dens: dict[tuple[str, str, int], float] = {}
    feats: dict[str, list[float]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        dens[(r["file"], r["cfg"], r["seed"])] = r["density"]
        if r["cfg"] == "base":  # đặc trưng tính với tiền xử lý mặc định, giống lúc solver chọn cấu hình
            feats[r["file"]] = r["inst"]
    gains: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for (f, c, s), d in dens.items():
        base = dens.get((f, "base", s))
        if base is not None:
            gains[f][c].append(d - base)
    mean = {f: {c: float(np.mean(v)) for c, v in g.items()} for f, g in gains.items()
            if len(g) == len(CONFIGS) and f in feats}
    return {f: feats[f] for f in mean}, mean


def cfg_matrix(files: list[str], feats: dict, gains: dict) -> tuple[np.ndarray, np.ndarray]:
    """Mỗi dòng = (đặc trưng instance + one-hot cấu hình), nhãn = mức tăng; bỏ base (luôn bằng 0)."""
    X, y = [], []
    for f in files:
        for ci, c in enumerate(CONFIGS[1:], start=1):
            X.append(feats[f] + [1.0 if j == ci else 0.0 for j in range(len(CONFIGS))])
            y.append(gains[f][c])
    return np.array(X), np.array(y)


def predict_gains(model: lgb.Booster, feat: list[float]) -> list[float]:
    """Mức tăng dự đoán cho từng cấu hình (base = 0)."""
    rows = [feat + [1.0 if j == ci else 0.0 for j in range(len(CONFIGS))] for ci in range(1, len(CONFIGS))]
    return [0.0] + model.predict(np.array(rows), num_iteration=model.best_iteration).tolist()


def train_cfg(path: Path, margin: float) -> tuple[lgb.Booster, dict, int, bool]:
    """Huấn luyện bộ chọn cấu hình.

    Chính sách: mặc định là cấu hình cố định tốt nhất trên train; mô hình chỉ được rời mặc định khi dự đoán
    hơn nó quá `margin`, và chỉ được bật nếu thắng cấu hình cố định trên valid. Holdout chỉ để báo cáo.
    Trả về (mô hình, báo cáo, chỉ số cấu hình mặc định, có dùng mô hình hay không).
    """
    feats, gains = cfg_dataset(path)
    sp = file_splits(list(feats))
    by = {s: [f for f in feats if sp[f] == s] for s in ("train", "valid", "holdout")}
    names = INST_FEATURES + [f"cfg_{c}" for c in CONFIGS]
    Xtr, ytr = cfg_matrix(by["train"], feats, gains)
    Xva, yva = cfg_matrix(by["valid"], feats, gains)
    params = dict(objective="regression", learning_rate=0.03, num_leaves=4, min_data_in_leaf=30,
                  feature_fraction=0.9, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0, verbose=-1, seed=1,
                  deterministic=True, force_row_wise=True)
    dtr = lgb.Dataset(Xtr, ytr, feature_name=names)
    dva = lgb.Dataset(Xva, yva, reference=dtr)
    model = lgb.train(params, dtr, num_boost_round=400, valid_sets=[dva],
                      callbacks=[lgb.early_stopping(40, verbose=False)])

    def policy_gain(files: list[str], pick) -> float:
        return float(np.mean([gains[f][CONFIGS[pick(f)]] for f in files])) if files else 0.0

    fixed = {c: policy_gain(by["train"], lambda f, i=i: i) for i, c in enumerate(CONFIGS)}
    default = max(range(len(CONFIGS)), key=lambda i: fixed[CONFIGS[i]])

    def ml_pick(f: str) -> int:  # giống choose_config trong src/learned.cpp
        g = predict_gains(model, feats[f])
        best = int(np.argmax(g))
        return best if g[best] > g[default] + margin else default

    def gain_on(split: str, pick) -> float:
        return round(policy_gain(by[split], pick), 5)

    use_model = gain_on("valid", ml_pick) > gain_on("valid", lambda f: default)
    final = ml_pick if use_model else (lambda f: default)
    picks = [CONFIGS[final(f)] for f in by["holdout"]]
    rep = {
        "files": {s: len(v) for s, v in by.items()},
        "trees": model.best_iteration,
        "train_mean_gain_fixed": {c: round(v, 5) for c, v in fixed.items()},
        "default": CONFIGS[default],
        "valid_mean_gain": {f"fixed_{CONFIGS[default]}": gain_on("valid", lambda f: default),
                            "lightgbm_over_default": gain_on("valid", ml_pick)},
        "use_model": use_model,
        "holdout_mean_gain": {
            "base": 0.0,
            f"fixed_{CONFIGS[default]}": gain_on("holdout", lambda f: default),
            "lightgbm_over_default": gain_on("holdout", ml_pick),
            "shipped_policy": gain_on("holdout", final),
            "oracle(noisy)": gain_on("holdout", lambda f: int(np.argmax([gains[f][c] for c in CONFIGS]))),
        },
        "holdout_pick_counts": {c: picks.count(c) for c in CONFIGS},
    }
    check_export(model, Xva)
    return model, rep, default, use_model


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, default=HERE / "data")
    ap.add_argument("--out", type=Path, default=HERE.parent / "src" / "ml_trees.inc")
    ap.add_argument("--margin", type=float, default=0.002, help="mức tăng dự đoán tối thiểu để rời cấu hình mặc định")
    ap.add_argument("--rot-only", action="store_true", help="chỉ huấn luyện mô hình xoay; bộ chọn cấu hình luôn ra base")
    a = ap.parse_args()

    rot_model, rot_rep = train_rot(a.data / "rot.jsonl")
    X, _, _, _ = rot_dataset(a.data / "rot.jsonl")
    check_export(rot_model, X[:500])
    print("rot:", json.dumps(rot_rep, indent=1))
    (HERE / "models").mkdir(exist_ok=True)
    rot_model.save_model(str(HERE / "models" / "rot.txt"), num_iteration=rot_model.best_iteration)
    rn, rr = flatten(rot_model)
    cn, cr, cfg_rep, default, use_model = [(-1, 0.0, -1, -1)], [0], {}, 0, False  # chưa có dữ liệu cfg: base
    if not a.rot_only:
        cfg_model, cfg_rep, default, use_model = train_cfg(a.data / "cfg.jsonl", a.margin)
        print("cfg:", json.dumps(cfg_rep, indent=1))
        cfg_model.save_model(str(HERE / "models" / "cfg.txt"), num_iteration=cfg_model.best_iteration)
        cn, cr = flatten(cfg_model)
    text = ("// Generated by solver_cpp/ml/train.py from ml/data/{rot,cfg}.jsonl (LightGBM). Do not edit.\n"
            f"// rot: P(long side along the sheet) per piece type, cross-entropy, {len(rr)} trees.\n"
            f"// cfg: density gain of each config over base, regression, {len(cr)} trees, margin {a.margin}.\n"
            f"constexpr double kCfgMargin = {a.margin!r};\n"
            f"constexpr int kCfgDefault = {default};  // best fixed config on train ({CONFIGS[default]})\n"
            f"constexpr bool kCfgUseModel = {'true' if use_model else 'false'};  // beat the default on valid\n"
            + emit("Rot", rn, rr, len(TYPE_FEATURES)) + emit("Cfg", cn, cr, len(INST_FEATURES) + len(CONFIGS)))
    a.out.write_text(text, encoding="utf-8", newline="\n")
    (HERE / "report.json").write_text(json.dumps({"rot": rot_rep, "cfg": cfg_rep}, indent=1), encoding="utf-8")
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
