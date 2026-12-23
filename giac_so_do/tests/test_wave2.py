"""Kiểm thử Wave 2: vùng lỗi & canh sọc E2E, đồng bộ đa mã vải, đường CNC và Web UI.

Chạy (trong `giac_so_do/`):
    .venv/bin/python -m unittest tests/test_wave2.py -v
Đặt WAVE2_SKIP_CPP_E2E=1 khi binary `nest` chưa hỗ trợ `defects`/`pattern_repeat`.
"""
from __future__ import annotations

import io
import json
import math
import os
import re
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import ezdxf

from giac.cau_hinh import CauHinh
from giac.doc_rap import ChiTiet, doc_rap, tach_rap_theo_ma_vai
from giac.giac import SoDo, ViTri, bai_toan, dinh_dat, hinh_theo_ma
from giac.kiem_tra import kiem_canh_soc, kiem_so_do, kiem_tra, kiem_vung_loi_vai
from giac.quy_tac import DUOI_180, KHE_DOAN, ap_dung_do_co, giac_co_quy_tac, vung_loi_cuc_bo
from giac.rap_mau import tao_rap_mau_san_xuat
from giac.vong_lap import toi_uu_da_ma_vai
from giac.xuat import so_sanh_lo_trinh_cnc, xuat, xuat_iso_cut
from web import app as web_app

STATIC = Path(web_app.__file__).parent / "static"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
CAN_NEST_WAVE2 = unittest.skipIf(os.environ.get("WAVE2_SKIP_CPP_E2E") == "1",
                                 "chờ binary nest Wave 2 (defects/pattern_repeat)")


def chu_nhat(ten: str, size: str, dai: float, cao: float, so_luong: int = 1, ma_vai: str = "CHINH") -> ChiTiet:
    """Chi tiết chữ nhật dai × cao, góc ở (0, 0)."""
    return ChiTiet(ten, size, ((0.0, 0.0), (dai, 0.0), (dai, cao), (0.0, cao)), so_luong, ma_vai=ma_vai)


def rap_nho(*sizes: str) -> dict[str, list[ChiTiet]]:
    """Ba chi tiết A, B, C mỗi size; size sau to hơn size trước 20 mm."""
    return {s: [chu_nhat("A", s, 300 + 20 * k, 200), chu_nhat("B", s, 250 + 20 * k, 180), chu_nhat("C", s, 120, 80)]
            for k, s in enumerate(sizes)}


def cfg_nho(*sizes: str, **kw: Any) -> CauHinh:
    return CauHinh(don_hang={s: 10 for s in sizes}, **{"giay_moi_so_do": 2, **kw})


def giac_gia(x_dau: float = 0.0, goi: list | None = None):
    """Hàm giác giả: xếp một hàng theo x từ `x_dau`, ghi lại (tỷ lệ, cfg) mỗi lần gọi vào `goi`."""
    def ham(rap, ty_le, cfg, *_a, **_k) -> SoDo:
        if goi is not None:
            goi.append((ty_le, cfg))
        x, vi_tri = x_dau, []
        for s, n in zip(cfg.sizes, ty_le):
            for ct in (rap[s] if n else ()):
                for _ in range(n * ct.so_luong):
                    x0, x1 = min(p[0] for p in ct.hinh), max(p[0] for p in ct.hinh)
                    vi_tri.append(ViTri(ct.ma, 0.0, x - x0, -min(p[1] for p in ct.hinh)))
                    x += x1 - x0 + 2.0
        return SoDo(ty_le, x - 2.0, 0.5, tuple(vi_tri))
    return ham


