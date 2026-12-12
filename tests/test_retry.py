"""Test cho src/retry.py và chế độ --retry moi/khampha (chạy: uv run --with pytest python -m pytest -q)."""
from __future__ import annotations

import os
import random
import unittest

from src.io_json import read_problem, to_placements
from src.placer import CONFIGS, blf_phase, prepare, with_alt_angles
from src.retry import State, choose_move, first_fail, move_candidates
from src.timer import Deadline
from src.verifier import load_problem, verify

HERE = os.path.dirname(os.path.abspath(__file__))
STRESS = os.path.join(HERE, "stress")
TRAIN = os.path.join(HERE, "..", "..", "ITHackathon", "train", "set_000058.json")


class TestMoves(unittest.TestCase):
    def test_moves(self) -> None:
        st = State((0, 1, 2), (True, False, False))
        c = move_candidates(st, 2, [3.0, 2.0, 1.0], [True, False, False], set(), random.Random(0))
        self.assertEqual(c["M1"][1].order, (2, 0, 1))
        self.assertEqual(c["M2"][1].order, (0, 2, 1))
        self.assertNotIn("M4", c)  # loại hỏng (2) không có cặp
        c4 = move_candidates(st, 0, [3.0, 2.0, 1.0], [True, False, False], set(), random.Random(0))
        self.assertEqual(c4["M4"][1].flags, (False, False, False))
        self.assertNotIn("M1", c4)  # loại hỏng đã đứng đầu

    def test_never_returns_tried(self) -> None:
        st = State((0, 1), (False, False))
        tried = {st, State((1, 0), (False, False))}
        self.assertEqual(move_candidates(st, 1, [2.0, 1.0], [False, False], tried, random.Random(0)), {})
        self.assertIsNone(choose_move({}, "moi", random.Random(0)))

    def test_m6(self) -> None:
        """M6 đảo tập góc của loại hỏng, giữ nguyên thứ tự/cặp; các nước khác giữ nguyên ang."""
        st = State((0, 1, 2), (False,) * 3, ang=(0, 0, 0))
        c = move_candidates(st, 1, [3.0, 2.0, 1.0], [False] * 3, {st}, random.Random(0), can_ang=[True, True, False])
        self.assertEqual(c["M6"][1], State((0, 1, 2), (False,) * 3, ang=(0, 1, 0)))
        self.assertEqual(c["M1"][1].ang, (0, 0, 0))
        c2 = move_candidates(st, 2, [3.0, 2.0, 1.0], [False] * 3, {st}, random.Random(0), can_ang=[True, True, False])
        self.assertNotIn("M6", c2)  # loại 2 không có tập góc thứ hai
        c3 = move_candidates(State((0, 1), (False,) * 2), 1, [2.0, 1.0], [False] * 2, set(), random.Random(0), can_ang=[True] * 2)
        self.assertNotIn("M6", c3)  # ang rỗng = tắt M6
        # trạng thái đã thử (tính cả ang) không được sinh lại
        c4 = move_candidates(st, 1, [3.0, 2.0, 1.0], [False] * 3, {st, c["M6"][1]}, random.Random(0), can_ang=[True] * 3)
        self.assertNotIn("M6", c4)

    def test_policy_order_and_first_fail(self) -> None:
        st = State((0, 1, 2), (True, True, True))
        c = move_candidates(st, 2, [3.0, 2.0, 1.0], [True] * 3, set(), random.Random(0))
        self.assertEqual(choose_move(c, "moi", random.Random(0))[0], "M1")
        self.assertEqual(first_fail((1, 0), [5, 3], [5, 4]), 1)


@unittest.skipUnless(os.path.exists(TRAIN), "không có dataset")
class TestRetryRun(unittest.TestCase):
    def run_mode(self, name: str, mode: str, secs: float = 25.0, m6: bool = False, policy=None):
        inp, L, W, types = read_problem(TRAIN)
        p = prepare(L, W, types)
        if m6:
            p = with_alt_angles(p, L, W, types, 1.001, 0.2, True, 100.0)
            self.assertIsNotNone(p.alt_groups)
        dl = Deadline(secs)
        log: list[dict] = []
        r = blf_phase(p, L, W, types, CONFIGS["goc"], dl, dl, use_gls=False, retry=mode, trial_log=log.append,
                      policy=policy)
        return inp, types, r, log

    def test_no_repeated_state_and_valid(self) -> None:
        for mode in ("moi", "khampha"):
            inp, types, r, log = self.run_mode("", mode)
            keys = [(d["target"], tuple(d["order"]), tuple(d["pairs"])) for d in log]
            self.assertEqual(len(keys), len(set(keys)), mode)
            self.assertGreater(len(log), 1)
            self.assertGreaterEqual(r.n, 0)

    def test_m6_no_repeat_and_valid(self) -> None:
        """Có M6: không lặp trạng thái (tính cả ang), M6 có xuất hiện, nghiệm hợp lệ ở khe 1,0005.

        Chính sách thử ưu tiên M6 (kiểm tra luôn đường gọi policy của --retry ai)."""
        pol = lambda c, ctx: "M6" if "M6" in c else sorted(c)[0]
        inp, types, r, log = self.run_mode("", "ai", 30.0, m6=True, policy=pol)
        keys = [(d["target"], tuple(d["order"]), tuple(d["pairs"]), tuple(d["ang"])) for d in log]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(any(d["move"] == "M6" for d in log))
        self.assertTrue(any(1 in d["ang"] for d in log))
        import solve as S
        inp, L, W, types = read_problem(TRAIN)
        pl, rep = S.solve(inp, L, W, types, Deadline(30.0), portfolio=(CONFIGS["xk_mbr"],), use_gls=False,
                          retry="khampha")
        self.assertTrue(rep["valid"])

    def test_solve_valid(self) -> None:
        """solve() với --retry moi cho nghiệm hợp lệ ở khe 1,0005 và log đủ trường."""
        import solve as S
        for mode in ("moi", "khampha"):
            inp, L, W, types = read_problem(TRAIN)
            log: list[dict] = []
            pl, rep = S.solve(inp, L, W, types, Deadline(25.0), portfolio=None, use_gls=False, retry=mode,
                              trial_log=log.append)
            self.assertTrue(rep["valid"], mode)
            self.assertTrue({"target", "order", "pairs", "move", "success", "secs", "prev"} <= set(log[0]))


if __name__ == "__main__":
    unittest.main()
