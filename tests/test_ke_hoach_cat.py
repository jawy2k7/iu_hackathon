"""Test kế hoạch cắt (src/ke_hoach_cat.py), bộ xếp giả nên chạy ngay. uv run python -m tests.test_ke_hoach_cat"""
from __future__ import annotations

import time
import unittest

from src.ke_hoach_cat import dien_tich_bo, lap_ke_hoach, liet_ke, doc_yeu_cau


def cn(a: float, b: float) -> list[dict]:
    """Bộ gồm một mảnh chữ nhật a x b."""
    return [{"id": "m", "quantity": 1, "vertices": [[0, 0], [a, 0], [a, b], [0, b]]}]


def yeu_cau(so: dict[str, int], **them) -> dict:
    """Yêu cầu mẫu; cỡ sau to hơn cỡ trước 10%."""
    return {"kho": 1500, "max_L": 6000, "max_lop": 40,
            "sizes": [{"size": s, "so_luong": n, "pieces": cn(1000 * 1.1**i, 700)} for i, (s, n) in enumerate(so.items())], **them}


def xep_gia(don: dict, t: float) -> dict:
    """Bộ xếp giả: độ phủ 80%, riêng khổ 1600 được 90%."""
    dt = sum(c["sets"] * dien_tich_bo(c["pieces"]) for c in don["sizes"])
    rho = 0.9 if don["W"] == 1600 else 0.8
    return {"length": dt / don["W"] / rho, "density": rho}


class KeHoach(unittest.TestCase):
    def du(self, yc: dict, kh: dict) -> None:
        """Cắt đúng số lượng, không quá số lớp và bàn cắt."""
        dem = {c["size"]: 0 for c in yc["sizes"]}
        for b in kh["ban_ve"]:
            self.assertLessEqual(b["so_lop"], yc["max_lop"])
            self.assertLessEqual(b["length"], yc["max_L"])
            for s, k in b["ti_le"].items():
                dem[s] += k * b["so_lop"]
        self.assertEqual(dem, {c["size"]: c["so_luong"] for c in yc["sizes"]})

    def test_dung_so_luong(self) -> None:
        for so in ({"S": 40, "M": 80, "L": 40}, {"S": 37, "M": 113, "L": 58, "XL": 21}, {"S": 101, "M": 211, "L": 97, "XL": 53}, {"M": 1}):
            with self.subTest(so):
                yc = yeu_cau(so)
                self.du(yc, lap_ke_hoach(yc, giai_ban=xep_gia))

    def test_so_vai(self) -> None:
        yc = yeu_cau({"M": 40}, hao_dau=100, max_ban_ve=1)
        kh = lap_ke_hoach(yc, giai_ban=xep_gia)
        dai = sum(b["so_lop"] * (b["length"] + 100) for b in kh["ban_ve"])
        self.assertAlmostEqual(kh["met_vai"], dai / 1000)
        self.assertAlmostEqual(kh["m2_vai"], dai * 1500 / 1e6)
        self.assertAlmostEqual(kh["hieu_suat"], 40 * 0.7 / kh["m2_vai"])

    def test_moi_co_rieng(self) -> None:
        """Khi bản vẽ một cỡ xếp dày hơn thì phải chọn mỗi cỡ một bản vẽ riêng, trừ khi bị giới hạn số bản vẽ."""
        def xep(don: dict, t: float) -> dict:
            dt = sum(c["sets"] * dien_tich_bo(c["pieces"]) for c in don["sizes"])
            d = 0.85 if len(don["sizes"]) == 1 else 0.78
            return {"length": dt / don["W"] / d, "density": d}
        yc = yeu_cau({"S": 40, "M": 80, "L": 40})
        kh = lap_ke_hoach(yc, giai_ban=xep)
        self.du(yc, kh)
        self.assertTrue(all(len(b["ti_le"]) == 1 for b in kh["ban_ve"]))
        self.assertLessEqual(len(lap_ke_hoach({**yc, "max_ban_ve": 2}, giai_ban=xep)["ban_ve"]), 2)

    def test_chon_kho(self) -> None:
        self.assertEqual(lap_ke_hoach(yeu_cau({"S": 40, "M": 80}, kho=[1500, 1600, 1700]), giai_ban=xep_gia)["kho"], 1600)

    def test_rap_kho_xep(self) -> None:
        """Rập chỉ đạt độ phủ thấp hơn mức đoán: vẫn phải ra kế hoạch vừa bàn cắt, không báo lỗi."""
        for rho in (0.55, 0.7, 0.79):
            def xep(don: dict, t: float) -> dict:
                n = sum(c["sets"] for c in don["sizes"])  # bản vẽ ít bộ xếp kém hơn
                dt = sum(c["sets"] * dien_tich_bo(c["pieces"]) for c in don["sizes"])
                d = rho * n / (n + 0.3)
                return {"length": dt / don["W"] / d, "density": d}
            with self.subTest(rho):
                yc = yeu_cau({"S": 40, "M": 80, "L": 40})
                self.du(yc, lap_ke_hoach(yc, giai_ban=xep))
                self.du(yc, lap_ke_hoach(yc, 10, 10, giai_ban=xep))  # hết ngân sách vẫn phải có kế hoạch

    def test_ngan_sach(self) -> None:
        goi = []
        lap_ke_hoach(yeu_cau({"S": 60, "M": 84, "L": 36}), 10, 50, lambda d, t: goi.append(t) or xep_gia(d, t))
        self.assertLessEqual(len(goi), 5)

    def test_khong_vua_va_sai(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "không có cách chia"):
            lap_ke_hoach(yeu_cau({"M": 1000}, max_lop=2), giai_ban=xep_gia)
        for sai in ({"kho": []}, {"max_L": 0}, {"max_ban_ve": 7}, {"hao_dau": -1}, {"sizes": []}):
            with self.subTest(sai), self.assertRaises(ValueError):
                lap_ke_hoach({**yeu_cau({"M": 4}), **sai}, giai_ban=xep_gia)

    def test_don_lon_van_nhanh(self) -> None:
        yc = doc_yeu_cau(yeu_cau({f"c{i}": 97 + 31 * i for i in range(7)}, max_L=20000, max_lop=120))
        t = time.perf_counter()
        self.assertTrue(liet_ke(yc, 1500))
        self.assertTrue(liet_ke({**yc, "max_lop": 60}, 1500, 0.7))
        self.assertLess(time.perf_counter() - t, 10)


if __name__ == "__main__":
    unittest.main()
