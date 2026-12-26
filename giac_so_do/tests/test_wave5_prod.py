"""Kiểm thử Wave 5: báo cáo sản xuất offline, script demo và 3 sửa lỗi CSS.

Chạy được từ mọi thư mục, không cần `nest`, `matplotlib` hay mạng:
    python -m unittest discover -s giac_so_do/tests -p test_wave5_prod.py
"""
from __future__ import annotations

import base64
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from dataclasses import replace
from datetime import datetime
from pathlib import Path

GOC_GIAC = Path(__file__).resolve().parents[1]
if str(GOC_GIAC) not in sys.path:
    sys.path.insert(0, str(GOC_GIAC))

from giac.doc_rap import ChiTiet
from giac.giac import ViTri
from tests import test_wave3_web as w3  # nhập module, không nhập lớp, để không chạy lại test Wave 3
from web import app as web_app

XSS = "<script>alert(1)</script>"
XSS_DA_ESCAPE = "&lt;script&gt;alert(1)&lt;/script&gt;"
URL_NGOAI = re.compile(r"https?://|(?:src|href)\s*=|url\(\s*['\"]?//|@import", re.I)
SHADOW = {"vai_ai_m": 8.0, "vai_xuong_m": 8.5, "tiet_kiem_vai_m": 0.5, "tiet_kiem_pct": 5.88,
          "hieu_suat_ai_pct": 20.0, "hieu_suat_xuong_pct": 18.8, "chenh_hieu_suat_pp": 1.2,
          "tiet_kiem_dong": 42500, "san_luong_nam": 100000, "tiet_kiem_nam_uoc_tinh_dong": 425000000,
          "ket_luan": "Hệ thống tốt hơn"}
PARETO = {"phuong_an": [
    {"uu_tien": "it_vai", "nhan": "Ít vải nhất", "hop_le": True, "tong_vai_m": 8.0, "dinh_muc_moi_ao_m": 0.8,
     "so_ban": 1, "hieu_suat_tb_pct": 20.0, "tong_chi_phi_dong": 1234567, "chenh_vai_m": 0.0, "chenh_chi_phi_dong": 0},
    {"uu_tien": "it_ban", "hop_le": False}]}
DA_CUON = {"hop_le": True, "tong_vai_m": 80.5, "tong_so_ban": 2, "nhom": [
    {"nhom_id": "N1", "lo_mau": "LOT-A", "kho_vai": 1500, "ton_kho_m": 100, "vai_dung_m": 80.5, "so_ban": 2}]}


