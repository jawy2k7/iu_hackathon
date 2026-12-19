"""Kiểm thử đơn vị và tích hợp cho Mở rộng 1 (MR1 — nhiều tấm vải)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from scripts.ext.make_multi import make_multi_problem
from scripts.ext.mr2_to_mr1 import build_mr1_from_mr2, parse_remnant_spec, sheets_from_mr2_reports
from src.ext.multi_bounds import multi_upper_bounds
from src.ext.multi_sheet import solve_multi
from src.ext.multi_verifier import SAFE_GAP_MR1, load_multi_problem, verify_multi
from src.placer import warmup
from src.verifier import verify


def setUpModule() -> None:
    """Biên dịch sẵn Numba trước khi chạy test để ngân sách thời gian nhỏ không bị hụt do cold-start."""
    warmup()


def _rect(w: float, h: float) -> list[list[float]]:
    return [[0.0, 0.0], [w, 0.0], [w, h], [0.0, h]]


def _n5_problem(s2_len: float = 700.0, b_len: float = 300.0, split_sets: bool = True) -> dict:
    """Ví dụ tính tay N5 (mo-rong-1-nhieu-tam.md mục 2.3)."""
    return {
        "sheets": [
            {"id": "S1", "L": 1300.0, "W": 1000.0},
            {"id": "S2", "L": s2_len, "W": 1000.0},
        ],
        "split_sets": split_sets,
        "pieces": [
            {"id": "A", "quantity": 1, "vertices": _rect(600.0, 1000.0)},
            {"id": "B", "quantity": 1, "vertices": _rect(b_len, 1000.0)},
        ],
    }


class TestMultiVerifierAndBounds(unittest.TestCase):
    def test_n5_bounds_exact(self) -> None:
        inp = _n5_problem()
        sheets, _, _, types_dict = load_multi_problem(inp)
        b = multi_upper_bounds(sheets, list(types_dict.values()))
        self.assertTrue(b.feasible_types)
        self.assertEqual(b.ub_nosplit, 1)
        self.assertEqual(b.ub_split, 2)
        self.assertLessEqual(b.ub_area_split - b.ub_area_nosplit, len(sheets) - 1)

    def test_n5_infeasible_piece_zero_bound(self) -> None:
        inp = {
            "sheets": [
                {"id": "S1", "L": 500.0, "W": 500.0},
                {"id": "S2", "L": 400.0, "W": 400.0},
            ],
            "pieces": [
                {"id": "BIG", "quantity": 1, "vertices": _rect(600.0, 600.0)},
            ],
        }
        sheets, _, _, types_dict = load_multi_problem(inp)
        b = multi_upper_bounds(sheets, list(types_dict.values()))
        self.assertFalse(b.feasible_types)
        self.assertEqual(b.ub_split, 0)
        self.assertEqual(b.ub_nosplit, 0)

    def test_verifier_valid_split_and_cross_sheet_same_coords(self) -> None:
        inp = _n5_problem(split_sets=True)
        # Hai mảnh đặt ở cùng tọa độ (0,0) nhưng trên 2 tấm khác nhau -> HỢP LỆ!
        out = {
            "placements": [
                {"set_id": 1, "piece_id": "A", "sheet": "S1", "vertices": [[0, 0], [600, 0], [600, 1000], [0, 1000]]},
                {"set_id": 2, "piece_id": "A", "sheet": "S1", "vertices": [[601.1, 0], [1201.1, 0], [1201.1, 1000], [601.1, 1000]]},
                {"set_id": 1, "piece_id": "B", "sheet": "S2", "vertices": [[0, 0], [300, 0], [300, 1000], [0, 1000]]},
                {"set_id": 2, "piece_id": "B", "sheet": "S2", "vertices": [[301.1, 0], [601.1, 0], [601.1, 1000], [301.1, 1000]]},
            ]
        }
        rep = verify_multi(inp, out, gap=SAFE_GAP_MR1)
        self.assertTrue(rep["valid"], rep["errors"])
        self.assertEqual(rep["n"], 2)
        self.assertEqual(rep["split_count"], 2)
        self.assertEqual(rep["unsplit_count"], 0)
        self.assertEqual(rep["num_sheets_used"], 2)

        # Cùng lời giải đó nhưng split_sets=False -> PHẢI BÁO LỖI split_forbidden
        rep_no = verify_multi(inp, out, gap=SAFE_GAP_MR1, split_sets=False)
        self.assertFalse(rep_no["valid"])
        codes = {e["code"] for e in rep_no["errors"]}
        self.assertIn("split_forbidden", codes)

    def test_verifier_enforces_1_0005_gap_and_catches_errors(self) -> None:
        inp = _n5_problem(split_sets=True)
        # Khe chỉ 1.0002 mm < 1.0005 mm -> PHẢI FAIL ở biên 1.0005 mm
        out_tight = {
            "placements": [
                {"set_id": 1, "piece_id": "A", "sheet": "S1", "vertices": [[0, 0], [600, 0], [600, 1000], [0, 1000]]},
                {"set_id": 1, "piece_id": "B", "sheet": "S1", "vertices": [[601.0002, 0], [901.0002, 0], [901.0002, 1000], [601.0002, 1000]]},
            ]
        }
        rep = verify_multi(inp, out_tight, gap=SAFE_GAP_MR1)
        self.assertFalse(rep["valid"])
        self.assertIn("gap", {e["code"] for e in rep["errors"]})

        # Mảnh lẻ chưa đủ bộ -> PHẢI FAIL incomplete_set
        out_orphan = {
            "placements": [
                {"set_id": 1, "piece_id": "A", "sheet": "S1", "vertices": [[0, 0], [600, 0], [600, 1000], [0, 1000]]},
                {"set_id": 1, "piece_id": "B", "sheet": "S2", "vertices": [[0, 0], [300, 0], [300, 1000], [0, 1000]]},
                {"set_id": 2, "piece_id": "A", "sheet": "S1", "vertices": [[602, 0], [1202, 0], [1202, 1000], [602, 1000]]},
            ]
        }
        rep_o = verify_multi(inp, out_orphan, gap=SAFE_GAP_MR1)
        self.assertFalse(rep_o["valid"])
        self.assertIn("incomplete_set", {e["code"] for e in rep_o["errors"]})

        # Tấm không tồn tại -> PHẢI FAIL unknown_sheet
        out_bad_sh = {
            "placements": [
                {"set_id": 1, "piece_id": "A", "sheet": "S99", "vertices": [[0, 0], [600, 0], [600, 1000], [0, 1000]]},
                {"set_id": 1, "piece_id": "B", "sheet": "S2", "vertices": [[0, 0], [300, 0], [300, 1000], [0, 1000]]},
            ]
        }
        rep_sh = verify_multi(inp, out_bad_sh, gap=SAFE_GAP_MR1)
        self.assertFalse(rep_sh["valid"])
        self.assertIn("unknown_sheet", {e["code"] for e in rep_sh["errors"]})


class TestMultiSolverCore(unittest.TestCase):
    def test_n5_solver_split_vs_nosplit(self) -> None:
        inp = _n5_problem()
        pls_no, rep_no, _ = solve_multi(inp, time_budget=3.0, split_sets=False, backend="py")
        self.assertTrue(rep_no["valid"], rep_no["errors"])
        self.assertEqual(rep_no["n"], 1)
        self.assertEqual(rep_no["split_count"], 0)

        pls_sp, rep_sp, _ = solve_multi(inp, time_budget=4.0, split_sets=True, backend="py", use_step_d=True)
        self.assertTrue(rep_sp["valid"], rep_sp["errors"])
        self.assertEqual(rep_sp["n"], 2)

    def test_step_d_breaks_remnant_trap(self) -> None:
        """Bẫy khúc tồn: A (600×1000) KHÔNG lọt S2 (590×1000), B (290×1000) lọt S2.
        Bước A đặt A+B vào S1 (dư 409 < 600) nên Bước B bị kẹt ở n=1;
        Bước D xếp lại A+A vào S1 và B+B vào S2 -> đạt n=2 (= cận trên)!
        """
        inp = _n5_problem(s2_len=590.0, b_len=290.0, split_sets=True)
        _, rep_b, _ = solve_multi(
            inp, time_budget=3.0, split_sets=True, backend="py", step_b_mode="basic", use_step_d=False
        )
        self.assertTrue(rep_b["valid"])
        self.assertEqual(rep_b["n"], 1)

        _, rep_d, meta_d = solve_multi(
            inp, time_budget=4.0, split_sets=True, backend="py", step_b_mode="improved", use_step_d=True
        )
        self.assertTrue(rep_d["valid"], rep_d["errors"])
        self.assertEqual(rep_d["n"], 2)
        self.assertTrue(meta_d["step_d_used"])

    def test_w_gt_l_sheet_rotation_rigid_no_flip(self) -> None:
        """Tấm có W > L (khổ lớn hơn chiều dài) phải xoay cứng +90° hợp lệ, không lật gương."""
        inp = {
            "sheets": [
                {"id": "TALL1", "L": 800.0, "W": 1500.0},
                {"id": "TALL2", "L": 600.0, "W": 1200.0},
            ],
            "split_sets": True,
            "pieces": [
                # Hình chữ L bất đối xứng (nếu lật gương sẽ bị verifier phát hiện ngay!)
                {"id": "L1", "quantity": 1, "vertices": [[0, 0], [400, 0], [400, 120], [150, 120], [150, 350], [0, 350]]},
                {"id": "C1", "quantity": 1, "radius": 110.0},
            ],
        }
        pls, rep, _ = solve_multi(inp, time_budget=4.0, backend="py")
        self.assertTrue(rep["valid"], rep["errors"])
        self.assertGreaterEqual(rep["n"], 5)
        self.assertGreater(len(pls), 0)

    def test_q3_order_mode_minimizes_used_sheet_area(self) -> None:
        """Chế độ đơn hàng D=2 bộ: phải chọn khúc tồn nhỏ (S2+S3) thay vì mở tấm lớn 6000×1500."""
        inp = {
            "sheets": [
                {"id": "BIG", "L": 6000.0, "W": 1500.0},
                {"id": "REM1", "L": 900.0, "W": 1000.0},
                {"id": "REM2", "L": 900.0, "W": 1000.0},
            ],
            "split_sets": True,
            "target_sets": 2,
            "pieces": [
                {"id": "P1", "quantity": 1, "vertices": _rect(400.0, 450.0)},
                {"id": "P2", "quantity": 1, "vertices": _rect(300.0, 400.0)},
            ],
        }
        _, rep, _ = solve_multi(inp, time_budget=4.0, backend="py")
        self.assertTrue(rep["valid"], rep["errors"])
        self.assertEqual(rep["n"], 2)
        self.assertNotIn("BIG", rep["sheets_used"])
        self.assertLessEqual(rep["used_sheet_area"], 1_800_000.0)

    def test_cpp_backend_passes_1_0005_and_preload_bridge(self) -> None:
        """Backend C++ (--gap 1.0005) + cầu nạp vào Bước B phải pass 100% ở biên 1.0005 mm."""
        train_candidates = [
            os.path.join(os.path.dirname(ROOT), "ITHackathon", "train", "set_000000.json"),
            os.path.join(ROOT, "dataset", "train", "set_000000.json"),
        ]
        train_file = next((p for p in train_candidates if os.path.isfile(p)), "")
        if not train_file:
            self.skipTest("Không có file train set_000000.json")
        with open(train_file, encoding="utf-8") as f:
            base = json.load(f)
        prob = make_multi_problem(base, "S2", "set_000000", seed=20261217)
        pls, rep, meta = solve_multi(prob, time_budget=6.0, backend="auto", threads=2, gap=SAFE_GAP_MR1)
        self.assertTrue(rep["valid"], rep["errors"])
        self.assertEqual(meta["backend_used"], "cpp")
        self.assertGreaterEqual(rep["n"], meta["n_step_a"])
        self.assertGreater(rep["n"], 30)
        if rep["min_gap"] is not None:
            self.assertGreaterEqual(rep["min_gap"], SAFE_GAP_MR1 - 1e-6)


class TestLevel3IntegrationAndBridge(unittest.TestCase):
    def test_solve_py_cli_multi_and_single_backward_compat(self) -> None:
        """solve.py phải chạy được cả input MR1 ('sheets') lẫn input 1 tấm cũ không đổi hành vi."""
        py = sys.executable
        with tempfile.TemporaryDirectory() as td:
            # 1. Đề MR1 qua solve.py
            mr1_in = os.path.join(td, "mr1.json")
            mr1_out = os.path.join(td, "mr1_out.json")
            prob = _n5_problem()
            with open(mr1_in, "w", encoding="utf-8") as f:
                json.dump(prob, f)
            r1 = subprocess.run(
                [py, os.path.join(ROOT, "solve.py"), mr1_in, mr1_out, "--time", "8", "--cpp", "tat"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr)
            with open(mr1_out, encoding="utf-8") as f:
                out_obj = json.load(f)
            rep = verify_multi(prob, out_obj, gap=SAFE_GAP_MR1)
            self.assertTrue(rep["valid"], rep["errors"])
            self.assertEqual(rep["n"], 2)

            # 2. Đề 1 tấm gốc qua solve.py (không có 'sheets') -> vẫn chạy luồng cũ bình thường
            s_in = os.path.join(td, "single.json")
            s_out = os.path.join(td, "single_out.json")
            single_prob = {
                "L": 1000.0,
                "W": 600.0,
                "pieces": [{"id": "R1", "quantity": 1, "vertices": _rect(200.0, 200.0)}],
            }
            with open(s_in, "w", encoding="utf-8") as f:
                json.dump(single_prob, f)
            r2 = subprocess.run(
                [py, os.path.join(ROOT, "solve.py"), s_in, s_out, "--time", "8", "--cpp", "tat", "--ml", "off"],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr)
            with open(s_out, encoding="utf-8") as f:
                s_out_obj = json.load(f)
            s_rep = verify(single_prob, s_out_obj, gap=1.0001)
            self.assertTrue(s_rep["valid"], s_rep["errors"])
            self.assertGreaterEqual(s_rep["n"], 8)
            # Đầu ra 1 tấm gốc KHÔNG tự thêm khóa 'sheet'
            self.assertNotIn("sheet", s_out_obj["placements"][0])

    def test_mr2_to_mr1_bridge(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            r1 = os.path.join(td, "r1.json")
            r2 = os.path.join(td, "r2.json")
            with open(r1, "w", encoding="utf-8") as f:
                json.dump({"status": "ok", "sets": 5, "length": 4700.0, "leftover": 1300.0, "W": 1000.0}, f)
            with open(r2, "w", encoding="utf-8") as f:
                json.dump({"status": "ok", "sets": 8, "length": 5300.0, "leftover": 700.0, "W": 1000.0}, f)
            sh = sheets_from_mr2_reports([r1, r2])
            self.assertEqual(len(sh), 2)
            self.assertEqual(sh[0]["L"], 1300.0)
            self.assertEqual(sh[1]["L"], 700.0)

            sh2 = parse_remnant_spec("1300x1000,700x1000")
            self.assertEqual(len(sh2), 2)
            base_pieces = {"pieces": _n5_problem()["pieces"]}
            mr1 = build_mr1_from_mr2(base_pieces, sh, split_sets=True)
            # 8.0s allows first-run Numba JIT compilation on a clean checkout; early-stops immediately at n==2
            _, rep, _ = solve_multi(mr1, time_budget=8.0, backend="py")
            self.assertTrue(rep["valid"], rep["errors"])
            self.assertEqual(rep["n"], 2)


if __name__ == "__main__":
    unittest.main()
