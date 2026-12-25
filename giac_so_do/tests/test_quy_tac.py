"""Test Bước 9: cờ mới của nest, nới đa giác, layer DXF 4/8/13/14 và bảy quy tắc vải.

Chạy (trong giac_so_do/): .venv/bin/python -m unittest discover -s tests -v
Quy tắc được test bằng hàm giác giả `mot_hang` (không cần nest) và bằng nest thật (tự bỏ qua nếu chưa dựng).
"""
from __future__ import annotations

import doctest
import itertools
import json
import math
import subprocess
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest import mock

import ezdxf

from giac import doc_rap as doc_rap_mod, quy_tac as quy_tac_mod
from giac.cau_hinh import GOC_REPO, NEST, CauHinh
from giac.doc_rap import ChiTiet, doc_rap
from giac.giac import SoDo, ViTri, bai_toan, dinh_dat, hinh_theo_ma
from giac.hinh_hoc import (_cach_doan, _nam_trong, dien_tich, dien_tich_co_dau, hop_bao, noi_da_giac, phong,
                           phong_xy, tu_cat, xoay)
from giac.kiem_tra import kiem_quy_tac_bo_sung, kiem_so_do
from giac.quy_tac import (KHE_DOAN, TEN_KHOI, ap_dung_do_co, ap_dung_khe_rieng, cach_chia_can_bang, co_nest,
                          giac_co_quy_tac, giac_cung_chieu_ao, giac_nest, giac_theo_doan, goc_cho_phep,
                          gom_khoi_ep_keo, suy_vi_tri)
from giac.ty_le import dien_tich as dt_ty_le
from src.verifier import seg_seg_d2, verify  # giac.kiem_tra đã thêm gốc repo vào sys.path

CAN_NEST = unittest.skipUnless(NEST.exists(), "chưa dựng nest")

# Ba chi tiết không đối xứng khi quay 180° (trừ CO), để nhầm chiều là lộ ngay
THAN = ((0.0, 0.0), (400.0, 0.0), (400.0, 250.0), (250.0, 300.0), (0.0, 200.0))
TUI = ((0.0, 0.0), (120.0, 0.0), (120.0, 40.0), (50.0, 40.0), (50.0, 90.0), (0.0, 90.0))
CO = ((0.0, 0.0), (300.0, 0.0), (300.0, 50.0), (0.0, 50.0))
RAP = {s: [ChiTiet("THAN", s, phong(THAN, k), 1), ChiTiet("TUI", s, phong(TUI, k), 1),
           ChiTiet("CO", s, phong(CO, k), 2)] for s, k in (("S", 1.0), ("M", 1.1))}
CFG = CauHinh(don_hang={"S": 10, "M": 10}, kho_vai=1000.0, dai_toi_da=6000.0, giay_moi_so_do=2.0, luong=4)


def load_tests(loader, tests, ignore):
    """Gom doctest của hai module chưa có trong test_giac.py."""
    for mod in (doc_rap_mod, quy_tac_mod):
        tests.addTests(doctest.DocTestSuite(mod))
    return tests


def mot_hang(rap, ty_le, cfg, goc: float = 0.0) -> SoDo:
    """Hàm giác giả: mọi chi tiết quay `goc`, đứng thành một hàng dọc trục x."""
    hinh, khe, x, vi_tri = hinh_theo_ma(rap), cfg.bien_khe + 1e-6, 0.0, []
    for p in bai_toan(rap, ty_le, cfg)["pieces"]:
        x0, y0, x1, _ = hop_bao(xoay(hinh[p["id"]], goc))
        for _ in range(p["quantity"]):
            vi_tri.append(ViTri(p["id"], goc, x - x0, -y0))
            x += x1 - x0 + khe
    dai = x - khe
    if dai > cfg.dai_toi_da:
        return SoDo(ty_le, math.inf, 0.0, ())
    return SoDo(ty_le, dai, dt_ty_le(rap, ty_le, cfg) / (dai * cfg.kho_vai), tuple(vi_tri))


def loi_verifier(rap, sd: SoDo, cfg) -> list[str]:
    """Như `kiem_so_do` nhưng không bắt góc 0°/180° (dùng cho sơ đồ nghiêng canh sợi)."""
    hinh = hinh_theo_ma(rap)
    ra = {"placements": [{"set_id": 0, "piece_id": vt.ma, "vertices": [list(p) for p in dinh_dat(hinh[vt.ma], vt)]}
                         for vt in sd.vi_tri]}
    return [e["message"] for e in verify({**bai_toan(rap, sd.ty_le, cfg), "L": sd.dai}, ra, gap=cfg.bien_khe)["errors"]]


