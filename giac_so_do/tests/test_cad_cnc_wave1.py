"""Kiểm thử Wave 1 (C3): CAD AAMA/ASTM (notch V/T, fold line, mã vải, .rul, tự sửa tự cắt),
tối ưu đường cắt CNC & ISO .cut, Pre-Costing <60s, Shadow Mode, CLI và Web API mới.

Chạy (trong `giac_so_do/`):
    .venv/bin/python -m unittest tests/test_cad_cnc_wave1.py -v
"""
from __future__ import annotations

import base64
import io
import json
import math
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any

import ezdxf

from giac.cau_hinh import NEST, CauHinh
from giac.doc_rap import (
    ChiTiet,
    bien_doi,
    doc_rap,
    doc_rap_kem_rul,
    lam_sach_tu_cat_phinh_ngoai,
    tach_rap_theo_ma_vai,
)
from giac.erp import (
    chay_pre_costing,
    doc_don_erp,
    doc_quy_tac_mo_rong,
    doi_chung_shadow_mode,
    goc_theo_chi_tiet,
    kiem_so_do_chi_tiet,
    xuat_bao_gia_erp,
)
from giac.giac import SoDo, ViTri
from giac.hinh_hoc import _cach_doan, _nam_trong, dien_tich, doi, hop_bao, tu_cat, xoay
from giac.rap_mau import tao_rap_mau
from giac.xuat import toi_uu_thu_tu_cat_cnc, xuat, xuat_iso_cut, xuat_plt
import web.app as web_app


def _tao_block_co_ban(
    doc,
    ten_block: str,
    dinh_cat: list[tuple[float, float]],
    *,
    piece_name: str,
    size: str = "M",
    quantity: str = "1",
    extra_text: list[str] | None = None,
    canh_soi: tuple[tuple[float, float], tuple[float, float]] = ((10.0, 10.0), (90.0, 10.0)),
):
    """Tạo 1 block AAMA cơ bản với đường cắt layer 1 và canh sợi layer 7."""
    blk = doc.blocks.new(ten_block)
    blk.add_lwpolyline(dinh_cat, close=True, dxfattribs={"layer": "1"})
    blk.add_line(canh_soi[0], canh_soi[1], dxfattribs={"layer": "7"})
    dong_chu = [f"Piece Name: {piece_name}", f"Size: {size}", f"Quantity: {quantity}"]
    if extra_text:
        dong_chu.extend(extra_text)
    y_txt = 20.0
    for dong in dong_chu:
        blk.add_text(dong, dxfattribs={"layer": "1", "insert": (15.0, y_txt)})
        y_txt += 12.0
    return blk


def _kiem_chua_tat_ca_dinh(hinh, ds_dinh, tol: float = 1e-5) -> bool:
    """True nếu mọi điểm trong `ds_dinh` đều nằm trong hoặc trên biên đa giác `hinh`."""
    canh = [(hinh[i], hinh[(i + 1) % len(hinh)]) for i in range(len(hinh))]
    return all(_nam_trong(p, hinh) or any(_cach_doan(p, a, b) <= tol for a, b in canh) for p in ds_dinh)


