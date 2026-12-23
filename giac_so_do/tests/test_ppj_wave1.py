"""Kiểm thử toàn diện PPJ Wave 1B: góc chi tiết riêng, phân nhóm độ co Denim, chia đơn đa khổ cuộn,
phân bổ cuộn vải giảm đầu cây dư, kiểm định vector vùng lỗi vải & canh sọc/caro.

Chạy (trong giac_so_do/):
    .venv/bin/python -m unittest tests/test_ppj_wave1.py -v
"""
from __future__ import annotations

import dataclasses
import math
import tempfile
import unittest
from pathlib import Path

from giac.cache import tao_khoa
from giac.cau_hinh import CauHinh, CuonVai, NhomDoCo
from giac.doc_rap import ChiTiet, doc_rap
from giac.giac import SoDo, ViTri, bai_toan, dinh_dat, hinh_theo_ma, tu_dinh
from giac.hinh_hoc import hop_bao
from giac.ke_hoach import chon_ke_hoach_da_kho, kho_lam_tron, phan_bo_cuon_vai
from giac.kiem_tra import kiem_canh_soc, kiem_so_do, kiem_tra_da_cuon, kiem_vung_loi_vai
from giac.quy_tac import (
    ap_dung_do_co,
    giac_co_quy_tac,
    goc_cho_phep_chi_tiet,
    goc_khoi_ep_keo,
    gom_khoi_ep_keo,
    phan_nhom_do_co,
)
from giac.ty_le import TyLe, dien_tich
from giac.uoc_tinh import BoUocTinh
from giac.vong_lap import chia_don_theo_nhom_do_co, toi_uu_da_cuon

THU_MUC_DXF = Path(__file__).resolve().parents[1] / "ket_qua" / "ppj_v1" / "dxf"
DXF_DENIM = THU_MUC_DXF / "DN01_esicup_trousers_6size.dxf"


def _hcn(w: float, h: float) -> tuple[tuple[float, float], ...]:
    """Hình chữ nhật góc dưới trái tại (0, 0) kích thước w × h."""
    return ((0.0, 0.0), (float(w), 0.0), (float(w), float(h)), (0.0, float(h)))


def _rap_don_gian(sizes: tuple[str, ...] = ("S", "M", "L")) -> dict[str, list[ChiTiet]]:
    """Rập tổng hợp gọn 3 chi tiết mỗi size, đủ cho kiểm thử nhanh & xác định."""
    rap: dict[str, list[ChiTiet]] = {}
    for idx, s in enumerate(sizes):
        k = 1.0 + 0.08 * idx
        rap[s] = [
            ChiTiet("THAN", s, _hcn(320.0 * k, 220.0 * k), 1),
            ChiTiet("TAY", s, _hcn(180.0 * k, 120.0 * k), 1),
            ChiTiet("CAP", s, _hcn(260.0 * k, 60.0 * k), 1),
        ]
    return rap


def _giac_xep_hang_hop_le(rap, ty_le: TyLe, cfg: CauHinh) -> SoDo:
    """Hàm giác giả hình học vector hợp lệ 100% (khe >= bien_khe + 2 mm, nằm trọn trong khổ vải)."""
    khe = cfg.bien_khe + 2.0
    x = 0.0
    y = 0.0
    dai_hang = 0.0
    vi_tri: list[ViTri] = []
    for s, n in zip(cfg.sizes, ty_le):
        for _ in range(n):
            for ct in rap[s]:
                for _ in range(ct.so_luong):
                    x0, y0, x1, y1 = hop_bao(ct.hinh)
                    w, h = x1 - x0, y1 - y0
                    if h > cfg.kho_vai + 1e-6:
                        return SoDo(ty_le, math.inf, 0.0, ())
                    if y > 0.0 and y + h > cfg.kho_vai - 1e-6:
                        x += dai_hang + khe
                        y = 0.0
                        dai_hang = 0.0
                    vi_tri.append(ViTri(ct.ma, 0.0, x - x0, y - y0))
                    y += h + khe
                    dai_hang = max(dai_hang, w)
    dai = x + dai_hang
    if not vi_tri or dai > cfg.dai_toi_da + 1e-6:
        return SoDo(ty_le, math.inf, 0.0, ())
    hs = dien_tich(rap, ty_le, cfg) / (dai * cfg.kho_vai)
    return SoDo(ty_le, dai, hs, tuple(vi_tri))


def _im_lang(_: str) -> None:
    """Tắt log in ra màn hình khi chạy test."""


