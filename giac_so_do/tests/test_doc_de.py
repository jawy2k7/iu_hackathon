"""Kiểm thử đường nhập file đề chung kết: `giac/doc_de.py`, `POST /api/de` và `POST /api/plan` với khóa `de`.

Chạy (trong `giac_so_do/`):
    .venv/bin/python -m unittest tests.test_doc_de -v
"""
from __future__ import annotations

import copy
import http.client
import json
import tempfile
import threading
import unittest
from collections import Counter
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import quote

from giac.cau_hinh import NEST, NEST_NFP
from giac.doc_de import LoiDe, de_xuat_gioi_han, doc_de
from web.app import tao_server


def de_mau() -> dict[str, Any]:
    """Đơn nhỏ có mảnh lõm, một chi tiết quantity 2 và gốc tọa độ không ở (0, 0)."""
    def rap(co: str, k: int) -> list[dict[str, Any]]:
        return [
            {"id": "THAN", "size": co, "quantity": 1,
             "vertices": [[10, 5], [510 + k, 5], [510 + k, 305], [260, 205], [10, 305]]},
            {"id": "TAY-DX", "size": co, "quantity": 2, "vertices": [[0, 0], [200 + k, 0], [100, 150]]},
        ]
    return {"W": 900, "order": {"M": 7, "S": 12, "XL": 0}, "pieces": [*rap("S", 0), *rap("M", 20)]}


class TestDocDe(unittest.TestCase):
    def test_doc_dung_don_va_rap(self) -> None:
        de = doc_de(de_mau())
        self.assertEqual(list(de.don_hang.items()), [("S", 12), ("M", 7)])
        self.assertEqual(de.rap["S"][0].hinh, ((0, 0), (500, 0), (500, 300), (250, 200), (0, 300)))
        self.assertEqual(de.rap["S"][1].so_luong, 2)
        self.assertEqual(de.dien_tich_bo("S"), 125_000 + 2 * 15_000)
        self.assertEqual(de.thieu, {})

    def test_giu_thu_tu_dinh_thuan_chieu_kim_dong_ho(self) -> None:
        d = de_mau()
        d["pieces"][1]["vertices"].reverse()
        self.assertEqual(doc_de(d).rap["S"][1].hinh, ((100, 150), (200, 0), (0, 0)))

    def test_bao_bo_thieu_chi_tiet(self) -> None:
        d = de_mau()
        del d["pieces"][3]
        self.assertEqual(doc_de(d).thieu, {"M": ["TAY-DX"]})

    def test_file_sai_bao_loi_ro(self) -> None:
        def sua(ham) -> dict[str, Any]:
            d = copy.deepcopy(de_mau())
            ham(d)
            return d
        ca = {
            "đủ W, order và pieces": sua(lambda d: d.pop("W")),
            "Khổ vải W": sua(lambda d: d.update(W=0)),
            "Số lượng cỡ S": sua(lambda d: d["order"].update(S=1.5)),
            "không có rập cỡ này": sua(lambda d: d["order"].update(L=3)),
            "chưa có cỡ nào": sua(lambda d: d.update(order={"S": 0})),
            "bị lặp": sua(lambda d: d["pieces"].append(d["pieces"][0])),
            "quantity của THAN cỡ S": sua(lambda d: d["pieces"][0].update(quantity=0)),
            "không phải đa giác": sua(lambda d: d["pieces"][0].update(vertices=[[0, 0], [1, 1], [2, 2]])),
            "lớn hơn khổ vải": sua(lambda d: d.update(W=250)),
            "phải có đủ id": sua(lambda d: d["pieces"][0].pop("id")),
        }
        for loi, d in ca.items():
            with self.subTest(loi), self.assertRaisesRegex(LoiDe, loi):
                doc_de(d)

    def test_gioi_han_nhap_duoc_giu_nguyen(self) -> None:
        de = doc_de(de_mau())
        for nhap in ({"lop": 3}, {"bo": 2}, {"dai": 1200.0}, {"lop": 2, "bo": 3, "dai": 5000.0}):
            ra = de_xuat_gioi_han(de, **nhap)
            for ten, khoa in (("lop", "lop_toi_da"), ("bo", "ao_toi_da"), ("dai", "dai_toi_da")):
                if ten in nhap:
                    self.assertEqual(ra[khoa], nhap[ten])
                self.assertGreater(ra[khoa], 0)
        d = de_mau()
        d["order"] = {"S": 5000}
        self.assertEqual(de_xuat_gioi_han(doc_de(d), bo=2)["lop_toi_da"], 100)
        with self.assertRaisesRegex(LoiDe, "ngắn hơn chi tiết THAN cỡ M"):
            de_xuat_gioi_han(de, dai=300.0)


