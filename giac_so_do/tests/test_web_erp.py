"""Kiểm thử Bước 12: mô-đun ERP (`giac/erp.py`) và Web server tương tác (`web/app.py`).

Chạy (trong `giac_so_do/`):
    .venv/bin/python -m unittest tests/test_web_erp.py -v
"""
from __future__ import annotations

import base64
import http.client
import json
import tempfile
import threading
import unittest
from unittest import mock
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import ezdxf

from giac.cau_hinh import NEST, CauHinh
from giac.doc_rap import ChiTiet, doc_rap
from giac.erp import doc_don_erp, xuat_bao_gia_erp
from giac.giac import SoDo, ViTri
from giac.rap_mau import tao_rap_mau
import web.app as web_app
from web.app import liet_ke_presets, tao_server


class TestErpModule(unittest.TestCase):
    """Kiểm thử `doc_don_erp` và `xuat_bao_gia_erp` không phụ thuộc mạng."""

    def test_doc_don_erp_hop_le_day_du_buoc_9_va_10(self) -> None:
        du_lieu = {
            "ma_don": "PO-2026-099",
            "don_hang": {"XS": 40, "S": 100, "M": 200, "L": 150, "XL": 60, "2XL": 30},
            "kho_vai": 1600.0,
            "dai_toi_da": 7500.0,
            "lop_toi_da": 80,
            "buoc_lop": 10,
            "ban_toi_da": 4,
            "ao_toi_da": 6,
            "cat_du": 0.03,
            "dau_ban": 50.0,
            "bien_khe": 1.0005,
            "gia_vai": 75000,
            "chi_phi_ban": 450000,
            "uu_tien": "it_vai",
            # Bước 9
            "che_do_canh_soi": "nghieng_nhe",
            "nghieng_toi_da": 2.5,
            "do_co_x": 0.02,
            "do_co_y": 0.015,
            "khe_rieng": {"VIEN_CO": 3.0, "TAY": 1.5},
            "nhom_ep_keo": ["VIEN_CO", "TAY"],
            "chong_lech_mau": True,
            "ao_moi_doan": 2,
            # Bước 10
            "thu_muc_cache": None,
            "song_song_so_do": 2,
            "giay_nhanh": 1.5,
            "dung_uoc_tinh_thong_minh": True,
            "dung_column_generation": True,
        }
        cfg, uu_tien = doc_don_erp(du_lieu)
        self.assertEqual(uu_tien, "it_vai")
        self.assertEqual(cfg.sizes, ["XS", "S", "M", "L", "XL", "2XL"])
        self.assertEqual(cfg.kho_vai, 1600.0)
        self.assertEqual(cfg.dai_toi_da, 7500.0)
        self.assertEqual(cfg.lop_toi_da, 80)
        self.assertEqual(cfg.buoc_lop, 10)
        self.assertEqual(cfg.ban_toi_da, 4)
        self.assertEqual(cfg.cat_du, 0.03)
        self.assertEqual(cfg.bien_khe, 1.0005)
        self.assertEqual(cfg.gia_vai, 75000)
        self.assertEqual(cfg.chi_phi_ban, 450000)
        self.assertEqual(cfg.che_do_canh_soi, "nghieng_nhe")
        self.assertEqual(cfg.nghieng_toi_da, 2.5)
        self.assertEqual(cfg.do_co_x, 0.02)
        self.assertEqual(cfg.do_co_y, 0.015)
        self.assertEqual(cfg.khe_rieng, {"VIEN_CO": 3.0, "TAY": 1.5})
        self.assertEqual(cfg.nhom_ep_keo, ("VIEN_CO", "TAY"))
        self.assertTrue(cfg.chong_lech_mau)
        self.assertEqual(cfg.ao_moi_doan, 2)
        self.assertEqual(cfg.song_song_so_do, 2)
        self.assertEqual(cfg.giay_nhanh, 1.5)
        self.assertTrue(cfg.dung_uoc_tinh_thong_minh)

    def test_doc_don_erp_bao_loi_cau_hinh_sai(self) -> None:
        # Quá 12 size
        with self.assertRaises(ValueError):
            doc_don_erp({"don_hang": {f"S{i}": 10 for i in range(13)}})
        # Đơn hàng rỗng
        with self.assertRaises(ValueError):
            doc_don_erp({"don_hang": {}})
        # Số lượng <= 0 hoặc bool
        with self.assertRaises(ValueError):
            doc_don_erp({"don_hang": {"S": 0}})
        with self.assertRaises(ValueError):
            doc_don_erp({"don_hang": {"S": True}})
        # Biên khe < 1.0 mm (vi phạm ràng buộc đề)
        with self.assertRaises(ValueError):
            doc_don_erp({"bien_khe": 0.9})
        # Ưu tiên sai
        with self.assertRaises(ValueError):
            doc_don_erp({"uu_tien": "nhanh_nhat"})
        # Canh sợi sai
        with self.assertRaises(ValueError):
            doc_don_erp({"che_do_canh_soi": "khong_hop_le"})
        # lop_toi_da < buoc_lop
        with self.assertRaises(ValueError):
            doc_don_erp({"lop_toi_da": 5, "buoc_lop": 10})
        # Độ co >= 0.5
        with self.assertRaises(ValueError):
            doc_don_erp({"do_co_x": 0.5})

    def test_xuat_bao_gia_erp_tinh_dung_dinh_muc_va_chi_phi(self) -> None:
        rap = {
            "S": [ChiTiet("THAN", "S", ((0.0, 0.0), (500.0, 0.0), (500.0, 400.0), (0.0, 400.0)), 2)],
            "M": [ChiTiet("THAN", "M", ((0.0, 0.0), (520.0, 0.0), (520.0, 420.0), (0.0, 420.0)), 2)],
        }
        cfg = CauHinh(
            don_hang={"S": 50, "M": 50},
            kho_vai=1000.0,
            dau_ban=40.0,
            gia_vai=60000,
            chi_phi_ban=500000,
            bien_khe=1.0005,
        )
        # Đặt 4 mảnh (2 mảnh S + 2 mảnh M) có khe >= 1.5 mm, tổng dài = 1022 mm
        vi_tri = (
            ViTri("THAN|S", 0.0, 0.0, 0.0),
            ViTri("THAN|S", 0.0, 0.0, 402.0),
            ViTri("THAN|M", 0.0, 502.0, 0.0),
            ViTri("THAN|M", 0.0, 502.0, 422.0),
        )
        dai = 1022.0
        dt = 2 * (500 * 400) + 2 * (520 * 420)
        sd = SoDo((1, 1), dai, dt / (dai * cfg.kho_vai), vi_tri)
        ke_hoach = {(1, 1): (50, 1)}
        da_giac = {(1, 1): sd}

        bc = xuat_bao_gia_erp(rap, ke_hoach, da_giac, cfg, uu_tien="re_nhat", meta={"ma_don": "TEST-1"})

        # Đủ toàn bộ trường bắt buộc
        truong_bat_buoc = {
            "tong_ao_dat", "tong_ao_cat", "ty_le_cat_du_pct",
            "tong_vai_m", "dinh_muc_moi_ao_m", "so_ban",
            "chi_phi_vai_dong", "chi_phi_ban_dong", "tong_chi_phi_dong", "chi_phi_moi_ao_dong",
            "hieu_suat_tb_pct", "hop_le", "so_loi", "loi", "min_gap_mm", "so_do", "luu_vet",
        }
        self.assertTrue(truong_bat_buoc.issubset(bc.keys()))
        self.assertEqual(bc["tong_ao_dat"], 100)
        self.assertEqual(bc["tong_ao_cat"], 100)
        self.assertEqual(bc["ty_le_cat_du_pct"], 0.0)
        # Tổng vải = 50 * (1022 + 40) / 1000 = 53.1 m
        self.assertAlmostEqual(bc["tong_vai_m"], 53.1, places=4)
        self.assertAlmostEqual(bc["dinh_muc_moi_ao_m"], 0.531, places=6)
        self.assertEqual(bc["so_ban"], 1)
        self.assertAlmostEqual(bc["chi_phi_vai_dong"], 53.1 * 60000, places=2)
        self.assertAlmostEqual(bc["chi_phi_ban_dong"], 500000.0, places=2)
        self.assertAlmostEqual(bc["tong_chi_phi_dong"], 53.1 * 60000 + 500000, places=2)
        self.assertAlmostEqual(bc["chi_phi_moi_ao_dong"], (53.1 * 60000 + 500000) / 100, places=2)
        self.assertTrue(bc["hop_le"])
        self.assertEqual(bc["so_loi"], 0)
        self.assertEqual(bc["loi"], [])
        self.assertIsNotNone(bc["min_gap_mm"])
        self.assertAlmostEqual(bc["min_gap_mm"], 2.0, places=4)
        self.assertEqual(len(bc["so_do"]), 1)
        self.assertEqual(bc["so_do"][0]["so_chi_tiet"], 4)
        self.assertEqual(len(bc["luu_vet"]["hash_cau_hinh"]), 64)
        self.assertEqual(len(bc["luu_vet"]["hash_rap"]), 64)
        self.assertTrue(bc["luu_vet"]["thoi_diem_utc"].endswith("Z"))
        self.assertEqual(bc["luu_vet"]["meta"]["ma_don"], "TEST-1")


