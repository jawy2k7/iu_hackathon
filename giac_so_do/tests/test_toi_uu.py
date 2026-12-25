"""Test Bước 10 (cache, ước tính thông minh, sinh cột, giác 2 pha, giác song song) và phần sửa giac.py.

Chạy (trong giac_so_do/): .venv/bin/python -m unittest discover -s tests -v
Không test nào ở đây gọi nest thật: nest được thay bằng hàm giả.
"""
from __future__ import annotations

import dataclasses
import doctest
import json
import math
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from ortools.sat.python import cp_model

from giac import cache as cache_mod, giac as giac_mod, uoc_tinh as uoc_tinh_mod, vong_lap as vong_lap_mod
from giac.cache import KhoCache, tao_khoa
from giac.cau_hinh import CauHinh
from giac.doc_rap import ChiTiet, doc_rap
from giac.giac import SoDo, ViTri, dinh_dat, giac, hinh_theo_ma, tu_dinh
from giac.hinh_hoc import doi, xoay
from giac.ke_hoach import KeHoach, chon_ke_hoach, chon_ke_hoach_lon
from giac.kiem_tra import kiem_so_do
from giac.rap_mau import tao_rap_mau
from giac.ty_le import TyLe, dien_tich, liet_ke_ty_le
from giac.uoc_tinh import UocTinhHieuSuat
from giac.vong_lap import toi_uu

DON_8 = {"XXS": 50, "XS": 100, "S": 150, "M": 200, "L": 200, "XL": 150, "XXL": 100, "3XL": 50}
DON_10 = {"3XS": 30, "XXS": 60, "XS": 100, "S": 150, "M": 200, "L": 200, "XL": 150, "XXL": 100, "3XL": 60, "4XL": 30}

DON_12 = {**DON_10, "L": 250, "XL": 200, "XXL": 150, "3XL": 100, "4XL": 60, "5XL": 30, "M": 250, "S": 200, "XS": 150,
          "XXS": 100, "3XS": 60, "4XS": 30}
DON_KHO = dict(zip(DON_8, (40, 90, 160, 230, 210, 140, 80, 30)))  # 3 bàn vô nghiệm, 4 bàn thì được


def load_tests(loader, tests, ignore):
    """Gom doctest của các module mới (giac, ke_hoach đã được test_giac.py gom)."""
    for mod in (cache_mod, uoc_tinh_mod, vong_lap_mod):
        tests.addTests(doctest.DocTestSuite(mod))
    return tests


def rap_mau(sizes) -> dict[str, list[ChiTiet]]:
    """Rập áo thun mẫu cho các size."""
    with tempfile.TemporaryDirectory() as tmp:
        f = str(Path(tmp) / "rap.dxf")
        tao_rap_mau(f, list(sizes))
        return doc_rap(f, list(sizes))


def hieu_suat_gia(r: TyLe) -> float:
    """Hiệu suất giả giống thực tế: càng nhiều áo, càng nhiều size khác nhau thì càng sát, cộng nhiễu ±0,3 điểm %."""
    nhieu = 0.003 * math.sin(sum((k + 1) * 7.3 * n for k, n in enumerate(r)))
    return 0.88 - 0.08 / sum(r) + 0.004 * sum(n > 0 for n in r) + nhieu


def giac_gia(rap, r: TyLe, cfg: CauHinh) -> SoDo:
    """Hàm giác giả theo `hieu_suat_gia`, không có vị trí chi tiết."""
    hs = hieu_suat_gia(r)
    return SoDo(r, dien_tich(rap, r, cfg) / (cfg.kho_vai * hs), hs, ())


def chi_phi(kh: KeHoach, dai, cfg: CauHinh) -> float:
    """Chi phí (đồng) của kế hoạch với chiều dài sơ đồ `dai` (mm)."""
    return sum(lop * (dai[r] + cfg.dau_ban) / 1000 * cfg.gia_vai + ban * cfg.chi_phi_ban
               for r, (lop, ban) in kh.items())


def im_lang(_: str) -> None:
    """Thay cho print."""


def mot_luong():
    """Cho CP-SAT chạy 1 luồng để kết quả lặp lại được.

    Mặc định nó chạy nhiều luồng, nên khi nhiều kế hoạch hòa nhau thì mỗi lần chạy có thể trả một kế hoạch khác.
    """
    goc = cp_model.CpSolver

    def tao():
        giai = goc()
        giai.parameters.num_workers = 1
        return giai
    return mock.patch.object(cp_model, "CpSolver", tao)


