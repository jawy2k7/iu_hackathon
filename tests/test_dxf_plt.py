"""Test đọc rập DXF và xuất DXF, PLT của ke_hoach/. Chạy: uv run python -m unittest tests.test_dxf_plt"""
from __future__ import annotations

import base64
import http.client
import io
import json
import math
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path

import ezdxf
from ezdxf import recover

from ke_hoach import don as D
from ke_hoach.dxf import MAX_DINH, doc_dxf
from ke_hoach.server import tao_may_chu
from ke_hoach.xuat import dxf_so_do, plt_so_do, svg_so_do, them_phu
from src.ghep_cpp import tim_hoac_build_cpp
from src.verifier import Shape, shape_distance

THAN = [(0, 0), (400, 0), (400, 250), (300, 300), (0, 260)]  # không đối xứng, để lộ lỗi lật hay quay ngược


def rap_dxf(co=("S", "M"), don_vi=4, he=1.0, xoay=90, so="1", canh=((0, 0), (100, 0)), them=None) -> bytes:
    """DXF kiểu AAMA: mỗi cỡ một thân (phóng 10% mỗi cỡ) và một túi tròn; cả hình quay `xoay` độ như file CAD hay gặp."""
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = don_vi
    c, s = math.cos(math.radians(xoay)), math.sin(math.radians(xoay))
    for k, t in enumerate(co):
        q = lambda p: ((c * p[0] - s * p[1]) * he * (1 + 0.1 * k) + 50, (s * p[0] + c * p[1]) * he * (1 + 0.1 * k) - 20)
        for ten, sl in (("Thân", so), ("TUI", "2")):
            b = doc.blocks.new(f"{ten}_{t}")
            if ten == "TUI":
                b.add_circle(q((60, 60)), 60 * he * (1 + 0.1 * k), dxfattribs={"layer": "1"})
            else:
                b.add_lwpolyline([q(p) for p in THAN], close=True, dxfattribs={"layer": "1"})
                b.add_point(q((400, 100)), dxfattribs={"layer": "4"})
                b.add_point(q((50, 40)), dxfattribs={"layer": "13"})
                b.add_line(q((20, 20)), q((380, 20)), dxfattribs={"layer": "8"})
                b.add_line(q((10, 10)), q((10, 250)), dxfattribs={"layer": "14"})
            b.add_line(*map(q, canh), dxfattribs={"layer": "7"})
            for i, chu in enumerate((f"Piece Name: {ten}", f"Size: {t}", f"Quantity: {sl}")):
                b.add_text(chu, dxfattribs={"layer": "1", "insert": (0, -20 * i)})
            if them:
                them(b, ten)
    f = io.StringIO()
    doc.write(f)
    return f.getvalue().encode(doc.output_encoding, errors="dxfreplace")


def manh(r, co="S", ten="Thân"):
    return next(p for s in r["sizes"] if s["size"] == co for p in s["pieces"] if p["id"] == ten)