class TestBienVaMoRongPPJ(unittest.TestCase):
    def test_validate_cuon_vai_va_nhom_do_co(self) -> None:
        with self.assertRaises(ValueError):
            CuonVai("X", 1500.0, 50.0, do_co_x=0.6)
        with self.assertRaises(ValueError):
            CuonVai("X", 0.0, 50.0)
        with self.assertRaises(ValueError):
            NhomDoCo("X", 0.01, 0.01, ty_trong=-0.1)

    def test_phan_nhom_do_co_tach_theo_nguong_va_cuon_rong(self) -> None:
        self.assertEqual(phan_nhom_do_co([]), [])
        cuon = [
            CuonVai("A1", 1500.0, 20.0, do_co_x=0.010, do_co_y=0.010),
            CuonVai("A2", 1500.0, 20.0, do_co_x=0.014, do_co_y=0.010),
            CuonVai("A3", 1500.0, 20.0, do_co_x=0.018, do_co_y=0.010),
        ]
        # Complete-linkage với ngưỡng 0.005: (0.010, 0.018) lệch 0.008 > 0.005 nên bắt buộc tách thành 2 cụm
        cum = phan_nhom_do_co(cuon, nguong_x=0.005, nguong_y=0.005)
        self.assertEqual(len(cum), 2)
        for nh in cum:
            xs = [c.do_co_x for c in nh["cuon"]]
            self.assertLessEqual(max(xs) - min(xs), 0.005 + 1e-9)

    def test_chia_don_theo_nhom_do_co_bao_toan_size_voi_cat_du_va_nhieu_nhom(self) -> None:
        rap = _rap_don_gian(("S", "M", "L"))
        cfg = CauHinh(
            don_hang={"S": 50, "M": 70, "L": 40},
            kho_vai=1500.0,
            dai_toi_da=4000.0,
            buoc_lop=10,
            lop_toi_da=100,
            ban_toi_da=4,
            ao_toi_da=4,
            cat_du=0.05,
            so_lan_giac=12,
        )
        nhom = [
            NhomDoCo("N1", 0.015, 0.010, ty_trong=0.33),
            NhomDoCo("N2", 0.025, 0.015, ty_trong=0.33),
            NhomDoCo("N3", 0.035, 0.020, ty_trong=0.34),
        ]
        kq = chia_don_theo_nhom_do_co(rap, nhom, cfg, ham_giac=_giac_xep_hang_hop_le, in_ra=_im_lang)
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(len(kq["nhom"]), 3)
        for s in cfg.sizes:
            tong_s = sum(n["don_hang"][s] for n in kq["nhom"])
            self.assertGreaterEqual(tong_s, cfg.don_hang[s])
            self.assertLessEqual(tong_s, math.floor(cfg.don_hang[s] * (1 + cfg.cat_du)))

    def test_chon_ke_hoach_da_kho_rang_buoc_cuon_va_dai_bang_khong_an_toan(self) -> None:
        cfg = CauHinh(don_hang={"S": 20}, buoc_lop=10, lop_toi_da=30, ban_toi_da=2, dau_ban=0.0)
        # Tổng tồn kho G1 là 20m (2 cuộn × 10m), sơ đồ dài 6000 mm -> mỗi cuộn chỉ trải được 1 lớp (6m), tối đa 2 lớp < 10 lớp -> vô nghiệm!
        dai = {"G1": {(1,): 6000.0}}
        kh_khong_siet = chon_ke_hoach_da_kho(dai, {"G1": 120.0}, cfg)
        self.assertIsNotNone(kh_khong_siet)
        kh_siet = chon_ke_hoach_da_kho(dai, {"G1": 120.0}, cfg, cuon_m_theo_nhom={"G1": [10.0] * 12})
        self.assertIsNone(kh_siet)

        # Kiểm tra không chia 0 khi dai + dau_ban == 0
        kh_zero = chon_ke_hoach_da_kho({"G0": {(2,): 0.0}}, {"G0": 10.0}, cfg, cuon_m_theo_nhom={"G0": [5.0, 5.0]})
        self.assertEqual(kh_zero, {"G0": {(2,): (10, 1)}})

    def test_toi_uu_da_cuon_bao_loi_dau_vao_khong_hop_le(self) -> None:
        rap = _rap_don_gian(("S", "M"))
        cfg = CauHinh(don_hang={"S": 20, "M": 20})
        with self.assertRaises(ValueError):
            toi_uu_da_cuon(rap, [], cfg, ham_giac=_giac_xep_hang_hop_le, in_ra=_im_lang)
        with self.assertRaises(ValueError):
            toi_uu_da_cuon(
                rap,
                [CuonVai("TRUNG", 1500.0, 50.0), CuonVai("TRUNG", 1500.0, 50.0)],
                cfg,
                ham_giac=_giac_xep_hang_hop_le,
                in_ra=_im_lang,
            )

    def test_toi_uu_da_cuon_nhieu_size_sinh_cot(self) -> None:
        sizes = ("XS", "S", "M", "L", "XL", "2XL", "3XL")
        rap = _rap_don_gian(sizes)
        cfg = CauHinh(
            don_hang={s: 20 for s in sizes},
            kho_vai=1500.0,
            dai_toi_da=6000.0,
            buoc_lop=10,
            lop_toi_da=40,
            ban_toi_da=8,
            ao_toi_da=6,
            so_lan_giac=16,
            dung_column_generation=True,
            dung_uoc_tinh_thong_minh=True,
        )
        cuon = [
            CuonVai("C-L1-1480", 1480.0, 120.0, lo_mau="L1", do_co_x=0.02, do_co_y=0.01),
            CuonVai("C-L2-1520", 1520.0, 120.0, lo_mau="L2", do_co_x=0.02, do_co_y=0.01),
        ]
        kq = toi_uu_da_cuon(rap, cuon, cfg, uu_tien="re_nhat", ham_giac=_giac_xep_hang_hop_le, in_ra=_im_lang)
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(kiem_tra_da_cuon(rap, kq, cuon, cfg), [])
        self.assertEqual(kq["tong_ao_dat"], 140)
        self.assertEqual(kq["tong_ao_cat"], 140)

    def test_kiem_so_do_va_cung_chieu_ao_voi_goc_chi_tiet(self) -> None:
        rap = _rap_don_gian(("S",))
        cfg = CauHinh(
            don_hang={"S": 20},
            kho_vai=1500.0,
            dai_toi_da=4000.0,
            che_do_canh_soi="cung_chieu_ao",
            goc_chi_tiet={"CAP": (90.0, 270.0)},
        )
        # 2 áo size S: 1 áo chiều 0 (THAN 0°, TAY 0°, CAP 90°), 1 áo chiều 1 (THAN 180°, TAY 180°, CAP 270°)
        sd_ok = SoDo(
            (2,),
            1200.0,
            0.2,
            (
                ViTri("THAN|S", 0.0, 0.0, 0.0),
                ViTri("TAY|S", 0.0, 350.0, 0.0),
                ViTri("CAP|S", 90.0, 650.0, 10.0),
                ViTri("THAN|S", 180.0, 320.0, 600.0),
                ViTri("TAY|S", 180.0, 550.0, 600.0),
                ViTri("CAP|S", 270.0, 600.0, 650.0),
            ),
        )
        self.assertEqual(kiem_so_do(rap, sd_ok, cfg), [])

        # Cố tình đổi cả 2 CAP thành 90° (chiều 0) trong khi có 1 áo quay chiều 1 -> phải báo lỗi cung_chieu_ao
        sd_sai = dataclasses.replace(
            sd_ok,
            vi_tri=(*sd_ok.vi_tri[:5], ViTri("CAP|S", 90.0, 660.0, 400.0)),
        )
        loi = kiem_so_do(rap, sd_sai, cfg)
        self.assertTrue(any("cung_chieu_ao" in e for e in loi), loi)