class TestKhoCache(unittest.TestCase):
    RAP = {"S": [ChiTiet("A", "S", ((0.0, 0.0), (100.0, 0.0), (100.0, 50.0)), 2)],
           "M": [ChiTiet("A", "M", ((0.0, 0.0), (110.0, 0.0), (110.0, 55.0)), 2)]}
    CFG = CauHinh(don_hang={"S": 100, "M": 200})

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "cache"

    def test_giu_nguyen_float64(self) -> None:
        sd = SoDo((1, 2), 1000 * math.pi, 0.1 + 0.2, (ViTri("A|S", 1 / 3, 0.1 + 0.2, -1e-17),
                                                      ViTri("A|M", 180.0, math.nextafter(1234.5, 2000), 5e-324)))
        with KhoCache(self.dir) as kho:
            kho.luu("k", sd)
        with KhoCache(str(self.dir)) as kho:  # mở lại từ đĩa
            self.assertEqual(kho.lay("k"), sd)  # so bằng từng bit
            self.assertIsNone(kho.lay("khac"))
            self.assertEqual(kho.thong_ke(), {"hit": 1, "miss": 1, "tong": 1})

    def test_khoa_khong_theo_don_hang(self) -> None:
        goc = tao_khoa(self.RAP, (1, 2), self.CFG)
        for doi_gi in ({"don_hang": {"S": 7, "M": 999}}, {"so_lan_giac": 5}, {"gia_vai": 1}, {"ban_toi_da": 9}):
            self.assertEqual(tao_khoa(self.RAP, (1, 2), dataclasses.replace(self.CFG, **doi_gi)), goc, doi_gi)

    def test_khoa_doi_theo_moi_thu_anh_huong_so_do(self) -> None:
        goc = tao_khoa(self.RAP, (1, 2), self.CFG)
        khac = {tao_khoa(self.RAP, (2, 1), self.CFG), tao_khoa(self.RAP, (1, 2), self.CFG, giay=3)}
        thay_doi = ({"kho_vai": 1500.0}, {"dai_toi_da": 7000.0}, {"bien_khe": 2.0}, {"seed": 2},
                    {"giay_moi_so_do": 9.0}, {"che_do_canh_soi": "mot_chieu"}, {"nghieng_toi_da": 1.0},
                    {"do_co_x": 0.02}, {"do_co_y": 0.02}, {"khe_rieng": {"A": 1.0}}, {"nhom_ep_keo": ("A",)},
                    {"chong_lech_mau": True}, {"ao_moi_doan": 3})
        for doi_gi in thay_doi:
            khac.add(tao_khoa(self.RAP, (1, 2), dataclasses.replace(self.CFG, **doi_gi)))
        a = self.RAP["S"][0]
        for ct in (dataclasses.replace(a, so_luong=3), dataclasses.replace(a, hinh=((0.0, 0.0), (100.0, 0.0), (100.0, 50.001)))):
            khac.add(tao_khoa({**self.RAP, "S": [ct]}, (1, 2), self.CFG))
        self.assertEqual(len(khac), 2 + len(thay_doi) + 2)  # không khóa nào trùng nhau
        self.assertNotIn(goc, khac)

    def test_nhieu_luong_va_nhieu_tien_trinh(self) -> None:
        sd = SoDo((1,), 10.0, 0.5, (ViTri("A|S", 0.0, 1.0, 2.0),))
        with KhoCache(self.dir) as kho, ThreadPoolExecutor(8) as tho:
            list(tho.map(lambda i: kho.luu(f"luong{i}", sd), range(200)))
            self.assertTrue(all(tho.map(lambda i: kho.lay(f"luong{i}") == sd, range(200))))
        # 6 tiến trình mở và ghi 40 kho mới tinh, cùng nhịp 20 ms: lúc tạo kho (chuyển sang WAL) dễ tranh khóa nhất
        ma = ("import sys, time; from giac.cache import KhoCache; from giac.giac import SoDo\n"
              "for j in range(40):\n"
              "    time.sleep(max(0, float(sys.argv[3]) + 0.02 * j - time.time()))\n"
              "    with KhoCache(sys.argv[1] + str(j)) as k:\n"
              "        for i in range(5): k.luu(sys.argv[2] + str(i), SoDo((1,), 1.0, 0.5, ()))\n")
        bat_dau = str(time.time() + 1)
        ds = [subprocess.Popen([sys.executable, "-c", ma, str(self.dir / "moi"), f"t{j}-", bat_dau], text=True,
                               stderr=subprocess.PIPE, cwd=Path(__file__).resolve().parents[1]) for j in range(6)]
        loi = [e for p in ds if (e := p.communicate(timeout=60)[1])]
        self.assertEqual("\n".join(loi), "")
        for j in range(40):
            with KhoCache(self.dir / f"moi{j}") as kho:
                self.assertEqual(kho.thong_ke()["tong"], 30)

    def test_vong_lap_dung_lai_cache(self) -> None:
        rap = rap_mau(["S", "M", "L", "XL"])
        cfg = CauHinh(thu_muc_cache=str(self.dir), dung_uoc_tinh_thong_minh=True)
        ham = mock.Mock(side_effect=giac_gia)
        with mot_luong():
            lan1 = toi_uu(rap, cfg, ham_giac=giac_gia, in_ra=im_lang)
            self.assertEqual(toi_uu(rap, cfg, ham_giac=ham, in_ra=im_lang), lan1)
        ham.assert_not_called()  # chạy lại: không giác sơ đồ nào
        # Đổi số lượng đơn: các tỷ lệ đã giác ở lần trước không phải giác lại
        doi_don = dataclasses.replace(cfg, don_hang={"S": 200, "M": 200, "L": 200, "XL": 100})
        toi_uu(rap, doi_don, ham_giac=ham, in_ra=im_lang)
        self.assertFalse({g.args[1] for g in ham.call_args_list} & set(lan1[1]))

    def test_khong_luu_so_do_khong_vua(self) -> None:
        cfg = CauHinh(don_hang={"S": 100}, thu_muc_cache=str(self.dir))
        with self.assertRaises(ValueError):
            toi_uu(rap_mau(["S"]), cfg, ham_giac=lambda rap, r, c: SoDo(r, math.inf, 0.0, ()), in_ra=im_lang)
        with KhoCache(self.dir) as kho:
            self.assertEqual(kho.thong_ke()["tong"], 0)


