"""Test cho src/retry_ai.py: dịch cây LightGBM sang Python khớp với booster.predict; lỗi nạp mô hình thì ném ngoại lệ."""
from __future__ import annotations

import math
import os
import unittest

import numpy as np

from src.retry_ai import FEATURES, MoveModel, make_policy, move_feats

HERE = os.path.dirname(os.path.abspath(__file__))
TRAIN = os.path.join(HERE, "..", "..", "ITHackathon", "train", "set_000058.json")
try:
    import lightgbm as lgb
except ImportError:  # môi trường chạy không cài lightgbm (nhóm train)
    lgb = None


class TestRetryAI(unittest.TestCase):
    @unittest.skipIf(lgb is None, "không có lightgbm")
    def test_codegen_matches_lightgbm(self) -> None:
        rng = np.random.default_rng(0)
        X = rng.normal(size=(400, len(FEATURES)))
        X[rng.random(X.shape) < 0.05] = np.nan
        y = np.nan_to_num(X[:, 0]) * 0.3 + np.nan_to_num(X[:, 5]) ** 2 + rng.normal(size=400) * 0.1
        for obj, lab in (("regression", y), ("binary", (y > 0.5).astype(float))):
            b = lgb.train(dict(objective=obj, num_leaves=7, verbose=-1, min_data_in_leaf=10),
                          lgb.Dataset(X, lab, feature_name=list(FEATURES)), 30)
            m = MoveModel(dict(kind="clf" if obj == "binary" else "reg", features=list(FEATURES), booster=b.dump_model()))
            ref = b.predict(X[:50])
            got = [m.score(dict(zip(FEATURES, row))) for row in X[:50]]
            self.assertTrue(np.allclose(ref, got, atol=1e-9), obj)

    def test_move_feats(self) -> None:
        f = move_feats("M1", 2, (2, 0, 1), 2, 2, None, 0)
        self.assertEqual((f["is_M1"], f["new_pos_rel"], f["dpos_rel"]), (1.0, 0.0, -1.0))
        g = move_feats("M6", 2, (0, 1, 2), 2, 2, 1, 0)
        self.assertEqual((g["is_M6"], g["new_ang"]), (1.0, 1.0))

    @unittest.skipUnless(os.path.exists(TRAIN), "không có dataset")
    def test_missing_model_raises(self) -> None:
        from src.io_json import read_problem
        _, L, W, types = read_problem(TRAIN)
        with self.assertRaises(Exception):
            make_policy("ai", TRAIN, L, W, types, model_dir="/khong/co")


if __name__ == "__main__":
    unittest.main()
