"""Chạy: python -m unittest tests.test_web_180"""
import math
import unittest

import numpy as np

from src.verifier import verify
from src.web_180 import GAP_KIEM, dem_loi, sua

TAM_GIAC = [[0, 0], [300, 0], [0, 200]]


def dat(v, do, dx, dy):
    c, s = math.cos(math.radians(do)), math.sin(math.radians(do))
    return [[round(x * c - y * s + dx, 10), round(x * s + y * c + dy, 10)] for x, y in v]


def bai(v, *tu_the):
    inp = {"L": 6000, "W": 1500, "pieces": [{"id": "a", "quantity": 1, "vertices": v}]}
    return inp, [{"set_id": k + 1, "piece_id": "a", "vertices": dat(v, *t)} for k, t in enumerate(tu_the)]


class TestWeb180(unittest.TestCase):
    def kiem_sua(self, inp, pl):
        self.assertGreater(dem_loi(inp, pl), 0)
        moi, da_sua, con = sua(inp, pl)
        self.assertEqual((dem_loi(inp, moi), con), (0, 0))
        self.assertGreater(da_sua, 0)
        rep = verify(inp, {"placements": moi}, gap=GAP_KIEM)
        self.assertTrue(rep["valid"], rep["errors"][:2])
        self.assertEqual(rep["n"], len(pl))
        lech = max(float(np.abs(np.array(p["vertices"]) - np.array(q["vertices"])).max()) for p, q in zip(pl, moi))
        self.assertLess(lech, 3e-4)

    def test_cap_xoay_180(self):
        self.kiem_sua(*bai(TAM_GIAC, (0, 100, 100), (180, 345, 345)))

    def test_cap_xoay_180_goc_le(self):
        c, s = math.cos(math.radians(5)), math.sin(math.radians(5))
        self.kiem_sua(*bai(TAM_GIAC, (5, 500, 500), (185, 500 + 245 * c - 245 * s, 500 + 245 * s + 245 * c)))

    def test_mep_vai(self):
        """Mảnh chạm mép: xoay thêm xong vẫn nằm trong vải."""
        self.kiem_sua(*bai(TAM_GIAC, (0, 60, 0), (180, 305, 245)))

    def test_lech_duoi_nguong_keo_ve_truc(self):
        """Lệch 1e-6° thì đỉnh dời dưới 1e-5 mm: trang kéo về đúng trục nên vẫn báo oan."""
        self.kiem_sua(*bai(TAM_GIAC, (0, 100, 100), (180 + 1e-6, 345, 345)))

    def test_khe_sat_1_0001(self):
        """Khe chỉ còn 1,0001 mm vẫn sửa được."""
        h = 1.0001 / math.hypot(300, 200)
        self.kiem_sua(*bai(TAM_GIAC, (0, 100, 100), (180, 340 + 200 * h, 340 + 300 * h)))

    def test_khong_loi_thi_giu_nguyen(self):
        inp, pl = bai(TAM_GIAC, (0, 100, 100), (0, 500, 100))
        self.assertEqual((dem_loi(inp, pl), sua(inp, pl)), (0, (pl, 0, 0)))

    def test_hinh_tron_va_rong(self):
        inp = {"L": 6000, "W": 1500, "pieces": [{"id": "a", "quantity": 1, "vertices": TAM_GIAC}, {"id": "t", "quantity": 1, "radius": 50}]}
        pl = [{"set_id": 1, "piece_id": "a", "vertices": dat(TAM_GIAC, 0, 100, 100)}, {"set_id": 1, "piece_id": "t", "center": [600, 600]},
              {"set_id": 2, "piece_id": "a", "vertices": dat(TAM_GIAC, 180, 345, 345)}, {"set_id": 2, "piece_id": "t", "center": [800, 600]}]
        moi, da_sua, con = sua(inp, pl)
        self.assertEqual((da_sua, con, dem_loi(inp, moi)), (1, 0, 0))
        self.assertTrue(verify(inp, {"placements": moi}, gap=GAP_KIEM)["valid"])
        self.assertEqual(sua(inp, []), ([], 0, 0))


if __name__ == "__main__":
    unittest.main()
