"""Kiểm thử Wave 3 (phần Web): pin-renest, optimize-marker, pareto, phân tích sơ đồ và giao diện.

Chạy (trong `giac_so_do/`):
    .venv/bin/python -m unittest tests.test_wave3_web -v
Phiên được dựng tay và các hàm của `giac.phan_tich` / `chay_pareto_ba_muc_tieu` được giả lập,
nên bộ test không cần binary `nest` và vẫn chạy được sau khi ghép với phần lõi.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import unittest
from html.parser import HTMLParser
from types import SimpleNamespace
from typing import Any
from unittest import mock

import giac.erp
from giac.cau_hinh import CHE_DO_CANH_SOI, CauHinh
from giac.doc_rap import ChiTiet
from giac.giac import SoDo, ViTri
from tests.test_wave2 import JSC, STATIC, _HandlerBoNho
from web import app as web_app


def _chu_nhat(rong: float, cao: float) -> tuple[tuple[float, float], ...]:
    return ((0.0, 0.0), (rong, 0.0), (rong, cao), (0.0, cao))


RAP = {"M": [ChiTiet("THAN", "M", _chu_nhat(400, 300), 1), ChiTiet("TAY", "M", _chu_nhat(300, 200), 2)]}
VI_TRI = (ViTri("THAN|M", 0.0, 0.0, 0.0), ViTri("TAY|M", 0.0, 500.0, 0.0), ViTri("TAY|M", 0.0, 500.0, 250.0))
# Hai tay áo dịch sát thân: hợp lệ và ngắn hơn 95 mm
VI_TRI_CHAT = (VI_TRI[0], ViTri("TAY|M", 0.0, 405.0, 0.0), ViTri("TAY|M", 0.0, 405.0, 250.0))


def _so_do(vi_tri: tuple[ViTri, ...]) -> SoDo:
    dai = max(v.tx + (400.0 if v.ma == "THAN|M" else 300.0) for v in vi_tri)
    return SoDo(ty_le=(1,), dai=dai, hieu_suat=240_000.0 / (dai * 1500.0), vi_tri=vi_tri)


def _gui(vi_tri: tuple[ViTri, ...] = VI_TRI) -> list[dict[str, Any]]:
    return [{"ma": v.ma, "goc": v.goc, "tx": v.tx, "ty": v.ty} for v in vi_tri]


NOI_VAI = {"dai_mm": 800.0, "so_goi_y": 1, "goi_y": [
    {"thu_tu": 1, "x_noi_mm": 450.0, "x_trai_mm": 400.0, "x_phai_mm": 500.0, "do_rong_goi_mm": 100.0,
     "so_manh_cat_qua": 0, "danh_sach_manh": [], "sach_hoan_toan": True}]}
LECH_MAU = {"kho_vai_mm": 1500.0, "nguong_canh_bao_pct": 40.0, "co_canh_bao": False, "so_size_canh_bao": 0,
            "muc_do_tong": "TOT", "theo_size": []}


class _CoPhien(unittest.TestCase):
    """Mỗi test có một phiên mới với sơ đồ ba mảnh hợp lệ."""

    def setUp(self) -> None:
        cfg = CauHinh(don_hang={"M": 10}, kho_vai=1500.0)
        self.phien = web_app.PhienLamViec(
            session_id="p1", ten_rap="thu", rap_cat=RAP, cfg_goc=cfg, cfg_chay=cfg, uu_tien="re_nhat",
            ke_hoach={(1,): (10, 1)}, da_giac={(1,): _so_do(VI_TRI)}, ds_ty_le=[(1,)],
            so_do_goc={(1,): _so_do(VI_TRI)})
        self.server = SimpleNamespace(kho_phien=web_app.KhoPhien(), quiet=True)
        self.server.kho_phien.luu(self.phien)
        self.loi_giac = SimpleNamespace(
            tinh_vung_noi_vai=mock.Mock(return_value=NOI_VAI),
            kiem_lech_mau_ngang_kho=mock.Mock(return_value=LECH_MAU),
            giac_phan_con_lai=mock.Mock(return_value=_so_do(VI_TRI_CHAT)),
            nen_chat_so_do=mock.Mock(return_value=_so_do(VI_TRI_CHAT)))
        self._gan_module(self.loi_giac)

    def _gan_module(self, mod: Any) -> None:
        """Thay `giac.phan_tich`; `None` nghĩa là module chưa có."""
        va = mock.patch.dict(sys.modules, {"giac.phan_tich": mod})
        va.start()
        self.addCleanup(va.stop)

    def goi(self, path: str, **body: Any) -> tuple[int, Any]:
        h = _HandlerBoNho(self.server, path, body)
        h.do_POST()
        dau, than = h.wfile.getvalue().split(b"\r\n\r\n", 1)
        return int(dau.split()[1]), json.loads(than)

    def sua(self, path: str, **doi: Any) -> tuple[int, Any]:
        """Gọi API sửa sơ đồ với dữ liệu đúng, `doi` ghi đè từng trường (giá trị `...` là bỏ trường)."""
        body = {"session_id": "p1", "so_do_index": 0, "vi_tri": _gui(), "chi_so_khoa": [0], **doi}
        return self.goi(path, **{k: v for k, v in body.items() if v is not ...})


class TestSuaSoDo(_CoPhien):
    """`/api/pin-renest` và `/api/optimize-marker`."""

    def test_pin_renest(self) -> None:
        ma, kq = self.sua("/api/pin-renest", chi_so_khoa=[0, 0], giay=2)
        self.assertEqual(ma, 200, kq)
        self.assertLessEqual({"so_do", "erp", "so_manh_khoa", "thoi_gian_giay"}, set(kq))
        self.assertEqual((kq["so_manh_khoa"], kq["chi_so_khoa"]), (1, [0]))
        self.assertTrue(kq["so_do"]["hop_le"], kq["so_do"]["loi"])
        self.assertAlmostEqual(kq["so_do"]["dai_mm"], 705.0)
        # Đúng hợp đồng: (rap_cat, ty_le, vi_tri, chi_so_khoa, cfg, *, giay)
        goi = self.loi_giac.giac_phan_con_lai.call_args
        self.assertEqual((goi.args[1], tuple(goi.args[2]), list(goi.args[3])), ((1,), VI_TRI, [0]))
        self.assertEqual(goi.kwargs, {"giay": 2.0})
        self.assertEqual(self.phien.da_giac[(1,)].vi_tri, VI_TRI_CHAT)

    def test_pin_renest_doi_thu_tu_manh(self) -> None:
        """Bộ giác trả mảnh theo thứ tự khác: chỉ số khóa phải đi theo mảnh."""
        self.loi_giac.giac_phan_con_lai.return_value = _so_do(VI_TRI_CHAT[1:] + VI_TRI_CHAT[:1])
        ma, kq = self.sua("/api/pin-renest")
        self.assertEqual((ma, kq.get("chi_so_khoa")), (200, [2]), kq)

    def test_pin_renest_manh_khoa_bi_doi(self) -> None:
        ma, kq = self.sua("/api/pin-renest", chi_so_khoa=[1])
        self.assertEqual(ma, 422, kq)
        self.assertEqual(self.phien.da_giac[(1,)].vi_tri, VI_TRI)

    def test_optimize_marker(self) -> None:
        ma, kq = self.sua("/api/optimize-marker", chi_so_khoa=...)
        self.assertEqual(ma, 200, kq)
        self.assertEqual((kq["dai_truoc_mm"], kq["dai_sau_mm"], kq["rut_ngan_mm"]), (800.0, 705.0, 95.0))
        self.assertLessEqual({"so_do", "erp", "thoi_gian_giay"}, set(kq))
        self.assertEqual(self.loi_giac.nen_chat_so_do.call_args.kwargs, {"giay": None})
        self.assertEqual(self.phien.da_giac[(1,)].vi_tri, VI_TRI_CHAT)

    def test_optimize_khong_lam_dai_them(self) -> None:
        self.loi_giac.nen_chat_so_do.return_value = _so_do(VI_TRI)
        ma, kq = self.sua("/api/optimize-marker", vi_tri=_gui(VI_TRI_CHAT))
        self.assertEqual((ma, kq["dai_sau_mm"], kq["rut_ngan_mm"]), (200, 705.0, 0.0))

    def test_ket_qua_chong_manh_bi_tu_choi(self) -> None:
        """Bộ kiểm khe thật phải chặn sơ đồ chồng mảnh, phiên giữ nguyên."""
        chong = _so_do((VI_TRI[0], ViTri("TAY|M", 0.0, 100.0, 0.0), VI_TRI[2]))
        self.loi_giac.giac_phan_con_lai.return_value = self.loi_giac.nen_chat_so_do.return_value = chong
        for path in ("/api/pin-renest", "/api/optimize-marker"):
            with self.subTest(path=path):
                ma, kq = self.sua(path)
                self.assertEqual(ma, 422, kq)
                self.assertEqual(self.phien.da_giac[(1,)].vi_tri, VI_TRI)

    def test_dau_vao_sai(self) -> None:
        chung = [
            ({"session_id": ...}, 400), ({"session_id": "khong-co"}, 404),
            ({"so_do_index": 9}, 404), ({"so_do_index": "0"}, 400),
            ({"vi_tri": ...}, 400), ({"vi_tri": []}, 400), ({"vi_tri": _gui()[:2]}, 400),
            ({"vi_tri": _gui()[:2] + _gui()[:1]}, 400),
            ({"vi_tri": _gui()[:2] + [{"ma": "LA|M", "goc": 0, "tx": 0, "ty": 0}]}, 400),
            ({"giay": 0.1}, 400), ({"giay": 61}, 400), ({"giay": "5"}, 400), ({"giay": True}, 400),
            ({"giay": float("nan")}, 400), ({"giay": float("inf")}, 400),
        ]
        rieng = [({"chi_so_khoa": v}, 400) for v in (..., None, "0", {"0": 1}, [3], [-1], [0.0], [True], ["0"])]
        for path, ds in (("/api/pin-renest", chung + rieng), ("/api/optimize-marker", chung)):
            for doi, mong in ds:
                with self.subTest(path=path, doi=doi):
                    ma, kq = self.sua(path, **doi)
                    self.assertEqual(ma, mong, kq)
                    self.assertTrue(kq["loi"])
        self.loi_giac.giac_phan_con_lai.assert_not_called()
        self.loi_giac.nen_chat_so_do.assert_not_called()

    def test_loi_tu_bo_giac(self) -> None:
        for loi, mong in ((ValueError("sai"), 400), (RuntimeError("nest hỏng"), 422)):
            with self.subTest(loi=loi):
                self.loi_giac.nen_chat_so_do.side_effect = loi
                self.assertEqual(self.sua("/api/optimize-marker")[0], mong)

    def test_chua_co_module(self) -> None:
        self._gan_module(None)
        for path in ("/api/pin-renest", "/api/optimize-marker"):
            ma, kq = self.sua(path)
            self.assertEqual(ma, 501, kq)
            self.assertIn("giac.phan_tich", kq["loi"])


class TestPhanTich(_CoPhien):
    """Khóa `phan_tich` gắn vào sơ đồ."""

    def recheck(self) -> dict[str, Any]:
        ma, kq = self.goi("/api/recheck", session_id="p1", so_do_index=0, vi_tri=_gui())
        self.assertEqual(ma, 200, kq)
        return kq

    def test_gan_vao_so_do(self) -> None:
        self.assertEqual(self.recheck()["phan_tich"], {"noi_vai": NOI_VAI, "lech_mau_y": LECH_MAU})
        hinh_dat, dai, kho = self.loi_giac.tinh_vung_noi_vai.call_args.args
        self.assertEqual((hinh_dat[1][0], tuple(hinh_dat[1][1][0]), dai, kho), ("TAY|M", (500.0, 0.0), 800.0, 1500.0))
        self.assertEqual(self.sua("/api/pin-renest")[1]["so_do"]["phan_tich"]["noi_vai"], NOI_VAI)

    def test_chua_co_module(self) -> None:
        self._gan_module(None)
        self.assertEqual(self.recheck()["phan_tich"], {"noi_vai": None, "lech_mau_y": None})

    def test_phan_tich_loi_khong_lam_hong_so_do(self) -> None:
        self.loi_giac.kiem_lech_mau_ngang_kho.side_effect = ValueError("hỏng")
        kq = self.recheck()
        self.assertTrue(kq["hop_le"])
        self.assertIn("hỏng", kq["phan_tich"]["loi"])


class TestPareto(_CoPhien):
    """`/api/pareto`."""

    DON = {"preset": "rap_mau", "don_hang": {"M": 10}}
    KQ = {"thoi_gian_giay": 1.5, "phuong_an": [{"uu_tien": u} for u in ("it_vai", "re_nhat", "it_ban")]}

    def setUp(self) -> None:
        super().setUp()
        va = mock.patch.object(web_app, "_doc_rap_tu_yeu_cau", return_value=(RAP, "thu"))
        va.start()
        self.addCleanup(va.stop)

    def _gan_pareto(self, ham: Any) -> Any:
        va = mock.patch.object(giac.erp, "chay_pareto_ba_muc_tieu", ham, create=True)
        va.start()
        self.addCleanup(va.stop)
        return ham

    def test_ba_phuong_an(self) -> None:
        ham = self._gan_pareto(mock.Mock(return_value=self.KQ))
        for gui, nhan in (({}, None), ({"giay_moi_muc_tieu": 15}, 15.0)):
            ma, kq = self.goi("/api/pareto", **self.DON, **gui)
            self.assertEqual(ma, 200, kq)
            self.assertEqual([p["uu_tien"] for p in kq["phuong_an"]], ["it_vai", "re_nhat", "it_ban"])
            self.assertEqual(ham.call_args.kwargs, {"giay_moi_muc_tieu": nhan})
            self.assertEqual(ham.call_args.args[1].don_hang, {"M": 10})

    def test_dau_vao_sai(self) -> None:
        ham = self._gan_pareto(mock.Mock(return_value=self.KQ))
        for doi in ({"giay_moi_muc_tieu": 15.1}, {"giay_moi_muc_tieu": 0}, {"giay_moi_muc_tieu": "9"},
                    {"giay_moi_muc_tieu": float("nan")}, {"don_hang": {}}, {"che_do_canh_soi": "la"}):
            with self.subTest(doi=doi):
                ma, kq = self.goi("/api/pareto", **{**self.DON, **doi})
                self.assertEqual(ma, 400, kq)
        ham.assert_not_called()

    def test_chua_co_ham(self) -> None:
        self._gan_pareto(None)
        self.assertEqual(self.goi("/api/pareto", **self.DON)[0], 501)


class _CayId(HTMLParser):
    """Ghi lại các phần tử có id kèm thuộc tính, và id của mọi phần tử cha."""

    DON_LE = {"input", "br", "hr", "img", "meta", "link", "col", "path", "line", "rect", "circle", "polyline", "polygon"}

    def __init__(self, html: str) -> None:
        super().__init__()
        self.ngan: list[tuple[str, str]] = []
        self.id: dict[str, dict[str, str]] = {}
        self.cha: dict[str, list[str]] = {}
        self.trung: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tt = {k: v or "" for k, v in attrs}
        if "id" in tt:
            if tt["id"] in self.id:
                self.trung.append(tt["id"])
            self.id[tt["id"]] = {**tt, "_tag": tag}
            self.cha[tt["id"]] = [x for _, x in self.ngan]
        if tag not in self.DON_LE:
            self.ngan.append((tag, tt.get("id") or tt.get("class", "")))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in self.DON_LE:
            self.ngan.pop()

    def handle_endtag(self, tag: str) -> None:
        while self.ngan and self.ngan.pop()[0] != tag:
            pass


class TestGiaoDien(unittest.TestCase):
    """Ràng buộc tĩnh và hành vi JS."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.html, cls.js, cls.css = ((STATIC / t).read_text(encoding="utf-8")
                                     for t in ("index.html", "app.js", "style.css"))
        cls.cay = _CayId(cls.html)

    def test_rang_buoc_cu(self) -> None:
        self.assertEqual(self.html.count('<div class="toolbar">'), 1)
        for dau, cuoi in (("  const PRESET_DA_MA_VAI", "  function boFileDxf"),
                          ("  function nhomCungPha", "  function dangSnap")):
            self.assertLess(self.js.index(dau), self.js.index(cuoi))
        self.assertEqual(set(re.findall(r'\$\("([\w-]+)"\)', self.js)) - set(self.cay.id), set())
        self.assertEqual(self.cay.trung, [])

    def test_khong_dung_mang_ngoai(self) -> None:
        for ten, nd in (("html", self.html), ("js", self.js), ("css", self.css)):
            with self.subTest(ten=ten):
                self.assertEqual(set(re.findall(r"https?://[^\s\"'`)<]+", nd)) - {"http://www.w3.org/2000/svg"}, set())
                self.assertNotRegex(nd, r"""(?:src|href)=["']//|url\(["']?//|@import""")

    def test_phan_tu_moi(self) -> None:
        for ma_id in ("btn-pin-piece", "btn-pin-renest", "btn-optimize-marker", "show-splice"):
            self.assertIn("toolbar", self.cay.cha[ma_id])
            self.assertIn("disabled", self.cay.id[ma_id])
        self.assertNotIn("checked", self.cay.id["show-splice"])
        self.assertIn("marker-meta", self.cay.cha["meta-yband"])
        self.assertIn("shadow-result", self.cay.cha["shadow-bars"])
        self.assertIn("pareto-card", self.cay.cha["pareto-body"])
        self.assertIn("hidden", self.cay.id["pareto-card"]["class"].split())
        self.assertLessEqual({"btn-block", "btn-xs", "btn-secondary"}, set(self.cay.id["btn-pareto"]["class"].split()))

    def test_che_do_canh_soi(self) -> None:
        chon = self.html[self.html.index('id="che-do-canh-soi"'):]
        gia_tri = set(re.findall(r'<option value="(\w+)"', chon[:chon.index("</select>")]))
        self.assertLessEqual({"bon_chieu", "tu_do", *CHE_DO_CANH_SOI}, gia_tri)

    def test_nut_doi_chu_khong_chua_svg(self) -> None:
        """Nút bị gán textContent mà có <svg> con thì biểu tượng sẽ mất."""
        for ma_id in ("btn-pin-piece", "btn-pareto"):
            nut = self.html[self.html.index(f'id="{ma_id}"'):]
            self.assertNotIn("<svg", nut[:nut.index("</button>")])

    def test_css(self) -> None:
        for lop in (".badge-warn", ".piece-group.pinned .piece-poly", ".splice-line", ".splice-band", ".shadow-bar-fill"):
            self.assertIn(lop, self.css)

    @unittest.skipUnless(os.path.exists(JSC), "không có JavaScriptCore")
    def test_cu_phap_js(self) -> None:
        ra = subprocess.run([JSC, "-e", f"checkSyntax({json.dumps(str(STATIC / 'app.js'))}); print('ok');"],
                            capture_output=True, text=True, timeout=30)
        self.assertEqual((ra.returncode, ra.stdout.strip()), (0, "ok"), ra.stdout + ra.stderr)

    def _chay_js(self, dau: str, cuoi: str, thu: str) -> Any:
        """Chạy một đoạn thật của app.js trong jsc với trang giả lập tối thiểu."""
        nen = """
        const phanTu = {}, goiDi = [];
        const $ = (id) => phanTu[id] || (phanTu[id] = {disabled: false, className: "", textContent: "",
          setAttribute(k, v) { this[k] = v; }, removeAttribute(k) { delete this[k]; }});
        const fmtNum = (v, n) => Number(v).toFixed(n);
        const sd = {dai_mm: 800, chi_tiet: [{ma: "A|M", goc: 0, tx: 0, ty: 0, vertices: [1]}, {ma: "B|M", goc: 0, tx: 5, ty: 0}]};
        const state = {soDoList: [sd], activeIndex: 0, sessionId: "p1", selectedPieceIdx: 1, recheckSeq: 3, markerBusy: false};
        const activeSoDo = () => state.soDoList[state.activeIndex];
        const renderSVG = () => {}, renderAll = () => {}, updateToolbarButtons = () => {}, loadCncPath = () => {};
        let traLoi;
        const fetch = async (url, o) => { goiDi.push([url, JSON.parse(o.body), state.markerBusy]); return traLoi; };
        """
        doan = self.js[self.js.index(dau):self.js.index(cuoi)]
        ra = subprocess.run([JSC, "-e", nen + doan + thu], capture_output=True, text=True, timeout=30)
        self.assertEqual(ra.returncode, 0, ra.stdout + ra.stderr)
        return json.loads(ra.stdout)

    @unittest.skipUnless(os.path.exists(JSC), "không có JavaScriptCore")
    def test_thanh_doi_chung_dung_ty_le(self) -> None:
        kq = self._chay_js("  function tinhThanhDoiChung", "  function renderShadowBars", """
        print(JSON.stringify([
          tinhThanhDoiChung({tong_vai_xuong_m: 200, tong_vai_he_thong_m: 150}),
          tinhThanhDoiChung({vai_xuong_m: 100, vai_ai_m: 125}),
          tinhThanhDoiChung({hieu_suat_xuong_pct: 80, hieu_suat_ai_pct: 88}),
          tinhThanhDoiChung({hieu_suat_ai_pct: 88})].map((ds) => ds.map((t) => t.pct))));
        """)
        self.assertEqual(kq, [[100, 75], [80, 100], [100, 90.91], []])

    @unittest.skipUnless(os.path.exists(JSC), "không có JavaScriptCore")
    def test_bang_chi_tieu_cua_de(self) -> None:
        """Hai sơ đồ khổ 1000 mm; số mong đợi tính tay theo mục 3.2 của đề."""
        kq = self._chay_js("  function dienTichDaGiac", "  function renderKeHoach", """
        const o = (size, r, c) => ({size, hinh_goc: [[0, 0], [r, 0], [r, c], [0, c]]});
        print(JSON.stringify(tinhChiTieu([
          {kho_vai: 1000, dai_mm: 1000, lop: 10, ban: 2, ty_le: {S: 1, M: 1}, chi_tiet: [o("S", 500, 400), o("M", 500, 1200)]},
          {kho_vai: 1000, dai_mm: 500, lop: 4, ban: 1, ty_le: {S: 1, M: 0}, chi_tiet: [o("S", 500, 400)]}])));
        """)
        # Vải: 10 x 1 m + 4 x 0,5 m = 12 m; chi tiết chiếm 10 x 0,8 + 4 x 0,2 = 8,8 m; 24 sản phẩm
        dinh_muc = kq.pop("dinh_muc_co_m")
        mong = {"so_so_do": 2, "so_ban": 3, "tong_vai_m": 12, "vai_thua_m": 3.2, "hieu_suat_pct": 100 * 8.8 / 12, "dinh_muc_m": 0.5}
        self.assertEqual(kq.keys(), mong.keys())
        for k, v in mong.items():
            self.assertAlmostEqual(kq[k], v, msg=k)
        self.assertAlmostEqual(dinh_muc["S"], (10 * 0.25 + 4 * 0.5) / 14)
        self.assertAlmostEqual(dinh_muc["M"], 0.75)

    @unittest.skipUnless(os.path.exists(JSC), "không có JavaScriptCore")
    def test_sua_so_bo_can_cat(self) -> None:
        """Sửa số bộ từng cỡ sau khi mở file: gửi số mới, nói rõ khác đề gốc, ô sai thì báo chứ không chạy bằng số cũ."""
        kq = self._chay_js("  function docDon", "  // Bảng đơn hàng chỉ dựng khi mở file", """
        const O_GIOI_HAN = {}, laDeXuat = () => true;
        const cl = () => ({toggle(_, an) { this.an = an; }});
        phanTu["de-don-da-sua"] = {classList: cl()};
        const o = (co, value) => ({value, dataset: {co}, validity: {badInput: false}});
        const bang = [o("S", "30"), o("M", "40")];
        phanTu["de-tom-tat"] = {querySelectorAll: () => bang};
        phanTu["de-huong"] = {value: "moi_bo"}; phanTu["de-giay"] = phanTu["de-lan"] = {value: "1"};
        const goc = {W: 1500, order: {S: 30, M: 40}, pieces: []};
        Object.assign(state, {de: goc, deTen: "x.json", donGoc: {S: 30, M: 40}, viec: "ca_don"});
        const ra = [];
        const gui = () => { doiDon(docDon()); const p = payloadTuDe();
          ra.push([p.de.order, p.ten_file, $("de-don-da-sua").classList.an, $("de-don-da-sua-chu").textContent]); };
        gui();
        bang[0].value = "35"; bang[1].value = "0"; gui();
        bang[0].value = ""; bang[1].value = "40"; gui();
        for (const sai of ["1.5", "-1"]) { bang[0].value = sai; try { payloadTuDe(); ra.push("lọt"); } catch (e) { ra.push(e.message); } }
        ra.push(goc.order);
        print(JSON.stringify(ra));
        """)
        self.assertEqual(kq[0], [{"S": 30, "M": 40}, "x.json", True, ""])
        self.assertEqual(kq[1][:3], [{"S": 35, "M": 0}, "x (đã sửa số bộ).json", False])
        self.assertIn("S 30 → 35, M 40 → 0", kq[1][3])
        self.assertIn("không khớp đơn hàng của đề gốc", kq[1][3])
        self.assertEqual(kq[2], kq[0])
        self.assertEqual(kq[3:5], ["Số bộ cần cắt của cỡ S phải là số nguyên từ 0 trở lên."] * 2)
        self.assertEqual(kq[5], {"S": 30, "M": 40})  # không sửa vào nội dung file đã đọc

    def test_moi_o_nhap_va_nut_deu_co_ghi_chu(self) -> None:
        """Di chuột vào ô nhập, nút hay phần nào của trang cũng phải có ghi chú, kể cả ghi chú đặt ở khung bao ngoài."""
        thieu, chong = [], []

        class Doc(HTMLParser):
            def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
                a = dict(attrs)
                co = bool((a.get("data-chu-thich") or "").strip()) or (chong[-1][1] if chong else False)
                if tag in ("input", "select", "textarea", "button", "summary") and a.get("type") != "hidden" and not co:
                    thieu.append(a.get("id") or f"{tag} dòng {self.getpos()[0]}")
                if tag not in ("input", "meta", "link", "br", "hr", "img"):
                    chong.append((tag, co))

            def handle_endtag(self, tag: str) -> None:
                while chong and chong.pop()[0] != tag:
                    pass

        Doc(convert_charrefs=True).feed(self.html)
        self.assertEqual(thieu, [])

    @unittest.skipUnless(os.path.exists(JSC), "không có JavaScriptCore")
    def test_khoa_manh_va_giac_lai(self) -> None:
        kq = self._chay_js("  // --- Khóa mảnh, giác phần còn lại", "  // --- Phân tích sơ đồ", """
        const ra = [];
        togglePinSelected(); ra.push([...sd.khoa], duocSuaTay(sd, 1), duocSuaTay(sd, 0));
        const moi = {dai_mm: 705, chi_tiet: []};
        traLoi = {ok: true, json: async () => ({so_do: moi, erp: {x: 1}, so_manh_khoa: 1, chi_so_khoa: [0], thoi_gian_giay: 1})};
        (async () => {
          await suaSoDoTrenServer($("btn-pin-renest"), "/api/pin-renest", {chi_so_khoa: [...sd.khoa]}, "", (d) => "xong " + d.so_manh_khoa);
          ra.push(goiDi[0], state.soDoList[0] === moi, [...moi.khoa], state.recheckSeq, state.markerBusy, $("cnc-status").textContent);
          traLoi = {ok: false, status: 422, json: async () => ({loi: "chồng mảnh"})};
          await suaSoDoTrenServer($("btn-optimize-marker"), "/api/optimize-marker", {}, "", () => "");
          ra.push(state.soDoList[0] === moi, state.markerBusy, $("cnc-status").className, $("cnc-status").textContent);
          print(JSON.stringify(ra));
        })().catch((e) => print(JSON.stringify("" + e)));
        """)
        gui = {"session_id": "p1", "so_do_index": 0, "chi_so_khoa": [1],
               "vi_tri": [{"ma": "A|M", "goc": 0, "tx": 0, "ty": 0}, {"ma": "B|M", "goc": 0, "tx": 5, "ty": 0}]}
        self.assertEqual(kq, [[1], False, True,
                              ["/api/pin-renest", gui, True], True, [0], 4, False, "xong 1",
                              True, False, "alert alert-danger", "chồng mảnh"])


if __name__ == "__main__":
    unittest.main()
