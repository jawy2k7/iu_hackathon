"""Mô hình đoán chiều dài theo cách ghép cỡ (`ke_hoach/doan_dai.py`): không cần LightGBM hay bộ xếp."""
from __future__ import annotations

import itertools
import random
import time
import unittest

try:
    import numpy  # noqa: F401
    CO = True
except ImportError:
    CO = False

from ke_hoach import doan_dai as DD


def _cung(rong: float, cao: float, sl: int, ten: str) -> dict:
    return {"id": ten, "quantity": sl, "vertices": [[0, 0], [rong, 0], [rong, cao * 0.7], [rong * 0.6, cao], [0, cao]]}


CO_AO = [{"size": t, "pieces": [_cung(600 * k, 260 * k, 2, "than"), _cung(300 * k, 200 * k, 2, "tay"), {"id": "tron", "quantity": 1, "radius": 20 * k}]}
         for t, k in (("S", 0.9), ("M", 1.0), ("L", 1.1), ("XL", 1.2))]


@unittest.skipUnless(CO, "cần numpy")
class TestDoanDai(unittest.TestCase):
    def setUp(self) -> None:
        self.don = DD.Don(CO_AO, 1500.0, "moi_bo")

    def test_dac_trung(self) -> None:
        for v in ((1, 0, 0, 0), (3, 2, 0, 5), (0, 0, 0, 1)):
            x = self.don.x(v)
            self.assertEqual(len(x), len(DD.TEN))
            self.assertTrue(all(a == a and abs(a) < 1e9 for a in x))

    def test_cay(self) -> None:
        # một cây: đặc trưng 2 (log số bộ) <= 1 thì 80, không thì 85
        cay = DD.Cay({"ten": DD.TEN, "sai": 0.5, "cay": [[[2], [1.0], [~0], [~1], [80.0, 85.0]]]})
        self.assertEqual(cay(self.don.x((1, 1, 0, 0))), 80.0)
        self.assertEqual(cay(self.don.x((3, 3, 3, 3))), 85.0)
        with self.assertRaises(ValueError):
            DD.Cay({"ten": ["la"], "sai": 1, "cay": []})

    def test_hieu_chinh_bam_so_do(self) -> None:
        that = lambda v: self.don.dt(v) / 1500 / 0.90  # thật phủ 90%, mô hình đoán 84%  # noqa: E731
        mau = {v: that(v) for v in ((2, 2, 2, 2), (4, 1, 0, 3), (0, 5, 2, 0), (1, 1, 6, 1), (3, 0, 0, 4))}
        hc = DD.HieuChinh(self.don, lambda x: 84.0, mau)
        self.assertAlmostEqual(hc.phu((2, 3, 1, 2)), 90.0, delta=1.0)
        self.assertAlmostEqual(DD.HieuChinh(self.don, lambda x: 84.0, {}).phu((1, 1, 1, 1)), 84.0, places=6)

    def test_cach_chia_du_so_luong(self) -> None:
        ds = DD.cach_chia(145, 145, [80, 35, 5], [9, 9, 9], random.Random(1))
        self.assertTrue(ds)
        self.assertEqual(len(ds), len(set(ds)))
        for n in ds:
            self.assertEqual(80 * n[0] + 35 * n[1] + 5 * n[2], 145)
        self.assertTrue(all(145 <= 80 * a + 35 * b <= 150 for a, b in DD.cach_chia(145, 150, [80, 35], [9, 9], random.Random(1))))

    def test_tim_giu_so_luong_va_vua_ban(self) -> None:
        Q, kh = [80, 120, 120, 40], [((1, 2, 2, 0), 40), ((1, 1, 1, 1), 40)]
        khit = (2, 0, 3, 0)  # cách ghép khít nhất, mô hình biết

        def cay(x: list[float]) -> float:
            return 95.0 if x is self.don.x(khit) else 84.0
        hc = DD.HieuChinh(self.don, cay, {})
        ds = DD.tim(hc, kh, Q, Q, 9000.0, 40.0, 60, {}, {}, 0.3)
        self.assertTrue(ds)
        for _, k in ds:
            self.assertEqual([sum(v[s] * p for v, p in k) for s in range(4)], Q)
            self.assertTrue(all(hc(v) <= 9000.0 for v, _ in k))
        self.assertIn(khit, [v for v, _ in ds[0][1]])

    def test_mo_hinh_di_kem(self) -> None:
        cay = DD.doc_mo_hinh()  # mặc định bật nên tệp cây phải đi kèm mã và đọc được
        for huong in ("mot_chieu", "moi_bo", "manh_180", "tu_do"):
            phu = cay(DD.Don(CO_AO, 1500.0, huong).x((3, 3, 3, 3)))
            self.assertTrue(60 < phu < 98, f"{huong}: {phu}")

    def test_tim_tranh_so_do_qua_ban(self) -> None:
        hc = DD.HieuChinh(self.don, lambda x: 84.0, {})
        kh = [((1, 2, 2, 0), 40), ((1, 1, 1, 1), 40)]
        for _, k in DD.tim(hc, kh, [80, 120, 120, 40], [80, 120, 120, 40], 9000.0, 40.0, 60, {}, {(1, 1, 1, 1): 9500.0}, 0.2)[:1]:
            self.assertNotIn((1, 1, 1, 1), [v for v, _ in k])

    def test_cach_chia_khong_do_mu(self) -> None:
        """Cắt đúng số đặt với toàn số lớp chẵn mà số đặt lẻ: không có cách nào, phải biết ngay chứ không dò hết cây."""
        ps, bat_dau = [94, 42, 20, 14, 10, 8, 6, 4, 2, 2, 2, 2], time.monotonic()
        self.assertEqual(DD.cach_chia(245, 245, ps, [16] * 12, random.Random(1)), [])
        self.assertLess(time.monotonic() - bat_dau, 1.0)

    def test_cach_chia_du_moi_cach(self) -> None:
        for q, tren in ((7, 7), (7, 9), (0, 2)):
            can = [n for n in itertools.product(range(4), range(3), range(6)) if q <= 5 * n[0] + 3 * n[1] + 2 * n[2] <= tren]
            self.assertEqual(sorted(DD.cach_chia(q, tren, [5, 3, 2], [3, 2, 5], random.Random(1))), can)


if __name__ == "__main__":
    unittest.main()
