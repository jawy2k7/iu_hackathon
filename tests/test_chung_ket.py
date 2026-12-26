"""Kiểm bộ đọc đề, bộ kiểm kết quả và 8 chỉ tiêu bằng chính ví dụ trong đề chung kết."""

import copy
import unittest

from chung_ket.chi_tieu import hieu_suat_chung, tinh
from chung_ket.don_hang import LoiDon, dien_tich, thieu_chi_tiet, tu_dict
from chung_ket.ket_qua import ghep
from chung_ket.kiem_tra import GioiHan, cap_chong, goc_xoay, kiem


def cn(x: float, y: float, a: float, b: float) -> list[list[float]]:
    """Hình chữ nhật a x b, góc dưới trái ở (x, y)."""
    return [[x, y], [x + a, y], [x + a, y + b], [x, y + b]]


CO = {"S": (60, 80), "M": (64, 84), "L": (68, 88), "XL": (72, 92)}
DE1 = {"W": 1500, "order": {"S": 60, "M": 30}, "pieces": [{"id": "R1", "size": s, "quantity": 1, "vertices": cn(0, 0, *CO[s])} for s in ("S", "M")]}
KQ1 = {"markers": [{"marker_id": 1, "spreads": [30]}], "placements": [
    {"marker_id": 1, "set_id": 1, "size": "S", "piece_id": "R1", "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]},
    {"marker_id": 1, "set_id": 2, "size": "S", "piece_id": "R1", "vertices": [[120, 80], [60, 80], [60, 0], [120, 0]]},
    {"marker_id": 1, "set_id": 3, "size": "M", "piece_id": "R1", "vertices": [[120, 0], [184, 0], [184, 84], [120, 84]]}]}
TAM = [[0, 0], [60, 0], [0, 80]]  # tam giác: không đối xứng khi quay 180°


def vi_du_2() -> tuple[dict, dict]:
    """Kế hoạch PPJ001 ở mục 2: bốn sơ đồ 80, 40, 50, 25 lớp."""
    de = {"W": 1500, "order": {"S": 200, "M": 275, "L": 250, "XL": 200},
          "pieces": [{"id": "R1", "size": s, "quantity": 1, "vertices": cn(0, 0, *k)} for s, k in CO.items()]}
    kq: dict = {"markers": [], "placements": []}
    for ma, (bo, lop) in enumerate((("S S M M L L XL XL", 80), ("S M L XL", 40), ("M L", 50), ("M", 25)), 1):
        kq["markers"].append({"marker_id": ma, "spreads": [lop]})
        y = 0
        for b, s in enumerate(bo.split(), 1):
            kq["placements"].append({"marker_id": ma, "set_id": b, "size": s, "piece_id": "R1", "vertices": cn(0, y, *CO[s])})
            y += CO[s][1]
    return de, kq


class TestViDuTrongDe(unittest.TestCase):
    def test_vi_du_1_hop_le_va_dung_chieu(self) -> None:
        don = tu_dict(DE1)
        for h in ("moi_bo", "tu_do"):
            self.assertEqual(kiem(don, KQ1, h), [], h)
        self.assertEqual(kiem(don, KQ1, "mot_chieu"), ["Sơ đồ 1, bộ 2, R1 cỡ S: bị xoay 180° trong chế độ tất cả 1 chiều"])

    def test_vi_du_2(self) -> None:
        de, kq = vi_du_2()
        don = tu_dict(de)
        self.assertEqual(kiem(don, kq, "mot_chieu"), [])
        c = tinh(don, kq)
        self.assertEqual((c.so_so_do, c.so_ban_trai, don.tong_san_pham), (4, 4, 925))
        self.assertAlmostEqual(c.tong_vai, (80 * 72 + 40 * 72 + 50 * 68 + 25 * 64) / 1000)
        self.assertAlmostEqual(c.hieu_suat, 100 * don.tong_dien_tich / (c.tong_vai * 1000 * 1500))
        self.assertAlmostEqual(sum(c.dinh_muc_co[s] * n for s, n in don.dat.items()), c.tong_vai)
        self.assertAlmostEqual(c.vai_thua, c.tong_vai - don.tong_dien_tich / 1500 / 1000)
        self.assertAlmostEqual(hieu_suat_chung([(don, c), (don, c)]), c.hieu_suat)


class TestGhep(unittest.TestCase):
    def test_danh_so_bo_lai_cho_ca_so_do(self) -> None:
        """Lõi trả S bộ 1, S bộ 2, M bộ 1: phải thành ba bộ khác nhau."""
        loi = [{**p, "set_id": b} for p, b in zip(KQ1["placements"], (1, 2, 1))]
        kq = ghep([({"placements": loi}, [20, 10])])
        self.assertEqual([p["set_id"] for p in kq["placements"]], [1, 2, 3])
        self.assertEqual(kiem(tu_dict(DE1), kq, "moi_bo"), [])


class TestGoc(unittest.TestCase):
    def test_goc_theo_cong_thuc_muc_5(self) -> None:
        r = [(0, 0), (60, 0), (60, 80), (0, 80)]
        self.assertEqual(goc_xoay(r, [(60, 80), (0, 80), (0, 0), (60, 0)]), {180})
        self.assertEqual(goc_xoay(r, [(5, 5), (65, 5), (65, 85), (5, 85)]), {0})
        self.assertEqual(goc_xoay(r, [(0, 0), (60.005, 0), (60, 80), (0, 80)]), {0})
        self.assertEqual(goc_xoay(r, [(0, 0), (60.05, 0), (60, 80), (0, 80)]), set())
        self.assertEqual(goc_xoay(r, [(60, 0), (0, 0), (0, 80), (60, 80)]), set())  # lật gương
        self.assertEqual(goc_xoay(r, [(0, 0), (0, 60), (-80, 60), (-80, 0)]), set())  # xoay 90°


class TestChong(unittest.TestCase):
    def test_cham_bien_duoc_chong_qua_sai_so_thi_khong(self) -> None:
        a = [(0, 0), (60, 0), (60, 80), (0, 80)]
        dich = lambda d: [(x + d, y) for x, y in a]  # noqa: E731
        self.assertEqual(cap_chong([a, dich(60)]), [])
        self.assertEqual(cap_chong([a, dich(59.995)]), [])
        self.assertEqual(cap_chong([a, dich(59.95)]), [(0, 1)])
        self.assertEqual(cap_chong([a, [(10, 10), (20, 10), (20, 20), (10, 20)]]), [(0, 1)])  # nằm lọt bên trong

    def test_mieng_lot_trong_hom_khong_tinh_la_chong(self) -> None:
        u = [(0, 0), (30, 0), (30, 30), (20, 30), (20, 10), (10, 10), (10, 30), (0, 30)]
        self.assertEqual(cap_chong([u, [(10, 10), (20, 10), (20, 30), (10, 30)]]), [])


class TestBatLoi(unittest.TestCase):
    def setUp(self) -> None:
        self.don, self.kq = tu_dict(DE1), copy.deepcopy(KQ1)

    def co_loi(self, chu: str, huong: str = "moi_bo", **k: object) -> None:
        loi = kiem(self.don, self.kq, huong, **k)  # type: ignore[arg-type]
        self.assertTrue(any(chu in x for x in loi), (chu, loi))

    def test_sai_so_luong(self) -> None:
        self.kq["markers"][0]["spreads"] = [29]
        self.co_loi("Cỡ S: cắt 58")

    def test_chong_va_ra_ngoai(self) -> None:
        self.kq["placements"][2]["vertices"] = cn(100, 0, *CO["M"])
        self.co_loi("chồng lên")
        self.kq["placements"][2]["vertices"] = cn(120, 1420, *CO["M"])
        self.co_loi("nằm ngoài")

    def test_thieu_chi_tiet_trong_bo(self) -> None:
        de = copy.deepcopy(DE1)
        de["pieces"][0]["quantity"] = 2
        self.don = tu_dict(de)
        self.co_loi("không đủ bộ (R1 1/2)")

    def test_gioi_han(self) -> None:
        self.co_loi("quá 20 lớp", gh=GioiHan(max_lop=20))
        self.co_loi("quá 2 bộ", gh=GioiHan(max_bo=2))
        self.co_loi("quá bàn cắt 180 mm", gh=GioiHan(dai_ban_mm=180))
        self.assertEqual(kiem(self.don, self.kq, "moi_bo", GioiHan(30, 3, 184)), [])

    def test_chieu(self) -> None:
        self.co_loi("bị xoay 180°", "mot_chieu")
        de = {"W": 1500, "order": {"S": 1}, "pieces": [{"id": "T", "size": "S", "quantity": 2, "vertices": TAM}]}
        self.don = tu_dict(de)
        dat = lambda s, dx, dy: [[dx + s * x, dy + s * y] for x, y in TAM]  # noqa: E731
        self.kq = {"markers": [{"marker_id": 1, "spreads": [1]}], "placements": [
            {"marker_id": 1, "set_id": 1, "size": "S", "piece_id": "T", "vertices": v} for v in (dat(1, 0, 0), dat(-1, 60, 80))]}
        self.co_loi("không cùng một chiều", "moi_bo")
        self.assertEqual(kiem(self.don, self.kq, "tu_do"), [])
        self.co_loi("không đúng góc 0°", "tu_do", khoa_goc={"T": 0})


class TestDocDe(unittest.TestCase):
    def test_bao_loi_va_thieu_chi_tiet(self) -> None:
        for sua in ({"W": 0}, {"order": {"S": 1.5}}, {"order": {}}, {"order": {"L": 3}}, {"pieces": DE1["pieces"] * 2}):
            with self.assertRaises(LoiDon, msg=str(sua)):
                tu_dict({**DE1, **sua})
        them = {"id": "R2", "size": "S", "quantity": 1, "vertices": cn(0, 0, 5, 5)}
        self.assertEqual(thieu_chi_tiet(tu_dict({**DE1, "pieces": DE1["pieces"] + [them]})), {"M": ["R2"]})
        self.assertEqual(dien_tich([(0, 0), (60, 0), (60, 80), (0, 80)]), 4800)


if __name__ == "__main__":
    unittest.main()