def khe_nho_nhat(rap, sd: SoDo) -> dict[frozenset, float]:
    """{cặp tên chi tiết: khe nhỏ nhất}, đo giữa mọi cặp cạnh của hình thật."""
    hinh = hinh_theo_ma(rap)
    dat = []
    for vt in sd.vi_tri:
        q = dinh_dat(hinh[vt.ma], vt)
        dat.append((vt.ma.split("|")[0], [(*q[i - 1], *q[i]) for i in range(len(q))]))
    ra: dict[frozenset, float] = {}
    for (t1, c1), (t2, c2) in itertools.combinations(dat, 2):
        d = math.sqrt(min(seg_seg_d2(*a, *b) for a in c1 for b in c2))
        cap = frozenset((t1, t2))
        ra[cap] = min(d, ra.get(cap, math.inf))
    return ra


def chay_nest(de: dict, *co: str) -> tuple[int, dict | None]:
    """Chạy nest trên `de`: (mã thoát, kết quả hoặc None nếu nest không ghi file)."""
    with tempfile.TemporaryDirectory() as tmp:
        vao, ra = Path(tmp) / "de.json", Path(tmp) / "ra.json"
        vao.write_text(json.dumps(de), encoding="utf-8")
        kq = subprocess.run([str(NEST), str(vao), str(ra), "--time", "2", "--threads", "4", "--quiet", *co],
                            capture_output=True, text=True, timeout=60)
        return kq.returncode, json.loads(ra.read_text(encoding="utf-8")) if ra.exists() else None


# --- Phần A: cờ của nest ---

@CAN_NEST
class TestCoNest(unittest.TestCase):
    def setUp(self) -> None:
        self.de = bai_toan(RAP, (2, 1), CFG)

    def _goc(self, ra: dict, goc_cho) -> set[float]:
        """Góc của mọi mảnh; suy_vi_tri báo ValueError nếu có mảnh xoay góc ngoài `goc_cho`."""
        hinh = hinh_theo_ma(RAP)
        return {suy_vi_tri(p["piece_id"], hinh[p["piece_id"]], p["vertices"], goc_cho).goc for p in ra["placements"]}

    def test_gap_giu_dung_khe(self) -> None:
        for g in (1.0005, 3.0):
            with self.subTest(gap=g):
                ma, ra = chay_nest(self.de, "--sets", "1", "--grain", "--gap", repr(g))
                self.assertEqual(ma, 0)
                bc = verify(self.de, ra, gap=g)
                self.assertEqual(bc["errors"], [])
                if bc["min_gap"] is not None:  # None nghĩa là mọi khe đều lớn hơn gap + 1
                    self.assertGreaterEqual(bc["min_gap"], g - 1e-6)  # g = 1.0005: khe >= 1.000499

    def test_gap_sai_bi_tu_choi(self) -> None:
        for g in ("0.9", "1.00009", "abc", "nan", "inf", "1.0005x", "", "100.1"):
            with self.subTest(gap=g):
                self.assertEqual(chay_nest(self.de, "--sets", "1", "--gap", g), (2, None))

    def test_khong_truyen_gap_van_nhu_cu(self) -> None:
        for ten in ("s05_rect_n2.json", "s10_concave_LTU_star.json"):
            with self.subTest(de=ten):
                de = json.loads((GOC_REPO / "tests" / "stress" / ten).read_text(encoding="utf-8"))
                ma, ra = chay_nest(de)
                self.assertEqual(ma, 0)
                bc = verify(de, ra)
                self.assertEqual(bc["errors"], [])
                self.assertGreaterEqual(bc["n"], 1)
                if ten.startswith("s05"):
                    self.assertEqual(bc["n"], 2)

    def test_one_way_chi_goc_0(self) -> None:
        ma, ra = chay_nest(self.de, "--sets", "1", "--one-way", "--gap", "1.0005")
        self.assertEqual(ma, 0)
        self.assertEqual(self._goc(ra, (0.0, 180.0)), {0.0})
        self.assertEqual(verify(self.de, ra, gap=1.0005)["errors"], [])

    def test_tilt(self) -> None:
        for co, goc_cho in (("--grain", (0.0, 2.0, 178.0, 180.0, 182.0, 358.0)), ("--one-way", (0.0, 2.0, 358.0))):
            with self.subTest(co=co):
                ma, ra = chay_nest(self.de, "--sets", "1", co, "--tilt", "2.0", "--gap", "1.0005")
                self.assertEqual(ma, 0)
                self.assertLessEqual(self._goc(ra, goc_cho), set(goc_cho))
                self.assertEqual(verify(self.de, ra, gap=1.0005)["errors"], [])

    def test_tilt_sai_bi_tu_choi(self) -> None:
        for co in (["--tilt", "2"], *(["--grain", "--tilt", t] for t in ("0", "-1", "15.1", "abc", "nan"))):
            with self.subTest(co=co):
                self.assertEqual(chay_nest(self.de, "--sets", "1", *co), (2, None))


