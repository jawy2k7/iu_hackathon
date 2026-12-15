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
        """Mặc định (bản nộp) tắt GLS chừa giờ cố định; --gls on bật lại; --no-gls luôn tắt."""
        path, _ = self._problem()
        out = path.replace("in.json", "out.json")
        for extra, want in (([], False), (["--gls", "on"], True), (["--no-gls"], False),
                            (["--gls", "on", "--no-gls"], False), (["--no-gls", "--portfolio", "off"], False)):
            with mock.patch.object(solve, "solve", return_value=([], {"n": 0, "WA": 0.0, "utilization": 0.0})) as m:
                solve.main([path, out, "--time", "30", "--bound-stop", "off"] + extra)
            self.assertEqual(m.call_args.kwargs["use_gls"], want, extra)

    def test_default_is_submission(self) -> None:
        """Không tham số = --cpp ghep --portfolio-set =xk_mbr --no-gls --retry moi --goc-mbr duoi8 --gls-gan 25."""
        path, _ = self._problem()
        out = path.replace("in.json", "out.json")
        ok = mock.MagicMock(return_value=([], {"n": 0, "WA": 0.0, "utilization": 0.0}))
        for extra, want in (([], ["xk_mbr"]), (["--portfolio-set", ""], [c.name for c in placer.PORTFOLIO]),
                            (["--portfolio", "off"], None)):
            with mock.patch.object(solve, "solve", ok) as m:
                solve.main([path, out, "--time", "30", "--bound-stop", "off"] + extra)
            kw = m.call_args.kwargs
            pf = kw["portfolio"]
            self.assertEqual(None if pf is None else [c.name for c in pf], want, extra)
            if pf is not None and want == ["xk_mbr"]:
                self.assertEqual(pf[0].angles, placer.cap_mbr(placer.CONFIGS["xk_mbr"].angles))
            self.assertEqual((kw["cpp"], kw["goc_mbr"], kw["retry"], kw["use_gls"], kw["gls_gan"], kw["gls_gan_du"], kw["gls_gan_nguon"]),
                             ("ghep", "duoi8", "moi", False, 25.0, 0.02, "ban_sua"), extra)

    def test_scan_stops_at_deadline(self) -> None:
        """Quá hạn giữa lúc quét: _bl_scan trả -2, Packer.place trả None, _blf_run dừng với nghiệm hợp lệ."""
        _, (inp, L, W, types) = self._problem()
        p = placer.prepare(L, W, types)
        g = p.groups[0]
        free = placer.Packer(p.shapes, p.arr, L, W, 1.0, 64)  # lấp cột đầu cho tới khi phải đặt ở x > 1
        pre = []
        while not pre or pre[-1][2] <= 1.0:
            s = free.place(g)
            self.assertIsNotNone(s)
            pre.append((0, s, float(free.Q_x[free.nq - 1]), float(free.Q_y[free.nq - 1])))
        # bước 0,001 mm từ x = 0: phải quét > 1000 bước mới qua cột đầu
        pk = placer.Packer(p.shapes, p.arr, L, W, 0.001, 64, t_end=Deadline(-1.0).end)  # đã hết giờ
        pk.preload(pre)
        self.assertIsNone(pk.place(g))
        pk2 = placer.Packer(p.shapes, p.arr, L, W, 0.001, 64)  # không hạn: vẫn đặt được
        pk2.preload(pre)
        self.assertIsNotNone(pk2.place(g))


if __name__ == "__main__":
    unittest.main()