class TestHopDongJson(unittest.TestCase):
    """Nhóm 1: đề JSON gửi xuống nest và các quy tắc Python."""

    def test_tat_quy_tac_khong_ghi_truong_moi(self) -> None:
        rap = rap_nho("S", "M")
        nhom = (("A", "B"),)
        for kw in ({}, {"nhom_canh_soc": nhom}, {"chu_ky_soc_x": 40.0}):
            with self.subTest(kw=kw):
                de = bai_toan(rap, (1, 1), cfg_nho("S", "M", **kw))
                self.assertEqual(set(de), {"L", "W", "objective", "demands", "pieces"})
                for p in de["pieces"]:
                    self.assertEqual(set(p), {"id", "quantity", "vertices"})

    def test_defects(self) -> None:
        de = bai_toan(rap_nho("S"), (1,), cfg_nho("S", vung_loi_vai=((0, 0, 120, 160), (900, 700, 1050, 820))))
        self.assertEqual(de["defects"], [[0.0, 0.0, 120.0, 160.0], [900.0, 700.0, 1050.0, 820.0]])
        self.assertTrue(all(type(v) is float for o in de["defects"] for v in o))
        self.assertNotIn("pattern_repeat", de)

    def test_pattern_repeat_va_match_group_union_find(self) -> None:
        ten = ["A", "B", "C", "D", "E", "F"]
        rap = {s: [chu_nhat(t, s, 100, 50) for t in ten] for s in ("S", "M")}
        # A-B và C-B nối nhau qua B; D-E riêng; F ngoài nhóm
        cfg = cfg_nho("S", "M", chu_ky_soc_y=30, dung_sai_soc=0.5, nhom_canh_soc=(("A", "B"), ("D", "E"), ("C", "B")))
        de = bai_toan(rap, (2, 1), cfg)
        self.assertEqual(de["pattern_repeat"], {"x": 0.0, "y": 30.0, "tol": 0.5})
        nhom = {p["id"]: p.get("match_group") for p in de["pieces"]}
        mong = {"A": "G0", "B": "G0", "C": "G0", "D": "G1", "E": "G1"}
        self.assertEqual(nhom, {f"{t}|{s}": f"{mong[t]}|{s}" if t in mong else None for t in ten for s in ("S", "M")})

    def test_khong_tru_x0_khi_co_vung_loi_hoac_soc_x(self) -> None:
        rap, nhom = rap_nho("S"), (("A", "B"),)
        rong = 300 + 250 + 120 + 4
        for kw, x_min, dai in (
            ({}, 0.0, rong),
            ({"chu_ky_soc_y": 40.0, "nhom_canh_soc": nhom}, 0.0, rong),
            ({"chu_ky_soc_x": 40.0, "nhom_canh_soc": nhom}, 160.0, 160 + rong),
            ({"vung_loi_vai": ((0, 0, 150, 1750),)}, 160.0, 160 + rong),
        ):
            with self.subTest(kw=kw):
                sd = giac_co_quy_tac(rap, (1,), cfg_nho("S", **kw), giac_gia(160.0))
                hinh = hinh_theo_ma(rap)
                self.assertAlmostEqual(min(x for v in sd.vi_tri for x, _ in dinh_dat(hinh[v.ma], v)), x_min)
                self.assertAlmostEqual(sd.dai, dai)

    def test_nhom_canh_soc_sai(self) -> None:
        rap = rap_nho("S")
        with self.assertRaisesRegex(ValueError, "nhom_canh_soc"):
            giac_co_quy_tac(rap, (1,), cfg_nho("S", nhom_canh_soc=(("A", "KHONG_CO"),)), giac_gia())
        cfg = cfg_nho("S", nhom_canh_soc=(("A", "B"),), nhom_ep_keo=("B", "C"))
        for kw in ({"chu_ky_soc_x": 40.0}, {"chu_ky_soc_y": 40.0}):
            with self.assertRaisesRegex(ValueError, "nhom_ep_keo"):
                giac_co_quy_tac(rap, (1,), replace(cfg, **kw), giac_gia())
        self.assertTrue(math.isfinite(giac_co_quy_tac(rap, (1,), cfg, giac_gia()).dai))  # sọc tắt thì không cấm

    def test_cung_chieu_ao_mo_rong_nhom_soc(self) -> None:
        goi: list = []
        cfg = cfg_nho("S", che_do_canh_soi="cung_chieu_ao", chu_ky_soc_x=40.0, nhom_canh_soc=(("A", "B"),),
                      goc_chi_tiet={"A": (0.0, 180.0), "C": (0.0, 180.0)})
        giac_co_quy_tac(rap_nho("S"), (2,), cfg, giac_gia(goi=goi))
        self.assertTrue(goi)
        for _, c in goi:
            self.assertEqual({t for n in c.nhom_canh_soc for t in n}, {"A", "A" + DUOI_180, "B"})

    def test_theo_doan_dich_vung_loi(self) -> None:
        rap = {"S": [chu_nhat("A", "S", 100, 100)]}
        cfg = cfg_nho("S", chong_lech_mau=True, ao_moi_doan=1)
        goi: list = []
        giac_co_quy_tac(rap, (3,), cfg, giac_gia(goi=goi))
        self.assertEqual(len(goi), 1)  # không có vùng lỗi: ba đoạn giống nhau dùng chung một lần giác

        goi.clear()
        giac_co_quy_tac(rap, (3,), replace(cfg, vung_loi_vai=((90.0, 0.0, 120.0, 50.0), (150.0, 10.0, 180.0, 60.0))),
                        giac_gia(goi=goi))
        x = 100 + cfg.bien_khe + KHE_DOAN  # đầu đoạn thứ hai
        mong = [((90, 0, 120, 50), (150, 10, 180, 60)), ((0, 0, 120 - x, 50), (150 - x, 10, 180 - x, 60)), ()]
        self.assertEqual(len(goi), 3)
        for (_, c), m in zip(goi, mong):
            self.assertEqual(len(c.vung_loi_vai), len(m))
            for a, b in zip(c.vung_loi_vai, m):
                for u, v in zip(a, b):
                    self.assertAlmostEqual(u, v, places=9)

    def test_vung_loi_cuc_bo_sat_mep(self) -> None:
        x = 500.0
        # Mép phải vùng lỗi lùi 5e-4 mm sau đầu đoạn: vẫn giữ, bề rộng dương
        self.assertEqual(vung_loi_cuc_bo(((400.0, 10.0, x - 5e-4, 60.0),), x), ((0.0, 10.0, 1e-3, 60.0),))
        # Nằm hẳn ở đoạn trước thì bỏ; vắt qua đầu đoạn thì cắt tại 0
        self.assertEqual(vung_loi_cuc_bo(((400.0, 10.0, x - 2e-3, 60.0),), x), ())
        self.assertEqual(vung_loi_cuc_bo(((400.0, 10.0, x + 50, 60.0),), x), ((0.0, 10.0, 50.0, 60.0),))

    def test_xuat_vung_loi(self) -> None:
        rap = rap_nho("S")
        sd = giac_gia(200.0)(rap, (1,), cfg_nho("S"))
        with tempfile.TemporaryDirectory() as tmp:
            for ten, vung in (("co", ((0.0, 0.0, 120.0, 160.0),)), ("khong", ())):
                goc = Path(tmp) / ten
                xuat(sd, rap, cfg_nho("S", vung_loi_vai=vung), goc)
                doc = ezdxf.readfile(f"{goc}.dxf")
                lop = [e.dxf.layer for e in doc.modelspace()]
                svg = Path(f"{goc}.svg").read_text(encoding="utf-8")
                self.assertEqual("VUNG_LOI" in doc.layers, bool(vung))
                self.assertEqual(lop.count("VUNG_LOI"), len(vung))
                self.assertEqual('data-layer="VUNG_LOI"' in svg, bool(vung))
                cat = [i for i, t in enumerate(lop) if t == "CAT"]
                self.assertEqual(len(cat), 3)
                self.assertTrue(all(lop[i + 1] == "CHU" for i in cat))
                if vung:
                    net = next(e for e in doc.modelspace() if e.dxf.layer == "VUNG_LOI")
                    self.assertTrue(net.closed)
                    self.assertEqual({tuple(p) for p in net.get_points("xy")}, {(0, 0), (120, 0), (120, 160), (0, 160)})


