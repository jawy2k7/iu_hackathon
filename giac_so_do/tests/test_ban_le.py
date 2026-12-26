"""Test trang báo giá nhanh bằng mô hình giả và rập giả, không cần GPU hay file đề: uv run python -m unittest tests.test_ban_le (trong giac_so_do/)."""
from __future__ import annotations

import base64
import csv
import doctest
import http.client
import json
import re
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from giac.rap_mau import tao_rap_mau
from tro_ly import bao_gia, cho_xuong, dien_ho, thu_ra_lenh
from tro_ly.may_chu import MayChu
from web import app as web_app

DON = {"rap": "dev3-105-pcs", "so_luong": {"M": 12}, "kho_vai_mm": 1500, "gia_vai": 80000, "ten_rap": "Túi", "ten_vai": "Kate"}
KHACH = {"ten": "Người thử", "lien_he": "0900 000 000", "ghi_chu": "cần gấp", "dong_y": True, "don": DON}
DANG_CO = {"rap": "228", "so_luong": {"S": 20, "M": 40, "L": 40, "XL": 20}, "kho_vai_mm": 1500, "loi_pct": 30}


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
        for p in (mock.patch.object(web_app, "DE_CO_SAN_DIR", Path(t.name)), mock.patch.object(cho_xuong, "KHO", Path(t.name) / "kho" / "yc.json"), mock.patch.dict(bao_gia._nho, clear=True)):
            p.start()
            self.addCleanup(p.stop)
        cho_xuong.KHO.parent.mkdir()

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
            for d in r["hinh"]["d"]:
                for diem in d[1:-1].split("L"):
                    x, y = map(int, diem.split())
                    self.assertTrue(0 <= x <= r["hinh"]["khung"][0] and 0 <= y <= r["hinh"]["khung"][1])

    def test_tinh_vai(self):
        """Đủ số cái ở mọi cỡ, không xếp lại khi chỉ đổi giá, vải khác khổ thì xếp lại."""
        k = bao_gia.tinh_vai(DON)
        for don, dung in ((DON, {"M": 12}), ({**DON, "so_luong": {"M": 40}, "so_lop": 3, "dai_ban_mm": 2000}, {"M": 40})):  # đơn sau phải trải nhiều lần
            x = bao_gia.tinh_vai(don)
            self.assertEqual({c: sum(s["lop"] * s["bo"].get(c, 0) for s in x["so_do"]) for c in dung}, dung)
            self.assertAlmostEqual(sum(s["lop"] * s["dai_mm"] for s in x["so_do"]) / 1000, x["met"], 1)
        self.assertGreater(max(s["ban"] for s in x["so_do"]), 1)
        self.assertIs(bao_gia.tinh_vai({**DON, "gia_vai": 1}), k)
        self.assertNotEqual(bao_gia.tinh_vai({**DON, "kho_vai_mm": 1600})["ma"], k["ma"])

    def test_o_nhap_sai(self):
        for sai in ({"so_luong": {}}, {"so_luong": {"M": -1}}, {"so_luong": {"M": 10**9}}, {"rap": "../../etc/passwd"}, {"rap": "khong-co"}, {"kho_vai_mm": 15}, {"kho_vai_mm": float("nan")}):
            with self.assertRaises(bao_gia.LoiYeuCau, msg=str(sai)):
                bao_gia.tinh_vai({**DON, **sai})
        for sai in ({"gia_vai": None}, {"gia_vai": 85}, {"loi_pct": -5}, {"met": True}, {"so_cai": 0}):
            with self.assertRaises(bao_gia.LoiYeuCau, msg=str(sai)):
                bao_gia.tinh_tien({"met": 40, "so_cai": 100, "gia_vai": 80000, **sai})

    def test_tai_rap(self):
        with tempfile.TemporaryDirectory() as t:
            tep = Path(t) / "a.dxf"
            tao_rap_mau(str(tep), ["S", "M"])
            r = bao_gia.nhan_rap({"ten_file": "ao.dxf", "dxf_base64": base64.b64encode(tep.read_bytes()).decode()})
        self.assertEqual((r["ten"], r["co"]), ("ao", ["S", "M"]))
        self.assertGreater(bao_gia.tinh_vai({"rap": r["ma"], "so_luong": {"S": 2, "M": 2}, "kho_vai_mm": 1600})["met"], 0)
        for sai in ({}, {"dxf_base64": "@@"}, {"dxf_base64": base64.b64encode(b"hong").decode()}, {"de": {"order": {"S": 1}}}, {"de": {"order": {"S": 1}, "pieces": [1]}}):
            with self.assertRaises(bao_gia.LoiYeuCau, msg=str(sai)):
                bao_gia.nhan_rap(sai)

    def test_dien_ho(self):
        """Phần mềm chia số, chỉ báo ô thật sự đổi, và mỗi ô có chữ cũ và mới."""
        k = dien_ho.de_nghi("60 cái quần ngắn chia đều, vải kaki, tính luôn", DANG_CO, goi=gia(("chon_rap", {"ma": "232161"}), ("chia_tong", {"tong": 61, "so_phan": {"S": 1, "M": 1, "L": 1, "XL": 1}}), ("chon_vai", {"ma": "kaki"}), ("xem_bao_gia", {}), "Đã xong, giá 99.000 đ"))
        self.assertEqual(doi(k), {"rap": "232161", "so_luong.S": 16, "so_luong.M": 15, "so_luong.L": 15, "so_luong.XL": 15, "vai": "kaki", "gia_vai": 75000})
        self.assertTrue(k["xem_gia"])
        self.assertEqual(k["tra_loi"], "")
        self.assertIn({"khoa": "gia_vai", "nhan": "Giá vải", "cu": "chưa có", "moi": "75.000 đ/m", "gia_tri": 75000}, k["thay_doi"])

    def test_dien_ho_don_vi_va_lua_chon(self):
        """Mô hình nói bằng cm, mét, ngày; mã lạ trong lựa chọn bị bỏ."""
        k = dien_ho.de_nghi("khổ 1m55, bàn 4m5, 2 tuần", DANG_CO, goi=gia(("dat_vai", {"kho_vai_cm": 155}), ("dat_xuong", {"dai_ban_m": 4.5}), ("dat_han_giao", {"so_ngay": 14}), "xong"))
        self.assertEqual({t["khoa"]: t["moi"] for t in k["thay_doi"]}, {"kho_vai_mm": "155 cm", "dai_ban_mm": "4,5 m", "so_ngay": "14 ngày"})
        g = gia(("dua_lua_chon", {"loai": "vai", "ma": ["ni", "khong-co", "nhung", "ni"]}), "xong")
        k = dien_ho.de_nghi("vải nào ấm", DANG_CO, goi=g)
        self.assertEqual([x["ten"] for x in k["lua_chon"]], ["Nỉ", "Nhung tăm"])
        self.assertEqual((k["thay_doi"], k["tra_loi"]), ([], ""))
        g2 = gia(("dua_lua_chon", {"loai": "mau", "ma": ["54304", "IN51"]}), ("dat_tien", {"tien_cong": 45000}), "xong")
        k = dien_ho.de_nghi("may áo khoác, thợ lấy 45 ngàn", DANG_CO, goi=g2)
        self.assertEqual((len(k["lua_chon"]), [t["khoa"] for t in k["thay_doi"]]), (2, ["tien_cong"]))
        self.assertIn('"khổ vải": "150 cm"', g.tin[0]["content"])

    def test_dien_ho_tinh_va_co_khac(self):
        """Cỡ không nhắc tới về 0 khi mô hình chọn vậy; lời theo đồng cộng vào vốn; số tính ra được dùng, số bịa phải viết lại."""
        k = dien_ho.de_nghi("may 40 cái size M", DANG_CO, goi=gia(("dat_so_luong", {"M": 40, "kieu": "chi_lay"}), "xong"))
        self.assertEqual({c: n for c, n in {**DANG_CO["so_luong"], **{x["khoa"][9:]: x["gia_tri"] for x in k["thay_doi"]}}.items() if n}, {"M": 40})
        k = dien_ho.de_nghi("đổi M thành 55", DANG_CO, goi=gia(("dat_so_luong", {"M": 55, "kieu": "dat_bang"}), "xong"))
        self.assertEqual([x["khoa"] for x in k["thay_doi"]], ["so_luong.M"])
        n = DANG_CO["so_luong"]
        for kieu, mong in (("them", n["S"] + 10), ("bot", max(0, n["S"] - 10))):
            self.assertEqual(doi(dien_ho.de_nghi("thêm bớt S", DANG_CO, goi=gia(("dat_so_luong", {"S": 10, "kieu": kieu}), "xong"))), {"so_luong.S": mong})
        von = {"vốn mỗi cái (đ)": 78933, "vải cần mua (m)": 118.4}
        k = dien_ho.de_nghi("lời 20 ngàn mỗi cái", DANG_CO, ket_qua=von, goi=gia(("dat_tien", {"loi_dong": 20000}), "xong"))
        self.assertEqual({x["khoa"]: x["gia_tri"] for x in k["thay_doi"]}, {"gia_ban": 99000})
        self.assertEqual(dien_ho.de_nghi("lời 20 ngàn mỗi cái", DANG_CO, goi=gia(("dat_tien", {"loi_dong": 20000}), "Bạn bấm Tính báo giá trước nhé."))["thay_doi"], [])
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

    def test_dien_ho_gia_ban(self):
        """Đổi sang phần trăm lời thì bỏ giá bán đã định, để số mới có tác dụng."""
        self.assertEqual(doi(dien_ho.de_nghi("bán 150k", DANG_CO, goi=gia(("dat_tien", {"gia_ban": 150000}), "ok"))), {"gia_ban": 150000})
        self.assertEqual(doi(dien_ho.de_nghi("lời 40%", {**DANG_CO, "gia_ban": 150000}, goi=gia(("dat_tien", {"loi_pct": 40}), "ok"))), {"gia_ban": None, "loi_pct": 40})

    def test_dien_ho_mau_it_co(self):
        k = dien_ho.de_nghi("đổi qua cái túi", DANG_CO, goi=gia(("chon_rap", {"ma": "dev3-105-pcs"}), "ok"))
        self.assertEqual(doi(k), {"rap": "dev3-105-pcs", "so_luong.S": 0, "so_luong.L": 0, "so_luong.XL": 0})

    def test_dien_ho_chan_sai(self):
        """Số ngoài khoảng, cỡ lạ, công cụ lạ đều không thành đề nghị; số tự nghĩ ra không tới người dùng."""
        g = gia(("dat_vai", {"gia_vai": 0}), ("dat_so_luong", {"XXL": 5}), ("xoa_het", {}), ("chia_tong", {"tong": 10, "so_phan": {}}), "Giá vải khoảng 123.456 đ", "Vẫn là 123.456 đ")
        k = dien_ho.de_nghi("sao cao vậy", DANG_CO, goi=g)
        self.assertEqual((k["thay_doi"], k["xem_gia"]), ([], False))
        self.assertNotIn("123.456", k["tra_loi"])
        self.assertEqual(sum("loi" in json.loads(t["content"]) for t in g.tin if t["role"] == "tool"), 4)
        self.assertEqual(dien_ho.de_nghi("rẻ hơn", DANG_CO, goi=gia(("hoi_lai", {"cau_hoi": "Bạn muốn giá 77.000 đ hay sao?"})))["hoi"], "Bạn cho mình con số cụ thể hơn được không?")
        self.assertIn("chưa hiểu", dien_ho.de_nghi("abc", DANG_CO, goi=gia("Xong."))["tra_loi"])
        self.assertEqual(dien_ho.de_nghi("chào", {"rap": 5, "so_luong": "x", "gia_vai": "y"}, luot="z", goi=gia("Chào bạn"))["tra_loi"], "Chào bạn")

    def test_khach_va_xuong(self):
        """Liên hệ của khách chỉ mở cho đúng xưởng được chọn; khóa sai không xem hay xóa được."""
        y = cho_xuong.gui({**KHACH, "don": {**DON, "met": 1}})
        ds = cho_xuong.danh_sach()
        self.assertGreater(ds[0]["met"], 1)  # số mét do máy chủ tính, không lấy của trang
        for lo in ("0900 000 000", "Người thử", y["khoa"]):
            self.assertNotIn(lo, json.dumps(ds, ensure_ascii=False))
        a, b = (cho_xuong.tra_loi({"ma": y["ma"], "ten_xuong": t, "gia_moi_cai": g, "so_ngay": 7}) for t, g in (("A", 60000), ("B", 55000)))
        self.assertEqual(cho_xuong.lien_he({"ma": y["ma"], **a}), {"trang_thai": "cho"})
        nhan = cho_xuong.cua_toi(y)
        self.assertEqual([t["ten_xuong"] for t in nhan["tra_loi"]], ["B", "A"])
        self.assertNotIn(a["khoa_xuong"], json.dumps(nhan))
        cho_xuong.chon({**y, "stt": nhan["tra_loi"][0]["stt"]})
        self.assertEqual(cho_xuong.lien_he({"ma": y["ma"], **b})["lien_he"], "0900 000 000")
        self.assertEqual(cho_xuong.lien_he({"ma": y["ma"], **a}), {"trang_thai": "khong_chon"})
        for viec, d in ((cho_xuong.cua_toi, {"ma": y["ma"], "khoa": "sai"}), (cho_xuong.xoa, {"ma": y["ma"]}), (cho_xuong.lien_he, {"ma": y["ma"], "khoa_xuong": "é"}),
                        (cho_xuong.tra_loi, {"ma": y["ma"], "ten_xuong": "C", "gia_moi_cai": 5000, "so_ngay": 1}), (cho_xuong.gui, {**KHACH, "dong_y": "on"}), (cho_xuong.gui, {**KHACH, "lien_he": " "})):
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
        self.assertEqual(hoi("/api/ban-le/tinh-tien", {"met": 40, "so_cai": 100, "gia_vai": 1})[0], 400)
        with mock.patch("tro_ly.dien_ho.de_nghi", side_effect=OSError("bí mật")):
            ma, than = hoi("/api/ban-le/dien-ho", {"cau": "chào", "cua_so": "x" * 24})
        self.assertEqual(ma, 502)
        self.assertNotIn("bí mật", than)
        y = json.loads(hoi("/api/ban-le/gui", KHACH)[1])
        self.assertEqual(json.loads(hoi(f"/api/xuong/de/{y['ma']}")[1])["order"], {"M": 12})
        self.assertEqual(hoi("/api/xuong/de/KHONG")[0], 404)


if __name__ == "__main__":
    unittest.main()
