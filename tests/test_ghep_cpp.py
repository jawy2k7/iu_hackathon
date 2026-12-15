"""Test điều phối ghép C++ (solver_cpp/bin/nest) và Python trong solve.py + src/ghep_cpp.py."""
from __future__ import annotations

import json
import math
import os
import tempfile
import unittest
from unittest import mock

import solve
from src import ghep_cpp
from src.io_json import read_problem
from src.placer import CONFIGS, cap_mbr, portfolio_from_names, tilt_deg
from src.timer import Deadline
from src.verifier import verify

# Đa giác chữ nhật dài xoay nghiêng 20 độ (> 8 độ) và một mảnh nghiêng 5 độ (<= 8 độ) + hình tròn
def _rot_poly(pts, deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return [[round(c * x - s * y + 100.0, 6), round(s * x + c * y + 100.0, 6)] for x, y in pts]


RECT_BASE = [[0, 0], [80, 0], [80, 25], [0, 25]]
L_BASE = [[0, 0], [60, 0], [60, 15], [15, 15], [15, 45], [0, 45]]

INP_TILT = {
    "L": 600,
    "W": 200,
    "pieces": [
        {"id": "P20", "quantity": 2, "vertices": _rot_poly(RECT_BASE, 20.0)},  # lệch trục ~20° (> 8°)
        {"id": "P5", "quantity": 2, "vertices": _rot_poly(L_BASE, 5.0)},       # lệch trục <= 8°
        {"id": "C", "quantity": 1, "radius": 12},
    ],
}


class TestGhepCpp(unittest.TestCase):
    def _write_inp(self, data=None):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "in.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(INP_TILT if data is None else data, f)
        return path, read_problem(path)

    def test_phan_chia_nhan(self) -> None:
        """Kiểm tra luật chia nhân CPU cho các chế độ tat, chi, ghep."""
        with mock.patch.object(ghep_cpp, "so_nhan", return_value=4):
            self.assertEqual(ghep_cpp.phan_chia_nhan("tat", 3, True), (0, 3, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("chi", 1, False), (4, 0, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False), (3, 1, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 3, True), (2, 1, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 2, True), (1, 1, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, True), (1, 1, True))
        with mock.patch.object(ghep_cpp, "so_nhan", return_value=1):
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False), (1, 1, True))

    def test_cpp_chi_duoi8_va_khe_10005(self) -> None:
        """--cpp chi với --goc-mbr duoi8: hợp lệ ở SAFE_GAP = 1,0005 mm và mảnh lệch > 8° giữ đúng góc bội số 90°."""
        cpp_bin = ghep_cpp.tim_hoac_build_cpp()
        self.assertIsNotNone(cpp_bin, "Cần biên dịch được solver_cpp/bin/nest")
        path, (inp, L, W, types) = self._write_inp()
        pf = (CONFIGS["xk_mbr"],)
        pls, rep = solve.solve(inp, L, W, types, Deadline(4.0), portfolio=pf, use_gls=False, retry="moi",
                               cpp="chi", goc_mbr="duoi8", input_path=path, luong=2, luong_dat_tay=True)
        self.assertTrue(rep["valid"])
        self.assertGreater(rep["n"], 0)
        self.assertTrue(verify(inp, {"placements": pls}, gap=1.0005)["valid"])

        by_id = {t.id: t for t in types}
        self.assertGreater(tilt_deg(by_id["P20"].pts), 8.0)
        for pl in pls:
            if pl["piece_id"] != "P20":
                continue
            t = by_id["P20"]
            dx0, dy0 = t.pts[1][0] - t.pts[0][0], t.pts[1][1] - t.pts[0][1]
            v = pl["vertices"]
            dx1, dy1 = v[1][0] - v[0][0], v[1][1] - v[0][1]
            ang = (math.degrees(math.atan2(dy1, dx1) - math.atan2(dy0, dx0))) % 90.0
            rot_mod90 = min(ang, 90.0 - ang)
            self.assertLess(rot_mod90, 1e-4, f"Mảnh P20 lệch > 8° bị xoay {rot_mod90}°")

    def test_ghep_song_song_va_1_nhan(self) -> None:
        """--cpp ghep chạy được cả chế độ song song (>= 2 nhân) và chế độ chia giờ 1 nhân, ghi đúng trial_log."""
        path, (inp, L, W, types) = self._write_inp()
        pf = tuple(portfolio_from_names("=xk_mbr"))
        pf = ( CONFIGS["xk_mbr"].__class__(**{**CONFIGS["xk_mbr"].__dict__, "angles": cap_mbr("mbr")}), )
        for luong_test in (2, 1):
            logs: list[dict] = []
            pls, rep = solve.solve(inp, L, W, types, Deadline(4.0), portfolio=pf, use_gls=False, retry="moi",
                                   gls_gan=1.0, trial_log=logs.append, cpp="ghep", goc_mbr="duoi8",
                                   input_path=path, luong=luong_test, luong_dat_tay=True)
            self.assertTrue(rep["valid"])
            self.assertGreater(rep["n"], 0)
            self.assertTrue(verify(inp, {"placements": pls}, gap=1.0005)["valid"])
            tong = [d for d in logs if d.get("cfg") == "luong"]
            self.assertEqual(len(tong), 1)
            self.assertEqual(tong[0]["n"], rep["n"])

    def test_fallback_khi_thieu_cpp(self) -> None:
        """Khi không có binary C++, solve(cpp='ghep') tự lùi mượt về Python mà không báo lỗi."""
        path, (inp, L, W, types) = self._write_inp()
        with mock.patch.object(ghep_cpp, "tim_hoac_build_cpp", return_value=None):
            pls, rep = solve.solve(inp, L, W, types, Deadline(3.0), portfolio=(CONFIGS["xk_mbr"],),
                                   use_gls=False, retry="moi", cpp="ghep", input_path=path, luong=1, luong_dat_tay=True)
        self.assertTrue(rep["valid"])
        self.assertGreater(rep["n"], 0)


if __name__ == "__main__":
    unittest.main()
