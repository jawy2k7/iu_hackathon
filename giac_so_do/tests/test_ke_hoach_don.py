"""Test phần nối bộ lập kế hoạch cả đơn vào web: uv run python -m unittest tests.test_ke_hoach_don (trong giac_so_do/).

Các test chạy thật cần lõi đã dựng (sh chung_ket/build.sh); chưa dựng thì bỏ qua.
"""
from __future__ import annotations

import doctest
import os
import types
import unittest
from unittest import mock

from giac.cau_hinh import CauHinh
from giac.doc_rap import ChiTiet
from giac.giac import dinh_dat
from giac.kiem_tra import kiem_so_do
from tro_ly import bao_gia, ke_hoach_don
from web import app as web_app

_HINH = {"THAN": [[0, 0], [700, 0], [640, 400], [0, 380]], "CO": [[-30, 5], [170, 5], [170, 95], [40, 155]]}
DE = {"W": 1500, "order": {"S": 60, "M": 41}, "pieces": [
    {"id": ten, "size": co, "quantity": 2 if ten == "THAN" else 1, "vertices": [[x * k, y * k] for x, y in h]} for co, k in (("S", 1.0), ("M", 1.06)) for ten, h in _HINH.items()]}
CO_LOI = ke_hoach_don.san_sang()


def chay(**them):
    """Chạy trọn một đơn như trang web gửi, 10 giây x 1 sơ đồ đủ để đi qua bộ lập kế hoạch."""
    return web_app._xu_ly_chay_ke_hoach({"de": DE, "ten_file": "a.json", "huong": "moi_bo", "giay_moi_so_do": 2.5, "so_lan_giac": 4, "song_song_so_do": 2, "luong": 2, **them})