class TestCadAamaWave1(unittest.TestCase):
    """Hạng mục 1: Nâng cấp `doc_rap.py` chuẩn AAMA/ASTM."""

    def test_01_doc_v_notch_va_t_notch_layer4_va_bien_doi(self) -> None:
        doc = ezdxf.new("R2000", units=4)
        blk = _tao_block_co_ban(
            doc,
            "THAN_M",
            [(0.0, 0.0), (200.0, 0.0), (200.0, 120.0), (0.0, 120.0)],
            piece_name="THAN",
            size="M",
        )
        # V-notch bằng LWPOLYLINE 3 đỉnh trên layer 4
        blk.add_lwpolyline([(100.0, 0.0), (105.0, 8.0), (110.0, 0.0)], close=False, dxfattribs={"layer": "4"})
        # T-notch bằng 2 đoạn LINE nối nhau tạo chữ T trên layer 4
        blk.add_line((200.0, 60.0), (190.0, 60.0), dxfattribs={"layer": "4"})
        blk.add_line((190.0, 55.0), (190.0, 65.0), dxfattribs={"layer": "4"})
        # 1 dấu bấm điểm truyền thống (POINT) và 1 LINE đơn để bảo toàn tương thích ngược
        blk.add_point((50.0, 120.0), dxfattribs={"layer": "4"})
        blk.add_line((20.0, 0.0), (20.0, 5.0), dxfattribs={"layer": "4"})

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "notch.dxf"
            doc.saveas(str(p))
            rap = doc_rap(str(p), ["M"])

        ct = rap["M"][0]
        self.assertEqual(len(ct.dau_bam_net), 2)
        self.assertEqual(len(ct.dau_bam), 2)
        for net in ct.dau_bam_net:
            self.assertGreaterEqual(len(net), 2)
            self.assertLessEqual(len(net), 5)

        # bien_doi() phải xoay + dời cả dau_bam_net và giữ nguyên ma_vai
        ct_quay = bien_doi(ct, lambda pts: doi(xoay(pts, 90.0), 10.0, 20.0))
        self.assertEqual(ct_quay.ma_vai, ct.ma_vai)
        self.assertEqual(len(ct_quay.dau_bam_net), len(ct.dau_bam_net))
        for goc_net, quay_net in zip(ct.dau_bam_net, ct_quay.dau_bam_net):
            ky_vong = doi(xoay(goc_net, 90.0), 10.0, 20.0)
            for p_a, p_b in zip(quay_net, ky_vong):
                self.assertAlmostEqual(p_a[0], p_b[0], places=6)
                self.assertAlmostEqual(p_a[1], p_b[1], places=6)

    def test_02_mo_doi_fold_line_layer11_va_tat_mo_doi(self) -> None:
        doc = ezdxf.new("R2000", units=4)
        # Nửa thân hình thang (trục gập x = 0 từ (0, 0) đến (0, 200))
        nua_hinh = [(0.0, 0.0), (150.0, 0.0), (130.0, 200.0), (0.0, 200.0)]
        dt_nua = dien_tich(nua_hinh)
        blk = _tao_block_co_ban(
            doc,
            "THAN_GAP_M",
            nua_hinh,
            piece_name="THAN_TRUOC",
            size="M",
            canh_soi=((10.0, 20.0), (10.0, 180.0)),  # canh sợi dọc song song trục gập
        )
        # Đường gập trên layer 11 trùng cạnh (0,0)-(0,200)
        blk.add_line((0.0, 0.0), (0.0, 200.0), dxfattribs={"layer": "11"})
        # Dấu bấm (1 trên trục, 1 ngoài trục) + đường may chạm trục
        blk.add_point((0.0, 100.0), dxfattribs={"layer": "4"})
        blk.add_point((80.0, 0.0), dxfattribs={"layer": "4"})
        blk.add_lwpolyline([(0.0, 10.0), (140.0, 10.0)], close=False, dxfattribs={"layer": "14"})

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "fold.dxf"
            doc.saveas(str(p))
            rap_mo = doc_rap(str(p), ["M"], mo_doi_fold=True)
            rap_giu_nua = doc_rap(str(p), ["M"], mo_doi_fold=False)

        ct_mo = rap_mo["M"][0]
        ct_nua = rap_giu_nua["M"][0]
        self.assertFalse(tu_cat(ct_mo.hinh))
        self.assertAlmostEqual(dien_tich(ct_mo.hinh), 2.0 * dt_nua, delta=1e-3)
        self.assertAlmostEqual(dien_tich(ct_nua.hinh), dt_nua, delta=1e-3)
        # 1 dấu trên trục giữ nguyên 1 điểm + 1 dấu ngoài trục thành 2 điểm = 3 dấu bấm
        self.assertEqual(len(ct_mo.dau_bam), 3)
        # Đường may chạm trục được nối liền qua trục gấp
        self.assertEqual(len(ct_mo.duong_may), 1)
        self.assertGreaterEqual(len(ct_mo.duong_may[0]), 3)

    def test_03_mo_doi_fold_bang_text_fold(self) -> None:
        doc = ezdxf.new("R2000", units=4)
        nua_hinh = [(0.0, 0.0), (100.0, 0.0), (100.0, 80.0), (0.0, 80.0)]
        blk = _tao_block_co_ban(
            doc,
            "CO_AO_M",
            nua_hinh,
            piece_name="CO_AO",
            size="M",
        )
        # Đường gấp đặt ở layer 8 kèm chữ "CUT ON FOLD" sát cạnh trái x = 0
        blk.add_line((0.0, 0.0), (0.0, 80.0), dxfattribs={"layer": "8"})
        blk.add_text("CUT ON FOLD", dxfattribs={"layer": "8", "insert": (0.2, 40.0)})

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "fold_txt.dxf"
            doc.saveas(str(p))
            rap = doc_rap(str(p), ["M"], mo_doi_fold=True)

        ct = rap["M"][0]
        self.assertFalse(tu_cat(ct.hinh))
        self.assertAlmostEqual(dien_tich(ct.hinh), 2.0 * 100.0 * 80.0, delta=1e-3)
        self.assertEqual(len(ct.duong_noi_bo), 0, "Đường gập không được đọc nhầm thành đường nội bộ")

    def test_04_ma_vai_va_tach_rap_theo_ma_vai(self) -> None:
        doc = ezdxf.new("R2000", units=4)
        rect = [(0.0, 0.0), (120.0, 0.0), (120.0, 80.0), (0.0, 80.0)]
        _tao_block_co_ban(doc, "B1", rect, piece_name="THAN", size="S", extra_text=["Fabric: SELF"])
        _tao_block_co_ban(doc, "B2", rect, piece_name="TUI_LOT", size="S", extra_text=["Material: Lining"])
        _tao_block_co_ban(doc, "B3", rect, piece_name="NEP_CO", size="S", extra_text=["Category: Fusing"])
        _tao_block_co_ban(doc, "B4", rect, piece_name="THAN", size="M", extra_text=["Fabric: SHELL"])
        _tao_block_co_ban(doc, "B5", rect, piece_name="TUI_LOT", size="M", extra_text=["Fabric: LINING"])
        _tao_block_co_ban(doc, "B6", rect, piece_name="NEP_CO", size="M", extra_text=["Material: Interlining"])

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "fabrics.dxf"
            doc.saveas(str(p))
            rap = doc_rap(str(p), ["S", "M"])

        tach = tach_rap_theo_ma_vai(rap)
        self.assertEqual(set(tach.keys()), {"CHINH", "LOT", "KEO"})
        self.assertEqual([c.ten for c in tach["CHINH"]["S"]], ["THAN"])
        self.assertEqual([c.ten for c in tach["LOT"]["M"]], ["TUI_LOT"])
        self.assertEqual([c.ten for c in tach["KEO"]["S"]], ["NEP_CO"])

    def test_05_doc_rap_kem_rul_nhay_size_chuan(self) -> None:
        doc = ezdxf.new("R2000", units=4)
        # Hình chữ nhật mẫu size M: 100 x 60 mm
        dinh = [(0.0, 0.0), (100.0, 0.0), (100.0, 60.0), (0.0, 60.0)]
        blk = _tao_block_co_ban(doc, "THAN_MAU", dinh, piece_name="THAN", size="M")
        # Điểm nhảy size trên layer 2 tương ứng 4 góc
        for pt in dinh:
            blk.add_point(pt, dxfattribs={"layer": "2"})

        rul_txt = "\n".join([
            "SIZE LIST: S M L",
            "SAMPLE SIZE: M",
            "RULE: 1",
            "0 0  0 0  0 0",
            "RULE: 2",
            "-10 0  0 0  10 0",
            "RULE: 3",
            "-10 -5  0 0  10 5",
            "RULE: 4",
            "0 -5  0 0  0 5",
            "END",
        ])
        with tempfile.TemporaryDirectory() as tmp:
            p_dxf = Path(tmp) / "mau.dxf"
            p_rul = Path(tmp) / "mau.rul"
            doc.saveas(str(p_dxf))
            p_rul.write_text(rul_txt, encoding="utf-8")
            rap = doc_rap_kem_rul(str(p_dxf), str(p_rul), ["S", "M", "L"])

        self.assertEqual(set(rap.keys()), {"S", "M", "L"})
        # S = 90x55, M = 100x60, L = 110x65
        for sz, (w_exp, h_exp) in (("S", (90.0, 55.0)), ("M", (100.0, 60.0)), ("L", (110.0, 65.0))):
            ct = rap[sz][0]
            x0, y0, x1, y1 = hop_bao(ct.hinh)
            self.assertAlmostEqual(x1 - x0, w_exp, places=4)
            self.assertAlmostEqual(y1 - y0, h_exp, places=4)
            self.assertFalse(tu_cat(ct.hinh))

    def test_06_lam_sach_tu_cat_phinh_ngoai_hinh_so_8_va_vong_xoan(self) -> None:
        # Trường hợp 1: hình số 8 (nơ bướm)
        so_8 = [(0.0, 0.0), (100.0, 100.0), (100.0, 0.0), (0.0, 100.0)]
        self.assertTrue(tu_cat(so_8))
        kq_8 = lam_sach_tu_cat_phinh_ngoai(so_8)
        self.assertFalse(tu_cat(kq_8))
        self.assertGreaterEqual(dien_tich(kq_8), dien_tich(so_8))
        self.assertTrue(_kiem_chua_tat_ca_dinh(kq_8, so_8))

        # Trường hợp 2: đa giác chữ nhật có vòng xoắn nhỏ trên một cạnh (cắt chéo rõ tại ~ (55.4, 54.6))
        vong_xoan = [
            (0.0, 0.0), (100.0, 0.0), (100.0, 50.0),
            (60.0, 50.0), (48.0, 62.0), (62.0, 62.0), (50.0, 48.0), (40.0, 50.0),
            (0.0, 50.0),
        ]
        self.assertTrue(tu_cat(vong_xoan))
        kq_vx = lam_sach_tu_cat_phinh_ngoai(vong_xoan)
        self.assertFalse(tu_cat(kq_vx))
        self.assertGreaterEqual(dien_tich(kq_vx), dien_tich(vong_xoan) - 1e-6)
        self.assertTrue(_kiem_chua_tat_ca_dinh(kq_vx, vong_xoan))

    def test_07_doc_rap_tu_sua_tu_cat_false_raise_va_true_thanh_cong(self) -> None:
        doc = ezdxf.new("R2000", units=4)
        so_8 = [(0.0, 0.0), (100.0, 80.0), (100.0, 0.0), (0.0, 80.0)]
        _tao_block_co_ban(doc, "LOI_M", so_8, piece_name="MANH_LOI", size="M")

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "self_intersect.dxf"
            doc.saveas(str(p))
            with self.assertRaises(ValueError):
                doc_rap(str(p), ["M"], tu_sua_tu_cat=False)
            rap_ok = doc_rap(str(p), ["M"], tu_sua_tu_cat=True)

        ct = rap_ok["M"][0]
        self.assertFalse(tu_cat(ct.hinh))
        self.assertGreater(dien_tich(ct.hinh), 0.0)


