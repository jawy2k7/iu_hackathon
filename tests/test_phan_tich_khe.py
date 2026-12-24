"""Phân loại chỗ trống: các phần phải cộng đủ 100% và hốc giữa bốn mảnh phải được nhận ra."""
import unittest

try:
    from shapely.geometry import box

    from scripts.phan_tich_khe import tach
except ImportError:  # thư viện chỉ dùng để phân tích, máy chạy solver không cần
    box = None


@unittest.skipIf(box is None, "cần shapely")
class PhanTichKhe(unittest.TestCase):
    def test_hoc_giua_khung(self) -> None:
        """Bốn thanh ghép thành khung 1000 x 1000, chừa hốc 200 x 200 ở giữa (4% diện tích)."""
        khung = [box(0, 0, 1000, 399), box(0, 601, 1000, 1000), box(0, 400, 399, 600), box(601, 400, 1000, 600)]
        s = tach(1000, khung)
        self.assertAlmostEqual(sum(s.values()), 100, delta=0.3)
        self.assertAlmostEqual(s["hoc40"], 4.0, delta=0.2)
        self.assertLess(s["hoc20"] + s["hep"] + s["mep"] + s["dau"], 0.3)


if __name__ == "__main__":
    unittest.main()
