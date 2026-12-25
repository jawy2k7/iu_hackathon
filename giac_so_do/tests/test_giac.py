"""Test GĐ 1. Chạy (trong giac_so_do/): uv run python -m unittest discover -s tests -v

Test có gọi nest sẽ tự bỏ qua nếu chưa dựng nest (sh solver_cpp/build.sh).
"""
from __future__ import annotations

import dataclasses
import doctest
import math
import tempfile
import unittest
from pathlib import Path

import ezdxf

from giac import cau_hinh, giac as giac_mod, hinh_hoc, ke_hoach as ke_hoach_mod
from giac.cau_hinh import NEST, CauHinh
from giac.doc_rap import ChiTiet, doc_rap
from giac.giac import SoDo, ViTri, giac
from giac.hinh_hoc import dien_tich, dien_tich_co_dau, hop_bao
from giac.ke_hoach import chon_ke_hoach
from giac.kiem_tra import kiem_so_do, kiem_tra
from giac.rap_mau import chi_tiet_mau, tao_rap_mau
from giac.ty_le import dien_tich as dt_ty_le, liet_ke_ty_le
from giac.vong_lap import toi_uu

SIZES = ["S", "M", "L", "XL"]


def load_tests(loader, tests, ignore):
    """Gom doctest của các module vào cùng bộ test."""
    for mod in (cau_hinh, hinh_hoc, giac_mod, ke_hoach_mod):
        tests.addTests(doctest.DocTestSuite(mod))
    return tests


def _khoi(doc, ten: str, size: str, ve, canh_soi=True) -> None:
    """Tạo một block chi tiết; `ve(khoi)` vẽ đường cắt trên layer 1."""
    khoi = doc.blocks.new(ten)
    ve(khoi)
    if canh_soi:
        khoi.add_line((0, 0), (30, 0), dxfattribs={"layer": "7"})
    khoi.add_text(f"Piece Name: {ten}", dxfattribs={"layer": "1"})
    khoi.add_text(f"Size: {size}", dxfattribs={"layer": "1", "insert": (0, -20)})


