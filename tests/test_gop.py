"""Test ghép đơn nhỏ (ke_hoach/gop.py). Chạy: python -m unittest tests.test_gop"""
from __future__ import annotations

import contextlib
import http.client
import io
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path

from ke_hoach import don as D
from ke_hoach.gop import gop_don, so_gop
from ke_hoach.server import tao_may_chu
from src.ghep_cpp import tim_hoac_build_cpp

A = {"ten": "Đơn một", "rap": {"mau": "r02_quan_jean_nho"}, "cai_dat": {"giay": 15, "co_doc": 3, "co_ngang": 2},
     "co": [{"ten": "S", "so_luong": 7}, {"ten": "XL", "so_luong": 5, "co_doc": 5, "co_ngang": 2.5}]}
B = {"ten": "Đơn hai", "rap": {"mau": "r03_quan_short"}, "cai_dat": {"giay": 15},
     "co": [{"ten": "S", "so_luong": 9}, {"ten": "L", "so_luong": 4, "ti_le": [1.1, 1.02]}]}


class Gop(unittest.TestCase):
    def test_so_luong_ten_va_rap_khong_phong_hai_lan(self):
        don = D.doc_don(gop_don([A, B]))
        rieng = D.doc_don(A)["sizes"] + D.doc_don(B)["sizes"]
        self.assertEqual([s["size"] for s in don["sizes"]], ["A·S", "A·XL", "B·S", "B·L"])
        self.assertEqual([s["sets"] for s in don["sizes"]], [7, 5, 9, 4])
        for s, r in zip(don["sizes"], rieng):  # cùng rập, nên cùng diện tích, cả độ co
            self.assertEqual(s["pieces"], r["pieces"])
            self.assertEqual(D.dien_tich_bo(s["pieces"]), D.dien_tich_bo(r["pieces"]))
        self.assertTrue(any("cùng loại vải" in x for x in don["canh_bao"]))

    def test_ten_dai_khong_trung(self):
        co = [{"ten": "cỡ rất dài số một " + x, "so_luong": 2} for x in "12"]
        dai = {**B, "co": co}
        ten = [c["ten"] for c in gop_don([dai, dai])["co"]]
        self.assertEqual(len(set(ten)), 4)
        self.assertTrue(all(len(t) <= 20 for t in ten))
        D.doc_don(gop_don([dai, dai]))

    def test_loi(self):
        with self.assertRaisesRegex(D.LoiDon, "Khổ vải.*đơn B “Đơn hai”"):
            gop_don([A, {**B, "cai_dat": {"kho_mm": 1600}}])
        with self.assertRaisesRegex(D.LoiDon, "Số lớp chẵn"):
            gop_don([A, {**B, "cai_dat": {"lop_chan": True}}])
        nhieu = {**B, "co": [{"ten": str(i), "so_luong": 3} for i in range(7)]}
        with self.assertRaisesRegex(D.LoiDon, "14 cỡ, tối đa 12"):
            gop_don([nhieu, nhieu])
        with self.assertRaisesRegex(D.LoiDon, "từ 2 đến 6"):
            gop_don([A])
        with self.assertRaisesRegex(D.LoiDon, "^Đơn B: "):
            gop_don([A, {**B, "co": []}])


class Route(unittest.TestCase):
    def test_tao_don_ghep(self):
        tm = Path(tempfile.mkdtemp())
        sv = tao_may_chu("127.0.0.1", 0, tm, luong=1)
        q = sv.RequestHandlerClass.quan_ly
        threading.Thread(target=sv.serve_forever, daemon=True).start()
        try:
            q.dung = True  # chỉ kiểm việc tạo đơn, không tính
            with q.khoa:
                q.co_viec.notify_all()
            q.luong_chay.join(5)

            def post(than, dau=None):
                c = http.client.HTTPConnection("127.0.0.1", sv.server_address[1], timeout=20)
                c.request("POST", "/api/gop-don", json.dumps(than), {"Content-Type": "application/json", **(dau or {})})
                r = c.getresponse()
                kq = r.status, json.loads(r.read())
                c.close()
                return kq

            ids = [q.tao(A), q.tao(B)]
            ma, d = post({"id": ids, "ten": "Chung"})
            self.assertEqual(ma, 200, d)
            j = q.chi_tiet(d["id"])
            self.assertEqual((j["ten"], [c["so_luong"] for c in j["don"]["co"]]), ("Chung", [7, 5, 9, 4]))
            for than in ({"id": [ids[0], "khong-co"]}, {"id": [ids[0], ids[0]]}, {"id": "x"}, [1]):
                ma, d = post(than)
                self.assertEqual(ma, 400, than)
                self.assertTrue(d["loi"])
            self.assertEqual(post({"id": ids}, {"Origin": "http://la.example"})[0], 403)
        finally:
            sv.shutdown()
            sv.server_close()
            q.tat()
            shutil.rmtree(tm, ignore_errors=True)


@unittest.skipUnless(tim_hoac_build_cpp(), "cần lõi C++")
class ChayThat(unittest.TestCase):
    def test_moi_don_du_so_luong(self):
        with tempfile.TemporaryDirectory() as tm, contextlib.redirect_stdout(io.StringIO()):
            kq = so_gop([A, B], Path(tm), giay=15, luong=1)
            self.assertEqual((kq["giay_moi_don"], kq["giay_ghep"]), (15, 30))
            for thu_muc, vao in (("don_A", A), ("don_B", B), ("ghep", gop_don([A, B]))):
                ds = json.loads((Path(tm) / thu_muc / "ket_qua.json").read_text(encoding="utf-8"))["phuong_an"]
                for p in ds:
                    for c in D.doc_don(vao)["sizes"]:
                        cat = sum(s["bo"].get(c["size"], 0) * s["tong_lop"] for s in p["so_do"])
                        self.assertEqual(cat, c["sets"], (thu_muc, p["id"], c["size"]))


if __name__ == "__main__":
    unittest.main()