# --- Phần B: hình học và đọc DXF ---

class TestHinhHoc(unittest.TestCase):
    HINH = {
        "lồi": ((0, 0), (100, 0), (120, 60), (40, 90), (-10, 50)),
        "chữ L": ((0, 0), (100, 0), (100, 40), (40, 40), (40, 100), (0, 100)),
        "chữ L, đỉnh cùng chiều kim đồng hồ": ((0, 100), (40, 100), (40, 40), (100, 40), (100, 0), (0, 0)),
        "góc nhọn 6 độ": ((0, 0), (200, 0), (0, 20)),
        "khe lõm rộng 2": ((0, 0), (100, 0), (100, 50), (51, 50), (51, 10), (49, 10), (49, 50), (0, 50)),
    }

    def test_phong_xy(self) -> None:
        self.assertEqual(phong_xy([(1.0, 2.0), (-3.0, 4.0)], 2.0, 0.5), ((2.0, 1.0), (-6.0, 2.0)))
        for kx, ky in ((0, 1), (1, -1), (math.inf, 1), (1, math.nan)):
            with self.subTest(kx=kx, ky=ky), self.assertRaises(ValueError):
                phong_xy(CO, kx, ky)

    def test_noi_bao_tron_hinh_goc(self) -> None:
        for (ten, h), d in itertools.product(self.HINH.items(), (0.25, 1.5)):
            with self.subTest(hinh=ten, d=d):
                q = noi_da_giac(h, d)
                self.assertFalse(tu_cat(q))
                self.assertGreater(dien_tich_co_dau(q) * dien_tich_co_dau(h), 0)  # giữ chiều đỉnh
                # Mọi điểm cách biên gốc dưới d đều nằm trong hình mới: thử quanh từng đỉnh và giữa cạnh
                tam = [*h, *(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(h, h[1:] + h[:1]))]
                for (x, y), k in itertools.product(tam, range(24)):
                    g = math.radians(15 * k)
                    self.assertTrue(_nam_trong((x + 0.999 * d * math.cos(g), y + 0.999 * d * math.sin(g)), q))
                # Không nới quá tay: đỉnh mới cách hình gốc không quá 2d, kể cả ở góc nhọn
                for p in q:
                    self.assertLessEqual(min(_cach_doan(p, a, b) for a, b in zip(h, h[1:] + h[:1])), 2 * d + 1e-6)

    def test_noi_dung_khoang(self) -> None:
        self.assertAlmostEqual(dien_tich(noi_da_giac(self.HINH["chữ L"], 1.5)), 103 * 43 + 43 * 60)
        khe = self.HINH["khe lõm rộng 2"]
        self.assertAlmostEqual(dien_tich(noi_da_giac(khe, 0.25)), 100.5 * 50.5 - 1.5 * 40)  # khe còn 1,5 mm
        self.assertAlmostEqual(dien_tich(noi_da_giac(khe, 1.5)), 103 * 53)                  # khe bị lấp

    def test_noi_dau_vao_sai(self) -> None:
        for d in (0, -1, math.inf, math.nan):
            with self.subTest(d=d), self.assertRaises(ValueError):
                noi_da_giac(CO, d)
        for h in (((0, 0), (2, 2), (2, 0), (0, 2)), ((0, 0), (1, 0), (2, 0))):  # tự cắt; không có diện tích
            with self.subTest(hinh=h), self.assertRaises(ValueError):
                noi_da_giac(h, 1)