class TestBaoCaoSanXuat(w3._CoPhien):
    """`POST /api/export-report`."""

    def xuat(self, **kem: object) -> dict:
        ma, kq = self.goi("/api/export-report", session_id="p1", **kem)
        self.assertEqual(ma, 200, kq)
        return kq

    def test_hop_dong_va_noi_dung(self) -> None:
        kq = self.xuat(shadow=SHADOW, pareto=PARETO, multi_roll=DA_CUON)
        self.assertEqual(set(kq), {"ten_file", "html", "noi_dung_base64", "so_so_do"})
        self.assertEqual((kq["ten_file"], kq["so_so_do"]), ("bao_cao_san_xuat_thu.html", 1))
        self.assertEqual(base64.b64decode(kq["noi_dung_base64"]).decode("utf-8"), kq["html"])
        for chu in ("<svg", "Tổng vải", "Định mức mỗi áo", "Hiệu suất trung bình", "Số bàn cắt", "Tổng chi phí", "VNĐ",
                    "SPLICE #1 · x = 450 mm", "Y-band", "Splice Marks", "Shadow Mode", "Hệ thống tốt hơn",
                    "Pareto: so 3 mục tiêu", "1.234.567", "Không có phương án hợp lệ", "Đa cuộn", "LOT-A",
                    "@media print", 'class="no-print" onclick="window.print()"', "In / Lưu PDF"):
            with self.subTest(chu=chu):
                self.assertIn(chu, kq["html"])
        self.assertRegex(kq["html"], r"SHA-256</dt><dd class=\"ma\">[0-9a-f]{64}</dd>")
        self.assertNotIn("KHÔNG HỢP LỆ", kq["html"])

    def test_offline(self) -> None:
        self.assertIsNone(URL_NGOAI.search(self.xuat(shadow=SHADOW, pareto=PARETO, multi_roll=DA_CUON)["html"]))

    def test_svg_hop_le_du_manh(self) -> None:
        cac_svg = re.findall(r"<svg.*?</svg>", self.xuat()["html"], re.S)
        self.assertEqual(len(cac_svg), 1)
        self.assertEqual(len(ET.fromstring(cac_svg[0]).findall("polygon")), 3)

    def test_vung_loi_vai(self) -> None:
        self.phien.cfg_goc = self.phien.cfg_chay = replace(self.phien.cfg_chay, vung_loi_vai=((420.0, 1000.0, 480.0, 1100.0),))
        noi_dung = self.xuat()["html"]
        svg = re.search(r"<svg.*?</svg>", noi_dung, re.S)
        ET.fromstring(svg.group())
        self.assertIn("<title>Vùng lỗi vải</title>", svg.group())

    def test_khong_gui_kem_thi_khong_co_bang(self) -> None:
        noi_dung = self.xuat(shadow=None, pareto={}, multi_roll=None)["html"]
        for chu in ("<h2>Shadow", "<h2>Pareto", "<h2>Đa cuộn"):
            self.assertNotIn(chu, noi_dung)

    def test_chong_xss(self) -> None:
        """Payload đặt ở tên rập, tên mảnh và mọi ghi chú trình duyệt gửi lên."""
        self.phien.ten_rap = XSS
        self.phien.rap_cat = {"M": [ChiTiet(XSS, "M", w3._chu_nhat(400, 300), 1)]}
        self.phien.cfg_goc = self.phien.cfg_chay
        self.phien.da_giac = {(1,): w3.SoDo(ty_le=(1,), dai=400.0, hieu_suat=0.2, vi_tri=(ViTri(f"{XSS}|M", 0.0, 0.0, 0.0),))}
        kq = self.xuat(
            shadow={**SHADOW, "ket_luan": XSS, "vai_xuong_m": XSS},
            pareto={"phuong_an": [{**PARETO["phuong_an"][0], "nhan": XSS, "so_ban": XSS}, {"nhan": XSS, "hop_le": False}]},
            multi_roll={"hop_le": False, "loi": [XSS], "nhom": [{"nhom_id": XSS, "lo_mau": XSS, "kho_vai": XSS}]})
        self.assertNotIn("<script", kq["html"].lower())
        self.assertGreaterEqual(kq["html"].count(XSS_DA_ESCAPE), 8)
        self.assertRegex(kq["ten_file"], r"^bao_cao_san_xuat_[a-z0-9_]+\.html$")

    def test_du_lieu_kem_la_khong_lam_sap(self) -> None:
        la = {"phuong_an": "x", "nhom": [1, None], "loi": 5, "vai_ai_m": [1], "tong_vai_m": {}}
        self.assertIn("<svg", self.xuat(shadow=la, pareto=la, multi_roll=la)["html"])

    def test_so_do_chong_manh_bi_danh_dau(self) -> None:
        self.phien.da_giac = {(1,): w3._so_do((w3.VI_TRI[0], ViTri("TAY|M", 0.0, 100.0, 0.0), w3.VI_TRI[2]))}
        noi_dung = self.xuat()["html"]
        self.assertIn("KHÔNG HỢP LỆ: không đưa bản này xuống xưởng cắt", noi_dung)
        self.assertIn("KHÔNG ĐẠT", noi_dung)

    def test_dau_vao_sai(self) -> None:
        for body, ma_dung in (({}, 400), ({"session_id": 5}, 400), ({"session_id": "khong-co"}, 404),
                              ({"session_id": "p1", "shadow": [1]}, 400), ({"session_id": "p1", "pareto": "x"}, 400),
                              ({"session_id": "p1", "multi_roll": 1}, 400)):
            with self.subTest(body=body):
                ma, kq = self.goi("/api/export-report", **body)
                self.assertEqual(ma, ma_dung, kq)

    def test_thoi_diem_va_ten_file(self) -> None:
        erp = {"hop_le": True, "loi": [], "tong_vai_m": 1.0, "dinh_muc_moi_ao_m": 1.0, "hieu_suat_tb_pct": 80.0,
               "so_ban": 1, "tong_chi_phi_dong": 1000, "tong_ao_dat": 1, "tong_ao_cat": 1}
        noi_dung = web_app.tao_bao_cao_html("a", self.phien.cfg_chay, erp, [], thoi_diem=datetime(2026, 12, 25, 8, 30))
        self.assertIn("25/12/2026 08:30:00", noi_dung)
        self.assertEqual([web_app._slug(t) for t in ("Áo đầm 01", "../../etc", "***")], ["ao_dam_01", "etc", "rap"])