class TestWebServerAndAPIs(unittest.TestCase):
    """Kiểm thử HTTP server thật trên cổng ngẫu nhiên (`port=0`) bằng stdlib."""

    server: Any
    thread: threading.Thread
    base_url: str
    host: str
    port: int

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = tao_server(host="127.0.0.1", port=0, quiet=True)
        cls.host, cls.port = cls.server.server_address[:2]
        cls.base_url = f"http://{cls.host}:{cls.port}"
        # Gọi trực tiếp loopback 127.0.0.1, không đẩy request test nội bộ qua HTTP_PROXY môi trường
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def _get(self, path: str) -> tuple[int, dict[str, str], bytes]:
        req = urllib.request.Request(self.base_url + path, method="GET")
        try:
            with self.opener.open(req, timeout=30) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as err:
            return err.code, dict(err.headers.items()), err.read()

    def _post_json(self, path: str, payload: dict[str, Any]) -> tuple[int, dict[str, str], bytes]:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + path,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self.opener.open(req, timeout=60) as resp:
                return resp.status, dict(resp.headers.items()), resp.read()
        except urllib.error.HTTPError as err:
            return err.code, dict(err.headers.items()), err.read()

    def test_static_va_chan_path_traversal(self) -> None:
        # GET /
        code, headers, body = self._get("/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", headers.get("Content-Type", ""))
        self.assertIn("Giác Sơ Đồ", body.decode("utf-8"))

        # GET /static/app.js
        code, headers, body = self._get("/static/app.js")
        self.assertEqual(code, 200)
        self.assertIn("javascript", headers.get("Content-Type", ""))
        self.assertIn("/api/recheck", body.decode("utf-8"))

        # Chặn path traversal bằng cả HTTPConnection raw (không tự chuẩn hóa ..) lẫn URL-encoded
        for raw_path in ("/static/../../giac/erp.py", "/static/%2e%2e/%2e%2e/giac/erp.py"):
            conn = http.client.HTTPConnection(self.host, self.port, timeout=10)
            try:
                conn.request("GET", raw_path)
                resp = conn.getresponse()
                content = resp.read()
            finally:
                conn.close()
            self.assertIn(resp.status, (403, 404), f"Phải chặn path traversal {raw_path}")
            self.assertNotIn(b"doc_don_erp", content)

    def test_api_presets(self) -> None:
        code, _, body = self._get("/api/presets")
        self.assertEqual(code, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertIn("presets", data)
        ids = [p["id"] for p in data["presets"]]
        self.assertIn("rap_mau", ids)

    def test_api_hinh_dau_vao(self) -> None:
        """Hình trả về là đúng hình trong file, chưa giác; cỡ không đặt thì không có."""
        hinh = [[10, 5], [310, 5], [310, 205], [10, 205]]
        de = {"W": 1500, "order": {"S": 3, "M": 0},
              "pieces": [{"id": "A", "size": c, "quantity": 2, "vertices": hinh} for c in "SM"]}
        code, _, body = self._post_json("/api/hinh-dau-vao", {"de": de, "ten_file": "x.json"})
        self.assertEqual(code, 200)
        kq = json.loads(body)
        self.assertEqual((kq["ten_rap"], kq["kho_vai"], [(c["ten"], c["dat"]) for c in kq["co"]]), ("x.json", 1500, [("S", 3)]))
        [ct] = kq["co"][0]["chi_tiet"]
        self.assertEqual((ct["ten"], ct["so_luong"], ct["m2"], sorted(ct["dinh"])),
                         ("A", 2, 0.06, [[0, 0], [0, 200], [300, 0], [300, 200]]))

        code, _, body = self._post_json("/api/hinh-dau-vao", {"preset": "rap_mau_sx", "don_hang": {"S": 1, "M": 1}})
        self.assertEqual(code, 200)
        than = json.loads(body)["co"][1]["chi_tiet"][0]
        self.assertTrue(than["net"] and than["dau"])

        code, _, body = self._post_json("/api/hinh-dau-vao", {"de": {"W": 1500}})
        self.assertEqual(code, 400)
        self.assertIn("loi", json.loads(body))

    def test_api_loi_dau_vao_tra_400_va_404(self) -> None:
        code, _, body = self._post_json("/api/plan", {"bien_khe": 0.5})
        self.assertEqual(code, 400)
        self.assertIn("loi", json.loads(body.decode("utf-8")))

        code, _, _ = self._post_json("/api/recheck", {"session_id": "khong_ton_tai", "vi_tri": []})
        self.assertEqual(code, 404)

    @unittest.skipUnless(NEST.exists(), "chưa dựng binary nest")
    def test_full_workflow_plan_recheck_export_va_erp_quote(self) -> None:
        # 1. POST /api/plan với rap_mau (cấu hình nhanh)
        plan_req = {
            "preset": "rap_mau",
            "don_hang": {"S": 100, "M": 200},
            "kho_vai": 1750.0,
            "dai_toi_da": 8000.0,
            "lop_toi_da": 100,
            "buoc_lop": 10,
            "ban_toi_da": 3,
            "ao_toi_da": 4,
            "bien_khe": 1.0005,
            "giay_moi_so_do": 1.0,
            "so_lan_giac": 3,
            "dung_uoc_tinh_thong_minh": True,
            "luong": 4,
        }
        code, _, body = self._post_json("/api/plan", plan_req)
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        plan = json.loads(body.decode("utf-8"))

        session_id = plan["session_id"]
        self.assertTrue(session_id)
        self.assertTrue(plan["erp"]["hop_le"])
        self.assertIsNotNone(plan["erp"]["min_gap_mm"])
        self.assertGreaterEqual(plan["erp"]["min_gap_mm"], 1.0005 - 1e-6)
        self.assertGreaterEqual(len(plan["so_do"]), 1)

        sd0 = plan["so_do"][0]
        self.assertTrue(sd0["hop_le"])
        self.assertGreaterEqual(sd0["min_gap_mm"], 1.0005 - 1e-6)
        dai_goc = sd0["dai_mm"]
        vi_tri_goc = [{"ma": ct["ma"], "goc": ct["goc"], "tx": ct["tx"], "ty": ct["ty"]} for ct in sd0["chi_tiet"]]

        # 2a. POST /api/recheck — Kịch bản 1: kéo chi tiết tận cùng bên phải dịch sang phải +50 mm (hợp lệ)
        # Chọn chi tiết có max_x lớn nhất; nếu mảnh có phần lõm vướng mảnh nhỏ hơn ở phía phải thì chọn mảnh có min_x lớn nhất ở biên phải
        chi_tiet = sd0["chi_tiet"]
        idx_phai = max(
            range(len(chi_tiet)),
            key=lambda i: (max(x for x, _ in chi_tiet[i]["vertices"]), min(x for x, _ in chi_tiet[i]["vertices"])),
        )
        # Chọn mảnh có max_x lớn nhất; nếu mảnh lõm có mảnh nhỏ nằm lọt trong hốc bên phải thì dịch vượt qua dai_goc + 2 mm
        min_x_phai = min(x for x, _ in chi_tiet[idx_phai]["vertices"])
        delta_x = 50.0
        vi_tri_dich = [dict(vt) for vt in vi_tri_goc]
        vi_tri_dich[idx_phai]["tx"] += delta_x

        code, _, body = self._post_json("/api/recheck", {
            "session_id": session_id,
            "so_do_index": 0,
            "vi_tri": vi_tri_dich,
        })
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        rc1 = json.loads(body.decode("utf-8"))
        if not rc1["hop_le"]:
            delta_x = max(50.0, dai_goc + 2.0 - min_x_phai)
            vi_tri_dich = [dict(vt) for vt in vi_tri_goc]
            vi_tri_dich[idx_phai]["tx"] += delta_x
            code, _, body = self._post_json("/api/recheck", {
                "session_id": session_id,
                "so_do_index": 0,
                "vi_tri": vi_tri_dich,
            })
            self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
            rc1 = json.loads(body.decode("utf-8"))
        self.assertTrue(rc1["hop_le"], f"Dịch mảnh biên phải +{delta_x:.1f} mm phải hợp lệ, lỗi: {rc1['loi']}")
        self.assertAlmostEqual(rc1["dai_mm"], dai_goc + delta_x, delta=1e-3)
        self.assertLess(rc1["hieu_suat"], sd0["hieu_suat"])
        self.assertGreaterEqual(rc1["min_gap_mm"], 1.0005 - 1e-6)
        self.assertGreater(rc1["tong_vai_m"], plan["erp"]["tong_vai_m"])
        self.assertEqual(len(rc1["vertices"]), len(vi_tri_goc))

        # 2b. POST /api/recheck — Kịch bản 2: kéo 1 chi tiết đè chồng lên chi tiết khác -> hop_le == False
        vi_tri_chong = [dict(vt) for vt in vi_tri_goc]
        # Di chuyển chi tiết 1 về cùng vị trí trung tâm với chi tiết 0 để chắc chắn chồng lấn
        verts0 = chi_tiet[0]["vertices"]
        verts1 = chi_tiet[1]["vertices"]
        cx0 = sum(x for x, _ in verts0) / len(verts0)
        cy0 = sum(y for _, y in verts0) / len(verts0)
        cx1 = sum(x for x, _ in verts1) / len(verts1)
        cy1 = sum(y for _, y in verts1) / len(verts1)
        vi_tri_chong[1]["tx"] += (cx0 - cx1)
        vi_tri_chong[1]["ty"] += (cy0 - cy1)

        code, _, body = self._post_json("/api/recheck", {
            "session_id": session_id,
            "so_do_index": 0,
            "vi_tri": vi_tri_chong,
            "luu_vao_phien": False,
        })
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        rc2 = json.loads(body.decode("utf-8"))
        self.assertFalse(rc2["hop_le"])
        self.assertTrue(rc2["loi"], "Phải trả danh sách lỗi khi chồng mảnh")
        self.assertTrue(
            any(("chồng" in msg.lower()) or ("cách nhau" in msg.lower()) or ("khe" in msg.lower()) for msg in rc2["loi"]),
            f"Thông báo lỗi phải chỉ rõ khe/chồng mảnh: {rc2['loi']}",
        )
        self.assertEqual(rc2["min_gap_mm"], 0.0)
        self.assertTrue(0 in rc2["bad_placements"] or 1 in rc2["bad_placements"])

        # 2b'. chi_luu_khi_hop_le: sơ đồ chồng mảnh không được ghi vào phiên, bản hợp lệ trước đó vẫn còn
        phien = self.server.kho_phien.lay(session_id)
        truoc = dict(phien.da_giac)
        for co, luu in ((True, False), (False, True)):
            code, _, body = self._post_json("/api/recheck", {
                "session_id": session_id, "so_do_index": 0, "vi_tri": vi_tri_chong,
                "luu_vao_phien": True, "chi_luu_khi_hop_le": co,
            })
            self.assertEqual(code, 200)
            self.assertIs(json.loads(body)["da_luu"], luu)
            self.assertIs(phien.da_giac == truoc, not luu)

        # 2c. POST /api/recheck — Đặt lại gốc
        code, _, body = self._post_json("/api/recheck", {
            "session_id": session_id,
            "so_do_index": 0,
            "dat_lai_goc": True,
        })
        self.assertEqual(code, 200)
        rc_reset = json.loads(body.decode("utf-8"))
        self.assertTrue(rc_reset["hop_le"])
        self.assertAlmostEqual(rc_reset["dai_mm"], dai_goc, delta=1e-3)

        # 3. POST /api/export — cả 4 định dạng: dxf, svg, plt, json (kèm kiểm truyền vi_tri sửa tay)
        # 3a. DXF
        code, headers, raw_dxf = self._post_json("/api/export", {
            "session_id": session_id, "so_do_index": 0, "dinh_dang": "dxf", "vi_tri": vi_tri_dich,
        })
        self.assertEqual(code, 200)
        self.assertIn("dxf", headers.get("Content-Type", "").lower())
        with tempfile.TemporaryDirectory() as tmp:
            p_dxf = Path(tmp) / "out.dxf"
            p_dxf.write_bytes(raw_dxf)
            doc = ezdxf.readfile(str(p_dxf))
            layers = {e.dxf.layer for e in doc.modelspace()}
            self.assertTrue({"KHO_VAI", "CAT", "CHU"}.issubset(layers))

        # 3b. SVG
        code, headers, raw_svg = self._post_json("/api/export", {
            "session_id": session_id, "so_do_index": 0, "dinh_dang": "svg",
        })
        self.assertEqual(code, 200)
        self.assertIn("image/svg+xml", headers.get("Content-Type", ""))
        svg_str = raw_svg.decode("utf-8")
        self.assertIn("<svg", svg_str)
        self.assertIn("<polygon", svg_str)
        self.assertIn("</svg>", svg_str)

        # 3c. PLT (HPGL)
        code, headers, raw_plt = self._post_json("/api/export", {
            "session_id": session_id, "so_do_index": 0, "dinh_dang": "plt",
        })
        self.assertEqual(code, 200)
        self.assertIn("hpgl", headers.get("Content-Type", "").lower())
        plt_str = raw_plt.decode("ascii")
        self.assertIn("IN;", plt_str)
        self.assertIn("PU", plt_str)
        self.assertIn("PD", plt_str)
        self.assertIn("PG;", plt_str)

        # 3d. JSON
        code, headers, raw_json = self._post_json("/api/export", {
            "session_id": session_id, "so_do_index": 0, "dinh_dang": "json", "vi_tri": vi_tri_dich,
        })
        self.assertEqual(code, 200)
        self.assertIn("application/json", headers.get("Content-Type", ""))
        exp_json = json.loads(raw_json.decode("utf-8"))
        self.assertIn("erp", exp_json)
        self.assertIn("so_do_xuat", exp_json)
        self.assertAlmostEqual(exp_json["so_do_xuat"]["dai_mm"], dai_goc + delta_x, delta=1e-3)

        # 4. POST /api/erp/quote trực tiếp từ ERP JSON (kèm upload dxf_text thật)
        with tempfile.TemporaryDirectory() as tmp:
            p_in = Path(tmp) / "erp_rap.dxf"
            tao_rap_mau(str(p_in), ["S", "M"])
            dxf_text = p_in.read_text(encoding="utf-8")
        quote_req = {
            "ma_don": "ERP-2026-888",
            "dxf_text": dxf_text,
            "don_hang": {"S": 100, "M": 200},
            "kho_vai": 1750.0,
            "dai_toi_da": 8000.0,
            "lop_toi_da": 100,
            "buoc_lop": 10,
            "ban_toi_da": 3,
            "ao_toi_da": 4,
            "bien_khe": 1.0005,
            "giay_moi_so_do": 1.0,
            "so_lan_giac": 3,
            "dung_uoc_tinh_thong_minh": True,
            "luong": 4,
        }
        code, _, body = self._post_json("/api/erp/quote", quote_req)
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        quote = json.loads(body.decode("utf-8"))
        self.assertTrue(quote["hop_le"])
        self.assertEqual(quote["tong_ao_dat"], 300)
        self.assertEqual(quote["tong_ao_cat"], 300)
        self.assertGreater(quote["tong_vai_m"], 0.0)
        self.assertGreater(quote["tong_chi_phi_dong"], 0.0)
        self.assertGreaterEqual(quote["min_gap_mm"], 1.0005 - 1e-6)
        self.assertEqual(quote["luu_vet"]["meta"]["ma_don"], "ERP-2026-888")

    def test_presets_quet_dong_gd3_dxf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gd3_dir = Path(tmp).resolve()
            tao_rap_mau(str(gd3_dir / "mau_xuong.dxf"), ["S", "M"])
            with mock.patch.object(web_app, "GD3_DXF_DIR", gd3_dir):
                presets = liet_ke_presets()
                ids = [p["id"] for p in presets]
                self.assertIn("rap_mau", ids)
                self.assertIn("gd3/mau_xuong.dxf", ids)
                muc = next(p for p in presets if p["id"] == "gd3/mau_xuong.dxf")
                self.assertEqual(muc["sizes_goi_y"], ["S", "M"])

    @unittest.skipUnless(NEST.exists(), "chưa dựng binary nest")
    def test_buoc9_do_co_mot_chieu_va_base64_va_recheck_theo_ty_le(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p_in = Path(tmp) / "b9.dxf"
            tao_rap_mau(str(p_in), ["S", "M"])
            dxf_b64 = base64.b64encode(p_in.read_bytes()).decode("ascii")

        req = {
            "dxf_base64": dxf_b64,
            "don_hang": {"S": 100, "M": 100},
            "kho_vai": 1750.0,
            "dai_toi_da": 8000.0,
            "lop_toi_da": 100,
            "buoc_lop": 10,
            "ban_toi_da": 2,
            "ao_toi_da": 2,
            "bien_khe": 1.0005,
            "che_do_canh_soi": "mot_chieu",
            "do_co_x": 0.02,
            "do_co_y": 0.01,
            "khe_rieng": {"VIEN_CO": 2.0},
            "giay_moi_so_do": 1.0,
            "so_lan_giac": 2,
            "dung_uoc_tinh_thong_minh": True,
            "luong": 4,
        }
        code, _, body = self._post_json("/api/plan", req)
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        plan = json.loads(body.decode("utf-8"))
        self.assertTrue(plan["erp"]["hop_le"], plan["erp"]["loi"])
        self.assertEqual(plan["goc_cho_phep"], [0.0])

        sd0 = plan["so_do"][0]
        # Mọi mảnh đều phải ở góc 0°
        self.assertTrue(all(abs(ct["goc"]) < 1e-4 for ct in sd0["chi_tiet"]))

        # Recheck truyền `ty_le` (dạng dict) và cố tình xoay mảnh 0 sang 180° -> phải báo lỗi canh sợi
        vi_tri_sai_goc = [{"ma": ct["ma"], "goc": ct["goc"], "tx": ct["tx"], "ty": ct["ty"]} for ct in sd0["chi_tiet"]]
        vi_tri_sai_goc[0]["goc"] = 180.0
        code, _, body = self._post_json("/api/recheck", {
            "session_id": plan["session_id"],
            "ty_le": sd0["ty_le"],
            "vi_tri": vi_tri_sai_goc,
            "luu_vao_phien": False,
        })
        self.assertEqual(code, 200, body.decode("utf-8", errors="replace"))
        rc = json.loads(body.decode("utf-8"))
        self.assertFalse(rc["hop_le"])
        self.assertTrue(any("canh sợi" in msg.lower() for msg in rc["loi"]), rc["loi"])

    def test_chan_cache_traversal_va_bien_khe_khong_hop_le(self) -> None:
        """Bảo mật & validation: chặn ghi cache ra ngoài ket_qua/cache_web và chặn bien_khe < 1.0001."""
        for bad_cache in ("/tmp/evil_cache", "../ngoai", "a\\b"):
            code, _, _ = self._post_json("/api/plan", {
                "preset": "rap_mau",
                "don_hang": {"S": 20},
                "thu_muc_cache": bad_cache,
            })
            self.assertEqual(code, 400, f"Phải chặn thu_muc_cache={bad_cache!r}")

        for bad_gap in (1.0, 100.5):
            code, _, _ = self._post_json("/api/plan", {
                "preset": "rap_mau",
                "don_hang": {"S": 20},
                "bien_khe": bad_gap,
            })
            self.assertEqual(code, 400, f"Phải chặn bien_khe={bad_gap!r}")

    def test_kiem_cung_chieu_ao_khe_rieng_va_plt_ascii(self) -> None:
        """Kiểm bổ sung cung_chieu_ao, khe_rieng trong kiem_so_do_chi_tiet và nhãn 7-bit ASCII trong PLT."""
        from giac.erp import kiem_so_do_chi_tiet
        from giac.xuat import xuat_plt
        rap = {"S": [
            ChiTiet("THÂN_TRƯỚC", "S", ((0.0, 0.0), (100.0, 0.0), (100.0, 50.0), (0.0, 50.0)), 1),
            ChiTiet("THÂN_SAU", "S", ((0.0, 0.0), (100.0, 0.0), (100.0, 50.0), (0.0, 50.0)), 1),
        ]}
        cfg_cc = CauHinh(don_hang={"S": 10}, che_do_canh_soi="cung_chieu_ao")
        sd_lech = SoDo((1,), 220.0, 0.5, (ViTri("THÂN_TRƯỚC|S", 0.0, 0.0, 0.0), ViTri("THÂN_SAU|S", 180.0, 210.0, 50.0)))
        kq_cc = kiem_so_do_chi_tiet(rap, sd_lech, cfg_cc)
        self.assertFalse(kq_cc["hop_le"])
        self.assertTrue(any("cung_chieu_ao" in m for m in kq_cc["loi"]), kq_cc["loi"])

        cfg_kr = CauHinh(don_hang={"S": 10}, khe_rieng={"THÂN_TRƯỚC": 4.0})
        sd_sat = SoDo((1,), 202.0, 0.5, (ViTri("THÂN_TRƯỚC|S", 0.0, 0.0, 0.0), ViTri("THÂN_SAU|S", 0.0, 102.0, 0.0)))
        kq_kr = kiem_so_do_chi_tiet(rap, sd_sat, cfg_kr)
        self.assertFalse(kq_kr["hop_le"])
        self.assertTrue(any("khe riêng" in m for m in kq_kr["loi"]), kq_kr["loi"])
        self.assertEqual(kq_kr["bad_placements"], [0, 1])

        with tempfile.TemporaryDirectory() as tmp:
            plt_path = xuat_plt(sd_sat, rap, cfg_kr, Path(tmp) / "vn.plt")
            raw = plt_path.read_bytes()
            txt = raw.decode("ascii")  # phải giải mã 7-bit ASCII sạch không lỗi
            self.assertIn("LBTHAN_TRUOC S\x03;", txt)


if __name__ == "__main__":
    unittest.main()
