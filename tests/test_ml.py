"""Test cho src/features.py, src/ml.py và cách solver dùng mô hình (chạy: uv run python -m unittest discover -s tests)."""
from __future__ import annotations

import json
import math
import os
import tempfile
import time
import unittest

from src.features import RUNTIME_NAMES, STATIC_NAMES, runtime_features, static_features
from src.io_json import read_problem, to_placements
from src.ml import TargetModel, model_path
from src.placer import ml_target, solve_layout
from src.timer import Deadline
from src.verifier import load_problem, verify

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MODEL = os.path.join(ROOT, "models", "target_lgbm.json")
TRAIN = os.path.join(ROOT, "..", "ITHackathon", "train")

# mô hình 1 cây viết tay: n_il <= 10 → 0,5 ; ngược lại → 1,5 (nhãn diff_il)
TINY = {"version": 1, "features": ["n_ub", "n_il"], "target": "diff_il",
        "ranges": {"n_ub": [5, 50], "n_il": [1, 40]},
        "booster": {"feature_names": ["n_ub", "n_il"], "tree_info": [{"tree_structure": {
            "split_feature": 1, "threshold": 10.0, "decision_type": "<=", "default_left": True,
            "missing_type": "None", "left_child": {"leaf_value": 0.5}, "right_child": {"leaf_value": 1.5}}}]}}


class TestFeatures(unittest.TestCase):
    def test_static_fast_and_complete(self) -> None:
        """Mọi đặc trưng có mặt, hữu hạn, và tính < 50 ms (kể cả 256 đỉnh, 30 loại, hình tròn)."""
        for name in ("s01_circles_only.json", "s08_poly256.json", "s09_max_types.json", "s14_huge_plus_sand.json"):
            _, L, W, types = read_problem(os.path.join(HERE, "stress", name))
            t0 = time.perf_counter()
            f = static_features(L, W, types)
            self.assertLess(time.perf_counter() - t0, 0.05, name)
            self.assertEqual(sorted(f), sorted(STATIC_NAMES))
            self.assertTrue(all(math.isfinite(v) for v in f.values()), name)
            g = runtime_features(f, 3, 1.0)
            self.assertEqual(sorted(g), sorted(STATIC_NAMES + RUNTIME_NAMES))