class TestUocTinh(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = CauHinh()
        cls.rap = rap_mau(cls.cfg.sizes)

    def test_du_doan_sat_hon_cong_thuc_cu(self) -> None:
        ung_vien = liet_ke_ty_le(self.rap, 0.80, self.cfg)
        da_giac = {r: giac_gia(self.rap, r, self.cfg) for r in ung_vien[::16]}
        du_doan = UocTinhHieuSuat().du_doan_chieu_dai(self.rap, ung_vien, da_giac, self.cfg)
        self.assertEqual(set(du_doan), set(ung_vien))
        self.assertTrue(all(du_doan[r] == sd.dai for r, sd in da_giac.items()))
        hs_cu = max(sd.hieu_suat for sd in da_giac.values()) + 0.01
        moi, cu = [], []
        for r in set(ung_vien) - set(da_giac):
            that = giac_gia(self.rap, r, self.cfg).dai
            moi.append(abs(du_doan[r] / that - 1))
            cu.append(abs(dien_tich(self.rap, r, self.cfg) / (self.cfg.kho_vai * hs_cu) / that - 1))
        tb_moi, tb_cu = sum(moi) / len(moi), sum(cu) / len(cu)
        print(f"\n[ước tính] {len(da_giac)} mẫu, sai số chiều dài trung bình: {tb_moi:.2%} (công thức cũ {tb_cu:.2%})")
        self.assertLess(tb_moi, 0.01)
        self.assertLess(tb_moi, tb_cu / 2)

    def test_it_mau_dung_cong_thuc_khoi_dong(self) -> None:
        for hs_that, hs_dung in ((0.80, 0.81), (0.30, 0.50), (0.97, 0.96)):
            dt = dien_tich(self.rap, (1, 0, 0, 0), self.cfg)
            da = {(1, 0, 0, 0): SoDo((1, 0, 0, 0), dt / (self.cfg.kho_vai * hs_that), hs_that, ()),
                  (6, 0, 0, 0): SoDo((6, 0, 0, 0), math.inf, 0.0, ())}  # không xếp vừa: không tính là mẫu
            (d,) = UocTinhHieuSuat().du_doan_chieu_dai(self.rap, [(0, 1, 0, 0)], da, self.cfg).values()
            self.assertAlmostEqual(d, dien_tich(self.rap, (0, 1, 0, 0), self.cfg) / (self.cfg.kho_vai * hs_dung))

    def test_dung_tu_nhien_som_hon(self) -> None:
        kq = {}
        for thong_minh in (False, True):
            cfg = dataclasses.replace(self.cfg, dung_uoc_tinh_thong_minh=thong_minh)
            kh, da, xong = toi_uu(self.rap, cfg, ham_giac=giac_gia, in_ra=im_lang)
            kq[thong_minh] = (len(da), xong, chi_phi(kh, {r: sd.dai for r, sd in da.items()}, cfg))
        print(f"\n[vòng lặp] (số lượt giác, dừng tự nhiên, chi phí): +1% {kq[False]}, thông minh {kq[True]}")
        self.assertTrue(kq[True][1])
        self.assertLessEqual(kq[True][0], kq[False][0] / 2)
        self.assertLessEqual(kq[True][2], kq[False][2] * 1.005)  # không đổi tốc độ lấy kế hoạch đắt hơn


class TestSinhCot(unittest.TestCase):
    def kiem_ke_hoach(self, kh: KeHoach | None, dai_toi_da_theo, cfg: CauHinh) -> None:
        """Kế hoạch phải thỏa mọi ràng buộc của đề bài cắt."""
        self.assertIsNotNone(kh)
        for k, (s, can) in enumerate(cfg.don_hang.items()):
            cat = sum(r[k] * lop for r, (lop, _) in kh.items())
            self.assertTrue(can <= cat <= math.floor(can * (1 + cfg.cat_du)), (s, can, cat))
        self.assertLessEqual(sum(ban for _, ban in kh.values()), cfg.ban_toi_da)
        for r, (lop, ban) in kh.items():
            self.assertTrue(0 < lop <= ban * cfg.lop_toi_da and lop % cfg.buoc_lop == 0, (r, lop, ban))
            self.assertTrue(1 <= sum(r) <= cfg.ao_toi_da, r)
            self.assertLessEqual(dai_toi_da_theo(r), cfg.dai_toi_da)

    def test_8_va_10_size_duoi_2_giay(self) -> None:
        for don in (DON_8, DON_10):
            rap = rap_mau(don)
            for uu_tien in ("re_nhat", "it_vai", "it_ban"):
                cfg = CauHinh(don_hang=don)
                with self.subTest(so_size=len(don), uu_tien=uu_tien):
                    dai = lambda r: giac_gia(rap, r, cfg).dai  # noqa: E731
                    t = time.perf_counter()
                    kh, cot = chon_ke_hoach_lon(rap, {}, dai, cfg, uu_tien)
                    giay = time.perf_counter() - t
                    print(f"\n[sinh cột] {len(don)} size, {uu_tien}: {giay:.2f} s, {len(cot)} cột, {kh}")
                    self.assertLess(giay, 2.0)
                    self.kiem_ke_hoach(kh, dai, cfg)
                    self.assertLessEqual(set(kh), set(cot))

    def test_12_size_va_don_kho(self) -> None:
        for don, ban in ((DON_12, 5), (DON_KHO, 4), (DON_KHO, 3)):
            cfg = CauHinh(don_hang=don, ban_toi_da=ban)
            rap = rap_mau(don)
            with self.subTest(so_size=len(don), ban=ban):
                dai = lambda r: giac_gia(rap, r, cfg).dai  # noqa: E731
                t = time.perf_counter()
                kh, cot = chon_ke_hoach_lon(rap, {}, dai, cfg)
                print(f"\n[sinh cột] {len(don)} size, tối đa {ban} bàn: {time.perf_counter() - t:.2f} s, "
                      f"{len(cot)} cột, {kh}")
                if don is DON_KHO and ban == 3:
                    self.assertIsNone(kh)
                else:
                    self.kiem_ke_hoach(kh, dai, cfg)

    def test_gan_bang_liet_ke_het(self) -> None:
        # 5 size vẫn liệt kê hết được (461 tỷ lệ). Mốc so sánh là kết quả sau 10 giây, CP-SAT chưa chứng minh tối ưu
        cfg = CauHinh(don_hang={"S": 60, "M": 150, "L": 200, "XL": 120, "XXL": 50}, ban_toi_da=4, giay_chon=10)
        rap = rap_mau(cfg.sizes)
        dai = {r: giac_gia(rap, r, cfg).dai for r in liet_ke_ty_le(rap, 0.98, cfg)}
        dai = {r: d for r, d in dai.items() if d <= cfg.dai_toi_da}
        moc = chi_phi(chon_ke_hoach(dai, cfg), dai, cfg)
        kh, cot = chon_ke_hoach_lon(rap, {}, lambda r: giac_gia(rap, r, cfg).dai, cfg)
        self.kiem_ke_hoach(kh, dai.__getitem__, cfg)
        print(f"\n[sinh cột] 5 size: chênh {chi_phi(kh, dai, cfg) / moc - 1:+.2%} so với liệt kê hết, "
              f"dùng {len(cot)}/{len(dai)} tỷ lệ")
        self.assertLessEqual(chi_phi(kh, dai, cfg), moc * 1.01)

    def test_ty_le_khong_vua_bi_cam(self) -> None:
        cfg = CauHinh(don_hang=DON_8)
        rap = rap_mau(DON_8)
        dai = lambda r: giac_gia(rap, r, cfg).dai  # noqa: E731
        kh, _ = chon_ke_hoach_lon(rap, {}, dai, cfg)
        cam = dict.fromkeys(kh, math.inf)
        kh2, cot2 = chon_ke_hoach_lon(rap, cam, dai, cfg)
        self.assertFalse(set(cam) & (set(kh2 or {}) | set(cot2)))

    def test_vo_nghiem(self) -> None:
        cfg = CauHinh(don_hang={**DON_8, "M": 203})  # 203 không là bội của 10 và không được cắt dư
        rap = rap_mau(DON_8)
        self.assertIsNone(chon_ke_hoach_lon(rap, {}, lambda r: giac_gia(rap, r, cfg).dai, cfg)[0])
        it = CauHinh(don_hang=dict.fromkeys(DON_8, 5))  # ít hơn một bước lớp
        self.assertEqual(toi_uu(rap, it, ham_giac=giac_gia, in_ra=im_lang), (None, {}, False))

    def test_vong_lap_tu_bat_sinh_cot(self) -> None:
        for don in (DON_8, DON_10):
            rap = rap_mau(don)
            cfg = CauHinh(don_hang=don, dung_uoc_tinh_thong_minh=True)
            with self.subTest(so_size=len(don)), \
                    mock.patch.object(vong_lap_mod, "liet_ke_ty_le", side_effect=AssertionError("không được liệt kê")):
                t = time.perf_counter()
                kh, da, xong = toi_uu(rap, cfg, ham_giac=giac_gia, in_ra=im_lang)
                print(f"\n[vòng lặp] {len(don)} size: {len(da)} lượt giác, dừng tự nhiên {xong}, "
                      f"{time.perf_counter() - t:.1f} s tính kế hoạch")
                self.kiem_ke_hoach(kh, lambda r: da[r].dai, cfg)

    def test_po_bulk_nhieu_ban_va_so_moi_toi_da(self) -> None:
        """Hồi quy Điểm nghẽn #5: PO đại trà 8 & 10 size nhiều bàn (25..27 bàn) tìm kế hoạch gọn trong < 2s."""
        po_8 = dict(zip(DON_8, (250, 600, 750, 1150, 1050, 900, 650, 300)))
        po_10 = dict(zip(DON_10, (200, 300, 550, 700, 1050, 950, 800, 600, 400, 250)))
        for don, ban_max in ((po_8, 26), (po_10, 27)):
            rap = rap_mau(don)
            cfg = CauHinh(don_hang=don, lop_toi_da=50, buoc_lop=10, ban_toi_da=ban_max,
                          ao_toi_da=6, cat_du=0.01, dai_toi_da=10000.0)
            dai = lambda r: giac_gia(rap, r, cfg).dai  # noqa: E731
            with self.subTest(so_size=len(don), ban_toi_da=ban_max):
                t = time.perf_counter()
                kh, _ = chon_ke_hoach_lon(rap, {}, dai, cfg, "re_nhat", so_moi_toi_da=8)
                giay = time.perf_counter() - t
                self.assertLess(giay, 2.0)
                self.kiem_ke_hoach(kh, dai, cfg)
                self.assertLessEqual(len(kh), 8)

    def test_tai_dung_cot_da_giac_voi_so_moi_toi_da(self) -> None:
        """Hồi quy: `chon_ke_hoach_lon` tái dùng cột đã giác hợp lệ, cấm cột `inf` và giới hạn đúng `so_moi_toi_da`."""
        don_6 = dict(zip(["XS", "S", "M", "L", "XL", "2XL"], (100, 300, 550, 550, 350, 150)))
        rap = rap_mau(don_6)
        cfg = CauHinh(don_hang=don_6, lop_toi_da=50, buoc_lop=10, ban_toi_da=11,
                      ao_toi_da=6, cat_du=0.0, dai_toi_da=10000.0)
        dai = lambda r: giac_gia(rap, r, cfg).dai  # noqa: E731
        cot_hop_le = (0, 1, 2, 2, 1, 0)
        cot_qua_dai = (0, 0, 0, 0, 6, 0)
        da_giac = {cot_hop_le: dai(cot_hop_le), cot_qua_dai: math.inf}
        kh, _ = chon_ke_hoach_lon(rap, da_giac, dai, cfg, "re_nhat", so_moi_toi_da=3)
        self.kiem_ke_hoach(kh, dai, cfg)
        self.assertNotIn(cot_qua_dai, kh)
        moi = [r for r in kh if r != cot_hop_le]
        self.assertLessEqual(len(moi), 3)

    def test_vong_lap_khong_bo_cuoc_som_tren_po_lon_va_so_do_inf(self) -> None:
        """Hồi quy: `toi_uu` với ngân sách hẹp (`so_lan_giac=10`) luôn ra kế hoạch hợp lệ kể cả khi có sơ đồ `inf`."""
        po_8 = dict(zip(DON_8, (250, 600, 750, 1150, 1050, 900, 650, 300)))
        rap_8 = rap_mau(po_8)
        cfg_8 = CauHinh(don_hang=po_8, lop_toi_da=50, buoc_lop=10, ban_toi_da=26,
                        ao_toi_da=6, cat_du=0.01, dai_toi_da=10000.0,
                        so_lan_giac=10, dung_uoc_tinh_thong_minh=True)
        kh8, da8, _ = toi_uu(rap_8, cfg_8, ham_giac=giac_gia, in_ra=im_lang)
        self.assertLessEqual(len(da8), 10)
        self.kiem_ke_hoach(kh8, lambda r: da8[r].dai, cfg_8)

        # Trường hợp 6 size (kiểu DN01): một sơ đồ giữa vòng trả `inf`, vòng lặp vẫn tái dùng và chốt kế hoạch
        don_6 = dict(zip(["XS", "S", "M", "L", "XL", "2XL"], (100, 300, 550, 550, 350, 150)))
        rap_6 = rap_mau(don_6)
        cfg_6 = CauHinh(don_hang=don_6, lop_toi_da=50, buoc_lop=10, ban_toi_da=11,
                        ao_toi_da=6, cat_du=0.0, dai_toi_da=10000.0,
                        so_lan_giac=10, dung_uoc_tinh_thong_minh=True)
        goi_6: list[TyLe] = []

        def giac_co_inf(rap, r: TyLe, c: CauHinh) -> SoDo:
            goi_6.append(r)
            if len(goi_6) == 2:
                return SoDo(r, math.inf, 0.0, ())
            return giac_gia(rap, r, c)

        kh6, da6, _ = toi_uu(rap_6, cfg_6, ham_giac=giac_co_inf, in_ra=im_lang)
        self.assertLessEqual(len(da6), 10)
        self.assertEqual(da6[goi_6[1]].dai, math.inf)
        self.kiem_ke_hoach(kh6, lambda r: da6[r].dai, cfg_6)
        self.assertNotIn(goi_6[1], kh6)

    def test_it_vai_uu_tien_vai_va_so_ban_truoc_tie_break_cot_moi(self) -> None:
        """Hồi quy: ở `it_vai`, phạt phá hòa cột mới không bao giờ lấn át `vai` hay `so_ban`."""
        from giac.ke_hoach import _chon_tu_cot

        hinh = ((0.0, 0.0), (600.0, 0.0), (600.0, 1000.0), (0.0, 1000.0))
        sizes = list("ABCDEF")
        rap = {s: [ChiTiet("T", s, hinh, 1)] for s in sizes}
        cfg = CauHinh(don_hang=dict.fromkeys(sizes, 20), dau_ban=0.0, ban_toi_da=3, ao_toi_da=6)
        r_a, r_b, r_full = (1, 1, 1, 0, 0, 0), (0, 0, 0, 1, 1, 1), (1, 1, 1, 1, 1, 1)

        # Cùng tổng vải (72.000 mm), cột mới r_full chỉ tốn 1 bàn < 2 bàn của cặp cột cũ -> phải chọn r_full
        dai_bang_vai = {r_a: 1800.0, r_b: 1800.0, r_full: 3600.0}
        kh1 = _chon_tu_cot(dai_bang_vai, {r_a, r_b}, so_moi_toi_da=2, cfg=cfg, uu_tien="it_vai")
        self.assertEqual(kh1, {r_full: (20, 1)})
        kh1_lon, _ = chon_ke_hoach_lon(
            rap, {r_a: 1800.0, r_b: 1800.0}, lambda r: 600.0 * sum(r), cfg, "it_vai", so_moi_toi_da=2,
        )
        self.assertEqual(kh1_lon, {r_full: (20, 1)})

        # Cặp cột mới tốn ít vải hơn cột cũ (72.000 < 72.020 mm) dù thêm 2 cột mới -> phải chọn cặp cột mới
        dai_it_vai = {r_full: 3601.0, r_a: 1800.0, r_b: 1800.0}
        kh2 = _chon_tu_cot(dai_it_vai, {r_full}, so_moi_toi_da=2, cfg=cfg, uu_tien="it_vai")
        self.assertEqual(kh2, {r_a: (20, 1), r_b: (20, 1)})

        # Hòa cả tổng vải (72.000 mm) lẫn số bàn (2 bàn) -> ưu tiên tái dùng cặp cột cũ {r_a, r_b}
        r_a2, r_b2 = (2, 2, 2, 0, 0, 0), (0, 0, 0, 2, 2, 2)
        dai_hoa = {r_a: 1800.0, r_b: 1800.0, r_a2: 3600.0, r_b2: 3600.0}
        kh3 = _chon_tu_cot(dai_hoa, {r_a, r_b}, so_moi_toi_da=2, cfg=cfg, uu_tien="it_vai")
        self.assertEqual(kh3, {r_a: (20, 1), r_b: (20, 1)})


class TestGiac(unittest.TestCase):
    RAP = {"S": [ChiTiet("A", "S", ((0.0, 0.0), (100.0, 0.0), (100.0, 50.0), (0.0, 40.0)), 2)]}
    CFG = CauHinh(don_hang={"S": 10}, giay_moi_so_do=1, dong_co="wave6")  # nest giả ở dưới nói dòng lệnh của lõi wave6

    def setUp(self) -> None:
        p = mock.patch.object(giac_mod, "NEST", Path(__file__))  # chỉ cần một file có thật
        p.start()
        self.addCleanup(p.stop)

    def chay(self, cfg: CauHinh, goc: float = 0.0, trang_thai: str = "ok", ma: int = 0) -> tuple[SoDo, list[str]]:
        """Giác tỷ lệ (1,) với nest giả đặt mọi chi tiết xoay `goc` độ. Trả về (sơ đồ, lệnh đã gọi)."""
        def nest(lenh, **_):
            de = json.loads(Path(lenh[1]).read_text(encoding="utf-8"))
            dat = [{"set_id": 0, "piece_id": p["id"], "vertices": doi(xoay(p["vertices"], goc), 200.0 * (i + 1), 300.0)}
                   for p in de["pieces"] for i in range(p["quantity"])]
            if trang_thai == "ok":
                Path(lenh[2]).write_text(json.dumps({"placements": dat}), encoding="utf-8")
            Path(lenh[lenh.index("--report") + 1]).write_text(json.dumps({"status": trang_thai}), encoding="utf-8")
            return subprocess.CompletedProcess(lenh, ma, "", "")
        with mock.patch.object(giac_mod.subprocess, "run", side_effect=nest) as run:
            return giac(self.RAP, (1,), cfg), run.call_args.args[0]

    def test_qua_gio_tra_ve_inf(self) -> None:
        with mock.patch.object(giac_mod.subprocess, "run", side_effect=subprocess.TimeoutExpired("nest", 61)):
            self.assertEqual(giac(self.RAP, (1,), self.CFG), SoDo((1,), math.inf, 0.0, ()))

    def test_mot_so_do_treo_khong_lam_vang_vong_lap(self) -> None:
        rap = rap_mau(["S", "M", "L", "XL"])
        goi, treo = [], []

        def ham(rap, r, cfg):
            goi.append(r)
            if len(goi) == 2:  # sơ đồ thứ hai bị treo
                treo.append(r)
                with mock.patch.object(giac_mod.subprocess, "run", side_effect=subprocess.TimeoutExpired("nest", 61)):
                    return giac(rap, r, cfg)
            return giac_gia(rap, r, cfg)
        kh, da, _ = toi_uu(rap, CauHinh(dung_uoc_tinh_thong_minh=True), ham_giac=ham, in_ra=im_lang)
        self.assertEqual(len(treo), 1)
        self.assertEqual(da[treo[0]].dai, math.inf)
        self.assertTrue(kh and treo[0] not in kh)

    def test_khong_xep_vua(self) -> None:
        self.assertEqual(self.chay(self.CFG, trang_thai="infeasible", ma=3)[0], SoDo((1,), math.inf, 0.0, ()))
        with self.assertRaises(RuntimeError):
            self.chay(self.CFG, ma=1)

    def test_co_canh_soi(self) -> None:
        sd, lenh = self.chay(self.CFG, goc=180)
        self.assertIn("--grain", lenh)
        self.assertFalse({"--one-way", "--tilt"} & set(lenh))
        self.assertEqual({v.goc for v in sd.vi_tri}, {180.0})

        mot_chieu = dataclasses.replace(self.CFG, che_do_canh_soi="mot_chieu")
        self.assertIn("--one-way", self.chay(mot_chieu)[1])
        with self.assertRaises(ValueError):  # vải một chiều: không được quay đầu
            self.chay(mot_chieu, goc=180)

        nghieng = dataclasses.replace(self.CFG, che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0)
        sd, lenh = self.chay(nghieng, goc=181.5)
        self.assertEqual(lenh[lenh.index("--grain"):][:3], ["--grain", "--tilt", "2.0"])
        self.assertAlmostEqual(sd.vi_tri[0].goc, 181.5, places=9)
        self.assertNotIn("--tilt", self.chay(dataclasses.replace(nghieng, nghieng_toi_da=0.0))[1])

    def test_tu_dinh_goc_nghieng(self) -> None:
        hinh = self.RAP["S"][0].hinh
        for goc in (0.0, 2.0, 358.0, 178.0, 182.00005):
            dinh = doi(xoay(hinh, goc), 1234.5, 678.9)
            vt = tu_dinh("A", hinh, dinh, nghieng=2.0)
            self.assertAlmostEqual(vt.goc, goc, places=9)
            self.assertLess(max(math.dist(p, q) for p, q in zip(dinh_dat(hinh, vt), dinh)), 1e-9)
        for goc, nghieng in ((2.001, 2.0), (90.0, 2.0), (0.01, 0.0)):
            with self.assertRaises(ValueError):
                tu_dinh("A", hinh, xoay(hinh, goc), nghieng=nghieng)
        with self.assertRaises(ValueError):  # lật gương
            tu_dinh("A", hinh, [(x, -y) for x, y in hinh], nghieng=2.0)
        with self.assertRaises(ValueError):  # thiếu đỉnh
            tu_dinh("A", hinh, hinh[:3])


class TestHaiPhaVaSongSong(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = CauHinh(dung_uoc_tinh_thong_minh=True)
        cls.rap = rap_mau(cls.cfg.sizes)

    def chay_2_pha(self, ti_le_ky: float):
        """Giác 2 pha với hàm giả: lượt giác kỹ cho chiều dài nhân `ti_le_ky`. Trả về (kết quả, nhật ký)."""
        nhat_ky = []

        def ham(rap, r, cfg):
            nhat_ky.append((r, cfg.giay_moi_so_do))
            sd = giac_gia(rap, r, cfg)
            k = ti_le_ky if cfg.giay_moi_so_do == 8 else 1.0
            return dataclasses.replace(sd, dai=sd.dai * k, hieu_suat=sd.hieu_suat / k)
        return toi_uu(self.rap, dataclasses.replace(self.cfg, giay_nhanh=1.5), ham_giac=ham, in_ra=im_lang), nhat_ky

    def test_2_pha(self) -> None:
        (kh, da, xong), nhat_ky = self.chay_2_pha(0.97)
        self.assertTrue(xong)
        nhanh, ky = ([r for r, g in nhat_ky if g == giay] for giay in (1.5, 8))
        self.assertEqual([g for _, g in nhat_ky], [1.5] * len(nhanh) + [8] * len(ky))  # nhanh hết rồi mới kỹ
        self.assertEqual(sorted(ky), sorted(kh))  # chỉ giác kỹ sơ đồ được chọn
        self.assertEqual(set(nhanh), set(da))
        for r in da:
            self.assertAlmostEqual(da[r].dai, giac_gia(self.rap, r, self.cfg).dai * (0.97 if r in kh else 1))

    def test_2_pha_bo_ban_dai_hon(self) -> None:
        (kh, da, _), _ = self.chay_2_pha(1.02)
        for r in kh:
            self.assertEqual(da[r], giac_gia(self.rap, r, self.cfg))

    def test_2_pha_bo_ban_khong_hop_le(self) -> None:
        rap = TestGiac.RAP
        cfg = dataclasses.replace(TestGiac.CFG, ao_toi_da=1, giay_nhanh=0.5)

        def so_do(khe: float) -> SoDo:
            vt = (ViTri("A|S", 0.0, 0.0, 0.0), ViTri("A|S", 0.0, 100.0 + khe, 0.0))
            return SoDo((1,), 200.0 + khe, 0.5, vt)
        for khe_ky, duoc_thay in ((2.0, True), (0.5, False)):  # bản kỹ thứ hai ngắn hơn nhưng khe < 1 mm
            ham = lambda rap, r, c: so_do(9.0 if c.giay_moi_so_do == 0.5 else khe_ky)  # noqa: E731
            _, da, _ = toi_uu(rap, cfg, ham_giac=ham, in_ra=im_lang)
            self.assertEqual(da[(1,)], so_do(khe_ky if duoc_thay else 9.0))
            self.assertEqual(kiem_so_do(rap, da[(1,)], cfg), [])

    def test_song_song(self) -> None:
        cung_luc = threading.Barrier(2, timeout=10)  # chỉ qua được nếu có 2 lượt giác chạy cùng lúc
        luong = []

        def ham(rap, r, cfg):
            cung_luc.wait()
            luong.append(cfg.luong)
            return giac_gia(rap, r, cfg)
        ds = [(1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)]
        cfg = dataclasses.replace(self.cfg, song_song_so_do=2, luong=7)
        kq = list(vong_lap_mod._giac_nhieu(self.rap, ds, cfg, ham, None))
        self.assertEqual(kq, [(r, giac_gia(self.rap, r, cfg)) for r in ds])
        self.assertEqual(luong, [3] * 4)

    def test_song_song_cung_ket_qua_voi_tuan_tu(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mot_luong():
            tuan_tu = toi_uu(self.rap, self.cfg, ham_giac=giac_gia, in_ra=im_lang)
            cfg = dataclasses.replace(self.cfg, song_song_so_do=2, thu_muc_cache=tmp)
            self.assertEqual(toi_uu(self.rap, cfg, ham_giac=giac_gia, in_ra=im_lang), tuan_tu)

    def test_chi_mot_so_do_thi_dung_het_luong(self) -> None:
        ham = mock.Mock(side_effect=giac_gia)
        cfg = dataclasses.replace(self.cfg, song_song_so_do=4, luong=8)
        list(vong_lap_mod._giac_nhieu(self.rap, [(1, 1, 1, 1)], cfg, ham, None))
        self.assertEqual(ham.call_args.args[2].luong, 8)

    def test_sinh_cot_khong_cat_oan_khi_moc_bi_cam(self) -> None:
        """Hồi quy: đơn 8 size khả thi (tỷ lệ 6 áo dài 6629 mm <= 7000 ở hs=0.90, nhưng 7457 > 7000 ở hs=0.80)."""
        from giac.ke_hoach import chon_ke_hoach_lon, ty_le_can_bang
        from giac.ty_le import dien_tich as dt_tl
        sizes = list("ABCDEFGH")
        rap = {s: [ChiTiet("T", s, ((0.0, 0.0), (1000.0 + 40 * i, 0.0), (1000.0 + 40 * i, 1500.0), (0.0, 1500.0)), 1)]
               for i, s in enumerate(sizes)}
        cfg = CauHinh(don_hang={**{s: 100 for s in "ABCD"}, **{s: 200 for s in "EFGH"}},
                      kho_vai=1750.0, dai_toi_da=7000.0, ban_toi_da=2, ao_toi_da=6, lop_toi_da=100, buoc_lop=10)
        uoc = lambda r: dt_tl(rap, r, cfg) / (cfg.kho_vai * (0.90 if sum(r) == 6 else 0.80))  # noqa: E731
        kh, _ = chon_ke_hoach_lon(rap, {ty_le_can_bang(6, cfg): math.inf}, uoc, cfg, "re_nhat")
        self.assertIsNotNone(kh)
        self.assertLessEqual(sum(b for _, b in kh.values()), 2)
        for k, s in enumerate(sizes):
            self.assertEqual(sum(r[k] * lop for r, (lop, _) in kh.items()), cfg.don_hang[s])


if __name__ == "__main__":
    unittest.main()