class TestGocChiTietVaCache(unittest.TestCase):
    def setUp(self) -> None:
        self.rap = _rap_don_gian(("S", "M"))

    def test_cau_hinh_validate_ppj_wave1(self) -> None:
        with self.assertRaises(ValueError):
            CauHinh(chu_ky_soc_x=-1.0)
        with self.assertRaises(ValueError):
            CauHinh(chu_ky_soc_y=math.nan)
        with self.assertRaises(ValueError):
            CauHinh(dung_sai_soc=-0.1)
        with self.assertRaises(ValueError):
            CauHinh(vung_loi_vai=((10.0, 20.0, 10.0, 30.0),))
        with self.assertRaises(ValueError):
            CauHinh(vung_loi_vai=((10.0, 20.0, 50.0, 15.0),))
        with self.assertRaises(ValueError):
            CauHinh(goc_chi_tiet={"CAP": ()})
        with self.assertRaises(ValueError):
            CauHinh(goc_chi_tiet={"CAP": (0.0, math.inf)})

    def test_goc_cho_phep_chi_tiet_chuan_hoa(self) -> None:
        cfg = CauHinh(
            don_hang={"S": 20, "M": 20},
            che_do_canh_soi="mot_chieu",
            goc_chi_tiet={"CAP": (270.0, -270.0, 450.0, 90.0000001, 360.0)},
        )
        self.assertEqual(goc_cho_phep_chi_tiet("CAP", cfg), (0.0, 90.0, 270.0))
        self.assertEqual(goc_cho_phep_chi_tiet("THAN", cfg), (0.0,))

    def test_bai_toan_them_allowed_angles_va_tuong_thich_nguoc(self) -> None:
        cfg_cu = CauHinh(don_hang={"S": 20, "M": 20})
        de_cu = bai_toan(self.rap, (1, 0), cfg_cu)
        self.assertTrue(all("allowed_angles" not in p for p in de_cu["pieces"]))

        cfg_moi = CauHinh(don_hang={"S": 20, "M": 20}, goc_chi_tiet={"CAP": (90.0, 270.0)})
        de_moi = bai_toan(self.rap, (1, 0), cfg_moi)
        theo_id = {p["id"]: p for p in de_moi["pieces"]}
        self.assertEqual(theo_id["CAP|S"]["allowed_angles"], [90.0, 270.0])
        self.assertEqual(theo_id["THAN|S"]["allowed_angles"], [0.0, 180.0])

    def test_kiem_so_do_va_tu_dinh_nhan_90_270_va_bat_goc_sai(self) -> None:
        cfg = CauHinh(
            don_hang={"S": 20, "M": 20},
            kho_vai=1500.0,
            dai_toi_da=4000.0,
            che_do_canh_soi="mot_chieu",
            goc_chi_tiet={"CAP": (90.0, 270.0)},
        )
        hinh = hinh_theo_ma(self.rap)
        # Đặt CAP ở 90° (hình 260×60 xoay 90° quanh (0,0) thành [-60,0]×[0,260], dời tx=650, ty=10 -> [590,650]×[10,270])
        vt_cap_90 = ViTri("CAP|S", 90.0, 650.0, 10.0)
        dinh_cap = dinh_dat(hinh["CAP|S"], vt_cap_90)
        suy = tu_dinh("CAP|S", hinh["CAP|S"], dinh_cap, goc_cho_phep=(90.0, 270.0))
        self.assertAlmostEqual(suy.goc, 90.0, places=6)

        sd_ok = SoDo(
            (1, 0),
            700.0,
            0.3,
            (
                ViTri("THAN|S", 0.0, 0.0, 0.0),
                ViTri("TAY|S", 0.0, 350.0, 0.0),
                vt_cap_90,
            ),
        )
        self.assertEqual(kiem_so_do(self.rap, sd_ok, cfg), [])

        # Đặt CAP ở 270° cũng hợp lệ (xoay 270° thành [0,60]×[-260,0], dời tx=590, ty=270 -> [590,650]×[10,270])
        sd_270 = dataclasses.replace(
            sd_ok, vi_tri=(sd_ok.vi_tri[0], sd_ok.vi_tri[1], ViTri("CAP|S", 270.0, 590.0, 270.0))
        )
        self.assertEqual(kiem_so_do(self.rap, sd_270, cfg), [])

        # Đặt CAP ở 0° khi goc_chi_tiet chỉ cho (90, 270) -> phải báo lỗi
        sd_sai_cap = dataclasses.replace(
            sd_ok, vi_tri=(sd_ok.vi_tri[0], sd_ok.vi_tri[1], ViTri("CAP|S", 0.0, 0.0, 300.0))
        )
        loi_cap = kiem_so_do(self.rap, sd_sai_cap, cfg)
        self.assertTrue(any("CAP|S" in e and "0.0°" in e for e in loi_cap), loi_cap)

        # Đặt THAN ở 90° -> phải báo lỗi vì THAN theo mot_chieu (0°)
        sd_sai_than = dataclasses.replace(
            sd_ok, vi_tri=(ViTri("THAN|S", 90.0, 300.0, 0.0), sd_ok.vi_tri[1], vt_cap_90)
        )
        loi_than = kiem_so_do(self.rap, sd_sai_than, cfg)
        self.assertTrue(any("THAN|S" in e for e in loi_than), loi_than)

    def test_gom_khoi_ep_keo_giao_goc_va_giao_rong(self) -> None:
        cfg_ok = CauHinh(
            don_hang={"S": 20, "M": 20},
            nhom_ep_keo=("TAY", "CAP"),
            goc_chi_tiet={"CAP": (90.0, 180.0)},
        )
        self.assertEqual(goc_khoi_ep_keo(["TAY", "CAP"], cfg_ok), (180.0,))
        rap_khoi, thong_tin = gom_khoi_ep_keo(self.rap, cfg_ok)
        self.assertEqual(len(thong_tin), 2)
        self.assertTrue(any(ct.ten == "#KHOI_EP_KEO" for ct in rap_khoi["S"]))

        cfg_rong = CauHinh(
            don_hang={"S": 20, "M": 20},
            che_do_canh_soi="mot_chieu",
            nhom_ep_keo=("TAY", "CAP"),
            goc_chi_tiet={"CAP": (90.0, 270.0)},
        )
        with self.assertRaises(ValueError):
            gom_khoi_ep_keo(self.rap, cfg_rong)

    def test_cache_phan_biet_khoa_theo_truong_ppj_moi(self) -> None:
        cfg_goc = CauHinh(don_hang={"S": 50, "M": 50})
        k_goc = tao_khoa(self.rap, (1, 1), cfg_goc)
        bien_the = [
            dataclasses.replace(cfg_goc, goc_chi_tiet={"CAP": (90.0, 270.0)}),
            dataclasses.replace(cfg_goc, chu_ky_soc_x=30.0),
            dataclasses.replace(cfg_goc, chu_ky_soc_y=25.0),
            dataclasses.replace(cfg_goc, dung_sai_soc=0.5),
            dataclasses.replace(cfg_goc, nhom_canh_soc=(("THAN", "TAY"),)),
            dataclasses.replace(cfg_goc, vung_loi_vai=((100.0, 100.0, 200.0, 200.0),)),
        ]
        ds_khoa = {tao_khoa(self.rap, (1, 1), c) for c in bien_the}
        self.assertEqual(len(ds_khoa), len(bien_the))
        self.assertNotIn(k_goc, ds_khoa)
        # Thứ tự góc và góc tương đương (450° == 90°) phải cho cùng khóa cache
        k_a = tao_khoa(self.rap, (1, 1), dataclasses.replace(cfg_goc, goc_chi_tiet={"CAP": (270.0, 90.0)}))
        k_b = tao_khoa(self.rap, (1, 1), dataclasses.replace(cfg_goc, goc_chi_tiet={"CAP": (450.0, -90.0)}))
        self.assertEqual(k_a, k_b)


