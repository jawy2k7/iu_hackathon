"""Test nén cả bản vẽ bằng quy hoạch tuyến tính (solver_cpp/src/nen_lp.cpp). Chạy: uv run python -m unittest tests.test_nen_lp"""
from __future__ import annotations

import json
import math
import random
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from src.ghep_cpp import tim_hoac_build_cpp
from src.verifier import verify

KHE = 1.0


def chu_nhat(dai: float, rong: float) -> list[list[float]]:
    return [[0, 0], [dai, 0], [dai, rong], [0, rong]]


class TestNenLp(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.exe = tim_hoac_build_cpp()
        if cls.exe is None:
            raise unittest.SkipTest("không có lõi C++")

    def _nen(self, manh: list[dict], kho: float, ban: list[tuple[int, float, float, float]], lech: float = 8) -> tuple[float, dict]:
        """Nén bản vẽ `ban` (loại, góc độ, x, y của trọng tâm); trả chiều dài và bản vẽ mới."""
        with tempfile.TemporaryDirectory() as d:
            don, ra, dau = Path(d, "don.json"), Path(d, "ra.json"), Path(d, "dau.txt")
            don.write_text(json.dumps({"W": kho, "huong": "tu_do", "sizes": [{"size": "A", "sets": 1, "pieces": manh}]}), encoding="utf-8")
            dai = 2 * max(x for _, _, x, _ in ban) + 1000
            dau.write_text(f"1 {dai}\n" + "".join(f"{t} {math.radians(g)} {x} {y}\n" for t, g, x, y in ban), encoding="utf-8")
            r = subprocess.run([self.exe, "so-do", str(don), str(ra), "--time", "5", "--threads", "1", "--max-tilt", str(lech),
                                "--load-start", str(dau), "--chi-nen", "1"], capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            return float(re.search(r"xong: dài ([\d.]+)", r.stderr)[1]), json.loads(ra.read_text(encoding="utf-8"))

    def test_chuoi_dai(self) -> None:
        """30 mảnh kê thành chuỗi: phải dồn sát hết trong một lần, chiều dài đúng bằng tổng cộng các khe 1 mm."""
        manh = [{"id": "A", "quantity": 30, "vertices": chu_nhat(100, 40)}]
        dai, _ = self._nen(manh, 50, [(0, 0, 60 + 107 * k, 25) for k in range(30)])
        self.assertAlmostEqual(dai, 30 * 100 + 29 * KHE, delta=0.05)

    def test_nhieu_hang(self) -> None:
        """Ba hàng, mỗi hàng 10 mảnh, khe ngẫu nhiên: mảnh nào cũng kề mảnh ở hàng khác nên hệ phương trình có dải rộng. Cả ba hàng phải dồn sát."""
        rd = random.Random(1)
        ban = []
        for hang in range(3):
            x = 60.0
            for _ in range(10):
                ban.append((0, 0, x, 21 + 41.5 * hang))
                x += 100 + rd.uniform(2, 30)
        dai, _ = self._nen([{"id": "A", "quantity": 30, "vertices": chu_nhat(100, 40)}], 125, ban)
        self.assertAlmostEqual(dai, 10 * 100 + 9 * KHE, delta=0.05)

    def test_xoay_ve_thang(self) -> None:
        """Mảnh đang nghiêng 5 độ: xoay về thẳng thì ngắn nhất, dài đúng bằng cạnh của nó."""
        dai, _ = self._nen([{"id": "A", "quantity": 1, "vertices": chu_nhat(100, 40)}], 60, [(0, 5, 80, 30)])
        self.assertAlmostEqual(dai, 100, delta=0.02)

    def test_khong_qua_lech_canh_soi(self) -> None:
        """Hình bình hành muốn nghiêng nhiều để ngắn lại, nhưng không được lệch quá mức cho phép dù chỉ 0,01 độ. Mảnh nhỏ dễ sai nhất:
        mỗi vòng nén chỉ cần cho đỉnh xa nhất nhích thêm 0,001 mm là vài chục vòng sau đã quá."""
        for co in (10, 1):
            manh = [{"id": "A", "quantity": 1, "vertices": [[x * co, y * co] for x, y in ((0, 0), (3, 0), (33, 10), (30, 10))]}]
            dai = {}
            for lech in (8, 2):
                with self.subTest(co=co, lech=lech):
                    dai[lech], ban = self._nen(manh, 40 * co, [(0, 0, 20 * co, 20 * co)], lech=lech)
                    p = ban["placements"][0]["vertices"]
                    goc = abs(math.degrees(math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0])))
                    self.assertGreater(goc, lech - 0.1)
                    self.assertLessEqual(goc, lech)
            self.assertLess(dai[8], dai[2] - 0.1 * co)

    def test_ca_chuong_trinh(self) -> None:
        """Bật --ca-tam-lp, rồi thêm dựng nhiều bản (--ca-tam-nhieu) trên đề có hình tròn và mảnh cạnh xiên: kết quả sạch lỗi theo bộ kiểm tra
        độc lập."""
        de = {"L": 1500, "W": 600, "pieces": [
            {"id": "A", "quantity": 2, "vertices": [[0, 0], [200, 12], [190, 120], [6, 100]]},
            {"id": "B", "quantity": 1, "vertices": [[0, 0], [150, 0], [40, 110]]},
            {"id": "C", "quantity": 2, "radius": 30}]}
        with tempfile.TemporaryDirectory() as d:
            vao = Path(d, "in.json")
            vao.write_text(json.dumps(de), encoding="utf-8")
            chay = {}
            for ten, co in (("lp", []), ("nhieu", ["--ca-tam-lan", "3", "--ca-tam-nhieu", "1"])):
                ra = Path(d, f"{ten}.json")
                chay[ten] = ra, subprocess.Popen([self.exe, str(vao), str(ra), "--time", "30", "--threads", "2", "--max-tilt", "8", "--quiet",
                                                  "--ca-tam", "0.8", "--khoi-a", "0.2", "--ca-tam-phu", "0.95", "--ca-tam-lp", "1", *co])
            for ten, (ra, p) in chay.items():
                with self.subTest(ten):
                    self.assertEqual(p.wait(timeout=90), 0)
                    r = verify(de, json.loads(ra.read_text(encoding="utf-8")))
                    self.assertEqual(r["errors"], [])
                    self.assertGreater(r["n"], 0)


if __name__ == "__main__":
    unittest.main()
