"""Test nén khối có xoay nhẹ của lõi C++ (solver_cpp/src/nen_xoay.cpp, cờ --nen)."""
from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
import unittest

from src.ghep_cpp import tim_hoac_build_cpp
from src.verifier import verify

# Tứ giác cạnh xiên, tam giác và hình tròn: các mảnh cần xoay nhẹ mới áp sát nhau được.
INP = {
    "L": 1200,
    "W": 500,
    "pieces": [
        {"id": "A", "quantity": 2, "vertices": [[0, 0], [200, 12], [190, 120], [6, 100]]},
        {"id": "B", "quantity": 1, "vertices": [[0, 0], [150, 0], [40, 110]]},
        {"id": "C", "quantity": 1, "radius": 30},
    ],
}


def _lech_goc(goc: list[list[float]], dat: list[list[float]]) -> float:
    """Góc xoay (độ, trong [0, 360)) đưa cạnh đầu của đa giác gốc về cạnh đầu của bản đã đặt."""
    a = math.atan2(goc[1][1] - goc[0][1], goc[1][0] - goc[0][0])
    b = math.atan2(dat[1][1] - dat[0][1], dat[1][0] - dat[0][0])
    return math.degrees(b - a) % 360.0


class TestNenXoay(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.exe = tim_hoac_build_cpp()
        if cls.exe is None:
            raise unittest.SkipTest("không có lõi C++")

    def _chay(self, *co: str) -> dict:
        with tempfile.TemporaryDirectory() as d:
            vao, ra = os.path.join(d, "in.json"), os.path.join(d, "out.json")
            with open(vao, "w", encoding="utf-8") as f:
                json.dump(INP, f)
            subprocess.run([self.exe, vao, ra, "--time", "5", "--threads", "2", "--quiet", *co], check=True, timeout=30)
            with open(ra, encoding="utf-8") as f:
                return json.load(f)

    def test_hop_le_moi_che_do(self) -> None:
        """--nen 1/2/3 cho kết quả sạch lỗi theo verifier độc lập."""
        for nen in ("1", "2", "3"):
            with self.subTest(nen=nen):
                r = verify(INP, self._chay("--max-tilt", "8", "--nen", nen))
                self.assertEqual(r["errors"], [])
                self.assertGreater(r["n"], 0)

    def test_co_xoay_le_goc_90(self) -> None:
        """Bật nén thì có mảnh nằm ở góc lẻ (không phải bội 90° so với góc chuẩn của loại)."""
        ra = self._chay("--nen", "2")
        goc = {p["id"]: p["vertices"] for p in INP["pieces"] if "vertices" in p}
        du = {round(_lech_goc(goc[p["piece_id"]], p["vertices"]) % 90.0, 3)
              for p in ra["placements"] if p["piece_id"] == "A"}
        self.assertGreater(len(du), 1)


if __name__ == "__main__":
    unittest.main()
