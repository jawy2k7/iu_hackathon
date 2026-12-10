"""Dự đoán số bộ n bằng mô hình LightGBM đã xuất JSON, chỉ dùng Python thuần (không import lightgbm).

File mô hình (`models/target_lgbm.json`, do `scripts/train_target.py` tạo):
    {"version": 1, "features": [...], "target": "ratio_ub" | "ratio_il" | "diff_il",
     "ranges": {tên: [min, max]}, "bias": float, "hi_margin": float, "booster": booster.dump_model()}

An toàn: mọi lỗi (thiếu file, JSON hỏng, đặc trưng thiếu/NaN, nằm ngoài khoảng huấn luyện) → None,
solver dùng lại hành vi cũ.

Chạy thử:
    uv run python -m src.ml models/target_lgbm.json ../ITHackathon/train/set_000000.json 27
"""
from __future__ import annotations

import json
import math
import os
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, "models")
RANGE_SLACK = 0.10  # cho phép vượt khoảng [min, max] lúc huấn luyện 10% bề rộng khoảng


def _tree_value(node: dict[str, Any], x: list[float]) -> float:
    """Đi từ gốc tới lá của một cây (chỉ hỗ trợ phép chia số '<=', như mặc định của LightGBM)."""
    while "leaf_value" not in node:
        v = x[node["split_feature"]]
        mt = node.get("missing_type", "None")
        if math.isnan(v) and mt != "NaN":
            v = 0.0
        if (mt == "NaN" and math.isnan(v)) or (mt == "Zero" and abs(v) <= 1e-35):
            go_left = node.get("default_left", True)
        else:
            if node.get("decision_type", "<=") != "<=":
                raise ValueError("chỉ hỗ trợ phép chia '<='")
            go_left = v <= node["threshold"]
        node = node["left_child"] if go_left else node["right_child"]
    return float(node["leaf_value"])


class TargetModel:
    """Mô hình dự đoán n từ đặc trưng (đọc từ JSON)."""

    def __init__(self, spec: dict[str, Any]) -> None:
        self.features: list[str] = list(spec["features"])
        self.target: str = spec["target"]
        self.ranges: dict[str, list[float]] = spec.get("ranges", {})
        self.bias: float = float(spec.get("bias", 0.0))
        self.hi_margin: float = float(spec.get("hi_margin", 1.0))
        booster = spec["booster"]
        self.trees = [t["tree_structure"] for t in booster["tree_info"]]
        names = booster.get("feature_names")
        if names and list(names) != self.features:
            raise ValueError("thứ tự đặc trưng trong booster khác với 'features'")
        if self.target not in ("ratio_ub", "ratio_il", "diff_il"):
            raise ValueError(f"target lạ: {self.target}")

    @classmethod
    def load(cls, path: str) -> "TargetModel":
        with open(path, encoding="utf-8") as f:
            return cls(json.load(f))

    def raw(self, x: list[float]) -> float:
        """Điểm thô = tổng giá trị lá (giống booster.predict với objective hồi quy)."""
        return sum(_tree_value(t, x) for t in self.trees)

    def in_range(self, feats: dict[str, float]) -> bool:
        """Đặc trưng có nằm trong (khoảng huấn luyện ± 10%) không."""
        for name in self.features:
            lo, hi = self.ranges.get(name, (-math.inf, math.inf))
            slack = RANGE_SLACK * (hi - lo) + 1e-9
            if not (lo - slack <= feats[name] <= hi + slack):
                return False
        return True

    def predict_n(self, feats: dict[str, float]) -> float | None:
        """Số bộ dự đoán n̂ (số thực), hoặc None nếu không dùng được (thiếu/NaN/ngoài khoảng)."""
        try:
            x = [float(feats[k]) for k in self.features]
        except (KeyError, TypeError, ValueError):
            return None
        if not all(math.isfinite(v) for v in x) or not self.in_range(feats):
            return None
        y = self.raw(x)
        if self.target == "ratio_ub":
            n = y * feats["n_ub"]
        elif self.target == "ratio_il":
            n = y * feats["n_il"]
        else:
            n = feats["n_il"] + y
        return n if math.isfinite(n) else None


def model_path(input_path: str | None = None, oof: bool = False, model_dir: str | None = None) -> str | None:
    """Chọn file mô hình. oof=True: mô hình của fold KHÔNG chứa file input (tra models/folds.json).

    Trả về None nếu chế độ oof mà không tra được fold (file không có trong tập huấn luyện thì
    dùng mô hình đầy đủ, vì không có rò rỉ).
    """
    model_dir = model_dir or MODEL_DIR
    if not oof:
        return os.path.join(model_dir, "target_lgbm.json")
    name = os.path.splitext(os.path.basename(input_path or ""))[0]
    with open(os.path.join(model_dir, "folds.json"), encoding="utf-8") as f:
        folds = json.load(f)
    k = folds.get("folds", folds).get(name)
    if k is None:
        return os.path.join(model_dir, "target_lgbm.json")
    return os.path.join(model_dir, f"target_lgbm_fold{int(k)}.json")


if __name__ == "__main__":
    import sys
    import time

    from src.features import runtime_features, static_features
    from src.io_json import read_problem

    m = TargetModel.load(sys.argv[1])
    _, L, W, types = read_problem(sys.argv[2])
    f = runtime_features(static_features(L, W, types), int(sys.argv[3]), 5.0)
    t0 = time.perf_counter()
    nh = m.predict_n(f)
    print(f"n̂ = {nh}  ({(time.perf_counter() - t0) * 1000:.2f} ms)")