class TestPhanNhomVaChiaDonDoCo(unittest.TestCase):
    def test_phan_nhom_do_co_tat_dinh_va_gia_quyen_dai_m(self) -> None:
        cuon = [
            CuonVai("C1", 1500.0, 10.0, do_co_x=0.020, do_co_y=0.010),
            CuonVai("C2", 1500.0, 30.0, do_co_x=0.024, do_co_y=0.014),
            CuonVai("C3", 1500.0, 25.0, do_co_x=0.040, do_co_y=0.025),
            CuonVai("C4", 1500.0, 25.0, do_co_x=0.044, do_co_y=0.028),
        ]
        kq1 = phan_nhom_do_co(cuon, nguong_x=0.005, nguong_y=0.005)
        kq2 = phan_nhom_do_co(list(reversed(cuon)), nguong_x=0.005, nguong_y=0.005)
        self.assertEqual(kq1, kq2)
        self.assertEqual(len(kq1), 2)
        self.assertAlmostEqual(kq1[0]["do_co_x"], (10 * 0.020 + 30 * 0.024) / 40, places=9)
        self.assertAlmostEqual(kq1[0]["do_co_y"], (10 * 0.010 + 30 * 0.014) / 40, places=9)
        self.assertAlmostEqual(kq1[0]["tong_dai_m"], 40.0, places=9)
        self.assertAlmostEqual(kq1[1]["do_co_x"], 0.042, places=9)
        self.assertAlmostEqual(kq1[1]["tong_dai_m"], 50.0, places=9)

    def test_chia_don_theo_nhom_do_co_ty_trong_va_2_nhom_khac_nhau(self) -> None:
        rap = _rap_don_gian(("S", "M"))
        cfg = CauHinh(
            don_hang={"S": 60, "M": 90},
            kho_vai=1500.0,
            dai_toi_da=4000.0,
            buoc_lop=10,
            lop_toi_da=100,
            ban_toi_da=3,
            ao_toi_da=4,
            so_lan_giac=12,
        )
        nhom = [
            NhomDoCo("CO_NHE", do_co_x=0.015, do_co_y=0.010, ty_trong=0.4),
            NhomDoCo("CO_MANH", do_co_x=0.035, do_co_y=0.020, ty_trong=0.6),
        ]
        kq = chia_don_theo_nhom_do_co(rap, nhom, cfg, ham_giac=_giac_xep_hang_hop_le, in_ra=_im_lang)
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(kq["loi"], [])
        self.assertEqual(len(kq["nhom"]), 2)
        self.assertEqual(kq["tong_ao_dat"], 150)
        self.assertEqual(kq["tong_ao_cat"], 150)
        self.assertGreater(kq["tong_vai_m"], 0.0)
        self.assertGreater(kq["tong_chi_phi_dong"], 0.0)
        # Bảo toàn tổng số lượng từng size theo đúng đơn hàng
        for s in cfg.sizes:
            self.assertEqual(sum(n["don_hang"][s] for n in kq["nhom"]), cfg.don_hang[s])
        # Nhóm co mạnh (3.5%/2.0%) phải có rập phóng lớn hơn nên chiều dài sơ đồ cùng tỷ lệ dài hơn
        r_test = (1, 1)
        sd_nhe = _giac_xep_hang_hop_le(ap_dung_do_co(rap, dataclasses.replace(cfg, do_co_x=0.015, do_co_y=0.010)), r_test, cfg)
        sd_manh = _giac_xep_hang_hop_le(ap_dung_do_co(rap, dataclasses.replace(cfg, do_co_x=0.035, do_co_y=0.020)), r_test, cfg)
        self.assertGreater(sd_manh.dai, sd_nhe.dai)

    def test_chia_don_theo_nhom_do_co_don_hang_rieng_va_rong_bao_loi(self) -> None:
        rap = _rap_don_gian(("S", "M"))
        cfg = CauHinh(don_hang={"S": 40, "M": 40}, buoc_lop=10, ban_toi_da=2, ao_toi_da=4)
        with self.assertRaises(ValueError):
            chia_don_theo_nhom_do_co(rap, [], cfg, ham_giac=_giac_xep_hang_hop_le, in_ra=_im_lang)

        nhom = [
            NhomDoCo("A", 0.01, 0.01, don_hang={"S": 20, "M": 10}),
            NhomDoCo("B", 0.03, 0.02),  # tự nhận phần còn lại: S=20, M=30
        ]
        kq = chia_don_theo_nhom_do_co(rap, nhom, cfg, ham_giac=_giac_xep_hang_hop_le, in_ra=_im_lang)
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(kq["nhom"][1]["don_hang"], {"S": 20, "M": 30})