class TestCncIsoCutWave1(unittest.TestCase):
    """Hạng mục 2: Tối ưu đường cắt CNC, xuất ISO `.cut` và HPGL `.plt`."""

    def _tao_so_do_nhieu_manh(self) -> tuple[dict[str, list[ChiTiet]], SoDo, CauHinh]:
        hinh = ((0.0, 0.0), (140.0, 0.0), (140.0, 90.0), (0.0, 90.0))
        ct = ChiTiet(
            "MANH",
            "M",
            hinh,
            1,
            dau_bam=((70.0, 0.0),),
            dau_dui=((70.0, 45.0),),
            duong_noi_bo=(((20.0, 20.0), (120.0, 20.0)),),
            dau_bam_net=(((65.0, 90.0), (70.0, 82.0), (75.0, 90.0)),),
        )
        rap = {"M": [ct]}
        # Cố ý đặt thứ tự nhảy ziczac xa nhau qua lại để kiểm rõ hiệu quả giảm air_travel
        toa_do = [
            (0.0, 0.0), (1200.0, 900.0), (160.0, 0.0), (1040.0, 900.0),
            (320.0, 0.0), (880.0, 900.0), (480.0, 0.0), (720.0, 900.0),
            (640.0, 0.0), (560.0, 900.0), (800.0, 0.0), (400.0, 900.0),
            (2100.0, 900.0), (2100.0, 0.0), (2400.0, 900.0), (2400.0, 0.0),
        ]
        vi_tri = tuple(ViTri("MANH|M", 0.0, x, y) for x, y in toa_do)
        dai = 2600.0
        kho = 1200.0
        hs = len(vi_tri) * dien_tich(hinh) / (dai * kho)
        cfg = CauHinh(don_hang={"M": len(vi_tri)}, kho_vai=kho, dai_toi_da=4000.0)
        return rap, SoDo((len(vi_tri),), dai, hs, vi_tri), cfg

    def test_08_toi_uu_thu_tu_cat_cnc_giam_air_travel_ro_ret(self) -> None:
        rap, sd, _ = self._tao_so_do_nhieu_manh()
        buoc, tk = toi_uu_thu_tu_cat_cnc(sd, rap, chieu_rong_cua_so_mm=1800.0)
        self.assertEqual(len(buoc), len(sd.vi_tri))
        self.assertEqual(tk["so_cua_so"], 2)
        self.assertLess(tk["air_travel_sau_mm"], tk["air_travel_truoc_mm"])
        self.assertGreater(tk["giam_air_travel_pct"], 25.0)
        self.assertGreater(tk["quang_duong_cat_mm"], 0.0)
        self.assertGreater(tk["uoc_tinh_thoi_gian_cat_s"], 0.0)
        # Cửa sổ 0 phải cắt hết trước cửa sổ 1
        ds_cs = [b["cua_so"] for b in buoc]
        self.assertEqual(ds_cs, sorted(ds_cs))

    def test_09_xuat_iso_cut_va_plt_va_dxf_hop_le(self) -> None:
        rap, sd, cfg = self._tao_so_do_nhieu_manh()
        with tempfile.TemporaryDirectory() as tmp:
            p_cut = Path(tmp) / "marker.cut"
            ra_cut, tk = xuat_iso_cut(sd, rap, cfg, p_cut, toi_uu_cnc=True)
            self.assertTrue(ra_cut.is_file())
            noi_dung = ra_cut.read_text(encoding="ascii")
            self.assertIn("H1*", noi_dung)
            self.assertIn("N1*", noi_dung)
            self.assertIn("M43*", noi_dung)
            self.assertIn("M44*", noi_dung)
            self.assertIn("M15*", noi_dung)
            self.assertIn("M14*", noi_dung)
            self.assertTrue(noi_dung.strip().endswith("M0*"))
            self.assertLess(tk["air_travel_sau_mm"], tk["air_travel_truoc_mm"])

            # Trong mảnh N1*, dấu bấm M43*/dấu dùi M44* phải xuất hiện trước nét biên ngoài cuối cùng
            doan_n1 = noi_dung.split("N1*", 1)[1].split("N2*", 1)[0]
            self.assertLess(doan_n1.index("M43*"), doan_n1.rindex("M15*"))
            self.assertLess(doan_n1.index("M44*"), doan_n1.rindex("M15*"))

            # HPGL/PLT hợp lệ
            p_plt = xuat_plt(sd, rap, cfg, Path(tmp) / "marker.plt", toi_uu_cnc=True)
            plt_txt = p_plt.read_text(encoding="ascii")
            self.assertTrue(plt_txt.startswith("IN;SP1;"))
            self.assertIn("SP2;", plt_txt)
            self.assertTrue(plt_txt.strip().endswith("SP0;PG;"))

            # xuat() giữ đúng cặp CAT -> CHU và có vẽ thêm dau_bam_net trên layer 4
            xuat(sd, rap, cfg, Path(tmp) / "marker_all", ghi_plt=False)
            doc_out = ezdxf.readfile(str(Path(tmp) / "marker_all.dxf"))
            lwp_layer4 = [e for e in doc_out.modelspace() if e.dxf.layer == "4" and e.dxftype() == "LWPOLYLINE"]
            self.assertEqual(len(lwp_layer4), len(sd.vi_tri))