@unittest.skipUnless(hasattr(web_app, "_cac_phuong_an"), "web này đã tự nối bộ lập kế hoạch, xem tests/test_loi_chung_ket.py")
class KeHoachDon(unittest.TestCase):
    def setUp(self):
        for ten in ("_xu_ly_chay_ke_hoach", "_toi_uu_de", "_cac_phuong_an"):  # trả web về như cũ sau mỗi test
            m = mock.patch.object(web_app, ten, getattr(web_app, ten))
            m.start()
            self.addCleanup(m.stop)

    def test_doctest(self):
        self.assertEqual(doctest.testmod(ke_hoach_don).failed, 0)

    def test_doi_so_do(self):
        """Đổi sang dạng của web giữ nguyên hình đã đặt, chỉ dời cả sơ đồ cho mép trái về 0."""
        hinh = ((0.0, 0.0), (60.0, 0.0), (60.0, 80.0), (10.0, 80.0))
        rap = {"S": [ChiTiet("R", "S", hinh, 2)]}
        cfg = CauHinh(don_hang={"S": 1}, kho_vai=100.0)
        dat = [types.SimpleNamespace(piece=0, rot=0, x=5.0, y=1.0), types.SimpleNamespace(piece=0, rot=180, x=130.0, y=90.0)]
        sd = ke_hoach_don._so_do(rap, cfg, (1,), rap["S"], types.SimpleNamespace(items=dat))
        self.assertEqual((sd.dai, sd.vi_tri[1].goc), (125.0, 180.0))
        for i, v in zip(dat, sd.vi_tri):
            s = -1 if i.rot else 1
            for (x, y), (u, w) in zip(hinh, dinh_dat(hinh, v)):
                self.assertAlmostEqual(u, i.x - 5 + s * x)
                self.assertAlmostEqual(w, i.y + s * y)
        self.assertAlmostEqual(sd.hieu_suat, 2 * 4400 / (125 * 100))

    @unittest.skipUnless(CO_LOI, "chưa dựng lõi của bộ lập kế hoạch")
    def test_ca_don(self):
        """Cả ba chế độ: đúng số lượng, giữ giới hạn người dùng nhập, đủ 3 phương án, phương án nào cũng qua bộ kiểm của web."""
        self.assertTrue(ke_hoach_don.noi())
        with mock.patch.object(web_app, "toi_uu", side_effect=AssertionError("không được quay về cách cũ")):
            for huong, gh in (("moi_bo", {}), ("tu_do", {"lop_toi_da": 9, "ao_toi_da": 5, "dai_toi_da": 3000}), ("mot_chieu", {"ao_toi_da": 6})):
                p, erp, *_ = chay(huong=huong, **gh)
                self.assertTrue(erp["hop_le"])
                self.assertGreaterEqual(len(p.cac_phuong_an), 3)
                self.assertEqual(p.ke_hoach, p.cac_phuong_an[0])
                vai = [sum(lop * p.da_giac[r].dai for r, (lop, _) in kh.items()) for kh in p.cac_phuong_an]
                self.assertLess(vai[0], min(vai) + 10)  # phương án mở sẵn là ít vải nhất, sai không quá 1 cm
                self.assertEqual({k: getattr(p.cfg_chay, k) for k in gh}, gh)
                self.assertTrue(all(o["de_xuat"] == (k not in gh) for k, o in p.thong_tin_de["gioi_han"].items()))
                for kh in p.cac_phuong_an:
                    self.assertEqual([sum(r[i] * lop for r, (lop, _) in kh.items()) for i in range(2)], [60, 41])
                    for r, (lop, ban) in kh.items():
                        self.assertLessEqual((sum(r), lop), (p.cfg_chay.ao_toi_da, ban * p.cfg_chay.lop_toi_da))
                        self.assertLessEqual(p.da_giac[r].dai, p.cfg_chay.dai_toi_da)
                        self.assertEqual(kiem_so_do(p.rap_cat, p.da_giac[r], p.cfg_chay), [])
            p, *_ = chay(huong="tu_do", goc_chi_tiet={"CO": 180})  # góc người dùng đặt riêng
            self.assertEqual({v.goc for s in p.da_giac.values() for v in s.vi_tri if v.ma.startswith("CO|")}, {180.0})

    @unittest.skipUnless(CO_LOI, "chưa dựng lõi của bộ lập kế hoạch")
    def test_luot_khac_giu_cach_cu(self):
        """Báo giá nhanh, xếp một sơ đồ, so 3 mục tiêu, thời gian quá ngắn: không đụng tới bộ lập kế hoạch."""
        self.assertTrue(ke_hoach_don.noi())
        with mock.patch.object(ke_hoach_don, "lap", side_effect=AssertionError("không được gọi")) as lap:
            chay(giay_moi_so_do=0.5)
            chay(ty_le={"S": 1, "M": 1}, giay_moi_so_do=10)
            web_app._xu_ly_pareto({"de": DE, "huong": "moi_bo", "giay_moi_muc_tieu": 1, "giay_moi_so_do": 10})
            with mock.patch.object(bao_gia._luong, "bao_gia", True, create=True):
                chay(giay_moi_so_do=0.3, so_lan_giac=30)
            lap.assert_not_called()

    def test_hong_thi_ve_cach_cu(self):
        """Bộ lập kế hoạch lỗi giữa chừng, bị tắt, hoặc máy chưa dựng lõi thì người dùng vẫn có kết quả."""
        with mock.patch.dict(os.environ, BO_KE_HOACH="cu"):
            self.assertFalse(ke_hoach_don.noi())
        with mock.patch.object(ke_hoach_don, "_bo_lap", side_effect=FileNotFoundError("thiếu")):
            self.assertFalse(ke_hoach_don.noi())
        with mock.patch.object(ke_hoach_don, "san_sang", return_value=True), mock.patch.object(ke_hoach_don, "lap", side_effect=RuntimeError("thử")) as lap, \
                mock.patch("traceback.print_exc"):
            self.assertTrue(ke_hoach_don.noi())
            self.assertTrue(chay()[1]["hop_le"])
            lap.assert_called_once()


if __name__ == "__main__":
    unittest.main()
