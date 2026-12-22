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
from benchmarks.train_v1.sinh_train import KIEU_BIEN, dien_tich_bo, ghi, rap_cat, sinh  # noqa: E402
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

    def test_kieu_bien_co_o_ca_ba_tap(self) -> None:
        tap: dict[str, set[str]] = {}
        for d in sinh(1000, 5, None):
            if d["family"] == "bien":
                tap.setdefault(d["meta"]["kieu_bien"], set()).add(d["split"])
        self.assertEqual(set(tap), set(KIEU_BIEN))
        self.assertTrue(all(len(t) == 3 for t in tap.values()), tap)

    def test_don_bo_sung(self) -> None:
        ds = [d for d in sinh(10, 4, None, them=40) if "bo_sung" in d["meta"]]
        self.assertEqual(len(ds), 40)
        for d in ds:
            self.assertEqual(kiem_don(d), [], d["id"])
            if d["meta"]["bo_sung"] == "kho_hep":
                self.assertLessEqual(d["fabric"]["width_W_mm"], 1400)
            else:
                self.assertEqual(len({s["wash"] for s in d["sizes"]}), 2)

    def test_manh_trai_phai_doi_guong_va_doc_canh_soi(self) -> None:
        don = next(d for d in sinh(200, 2, None) if d["family"] == "jeans5" and d["fabric"]["group"] == "chinh")
        p = {q["id"]: q["vertices"] for q in don["sizes"][0]["pieces"]}
        rong = max(y for _, y in p["truoc_L"])
        guong = sorted((round(x, 1), round(rong - y, 1)) for x, y in p["truoc_L"])
        for (a, b), (c, e) in zip(guong, sorted((round(x, 1), round(y, 1)) for x, y in p["truoc_R"])):
            self.assertAlmostEqual(a, c, delta=0.2)
            self.assertAlmostEqual(b, e, delta=0.2)
        self.assertGreater(max(x for x, _ in p["truoc_L"]), 2 * rong)  # ống quần nằm dọc theo x

    def test_rap_cat_bu_co_dung_mot_lan(self) -> None:
        don = sinh(3, 1, None)[0]
        s = don["sizes"][0]
        s["shrink_pct"] = {"x": 8.0, "y": 4.0}
        don["fabric"]["pattern_includes_shrink"] = False
        self.assertAlmostEqual(dien_tich_bo(rap_cat(don, s)) / dien_tich_bo(s["pieces"]), 1 / (0.92 * 0.96), places=5)
        don["fabric"]["pattern_includes_shrink"] = True
        self.assertEqual(rap_cat(don, s), s["pieces"])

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