class TestDocRap(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_rap_mau_doc_lai_khop(self) -> None:
        f = str(self.dir / "rap.dxf")
        tao_rap_mau(f, SIZES)
        rap = doc_rap(f, SIZES)
        for k, s in enumerate(SIZES):
            ten = {ct.ten: ct for ct in rap[s]}
            self.assertEqual(set(ten), {"THAN_TRUOC", "THAN_SAU", "TAY", "TAY_LAT", "VIEN_CO"})
            for goc_ten, hinh, _ in chi_tiet_mau(k):
                self.assertAlmostEqual(dien_tich(ten[goc_ten].hinh), dien_tich(hinh), places=6)
            # Canh sợi đã về trục x: thân áo dài 690 + 20k mm theo x, góc hộp bao ở (0, 0)
            x0, y0, x1, _ = hop_bao(ten["THAN_TRUOC"].hinh)
            self.assertAlmostEqual(x1 - x0, 690 + 20 * k, places=6)
            self.assertEqual((x0, y0), (0.0, 0.0))
            # Tay lật gương: cùng diện tích, ngược chiều đỉnh
            tay, lat = ten["TAY"].hinh, ten["TAY_LAT"].hinh
            self.assertAlmostEqual(dien_tich_co_dau(tay), -dien_tich_co_dau(lat), places=6)

    def test_duong_cat_bang_line_va_arc_roi(self) -> None:
        doc = ezdxf.new("R2000")

        def ve(k):  # chữ nhật 200 x 100 có nửa hình tròn bán kính 50 ở cạnh phải
            k.add_line((0, 0), (200, 0), dxfattribs={"layer": "1"})
            k.add_arc((200, 50), 50, -90, 90, dxfattribs={"layer": "1"})
            k.add_line((200, 100), (0, 100), dxfattribs={"layer": "1"})
            k.add_line((0, 100), (0, 0), dxfattribs={"layer": "1"})
        _khoi(doc, "A", "S", ve)
        f = str(self.dir / "a.dxf")
        doc.saveas(f)
        (ct,) = doc_rap(f, ["S"], dung_sai=0.05)["S"]
        dung = 200 * 100 + math.pi * 50 ** 2 / 2
        self.assertLess(dung - dien_tich(ct.hinh), 0.05 * math.pi * 50)  # dây cung nằm trong cung tròn
        self.assertGreaterEqual(dung - dien_tich(ct.hinh), 0)

    def test_inch_va_size_ngoai_don(self) -> None:
        doc = ezdxf.new("R2000")
        _khoi(doc, "A", "S", lambda k: k.add_lwpolyline([(0, 0), (2, 0), (2, 1)], close=True,
                                                        dxfattribs={"layer": "1"}))
        _khoi(doc, "B", "XXL", lambda k: k.add_lwpolyline([(0, 0), (2, 0), (2, 1)], close=True,
                                                          dxfattribs={"layer": "1"}))
        f = str(self.dir / "b.dxf")
        doc.saveas(f)
        rap = doc_rap(f, ["S"], ti_le=25.4)
        self.assertEqual([ct.ten for ct in rap["S"]], ["A"])
        self.assertAlmostEqual(dien_tich(rap["S"][0].hinh), 1.0 * 25.4 ** 2, places=6)
        with self.assertRaises(ValueError):
            doc_rap(f, ["S", "M"])  # size M không có rập

    def test_thieu_canh_soi_bao_loi(self) -> None:
        doc = ezdxf.new("R2000")
        _khoi(doc, "A", "S", lambda k: k.add_lwpolyline([(0, 0), (2, 0), (2, 1)], close=True,
                                                        dxfattribs={"layer": "1"}), canh_soi=False)
        f = str(self.dir / "c.dxf")
        doc.saveas(f)
        with self.assertRaises(ValueError):
            doc_rap(f, ["S"])


class TestKeHoach(unittest.TestCase):
    DAI = {(1, 1): 1000.0, (2, 0): 900.0, (0, 2): 900.0}

    def test_ba_uu_tien(self) -> None:
        cfg = CauHinh(don_hang={"S": 20, "M": 20})
        self.assertEqual(chon_ke_hoach(self.DAI, cfg, "re_nhat"), {(1, 1): (20, 1)})
        self.assertEqual(chon_ke_hoach(self.DAI, cfg, "it_ban"), {(1, 1): (20, 1)})
        self.assertEqual(chon_ke_hoach(self.DAI, cfg, "it_vai"), {(2, 0): (10, 1), (0, 2): (10, 1)})

    def test_don_so_le(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            f = str(Path(tmp) / "rap.dxf")
            tao_rap_mau(f, SIZES)
            rap = doc_rap(f, SIZES)
        le = {"S": 103, "M": 251, "L": 197, "XL": 52}
        cfg = CauHinh(don_hang=le, giay_chon=10)
        dai = {r: dt_ty_le(rap, r, cfg) / (cfg.kho_vai * 0.85) for r in liet_ke_ty_le(rap, 0.85, cfg)}
        self.assertIsNone(chon_ke_hoach(dai, cfg))  # bước 10 lớp, không cắt dư: 103 không khớp
        cfg = dataclasses.replace(cfg, buoc_lop=5, cat_du=0.06)
        kh = chon_ke_hoach(dai, cfg)
        self.assertIsNotNone(kh)
        for k, s in enumerate(cfg.sizes):
            cat = sum(r[k] * lop for r, (lop, _) in kh.items())
            self.assertTrue(le[s] <= cat <= math.floor(le[s] * 1.06), (s, cat))
        self.assertLessEqual(sum(b for _, b in kh.values()), cfg.ban_toi_da)


class TestKiemTra(unittest.TestCase):
    RAP = {"S": [ChiTiet("A", "S", ((0.0, 0.0), (100.0, 0.0), (100.0, 50.0), (0.0, 50.0)), 2)]}
    CFG = CauHinh(don_hang={"S": 10})

    def so_do(self, *vt: ViTri) -> SoDo:
        dai = max(v.tx + 100 for v in vt)
        return SoDo((1,), dai, 0.5, vt)

    def test_khe_va_mep(self) -> None:
        tot = self.so_do(ViTri("A|S", 0, 0, 0), ViTri("A|S", 180, 201.2, 50))  # khe 1,2 mm
        self.assertEqual(kiem_so_do(self.RAP, tot, self.CFG), [])
        sat = self.so_do(ViTri("A|S", 0, 0, 0), ViTri("A|S", 0, 100.9, 0))     # khe 0,9 mm
        self.assertTrue(any("0.9" in e or "khe" in e.lower() or "gap" in e.lower()
                            for e in kiem_so_do(self.RAP, sat, self.CFG)))
        sat2 = self.so_do(ViTri("A|S", 0, 0, 0), ViTri("A|S", 0, 101.0002, 0))  # khe 1,0002 < 1,0005
        self.assertNotEqual(kiem_so_do(self.RAP, sat2, self.CFG), [])
        lo = self.so_do(ViTri("A|S", 0, 0, 0), ViTri("A|S", 0, 0, 1720))       # lố khổ 1750
        self.assertNotEqual(kiem_so_do(self.RAP, lo, self.CFG), [])
        nghieng = self.so_do(ViTri("A|S", 0, 0, 0), ViTri("A|S", 90, 300, 0))  # sai canh sợi
        self.assertTrue(any("canh sợi" in e for e in kiem_so_do(self.RAP, nghieng, self.CFG)))

    def test_so_luong(self) -> None:
        sd = self.so_do(ViTri("A|S", 0, 0, 0), ViTri("A|S", 180, 201.2, 50))
        self.assertEqual(kiem_tra(self.RAP, {(1,): (10, 1)}, {(1,): sd}, self.CFG), [])
        cfg11 = dataclasses.replace(self.CFG, don_hang={"S": 11})
        self.assertNotEqual(kiem_tra(self.RAP, {(1,): (10, 1)}, {(1,): sd}, cfg11), [])


class TestVongLap(unittest.TestCase):
    """Vòng lặp với hàm giác giả (hiệu suất 85 % cho mọi tỷ lệ), không gọi nest."""

    @staticmethod
    def gia(rap, r, cfg) -> SoDo:
        return SoDo(r, dt_ty_le(rap, r, cfg) / (cfg.kho_vai * 0.85), 0.85, ())

    def test_dung_tu_nhien(self) -> None:
        # 1 size, tối đa 2 áo: sơ đồ 2 áo đã giác (85 %) rẻ hơn sơ đồ 1 áo ước tính (86 %), vì hao đầu bàn
        # chia cho 2 áo, nên vòng lặp dừng sau 1 lượt giác
        with tempfile.TemporaryDirectory() as tmp:
            f = str(Path(tmp) / "rap.dxf")
            tao_rap_mau(f, SIZES)
            rap = doc_rap(f, ["S"])
        cfg = CauHinh(don_hang={"S": 100}, ao_toi_da=2, giay_chon=10)
        kh, da, xong = toi_uu(rap, cfg, ham_giac=self.gia, in_ra=lambda s: None)
        self.assertTrue(xong)
        self.assertEqual(kh, {(2,): (50, 1)})
        self.assertEqual(list(da), [(2,)])

    def test_het_luot(self) -> None:
        # 4 size: tỷ lệ chưa giác luôn được ước tính tốt hơn 1 điểm % nên vòng lặp chạy tới hết lượt
        with tempfile.TemporaryDirectory() as tmp:
            f = str(Path(tmp) / "rap.dxf")
            tao_rap_mau(f, SIZES)
            rap = doc_rap(f, SIZES)
        cfg = CauHinh(giay_chon=10, so_lan_giac=6)
        kh, da, xong = toi_uu(rap, cfg, ham_giac=self.gia, in_ra=lambda s: None)
        self.assertFalse(xong)
        self.assertLessEqual(len(da), 6)
        self.assertTrue(kh is None or set(kh) <= set(da))


@unittest.skipUnless(NEST.exists(), "chưa dựng nest")
class TestGiacNest(unittest.TestCase):
    def test_mot_so_do_hop_le(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            f = str(Path(tmp) / "rap.dxf")
            tao_rap_mau(f, SIZES)
            rap = doc_rap(f, SIZES)
        cfg = CauHinh(luong=4)
        sd = giac(rap, (0, 1, 1, 0), cfg, giay=2)
        self.assertTrue(math.isfinite(sd.dai))
        self.assertEqual(len(sd.vi_tri), 10)  # 2 áo x (thân trước, thân sau, tay, tay lật, viền cổ)
        self.assertEqual({vt.goc for vt in sd.vi_tri} - {0.0, 180.0}, set())
        self.assertEqual(kiem_so_do(rap, sd, cfg), [])


if __name__ == "__main__":
    unittest.main()
