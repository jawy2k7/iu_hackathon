"""Kiểm thử bộ sinh dữ liệu Train-v1: hình hợp lệ, xác định (cùng seed cùng byte), đơn đúng cam kết đề."""
from __future__ import annotations

import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

GOC_GIAC = Path(__file__).resolve().parents[1]
for p in (GOC_GIAC, GOC_GIAC.parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from benchmarks.train_v1.kiem_train import chay, kiem_don  # noqa: E402
from benchmarks.train_v1.mau_rap import HINH, be_rong_nho_nhat, dien_tich_co_dau, dung_hinh, la_da_giac_don  # noqa: E402
from benchmarks.train_v1.sinh_train import ghi, sinh  # noqa: E402
from benchmarks.train_v1.xuat_de_thi import tach  # noqa: E402


class TestHinh(unittest.TestCase):
    def test_moi_hinh_la_da_giac_don_nguoc_kim(self) -> None:
        for ten in HINH:
            for seed in range(20):
                v = dung_hinh(ten, 250.0 + seed * 7, 400.0 + seed * 11, random.Random(seed), guong=bool(seed % 2))
                self.assertGreater(dien_tich_co_dau(v), 0, ten)
                self.assertTrue(la_da_giac_don(v), ten)
                self.assertTrue(3 <= len(v) <= 256, ten)

    def test_phat_hien_da_giac_tu_cat(self) -> None:
        self.assertFalse(la_da_giac_don([(0, 0), (2, 2), (2, 0), (0, 2)]))  # hình nơ
        self.assertTrue(la_da_giac_don([(0, 0), (2, 0), (2, 2), (0, 2)]))

    def test_be_rong_nho_nhat(self) -> None:
        self.assertAlmostEqual(be_rong_nho_nhat([(0, 0), (100, 0), (100, 10), (0, 10)]), 10.0, places=6)


class TestBoDuLieu(unittest.TestCase):
    def test_xac_dinh_va_hop_le(self) -> None:
        a = sinh(40, 7, None)
        b = sinh(40, 7, None)
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertNotEqual(json.dumps(a, sort_keys=True), json.dumps(sinh(40, 8, None), sort_keys=True))
        for don in a:
            self.assertEqual(kiem_don(don), [], don["id"])

    def test_ghi_va_kiem_toan_bo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ra = Path(tmp)
            ghi(sinh(30, 3, None), ra, 3, 30, None)
            self.assertEqual(chay(ra, ra / "tk.md"), 0)
            self.assertTrue((ra / "tk.md").exists())

    def test_chia_tap_dung_ti_le(self) -> None:
        dem = {"train": 0, "val": 0, "holdout": 0}
        for d in sinh(100, 5, None):
            dem[d["split"]] += 1
        self.assertGreater(dem["train"], dem["val"])
        self.assertGreaterEqual(dem["holdout"], 10)

    def test_ba_che_do_xoay_va_rang_buoc(self) -> None:
        ds = sinh(120, 11, None)
        self.assertEqual({d["constraints"]["rotation_mode"] for d in ds}, {"per_set_one_way", "all_one_way", "free"})
        for d in ds:
            c = d["constraints"]
            self.assertGreaterEqual(c["max_length_mm"], 3000)
            self.assertEqual(d["targets"]["efficiency_target"], 0.90 if c["rotation_mode"] == "free" else 0.82)

    def test_tach_de_thi(self) -> None:
        don = sinh(5, 1, None)[0]
        for ten, de in tach(don, k=3):
            self.assertIn("pieces", de)
            self.assertLessEqual(de["demands"]["sets"], 3)

    def test_kiem_bat_duoc_loi(self) -> None:
        don = sinh(3, 1, None)[0]
        don["sizes"][0]["pieces"][0]["vertices"] = don["sizes"][0]["pieces"][0]["vertices"][::-1]  # ngược chiều kim đồng hồ -> sai
        self.assertTrue(kiem_don(don))


if __name__ == "__main__":
    unittest.main()
