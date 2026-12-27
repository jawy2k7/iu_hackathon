"""Test trang báo giá nhanh bằng mô hình giả và rập giả, không cần GPU hay file đề: uv run python -m unittest tests.test_ban_le (trong giac_so_do/)."""
from __future__ import annotations

import base64
import contextlib
import csv
import doctest
import http.client
import json
import re
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from giac.rap_mau import tao_rap_mau
from tro_ly import bao_gia, cho_xuong, dien_ho, may_chu, thu_ra_lenh
from tro_ly.may_chu import MayChu
from ortools.sat.python import cp_model

from web import app as web_app

DON = {"rap": "dev3-105-pcs", "so_luong": {"M": 12}, "vai": "kate", "ghi_chu": "cần gấp"}
KHACH = {"ten": "Người thử", "lien_he": "0900 000 000", "dong_y": True, "don": DON}
DANG_CO = {"rap": "228", "so_luong": {"S": 20, "M": 40, "L": 40, "XL": 20}, "vai": "thun"}


def gia(*luot):
    """Mô hình giả: chuỗi là câu trả lời, bộ (tên, tham số) là gọi công cụ."""
    ds = iter(luot)

    def goi(tin, cong_cu):
        goi.tin = tin
        x = next(ds)
        return {"content": x} if isinstance(x, str) else {"content": "", "tool_calls": [{"id": "1", "function": {"name": x[0], "arguments": json.dumps(x[1])}}]}
    return goi


def rap_gia(co):
    """File đề nhỏ: hai thân cong và một dây cho mỗi cỡ."""
    def than(k):
        return [[0, 0], [600 + k, 0], [650 + k, 120], [600 + k, 300 + k], [80, 280 + k], [0, 150]]
    return {"W": 1500, "order": {c: 10 for c in co}, "pieces": [x for i, c in enumerate(co) for x in (
        {"id": "THAN", "size": c, "quantity": 2, "vertices": than(20 * i)}, {"id": "DAY", "size": c, "quantity": 1, "vertices": [[0, 0], [900, 0], [900, 40], [0, 40]]})]}


def doi(k):
    return {t["khoa"]: t["gia_tri"] for t in k["thay_doi"]}