@CAN_NEST_WAVE2
class TestE2ENest(unittest.TestCase):
    """Nhóm 2: nest thật với vùng lỗi và canh sọc; kết quả phải qua verifier và kiểm quy tắc độc lập."""

    def _giac(self, ty_le: tuple[int, ...], **kw: Any) -> tuple[SoDo, dict]:
        sizes = ("S", "M")[:len(ty_le)]
        rap, cfg = rap_nho(*sizes), cfg_nho(*sizes, **kw)
        sd = giac_co_quy_tac(rap, ty_le, cfg)
        self.assertTrue(math.isfinite(sd.dai))
        self.assertEqual(kiem_so_do(rap, sd, cfg), [])
        hinh = hinh_theo_ma(rap)
        dinh = [dinh_dat(hinh[v.ma], v) for v in sd.vi_tri]
        self.assertFalse(any(kiem_vung_loi_vai(sd, dinh, cfg.vung_loi_vai)))
        self.assertFalse(any(kiem_canh_soc(sd, cfg)))
        return sd, {"dinh": dinh}

    def test_vung_loi_sat_mep_trai(self) -> None:
        # Vết lỗi chắn hết khổ ở đầu bàn: mọi mảnh phải nằm sau x = 150
        _, kq = self._giac((1, 1), vung_loi_vai=((0.0, 0.0, 150.0, 1750.0),))
        self.assertGreater(min(x for d in kq["dinh"] for x, _ in d), 150.0)

    def test_nhieu_vung_loi(self) -> None:
        self._giac((2, 1), vung_loi_vai=((0.0, 0.0, 120.0, 160.0), (200.0, 700.0, 350.0, 820.0)))

    def test_vung_loi_theo_doan(self) -> None:
        self._giac((2, 1), chong_lech_mau=True, ao_moi_doan=1, vung_loi_vai=((250.0, 0.0, 400.0, 600.0),))

    def test_canh_soc_va_caro(self) -> None:
        for che_do in ("hai_chieu", "mot_chieu"):
            for tol in (0.0, 1.0):
                for x, y in ((40.0, 0.0), (0.0, 30.0), (40.0, 30.0)):
                    with self.subTest(che_do=che_do, tol=tol, x=x, y=y):
                        self._giac((1, 1), che_do_canh_soi=che_do, dung_sai_soc=tol, chu_ky_soc_x=x, chu_ky_soc_y=y,
                                   nhom_canh_soc=(("A", "B"),))

    def test_caro_ket_hop_vung_loi(self) -> None:
        for tol in (0.0, 1.0):
            with self.subTest(tol=tol):
                self._giac((1, 1), dung_sai_soc=tol, chu_ky_soc_x=40.0, chu_ky_soc_y=30.0,
                           nhom_canh_soc=(("A", "B"), ("B", "C")), vung_loi_vai=((0.0, 0.0, 120.0, 160.0),))