class TestKeHoachDaKhoVaPhanBoCuon(unittest.TestCase):
    def test_chon_ke_hoach_da_kho_tu_chon_kho_tiet_kiem_va_khong_tron_lo(self) -> None:
        cfg = CauHinh(don_hang={"S": 40, "M": 40}, buoc_lop=10, lop_toi_da=50, ban_toi_da=4, dau_ban=0.0)
        dai = {
            "L1|1480": {(1, 1): 1200.0, (2, 2): 2350.0},
            "L1|1500": {(1, 1): 1100.0, (2, 2): 2150.0},
            "L1|1520": {(1, 1): 1000.0, (2, 2): 1950.0},
            "L2|1520": {(1, 1): 1000.0, (2, 2): 1950.0},
        }
        # Khổ 1520 tiết kiệm vải nhất: L1|1520 đủ 10 lớp (19.5 m), L2|1520 đủ 10 lớp (19.5 m)
        ton_kho = {"L1|1480": 80.0, "L1|1500": 80.0, "L1|1520": 20.0, "L2|1520": 20.0}
        kh = chon_ke_hoach_da_kho(dai, ton_kho, cfg, uu_tien="it_vai")
        self.assertIsNotNone(kh)
        assert kh is not None
        self.assertEqual(kh["L1|1480"], {})
        self.assertEqual(kh["L1|1500"], {})
        self.assertEqual(kh["L1|1520"], {(2, 2): (10, 1)})
        self.assertEqual(kh["L2|1520"], {(2, 2): (10, 1)})

        # Thiếu tổng tồn kho -> trả về None
        ton_thieu = {"L1|1480": 5.0, "L1|1500": 5.0, "L1|1520": 5.0, "L2|1520": 5.0}
        self.assertIsNone(chon_ke_hoach_da_kho(dai, ton_thieu, cfg, uu_tien="re_nhat"))

    def test_chon_ke_hoach_da_kho_ba_muc_tieu_va_gia_vai_rieng(self) -> None:
        cfg = CauHinh(
            don_hang={"S": 40},
            buoc_lop=10,
            lop_toi_da=40,
            ban_toi_da=3,
            dau_ban=0.0,
            gia_vai=60000,
            chi_phi_ban=500000,
        )
        # Nhóm A: 1 sơ đồ 2S dài 1000 mm (20 lớp = 20 m, 1 bàn), giá đắt 120k/m
        # Nhóm B: 1 sơ đồ 1S dài 480 mm (40 lớp = 19.2 m, 1 bàn) hoặc chia 2 bàn 20+20 lớp
        dai = {
            "A": {(2,): 1000.0},
            "B": {(2,): 1050.0},
        }
        ton = {"A": 12.0, "B": 50.0}
        # it_vai: ưu tiên dùng tối đa A (10 lớp = 10 m) + B (10 lớp = 10.5 m) = 20.5 m (2 bàn) thay vì B 20 lớp = 21 m (1 bàn)
        kh_it_vai = chon_ke_hoach_da_kho(dai, ton, cfg, uu_tien="it_vai")
        self.assertEqual(kh_it_vai, {"A": {(2,): (10, 1)}, "B": {(2,): (10, 1)}})

        # it_ban: chọn 1 bàn duy nhất trên B
        kh_it_ban = chon_ke_hoach_da_kho(dai, ton, cfg, uu_tien="it_ban")
        self.assertEqual(kh_it_ban, {"A": {}, "B": {(2,): (20, 1)}})

        # re_nhat với A đắt 200k/m, B rẻ 50k/m -> chắc chắn chọn toàn bộ B (1 bàn, vải rẻ)
        kh_re = chon_ke_hoach_da_kho(dai, ton, cfg, uu_tien="re_nhat", gia_vai_theo_nhom={"A": 200000, "B": 50000})
        self.assertEqual(kh_re, {"A": {}, "B": {(2,): (20, 1)}})

    def test_phan_bo_cuon_vai_giam_dau_cay_du_va_thieu_cuon(self) -> None:
        cfg = CauHinh(don_hang={"S": 40, "M": 40}, buoc_lop=10, lop_toi_da=50, dau_ban=0.0)
        # 2 tỷ lệ: r1 dài 4000 mm cần 2 lớp (= 8 m), r2 dài 3000 mm cần 2 lớp (= 6 m)
        # Cuộn C1=10m, C2=8m -> tối ưu: r1 vào C2 (2*4=8m, dư 0), r2 vào C1 (2*3=6m, còn 4m >= 3m nên không tính đầu cây) -> dau_cay_du = 0
        kh = {(2, 0): (2, 1), (0, 2): (2, 1)}
        dg = {(2, 0): SoDo((2, 0), 4000.0, 0.8, ()), (0, 2): SoDo((0, 2), 3000.0, 0.8, ())}
        cuon = [CuonVai("C1", 1500.0, 10.0), CuonVai("C2", 1500.0, 8.0)]
        pb = phan_bo_cuon_vai(kh, dg, cuon, dataclasses.replace(cfg, buoc_lop=1))
        self.assertTrue(pb["du_ton_kho"])
        self.assertAlmostEqual(pb["thieu_m"], 0.0, places=9)
        self.assertAlmostEqual(pb["vai_dung_m"], 14.0, places=9)
        self.assertAlmostEqual(pb["dau_cay_du_m"], 0.0, places=9)

        # Trường hợp thiếu tồn kho từng cuộn (2 cuộn 3.5 m đều ngắn hơn lớp 4.0 m)
        cuon_ngan = [CuonVai("N1", 1500.0, 3.5), CuonVai("N2", 1500.0, 3.5)]
        pb_thieu = phan_bo_cuon_vai({(2, 0): (2, 1)}, dg, cuon_ngan, dataclasses.replace(cfg, buoc_lop=1))
        self.assertFalse(pb_thieu["du_ton_kho"])
        self.assertAlmostEqual(pb_thieu["thieu_m"], 8.0, places=9)

    def test_uoc_tinh_phan_biet_kho_vai_khi_co_mau_kho_khac(self) -> None:
        rap = _rap_don_gian(("S", "M"))
        cfg_1480 = CauHinh(don_hang={"S": 50, "M": 50}, kho_vai=1480.0)
        cfg_1520 = CauHinh(don_hang={"S": 50, "M": 50}, kho_vai=1520.0)
        da_1480 = {
            r: SoDo(r, dien_tich(rap, r, cfg_1480) / (1480.0 * 0.82), 0.82, ())
            for r in ((1, 0), (0, 1), (1, 1), (2, 1))
        }
        bo = BoUocTinh()
        d_1480 = bo.du_doan_chieu_dai(rap, [(2, 2)], {}, cfg_1480, mau_kho_khac=[(1480.0, da_1480)])[(2, 2)]
        d_1520 = bo.du_doan_chieu_dai(rap, [(2, 2)], {}, cfg_1520, mau_kho_khac=[(1480.0, da_1480)])[(2, 2)]
        # Khổ rộng hơn (1520 > 1480) phải dự đoán chiều dài ngắn hơn
        self.assertLess(d_1520, d_1480)