class BanLe(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        with open(bao_gia.THU_MUC / "rap_co_san.csv", encoding="utf-8") as f:
            for d in csv.DictReader(f):
                (Path(t.name) / f"{d['ma']}.json").write_text(json.dumps(rap_gia(["M"] if d["loai"] == "tui" else ["S", "M", "L", "XL"])))
        for p in (mock.patch.object(web_app, "DE_CO_SAN_DIR", Path(t.name)), mock.patch.object(cho_xuong, "KHO", Path(t.name) / "kho" / "yc.json"), mock.patch.object(bao_gia, "KHO_GIA", Path(t.name) / "kho" / "gia.json"), mock.patch.dict(bao_gia._nho, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        cho_xuong.KHO.parent.mkdir()
        self.addCleanup(self._cho_xep_nen)  # chạy trước khi gỡ các chỗ thay thế ở trên

    def _cho_xep_nen(self):
        """Đợi các lượt xếp nền của test này xong, để không lấn sang test sau."""
        het = time.monotonic() + 30
        while cho_xuong._dang_xep and time.monotonic() < het:
            time.sleep(0.05)

    def test_doctest(self):
        for m in (bao_gia, dien_ho):
            self.assertEqual(doctest.testmod(m).failed, 0)

    def test_danh_muc(self):
        """Mỗi mẫu có ít nhất một loại vải hợp, hình vẽ nằm trong khung."""
        vai = bao_gia.loai_vai()
        ds = bao_gia.rap_co_san()
        self.assertGreaterEqual(len(ds), 9)
        for r in ds:
            self.assertTrue(any(r["loai"] in v["hop_voi"] for v in vai), r["ma"])
            self.assertTrue(set(r["mot_cai_mm2"]) == set(r["co"]) and 60 < r["che_pct"] < 95, r["ma"])
            for d in r["hinh"]["d"]:
                for diem in d[1:-1].split("L"):
                    x, y = map(int, diem.split())
                    self.assertTrue(0 <= x <= r["hinh"]["khung"][0] and 0 <= y <= r["hinh"]["khung"][1])

    def test_tinh_vai(self):
        """Đủ số cái ở mọi cỡ; giá và khổ lấy từ bảng giá của xưởng, số khách gửi kèm bị bỏ qua; vải khác khổ thì xếp lại."""
        k = bao_gia.tinh_vai(DON)
        self.assertEqual(sum(s["lop"] * s["bo"]["M"] for s in k["so_do"]), 12)
        self.assertAlmostEqual(sum(s["lop"] * s["dai_mm"] for s in k["so_do"]) / 1000, k["met"], 1)
        self.assertEqual(k["tien_vai"], round(k["met_mua"] * 45000))
        self.assertEqual(bao_gia.tinh_vai({**DON, "gia_vai": 1, "kho_vai_mm": 3000, "loi_pct": 0}), k)
        self.assertNotEqual(bao_gia.tinh_vai({**DON, "vai": "du"})["ma"], k["ma"])

    def test_bang_gia_xuong(self):
        """Xưởng sửa giá thì khách thấy giá mới, không phải xếp lại; sai một ô thì không đổi gì."""
        k = bao_gia.tinh_vai(DON)
        bao_gia.doi_gia_vai({"vai": {"kate": {"gia_vai": 50000, "kho_vai_mm": 1600}}})
        v = {x["ma"]: x for x in bao_gia.loai_vai()}
        self.assertEqual((v["kate"]["gia_vai"], v["kate"]["gia_mau"], v["du"]["gia_mau"]), (50000, False, True))
        m = bao_gia.tinh_vai(DON)
        self.assertEqual((m["ma"], m["tien_vai"]), (k["ma"], round(k["met_mua"] * 50000)))
        for sai in ({}, {"vai": {}}, {"vai": {"la": {"gia_vai": 50000, "kho_vai_mm": 1500}}}, {"vai": {"kate": {"gia_vai": None}}}, {"vai": {"kate": {"gia_vai": 60000, "kho_vai_mm": 1500}, "du": {"gia_vai": 5, "kho_vai_mm": 1500}}}):
            with self.assertRaises(bao_gia.LoiYeuCau, msg=str(sai)):
                bao_gia.doi_gia_vai(sai)
        self.assertEqual({x["ma"]: x["gia_vai"] for x in bao_gia.loai_vai()}["kate"], 50000)

    def test_vai_xuong_chon(self):
        """Xưởng tắt, thêm, xóa loại vải và đổi ảnh; khách chỉ thấy loại đang bật."""
        bao_gia.doi_gia_vai({"vai": {"du": {"ban": False}, "ni": {"ban": False}}})
        self.assertNotIn("du", [v["ma"] for v in bao_gia.loai_vai()])
        self.assertTrue(next(v for v in bao_gia.loai_vai(tat_ca=True) if v["ma"] == "du")["gia_mau"])  # tắt đi chứ chưa đặt giá
        with self.assertRaises(bao_gia.LoiYeuCau):
            bao_gia.chon_vai({"vai": "du"})
        anh = b"\xff\xd8\xff" + b"0" * 50
        ds = bao_gia.doi_gia_vai({"vai": {"moi1": {"ten": " Cotton  lụa ", "kieu": "kate", "mo_ta": "mềm", "gia_vai": 99000, "kho_vai_mm": 1450, "anh": base64.b64encode(anh).decode()}}})["vai"]
        v = ds[-1]
        self.assertEqual((v["ten"], v["gia_vai"], v["hop_voi"], v["rieng"], v["chat"]), ("Cotton lụa", 99000, ["ao", "tui"], True, ""))
        self.assertEqual(bao_gia.anh_vai(v["ma"]), anh)
        self.assertEqual(bao_gia.chon_vai({"vai": v["ma"]})["kho_vai_mm"], 1450)
        self.assertIsNone(bao_gia.anh_vai("../gia"))
        for sai in ({"moi2": {"ten": "", "kieu": "kate", "gia_vai": 9000, "kho_vai_mm": 1500}}, {"moi2": {"ten": "A", "kieu": v["ma"], "gia_vai": 9000, "kho_vai_mm": 1500}}, {"moi2": {"ten": "A", "kieu": "kate"}},
                    {"kate": None}, {"kate": {"anh": base64.b64encode(b"<svg/>").decode()}}, {"kate": {"ban": 1}}, {m["ma"]: {"ban": False} for m in ds}):
            with self.assertRaises(bao_gia.LoiYeuCau, msg=str(sai)):
                bao_gia.doi_gia_vai({"vai": sai})
        bao_gia.doi_gia_vai({"vai": {v["ma"]: None}})
        self.assertNotIn(v["ma"], [x["ma"] for x in bao_gia.loai_vai(tat_ca=True)])

    def test_don_mau(self):
        """Đơn mẫu để xưởng tập: báo giá rồi đóng vai khách; không áp dụng cho đơn thật, xóa không đụng đơn thật."""
        that = cho_xuong.gui({**KHACH, "don": DON})
        self.assertEqual((cho_xuong.don_mau()["them"], cho_xuong.don_mau()["them"]), (3, 0))
        ds = cho_xuong.danh_sach()
        mau = [y for y in ds if y["mau"]]
        self.assertEqual({(y["loai"], y["so_cai"]) for y in mau}, {("quan", 120), ("ao_khoac", 60), ("tui", 100)})
        bao = lambda ma: {"ma": ma, **cho_xuong.tra_loi({"ma": ma, "ten_xuong": "A", "gia_moi_cai": 90000, "so_ngay": 7})}
        self.assertEqual(cho_xuong.khach_mau({**bao(mau[0]["ma"]), "chon_ban": True})["trang_thai"], "duoc_chon")
        self.assertEqual(cho_xuong.khach_mau({**bao(mau[1]["ma"]), "chon_ban": False})["trang_thai"], "khong_chon")
        for sai in ({**bao(that["ma"]), "chon_ban": True}, {"ma": mau[2]["ma"], "khoa_xuong": "sai", "chon_ban": True}):
            with self.assertRaises(bao_gia.LoiYeuCau):
                cho_xuong.khach_mau(sai)
        cho_xuong.xoa_mau()
        self.assertEqual([y["ma"] for y in cho_xuong.danh_sach()], [that["ma"]])

    def test_nhap_don(self):
        """Xưởng nhập đơn giùm khách: chỉ xưởng đó thấy, báo giá, ghi khách trả lời, sửa, xóa; khách có link thì tự đồng ý được."""
        nhap = {"ten": " Chị  Lan ", "lien_he": "", "kenh": "Gọi điện", "don": {**DON, "so_ngay": 14}}
        for sai in ({**nhap, "ten": ""}, {**nhap, "kenh": "?"}, {**nhap, "don": {}}, {**nhap, "ma": "ABC"}):
            with self.assertRaises(bao_gia.LoiYeuCau, msg=str(sai)):
                cho_xuong.nhap_don(sai)
        k = cho_xuong.nhap_don(nhap)
        khoa = {"ma": k["ma"], "khoa_nhap": k["khoa_nhap"]}
        xem = lambda: cho_xuong.don_nhap({"don": [khoa]})["yeu_cau"]
        self.assertEqual(cho_xuong.danh_sach(), [])  # khách riêng của xưởng này, không lên danh sách chung
        self.assertEqual(cho_xuong.don_nhap({"don": [{**khoa, "khoa_nhap": "sai"}, {"ma": "ABC"}, {"ma": []}]}), {"yeu_cau": []})
        y = xem()[0]
        self.assertEqual((y["ten"], y["kenh"], y["don"]["so_ngay"], "khoa_nhap" in y, "de" in y), ("Chị Lan", "Gọi điện", 14, False, False))
        bao = {"ma": k["ma"], "ten_xuong": "A", "gia_moi_cai": 90000, "so_ngay": 7}
        quyet = lambda dong_y: cho_xuong.khach_quyet({**khoa, "dong_y": dong_y})
        for lam in (lambda: cho_xuong.tra_loi(bao), lambda: quyet(True), lambda: cho_xuong.khach_quyet({"ma": k["ma"], "khoa_nhap": k["khoa"], "dong_y": True}), lambda: cho_xuong.xoa({"ma": k["ma"], "khoa": k["khoa"]})):
            with self.assertRaises(bao_gia.LoiYeuCau):  # thiếu khóa, chưa báo giá, khách cầm khóa của khách
                lam()
        x = {"ma": k["ma"], **cho_xuong.tra_loi({**bao, **khoa})}
        quyet(False)
        self.assertEqual(cho_xuong.lien_he(x)["trang_thai"], "khong_chon")
        self.assertEqual(cho_xuong.tra_loi({**bao, **khoa, "gia_moi_cai": 80000})["khoa_xuong"], x["khoa_xuong"])  # báo lại thì thay giá cũ, chờ khách trả lời tiếp
        self.assertEqual(cho_xuong.lien_he(x)["trang_thai"], "cho")
        c = cho_xuong.chon({"ma": k["ma"], "khoa": k["khoa"], "stt": 0})  # khách mở link rồi tự bấm
        self.assertEqual((c["xuong_nhap"], c["da_chon"], len(c["tra_loi"]), c["tra_loi"][0]["gia_moi_cai"]), (True, True, 1, 80000))
        self.assertEqual((cho_xuong.lien_he(x)["trang_thai"], cho_xuong.lien_he(x)["ten"]), ("duoc_chon", "Chị Lan"))
        cho_xuong.nhap_don({**nhap, **khoa, "ten": "Chị Lan Q7"})  # chỉ sửa tên thì vẫn là khách đã đồng ý
        self.assertEqual((xem()[0]["ten"], cho_xuong.lien_he(x)["trang_thai"]), ("Chị Lan Q7", "duoc_chon"))
        cho_xuong.nhap_don({**nhap, **khoa, "don": {**DON, "so_luong": {"M": 33}}})  # đổi số cái thì phải hỏi khách lại
        self.assertEqual((xem()[0]["so_cai"], xem()[0]["so_tra_loi"], cho_xuong.lien_he(x)["trang_thai"]), (33, 1, "cho"))
        quyet(True)
        cho_xuong.bao_tien_do({**x, "tien_do": "Đang cắt"})
        for lam in (lambda: cho_xuong.nhap_don({**nhap, **khoa}), lambda: quyet(False)):
            with self.assertRaises(bao_gia.LoiYeuCau):
                lam()
        cho_xuong.xoa_nhap(khoa)
        self.assertEqual(xem(), [])

    def test_sua_don_luc_dang_xep(self):
        """Sửa số cái khi máy còn đang xếp bản cũ: số mét của bản cũ không được ghi vào đơn mới."""
        mo, goc = threading.Event(), bao_gia.xep

        def cham(de, mot_chieu):
            if de["order"] == {"M": 40}:
                mo.wait(20)
            return goc(de, mot_chieu)
        nhap = {"ten": "A", "kenh": "Tới xưởng", "don": {**DON, "so_luong": {"M": 40}}}
        with mock.patch.object(bao_gia, "xep", cham):
            k = cho_xuong.nhap_don(nhap)
            khoa = {"ma": k["ma"], "khoa_nhap": k["khoa_nhap"]}
            cho_xuong.nhap_don({**nhap, **khoa, "don": {**DON, "so_luong": {"M": 10}}})
            mo.set()
            for _ in range(200):
                y = cho_xuong.don_nhap({"don": [khoa]})["yeu_cau"][0]
                if y["met"] is not None:
                    break
                time.sleep(0.1)
            self.assertEqual((y["so_cai"], y["met"]), (10, bao_gia.tinh_vai({**DON, "so_luong": {"M": 10}})["met"]))

    def test_tinh_trung_chi_xep_mot_lan(self):
        """Nhiều người hỏi cùng một đơn cùng lúc thì chỉ xếp một lần; lượt đầu hỏng thì người sau được báo, không treo."""
        lan, goc = [], web_app._xu_ly_chay_ke_hoach
        don = {**DON, "so_luong": {"M": 17}}

        def cham(goi):
            lan.append(1)
            time.sleep(0.3)
            return goc(goi)
        with mock.patch.object(web_app, "_xu_ly_chay_ke_hoach", cham), ThreadPoolExecutor(6) as tho:
            kq = list(tho.map(lambda _: bao_gia.tinh_vai(don), range(6)))
        self.assertEqual((len(lan), len({k["met"] for k in kq})), (1, 1))
        with mock.patch.object(web_app, "_xu_ly_chay_ke_hoach", side_effect=bao_gia.LoiYeuCau("hỏng")), self.assertRaises(bao_gia.LoiYeuCau):
            bao_gia.tinh_vai({**don, "vai": "du"})
        self.assertEqual(bao_gia._dang, {})
        self.assertEqual(bao_gia.tinh_vai({**don, "vai": "du"})["so_cai"], 17)  # lần sau tính lại bình thường

    def test_giam_tai(self):
        """Báo giá thì bỏ phần ghép phương án, trang Chạy vẫn ghép đủ; bộ giải có trần luồng và vẫn ra kế hoạch đủ số cái."""
        ghep = mock.Mock(side_effect=lambda *a, **k: [1, 2])
        with mock.patch.object(cp_model.CpSolver, "__init__", cp_model.CpSolver.__init__), mock.patch.object(cp_model.CpSolver, "solve", cp_model.CpSolver.solve), \
                mock.patch.object(web_app, "chon_phuong_an", ghep, create=True):
            bao_gia.giam_tai(3)
            self.assertEqual(cp_model.CpSolver().parameters.num_workers, 3)
            k = bao_gia.tinh_vai({**DON, "rap": "232161", "so_luong": {"S": 7, "M": 12, "L": 9}})
            ghep.assert_not_called()
            self.assertEqual({c: sum(s["lop"] * s["bo"].get(c, 0) for s in k["so_do"]) for c in "SML"}, {"S": 7, "M": 12, "L": 9})
            self.assertEqual(len(web_app.chon_phuong_an(None, None, {}, None)), 2)
            ghep.assert_called_once()

    def test_o_nhap_sai(self):
        for sai in ({"so_luong": {}}, {"so_luong": {"M": -1}}, {"so_luong": {"M": 10**9}}, {"rap": "../../etc/passwd"}, {"rap": "khong-co"}, {"vai": None}, {"vai": "la"}):
            with self.assertRaises(bao_gia.LoiYeuCau, msg=str(sai)):
                bao_gia.tinh_vai({**DON, **sai})

    def test_tai_rap(self):
        with tempfile.TemporaryDirectory() as t:
            tep = Path(t) / "a.dxf"
            tao_rap_mau(str(tep), ["S", "M"])
            r = bao_gia.nhan_rap({"ten_file": "ao.dxf", "dxf_base64": base64.b64encode(tep.read_bytes()).decode()})
        self.assertEqual((r["ten"], r["co"]), ("ao", ["S", "M"]))
        self.assertGreater(bao_gia.tinh_vai({"rap": r["ma"], "so_luong": {"S": 2, "M": 2}, "vai": "kate"})["met"], 0)
        for sai in ({}, {"dxf_base64": "@@"}, {"dxf_base64": base64.b64encode(b"hong").decode()}, {"de": {"order": {"S": 1}}}, {"de": {"order": {"S": 1}, "pieces": [1]}}):
            with self.assertRaises(bao_gia.LoiYeuCau, msg=str(sai)):
                bao_gia.nhan_rap(sai)

    def test_dien_ho(self):
        """Phần mềm chia số, chỉ báo ô thật sự đổi, và mỗi ô có chữ cũ và mới."""
        k = dien_ho.de_nghi("60 cái quần ngắn chia đều, vải kaki, tính luôn", DANG_CO, goi=gia(("chon_rap", {"ma": "232161"}), ("chia_tong", {"tong": 61, "so_phan": {"S": 1, "M": 1, "L": 1, "XL": 1}}), ("chon_vai", {"ma": "kaki"}), ("xem_bao_gia", {}), "Đã xong, giá 99.000 đ"))
        self.assertEqual(doi(k), {"rap": "232161", "so_luong.S": 16, "so_luong.M": 15, "so_luong.L": 15, "so_luong.XL": 15, "vai": "kaki"})
        self.assertTrue(k["xem_gia"])
        self.assertEqual(k["tra_loi"], "")
        self.assertIn({"khoa": "vai", "nhan": "Loại vải", "cu": "Thun cotton", "moi": "Kaki cotton", "gia_tri": "kaki"}, k["thay_doi"])

    def test_dien_ho_dan_va_lua_chon(self):
        """Chuyện giá thành lời dặn cho xưởng chứ không đổi giá; lời dặn sau nối vào lời trước; mã lạ trong lựa chọn bị bỏ."""
        g = gia(("dan_xuong", {"noi_dung": "muốn khoảng 100.000 đ một cái."}), ("dan_xuong", {"noi_dung": "Muốn khoảng 100.000 đ một cái"}), ("dat_han_giao", {"so_ngay": 14}), "xong")
        k = dien_ho.de_nghi("100 ngàn một cái, 2 tuần, có thêu", {**DANG_CO, "ghi_chu": "thêu logo"}, goi=g)
        self.assertEqual({t["khoa"]: t["moi"] for t in k["thay_doi"]}, {"ghi_chu": "thêu logo. muốn khoảng 100.000 đ một cái", "so_ngay": "14 ngày"})
        self.assertFalse({"dat_vai", "dat_tien", "dat_xuong"} & {c["function"]["name"] for c in dien_ho.cong_cu(["M"], ["228"], ["kate"])})
        g = gia(("dua_lua_chon", {"loai": "vai", "ma": ["ni", "khong-co", "nhung", "ni"]}), "xong")
        k = dien_ho.de_nghi("vải nào ấm", DANG_CO, goi=g)
        self.assertEqual([x["ten"] for x in k["lua_chon"]], ["Nỉ", "Nhung tăm"])
        self.assertEqual((k["thay_doi"], k["tra_loi"]), ([], ""))
        g2 = gia(("dua_lua_chon", {"loai": "mau", "ma": ["54304", "IN51"]}), ("dan_xuong", {"noi_dung": "thêu tên lớp"}), "xong")
        k = dien_ho.de_nghi("may áo khoác, thêu tên lớp", DANG_CO, goi=g2)
        self.assertEqual((len(k["lua_chon"]), [t["khoa"] for t in k["thay_doi"]]), (2, ["ghi_chu"]))
        self.assertIn('"loại vải": "Thun cotton"', g.tin[0]["content"])

    def test_dien_ho_tinh_va_co_khac(self):
        """Cỡ không nhắc tới về 0 khi mô hình chọn vậy; số tính ra được dùng, số bịa phải viết lại."""
        k = dien_ho.de_nghi("may 40 cái size M", DANG_CO, goi=gia(("dat_so_luong", {"M": 40, "kieu": "chi_lay"}), "xong"))
        self.assertEqual({c: n for c, n in {**DANG_CO["so_luong"], **{x["khoa"][9:]: x["gia_tri"] for x in k["thay_doi"]}}.items() if n}, {"M": 40})
        k = dien_ho.de_nghi("đổi M thành 55", DANG_CO, goi=gia(("dat_so_luong", {"M": 55, "kieu": "dat_bang"}), "xong"))
        self.assertEqual([x["khoa"] for x in k["thay_doi"]], ["so_luong.M"])
        n = DANG_CO["so_luong"]
        for kieu, mong in (("them", n["S"] + 10), ("bot", max(0, n["S"] - 10))):
            self.assertEqual(doi(dien_ho.de_nghi("thêm bớt S", DANG_CO, goi=gia(("dat_so_luong", {"S": 10, "kieu": kieu}), "xong"))), {"so_luong.S": mong})
        von = {"tiền vải mỗi cái (đ)": 78933, "vải cần dùng (m)": 118.4}
        k = dien_ho.de_nghi("một năm hết mấy mét", DANG_CO, ket_qua=von, goi=gia(("tinh", {"phep_tinh": "118.4*12"}), "Khoảng 1.420,8 mét."))
        self.assertEqual(k["tra_loi"], "Khoảng 1.420,8 mét.")
        g = gia("Khoảng 57 ký.", "Mình chưa có thông tin đó.")
        self.assertEqual(dien_ho.de_nghi("size M mấy ký", DANG_CO, goi=g)["tra_loi"], "Mình chưa có thông tin đó.")
        dai = "Khổ vải là bề ngang của cây vải. Thường gặp 90 hoặc 115 cm."
        self.assertEqual(dien_ho.de_nghi("khổ vải là gì", DANG_CO, goi=gia(dai, dai))["tra_loi"], "Khổ vải là bề ngang của cây vải.")
        for x in ("__import__('os')", "2**99", "1/0", "a+1", "9e12*9"):
            self.assertRaises(ValueError, dien_ho.tinh, x)

    def test_hai_mau_trong_mot_cau(self):
        """Mẫu thứ hai được để lại thành câu riêng; câu có số người dùng không nói thì bỏ."""
        goi = lambda ten, **a: {"id": "1", "function": {"name": ten, "arguments": json.dumps(a)}}  # noqa: E731
        ds = [{"content": "", "tool_calls": [goi("dat_so_luong", XL=136, kieu="chi_lay"), goi("de_don_sau", cau=["Đổi sang quần dài, chỉ lấy 137 cái size S", "Thêm 99 cái túi"])]}, {"content": "xong"}]
        k = dien_ho.de_nghi("136 XL quần ngắn và 137 S quần dài", DANG_CO, goi=lambda *_: ds.pop(0))
        self.assertEqual(k["don_sau"], ["Đổi sang quần dài, chỉ lấy 137 cái size S"])
        self.assertEqual({t["khoa"]: t["gia_tri"] for t in k["thay_doi"]}["so_luong.XL"], 136)

    def test_cau_goi_y_deu_duoc_cham(self):
        """Mọi câu gợi ý bấm sẵn trên trang đều nằm trong bộ câu thử với mô hình thật."""
        js = (bao_gia.THU_MUC / "ban_le.js").read_text(encoding="utf-8")
        doan = js[js.index("function hienGoiY"):js.index("async function hoiAi")]
        self.assertEqual(set(re.findall(r"'([A-ZĐ][^']{12,})'", doan)), {c for c, _ in thu_ra_lenh.CAU_NUT})
        tin = re.search(r"const TIN_MAU = '([^']+)'", js)[1]  # tin nhắn mẫu ở trang xưởng nhập đơn, sau khi trang cắt số điện thoại
        self.assertIn(re.sub(r"0900 000 000", "", tin).strip(), [c for c, _ in thu_ra_lenh.CAU_DAN])

    def test_dien_ho_khong_khoe_suong(self):
        """Nói đã sửa mà chưa gọi công cụ: nhắc một lần để làm thật; vẫn không làm thì nói thật là chưa đổi."""
        g = gia("Mình đã tăng gấp đôi cỡ L lên 160 cái.", ("dat_so_luong", {"L": 160, "kieu": "dat_bang"}), "xong")
        k = dien_ho.de_nghi("nữa đi", DANG_CO, goi=g)
        self.assertEqual({t["khoa"]: t["gia_tri"] for t in k["thay_doi"]}, {"so_luong.L": 160})
        k = dien_ho.de_nghi("nữa đi", DANG_CO, goi=gia("Mình đã tăng cỡ L.", "Mình đã tăng cỡ L."))
        self.assertEqual((k["thay_doi"], k["tra_loi"][:20]), ([], "Mình chưa đổi ô nào "))
        k = dien_ho.de_nghi("nữa đi", DANG_CO, goi=gia("Đề nghị: Cỡ L: 160 cái", ("dat_so_luong", {"L": 160, "kieu": "dat_bang"}), "xong"))  # nhại lại lượt trước
        self.assertEqual({t["khoa"]: t["gia_tri"] for t in k["thay_doi"]}, {"so_luong.L": 160})

    def test_dien_ho_nhap_giup(self):
        """Xưởng dán tin nhắn: mô hình được dặn thêm; trang của khách thì không."""
        thay = []

        def g(tin, _cc):
            thay.append(tin[0]["content"])
            return {"content": "xong"}
        dien_ho.de_nghi("50 quần size M", {}, goi=g, nhap_giup=True)
        dien_ho.de_nghi("50 quần size M", {}, goi=g)
        self.assertEqual([dien_ho.HE_NHAP in x for x in thay], [True, False])

    def test_dien_ho_mau_it_co(self):
        k = dien_ho.de_nghi("đổi qua cái túi", DANG_CO, goi=gia(("chon_rap", {"ma": "dev3-105-pcs"}), "ok"))
        self.assertEqual(doi(k), {"rap": "dev3-105-pcs", "so_luong.S": 0, "so_luong.L": 0, "so_luong.XL": 0})

    def test_dien_ho_chan_sai(self):
        """Số ngoài khoảng, cỡ lạ, công cụ lạ đều không thành đề nghị; số tự nghĩ ra không tới người dùng."""
        g = gia(("dat_han_giao", {"so_ngay": 0}), ("dat_so_luong", {"XXL": 5}), ("xoa_het", {}), ("chia_tong", {"tong": 10, "so_phan": {}}), "Giá vải khoảng 123.456 đ", "Vẫn là 123.456 đ")
        k = dien_ho.de_nghi("sao cao vậy", DANG_CO, goi=g)
        self.assertEqual((k["thay_doi"], k["xem_gia"]), ([], False))
        self.assertNotIn("123.456", k["tra_loi"])
        self.assertEqual(sum("loi" in json.loads(t["content"]) for t in g.tin if t["role"] == "tool"), 4)
        k = dien_ho.de_nghi("y như bữa trước, 50 cái size M", DANG_CO, goi=gia(("hoi_lai", {"cau_hoi": "Bữa trước là mẫu nào ạ?"}), ("dat_so_luong", {"M": 50, "kieu": "dat_bang"}), "xong"))
        self.assertEqual((k["hoi"], [(t["khoa"], t["gia_tri"]) for t in k["thay_doi"]]), ("Bữa trước là mẫu nào ạ?", [("so_luong.M", 50)]))  # hỏi lại mà vẫn ghi phần đã rõ
        self.assertEqual(dien_ho.de_nghi("rẻ hơn", DANG_CO, goi=gia(("hoi_lai", {"cau_hoi": "Bạn muốn giá 77.000 đ hay sao?"})))["hoi"], "Bạn cho mình con số cụ thể hơn được không?")
        self.assertIn("chưa hiểu", dien_ho.de_nghi("abc", DANG_CO, goi=gia("Xong."))["tra_loi"])
        self.assertEqual(dien_ho.de_nghi("chào", {"rap": 5, "so_luong": "x", "ghi_chu": 7}, luot="z", goi=gia("Chào bạn"))["tra_loi"], "Chào bạn")

    def test_khach_va_xuong(self):
        """Liên hệ của khách chỉ mở cho đúng xưởng được chọn; khóa sai không xem hay xóa được."""
        y = cho_xuong.gui({**KHACH, "don": {**DON, "met": 1, "gia_vai": 1}})
        for _ in range(300):  # số mét được xếp ở luồng nền
            if (ds := cho_xuong.danh_sach())[0]["met"]:
                break
            time.sleep(0.1)
        self.assertGreater(ds[0]["met"], 1)  # số mét và giá do máy chủ tính, không lấy của trang
        self.assertEqual((ds[0]["gia_vai"], ds[0]["tien_vai"], ds[0]["ghi_chu"], ds[0]["ten_rap"]), (45000, round(ds[0]["met_mua"] * 45000), "cần gấp", "Túi có dây"))
        for lo in ("0900 000 000", "Người thử", y["khoa"]):
            self.assertNotIn(lo, json.dumps(ds, ensure_ascii=False))
        a, b = (cho_xuong.tra_loi({"ma": y["ma"], "ten_xuong": t, "gia_moi_cai": g, "so_ngay": 7}) for t, g in (("A", 60000), ("B", 55000)))
        self.assertEqual(cho_xuong.lien_he({"ma": y["ma"], **a})["trang_thai"], "cho")
        self.assertEqual(cho_xuong.tra_loi({"ma": y["ma"], **a, "ten_xuong": "A", "gia_moi_cai": 58000, "so_ngay": 6, "gom": ["giao_hang", "vai"]}), a)  # sửa giá, không thành báo giá thứ ba
        nhan = cho_xuong.cua_toi(y)
        self.assertEqual([t["ten_xuong"] for t in nhan["tra_loi"]], ["B", "A"])
        self.assertEqual((nhan["tra_loi"][1]["gia_moi_cai"], nhan["tra_loi"][1]["gom"]), (58000, ["vai", "giao_hang"]))
        self.assertNotIn(a["khoa_xuong"], json.dumps(nhan))
        cho_xuong.chon({**y, "stt": nhan["tra_loi"][0]["stt"]})
        self.assertEqual(cho_xuong.lien_he({"ma": y["ma"], **b})["lien_he"], "0900 000 000")
        self.assertEqual(set(cho_xuong.lien_he({"ma": y["ma"], **a})), {"trang_thai", "bao"})
        self.assertEqual(cho_xuong.bao_tien_do({"ma": y["ma"], **b, "tien_do": "Đang may"})["tien_do"], "Đang may")
        self.assertEqual(cho_xuong.cua_toi(y)["tien_do"], "Đang may")
        for viec, d in ((cho_xuong.cua_toi, {"ma": y["ma"], "khoa": "sai"}), (cho_xuong.xoa, {"ma": y["ma"]}), (cho_xuong.lien_he, {"ma": y["ma"], "khoa_xuong": "é"}),
                        (cho_xuong.tra_loi, {"ma": y["ma"], "ten_xuong": "C", "gia_moi_cai": 5000, "so_ngay": 1}), (cho_xuong.chon, {**y, "stt": 0}), (cho_xuong.bao_tien_do, {"ma": y["ma"], **a, "tien_do": "Đã giao"}), (cho_xuong.bao_tien_do, {"ma": y["ma"], **b, "tien_do": "x"}), (cho_xuong.gui, {**KHACH, "dong_y": "on"}), (cho_xuong.gui, {**KHACH, "lien_he": " "})):
            with self.assertRaises(bao_gia.LoiYeuCau):
                viec(d)
        cho_xuong.xoa(y)
        self.assertNotIn("0900", cho_xuong.KHO.read_text())

    def test_may_chu(self):
        s = MayChu(("127.0.0.1", 0))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)

        def hoi(duong, than=None):
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=60)
            c.request(*(("GET", duong) if than is None else ("POST", duong, json.dumps(than), {"Content-Type": "application/json"})))
            r = c.getresponse()
            ma, than = r.status, r.read().decode()
            c.close()
            return ma, than
        for d, co in (("/bao-gia", "ban_le.js"), ("/xuong", "xuong.js"), ("/tro-ly/ban_le.css", ".o-rap"), ("/tro-ly/ban_le_chung.js", "textContent")):
            ma, than = hoi(d)
            self.assertEqual(ma, 200)
            self.assertIn(co, than)
        with mock.patch("tro_ly.khung.dang_chay", return_value=False):
            self.assertFalse(json.loads(hoi("/api/ban-le/danh-muc")[1])["ai"])
        self.assertEqual(hoi("/api/ban-le/tinh-vai", {**DON, "vai": "la"})[0], 400)
        with mock.patch("tro_ly.dien_ho.de_nghi", side_effect=OSError("bí mật")):
            ma, than = hoi("/api/ban-le/dien-ho", {"cau": "chào", "cua_so": "x" * 24})
        self.assertEqual(ma, 502)
        self.assertNotIn("bí mật", than)
        y = json.loads(hoi("/api/ban-le/gui", KHACH)[1])
        self.assertEqual(json.loads(hoi(f"/api/xuong/de/{y['ma']}")[1])["order"], {"M": 12})
        self.assertEqual(hoi("/api/xuong/de/KHONG")[0], 404)

    def test_ma_xuong(self):
        """Khách không vào được phần của xưởng: chưa nhập đúng mã thì không xem đơn, không sửa giá."""
        s = MayChu(("127.0.0.1", 0), ma_xuong="abc123")
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)

        def hoi(duong, than=None, ve=""):
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=30)
            c.request("GET" if than is None else "POST", duong, None if than is None else json.dumps(than), {"Content-Type": "application/json", "Cookie": ve})
            r = c.getresponse()
            ma, ve_moi = r.status, r.headers.get("Set-Cookie", "")
            r.read()
            c.close()
            return ma, ve_moi
        gia_moi = {"vai": {"kate": {"gia_vai": 1000, "kho_vai_mm": 1600}}}
        for ve in ("", "xuong=" + "0" * 64):
            self.assertEqual([hoi(d, t, ve)[0] for d, t in (("/api/xuong/danh-sach", None), ("/api/xuong/de/ABC", None), ("/api/xuong/bang-gia", gia_moi), ("/api/xuong/tra-loi", {}))], [403] * 4)
            self.assertEqual([hoi(d, t, ve)[0] for d, t in (("/api/xuong/bang-gia", None), ("/api/xuong/don-mau", {}), ("/api/xuong/xoa-mau", {}), ("/api/xuong/khach-mau", {}))], [403] * 4)
            self.assertEqual([hoi(f"/api/xuong/{d}", {}, ve)[0] for d in ("nhap-don", "don-nhap", "khach-quyet", "xoa-nhap")], [403] * 4)
        self.assertEqual(hoi("/api/xuong/vao", {"ma": "sai"}), (403, ""))
        ma, ve = hoi("/api/xuong/vao", {"ma": " ABC123 "})
        self.assertEqual(ma, 200)
        self.assertIn("HttpOnly", ve)
        self.assertEqual((hoi("/api/xuong/danh-sach", ve=ve.split(";")[0])[0], hoi("/api/xuong/bang-gia", gia_moi, ve.split(";")[0])[0]), (200, 200))
        self.assertEqual([hoi(d)[0] for d in ("/api/ban-le/danh-muc", "/tro-ly/hinh_vai.js", "/api/ban-le/anh-vai/kate")], [200, 200, 404])
        self.assertEqual([hoi("/api/xuong/vao", {"ma": "sai"})[0] for _ in range(9)][-1], 429)

    def test_dong_nguoi_hoi(self):
        """Quá đông người hỏi AI thì báo bận ngay, không để chờ; hỏi xong thì trả chỗ."""
        s = MayChu(("127.0.0.1", 0))
        self.addCleanup(s.server_close)
        with contextlib.ExitStack() as cho:
            for _ in range(may_chu.AI_CUNG_LUC + may_chu.AI_CHO):
                cho.enter_context(s.xep_hang())
            with self.assertRaises(bao_gia.LoiYeuCau), s.xep_hang():
                pass
        self.assertEqual(s.dang_hoi, 0)


if __name__ == "__main__":
    unittest.main()