class TestModel(unittest.TestCase):
    def test_tiny_tree(self) -> None:
        m = TargetModel(TINY)
        self.assertAlmostEqual(m.predict_n({"n_ub": 20, "n_il": 8}), 8.5)
        self.assertAlmostEqual(m.predict_n({"n_ub": 20, "n_il": 12}), 13.5)
        self.assertIsNone(m.predict_n({"n_ub": 20}))                   # thiếu đặc trưng
        self.assertIsNone(m.predict_n({"n_ub": 20, "n_il": math.nan}))  # NaN
        self.assertIsNone(m.predict_n({"n_ub": 1000, "n_il": 12}))     # ngoài khoảng huấn luyện

    def test_ml_target(self) -> None:
        self.assertEqual(ml_target(20.4, 15, 30), (20, 22))
        self.assertEqual(ml_target(10.0, 15, 30), (16, 16))   # n̂ < best_n: nhắm best_n + 1
        self.assertEqual(ml_target(99.0, 15, 30), (30, 30))   # kẹp ở cận trên
        self.assertIsNone(ml_target(math.inf, 15, 30))
        self.assertIsNone(ml_target(None, 15, 30))
        self.assertIsNone(ml_target(20.0, 30, 30))

    def test_bad_model_file_falls_back(self) -> None:
        """Thiếu file / JSON hỏng → make_predictor trả None (solver chạy như cũ)."""
        from solve import make_predictor
        _, L, W, types = read_problem(os.path.join(HERE, "stress", "s05_rect_n2.json"))
        with tempfile.TemporaryDirectory() as d:
            import src.ml as ml
            old = ml.MODEL_DIR
            try:
                ml.MODEL_DIR = d  # thư mục rỗng: không có mô hình
                self.assertIsNone(make_predictor("x.json", L, W, types))
                with open(os.path.join(d, "target_lgbm.json"), "w") as f:
                    f.write("{hỏng")
                self.assertIsNone(make_predictor("x.json", L, W, types))
                self.assertIsNone(make_predictor("x.json", L, W, types, oof=True))  # thiếu folds.json
            finally:
                ml.MODEL_DIR = old

    @unittest.skipUnless(os.path.exists(MODEL), "chưa có models/target_lgbm.json")
    def test_real_model_fast(self) -> None:
        """Mô hình thật: dự đoán < 10 ms, đề hình tròn (ngoài khoảng huấn luyện) → None."""
        m = TargetModel.load(MODEL)
        p = os.path.join(TRAIN, "set_000000.json")
        if os.path.exists(p):
            _, L, W, types = read_problem(p)
            f = runtime_features(static_features(L, W, types), 27, 5.0)
            m.predict_n(f)
            t0 = time.perf_counter()
            nh = m.predict_n(f)
            self.assertLess(time.perf_counter() - t0, 0.010)
            self.assertTrue(nh is not None and 15 < nh < 40, nh)
        _, L, W, types = read_problem(os.path.join(HERE, "stress", "s01_circles_only.json"))
        self.assertIsNone(m.predict_n(runtime_features(static_features(L, W, types), 190, 5.0)))

    @unittest.skipUnless(os.path.exists(os.path.join(ROOT, "models", "folds.json")), "chưa có folds.json")
    def test_oof_path(self) -> None:
        with open(os.path.join(ROOT, "models", "folds.json")) as f:
            folds = json.load(f)["folds"]
        name, k = next(iter(folds.items()))
        self.assertTrue(model_path(f"/x/{name}.json", oof=True).endswith(f"target_lgbm_fold{k}.json"))
        self.assertTrue(model_path("/x/khong_co.json", oof=True).endswith("target_lgbm.json"))

    def test_matches_lightgbm(self) -> None:
        """src/ml.py cho cùng kết quả với booster.predict (bỏ qua nếu chưa cài lightgbm)."""
        try:
            import lightgbm as lgb
            import numpy as np
        except ImportError:
            self.skipTest("chưa cài lightgbm (uv sync --group train)")
        rng = np.random.default_rng(0)
        X = rng.normal(size=(400, 4))
        X[rng.random(X.shape) < 0.05] = 0.0
        y = X[:, 0] * 2 + np.sin(X[:, 1]) + rng.normal(scale=0.1, size=400)
        names = ["n_ub", "n_il", "c", "d"]
        b = lgb.train(dict(objective="regression_l1", num_leaves=7, verbose=-1, seed=0),
                      lgb.Dataset(X, label=y, feature_name=names), num_boost_round=50)
        spec = {"version": 1, "features": names, "target": "diff_il", "ranges": {}, "booster": b.dump_model()}
        m = TargetModel(spec)
        ref = b.predict(X)
        for row, r in zip(X, ref):
            self.assertAlmostEqual(m.raw([float(v) for v in row]), float(r), places=9)


class TestSolverWithPredict(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from src.placer import warmup
        warmup()

    def _solve(self, predict, seconds: float = 4.0) -> tuple[int, bool]:
        with open(os.path.join(HERE, "stress", "s10_concave_LTU_star.json"), encoding="utf-8") as f:
            inp = json.load(f)
        L, W, types = load_problem(inp)
        types = list(types.values())
        n, layout = solve_layout(L, W, types, Deadline(seconds), predict=predict)
        rep = verify(inp, {"placements": to_placements(types, layout)}, gap=1.0005)
        return n, rep["valid"]

    def test_predict_errors_fall_back(self) -> None:
        """predict ném lỗi / trả NaN / trả số rất lớn: solver vẫn ra nghiệm hợp lệ, n > 0."""
        def boom(n_il, t_il):
            raise RuntimeError("lỗi giả")
        for pred in (boom, lambda n, t: math.nan, lambda n, t: None, lambda n, t: 1e9, lambda n, t: -5.0):
            n, ok = self._solve(pred)
            self.assertTrue(ok)
            self.assertGreater(n, 0)


if __name__ == "__main__":
    unittest.main()
