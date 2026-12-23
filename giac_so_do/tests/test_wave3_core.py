"""Kiểm thử Wave 3 (lõi): chuẩn góc xoay, `nest --init`, phân tích sơ đồ, giác phần còn lại, nén chặt, Pareto.

Chạy (trong `giac_so_do/`):
    .venv/bin/python -m unittest tests.test_wave3_core -v
Các lớp *E2E gọi binary thật `solver_cpp/bin/nest`, nên cần dựng trước: sh solver_cpp/build.sh --ml
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import Any, Sequence
from unittest import mock

from giac import erp as erp_mod
from giac import phan_tich as pt_mod
from giac.cau_hinh import CHE_DO_CANH_SOI, NEST, CauHinh
from giac.doc_rap import ChiTiet
from giac.erp import chay_pareto_ba_muc_tieu, kiem_so_do_chi_tiet, verify
from giac.giac import SoDo, ViTri, _quy_tac_goc, bai_toan, dinh_dat, giac, hinh_theo_ma, tu_dinh
from giac.phan_tich import giac_phan_con_lai, kiem_lech_mau_ngang_kho, nen_chat_so_do, tinh_vung_noi_vai
from giac.quy_tac import giac_co_quy_tac, goc_cho_phep, goc_duoc_phep

CAN_NEST = unittest.skipUnless(NEST.exists(), "chưa dựng solver_cpp/bin/nest")
TAM_GIAC = ((0.0, 0.0), (300.0, 0.0), (0.0, 170.0))
CHU_L = ((0.0, 0.0), (260.0, 0.0), (260.0, 90.0), (100.0, 90.0), (100.0, 210.0), (0.0, 210.0))


def chu_nhat(ten: str, size: str, dai: float, cao: float, so_luong: int = 1) -> ChiTiet:
    """Chi tiết chữ nhật dai × cao, góc ở (0, 0)."""
    return ChiTiet(ten, size, ((0.0, 0.0), (dai, 0.0), (dai, cao), (0.0, cao)), so_luong)


def rap_nho(*sizes: str) -> dict[str, list[ChiTiet]]:
    """Mỗi size: chữ nhật A, chữ L (2 cái) và tam giác T; đều không đối xứng gương để lộ lỗi lật."""
    return {s: [chu_nhat("A", s, 300.0 + 20 * k, 200.0), ChiTiet("B", s, CHU_L, 2), ChiTiet("T", s, TAM_GIAC, 1)]
            for k, s in enumerate(sizes)}


def cfg_nho(*sizes: str, **kw: Any) -> CauHinh:
    return CauHinh(don_hang={s: 10 for s in sizes}, **{"giay_moi_so_do": 1, "luong": 4, "kho_vai": 700.0, **kw})


def xep_hang(rap: dict[str, list[ChiTiet]], ty_le: Sequence[int], cfg: CauHinh, ho: float = 30.0) -> tuple[ViTri, ...]:
    """Sơ đồ hợp lệ nhưng giãn: một hàng theo x, không xoay, cách nhau `ho` mm."""
    x, vi_tri = 0.0, []
    for s, n in zip(cfg.sizes, ty_le):
        for ct in rap[s] if n else ():
            for _ in range(n * ct.so_luong):
                vi_tri.append(ViTri(ct.ma, 0.0, x, 0.0))
                x += max(p[0] for p in ct.hinh) + ho
    return tuple(vi_tri)


def dai_that(rap: dict[str, list[ChiTiet]], vi_tri: Sequence[ViTri]) -> float:
    hinh = hinh_theo_ma(rap)
    return max(x for vt in vi_tri for x, _ in dinh_dat(hinh[vt.ma], vt))


class KiemSoDo(unittest.TestCase):
    """Phần dùng chung: kiểm sơ đồ bằng cả kiem_so_do_chi_tiet lẫn src/verifier.py."""

    def dat_kiem_dinh(self, rap: dict[str, list[ChiTiet]], sd: SoDo, cfg: CauHinh) -> None:
        self.assertEqual(kiem_so_do_chi_tiet(rap, sd, cfg)["loi"], [])
        hinh = hinh_theo_ma(rap)
        ra = {"placements": [{"set_id": 0, "piece_id": vt.ma, "vertices": [list(p) for p in dinh_dat(hinh[vt.ma], vt)]}
                             for vt in sd.vi_tri]}
        bc = verify({**bai_toan(rap, sd.ty_le, cfg), "L": sd.dai}, ra, gap=cfg.bien_khe)
        self.assertEqual(bc["errors"], [])
        self.assertAlmostEqual(sd.dai, dai_that(rap, sd.vi_tri), places=9)


class TestChuanGoc(unittest.TestCase):
    def test_goc_va_co_theo_che_do(self) -> None:
        nghieng = (0.0, 2.0, 178.0, 180.0, 182.0, 358.0)
        for che_do, t, co, goc, lech in (
            ("hai_chieu", 0.0, ["--grain"], (0.0, 180.0), 0.0),
            ("mot_chieu", 0.0, ["--one-way"], (0.0,), 0.0),
            ("nghieng_nhe", 0.0, ["--grain"], (0.0, 180.0), 0.0),
            ("hai_chieu", 2.0, ["--grain", "--tilt", "2.0"], nghieng, 2.0),
            ("nghieng_nhe", 2.0, ["--grain", "--tilt", "2.0"], nghieng, 2.0),
            ("mot_chieu", 2.0, ["--one-way", "--tilt", "2.0"], (0.0, 2.0, 358.0), 2.0),
            ("bon_chieu", 0.0, [], (0.0, 90.0, 180.0, 270.0), 0.0),
            ("bon_chieu", 2.0, [], (0.0, 90.0, 180.0, 270.0), 0.0),
            ("tu_do", 2.0, ["--free"], None, 0.0),
        ):
            with self.subTest(che_do=che_do, nghieng=t):
                self.assertEqual(_quy_tac_goc(CauHinh(che_do_canh_soi=che_do, nghieng_toi_da=t)), (co, goc, lech))

    def test_goc_duoc_phep(self) -> None:
        for che_do, t, duoc, cam in (
            ("hai_chieu", 0.0, (0.0, 180.0), (1.0, 90.0)),
            # nest chỉ xoay đúng ±t, không xoay lưng chừng, nên 1.5° với t = 2 là sai
            ("mot_chieu", 2.0, (0.0, 2.0, 358.0), (1.5, 180.0)),
            ("cung_chieu_ao", 2.0, (0.0, 2.0, 178.0, 182.0, 358.0), (1.0, 90.0)),
            ("bon_chieu", 5.0, (0.0, 90.0, 270.0), (2.0, 83.5)),
            ("tu_do", 0.0, (0.0, 33.3, 359.9), ()),
        ):
            cfg = CauHinh(che_do_canh_soi=che_do, nghieng_toi_da=t)
            for goc in duoc + cam:
                with self.subTest(che_do=che_do, goc=goc):
                    self.assertEqual(goc_duoc_phep(goc, "A", cfg), goc in duoc)

    def test_goc_rieng_thang_che_do_chung(self) -> None:
        cfg = CauHinh(che_do_canh_soi="tu_do", goc_chi_tiet={"A": (0.0,)})
        self.assertFalse(goc_duoc_phep(33.3, "A", cfg))
        self.assertTrue(goc_duoc_phep(33.3, "B", cfg))

    def test_nghieng_ngoai_khoang_va_che_do_la(self) -> None:
        for t in (-1.0, 15.5, math.nan):
            with self.subTest(t=t), self.assertRaises(ValueError):
                goc_cho_phep(CauHinh(che_do_canh_soi="mot_chieu", nghieng_toi_da=t))
        with self.assertRaises(ValueError):
            goc_cho_phep(CauHinh(che_do_canh_soi="ngang"))

    def test_bon_chieu_ghi_goc_vao_de(self) -> None:
        """Mặc định của nest là 4 góc theo cạnh dài nhất, có thể ra 83,5°, nên đề phải ghi rõ bội 90°."""
        rap = rap_nho("M")
        de = bai_toan(rap, (1,), cfg_nho("M", che_do_canh_soi="bon_chieu"))
        self.assertTrue(all(p["allowed_angles"] == [0.0, 90.0, 180.0, 270.0] for p in de["pieces"]))
        self.assertTrue(all("allowed_angles" not in p for p in bai_toan(rap, (1,), cfg_nho("M"))["pieces"]))

    def test_tu_dinh_goc_tu_do(self) -> None:
        vt = ViTri("T|M", 33.3, 12.5, 200.0)
        kq = tu_dinh("T|M", TAM_GIAC, dinh_dat(TAM_GIAC, vt), goc_cho_phep=None)
        self.assertAlmostEqual(kq.goc, 33.3, places=9)
        self.assertAlmostEqual(kq.tx, 12.5, places=8)
        with self.assertRaises(ValueError):
            tu_dinh("T|M", TAM_GIAC, dinh_dat(TAM_GIAC, vt))
        with self.assertRaises(ValueError):  # lật gương: không phép xoay nào khớp
            tu_dinh("T|M", TAM_GIAC, [(-x, y) for x, y in TAM_GIAC], goc_cho_phep=None)

    def test_doc_don_erp_nhan_che_do_moi(self) -> None:
        self.assertEqual(len(CHE_DO_CANH_SOI), 6)
        for che_do in ("bon_chieu", "tu_do"):
            cfg, _ = erp_mod.doc_don_erp({"don_hang": {"M": 10}, "che_do_canh_soi": che_do})
            self.assertEqual(cfg.che_do_canh_soi, che_do)


@CAN_NEST
class TestGocE2E(KiemSoDo):
    def _giac(self, che_do: str, t: float, ty_le: tuple[int, ...] = (2,)) -> tuple[SoDo, CauHinh]:
        cfg = cfg_nho("M", che_do_canh_soi=che_do, nghieng_toi_da=t)
        rap = rap_nho("M")
        sd = giac_co_quy_tac(rap, ty_le, cfg)
        self.dat_kiem_dinh(rap, sd, cfg)
        return sd, cfg

    def test_bon_chieu(self) -> None:
        sd, _ = self._giac("bon_chieu", 0.0)
        self.assertTrue(all(min(vt.goc % 90.0, 90.0 - vt.goc % 90.0) <= 1e-4 for vt in sd.vi_tri))

    def test_tu_do(self) -> None:
        self._giac("tu_do", 0.0)

    def test_mot_chieu_nghieng(self) -> None:
        sd, _ = self._giac("mot_chieu", 2.0)
        self.assertTrue(all(abs((vt.goc + 180.0) % 360.0 - 180.0) <= 2.0 + 1e-4 for vt in sd.vi_tri))

    def test_cung_chieu_ao_nghieng(self) -> None:
        sd, _ = self._giac("cung_chieu_ao", 2.0, (2,))
        xuoi: dict[str, int] = {}
        for vt in sd.vi_tri:
            lech = (vt.goc + 90.0) % 180.0 - 90.0
            self.assertLessEqual(abs(lech), 2.0 + 1e-4)
            xuoi[vt.ma] = xuoi.get(vt.ma, 0) + (not 90.0 <= vt.goc < 270.0)
        self.assertEqual(xuoi["B|M"], 2 * xuoi["A|M"])  # mỗi áo có 1 A, 2 B, 1 T cùng chiều
        self.assertEqual(xuoi["T|M"], xuoi["A|M"])


@CAN_NEST
class TestInitCpp(unittest.TestCase):
    def _chay(self, dat: list[dict[str, Any]], de: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        with tempfile.TemporaryDirectory() as tam:
            vao, dau, ra, bc = (Path(tam) / t for t in ("de.json", "dau.json", "ra.json", "bc.json"))
            vao.write_text(json.dumps(de), encoding="utf-8")
            dau.write_text(json.dumps({"placements": dat}), encoding="utf-8")
            kq = subprocess.run([str(NEST), str(vao), str(ra), "--sets", "1", "--grain", "--gap", "1.0005", "--time", "1",
                                 "--threads", "4", "--quiet", "--report", str(bc), "--init", str(dau)],
                                capture_output=True, text=True, timeout=60)
            return kq.returncode, json.loads(ra.read_text(encoding="utf-8")) if kq.returncode == 0 else {}

    def test_khong_xau_hon_va_tu_choi_dau_vao_sai(self) -> None:
        rap, cfg = rap_nho("M"), cfg_nho("M")
        de = bai_toan(rap, (1,), cfg)
        hinh = hinh_theo_ma(rap)
        dau = [{"piece_id": vt.ma, "vertices": [list(p) for p in dinh_dat(hinh[vt.ma], vt)]}
               for vt in xep_hang(rap, (1,), cfg)]
        ma, ra = self._chay(dau, de)
        self.assertEqual(ma, 0)
        x_max = lambda ds: max(x for p in ds for x, _ in p["vertices"])  # noqa: E731
        self.assertLessEqual(x_max(ra["placements"]), x_max(dau) + 1e-6)

        lat = [{**p, "vertices": [[x, 300.0 - y] for x, y in p["vertices"]]} for p in dau]
        for ten, sai in (("thiếu mảnh", dau[:-1]), ("đè nhau", [dau[0], *dau[1:3], {**dau[3], "vertices": [
                [x - dau[3]["vertices"][0][0], y] for x, y in dau[3]["vertices"]]}]), ("lật gương", lat)):
            with self.subTest(ten):
                self.assertNotEqual(self._chay(sai, de)[0], 0)


class TestVungNoiVai(unittest.TestCase):
    @staticmethod
    def _o(x0: float, x1: float) -> tuple[tuple[float, float], ...]:
        return ((x0, 0.0), (x1, 0.0), (x1, 100.0), (x0, 100.0))

    def test_khe_sach(self) -> None:
        kq = tinh_vung_noi_vai([("A|M", self._o(0, 900)), ("B|M", self._o(940, 2000))], 2000.0, 1500.0, so_goi_y=1)
        self.assertEqual(kq["goi_y"], [{
            "thu_tu": 1, "x_noi_mm": 920.0, "x_trai_mm": 920.0, "x_phai_mm": 920.0, "do_rong_goi_mm": 0.0,
            "so_manh_cat_qua": 0, "danh_sach_manh": [], "sach_hoan_toan": True}])

    def test_chong_lan(self) -> None:
        """Không có khe sạch: chỗ tốt nhất là đoạn chỉ cắt chi tiết C ngắn nhất."""
        hinh = [("A|M", self._o(0, 1000)), ("C|M", self._o(900, 1300)), ("B|M", self._o(1200, 2400))]
        g = tinh_vung_noi_vai(hinh, 2400.0, 1500.0, so_goi_y=1)["goi_y"][0]
        self.assertEqual((g["x_trai_mm"], g["x_phai_mm"], g["do_rong_goi_mm"]), (900.0, 1300.0, 400.0))
        self.assertEqual((g["danh_sach_manh"], g["so_manh_cat_qua"], g["sach_hoan_toan"]), (["C|M"], 1, False))
        self.assertTrue(1000.0 <= g["x_noi_mm"] <= 1200.0)

    def test_cach_nhau_va_trong_bien(self) -> None:
        hinh = [(f"P{i}|M", self._o(i * 200.0, i * 200.0 + 190.0)) for i in range(30)]
        kq = tinh_vung_noi_vai(hinh, 5990.0, 1500.0, so_goi_y=4)
        xs = sorted(g["x_noi_mm"] for g in kq["goi_y"])
        self.assertEqual(len(xs), 4)
        self.assertTrue(all(g["sach_hoan_toan"] for g in kq["goi_y"]))
        self.assertTrue(250.0 <= xs[0] and xs[-1] <= 5740.0)
        self.assertGreaterEqual(min(b - a for a, b in zip(xs, xs[1:])), 5990.0 / 6 - 1e-6)
        self.assertEqual([g["thu_tu"] for g in kq["goi_y"]], [1, 2, 3, 4])

    def test_rong_va_tham_so_sai(self) -> None:
        self.assertEqual(tinh_vung_noi_vai([], 1000.0, 1500.0), {"dai_mm": 1000.0, "so_goi_y": 3, "goi_y": []})
        for kw in ({"so_goi_y": 0}, {"bien_le_mm": -1.0}):
            with self.subTest(kw), self.assertRaises(ValueError):
                tinh_vung_noi_vai([], 1000.0, 1500.0, **kw)


class TestLechMau(unittest.TestCase):
    HINH = {f"{t}|{s}": ((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)) for t in "AB" for s in "SM"}

    def _kiem(self, **y_b: float) -> dict[str, Any]:
        """Mỗi size: A ở y = 0, B ở y cho trước; trọng tâm lệch nhau đúng bằng y đó."""
        vi_tri = [vt for s, y in y_b.items() for vt in (ViTri(f"A|{s}", 0.0, 0.0, 0.0), ViTri(f"B|{s}", 0.0, 200.0, y))]
        return kiem_lech_mau_ngang_kho(vi_tri, self.HINH, 1000.0)

    def test_ba_muc_do(self) -> None:
        for y, muc, canh_bao in ((249.0, "TOT", 0), (250.0, "TRUNG_BINH", 0), (399.0, "TRUNG_BINH", 0),
                                 (400.0, "CANH_BAO", 1)):
            with self.subTest(y=y):
                kq = self._kiem(M=y)
                self.assertEqual((kq["muc_do_tong"], kq["so_size_canh_bao"], kq["co_canh_bao"]),
                                 (muc, canh_bao, bool(canh_bao)))
                self.assertAlmostEqual(kq["theo_size"][0]["lech_bien_giua_pct"], y / 10.0)

    def test_nhieu_size(self) -> None:
        kq = self._kiem(S=100.0, M=600.0)
        self.assertEqual([(s["size"], s["so_manh"], s["canh_bao"]) for s in kq["theo_size"]],
                         [("S", 2, False), ("M", 2, True)])
        m = kq["theo_size"][1]
        self.assertAlmostEqual(m["y_min_mm"], 50.0)
        self.assertAlmostEqual(m["y_max_mm"], 650.0)
        self.assertEqual(kq["muc_do_tong"], "CANH_BAO")

    def test_so_do_xoay_180(self) -> None:
        """Trọng tâm phải tính trên hình đã xoay, không phải hình gốc."""
        kq = kiem_lech_mau_ngang_kho([ViTri("A|M", 180.0, 100.0, 100.0), ViTri("B|M", 0.0, 200.0, 0.0)], self.HINH, 1000.0)
        self.assertAlmostEqual(kq["theo_size"][0]["chenh_lech_y_mm"], 0.0)


class TestKhoaDauVao(unittest.TestCase):
    """Đầu vào sai phải bị chặn trước khi gọi nest."""

    def setUp(self) -> None:
        self.rap, self.cfg = rap_nho("M"), cfg_nho("M")
        self.vi_tri = xep_hang(self.rap, (1,), self.cfg)
        va = mock.patch.object(pt_mod, "goi_nest", side_effect=AssertionError("không được gọi nest"))
        va.start()
        self.addCleanup(va.stop)

    def _loi(self, mau: str, vi_tri: Sequence[ViTri], khoa: Sequence[int], cfg: CauHinh | None = None) -> None:
        with self.assertRaisesRegex(ValueError, mau):
            giac_phan_con_lai(self.rap, (1,), vi_tri, khoa, cfg or self.cfg)

    def test_chi_so_sai(self) -> None:
        self._loi("trùng", self.vi_tri, [0, 0])
        for i in (-1, 4, True, 1.0):
            with self.subTest(i=i):
                self._loi("chi_so_khoa", self.vi_tri, [i])

    def test_manh_khoa_sai(self) -> None:
        a, *con = self.vi_tri
        self._loi("không hợp lệ", (a, replace(con[0], tx=50.0), *con[1:]), [0, 1])   # đè nhau
        self._loi("không hợp lệ", (a, replace(con[0], tx=300.5), *con[1:]), [0, 1])  # khe 0,5 mm
        self._loi("không hợp lệ", (replace(a, ty=600.0), *con), [0])                 # thò khỏi khổ vải
        self._loi("không hợp lệ", (replace(a, tx=-1.0), *con), [0])
        self._loi("không cho phép", (replace(a, goc=90.0, tx=200.0), *con), [0])
        self._loi("không hợp lệ", self.vi_tri, [0], replace(self.cfg, vung_loi_vai=((10.0, 10.0, 20.0, 20.0),)))

    def test_thieu_manh_va_quy_tac_chua_ho_tro(self) -> None:
        self._loi("không khớp tỷ lệ", self.vi_tri[:-1], [0])
        self._loi("chưa hỗ trợ", self.vi_tri, [0], replace(self.cfg, nhom_ep_keo=("A",)))

    def test_ao_da_khoa_trai_chieu(self) -> None:
        cfg = replace(self.cfg, che_do_canh_soi="cung_chieu_ao")
        a, b, *con = self.vi_tri
        b = replace(b, goc=180.0, tx=b.tx + 260.0, ty=210.0)
        self._loi("cùng chiều", (a, b, *con), [0, 1], cfg)

    def test_khoa_het(self) -> None:
        sd = giac_phan_con_lai(self.rap, (1,), self.vi_tri, range(4), self.cfg)
        self.assertEqual(sd.vi_tri, self.vi_tri)
        self.assertAlmostEqual(sd.dai, dai_that(self.rap, self.vi_tri), places=9)


@CAN_NEST
class TestGiacPhanConLaiE2E(KiemSoDo):
    def _khoa(self, khoa: Sequence[int], ty_le: tuple[int, ...] = (2,), **kw: Any) -> SoDo:
        rap, cfg = rap_nho("M"), cfg_nho("M", **kw)
        vi_tri = xep_hang(rap, ty_le, cfg)
        sd = giac_phan_con_lai(rap, ty_le, vi_tri, khoa, cfg)
        self.dat_kiem_dinh(rap, sd, cfg)
        self.assertEqual([vt.ma for vt in sd.vi_tri], [vt.ma for vt in vi_tri])
        for i in khoa:
            self.assertEqual(sd.vi_tri[i], vi_tri[i])  # mảnh khóa giữ đúng từng số
        self.assertLess(sd.dai, dai_that(rap, vi_tri))
        return sd

    def test_theo_che_do_canh_soi(self) -> None:
        for che_do, t in (("hai_chieu", 0.0), ("mot_chieu", 2.0), ("nghieng_nhe", 2.0), ("bon_chieu", 0.0),
                          ("tu_do", 0.0), ("cung_chieu_ao", 0.0), ("cung_chieu_ao", 2.0)):
            with self.subTest(che_do=che_do, nghieng=t):
                self._khoa([0, 2], che_do_canh_soi=che_do, nghieng_toi_da=t)

    def test_khong_khoa_manh_nao(self) -> None:
        self._khoa([])

    def test_kem_vung_loi_va_khe_rieng(self) -> None:
        self._khoa([1], vung_loi_vai=((100.0, 450.0, 200.0, 500.0),))
        self._khoa([1], khe_rieng={"A": 6.0})

    def test_so_do_hien_tai_sai_van_giac_lai_duoc(self) -> None:
        """Mảnh chưa khóa đang đè lên mảnh khóa (vừa kéo tay): giác lại phải sửa được."""
        rap, cfg = rap_nho("M"), cfg_nho("M")
        a, *con = xep_hang(rap, (1,), cfg)
        sd = giac_phan_con_lai(rap, (1,), (a, replace(con[0], tx=10.0), *con[1:]), [0], cfg)
        self.dat_kiem_dinh(rap, sd, cfg)
        self.assertEqual(sd.vi_tri[0], a)

    def test_canh_soc_khong_cho_khoa_nua_ao(self) -> None:
        rap = rap_nho("M")
        cfg = cfg_nho("M", chu_ky_soc_x=50.0, nhom_canh_soc=(("A", "T"),))
        vi_tri = xep_hang(rap, (1,), cfg)
        with self.assertRaisesRegex(ValueError, "pha sọc"):
            giac_phan_con_lai(rap, (1,), vi_tri, [0], cfg)


@CAN_NEST
class TestNenChatE2E(KiemSoDo):
    def test_nen_ngan_hon_theo_che_do(self) -> None:
        rap = rap_nho("M")
        for che_do, t in (("hai_chieu", 0.0), ("mot_chieu", 2.0), ("bon_chieu", 0.0), ("tu_do", 0.0),
                          ("cung_chieu_ao", 2.0)):
            with self.subTest(che_do=che_do, nghieng=t):
                cfg = cfg_nho("M", che_do_canh_soi=che_do, nghieng_toi_da=t)
                vi_tri = xep_hang(rap, (2,), cfg)
                sd = nen_chat_so_do(rap, (2,), vi_tri, cfg)
                self.dat_kiem_dinh(rap, sd, cfg)
                self.assertLess(sd.dai, dai_that(rap, vi_tri))
                self.assertEqual([vt.ma for vt in sd.vi_tri], [vt.ma for vt in vi_tri])

    def test_nen_so_do_nest_khong_xau_hon(self) -> None:
        rap, cfg = rap_nho("S", "M"), cfg_nho("S", "M")
        dau = giac(rap, (1, 1), cfg)
        sd = nen_chat_so_do(rap, (1, 1), dau.vi_tri, cfg)
        self.dat_kiem_dinh(rap, sd, cfg)
        self.assertLessEqual(sd.dai, dau.dai)

    def test_kem_vung_loi_khe_rieng_va_canh_soc(self) -> None:
        rap = rap_nho("M")
        for kw in ({"vung_loi_vai": ((400.0, 400.0, 500.0, 450.0),)}, {"khe_rieng": {"A": 6.0}},
                   {"chu_ky_soc_x": 10.0, "nhom_canh_soc": (("A", "T"),)}):
            with self.subTest(kw):
                cfg = cfg_nho("M", **kw)
                # Bắt đầu cách mép 10 mm để hình đã nới khe riêng vẫn nằm trong vải
                vi_tri = tuple(replace(vt, tx=vt.tx + 10.0, ty=10.0) for vt in xep_hang(rap, (1,), cfg, ho=40.0))
                sd = nen_chat_so_do(rap, (1,), vi_tri, cfg)
                self.dat_kiem_dinh(rap, sd, cfg)
                self.assertLessEqual(sd.dai, dai_that(rap, vi_tri))

    def test_so_do_sai_bi_chan(self) -> None:
        rap, cfg = rap_nho("M"), cfg_nho("M")
        a, *con = xep_hang(rap, (1,), cfg)
        with self.assertRaisesRegex(ValueError, "không hợp lệ"):
            nen_chat_so_do(rap, (1,), (a, replace(con[0], tx=10.0), *con[1:]), cfg)

    def test_nest_loi_hoac_khong_ngan_hon_thi_giu_nguyen(self) -> None:
        rap, cfg = rap_nho("M"), cfg_nho("M")
        vi_tri = xep_hang(rap, (1,), cfg)
        with mock.patch.object(pt_mod, "goi_nest", return_value=None):
            self.assertEqual(nen_chat_so_do(rap, (1,), vi_tri, cfg).vi_tri, vi_tri)
        with mock.patch.object(pt_mod, "goi_nest", side_effect=RuntimeError("init")), self.assertWarns(RuntimeWarning):
            self.assertEqual(nen_chat_so_do(rap, (1,), vi_tri, cfg).vi_tri, vi_tri)


class TestPareto(unittest.TestCase):
    TRUONG = {"uu_tien", "nhan", "hop_le", "tong_vai_m", "dinh_muc_moi_ao_m", "so_ban", "hieu_suat_tb_pct",
              "tong_chi_phi_dong", "chi_phi_moi_ao_dong", "chenh_vai_m", "chenh_chi_phi_dong"}

    def _kiem_bang(self, kq: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """Đủ 3 hàng đúng thứ tự, đúng trường, và số liệu không mâu thuẫn giữa các hàng."""
        self.assertEqual(set(kq), {"thoi_gian_giay", "phuong_an"})
        self.assertEqual([h["uu_tien"] for h in kq["phuong_an"]], ["it_vai", "re_nhat", "it_ban"])
        self.assertEqual([h["nhan"] for h in kq["phuong_an"]],
                         ["Ít vải nhất", "Rẻ nhất (vải + bàn)", "Ít bàn cắt nhất"])
        hang = {h["uu_tien"]: h for h in kq["phuong_an"]}
        re = hang["re_nhat"]
        for h in hang.values():
            self.assertEqual(set(h), self.TRUONG)
            self.assertTrue(h["hop_le"])
            self.assertAlmostEqual(h["chenh_vai_m"], h["tong_vai_m"] - re["tong_vai_m"], places=3)
            self.assertAlmostEqual(h["chenh_chi_phi_dong"], h["tong_chi_phi_dong"] - re["tong_chi_phi_dong"], delta=0.01)
            self.assertGreaterEqual(h["chenh_chi_phi_dong"], 0.0)
            self.assertGreaterEqual(h["tong_vai_m"], hang["it_vai"]["tong_vai_m"])
            self.assertGreaterEqual(h["so_ban"], hang["it_ban"]["so_ban"])
        return hang

    def test_ba_hang_chung_cache(self) -> None:
        rap, cfg = rap_nho("S", "M"), cfg_nho("S", "M")
        cache: list[str | None] = []

        def so_do(r: tuple[int, ...]) -> SoDo:
            vi_tri = xep_hang(rap, r, cfg, ho=2.0)
            return SoDo(r, dai_that(rap, vi_tri), 0.5, vi_tri)

        def toi_uu_gia(_rap, cfg_chay, muc_tieu, **_kw):
            cache.append(cfg_chay.thu_muc_cache)
            # Lượt it_ban cố ý trả kế hoạch 2 bàn, kém hơn kế hoạch 1 bàn của hai lượt kia
            kh = {(1, 0): (10, 1), (0, 1): (10, 1)} if muc_tieu == "it_ban" else {(1, 1): (10, 1)}
            return kh, {r: so_do(r) for r in kh}, True

        with mock.patch.object(erp_mod, "toi_uu", toi_uu_gia):
            hang = self._kiem_bang(chay_pareto_ba_muc_tieu(rap, cfg))
            self.assertEqual(hang["it_ban"]["so_ban"], 1)
            self.assertEqual(len(cache), 3)
            self.assertEqual(len(set(cache)), 1)
            self.assertFalse(Path(cache[0]).exists())  # cache tạm đã dọn
            cache.clear()
            with tempfile.TemporaryDirectory() as tam:
                chay_pareto_ba_muc_tieu(rap, replace(cfg, thu_muc_cache=tam))
                self.assertEqual(cache, [tam] * 3)

    def test_khong_co_ke_hoach(self) -> None:
        with mock.patch.object(erp_mod, "toi_uu", lambda *_a, **_k: (None, {}, False)), \
                self.assertWarns(RuntimeWarning):
            kq = chay_pareto_ba_muc_tieu(rap_nho("M"), cfg_nho("M"))
        self.assertEqual([h["hop_le"] for h in kq["phuong_an"]], [False] * 3)
        self.assertEqual([h["tong_vai_m"] for h in kq["phuong_an"]], [0.0] * 3)

    def test_ngan_sach_sai(self) -> None:
        with self.assertRaises(ValueError):
            chay_pareto_ba_muc_tieu(rap_nho("M"), cfg_nho("M"), giay_moi_muc_tieu=0.0)


@CAN_NEST
class TestParetoE2E(TestPareto):
    """Chạy thật nest + ortools (cả các ca của TestPareto không cần chạy lại)."""
    test_ba_hang_chung_cache = test_khong_co_ke_hoach = test_ngan_sach_sai = None

    def test_that(self) -> None:
        cfg = cfg_nho("S", "M", so_lan_giac=4, giay_chon=2.0, ao_toi_da=3)
        self._kiem_bang(chay_pareto_ba_muc_tieu(rap_nho("S", "M"), cfg))

    def test_that_co_ngan_sach(self) -> None:
        cfg = cfg_nho("S", "M", so_lan_giac=4, giay_chon=2.0, ao_toi_da=3)
        self._kiem_bang(chay_pareto_ba_muc_tieu(rap_nho("S", "M"), cfg, giay_moi_muc_tieu=8.0))


if __name__ == "__main__":
    unittest.main()