class TestDaMaVai(unittest.TestCase):
    """Nhóm 3: vải lót/keo cắt theo số áo vải chính thực cắt."""

    @classmethod
    def setUpClass(cls) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dxf = str(Path(tmp) / "sx.dxf")
            tao_rap_mau_san_xuat(dxf, ["S", "M"])
            cls.rap = doc_rap(dxf, ["S", "M"])
        # Đơn lẻ 95/100 với bội lớp 10: vải chính buộc phải cắt dư
        cls.cfg = CauHinh(don_hang={"S": 95, "M": 100}, cat_du=0.1, giay_moi_so_do=1, so_lan_giac=3, ao_toi_da=4)
        cls.ghi_de = {"LOT": {"kho_vai": 1500.0, "gia_vai": 25000.0, "do_co_x": 0.01},
                      "KEO": {"kho_vai": 1120.0, "gia_vai": 18000.0, "che_do_canh_soi": "mot_chieu"}}
        cls.kq = toi_uu_da_ma_vai(cls.rap, cls.cfg, cls.ghi_de, in_ra=lambda _s: None)

    def test_dong_bo_so_ao(self) -> None:
        kq = self.kq
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(kq["ma_vai_chinh"], "CHINH")
        self.assertEqual(kq["don_hang_goc"], {"S": 95, "M": 100})
        self.assertEqual(set(kq["theo_ma_vai"]), {"CHINH", "LOT", "KEO"})
        chinh = kq["theo_ma_vai"]["CHINH"]["ke_hoach"]
        thuc_cat = {s: sum(r[k] * lop for r, (lop, _) in chinh.items()) for k, s in enumerate(("S", "M"))}
        self.assertEqual(kq["don_thuc_cat"], thuc_cat)
        self.assertGreater(thuc_cat["S"], 95)
        for ma in ("LOT", "KEO"):
            vai = kq["theo_ma_vai"][ma]
            self.assertEqual(vai["cau_hinh"].don_hang, thuc_cat)
            for s, n in thuc_cat.items():
                self.assertGreaterEqual(vai["ao_cat"][s], n)

    def test_ghi_de_va_verifier_tung_ma_vai(self) -> None:
        theo_rap = tach_rap_theo_ma_vai(self.rap)
        for ma, vai in self.kq["theo_ma_vai"].items():
            with self.subTest(ma_vai=ma):
                cfg_vai = vai["cau_hinh"]
                for truong, gia_tri in self.ghi_de.get(ma, {}).items():
                    self.assertEqual(getattr(cfg_vai, truong), gia_tri)
                cfg_kiem = replace(cfg_vai, do_co_x=0.0, do_co_y=0.0)
                rap_cat = ap_dung_do_co(theo_rap[ma], cfg_vai)
                self.assertEqual(kiem_tra(rap_cat, vai["ke_hoach"], vai["da_giac"], cfg_kiem), [])

    def test_tong_hop(self) -> None:
        ds = self.kq["theo_ma_vai"].values()
        self.assertAlmostEqual(self.kq["tong_vai_m"], sum(v["vai_m"] for v in ds))
        self.assertEqual(self.kq["tong_so_ban"], sum(v["so_ban"] for v in ds))
        self.assertAlmostEqual(self.kq["tong_chi_phi_dong"], sum(
            v["vai_m"] * v["cau_hinh"].gia_vai + v["so_ban"] * v["cau_hinh"].chi_phi_ban for v in ds))

    def test_khong_co_chinh_thi_lay_ma_dien_tich_lon_nhat(self) -> None:
        rap = {"S": [chu_nhat("NHO", "S", 100, 50, ma_vai="KEO"), chu_nhat("TO", "S", 500, 400, ma_vai="LOT")]}
        kq = toi_uu_da_ma_vai(rap, cfg_nho("S", so_lan_giac=2), ham_giac=giac_gia(), in_ra=lambda _s: None)
        self.assertEqual(kq["ma_vai_chinh"], "LOT")
        self.assertTrue(kq["hop_le"], kq["loi"])

    def test_ghi_de_sai_bao_loi(self) -> None:
        for sai in ({"LA": {"kho_vai": 1500}}, {"LOT": {"khong_co": 1}}, {"LOT": {"don_hang": {"S": 1}}}):
            with self.subTest(sai=sai), self.assertRaises(ValueError):
                toi_uu_da_ma_vai(self.rap, self.cfg, sai, ham_giac=giac_gia(), in_ra=lambda _s: None)