class DocDxf(unittest.TestCase):
    def gan(self, a, b, tol=1e-5):
        self.assertEqual(len(a), len(b))
        for p, q in zip(a, b):
            self.assertLess(math.dist(p, q), tol, (a, b))

    def test_hinh_co_dau(self):
        r = doc_dxf(rap_dxf())
        self.assertEqual([s["size"] for s in r["sizes"]], ["S", "M"])
        self.assertEqual((r["don_vi"], r["canh_bao"]), ("mm", []))
        p = manh(r)
        self.gan(p["vertices"], THAN)
        self.gan(p["phu"]["bam"], [(400, 100)])
        self.gan(p["phu"]["dui"], [(50, 40)])
        self.gan(p["phu"]["noi_bo"][0], [(20, 20), (380, 20)])
        self.gan(p["phu"]["may"][0], [(10, 10), (10, 250)])
        self.gan(manh(r, "M")["vertices"], [(x * 1.1, y * 1.1) for x, y in THAN])
        tui = manh(r, ten="TUI")
        self.assertEqual(tui["quantity"], 2)
        self.assertAlmostEqual(D.dien_tich_bo([{**tui, "quantity": 1}]), math.pi * 3600, delta=0.01 * math.pi * 3600)

    def test_lat_guong(self):
        r = doc_dxf(rap_dxf(so="1,2"))
        g = manh(r, ten="Thân (lật)")
        self.assertEqual((manh(r)["quantity"], g["quantity"]), (1, 2))
        self.assertGreater(D._dien_tich_dau(g["vertices"]), 0)
        self.gan(sorted(g["vertices"]), sorted((x, 300 - y) for x, y in THAN))
        self.gan(g["phu"]["bam"], [(400, 200)])

    def test_canh_soi_ve_nguoc_khong_quay_dau_manh(self):
        for xoay in (0, 90):
            xuoi, nguoc = doc_dxf(rap_dxf(xoay=xoay)), doc_dxf(rap_dxf(xoay=xoay, canh=((100, 0), (0, 0))))
            self.gan(manh(xuoi)["vertices"], manh(nguoc)["vertices"])

    def test_don_vi(self):
        for he, ma, chon in ((1 / 25.4, 1, "tu_dong"), (0.1, 5, "tu_dong"), (0.1, 0, "cm"), (1 / 25.4, 0, "inch")):
            self.gan(manh(doc_dxf(rap_dxf(he=he, don_vi=ma), chon))["vertices"], THAN, 1e-3)
        r = doc_dxf(rap_dxf(don_vi=6))  # ezdxf ghi sẵn "mét" khi người viết không đặt
        self.assertEqual(r["don_vi"], "mm")
        self.assertTrue(any("đơn vị" in c for c in r["canh_bao"]))
        with self.assertRaisesRegex(D.LoiDon, "chọn cm hoặc inch"):
            doc_dxf(rap_dxf(he=0.1, don_vi=0))

    def test_duong_roi_va_cong(self):
        def them(b, ten):
            if ten != "TUI":
                return
            for e in list(b.query("CIRCLE")):
                b.delete_entity(e)
            b.add_line((0, 0), (300, 0), dxfattribs={"layer": "1"})
            b.add_arc((300, 100), 100, -90, 90, dxfattribs={"layer": "1"})
            b.add_line((0, 200), (300, 200), dxfattribs={"layer": "1"})
            b.add_line((0, 200), (0, 0), dxfattribs={"layer": "1"})
        p = manh(doc_dxf(rap_dxf(co=("S",), them=them)), ten="TUI")
        that = 300 * 200 + math.pi * 100 ** 2 / 2
        self.assertAlmostEqual(D.dien_tich_bo([{**p, "quantity": 1}]), that, delta=0.001 * that)

    def test_qua_nhieu_dinh(self):
        def them(b, ten):
            if ten == "TUI":
                for e in list(b.query("CIRCLE")):
                    b.delete_entity(e)
                b.add_lwpolyline([(200 * math.cos(i * math.pi / 1000), 150 * math.sin(i * math.pi / 1000)) for i in range(2000)],
                                 close=True, dxfattribs={"layer": "1"})
        r = doc_dxf(rap_dxf(co=("S",), them=them))
        p = manh(r, ten="TUI")
        self.assertLessEqual(len(p["vertices"]), MAX_DINH)
        self.assertAlmostEqual(D.dien_tich_bo([{**p, "quantity": 1}]), math.pi * 30000, delta=0.002 * math.pi * 30000)
        self.assertTrue(any("đơn giản hóa" in c for c in r["canh_bao"]))

    def test_file_sai(self):
        def bo(lop):
            return lambda b, _: [b.delete_entity(e) for e in list(b) if e.dxf.layer == lop and e.dxftype() != "TEXT"]
        ho = lambda b, ten: ten == "TUI" and ([b.delete_entity(e) for e in list(b.query("CIRCLE"))],
                                              b.add_line((0, 0), (9, 9), dxfattribs={"layer": "1"}))
        trung = lambda b, ten: ten == "TUI" and [setattr(e.dxf, "text", "Piece Name: Thân") for e in b.query("TEXT") if "Name" in e.dxf.text]
        for du, chu in ((b"khong phai dxf", "DXF"), (b"", "DXF"), (rap_dxf(them=bo("7")), "canh sợi"), (rap_dxf(them=ho), "khép kín"),
                        (rap_dxf(them=trung), "hai lần"), (rap_dxf(co=("",)), "Size")):
            with self.assertRaisesRegex(D.LoiDon, chu):
                doc_dxf(du)


def doc_plt(b: bytes) -> tuple[list[list[tuple[float, float]]], list[str]]:
    """(các nét bút 1 theo mm, các nhãn)."""
    chu = b.decode("ascii")
    b1 = chu[chu.index("SP1;"):chu.index("SP2;")]
    net = [[(float(x) / 40, float(y) / 40) for x, y in re.findall(r"(-?\d+),(-?\d+)", n)] for n in re.findall(r"PU[^;]+;PD[^;]+;", b1)]
    return net, re.findall(r"LB([^\x03]*)\x03", chu)


