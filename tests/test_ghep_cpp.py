"""Test điều phối ghép C++ (solver_cpp/bin/nest) và Python trong solve.py + src/ghep_cpp.py."""
from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
import time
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
            # Phân bổ động theo ngưỡng py_min_ub (mặc định 28 trên <= 4 nhân, 16 trên >= 5 nhân), aspect_wmean và số mảnh/bộ
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=27), (4, 0, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=28), (3, 1, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=30, aspect_wmean=2.5, pieces_per_set=22), (4, 0, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=30, aspect_wmean=3.2, pieces_per_set=14), (4, 0, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=30, aspect_wmean=3.2, pieces_per_set=20), (3, 1, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=10, py_min_ub=0), (3, 1, False))
        with mock.patch.object(ghep_cpp, "so_nhan", return_value=8):
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=27), (8, 0, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=30, aspect_wmean=2.5, pieces_per_set=22), (8, 0, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=30, aspect_wmean=3.2, pieces_per_set=14), (8, 0, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=30, aspect_wmean=3.2, pieces_per_set=20), (7, 1, False))
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=28), (7, 1, False))
        with mock.patch.object(ghep_cpp, "so_nhan", return_value=1):
            self.assertEqual(ghep_cpp.phan_chia_nhan("ghep", 1, False, n_ub=5), (1, 1, True))

    def test_cpp_chi_duoi8_va_khe_an_toan(self) -> None:
        """--cpp chi với --goc-mbr duoi8: hợp lệ ở SAFE_GAP (1,0001 mm) và mảnh lệch > 8° giữ đúng góc bội số 90°."""
        cpp_bin = ghep_cpp.tim_hoac_build_cpp()
        self.assertIsNotNone(cpp_bin, "Cần biên dịch được solver_cpp/bin/nest")
        path, (inp, L, W, types) = self._write_inp()
        pf = (CONFIGS["xk_mbr"],)
        pls, rep = solve.solve(inp, L, W, types, Deadline(4.0), portfolio=pf, use_gls=False, retry="moi",
                               cpp="chi", goc_mbr="duoi8", input_path=path, luong=2, luong_dat_tay=True)
        self.assertTrue(rep["valid"])
        self.assertGreater(rep["n"], 0)
        self.assertTrue(verify(inp, {"placements": pls}, gap=solve.SAFE_GAP)["valid"])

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
            self.assertTrue(verify(inp, {"placements": pls}, gap=solve.SAFE_GAP)["valid"])
            tong = [d for d in logs if d.get("cfg") == "luong"]
            self.assertEqual(len(tong), 1)
            self.assertEqual(tong[0]["n"], rep["n"])

    @unittest.skipUnless(os.name == "posix", "cần killpg")
    def test_build_qua_gio_dung_ca_tien_trinh_con(self) -> None:
        """Build quá HAN_BUILD thì trả về đúng hạn, dừng cả tiến trình con và không thử lại lần hai."""
        with tempfile.TemporaryDirectory() as d:
            dau = os.path.join(d, "con_song")
            with open(os.path.join(d, "build.sh"), "w", encoding="utf-8") as f:
                f.write(f'echo lan >> "{d}/so_lan"\n(sleep 3; touch "{dau}") &\nwait\n')
            with mock.patch.object(ghep_cpp, "CPP_DIR", d), mock.patch.object(ghep_cpp, "HAN_BUILD", 1.0), \
                    mock.patch.object(ghep_cpp, "_chay_build", wraps=ghep_cpp._chay_build) as goi:
                t0 = time.monotonic()
                with self.assertRaises(subprocess.TimeoutExpired):
                    ghep_cpp._chay_build(os.path.join(d, "build.sh"), os.path.join(d, "bin", "nest"), 1.0)
                self.assertLess(time.monotonic() - t0, 2.5)
                self.assertIsNone(ghep_cpp.tim_hoac_build_cpp())  # còn dưới 5 giây thì không thử nữa
                self.assertEqual(goi.call_count, 1)
            time.sleep(2.5)
            self.assertFalse(os.path.exists(dau), "tiến trình con vẫn chạy sau khi hết giờ")

    def test_ca_tam_hop_le(self) -> None:
        """--ca-tam kèm ép tiếp: nghiệm hợp lệ, và in dòng mốc có bước xếp cả tấm."""
        cpp_bin = ghep_cpp.tim_hoac_build_cpp()
        self.assertIsNotNone(cpp_bin)
        de = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stress", "r01_quan_jean.json")
        with open(de, encoding="utf-8") as f:
            inp = json.load(f)
        with tempfile.TemporaryDirectory() as d:
            ra = os.path.join(d, "ra.json")
            r = subprocess.run([cpp_bin, de, ra, "--time", "36", "--threads", "2", "--max-tilt", "8", "--ca-tam", "0.6",
                                "--ca-tam-phu", "1.0", "--ca-tam-ep", "0.2"], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr[-500:])
            self.assertIn(" tam@", r.stderr)
            with open(ra, encoding="utf-8") as f:
                kq = json.load(f)
        self.assertTrue(verify(inp, kq, gap=solve.SAFE_GAP)["valid"])
        self.assertGreater(len(kq["placements"]), 0)

    def test_fallback_khi_thieu_cpp(self) -> None:
        """Khi không có binary C++, solve(cpp='ghep') tự lùi mượt về Python mà không báo lỗi."""
        path, (inp, L, W, types) = self._write_inp()
        with mock.patch.object(ghep_cpp, "tim_hoac_build_cpp", return_value=None):
            pls, rep = solve.solve(inp, L, W, types, Deadline(3.0), portfolio=(CONFIGS["xk_mbr"],),
                                   use_gls=False, retry="moi", cpp="ghep", input_path=path, luong=1, luong_dat_tay=True)
        self.assertTrue(rep["valid"])
        self.assertGreater(rep["n"], 0)

    def test_chung_cpp_py_floor_sync(self) -> None:
        """_ChungCppPy đồng bộ hai chiều qua floor_file ngay cả khi C++ đang chạy và không ghi đè giá trị cao hơn."""
        with tempfile.TemporaryDirectory() as d:
            floor_path = os.path.join(d, "floor.txt")
            fake_proc = mock.MagicMock()
            fake_proc.poll.return_value = None  # tiến trình con vẫn đang chạy
            chung = ghep_cpp._ChungCppPy(fake_proc, {}, os.path.join(d, "out.json"), floor_file=floor_path)
            self.assertEqual(chung.get(), 0)

            # Giả lập C++ ghi sàn mới ra đĩa
            with open(floor_path, "w", encoding="utf-8") as f:
                f.write("7\n")
            self.assertEqual(chung.get(), 7)

            # Python tìm được nghiệm cao hơn -> ghi nguyên tử xuống floor_file
            chung.push(9)
            self.assertEqual(chung.get(), 9)
            self.assertEqual(ghep_cpp._doc_floor(floor_path), 9)

            # Nếu C++ ghi được 11 cao hơn trên đĩa trong lúc đó, push(8) của Python không được ghi đè
            with open(floor_path, "w", encoding="utf-8") as f:
                f.write("11\n")
            chung.push(8)
            self.assertEqual(ghep_cpp._doc_floor(floor_path), 11)
            self.assertEqual(chung.get(), 11)

    def test_cpp_floor_file_early_stop_and_write(self) -> None:
        """Binary C++ ghi được floor_file và dừng ngay nếu floor_file đã đạt >= n_ub."""
        cpp_bin = ghep_cpp.tim_hoac_build_cpp()
        self.assertIsNotNone(cpp_bin)
        path, _ = self._write_inp()
        with tempfile.TemporaryDirectory() as d:
            out_path = os.path.join(d, "out.json")
            floor_path = os.path.join(d, "floor.txt")
            with open(floor_path, "w", encoding="utf-8") as f:
                f.write("50\n")
            t0 = time.monotonic()
            r = subprocess.run(
                [cpp_bin, path, out_path, "--time", "6.0", "--threads", "2", "--n-ub", "50", "--floor-file", floor_path, "--quiet"],
                capture_output=True, text=True, timeout=5.0,
            )
            dt = time.monotonic() - t0
            self.assertEqual(r.returncode, 0)
            self.assertLess(dt, 2.0, "C++ phải thoát sớm khi floor_file >= n_ub")

            # Khi floor_file thấp, C++ chạy và tự cập nhật số bộ tốt nhất vào floor_file
            out_path2 = os.path.join(d, "out2.json")
            floor_path2 = os.path.join(d, "floor2.txt")
            r2 = subprocess.run(
                [cpp_bin, path, out_path2, "--time", "3.0", "--threads", "2", "--max-tilt", "8", "--floor-file", floor_path2, "--quiet"],
                capture_output=True, text=True, timeout=6.0,
            )
            self.assertEqual(r2.returncode, 0)
            self.assertGreater(ghep_cpp._doc_floor(floor_path2), 0)

    def test_ghep_py_min_ub_routing(self) -> None:
        """py_min_ub cao dồn hết sang C++ (chỉ có luồng -1), py_min_ub=0 chạy song song (-1 và 0)."""
        path, (inp, L, W, types) = self._write_inp()
        pf = (CONFIGS["xk_mbr"].__class__(**{**CONFIGS["xk_mbr"].__dict__, "angles": cap_mbr("mbr")}),)
        logs_cpp: list[dict] = []
        solve.solve(inp, L, W, types, Deadline(3.0), portfolio=pf, use_gls=False, retry="moi",
                    trial_log=logs_cpp.append, cpp="ghep", goc_mbr="duoi8",
                    input_path=path, luong=2, luong_dat_tay=True, py_min_ub=999)
        ns_cpp = [d["ns"] for d in logs_cpp if d.get("cfg") == "luong"][0]
        self.assertEqual([wid for wid, _ in ns_cpp], [-1])

        logs_both: list[dict] = []
        solve.solve(inp, L, W, types, Deadline(3.5), portfolio=pf, use_gls=False, retry="moi",
                    gls_gan=0.5, trial_log=logs_both.append, cpp="ghep", goc_mbr="duoi8",
                    input_path=path, luong=2, luong_dat_tay=True, py_min_ub=0)
        ns_both = [d["ns"] for d in logs_both if d.get("cfg") == "luong"][0]
        self.assertEqual(sorted(wid for wid, _ in ns_both), [-1, 0])

    def test_kich_ban_3_duoi8_pairs_and_tail_window(self) -> None:
        """Kịch bản 3 chuẩn 8°: mảnh > 16° khóa 0° mod 90°, mảnh (8°, 16°] kẹp về ≤ 8°, mảnh ≤ 8° giữ ≤ 8°."""
        trapezoid = _rot_poly([[0, 0], [110, 0], [80, 42], [0, 42]], 18.0)  # > 16° -> khóa bội số 90°
        mid_tilt = _rot_poly([[0, 0], [85, 0], [85, 22], [0, 22]], 12.0)   # (8°, 16°] -> kẹp xoay về ~8° (≤ 8°)
        notch = _rot_poly([[0, 0], [90, 0], [90, 18], [32, 18], [32, 52], [0, 52]], 4.0)  # ≤ 8°
        small_filler = [[0, 0], [42, 0], [42, 24], [0, 24]]
        inp_kb3 = {
            "L": 1200,
            "W": 320,
            "pieces": [
                {"id": "TR", "quantity": 3, "vertices": trapezoid},
                {"id": "P12", "quantity": 2, "vertices": mid_tilt},
                {"id": "LC", "quantity": 2, "vertices": notch},
                {"id": "SM", "quantity": 3, "vertices": small_filler},
            ],
        }
        path, (inp, L, W, types) = self._write_inp(inp_kb3)
        pls, rep = solve.solve(inp, L, W, types, Deadline(6.0), portfolio=(CONFIGS["xk_mbr"],),
                               use_gls=False, retry="moi", cpp="ghep", goc_mbr="duoi8",
                               input_path=path, luong=4, luong_dat_tay=True, py_min_ub=16)
        self.assertTrue(rep["valid"])
        self.assertGreater(rep["n"], 0)
        self.assertTrue(verify(inp, {"placements": pls}, gap=solve.SAFE_GAP)["valid"])
        by_id = {t.id: t for t in types}
        saw_p12 = False
        for pl in pls:
            t = by_id[pl["piece_id"]]
            dx0, dy0 = t.pts[1][0] - t.pts[0][0], t.pts[1][1] - t.pts[0][1]
            v = pl["vertices"]
            dx1, dy1 = v[1][0] - v[0][0], v[1][1] - v[0][1]
            ang = (math.degrees(math.atan2(dy1, dx1) - math.atan2(dy0, dx0))) % 90.0
            rot_mod90 = min(ang, 90.0 - ang)
            t0 = tilt_deg(t.pts)
            if t0 > 16.0:
                self.assertLess(rot_mod90, 1e-4, f"Mảnh {t.id} lệch > 16° bị xoay {rot_mod90}°")
            else:
                self.assertLessEqual(rot_mod90, 8.01, f"Mảnh {t.id} vượt quá 8°: {rot_mod90}°")
                if t.id == "P12":
                    saw_p12 = True
                    self.assertGreater(rot_mod90, 7.5, f"Mảnh P12 (12°) phải kẹp xoay về ~8°, thực tế {rot_mod90}°")
        self.assertTrue(saw_p12)


if __name__ == "__main__":
    unittest.main()