class _HandlerBoNho(web_app.GiacRequestHandler):
    """Handler chạy trong bộ nhớ, không mở socket."""

    def __init__(self, server: Any, path: str, body: dict | None = None) -> None:
        raw = json.dumps(body or {}).encode()
        self.server, self.path = server, path
        self.command, self.request_version = "POST" if body is not None else "GET", "HTTP/1.1"
        self.requestline, self.client_address, self.close_connection = "", ("127.0.0.1", 0), True
        self.headers = {"Content-Length": str(len(raw)), "Content-Type": "application/json"}
        self.rfile, self.wfile = io.BytesIO(raw), io.BytesIO()


class TestWeb(unittest.TestCase):
    """Nhóm 4: API mới, preset sản xuất và phần giao diện."""

    DON = {"preset":"rap_mau_sx", "don_hang": {"S": 20, "M": 20}, "giay_moi_so_do": 1, "so_lan_giac": 2,
           "ao_toi_da": 2}

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = SimpleNamespace(kho_phien=web_app.KhoPhien(), quiet=True)
        ma, cls.plan = cls.goi("/api/plan", {**cls.DON, "ma_vai": "CHINH"})
        assert ma == 200, cls.plan

    @classmethod
    def goi(cls, path: str, body: dict | None = None) -> tuple[int, Any]:
        """Gọi thẳng do_POST/do_GET, trả (mã HTTP, JSON)."""
        h = _HandlerBoNho(cls.server, path, body)
        h.do_GET() if body is None else h.do_POST()
        dau, than = h.wfile.getvalue().split(b"\r\n\r\n", 1)
        return int(dau.split()[1]), json.loads(than)

    def test_preset_san_xuat(self) -> None:
        ma, kq = self.goi("/api/presets")
        self.assertEqual(ma, 200)
        self.assertIn("rap_mau_sx", [p["id"] for p in kq["presets"]])
        with tempfile.TemporaryDirectory() as tmp:
            dxf = str(Path(tmp) / "sx.dxf")
            tao_rap_mau_san_xuat(dxf, ["S", "M"])
            lop = {e.dxf.layer for b in ezdxf.readfile(dxf).blocks for e in b}
            rap = doc_rap(dxf, ["S", "M"])
        self.assertLessEqual({"1", "4", "8", "11", "13", "14"}, lop)
        self.assertEqual({ct.ma_vai for ct in rap["S"]}, {"CHINH", "LOT", "KEO"})
        than = next(ct for ct in rap["S"] if ct.ten == "THAN_TRUOC")
        self.assertTrue(than.dau_bam_net and than.dau_dui and than.duong_noi_bo and than.duong_may)

    def test_cnc_path_khop_file_cut(self) -> None:
        sd0 = self.plan["so_do"][0]
        co_ban = {"session_id": self.plan["session_id"], "so_do_index": 0}
        ma, kq = self.goi("/api/cnc-path", co_ban)
        self.assertEqual(ma, 200, kq)
        tk = kq["thong_ke"]
        for ten in ("truoc", "sau"):
            bay = sum(math.dist(a, b) for a, b in kq[f"{ten}_duong_bay"])
            self.assertAlmostEqual(bay, tk[f"air_travel_{ten}_mm"], delta=0.01)
            thu_tu = kq[f"{ten}_thu_tu"]
            self.assertEqual([c["thu_tu"] for c in thu_tu], list(range(1, len(sd0["chi_tiet"]) + 1)))
            self.assertEqual(sorted(c["chi_so"] for c in thu_tu), list(range(len(thu_tu))))
        self.assertLessEqual(tk["air_travel_sau_mm"], tk["air_travel_truoc_mm"])
        for c in kq["sau_thu_tu"]:
            dinh = sd0["chi_tiet"][c["chi_so"]]["vertices"]
            self.assertLess(min(math.dist(c["diem_vao"], p) for p in dinh), 1e-3)
            self.assertIsInstance(c["cua_so"], int)

        # Cùng số liệu với file .cut xuất cho máy cắt
        phien = self.server.kho_phien.lay(self.plan["session_id"])
        sd = phien.da_giac[phien.ds_ty_le[0]]
        with tempfile.TemporaryDirectory() as tmp:
            _, tk_cut = xuat_iso_cut(sd, phien.rap_cat, phien.cfg_chay, Path(tmp) / "a.cut")
        self.assertEqual(tk["air_travel_sau_mm"], tk_cut["air_travel_sau_mm"])
        self.assertEqual(so_sanh_lo_trinh_cnc(sd, phien.rap_cat)["thong_ke"], tk)

        # Mảnh vừa kéo tay: đường cắt theo vị trí gửi lên, không theo vị trí trong phiên
        vi_tri = [{k: c[k] for k in ("ma", "goc", "tx", "ty")} for c in sd0["chi_tiet"]]
        for v in vi_tri:
            v["tx"] += 500.0
        ma, doi = self.goi("/api/cnc-path", {**co_ban, "vi_tri": vi_tri})
        self.assertEqual(ma, 200, doi)
        self.assertGreater(min(c["diem_vao"][0] for c in doi["sau_thu_tu"]), 499.0)

    def test_cnc_path_loi(self) -> None:
        self.assertEqual(self.goi("/api/cnc-path", {"so_do_index": 0})[0], 400)
        self.assertEqual(self.goi("/api/cnc-path", {"session_id": "khong-co"})[0], 404)
        self.assertEqual(self.goi("/api/cnc-path", {"session_id": self.plan["session_id"], "so_do_index": 99})[0], 404)

    def test_multi_fabric(self) -> None:
        # `ma_vai` của form phải bị bỏ qua: endpoint luôn tính đủ mọi mã vải
        ma, kq = self.goi("/api/plan/multi-fabric", {
            **self.DON, "ma_vai": "CHINH", "cau_hinh_theo_vai": {"lot": {"kho_vai": 1500, "gia_vai": 25000}}})
        self.assertEqual(ma, 200, kq)
        self.assertTrue(kq["hop_le"], kq["loi"])
        self.assertEqual(set(kq["theo_ma_vai"]), {"CHINH", "LOT", "KEO"})
        lot = kq["theo_ma_vai"]["LOT"]
        self.assertEqual((lot["cau_hinh"]["kho_vai"], lot["cau_hinh"]["gia_vai"]), (1500, 25000))
        self.assertNotIn("thu_muc_cache", lot["cau_hinh"])
        for s, n in kq["don_thuc_cat"].items():
            self.assertGreaterEqual(lot["ao_cat"][s], n)
        for ma_vai, vai in kq["theo_ma_vai"].items():
            hs = [(lop * vai["da_giac"][k]["dai_mm"], vai["da_giac"][k]["hieu_suat_pct"])
                  for k, (lop, _ban) in vai["ke_hoach"].items()]
            mong = sum(d * h for d, h in hs) / sum(d for d, _ in hs)
            with self.subTest(ma_vai=ma_vai):
                self.assertTrue(0 < vai["hieu_suat_tb_pct"] <= 100)
                self.assertAlmostEqual(vai["hieu_suat_tb_pct"], mong, delta=0.02)

    def test_multi_fabric_loi(self) -> None:
        # Thông báo phải nêu đúng chỗ sai
        for sai, neu in (([], "cau_hinh_theo_vai"), ({"LOT": 5}, "LOT"),
                         ({"LOT": {"thu_muc_cache": "x"}}, "thu_muc_cache"), ({"LOT": {"kho_vay": 1}}, "kho_vay"),
                         ({"LOT": {"kho_vai": "rong"}}, "kho_vai"), ({"LA": {"kho_vai": 1500}}, "LA"),
                         ({"LOT": {}, "lot": {}}, "trùng")):
            with self.subTest(sai=sai):
                ma, kq = self.goi("/api/plan/multi-fabric", {**self.DON, "cau_hinh_theo_vai": sai})
                self.assertEqual(ma, 400, kq)
                self.assertIn(neu, kq["loi"])

    @unittest.skipUnless(os.path.exists(JSC), "không có JavaScriptCore")
    def test_demo_soc_loi(self) -> None:
        """Lấy đúng hằng demo trong app.js: tên chi tiết có thật và máy chủ giác ra kết quả hợp lệ."""
        js = (STATIC / "app.js").read_text(encoding="utf-8")
        hang = js[js.index("  const PRESET_DA_MA_VAI"):js.index("  function boFileDxf")]
        ra = subprocess.run([JSC, "-e", hang + "print(JSON.stringify([DEMO_SOC_LOI, MAU_LOT_KEO]));"],
                            capture_output=True, text=True, timeout=30, check=True).stdout
        demo, mau = json.loads(ra)
        self.assertEqual(mau, {"LOT": {"kho_vai": 1480, "gia_vai": 25000}, "KEO": {"kho_vai": 1120, "gia_vai": 18000}})
        self.assertLessEqual({t for n in demo["nhom_canh_soc"] for t in n}, set(self.plan["ten_chi_tiet"]))
        self.assertEqual(len(demo["vung_loi_vai"]), 2)
        self.assertEqual(demo["vung_loi_vai"][0][0], 0)  # một vùng sát mép trái
        if os.environ.get("WAVE2_SKIP_CPP_E2E") == "1":
            return
        ma, kq = self.goi("/api/plan", {**self.DON, **demo})
        self.assertEqual(ma, 200, kq)
        for sd in kq["so_do"]:
            self.assertEqual((sd["chu_ky_soc_x"], sd["chu_ky_soc_y"]), (40, 30))
            self.assertTrue(sd["hop_le"], sd)

    def test_giao_dien_tinh(self) -> None:
        html, js, css = ((STATIC / t).read_text(encoding="utf-8") for t in ("index.html", "app.js", "style.css"))
        thanh = html[html.index('<div class="toolbar">'):]
        for phan_tu in ('id="snap-soc"', 'id="cnc-mode"', 'id="cnc-compare"', 'value="truoc"', 'value="sau"'):
            self.assertIn(phan_tu, thanh)
        for ma_id in ("btn-vung-loi-sample", "btn-demo-soc-loi", "btn-multi-fabric", "btn-multi-fabric-sample",
                      "cau-hinh-theo-vai", "multi-fabric-card", "multi-fabric-body", "multi-fabric-foot"):
            self.assertIn(f'id="{ma_id}"', html)
        for doan in ("/api/cnc-path", "cnc-overlay", "!ev.altKey", "marker-end", "`#${c.thu_tu}`", "/api/recheck",
                     "/api/plan/multi-fabric", "hieu_suat_tb_pct"):
            self.assertIn(doan, js)
        self.assertIn("stroke-dasharray", css)
        # Mọi id mà app.js tìm bằng $("...") phải có trong trang
        self.assertEqual(set(re.findall(r'\$\("([\w-]+)"\)', js)) - set(re.findall(r'id="([\w-]+)"', html)), set())

    @unittest.skipUnless(os.path.exists(JSC), "không có JavaScriptCore")
    def test_snap_luoi_soc_chay_that(self) -> None:
        js = (STATIC / "app.js").read_text(encoding="utf-8")
        ham = js[js.index("  function nhomCungPha"):js.index("  function dangSnap")]
        thu = """
        const ct = [{ten: "A", size: "S", tx: 7, ty: 3}, {ten: "C", size: "S", tx: 0, ty: 0},
                    {ten: "D", size: "S", tx: 0, ty: 0}, {ten: "C", size: "M", tx: 0, ty: 0}];
        const sd = {chi_tiet: ct, chu_ky_soc_x: 40, chu_ky_soc_y: 0, nhom_canh_soc: [["A", "B"], ["B", "C"]]};
        print(JSON.stringify([1, 2, 3].map((i) => hutLuoiSoc(sd, i, 95, 12.5))));
        """
        ra = subprocess.run([JSC, "-e", ham + thu], capture_output=True, text=True, timeout=30, check=True).stdout
        # C|S bám pha của A|S (7 + 2·40); D ngoài nhóm và C|M không có mảnh cùng size: về bội 40. Trục y không sọc
        self.assertEqual(json.loads(ra), [[87, 12.5], [80, 12.5], [80, 12.5]])


if __name__ == "__main__":
    unittest.main()