class TestDocLayer(unittest.TestCase):
    CAT = ((0, 0), (100, 0), (100, 200), (30, 240), (0, 200))
    MAY = ((10, 10), (90, 10), (90, 190), (10, 190), (10, 10))

    def _gan(self, a, b) -> None:
        """Hai dãy điểm trùng nhau từng điểm."""
        self.assertEqual(len(a), len(b))
        for p, q in zip(a, b):
            self.assertLess(math.dist(p, q), 1e-6, f"{p} khác {q}")

    def test_dau_va_duong_di_theo_duong_cat(self) -> None:
        doc = ezdxf.new("R2000")
        k = doc.blocks.new("TAY")

        def lop(n: str) -> dict:
            return {"layer": n}
        k.add_lwpolyline(self.CAT, close=True, dxfattribs=lop("1"))
        k.add_line((50, 20), (50, 180), dxfattribs=lop("7"))       # canh sợi dọc trục y: phải xoay -90°
        k.add_point((0, 50), dxfattribs=lop("4"))
        k.add_line((100, 60), (94, 60), dxfattribs=lop("4"))       # dấu bấm vẽ bằng nét ngắn
        k.add_line((10, 30), (90, 30), dxfattribs=lop("8"))
        k.add_point((50, 100), dxfattribs=lop("13"))
        k.add_circle((20, 150), 2, dxfattribs=lop("13"))
        k.add_lwpolyline(self.MAY[:-1], close=True, dxfattribs=lop("14"))
        for i, chu in enumerate(("Piece Name: TAY", "Size: S", "Quantity: 1,1")):
            k.add_text(chu, dxfattribs={"layer": "1", "insert": (0, -20 * i)})
        with tempfile.TemporaryDirectory() as tmp:
            f = str(Path(tmp) / "a.dxf")
            doc.saveas(f)
            thuong, lat = doc_rap(f, ["S"], ti_le=10)["S"]

        # Xoay -90°: (x, y) -> (y, -x); phóng 10 lần; dời góc hộp bao về (0, 0); bản _LAT đổi dấu y rồi dời
        for ct, ten, f_dung in ((thuong, "TAY", lambda p: (10 * p[1], 1000 - 10 * p[0])),
                                (lat, "TAY_LAT", lambda p: (10 * p[1], 10 * p[0]))):
            with self.subTest(ten=ten):
                self.assertEqual((ct.ten, ct.so_luong), (ten, 1))
                self._gan(ct.hinh, [f_dung(p) for p in self.CAT])
                self._gan(ct.dau_bam, [f_dung(p) for p in ((0, 50), (97, 60))])
                self._gan(ct.dau_dui, [f_dung(p) for p in ((50, 100), (20, 150))])
                (noi_bo,), (may,) = ct.duong_noi_bo, ct.duong_may
                self._gan(noi_bo, [f_dung(p) for p in ((10, 30), (90, 30))])
                self._gan(may, [f_dung(p) for p in self.MAY])

    def test_chi_tiet_cu_van_dung_duoc(self) -> None:
        ct = ChiTiet("A", "S", CO, 1)
        self.assertEqual((ct.dau_bam, ct.duong_noi_bo, ct.dau_dui, ct.duong_may), ((), (), (), ()))


# --- Phần C: bảy quy tắc vải ---