class TestApiDe(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = tao_server(port=0, quiet=True)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()

    def goi(self, duong: str, du_lieu: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        kn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=120)
        try:
            kn.request("POST", duong, json.dumps(du_lieu), {"Content-Type": "application/json"})
            r = kn.getresponse()
            return r.status, json.loads(r.read())
        finally:
            kn.close()

    def lay(self, duong: str) -> tuple[int, Any]:
        kn = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=30)
        try:
            kn.request("GET", duong)
            r = kn.getresponse()
            return r.status, json.loads(r.read())
        finally:
            kn.close()

    def test_de_co_san(self) -> None:
        with tempfile.TemporaryDirectory() as tam:
            goc = Path(tam)
            thu_muc = goc / "du_lieu_de"
            with mock.patch("web.app.DE_CO_SAN_DIR", thu_muc):
                self.assertEqual(self.lay("/api/de-co-san"), (200, {"ten": []}))  # chưa tải dataset
                thu_muc.mkdir()
                (goc / "ngoai.json").write_text("{}", encoding="utf-8")
                (thu_muc / "README.md").write_text("x", encoding="utf-8")
                for ten in ("1000.json", "99.json", "áo-1.json"):
                    (thu_muc / ten).write_text(json.dumps(de_mau()), encoding="utf-8")
                self.assertEqual(self.lay("/api/de-co-san"), (200, {"ten": ["99.json", "1000.json", "áo-1.json"]}))
                self.assertEqual(self.lay("/api/de-co-san/" + quote("áo-1.json")), (200, de_mau()))
                for sai in ("../ngoai.json", "..%2Fngoai.json", "README.md", ""):
                    with self.subTest(sai=sai):
                        self.assertEqual(self.lay("/api/de-co-san/" + sai)[0], 404)

    def test_tom_tat_va_de_xuat(self) -> None:
        ma, kq = self.goi("/api/de", {"de": de_mau(), "ao_toi_da": 4})
        self.assertEqual(ma, 200)
        self.assertEqual((kq["W"], kq["tong_san_pham"], kq["don_hang"]), (900, 19, {"S": 12, "M": 7}))
        self.assertEqual(kq["so_manh_mot_bo"], {"S": 3, "M": 3})
        self.assertEqual(kq["gioi_han"]["ao_toi_da"], {"gia_tri": 4, "de_xuat": False})
        self.assertTrue(kq["gioi_han"]["lop_toi_da"]["de_xuat"])

    def test_yeu_cau_sai_tra_400(self) -> None:
        for them, loi in (
            ({"huong": "xoay_90"}, "Chiều hướng giác"),
            ({"lop_toi_da": 0}, "Số lớp tối đa"),
            ({"lop_toi_da": 2.5}, "Số lớp tối đa"),
            ({"ao_toi_da": 51}, "không được quá 50"),
            ({"dai_toi_da": 100}, "ngắn hơn chi tiết"),
            ({"huong": "moi_bo", "goc_chi_tiet": {"THAN": [0]}}, "Tự do"),
            ({"huong": "tu_do", "goc_chi_tiet": {"THAN": [90]}}, "0° hoặc 180°"),
            ({"huong": "tu_do", "goc_chi_tiet": {"LA": [0]}}, "Không có chi tiết"),
        ):
            with self.subTest(them=them):
                ma, kq = self.goi("/api/de", {"de": de_mau(), **them})
                self.assertEqual(ma, 400)
                self.assertIn(loi, kq["loi"])

    @unittest.skipUnless(NEST.exists() and NEST_NFP.exists(), "chưa biên dịch lõi")
    def test_ban_ngan_thi_tu_bot_so_bo(self) -> None:
        """Sơ đồ đầu không vừa bàn: tự bớt số bộ, và báo đúng số bộ đã dùng."""
        from giac.vong_lap import KhongXepVua, toi_uu
        da_thu: list[int] = []

        def gia(rap, cfg, uu_tien, **kw):
            da_thu.append(cfg.ao_toi_da)
            if cfg.ao_toi_da > 3:
                raise KhongXepVua("dài quá")
            return toi_uu(rap, cfg, uu_tien, **kw)

        with mock.patch("web.app.toi_uu", gia):
            ma, kq = self.goi("/api/plan", {"de": de_mau(), "giay_moi_so_do": 0.5, "so_lan_giac": 6})
        self.assertEqual(ma, 200, kq)
        self.assertGreater(da_thu[0], 3)
        self.assertEqual(kq["de"]["gioi_han"]["ao_toi_da"], {"gia_tri": da_thu[-1], "de_xuat": True})
        # Ít bộ hơn thì phải nhiều lớp hơn, nếu không sức chứa thấp hơn đơn hàng
        self.assertGreaterEqual(kq["de"]["gioi_han"]["lop_toi_da"]["gia_tri"] * da_thu[-1], sum(de_mau()["order"].values()))

    @unittest.skipUnless(NEST.exists() and NEST_NFP.exists(), "chưa biên dịch lõi")
    def test_giac_dung_don_o_moi_che_do(self) -> None:
        for them in ({"huong": "mot_chieu"}, {"huong": "moi_bo", "lop_toi_da": 2, "ao_toi_da": 3, "dai_toi_da": 1500},
                     {"huong": "tu_do"}, {"huong": "tu_do", "goc_chi_tiet": {"THAN": [180]}}):
            with self.subTest(them=them):
                # kho_vai, don_hang, cat_du, bien_khe gửi kèm phải bị bỏ qua: luật lấy từ file đề
                ma, kq = self.goi("/api/plan", {
                    "de": de_mau(), "ten_file": "mau.json", "giay_moi_so_do": 0.5, "so_lan_giac": 6,
                    "kho_vai": 5000, "don_hang": {"S": 1}, "cat_du": 0.5, "bien_khe": 5, **them})
                self.assertEqual(ma, 200, kq)
                cat: Counter[str] = Counter()
                for sd in kq["so_do"]:
                    self.assertTrue(sd["hop_le"], sd["loi"])
                    self.assertEqual((sd["kho_vai"], sd["bien_khe"]), (900, 0.001))
                    for co, n in sd["ty_le"].items():
                        cat[co] += n * sd["lop"]
                    goc = {ct["goc"] for ct in sd["chi_tiet"]}
                    self.assertLessEqual(goc, {0.0} if them["huong"] == "mot_chieu" else {0.0, 180.0})
                    if "goc_chi_tiet" in them:
                        self.assertEqual({ct["goc"] for ct in sd["chi_tiet"] if ct["ten"] == "THAN"}, {180.0})
                    if "lop_toi_da" in them:
                        self.assertLessEqual(sd["lop"], 2 * sd["ban"])
                        self.assertLessEqual(sum(sd["ty_le"].values()), 3)
                        self.assertLessEqual(sd["dai_mm"], 1500)
                self.assertEqual(dict(cat), {"S": 12, "M": 7})
                self.assertEqual(kq["ten_rap"], "mau.json")


if __name__ == "__main__":
    unittest.main()