class TestGoiDemo(unittest.TestCase):
    """Script khởi động và giao diện."""

    @staticmethod
    def _doc(duong_dan: str) -> str:
        return (GOC_GIAC / duong_dan).read_text(encoding="utf-8")

    def test_chay_demo_sh(self) -> None:
        subprocess.run(["sh", "-n", str(GOC_GIAC / "scripts" / "chay_demo.sh")], check=True)
        chu = self._doc("scripts/chay_demo.sh")
        for doan in ("set -e", "solver_cpp/build.sh", "uv sync", "PORT:-8765", "exec .venv/bin/python -m web --host 127.0.0.1"):
            self.assertIn(doan, chu)

    def test_chay_demo_bao_loi_khi_thieu_venv(self) -> None:
        with tempfile.TemporaryDirectory() as tam:
            (Path(tam) / "scripts").mkdir()
            shutil.copy(GOC_GIAC / "scripts" / "chay_demo.sh", Path(tam) / "scripts")
            ra = subprocess.run(["sh", str(Path(tam) / "scripts" / "chay_demo.sh")], capture_output=True, text=True, timeout=10)
        self.assertEqual(ra.returncode, 1)
        self.assertIn("uv sync", ra.stderr)

    def test_buoc_demo_dung_ten_nut(self) -> None:
        """Tên nút nhắc trong script phải có thật trên giao diện."""
        trang, script = (self._doc(f) for f in ("web/static/index.html", "scripts/chay_demo.sh"))
        for nut in ("Demo sọc + lỗi", "Khóa mảnh", "Giác phần còn lại", "Nén chặt (SS-Opt)", "Điểm nối vải",
                    "So 3 mục tiêu (Pareto)", "Đối chứng với xưởng", "Xuất báo cáo SX"):
            with self.subTest(nut=nut):
                for chu in (trang, script):
                    self.assertIn(nut, chu)

    def test_css(self) -> None:
        css = self._doc("web/static/style.css")
        # Chỉ phần thẻ cuộn, nút Chạy nằm ngoài vùng cuộn nên không che ô nhập nào
        self.assertRegex(css, r"\.panel-left form > \[data-nguon\]\s*\{[^}]*min-height: 0;[^}]*overflow-y: auto;")
        self.assertRegex(css, r"\.sticky-actions\s*\{[^}]*flex-shrink: 0;")
        self.assertRegex(css, r"#pareto-body td:first-child\s*\{[^}]*white-space: nowrap;[^}]*min-width: 132px;")
        self.assertRegex(css[css.index("@media (max-width: 480px)"):], r"\.svg-viewport\s*\{[^}]*min-height: 180px;")

    def test_nut_xuat_bao_cao(self) -> None:
        self.assertEqual(self._doc("web/static/index.html").count('id="btn-export-report"'), 1)
        js = self._doc("web/static/app.js")
        for doan in ('$("btn-export-report")', "/api/export-report", "lastShadow", "lastPareto", "lastMultiRoll"):
            self.assertIn(doan, js)


if __name__ == "__main__":
    unittest.main()