class TestQuyTac(unittest.TestCase):
    """Dùng hàm giác giả `mot_hang`, không cần nest."""

    def test_goc_va_co_theo_che_do(self) -> None:
        nghieng = replace(CFG, che_do_canh_soi="nghieng_nhe", nghieng_toi_da=1.5)
        for cfg, goc, co in (
                (CFG, (0.0, 180.0), ["--grain"]),
                (replace(CFG, che_do_canh_soi="mot_chieu"), (0.0,), ["--one-way"]),
                (nghieng, (0.0, 1.5, 178.5, 180.0, 181.5, 358.5), ["--grain", "--tilt", "1.5"]),
                (replace(nghieng, nghieng_toi_da=0.0), (0.0, 180.0), ["--grain"])):
            with self.subTest(che_do=cfg.che_do_canh_soi, nghieng=cfg.nghieng_toi_da):
                self.assertEqual(goc_cho_phep(cfg), goc)
                self.assertEqual(co_nest(cfg), co)
        for sai in (replace(CFG, che_do_canh_soi="ngang"), replace(nghieng, nghieng_toi_da=15.1),
                    replace(nghieng, nghieng_toi_da=-1.0), replace(nghieng, nghieng_toi_da=math.nan)):
            with self.subTest(sai=(sai.che_do_canh_soi, sai.nghieng_toi_da)), self.assertRaises(ValueError):
                goc_cho_phep(sai)
        with self.assertRaises(ValueError):
            co_nest(replace(CFG, che_do_canh_soi="cung_chieu_ao"))

    def test_suy_vi_tri(self) -> None:
        vt = ViTri("A", 182.0, 700.0, 350.0)
        kq = suy_vi_tri("A", THAN, dinh_dat(THAN, vt), (0.0, 2.0, 178.0, 180.0, 182.0, 358.0))
        self.assertEqual(kq.goc, 182.0)
        self.assertLess(math.dist((kq.tx, kq.ty), (vt.tx, vt.ty)), 1e-9)
        with self.assertRaises(ValueError):
            suy_vi_tri("A", THAN, dinh_dat(THAN, vt), (0.0, 180.0))
        with self.assertRaises(ValueError):
            suy_vi_tri("A", THAN, CO, (0.0,))  # sai số đỉnh

    def test_1_mot_chieu_chan_goc_180(self) -> None:
        cfg = replace(CFG, che_do_canh_soi="mot_chieu")
        self.assertEqual(kiem_so_do(RAP, giac_co_quy_tac(RAP, (1, 1), cfg, mot_hang), cfg), [])
        with self.assertRaises(ValueError):
            giac_co_quy_tac(RAP, (1, 1), cfg, lambda r, t, c: mot_hang(r, t, c, 180.0))

    def test_3_do_co(self) -> None:
        cfg = replace(CFG, do_co_x=0.02, do_co_y=0.05)
        rap = {s: [replace(ct, dau_bam=ct.hinh[:1], duong_may=(ct.hinh,)) for ct in ds] for s, ds in RAP.items()}
        rap_cat = ap_dung_do_co(rap, cfg)
        for goc, moi in zip(rap["M"], rap_cat["M"]):
            for (x, y), (X, Y) in zip(goc.hinh, moi.hinh):
                self.assertAlmostEqual(X * 0.98, x)  # vải co xong thì về đúng cỡ gốc
                self.assertAlmostEqual(Y * 0.95, y)
            self.assertEqual((moi.dau_bam, moi.duong_may), (moi.hinh[:1], (moi.hinh,)))
        sd = giac_co_quy_tac(rap, (1, 1), cfg, mot_hang)
        self.assertEqual(kiem_so_do(rap_cat, sd, cfg), [])
        self.assertAlmostEqual(sd.hieu_suat, dt_ty_le(rap_cat, (1, 1), cfg) / (sd.dai * cfg.kho_vai))
        for co in (-0.01, 0.5, math.nan):
            for truc in ("do_co_x", "do_co_y"):
                with self.subTest(truc=truc, co=co), self.assertRaises(ValueError):
                    ap_dung_do_co(RAP, replace(CFG, **{truc: co}))

    def _kiem_khe_rieng(self, ham_giac) -> None:
        cfg = replace(CFG, khe_rieng={"THAN": 4.0})
        sd = giac_co_quy_tac(RAP, (2, 1), cfg, ham_giac)
        self.assertEqual(kiem_so_do(RAP, sd, cfg), [])  # hình gốc, không phải hình đã nới
        for cap, khe in khe_nho_nhat(RAP, sd).items():
            them = 4.0 if cap == {"THAN"} else 2.0 if "THAN" in cap else 0.0
            self.assertGreaterEqual(khe, cfg.bien_khe + them - 1e-6, cap)
        x = [p[0] for vt in sd.vi_tri for p in dinh_dat(hinh_theo_ma(RAP)[vt.ma], vt)]
        self.assertAlmostEqual(min(x), 0.0)      # phần nới ở hai đầu sơ đồ không tính vào chiều dài
        self.assertAlmostEqual(max(x), sd.dai)

    def test_4_khe_rieng(self) -> None:
        self._kiem_khe_rieng(mot_hang)
        for khe in ({"KHONG_CO": 1.0}, {"THAN": -1.0}, {"THAN": math.nan}, {"THAN": math.inf}):
            with self.subTest(khe=khe), self.assertRaises(ValueError):
                ap_dung_khe_rieng(RAP, replace(CFG, khe_rieng=khe))

    def _kiem_cung_chieu(self, sd: SoDo, cfg: CauHinh) -> None:
        """Hợp lệ, và trong mỗi size số áo quay 180° tính theo chi tiết nào cũng như nhau."""
        self.assertEqual(kiem_so_do(RAP, sd, cfg), [])
        dem = Counter((vt.ma, vt.goc) for vt in sd.vi_tri)
        for s, ds in RAP.items():
            for goc in (0.0, 180.0):
                self.assertEqual({dem[ct.ma, goc] % ct.so_luong for ct in ds}, {0})
                self.assertEqual(len({dem[ct.ma, goc] // ct.so_luong for ct in ds}), 1, (s, goc))

    def test_5_cung_chieu_ao(self) -> None:
        goi = []

        def uu_tien_xen_ke(rap, ty_le, cfg):  # làm phương án tất cả 0° dài hơn 100 mm
            goi.append((ty_le, cfg.che_do_canh_soi))
            sd = mot_hang(rap, ty_le, cfg)
            return sd if any(ty_le[2:]) else replace(sd, dai=sd.dai + 100)
        cfg = replace(CFG, che_do_canh_soi="cung_chieu_ao")
        sd = giac_cung_chieu_ao(RAP, (2, 1), cfg, uu_tien_xen_ke)
        self.assertEqual(goi, [((2, 1, 0, 0), "mot_chieu"), ((1, 1, 1, 0), "mot_chieu")])
        self.assertEqual(sd.ty_le, (2, 1))
        self._kiem_cung_chieu(sd, cfg)
        dem = Counter((vt.ma, vt.goc) for vt in sd.vi_tri)
        self.assertEqual([dem["CO|S", 0.0], dem["CO|S", 180.0], dem["CO|M", 0.0], dem["CO|M", 180.0]], [2, 2, 2, 0])
        # Hai phương án dài bằng nhau thì lấy phương án tất cả 0°
        self.assertEqual({vt.goc for vt in giac_cung_chieu_ao(RAP, (2, 1), cfg, mot_hang).vi_tri}, {0.0})

    def test_5_cach_chia_can_bang(self) -> None:
        """Kiểm tra `cach_chia_can_bang`: tách đôi phần chẵn, gán tham lam phần lẻ theo diện tích giảm dần."""
        sizes = ["XS", "S", "M", "L", "XL", "2XL"]
        rap6 = {s: [ChiTiet("THAN", s, phong(THAN, 0.90 + 0.05 * i), 1)] for i, s in enumerate(sizes)}
        cfg6 = replace(CFG, don_hang=dict.fromkeys(sizes, 10))
        self.assertEqual(cach_chia_can_bang(rap6, (0, 1, 0, 0, 0, 0), cfg6), (0, 0, 0, 0, 0, 0))
        self.assertEqual(cach_chia_can_bang(rap6, (0, 1, 2, 1, 0, 0), cfg6), (0, 1, 1, 0, 0, 0))
        # 5 áo với 3 size lẻ (S, L, XL) + 1 cặp M: XL vào 0°, L + S vào 180° để lệch diện tích nhỏ nhất
        q5 = cach_chia_can_bang(rap6, (0, 1, 2, 1, 1, 0), cfg6)
        self.assertEqual(q5, (0, 1, 1, 1, 0, 0))
        for tl in ((2, 0, 0, 0, 0, 0), (1, 1, 0, 0, 0, 0), (0, 1, 2, 2, 1, 0), (1, 1, 1, 1, 1, 1)):
            q = cach_chia_can_bang(rap6, tl, cfg6)
            self.assertTrue(all(0 <= a <= b for a, b in zip(q, tl)), (tl, q))
            self.assertTrue(1 <= sum(q) < sum(tl), (tl, q))

    def test_5_cung_chieu_ao_giac_nest_phan_bo_ngan_sach(self) -> None:
        """Hồi quy Điểm nghẽn #3: khi chạy `giac_nest`, chia luồng song song/thời gian đúng & hoàn nguyên 0 lỗi."""
        goi: list[tuple[tuple[int, ...], int, float]] = []

        def fake_loi(rap, ty_le, cfg, giay=None):
            goi.append((ty_le, cfg.luong, cfg.giay_moi_so_do if giay is None else giay))
            sd = mot_hang(rap, ty_le, cfg)
            # Làm phương án tất cả 0° dài hơn 50 mm để phương án có áo quay 180° được chọn và kiểm hoàn nguyên
            co_180 = len(ty_le) == 4 and any(ty_le[2:])
            return sd if co_180 else replace(sd, dai=sd.dai + 50.0)

        hinh_goc = hinh_theo_ma(RAP)
        with mock.patch.object(quy_tac_mod, "_giac_loi", side_effect=fake_loi):
            # 1 áo: chỉ gọi 1 lần với 100% thời gian và 100% luồng
            cfg1 = replace(CFG, dong_co="wave6", che_do_canh_soi="cung_chieu_ao", luong=8, giay_moi_so_do=3.0)
            sd1 = giac_cung_chieu_ao(RAP, (1, 0), cfg1, giac_nest)
            self.assertEqual(goi, [((1, 0), 8, 3.0)])
            self.assertEqual(kiem_so_do(RAP, sd1, cfg1), [])

            # >= 4 luồng, >= 2 áo: chạy song song bất đối xứng, cùng giữ trọn 3.0s
            goi.clear()
            sd2 = giac_cung_chieu_ao(RAP, (2, 1), cfg1, giac_nest)
            self.assertEqual(len(goi), 2)
            self.assertEqual(sorted(l for _, l, _ in goi), [2, 6])
            self.assertEqual({g for _, _, g in goi}, {3.0})
            self._kiem_cung_chieu(sd2, cfg1)
            ds_dinh = [dinh_dat(hinh_goc[vt.ma], vt) for vt in sd2.vi_tri]
            self.assertEqual(kiem_quy_tac_bo_sung(RAP, sd2, cfg1, ds_dinh)[0], [])

            # Ít luồng (< 4) và ngắn (<= 1.5s): chạy trọn 100% cho phương án cân bằng
            goi.clear()
            cfg_ngan = replace(CFG, dong_co="wave6", che_do_canh_soi="cung_chieu_ao", luong=2, giay_moi_so_do=1.0)
            sd3 = giac_cung_chieu_ao(RAP, (2, 1), cfg_ngan, giac_nest)
            self.assertEqual(len(goi), 1)
            self.assertEqual((goi[0][1], goi[0][2]), (2, 1.0))
            self._kiem_cung_chieu(sd3, cfg_ngan)

            # Ít luồng (< 4) và đủ dài (> 1.5s): chia bất đối xứng 75% / 25%
            goi.clear()
            cfg_dai = replace(CFG, dong_co="wave6", che_do_canh_soi="cung_chieu_ao", luong=2, giay_moi_so_do=4.0)
            sd4 = giac_cung_chieu_ao(RAP, (2, 1), cfg_dai, giac_nest)
            self.assertEqual([g for _, _, g in goi], [3.0, 1.0])
            self._kiem_cung_chieu(sd4, cfg_dai)

    def test_6_ep_keo(self) -> None:
        cfg = replace(CFG, nhom_ep_keo=("TUI", "CO"))
        rap_moi, khoi = gom_khoi_ep_keo(RAP, cfg)
        self.assertEqual([ct.ten for ct in rap_moi["S"]], ["THAN", TEN_KHOI])
        self.assertEqual(sorted(vt.ma for vt in khoi[f"{TEN_KHOI}|S"]), ["CO|S", "CO|S", "TUI|S"])
        for goc in (0.0, 180.0):
            with self.subTest(goc=goc):
                sd = giac_co_quy_tac(RAP, (1, 1), cfg, lambda r, t, c: mot_hang(r, t, c, goc))
                self.assertEqual(kiem_so_do(RAP, sd, cfg), [])
                self.assertEqual({vt.goc for vt in sd.vi_tri}, {goc})
                # Các chi tiết con của size S vẫn nằm gọn trong đúng một khối
                hinh = hinh_theo_ma(RAP)
                x0, y0, x1, y1 = hop_bao([p for vt in sd.vi_tri if vt.ma in ("TUI|S", "CO|S")
                                          for p in dinh_dat(hinh[vt.ma], vt)])
                dai, cao = rap_moi["S"][1].hinh[2]
                self.assertAlmostEqual(x1 - x0, dai)
                self.assertAlmostEqual(y1 - y0, cao)

    def test_6_ep_keo_bien(self) -> None:
        rap_moi, khoi = gom_khoi_ep_keo(RAP, replace(CFG, nhom_ep_keo=("THAN",)))
        self.assertEqual((rap_moi, khoi), (RAP, {}))  # nhóm chỉ có một chi tiết: không gom
        with self.assertRaises(ValueError):
            gom_khoi_ep_keo(RAP, replace(CFG, nhom_ep_keo=("TUI", "KHONG_CO")))
        with self.assertRaises(ValueError):
            gom_khoi_ep_keo(RAP, replace(CFG, nhom_ep_keo=("TUI", "CO"), kho_vai=60.0))  # TUI cao 90 mm

    def test_7_theo_doan(self) -> None:
        goi = []

        def ghi(rap, ty_le, cfg):
            goi.append(ty_le)
            return mot_hang(rap, ty_le, cfg)
        cfg = replace(CFG, chong_lech_mau=True, ao_moi_doan=2, dai_toi_da=9000.0)
        sd = giac_theo_doan(RAP, (3, 2), cfg, ghi)
        self.assertEqual(goi, [(2, 0), (1, 1), (0, 1)])
        self.assertEqual(kiem_so_do(RAP, sd, cfg), [])
        dai = [mot_hang(RAP, r, cfg).dai for r in goi]
        self.assertAlmostEqual(sd.dai, sum(dai) + 2 * (cfg.bien_khe + KHE_DOAN))
        # Đoạn sau bắt đầu sau khi đoạn trước kết thúc, cách đúng bien_khe + 0,5 mm
        hinh, mep = hinh_theo_ma(RAP), dai[0] + cfg.bien_khe + KHE_DOAN
        x = [hop_bao(dinh_dat(hinh[vt.ma], vt)) for vt in sd.vi_tri]
        self.assertEqual(sum(h[2] <= dai[0] + 1e-6 for h in x), 2 * 4)  # 2 áo, mỗi áo 4 chi tiết
        self.assertAlmostEqual(min(h[0] for h in x if h[2] > dai[0] + 1e-6), mep)

        goi.clear()
        giac_theo_doan(RAP, (4, 0), cfg, ghi)
        self.assertEqual(goi, [(2, 0)])  # hai đoạn giống nhau chỉ giác một lần
        with self.assertRaises(ValueError):
            giac_theo_doan(RAP, (1, 1), replace(cfg, ao_moi_doan=0), mot_hang)

    def test_qua_dai_tra_ve_inf(self) -> None:
        for lech_mau in (False, True):  # từng đoạn 2 áo vừa 3000 mm, cả 4 áo thì không
            with self.subTest(chong_lech_mau=lech_mau):
                cfg = replace(CFG, chong_lech_mau=lech_mau, dai_toi_da=3000.0)
                sd = giac_co_quy_tac(RAP, (4, 0), cfg, mot_hang)
                self.assertEqual((sd.dai, sd.hieu_suat, sd.vi_tri), (math.inf, 0.0, ()))

    CFG_TAT_CA = replace(CFG, che_do_canh_soi="cung_chieu_ao", do_co_x=0.02, do_co_y=0.01,
                         khe_rieng={"THAN": 2.0, "TUI": 1.0}, nhom_ep_keo=("TUI", "CO"), chong_lech_mau=True)

    def _kiem_tat_ca(self, ham_giac) -> None:
        cfg = self.CFG_TAT_CA
        rap_cat = ap_dung_do_co(RAP, cfg)
        sd = giac_co_quy_tac(RAP, (2, 1), cfg, ham_giac)
        self.assertEqual(kiem_so_do(rap_cat, sd, cfg), [])
        self.assertLessEqual(sd.dai, cfg.dai_toi_da)

    def test_ket_hop_tat_ca(self) -> None:
        self._kiem_tat_ca(mot_hang)


@CAN_NEST
class TestQuyTacVoiNest(TestQuyTac):
    """Các quy tắc chạy với nest thật (`ham_giac` mặc định). Kế thừa để dùng chung các hàm `_kiem_*`."""

    def test_1_mot_chieu_nest(self) -> None:
        cfg = replace(CFG, che_do_canh_soi="mot_chieu")
        sd = giac_co_quy_tac(RAP, (2, 1), cfg)
        self.assertEqual(kiem_so_do(RAP, sd, cfg), [])
        self.assertEqual({vt.goc for vt in sd.vi_tri}, {0.0})

    def test_2_nghieng_nhe_nest(self) -> None:
        cfg = replace(CFG, che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0)
        sd = giac_co_quy_tac(RAP, (2, 1), cfg)
        self.assertEqual(loi_verifier(RAP, sd, cfg), [])
        self.assertLessEqual({vt.goc for vt in sd.vi_tri}, set(goc_cho_phep(cfg)))

    def test_4_khe_rieng_nest(self) -> None:
        self._kiem_khe_rieng(None)

    def test_5_cung_chieu_ao_nest(self) -> None:
        cfg = replace(CFG, che_do_canh_soi="cung_chieu_ao")
        hinh = hinh_theo_ma(RAP)
        for tl in ((1, 0), (2, 1), (2, 2)):
            with self.subTest(ty_le=tl):
                sd = giac_co_quy_tac(RAP, tl, cfg)
                self._kiem_cung_chieu(sd, cfg)
                ds_dinh = [dinh_dat(hinh[vt.ma], vt) for vt in sd.vi_tri]
                self.assertEqual(kiem_quy_tac_bo_sung(RAP, sd, cfg, ds_dinh)[0], [])

    def test_6_ep_keo_nest(self) -> None:
        cfg = replace(CFG, nhom_ep_keo=("TUI", "CO"))
        self.assertEqual(kiem_so_do(RAP, giac_co_quy_tac(RAP, (2, 1), cfg), cfg), [])

    def test_7_theo_doan_nest(self) -> None:
        cfg = replace(CFG, chong_lech_mau=True, ao_moi_doan=2)
        self.assertEqual(kiem_so_do(RAP, giac_co_quy_tac(RAP, (2, 1), cfg), cfg), [])

    def test_ket_hop_tat_ca_nest(self) -> None:
        self._kiem_tat_ca(None)

    def test_khong_vua_tra_ve_inf(self) -> None:
        for dai in (100.0, 300.0):  # THAN 400 x 300: không lọt ở mọi góc; chỉ lọt nếu xoay 90°
            with self.subTest(dai_toi_da=dai):
                sd = giac_nest(RAP, (1, 0), replace(CFG, dai_toi_da=dai))
                self.assertEqual((sd.dai, sd.vi_tri), (math.inf, ()))


if __name__ == "__main__":
    unittest.main()