class TestVungLoiVaiVaCanhSoc(unittest.TestCase):
    def setUp(self) -> None:
        self.rap = {"S": [ChiTiet("THAN", "S", _hcn(100.0, 100.0), 1), ChiTiet("TUI", "S", _hcn(40.0, 40.0), 1)]}
        self.cfg = CauHinh(don_hang={"S": 10}, kho_vai=500.0, dai_toi_da=1000.0)
        self.hinh = hinh_theo_ma(self.rap)

    def _dinh(self, sd: SoDo):
        return [dinh_dat(self.hinh[vt.ma], vt) for vt in sd.vi_tri]

    def test_kiem_vung_loi_vai_cham_canh_nam_trong_bao_trum_va_ne_sach(self) -> None:
        # THAN ở [100, 200] × [100, 200], TUI ở [300, 340] × [100, 140]
        sd = SoDo((1,), 400.0, 0.2, (ViTri("THAN|S", 0.0, 100.0, 100.0), ViTri("TUI|S", 0.0, 300.0, 100.0)))
        ds_dinh = self._dinh(sd)

        # 1. Chạm đúng cạnh (x = 200)
        loi, bad = kiem_vung_loi_vai(sd, ds_dinh, ((200.0, 120.0, 230.0, 160.0),))
        self.assertEqual(bad, {0})
        self.assertEqual(len(loi), 1)

        # 2. Chi tiết TUI nằm trọn trong vùng lỗi
        loi, bad = kiem_vung_loi_vai(sd, ds_dinh, ((280.0, 80.0, 360.0, 160.0),))
        self.assertEqual(bad, {1})
        self.assertEqual(len(loi), 1)

        # 3. Chi tiết THAN bao trùm vùng lỗi nằm bên trong
        loi, bad = kiem_vung_loi_vai(sd, ds_dinh, ((120.0, 120.0, 150.0, 150.0),))
        self.assertEqual(bad, {0})
        self.assertEqual(len(loi), 1)

        # 4. Né sạch vùng lỗi (cách >= 5 mm)
        loi, bad = kiem_vung_loi_vai(sd, ds_dinh, ((210.0, 100.0, 290.0, 200.0),))
        self.assertEqual(loi, [])
        self.assertEqual(bad, set())

        # 5. Tích hợp qua kiem_so_do()
        cfg_loi = dataclasses.replace(self.cfg, vung_loi_vai=((120.0, 120.0, 150.0, 150.0),))
        self.assertTrue(any("vùng lỗi vải" in e for e in kiem_so_do(self.rap, sd, cfg_loi)))

    def test_kiem_canh_soc_dung_pha_sai_pha_va_wrap_around(self) -> None:
        cfg = CauHinh(
            don_hang={"S": 10},
            kho_vai=500.0,
            dai_toi_da=1000.0,
            chu_ky_soc_x=30.0,
            chu_ky_soc_y=20.0,
            dung_sai_soc=1.0,
            nhom_canh_soc=(("THAN", "TUI"),),
        )
        # Đúng pha (cách nhau đúng bội số chu kỳ)
        sd_ok = SoDo((1,), 400.0, 0.2, (ViTri("THAN|S", 0.0, 10.0, 5.0), ViTri("TUI|S", 0.0, 160.0, 125.0)))
        self.assertEqual(kiem_canh_soc(sd_ok, cfg), ([], set()))

        # Wrap-around quanh biên chu kỳ 30 mm: 0.2 mm vs 29.8 mm -> lệch thực tế 0.4 mm <= 1.0 mm (HỢP LỆ)
        sd_wrap = SoDo((1,), 400.0, 0.2, (ViTri("THAN|S", 0.0, 0.2, 19.7), ViTri("TUI|S", 0.0, 149.8, 120.1)))
        self.assertEqual(kiem_canh_soc(sd_wrap, cfg), ([], set()))

        # Sai pha: tx lệch 15.0 mm > 1.0 mm
        sd_sai = SoDo((1,), 400.0, 0.2, (ViTri("THAN|S", 0.0, 0.0, 0.0), ViTri("TUI|S", 0.0, 135.0, 120.0)))
        loi, bad = kiem_canh_soc(sd_sai, cfg)
        self.assertEqual(bad, {0, 1})
        self.assertEqual(len(loi), 1)

    def test_kiem_canh_soc_da_ao_cung_size(self) -> None:
        cfg = CauHinh(
            don_hang={"S": 20},
            kho_vai=600.0,
            dai_toi_da=1200.0,
            chu_ky_soc_x=30.0,
            dung_sai_soc=1.0,
            nhom_canh_soc=(("THAN", "TUI"),),
        )
        # 2 áo cùng size S: áo 1 pha ~0 (0.0 & 120.2), áo 2 pha ~15 (15.0 & 165.4) -> ghép cặp được!
        sd_gh = SoDo(
            (2,),
            600.0,
            0.2,
            (
                ViTri("THAN|S", 0.0, 0.0, 0.0),
                ViTri("THAN|S", 0.0, 15.0, 150.0),
                ViTri("TUI|S", 0.0, 120.2, 0.0),
                ViTri("TUI|S", 0.0, 165.4, 150.0),
            ),
        )
        self.assertEqual(kiem_canh_soc(sd_gh, cfg), ([], set()))

        # Không có cách ghép 2 áo: TUI thứ 2 lệch hẳn về pha 8.0
        sd_khong_gh = SoDo(
            (2,),
            600.0,
            0.2,
            (
                ViTri("THAN|S", 0.0, 0.0, 0.0),
                ViTri("THAN|S", 0.0, 15.0, 150.0),
                ViTri("TUI|S", 0.0, 120.2, 0.0),
                ViTri("TUI|S", 0.0, 128.0, 150.0),
            ),
        )
        loi, bad = kiem_canh_soc(sd_khong_gh, cfg)
        self.assertEqual(len(loi), 1)
        self.assertEqual(bad, {0, 1, 2, 3})


