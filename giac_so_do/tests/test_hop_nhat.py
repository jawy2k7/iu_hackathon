"""Kiểm thử hợp nhất `hop-nhat`: định tuyến 2 lõi (`nest_giac` Wave 6 + `nest` NFP/AVX2)."""
from __future__ import annotations

import json
import math
import sys
import unittest
from pathlib import Path

GOC_GIAC = Path(__file__).resolve().parents[1]
GOC_REPO = GOC_GIAC.parent
if str(GOC_GIAC) not in sys.path:
    sys.path.insert(0, str(GOC_GIAC))

from giac.cache import tao_khoa
from giac.cau_hinh import DONG_CO_HOP_LE, NEST, NEST_NFP, CauHinh
from giac.doc_rap import ChiTiet
from giac.giac import co_the_dung_nfp, giac, goi_nest_nfp
from giac.kiem_tra import kiem_so_do
from giac.quy_tac import giac_co_quy_tac


def _rap_mau() -> dict[str, list[ChiTiet]]:
    """Bộ rập đơn giản gồm chữ nhật và chữ L để thử nhanh 2 lõi."""
    return {
        "S": [
            ChiTiet("THAN_TRUOC", "S", ((0.0, 0.0), (420.0, 0.0), (420.0, 300.0), (0.0, 300.0)), 2),
            ChiTiet("THAN_SAU", "S", ((0.0, 0.0), (360.0, 0.0), (360.0, 120.0), (140.0, 120.0),
                                      (140.0, 280.0), (0.0, 280.0)), 1),
        ],
        "M": [
            ChiTiet("THAN_TRUOC", "M", ((0.0, 0.0), (460.0, 0.0), (460.0, 320.0), (0.0, 320.0)), 2),
            ChiTiet("THAN_SAU", "M", ((0.0, 0.0), (390.0, 0.0), (390.0, 130.0), (150.0, 130.0),
                                      (150.0, 300.0), (0.0, 300.0)), 1),
        ],
    }


CAN_HAI_LOI = unittest.skipUnless(NEST.exists() and NEST_NFP.exists(), "cần dựng cả nest và nest_giac")


class TestCauHinhVaCache(unittest.TestCase):
    def test_dong_co_hop_le(self) -> None:
        self.assertEqual(CauHinh().dong_co, "nfp")
        for ten in DONG_CO_HOP_LE:
            self.assertEqual(CauHinh(dong_co=ten).dong_co, ten)
        with self.assertRaises(ValueError):
            CauHinh(dong_co="khong_ton_tai")

    def test_cache_key_phan_tach(self) -> None:
        rap = _rap_mau()
        k_w6 = tao_khoa(rap, (1, 1), CauHinh(don_hang={"S": 10, "M": 10}, dong_co="wave6"))
        k_nfp = tao_khoa(rap, (1, 1), CauHinh(don_hang={"S": 10, "M": 10}, dong_co="nfp"))
        k_ss = tao_khoa(rap, (1, 1), CauHinh(don_hang={"S": 10, "M": 10}, dong_co="song_song"))
        k_ep = tao_khoa(rap, (1, 1), CauHinh(don_hang={"S": 10, "M": 10}, dong_co="nfp_ep"))
        self.assertEqual(len({k_w6, k_nfp, k_ss, k_ep}), 4)


class TestMaTranDinhTuyen(unittest.TestCase):
    @CAN_HAI_LOI
    def test_co_the_dung_nfp(self) -> None:
        base = dict(don_hang={"S": 10, "M": 10}, bien_khe=1.0005)
        for che_do in ("hai_chieu", "mot_chieu", "cung_chieu_ao", "tu_do"):
            self.assertTrue(co_the_dung_nfp(CauHinh(che_do_canh_soi=che_do, **base)), che_do)
        self.assertTrue(co_the_dung_nfp(CauHinh(che_do_canh_soi="bon_chieu", **base)))
        self.assertTrue(co_the_dung_nfp(CauHinh(che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0, **base)))
        self.assertFalse(co_the_dung_nfp(CauHinh(che_do_canh_soi="hai_chieu", nghieng_toi_da=2.0, **base)))
        self.assertFalse(co_the_dung_nfp(CauHinh(goc_chi_tiet={"THAN_TRUOC": (0.0, 90.0)}, **base)))
        self.assertFalse(co_the_dung_nfp(CauHinh(vung_loi_vai=((100.0, 100.0, 200.0, 200.0),), **base)))
        self.assertFalse(co_the_dung_nfp(CauHinh(chu_ky_soc_x=50.0, nhom_canh_soc=(("THAN_TRUOC",),), **base)))
        self.assertFalse(co_the_dung_nfp(CauHinh(**base), khoi_tao=[{"set_id": 0}]))


