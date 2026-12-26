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
from giac.doc_de import LoiDe, de_xuat_gioi_han, doc_de, ket_qua_nop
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

    def test_canh_bao_diem_dang_ngo_trong_file(self) -> None:
        o = [[0, 0], [60, 0], [60, 80], [0, 80]]
        rap = lambda ten, co, n=1, dinh=o: {"id": ten, "size": co, "quantity": n, "vertices": dinh}  # noqa: E731
        # Chỉ đặt cỡ S; cỡ M đặt 0 vẫn dùng để đối chiếu nên phải thấy S thiếu TAY
        de = doc_de({"W": 1500, "order": {"S": 5, "M": 0}, "pieces": [
            rap("THAN", "S", 2), rap("THAN", "M"), rap("TAY", "M"), rap("CO", "S", 1, [[0, 0], [60, 80], [60, 0], [0, 60]]),
            rap("CO", "M")]})
        self.assertEqual(de.thieu, {"S": ["TAY"]})
        self.assertEqual(de.canh_bao, ("Chi tiết THAN có số lượng khác nhau giữa các cỡ: S 2, M 1",
                                       "Chi tiết CO cỡ S có đường biên tự cắt"))
        self.assertEqual(doc_de(de_mau()).canh_bao, ())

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
            "Cỡ S bị lặp trong order": sua(lambda d: d["order"].update({" S ": 3})),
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

    @unittest.skipUnless(NEST_NFP.exists(), "chưa biên dịch lõi")
    def test_ban_vua_khit_mot_bo_van_ra_ke_hoach(self) -> None:
        """Bàn chỉ xếp được một bộ, dù người dùng nhập nhiều bộ hơn hay bộ chiếm gần kín bàn."""
        o = lambda a, b: [[0, 0], [a, 0], [a, b], [0, b]]  # noqa: E731
        rap = lambda co, a, b, n=1: {"id": "THAN", "size": co, "quantity": n, "vertices": o(a, b)}  # noqa: E731
        ca = [({"S": 100}, [rap("S", 1000, 1000)], {"lop_toi_da": 1, "ao_toi_da": 50, "dai_toi_da": 1500}),
              ({"S": 20, "M": 7}, [rap("S", 1000, 1400), rap("M", 990, 1490)], {"dai_toi_da": 1100})]
        for dat, pieces, gioi_han in ca:
            goi = {"de": {"W": 1500, "order": dat, "pieces": pieces}, "ten_file": "x.json", "huong": "moi_bo",
                   "giay_moi_so_do": 0.3, "so_lan_giac": 4, **gioi_han}
            with self.subTest(dat=dat):
                ma, kq = self.goi("/api/plan", goi)
                self.assertEqual(ma, 200, kq)
                self.assertTrue(kq["erp"]["hop_le"], kq["erp"]["loi"])
                cat = {co: sum(sd["ty_le"][co] * sd["lop"] for sd in kq["so_do"]) for co in dat}
                self.assertEqual(cat, dat)
                ma, kq = self.goi("/api/pareto", goi)
                self.assertEqual((ma, [p["hop_le"] for p in kq["phuong_an"]]), (200, [True] * 3))

        goi["de"]["pieces"][1]["quantity"] = 2  # cỡ M không thể vừa: phải nói rõ cỡ nào
        for duong in ("/api/plan", "/api/pareto"):
            ma, kq = self.goi(duong, goi)
            self.assertEqual(ma, 400, kq)
            self.assertIn("Một bộ cỡ M không xếp vừa bàn cắt 1100 mm", kq["loi"])

    def test_het_luot_giac_van_ra_ke_hoach(self) -> None:
        """Hết lượt mà các sơ đồ đã giác không ghép đúng đơn, hoặc bộ chọn hết giờ: thêm sơ đồ một bộ cho từng cỡ."""
        for gia in ({"return_value": (None, {}, False)}, {"side_effect": TimeoutError("hết giờ")}):
            with self.subTest(gia=gia), mock.patch("web.app.toi_uu", **gia):
                ma, kq = self.goi("/api/plan", {"de": de_mau(), "ten_file": "x.json", "huong": "tu_do", "giay_moi_so_do": 0.3})
                self.assertEqual(ma, 200, kq)
                self.assertTrue(kq["erp"]["hop_le"], kq["erp"]["loi"])
                cat = {co: sum(sd["ty_le"][co] * sd["lop"] for sd in kq["so_do"]) for co in "SM"}
                self.assertEqual(cat, {"S": 12, "M": 7})

    def test_xuat_file_ket_qua(self) -> None:
        de = de_mau()
        hinh = {(p["size"], p["id"]): p for p in de["pieces"]}
        for huong in ("mot_chieu", "moi_bo", "tu_do"):
            with self.subTest(huong=huong):
                ma, kq = self.goi("/api/plan", {"de": de, "ten_file": "mau 1.json", "huong": huong, "lop_toi_da": 3,
                                                "giay_moi_so_do": 0.5, "so_lan_giac": 6})
                self.assertEqual(ma, 200, kq)
                goi = {"session_id": kq["session_id"], "vi_tri": [
                    [{k: c[k] for k in ("ma", "goc", "tx", "ty")} for c in sd["chi_tiet"]] for sd in kq["so_do"]]}
                ma, nop = self.goi("/api/export-de", goi)
                self.assertEqual(ma, 200, nop)
                lop = {m["marker_id"]: m["spreads"] for m in nop["markers"]}
                self.assertLessEqual(max(map(max, lop.values())), 3)
                bo: dict[tuple[int, int], list[dict[str, Any]]] = {}
                for p in nop["placements"]:
                    bo.setdefault((p["marker_id"], p["set_id"]), []).append(p)
                cat: Counter[str] = Counter()
                for (ma_sd, _), ds in bo.items():
                    co = ds[0]["size"]
                    self.assertEqual(Counter((p["size"], p["piece_id"]) for p in ds), {(co, "THAN"): 1, (co, "TAY-DX"): 2})
                    cat[co] += sum(lop[ma_sd])
                    chieu = set()
                    for p in ds:  # cạnh đầu của chi tiết cho biết góc: cùng dấu là 0°, ngược dấu là 180°
                        a, b = p["vertices"][:2]
                        c, d = hinh[co, p["piece_id"]]["vertices"][:2]
                        self.assertAlmostEqual(abs(b[0] - a[0]), d[0] - c[0], places=5)
                        chieu.add(b[0] > a[0])
                    if huong != "tu_do":
                        self.assertEqual(len(chieu), 1)
                    if huong == "mot_chieu":
                        self.assertEqual(chieu, {True})
                self.assertEqual(dict(cat), {"S": 12, "M": 7})
                ma, bc = self.goi("/api/export-report", {"session_id": kq["session_id"]})
                self.assertEqual(ma, 200, bc)
                for chu in ("Bảng chỉ tiêu", "Lượng vải thừa", "Định mức (m/sản phẩm)", "Thời gian xử lý", "Lớp từng bàn"):
                    self.assertIn(chu, bc["html"])
                self.assertNotIn("Tổng chi phí", bc["html"])  # đề không cho giá

                goi["vi_tri"][0][1] = {**goi["vi_tri"][0][0], "ma": goi["vi_tri"][0][1]["ma"]}  # đè lên chi tiết đầu
                ma, loi = self.goi("/api/export-de", goi)
                self.assertEqual(ma, 422, loi)
                goi["vi_tri"][0].pop()
                self.assertEqual(self.goi("/api/export-de", goi)[0], 400)
        self.assertEqual(self.goi("/api/export-de", {"session_id": "khong-co"})[0], 404)

    def test_bo_lech_chieu_thi_khong_xuat(self) -> None:
        rap = doc_de(de_mau()).rap
        ct = [("S", c.ten, 0.0, c.hinh) for c in rap["S"] for _ in range(c.so_luong)]
        ket_qua_nop(rap, "moi_bo", [(1, 1, ct)])
        ct[0] = ("S", "THAN", 180.0, ct[0][3])
        ket_qua_nop(rap, "tu_do", [(1, 1, ct)])
        with self.assertRaisesRegex(LoiDe, "khác chiều"):
            ket_qua_nop(rap, "moi_bo", [(1, 1, ct)])

    @unittest.skipUnless(NEST_NFP.exists(), "chưa biên dịch lõi")
    def test_giac_mot_so_do_theo_ty_le(self) -> None:
        nen = {"de": de_mau(), "huong": "moi_bo", "giay_moi_so_do": 0.5, "so_lan_giac": 6}
        ma, kq = self.goi("/api/plan", {**nen, "ty_le": {"S": 2, "M": 1}})
        self.assertEqual(ma, 200, kq)
        self.assertEqual([(sd["ty_le"], sd["lop"], sd["ban"], sd["hop_le"]) for sd in kq["so_do"]], [({"S": 2, "M": 1}, 1, 1, True)])
        self.assertEqual(kq["de"]["ty_le"], {"S": 2, "M": 1})
        ma, loi = self.goi("/api/export-de", {"session_id": kq["session_id"], "vi_tri": []})
        self.assertEqual(ma, 400, loi)
        self.assertEqual(self.goi("/api/plan", {**nen, "ty_le": {"S": 0, "M": 2}})[1]["so_do"][0]["ty_le"], {"M": 2})
        for sai, chu in (({"S": 0}, "Tổng số bộ"), ({"S": 51}, "Tổng số bộ"), ({"XXL": 1}, "XXL"), ({"S": 1.5}, "số nguyên")):
            with self.subTest(sai=sai):
                ma, loi = self.goi("/api/plan", {**nen, "ty_le": sai})
                self.assertEqual(ma, 400)
                self.assertIn(chu, loi["loi"])
        # Hai chi tiết không đứng chồng được nên bộ chiếm có 53% diện tích: bàn tự đề xuất vẫn phải đủ dài
        rong = {"W": 1500, "order": {"S": 5}, "pieces": [
            {"id": "A", "size": "S", "quantity": 6, "vertices": [[0, 0], [1000, 0], [1000, 800], [0, 800]]}]}
        for them in ({"ty_le": {"S": 1}}, {"ao_toi_da": 1}):
            ma, kq = self.goi("/api/plan", {**nen, "de": rong, **them})
            self.assertEqual((ma, kq.get("loi")), (200, None))
            self.assertTrue(kq["so_do"][0]["hop_le"])
            self.assertGreaterEqual(kq["de"]["gioi_han"]["dai_toi_da"]["gia_tri"], 6000)
        ma, loi = self.goi("/api/plan", {**nen, "ty_le": {"S": 12}, "dai_toi_da": 600})
        self.assertEqual(ma, 400)
        self.assertIn("bớt số bộ", loi["loi"])

    @unittest.skipUnless(NEST.exists() and NEST_NFP.exists(), "chưa biên dịch lõi")
    def test_khe_giua_cac_chi_tiet(self) -> None:
        nen = {"de": de_mau(), "giay_moi_so_do": 0.5, "so_lan_giac": 6}
        # Khe dưới 1 mm, góc riêng (lõi giác cũ) và một sơ đồ theo tỷ lệ đi qua các nhánh khác nhau của bộ giác
        for them in ({"khe": 3}, {"khe": 0.4}, {"khe": 20, "ty_le": {"S": 2, "M": 1}},
                     {"khe": 0.4, "huong": "tu_do", "goc_chi_tiet": {"THAN": [180]}},
                     {"khe": 5, "huong": "tu_do", "goc_chi_tiet": {"THAN": [180]}}):
            with self.subTest(them=them):
                ma, kq = self.goi("/api/plan", {**nen, **them})
                self.assertEqual(ma, 200, kq)
                for sd in kq["so_do"]:
                    self.assertTrue(sd["hop_le"], sd["loi"])
                    self.assertEqual(sd["bien_khe"], them["khe"])
                    self.assertGreaterEqual(sd["min_gap_mm"], them["khe"] - 1e-6)
                self.assertEqual(kq["de"]["bien_khe"], them["khe"])
        # 20 chi tiết hẹp, cao quá nửa khổ nên chỉ xếp nối đuôi được: bàn tự đề xuất phải nới đủ cho cả các khe
        hep = {"W": 1500, "order": {"S": 5}, "pieces": [
            {"id": "A", "size": "S", "quantity": 20, "vertices": [[0, 0], [15, 0], [15, 800], [0, 800]]}]}
        ma, kq = self.goi("/api/plan", {**nen, "de": hep, "khe": 20, "ty_le": {"S": 1}})
        self.assertEqual((ma, kq.get("loi")), (200, None))
        self.assertGreaterEqual(kq["so_do"][0]["dai_mm"], 20 * 15 + 19 * 20)
        # Khe rộng thì cùng một bàn đề xuất ít bộ hơn; khe 0 giữ đúng đề xuất cũ
        bo = [self.goi("/api/de", {"de": de_mau(), "khe": k, "dai_toi_da": 2000})[1]["gioi_han"]["ao_toi_da"]["gia_tri"] for k in (None, 0, 20)]
        self.assertEqual(bo[0], bo[1])
        self.assertLess(bo[2], bo[1])
        for trong in (None, "", 0):
            self.assertEqual(self.goi("/api/plan", {**nen, "khe": trong, "ty_le": {"S": 1}})[1]["so_do"][0]["bien_khe"], 0.001)
        for sai in (-1, 20.5, "2", True, [1]):
            with self.subTest(sai=sai):
                ma, loi = self.goi("/api/plan", {**nen, "khe": sai})
                self.assertEqual(ma, 400)
                self.assertIn("Khe giữa các chi tiết", loi["loi"])

    @unittest.skipUnless(NEST.exists() and NEST_NFP.exists(), "chưa biên dịch lõi")
    def test_cac_phuong_an(self) -> None:
        """Ít nhất 3 phương án khác nhau, phương án nào cũng cắt đúng đơn; phương án đầu có hiệu suất cao nhất và đang dùng."""
        nen = {"de": de_mau(), "giay_moi_so_do": 0.5, "so_lan_giac": 6}
        ma, kq = self.goi("/api/plan", nen)
        self.assertEqual(ma, 200, kq)
        pa = kq["phuong_an"]
        self.assertGreaterEqual(len(pa), 3)
        self.assertAlmostEqual(pa[0]["hieu_suat_pct"], max(p["hieu_suat_pct"] for p in pa), delta=0.05)
        self.assertEqual(pa[0]["so_so_do"], len(kq["so_do"]))
        da_thay = set()
        for i, p in enumerate(pa):
            with self.subTest(phuong_an=i):
                ma, mo = self.goi("/api/phuong-an", {"session_id": kq["session_id"], "so": i})
                self.assertEqual(ma, 200, mo)
                self.assertNotEqual(mo["session_id"], kq["session_id"])  # phiên riêng: chỉnh tay phương án này không đụng phương án kia
                self.assertTrue(mo["erp"]["hop_le"], mo["erp"]["loi"])
                cat = Counter()
                for sd in mo["so_do"]:
                    cat.update({co: n * sd["lop"] for co, n in sd["ty_le"].items()})
                self.assertEqual(+cat, Counter(nen["de"]["order"]))
                self.assertEqual((len(mo["so_do"]), mo["erp"]["so_ban"]), (p["so_so_do"], p["so_ban"]))
                self.assertAlmostEqual(mo["erp"]["tong_vai_m"], p["tong_vai_m"], places=2)
                vai = [sd["dai_mm"] * sd["lop"] for sd in mo["so_do"]]
                self.assertEqual(vai, sorted(vai, reverse=True))
                da_thay.add(frozenset(tuple(sorted(sd["ty_le"].items())) for sd in mo["so_do"]))
        self.assertEqual(len(da_thay), len(pa))
        for sai in (-1, len(pa), True, None, "0"):
            self.assertEqual(self.goi("/api/phuong-an", {"session_id": kq["session_id"], "so": sai})[0], 404)
        self.assertEqual(self.goi("/api/phuong-an", {"session_id": "khong_co", "so": 0})[0], 404)
        self.assertEqual(self.goi("/api/plan", {**nen, "ty_le": {"S": 1}})[1]["phuong_an"], [])

    def test_so_lieu_qua_lon_thi_bao_ngay(self) -> None:
        o = [[0, 0], [60, 0], [60, 80], [0, 80]]
        de = lambda n_co, lap=1: {"W": 1500, "order": {f"C{i}": 5 for i in range(n_co)}, "pieces": [  # noqa: E731
            {"id": f"R{k}", "size": f"C{i}", "quantity": 1, "vertices": o} for i in range(n_co) for k in range(lap)]}
        self.assertEqual(self.goi("/api/de", {"de": de(13)})[0], 200)
        for yeu_cau, chu in (({"de": de(31)}, "31 cỡ"), ({"de": de(1, 5001)}, "5001 mục"),
                             ({"de": {**de(1), "order": {"C0": 5_000_000}}, "lop_toi_da": 1, "ao_toi_da": 1}, "bàn trải")):
            ma, loi = self.goi("/api/de", yeu_cau)
            self.assertEqual(ma, 400)
            self.assertIn(chu, loi["loi"])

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