class TestToiUuDaCuonVaKiemTra(unittest.TestCase):
    def test_toi_uu_da_cuon_chia_se_giac_giua_lo_mau_va_kiem_tra_hop_le(self) -> None:
        rap = _rap_don_gian(("S", "M"))
        cfg = CauHinh(
            don_hang={"S": 40, "M": 40},
            kho_vai=1500.0,
            dai_toi_da=4000.0,
            buoc_lop=10,
            lop_toi_da=40,
            ban_toi_da=6,
            ao_toi_da=4,
            so_lan_giac=20,
            dau_ban=40.0,
        )
        # 2 lô màu L1, L2 có CÙNG khổ (1500.4 -> 1500 mm) và độ co -> phải CHIA SẺ sơ đồ, không giác trùng!
        cuon = [
            CuonVai("L1-1500-A", 1500.4, 25.0, lo_mau="L1", do_co_x=0.02, do_co_y=0.01, gia_vai=90000),
            CuonVai("L2-1500-A", 1500.2, 35.0, lo_mau="L2", do_co_x=0.02, do_co_y=0.01, gia_vai=90000),
            CuonVai("L1-1480-A", 1480.3, 40.0, lo_mau="L1", do_co_x=0.02, do_co_y=0.01, gia_vai=92000),
        ]
        so_lan_goi: dict[tuple[float, TyLe], int] = {}

        def giac_dem(r_rap, tl: TyLe, c: CauHinh) -> SoDo:
            key = (c.kho_vai, tl)
            so_lan_goi[key] = so_lan_goi.get(key, 0) + 1
            return _giac_xep_hang_hop_le(r_rap, tl, c)

        kq = toi_uu_da_cuon(rap, cuon, cfg, uu_tien="re_nhat", ham_giac=giac_dem, in_ra=_im_lang)
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(kq["loi"], [])
        self.assertEqual(kiem_tra_da_cuon(rap, kq, cuon, cfg), [])
        # Không có cặp (kho_vai, ty_le) nào bị giác quá 1 lần dù L1 và L2 cùng khổ 1500 mm
        self.assertTrue(all(v == 1 for v in so_lan_goi.values()), so_lan_goi)
        # Kiểm tra đầy đủ hợp đồng khóa top-level & khóa từng nhóm
        self.assertTrue(
            {
                "hop_le", "loi", "nhom", "tong_ao_dat", "tong_ao_cat",
                "tong_vai_m", "tong_dau_cay_du_m", "tong_so_ban", "tong_chi_phi_dong",
            }.issubset(kq.keys())
        )
        for nh in kq["nhom"]:
            self.assertTrue(
                {
                    "nhom_id", "lo_mau", "kho_vai", "do_co_x", "do_co_y", "ton_kho_m",
                    "vai_dung_m", "dau_cay_du_m", "so_ban", "chi_phi_dong",
                    "ke_hoach", "da_giac", "phan_bo_cuon",
                }.issubset(nh.keys())
            )
            self.assertEqual(nh["kho_vai"], kho_lam_tron(nh["kho_vai"]))

    def test_toi_uu_da_cuon_siet_cuon_va_thieu_ton_kho(self) -> None:
        rap = _rap_don_gian(("S", "M"))
        cfg = CauHinh(
            don_hang={"S": 40, "M": 40},
            kho_vai=1500.0,
            dai_toi_da=4000.0,
            buoc_lop=10,
            lop_toi_da=40,
            ban_toi_da=4,
            ao_toi_da=4,
            so_lan_giac=12,
        )
        cuon_thieu = [
            CuonVai("T1", 1500.0, 2.0, lo_mau="L1"),
            CuonVai("T2", 1480.0, 2.0, lo_mau="L2"),
        ]
        kq = toi_uu_da_cuon(rap, cuon_thieu, cfg, ham_giac=_giac_xep_hang_hop_le, in_ra=_im_lang)
        self.assertFalse(kq["hop_le"])
        self.assertTrue(len(kq["loi"]) > 0)

    def test_toi_uu_da_cuon_cache_va_hai_pha_song_song(self) -> None:
        rap = _rap_don_gian(("S", "M"))
        with tempfile.TemporaryDirectory() as tmp:
            cfg = CauHinh(
                don_hang={"S": 40, "M": 40},
                kho_vai=1500.0,
                dai_toi_da=4000.0,
                buoc_lop=10,
                lop_toi_da=40,
                ban_toi_da=4,
                ao_toi_da=4,
                so_lan_giac=12,
                thu_muc_cache=tmp,
                song_song_so_do=2,
                giay_nhanh=0.2,
                giay_moi_so_do=0.4,
                dung_uoc_tinh_thong_minh=True,
            )
            cuon = [
                CuonVai("C1", 1480.0, 50.0, lo_mau="L1"),
                CuonVai("C2", 1520.0, 50.0, lo_mau="L2"),
            ]
            kq1 = toi_uu_da_cuon(rap, cuon, cfg, ham_giac=_giac_xep_hang_hop_le, in_ra=_im_lang)
            self.assertTrue(kq1["hop_le"], kq1["loi"])

            # Chạy lần 2 cùng cache -> 0 lần gọi hàm giác mới
            goi = 0

            def dem_giac(r_rap, tl: TyLe, c: CauHinh) -> SoDo:
                nonlocal goi
                goi += 1
                return _giac_xep_hang_hop_le(r_rap, tl, c)

            kq2 = toi_uu_da_cuon(rap, cuon, cfg, ham_giac=dem_giac, in_ra=_im_lang)
            self.assertTrue(kq2["hop_le"], kq2["loi"])
            self.assertEqual(goi, 0)

    def test_kiem_tra_da_cuon_bat_tron_lo_mau_va_vuot_cuon(self) -> None:
        rap = _rap_don_gian(("S", "M"))
        cfg = CauHinh(don_hang={"S": 20, "M": 20}, buoc_lop=10, lop_toi_da=40, ban_toi_da=4, ao_toi_da=4, so_lan_giac=10)
        cuon = [
            CuonVai("C1", 1500.0, 60.0, lo_mau="L1"),
            CuonVai("C2", 1500.0, 60.0, lo_mau="L2"),
        ]
        kq = toi_uu_da_cuon(rap, cuon, cfg, ham_giac=_giac_xep_hang_hop_le, in_ra=_im_lang)
        self.assertEqual(kiem_tra_da_cuon(rap, kq, cuon, cfg), [])

        # Cố tình sửa 1 bàn thuộc nhóm L1 trỏ sang cuộn C2 của lô L2 -> kiem_tra_da_cuon phải bắt lỗi trộn lô màu
        nh_dung = next(nh for nh in kq["nhom"] if nh["so_ban"] > 0)
        cuon_khac_lo = "C2" if nh_dung["lo_mau"] == "L1" else "C1"
        nh_dung["phan_bo_cuon"]["phan_bo_ban"][0]["cuon_su_dung"][0]["ma_cuon"] = cuon_khac_lo
        loi = kiem_tra_da_cuon(rap, kq, cuon, cfg)
        self.assertTrue(any("thuộc lô" in e for e in loi), loi)

    @unittest.skipUnless(DXF_DENIM.exists(), "Chưa có rập Denim ket_qua/ppj_v1/dxf/DN01_esicup_trousers_6size.dxf")
    def test_e2e_toi_uu_da_cuon_nest_that_tren_rap_denim(self) -> None:
        sizes = ("W30", "W32", "W34")
        rap = doc_rap(str(DXF_DENIM), sizes)
        cfg = CauHinh(
            don_hang={"W30": 30, "W32": 60, "W34": 30},
            kho_vai=1500.0,
            dai_toi_da=9000.0,
            buoc_lop=10,
            lop_toi_da=40,
            ban_toi_da=5,
            ao_toi_da=4,
            so_lan_giac=10,
            giay_moi_so_do=1.0,
            luong=4,
            seed=1,
            gia_vai=95000,
            chi_phi_ban=600000,
            dung_uoc_tinh_thong_minh=True,
        )
        cuon = [
            CuonVai("DN-L1-1480-1", 1480.0, 120.0, lo_mau="L1", do_co_x=0.020, do_co_y=0.015, gia_vai=94000),
            CuonVai("DN-L1-1500-1", 1500.0, 80.0, lo_mau="L1", do_co_x=0.021, do_co_y=0.014, gia_vai=95000),
            CuonVai("DN-L2-1520-1", 1520.0, 110.0, lo_mau="L2", do_co_x=0.035, do_co_y=0.022, gia_vai=96000),
        ]
        kq = toi_uu_da_cuon(rap, cuon, cfg, uu_tien="re_nhat", ham_giac=giac_co_quy_tac, in_ra=_im_lang)
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(kiem_tra_da_cuon(rap, kq, cuon, cfg), [])
        self.assertEqual(kq["tong_ao_dat"], 120)
        self.assertEqual(kq["tong_ao_cat"], 120)
        self.assertGreater(kq["tong_vai_m"], 0.0)
        self.assertGreaterEqual(kq["tong_dau_cay_du_m"], 0.0)
        self.assertLessEqual(kq["tong_so_ban"], cfg.ban_toi_da)


if __name__ == "__main__":
    unittest.main()
