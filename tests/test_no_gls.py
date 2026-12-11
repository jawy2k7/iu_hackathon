"""Test cờ --no-gls của solve.py (chạy: uv run pytest -q tests/test_no_gls.py)."""
from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest import mock

import solve
from src import placer
from src.io_json import read_problem
from src.placer import portfolio_from_names
from src.timer import Deadline
from src.verifier import verify

INP = {"L": 600, "W": 150, "pieces": [
    {"id": "L", "quantity": 2, "vertices": [[0, 0], [60, 0], [60, 15], [15, 15], [15, 45], [0, 45]]},
    {"id": "T", "quantity": 1, "vertices": [[0, 0], [50, 0], [25, 40]]},
    {"id": "C", "quantity": 1, "radius": 12}]}


class TestNoGls(unittest.TestCase):
    def _problem(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "in.json")
        with open(path, "w") as f:
            json.dump(INP, f)
        return path, read_problem(path)

    def test_no_gls_valid_and_gls_not_called(self) -> None:
        """use_gls=False: không gọi pha GLS, nghiệm hợp lệ ở khe 1,0005 (portfolio off và =xk_mbr)."""
        _, (inp, L, W, types) = self._problem()
        for pf in (None, portfolio_from_names("=xk_mbr")):
            with mock.patch.object(placer, "_strip_phase", side_effect=AssertionError("GLS bị gọi")):
                placements, rep = solve.solve(inp, L, W, types, Deadline(3.0), portfolio=pf, use_gls=False)
            self.assertTrue(rep["valid"])
            self.assertGreater(rep["n"], 0)
            self.assertTrue(verify(inp, {"placements": placements}, gap=1.0005)["valid"])

    def test_cli_flag_passed(self) -> None:
        """--no-gls truyền use_gls=False xuống solve(); mặc định là True."""
        path, _ = self._problem()
        out = path.replace("in.json", "out.json")
        for extra, want in (([], True), (["--no-gls"], False), (["--no-gls", "--portfolio", "off"], False)):
            with mock.patch.object(solve, "solve", return_value=([], {"n": 0, "WA": 0.0, "utilization": 0.0})) as m:
                solve.main([path, out, "--time", "30", "--bound-stop", "off"] + extra)
            self.assertEqual(m.call_args.kwargs["use_gls"], want, extra)


if __name__ == "__main__":
    unittest.main()