class TestErpPreCostingAndShadowWave1(unittest.TestCase):
    """Hạng mục 3A: `erp.py` — góc chi tiết, quy tắc mở rộng, Pre-Costing (<60s), Shadow Mode."""

    def test_10_goc_theo_chi_tiet_va_doc_quy_tac_mo_rong(self) -> None:
        cfg = CauHinh(che_do_canh_soi="mot_chieu")
        # Không truyền góc riêng -> fallback goc_cho_phep
        self.assertEqual(goc_theo_chi_tiet("THAN", cfg), (0.0,))
        # Có bảng góc riêng ngoài -> trả góc đã chuẩn hóa [0, 360)
        self.assertEqual(goc_theo_chi_tiet("VIEN_CO", cfg, {"VIEN_CO": [270, 90, 0, 360]}), (0.0, 90.0, 270.0))

        mr = doc_quy_tac_mo_rong({
            "goc_chi_tiet": {"VIEN_CO": [0, 90, 180, 270]},
            "chu_ky_soc_x": 30.0,
            "chu_ky_soc_y": 25.0,
            "dung_sai_soc": 1.5,
            "nhom_canh_soc": [["THAN_TRUOC", "THAN_SAU"]],
            "vung_loi_vai": [[100.0, 50.0, 250.0, 200.0]],
        })
        self.assertEqual(mr["goc_chi_tiet"]["VIEN_CO"], (0.0, 90.0, 180.0, 270.0))
        self.assertEqual(mr["chu_ky_soc_x"], 30.0)
        self.assertEqual(mr["vung_loi_vai"], ((100.0, 50.0, 250.0, 200.0),))

        # doc_don_erp vẫn kiểm định chặt quy tắc mở rộng sai
        with self.assertRaises(ValueError):
            doc_don_erp({"vung_loi_vai": [[200, 100, 100, 200]]})

    @unittest.skipUnless(NEST.exists(), "chưa dựng binary nest")
    def test_11_chay_pre_costing_duoi_60s_va_so_sanh_2_kho_vai(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "rap_mau.dxf"
            tao_rap_mau(str(p), ["S", "M"])
            rap = doc_rap(str(p), ["S", "M"])

        cfg = CauHinh(
            don_hang={"S": 100, "M": 200},
            kho_vai=1750.0,
            dai_toi_da=8000.0,
            lop_toi_da=100,
            buoc_lop=10,
            ban_toi_da=3,
            ao_toi_da=4,
            bien_khe=1.0005,
            luong=4,
        )
        t0 = time.monotonic()
        kq = chay_pre_costing(
            rap,
            cfg,
            uu_tien="re_nhat",
            ngan_sach_giay=25.0,
            kho_vai_so_sanh=[1650.0, 1750.0],
        )
        dt = time.monotonic() - t0
        self.assertLess(dt, 60.0)
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(kq["tong_ao_dat"], 300)
        self.assertEqual(kq["tong_ao_cat"], 300)
        self.assertGreater(kq["tong_vai_m"], 0.0)
        self.assertGreater(kq["dinh_muc_m_moi_ao"], 0.0)
        self.assertGreater(kq["hieu_suat_tb_pct"], 0.0)
        self.assertGreaterEqual(kq["min_gap_mm"], 1.0005 - 1e-6)
        # Bảng độ nhạy (-1, +1, +2 điểm %)
        self.assertEqual([r["chenh_hieu_suat_pp"] for r in kq["do_nhay_hieu_suat"]], [-1.0, 1.0, 2.0])
        self.assertGreater(kq["do_nhay_hieu_suat"][0]["tong_vai_m"], kq["tong_vai_m"])
        self.assertLess(kq["do_nhay_hieu_suat"][1]["tong_vai_m"], kq["tong_vai_m"])
        # So sánh 2 khổ vải
        self.assertEqual(len(kq["so_sanh_kho_vai"]), 2)
        self.assertIn(kq["kho_khuyen_nghi_mm"], (1650.0, 1750.0))
        self.assertGreaterEqual(kq["tiet_kiem_so_voi_kho_goc_dong"], 0.0)

    def test_12_doi_chung_shadow_mode_nhap_so_lieu(self) -> None:
        erp_ai = {
            "tong_ao_dat": 500,
            "tong_ao_cat": 500,
            "tong_vai_m": 400.0,
            "hieu_suat_tb_pct": 82.0,
            "chi_phi_vai_dong": 400.0 * 60000,
            "so_do": [{"lop": 100, "dai_mm": 3960.0}],
        }
        cfg = CauHinh(gia_vai=60000, dau_ban=40.0, kho_vai=1750.0)

        # Đối chứng theo tổng vải xưởng
        kq1 = doi_chung_shadow_mode(erp_ai, tong_vai_xuong_m=420.0, cfg=cfg, san_luong_nam=100000)
        self.assertAlmostEqual(kq1["tiet_kiem_vai_m"], 20.0, places=4)
        self.assertAlmostEqual(kq1["tiet_kiem_pct"], 20.0 / 420.0 * 100.0, places=2)
        self.assertAlmostEqual(kq1["tiet_kiem_dong"], 20.0 * 60000, places=2)
        self.assertAlmostEqual(kq1["tiet_kiem_nam_uoc_tinh_dong"], 20.0 * 60000 * 200, places=2)
        self.assertGreater(kq1["chenh_hieu_suat_pp"], 0.0)
        self.assertIn("tiết kiệm", kq1["ket_luan"].lower())

        # Đối chứng theo hiệu suất xưởng
        kq2 = doi_chung_shadow_mode(erp_ai, hieu_suat_xuong_pct=78.0, cfg=cfg, san_luong_nam=100000)
        self.assertGreater(kq2["vai_xuong_m"], kq2["vai_ai_m"])
        self.assertAlmostEqual(kq2["chenh_hieu_suat_pp"], 4.0, places=2)

    def test_13_doi_chung_shadow_mode_doc_file_dxf_so_do_xuong(self) -> None:
        # Dựng file DXF sơ đồ xưởng dài 4200 mm, khổ 1500 mm, tổng diện tích cắt 4,800,000 mm² -> HS ≈ 76.19%
        doc = ezdxf.new("R2000", units=4)
        msp = doc.modelspace()
        msp.add_lwpolyline([(0, 0), (4200, 0), (4200, 1500), (0, 1500)], close=True, dxfattribs={"layer": "KHO_VAI"})
        # 4 mảnh 1000 x 1200 mm xếp cách nhau đến x = 4200 mm
        for x0 in (0.0, 1050.0, 2100.0, 3200.0):
            msp.add_lwpolyline(
                [(x0, 0.0), (x0 + 1000.0, 0.0), (x0 + 1000.0, 1200.0), (x0, 1200.0)],
                close=True,
                dxfattribs={"layer": "CAT"},
            )
        erp_ai = {
            "tong_ao_dat": 400,
            "tong_ao_cat": 400,
            "tong_vai_m": 404.0,  # 100 lớp * (4000 + 40) / 1000
            "hieu_suat_tb_pct": 80.0,
            "chi_phi_vai_dong": 404.0 * 60000,
            "so_do": [{"lop": 100, "dai_mm": 4000.0}],
        }
        cfg = CauHinh(gia_vai=60000, dau_ban=40.0, kho_vai=1500.0)
        with tempfile.TemporaryDirectory() as tmp:
            p_dxf = Path(tmp) / "xuong_marker.dxf"
            doc.saveas(str(p_dxf))
            kq = doi_chung_shadow_mode(erp_ai, file_dxf_xuong=p_dxf, cfg=cfg, san_luong_nam=80000)

        self.assertEqual(kq["nguon_xuong"], "dxf")
        self.assertIsNotNone(kq["thong_tin_dxf_xuong"])
        self.assertAlmostEqual(kq["thong_tin_dxf_xuong"]["dai_xuong_mm"], 4200.0, places=2)
        self.assertAlmostEqual(kq["hieu_suat_xuong_pct"], 76.19, places=2)
        # 100 lớp * (4200 + 40) / 1000 = 424.0 m -> tiết kiệm 20.0 m
        self.assertAlmostEqual(kq["vai_xuong_m"], 424.0, places=3)
        self.assertAlmostEqual(kq["tiet_kiem_vai_m"], 20.0, places=3)
        self.assertGreater(kq["tiet_kiem_nam_uoc_tinh_dong"], 0.0)


class TestCliAndWebWave1(unittest.TestCase):
    """Hạng mục 3B: CLI cờ mới và 4 nhóm Web API Wave 1."""

    def test_14_cli_help_du_co_moi(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "giac", "--help"],
            cwd=str(Path(__file__).resolve().parents[1]),
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout
        for flag in ("--tu-sua-tu-cat", "--rul", "--ma-vai", "--xuat-cut", "--pre-costing", "--goc-chi-tiet"):
            self.assertIn(flag, out, f"CLI --help thiếu cờ {flag}")

    def test_15_web_shadow_compare_handler_truc_tiep_khong_can_socket(self) -> None:
        erp_ai = {
            "tong_ao_dat": 200,
            "tong_ao_cat": 200,
            "tong_vai_m": 150.0,
            "hieu_suat_tb_pct": 83.5,
            "chi_phi_vai_dong": 150.0 * 70000,
            "so_do": [{"lop": 50, "dai_mm": 2960.0}],
        }
        kq = web_app._xu_ly_shadow_compare({
            "erp_ai": erp_ai,
            "tong_vai_xuong_m": 162.0,
            "san_luong_nam": 50000,
        })
        self.assertAlmostEqual(kq["tiet_kiem_vai_m"], 12.0, places=4)
        self.assertGreater(kq["tiet_kiem_dong"], 0.0)

        # Kiểm thêm trường hợp dxf_xuong_base64
        doc = ezdxf.new("R2000", units=4)
        msp = doc.modelspace()
        msp.add_lwpolyline([(0, 0), (3200, 0), (3200, 1500), (0, 1500)], close=True, dxfattribs={"layer": "KHO_VAI"})
        msp.add_lwpolyline([(0, 0), (3200, 0), (3200, 1100), (0, 1100)], close=True, dxfattribs={"layer": "CAT"})
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "x.dxf"
            doc.saveas(str(p))
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        kq_b64 = web_app._xu_ly_shadow_compare({
            "erp_ai": erp_ai,
            "dxf_xuong_base64": b64,
            "gia_vai": 70000,
            "dau_ban": 40.0,
        })
        self.assertEqual(kq_b64["nguon_xuong"], "dxf")
        self.assertAlmostEqual(kq_b64["vai_xuong_m"], 50 * (3200 + 40) / 1000.0, places=3)

    @unittest.skipUnless(NEST.exists(), "chưa dựng binary nest")
    def test_16_web_precosting_handler_va_so_sanh_kho(self) -> None:
        kq = web_app._xu_ly_precosting({
            "preset": "rap_mau",
            "don_hang": {"S": 100, "M": 100},
            "kho_vai": 1750.0,
            "dai_toi_da": 8000.0,
            "lop_toi_da": 100,
            "buoc_lop": 10,
            "ban_toi_da": 2,
            "ao_toi_da": 2,
            "ngan_sach_giay": 20.0,
            "kho_vai_so_sanh": [1700.0, 1750.0],
            "luong": 4,
        })
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertLess(kq["thoi_gian_giay"], 60.0)
        self.assertEqual(len(kq["so_sanh_kho_vai"]), 2)
        self.assertIsNotNone(kq["kho_khuyen_nghi_mm"])

    @unittest.skipUnless(NEST.exists(), "chưa dựng binary nest")
    def test_17_web_multi_roll_handler_schema_c2_c3(self) -> None:
        kq = web_app._xu_ly_multi_roll({
            "preset": "rap_mau",
            "don_hang": {"S": 100, "M": 100},
            "dai_toi_da": 8000.0,
            "lop_toi_da": 100,
            "buoc_lop": 10,
            "ban_toi_da": 3,
            "ao_toi_da": 2,
            "giay_moi_so_do": 1.0,
            "so_lan_giac": 3,
            "luong": 4,
            "nguong_gom_co": 0.005,
            "cuon_vai": [
                {"ma_cuon": "L1-A", "kho_vai": 1750.0, "dai_m": 250.0, "lo_mau": "L1", "do_co_x": 0.02, "do_co_y": 0.01},
                {"ma_cuon": "L2-A", "kho_vai": 1800.0, "dai_m": 250.0, "lo_mau": "L2", "do_co_x": 0.01, "do_co_y": 0.005},
            ],
        })
        for key in (
            "hop_le", "loi", "nhom", "tong_ao_dat", "tong_ao_cat",
            "tong_vai_m", "tong_dau_cay_du_m", "tong_so_ban", "tong_chi_phi_dong",
        ):
            self.assertIn(key, kq)
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(kq["tong_ao_dat"], 200)
        self.assertEqual(kq["tong_ao_cat"], 200)
        self.assertEqual(len(kq["nhom"]), 2)
        self.assertEqual({n["lo_mau"] for n in kq["nhom"]}, {"L1", "L2"})

    @unittest.skipUnless(NEST.exists(), "chưa dựng binary nest")
    def test_18_web_export_cut_va_plan_mo_rong(self) -> None:
        phien, erp, _, _, _ = web_app._xu_ly_chay_ke_hoach({
            "preset": "rap_mau",
            "don_hang": {"S": 100, "M": 100},
            "kho_vai": 1750.0,
            "dai_toi_da": 8000.0,
            "lop_toi_da": 100,
            "buoc_lop": 10,
            "ban_toi_da": 2,
            "ao_toi_da": 2,
            "giay_moi_so_do": 1.0,
            "so_lan_giac": 2,
            "luong": 4,
            "tu_sua_tu_cat": True,
            "ma_vai": "CHINH",
            "goc_chi_tiet": {"VIEN_CO": [0, 90, 180, 270]},
            "chu_ky_soc_x": 40.0,
            "chu_ky_soc_y": 30.0,
            "vung_loi_vai": [[6500.0, 1500.0, 6800.0, 1700.0]],
        })
        self.assertTrue(erp["hop_le"], erp["loi"])
        ty_le = phien.ds_ty_le[0]
        sd = phien.da_giac[ty_le]
        raw_cut, mime, filename, extra = web_app._xuat_tep(phien, 0, ty_le, sd, "cut")
        self.assertEqual(filename, "so_do_1.cut")
        self.assertIn("text/plain", mime)
        self.assertIn("X-CNC-Air-Travel-Saved-Pct", extra)
        self.assertIn("X-CNC-Air-Travel-Before-Mm", extra)
        self.assertIn("X-CNC-Air-Travel-After-Mm", extra)
        txt = raw_cut.decode("ascii")
        self.assertIn("H1*", txt)
        self.assertIn("M15*", txt)
        self.assertIn("M14*", txt)
        self.assertTrue(txt.strip().endswith("M0*"))

    @unittest.skipUnless(NEST.exists(), "chưa dựng binary nest")
    def test_19_http_handler_endpoints_moi_khong_phu_thuoc_socket(self) -> None:
        """Kiểm định toàn bộ luồng HTTP của `GiacRequestHandler` (routing, status, header, JSON/binary) trong bộ nhớ."""

        class _FakeSocket:
            def __init__(self, raw_req: bytes) -> None:
                self._r = io.BytesIO(raw_req)
                self._w = io.BytesIO()

            def makefile(self, mode: str, *_args, **_kwargs):
                return self._r if "r" in mode else self._w

            def sendall(self, data: bytes) -> None:
                self._w.write(data)

        class _FakeServer:
            def __init__(self) -> None:
                self.kho_phien = web_app.KhoPhien()
                self.quiet = True

        fake_server = _FakeServer()

        def call_http(method: str, path: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, str], bytes]:
            body = json.dumps(payload).encode("utf-8") if payload is not None else b""
            lines = [
                f"{method} {path} HTTP/1.1",
                "Host: localhost",
                "Connection: close",
            ]
            if payload is not None:
                lines.append("Content-Type: application/json")
                lines.append(f"Content-Length: {len(body)}")
            raw_req = ("\r\n".join(lines) + "\r\n\r\n").encode("ascii") + body
            sock = _FakeSocket(raw_req)
            web_app.GiacRequestHandler(sock, ("127.0.0.1", 0), fake_server)  # type: ignore[arg-type]
            raw_resp = sock._w.getvalue()
            head_bytes, resp_body = raw_resp.split(b"\r\n\r\n", 1)
            head_lines = head_bytes.decode("iso-8859-1").split("\r\n")
            status = int(head_lines[0].split(" ", 2)[1])
            headers: dict[str, str] = {}
            for line in head_lines[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    headers[k.strip().lower()] = v.strip()
            return status, headers, resp_body

        # 1. GET /api/health
        code, _, body = call_http("GET", "/api/health")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body.decode("utf-8"))["ok"])

        # 2. POST /api/plan -> POST /api/export (dinh_dang="cut") -> POST /api/shadow-compare
        code, _, body = call_http("POST", "/api/plan", {
            "preset": "rap_mau",
            "don_hang": {"S": 100, "M": 100},
            "kho_vai": 1750.0,
            "dai_toi_da": 8000.0,
            "lop_toi_da": 100,
            "buoc_lop": 10,
            "ban_toi_da": 2,
            "ao_toi_da": 2,
            "giay_moi_so_do": 1.0,
            "so_lan_giac": 2,
            "luong": 4,
        })
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        plan = json.loads(body.decode("utf-8"))
        sid = plan["session_id"]

        code, hdrs, raw_cut = call_http("POST", "/api/export", {
            "session_id": sid,
            "so_do_index": 0,
            "dinh_dang": "cut",
        })
        self.assertEqual(code, 200)
        self.assertIn("x-cnc-air-travel-saved-pct", hdrs)
        self.assertIn("x-cnc-air-travel-before-mm", hdrs)
        self.assertIn("x-cnc-air-travel-after-mm", hdrs)
        self.assertIn('filename="so_do_1.cut"', hdrs.get("content-disposition", ""))
        self.assertIn(b"H1*", raw_cut)
        self.assertIn(b"M0*", raw_cut)

        code, _, body = call_http("POST", "/api/shadow-compare", {
            "session_id": sid,
            "tong_vai_xuong_m": plan["erp"]["tong_vai_m"] + 15.0,
            "san_luong_nam": 100000,
        })
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        sh = json.loads(body.decode("utf-8"))
        self.assertAlmostEqual(sh["tiet_kiem_vai_m"], 15.0, places=3)

        # 3. POST /api/precosting
        code, _, body = call_http("POST", "/api/precosting", {
            "preset": "rap_mau",
            "don_hang": {"S": 100, "M": 100},
            "kho_vai": 1750.0,
            "dai_toi_da": 8000.0,
            "lop_toi_da": 100,
            "buoc_lop": 10,
            "ban_toi_da": 2,
            "ao_toi_da": 2,
            "ngan_sach_giay": 20.0,
            "kho_vai_so_sanh": [1700.0, 1750.0],
            "luong": 4,
        })
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        pc = json.loads(body.decode("utf-8"))
        self.assertTrue(pc["hop_le"], pc["loi"])
        self.assertEqual(len(pc["so_sanh_kho_vai"]), 2)

        # 4. POST /api/plan/multi-roll
        code, _, body = call_http("POST", "/api/plan/multi-roll", {
            "preset": "rap_mau",
            "don_hang": {"S": 100, "M": 100},
            "dai_toi_da": 8000.0,
            "lop_toi_da": 100,
            "buoc_lop": 10,
            "ban_toi_da": 2,
            "ao_toi_da": 2,
            "giay_moi_so_do": 1.0,
            "so_lan_giac": 2,
            "luong": 4,
            "cuon_vai": [
                {"ma_cuon": "R1", "kho_vai": 1750.0, "dai_m": 300.0, "lo_mau": "L1", "do_co_x": 0.01, "do_co_y": 0.01},
            ],
        })
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        mr = json.loads(body.decode("utf-8"))
        self.assertTrue(mr["hop_le"], mr["loi"])
        self.assertEqual(mr["tong_ao_cat"], 200)

    def test_20_doc_rap_dich_diem_da_giac_lom_khong_chia_cho_0(self) -> None:
        """Kiểm bảo vệ `abs(tong) < 1e-12` trong `_dich_diem` trên đa giác lõm gắt."""
        from giac.doc_rap import _dich_diem

        # Đa giác chữ U lõm gắt
        hinh_u = (
            (0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (80.0, 100.0),
            (80.0, 20.0), (20.0, 20.0), (20.0, 100.0), (0.0, 100.0),
        )
        dich = [(float(i), float(i) * 0.5) for i in range(len(hinh_u))]
        for pt in ((10.0, 50.0), (50.0, 10.0), (90.0, 50.0), (20.0, 20.0), (50.0, 50.0)):
            dx, dy = _dich_diem(pt, hinh_u, dich)
            self.assertTrue(math.isfinite(dx) and math.isfinite(dy))


if __name__ == "__main__":
    unittest.main()