class TuDauDenCuoi(unittest.TestCase):
    """Nạp DXF qua máy chủ, tính, tải DXF và PLT rồi đọc ngược lại."""

    @classmethod
    def setUpClass(cls):
        if not tim_hoac_build_cpp():
            raise unittest.SkipTest("không có lõi C++")
        cls.tam = tempfile.TemporaryDirectory()
        cls.sv = tao_may_chu("127.0.0.1", 0, Path(cls.tam.name), luong=2)
        threading.Thread(target=cls.sv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.sv.shutdown()
        cls.sv.RequestHandlerClass.quan_ly.tat()
        cls.sv.server_close()
        cls.tam.cleanup()

    def goi(self, kieu, d, than=None):
        c = http.client.HTTPConnection(*self.sv.server_address[:2], timeout=30)
        c.request(kieu, d, None if than is None else json.dumps(than), {"Content-Type": "application/json"})
        r = c.getresponse()
        b = r.read()
        c.close()
        return r.status, b

    def test_ca_vong(self):
        ma, b = self.goi("POST", "/api/doc-dxf", {"b64": base64.b64encode(rap_dxf(so="1,1")).decode()})
        self.assertEqual(ma, 200, b)
        rap = json.loads(b)
        for sai in ({}, {"b64": "@@"}, {"b64": 5}, {"b64": base64.b64encode(b"x").decode()}, {"b64": "", "don_vi": "dam"}):
            self.assertEqual(self.goi("POST", "/api/doc-dxf", sai)[0], 400, sai)
        ma, b = self.goi("POST", "/api/jobs", {"ten": "DXF", "rap": {"sizes": rap["sizes"]}, "co": [{"ten": "S", "so_luong": 6}, {"ten": "M", "so_luong": 4}],
                                               "cai_dat": {"giay": 15, "co_doc": 3, "co_ngang": 1}})
        self.assertEqual(ma, 200, b)
        don = json.loads(b)["id"]
        for _ in range(120):
            j = json.loads(self.goi("GET", f"/api/jobs/{don}")[1])
            if j["trang_thai"] in ("xong", "loi"):
                break
            time.sleep(0.5)
        self.assertEqual(j["trang_thai"], "xong", j.get("loi"))
        pa = j["ket_qua"]["phuong_an"][0]
        for s in pa["so_do"]:
            sd = json.loads(self.goi("GET", f"/api/jobs/{don}/so-do/{s['id']}.json")[1])
            than = [m for m in sd["manh"] if m["id"] == "Thân"]
            # PLT: khung vải rồi đúng từng mảnh, làm tròn tới 0,025 mm, vẫn không đè nhau
            ma, b = self.goi("GET", f"/api/jobs/{don}/{pa['id']}/{s['stt']}.plt")
            self.assertEqual(ma, 200)
            net, nhan = doc_plt(b)
            self.assertEqual((len(net), len(nhan)), (1 + len(sd["manh"]), len(sd["manh"])))
            self.assertIn(f"Than {than[0]['co']} #{than[0]['bo']}", nhan)
            for n, m in zip(net[1:], sd["manh"]):
                self.assertLess(max(math.dist(p, q) for p, q in zip(n, m["dinh"] + m["dinh"][:1], strict=True)), 0.02)
            hinh = [Shape(i, pts=n[:-1]) for i, n in enumerate(net[1:])]
            self.assertGreater(min(shape_distance(a, c, 5) for i, a in enumerate(hinh) for c in hinh[:i]), 1 - 0.04)
            # DXF: dấu bấm vẫn nằm đúng trên cạnh của thân sau khi bù co và quay
            ma, b = self.goi("GET", f"/api/jobs/{don}/{pa['id']}/{s['stt']}.dxf")
            self.assertEqual(ma, 200)
            msp = recover.read(io.BytesIO(b))[0].modelspace()
            dem = {lop: len(msp.query(f'*[layer=="{lop}"]')) for lop in ("CAT", "BAM", "DUI", "NOI_BO", "MAY")}
            n = sum(m["id"] != "TUI" for m in sd["manh"])
            self.assertEqual(dem, {"CAT": len(sd["manh"]), "BAM": n, "DUI": n, "NOI_BO": n, "MAY": n})
            bam = [(p.dxf.location.x, p.dxf.location.y) for p in msp.query("POINT")]
            for m in than:
                a, c = m["dinh"][1], m["dinh"][2]  # cạnh (400,0)-(400,250): dấu bấm ở 2/5 cạnh
                self.assertLess(min(math.dist(p, (a[0] + 0.4 * (c[0] - a[0]), a[1] + 0.4 * (c[1] - a[1]))) for p in bam), 1e-3)
            self.assertEqual(self.goi("GET", f"/api/jobs/{don}/{pa['id']}/{s['stt']}.svg")[0], 200)

    def test_hinh_tron_va_khong_phu(self):
        sd = {"dai_mm": 200, "W": 100, "bo": {"M": 1}, "manh": [{"co": "M", "bo": 1, "id": "Túi đáp;\x03", "nguoc": False, "tam": [50, 50], "r": 30}]}
        self.assertEqual(them_phu(sd, []), sd)
        b = plt_so_do(sd)
        self.assertIn(b"PU2000,2000;CI1200,5;", b)
        self.assertIn(b"LBTui dap; M #1\x03;", b)
        self.assertIn(b"Tui dap", dxf_so_do(sd))
        self.assertIn("<circle", svg_so_do(sd))


if __name__ == "__main__":
    unittest.main()