class TestStressManifest(unittest.TestCase):
    def test_du_17_de_stress(self) -> None:
        manifest_path = GOC_REPO / "tests" / "stress" / "manifest.json"
        self.assertTrue(manifest_path.exists())
        entries = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(len(entries), 17)
        for e in entries:
            self.assertTrue((GOC_REPO / "tests" / "stress" / e["file"]).exists(), e["file"])


@CAN_HAI_LOI
class TestE2EDualEngine(unittest.TestCase):
    def setUp(self) -> None:
        self.rap = _rap_mau()
        self.base = dict(don_hang={"S": 10, "M": 10}, kho_vai=1500.0, dai_toi_da=6000.0,
                         bien_khe=1.0005, giay_moi_so_do=2.0, luong=4, seed=1)

    def test_nfp_4_che_do(self) -> None:
        for che_do in ("hai_chieu", "mot_chieu", "cung_chieu_ao", "tu_do"):
            cfg = CauHinh(che_do_canh_soi=che_do, dong_co="nfp", **self.base)
            sd = goi_nest_nfp(self.rap, (1, 1), cfg)
            self.assertTrue(math.isfinite(sd.dai), che_do)
            self.assertEqual(kiem_so_do(self.rap, sd, cfg), [], che_do)

    def test_nfp_theo_khe_cua_don(self) -> None:
        """Lõi mới nhận khe của xưởng qua trường `khe`: khe lớn vẫn hợp lệ ở đúng khe đó, quá 20 mm thì về Wave 6."""
        for khe in (0.5, 5.0):
            cfg = CauHinh(che_do_canh_soi="hai_chieu", dong_co="nfp", **{**self.base, "bien_khe": khe})
            sd = goi_nest_nfp(self.rap, (1, 1), cfg)
            self.assertTrue(math.isfinite(sd.dai), khe)
            self.assertEqual(kiem_so_do(self.rap, sd, cfg), [], khe)
        self.assertFalse(co_the_dung_nfp(CauHinh(**{**self.base, "bien_khe": 20.5})))

    def test_song_song_nfp_ep_tu_dong(self) -> None:
        for dc in ("song_song", "nfp_ep", "tu_dong"):
            cfg = CauHinh(che_do_canh_soi="hai_chieu", dong_co=dc, **self.base)
            sd = giac(self.rap, (1, 1), cfg)
            self.assertTrue(math.isfinite(sd.dai), dc)
            self.assertEqual(kiem_so_do(self.rap, sd, cfg), [], dc)

    def test_cung_chieu_ao_qua_quy_tac(self) -> None:
        for dc in ("nfp", "song_song", "tu_dong"):
            cfg = CauHinh(che_do_canh_soi="cung_chieu_ao", dong_co=dc, **self.base)
            sd = giac_co_quy_tac(self.rap, (1, 1), cfg)
            self.assertTrue(math.isfinite(sd.dai), dc)
            self.assertEqual(kiem_so_do(self.rap, sd, cfg), [], dc)

    def test_tu_dong_fallback_rang_buoc_wave6(self) -> None:
        cac_ca = [
            dict(che_do_canh_soi="hai_chieu", vung_loi_vai=((300.0, 200.0, 450.0, 450.0),)),
            dict(che_do_canh_soi="hai_chieu", chu_ky_soc_x=100.0, dung_sai_soc=1.0,
                 nhom_canh_soc=(("THAN_TRUOC",),)),
            dict(che_do_canh_soi="bon_chieu", vung_loi_vai=((300.0, 200.0, 450.0, 450.0),)),
        ]
        for extra in cac_ca:
            cfg = CauHinh(dong_co="tu_dong", **self.base, **extra)
            self.assertFalse(co_the_dung_nfp(cfg), extra)
            sd = giac_co_quy_tac(self.rap, (1, 1), cfg)
            self.assertTrue(math.isfinite(sd.dai), extra)
            self.assertEqual(kiem_so_do(self.rap, sd, cfg), [], extra)

    @CAN_HAI_LOI
    def test_nghieng_va_bon_chieu_dung_so_do_hai_chieu(self) -> None:
        """Hai chế độ này nhận sơ đồ 0°/180° của lõi mới, và sơ đồ phải qua bộ kiểm của đúng chế độ đó."""
        for extra in (dict(che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0), dict(che_do_canh_soi="bon_chieu")):
            cfg = CauHinh(dong_co="nfp", **self.base, **extra)
            self.assertTrue(co_the_dung_nfp(cfg), extra)
            sd = giac_co_quy_tac(self.rap, (1, 1), cfg)
            self.assertTrue(math.isfinite(sd.dai), extra)
            self.assertEqual(kiem_so_do(self.rap, sd, cfg), [], extra)
            self.assertLessEqual({round(v.goc) % 360 for v in sd.vi_tri}, {0, 180}, extra)


if __name__ == "__main__":
    unittest.main()
