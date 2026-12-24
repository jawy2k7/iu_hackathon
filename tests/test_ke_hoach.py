"""Test kế hoạch cắt (ke_hoach/). Chạy: uv run python -m tests.test_ke_hoach"""
from __future__ import annotations

import copy
import http.client
import itertools
import json
import math
import os
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from ke_hoach import chon as C
from ke_hoach import cuon as K
from ke_hoach import don as D
from ke_hoach import sua as S
from ke_hoach import tron_co
from ke_hoach.chay import Lap
from ke_hoach.don import tran_cat
from ke_hoach.server import DON_MAU, DangDung, tao_may_chu
from ke_hoach.xuat import csv_ke_hoach, dxf_so_do, svg_so_do
from src.ghep_cpp import tim_hoac_build_cpp

F = [{n: 60 + a * n for n in range(1, 41)} for a in (190, 200, 215)]
VAO = {"ten": "Đơn", "rap": {"mau": "r02_quan_jean_nho"},
       "co": [{"ten": "S", "so_luong": 7}, {"ten": "M", "so_luong": 12}], "cai_dat": {"giay": 15}}


def dai(v, f=F):
    return sum(f[s][n] + C.KHE for s, n in enumerate(v) if n) - C.KHE


class Chon(unittest.TestCase):
    """Phần chọn kế hoạch, không gọi bộ xếp rập."""

    def kiem(self, r, Q, tren, ban, max_lop, e, max_bo=60, min_lop=1, chan=False):
        truoc = math.inf
        for k, x in enumerate(r):
            if x is None:
                self.assertEqual(truoc, math.inf, "k nhỏ làm được thì k lớn cũng phải được")
                continue
            vai, kh = x
            self.assertLessEqual(vai, truoc + 1e-6)
            truoc = vai
            lan = [C.chia_lop(p, max_lop, min_lop, chan) for _, p in kh]
            self.assertTrue(all(lan))
            self.assertLessEqual(sum(map(len, lan)), k)
            for s, (q, t) in enumerate(zip(Q, tren)):
                self.assertTrue(q <= sum(v[s] * p for v, p in kh) <= t)
            for v, _ in kh:
                self.assertTrue(any(v))
                self.assertLessEqual(dai(v), ban + 1e-6)
                self.assertLessEqual(sum(v), max_bo)
            self.assertAlmostEqual(vai, sum(p * (dai(v) + e) for v, p in kh), 3)

    def test_dung_luat(self):
        for Q in ((100, 200, 100), (37, 83, 61), (1, 2, 1), (13, 13, 13), (2, 97, 3)):
            self.kiem(C.chon(F, list(Q), list(Q), 10000, 80, 40, 6, 60, han=1), Q, Q, 10000, 80, 40)
            tren = [math.ceil(q * 1.05) + 1 for q in Q]
            self.kiem(C.chon(F, list(Q), tren, 6000, 25, 40, 5, 12, 2, True, han=1), Q, tren, 6000, 25, 40, 12, 2, True)

    def test_bang_cach_thu_het(self):
        """Bài nhỏ: so với thử hết mọi cách dùng 1 hoặc 2 sơ đồ, kể cả cắt dư."""
        G = [{1: 250, 2: 430, 3: 640}, {1: 270, 2: 455, 3: 690}]
        for Q, tren in (((7, 5), (7, 5)), ((7, 5), (8, 6)), ((4, 6), (4, 6))):
            V = [v for v in itertools.product(range(4), repeat=2) if any(v) and dai(v, G) <= 1200]
            lan = lambda p: -(-p // 3)
            tot = {}
            for ds in itertools.chain(([(v, p)] for v in V for p in range(1, 9)),
                                      ([(v, p), (w, r)] for v in V for w in V for p in range(1, 9) for r in range(1, 9))):
                if all(q <= sum(v[s] * p for v, p in ds) <= t for s, (q, t) in enumerate(zip(Q, tren))):
                    k = sum(lan(p) for _, p in ds)
                    tot[k] = min(tot.get(k, math.inf), sum(p * (dai(v, G) + 40) for v, p in ds))
            r = C.chon(G, list(Q), list(tren), 1200, 3, 40, 3, 60, han=5)
            for k in range(1, 4):
                mong = min((x for j, x in tot.items() if j <= k), default=math.inf)
                co = r[k][0] if r[k] else math.inf
                self.assertLessEqual(co, mong + 1e-6)  # bộ chọn còn được dùng 3 sơ đồ nên có thể tốt hơn

    def test_khong_kem_cat_rieng(self):
        for Q in ((37, 83, 61), (3, 150, 9)):
            r = C.chon(F, list(Q), list(Q), 6000, 80, 40, 9, 60, han=2)[9][0]
            rieng = sum(C.chon([F[s]], [q], [q], 6000, 80, 40, 3, 60, han=2)[3][0] for s, q in enumerate(Q))
            self.assertLessEqual(r, rieng + 1e-6)

    def test_dung_gio(self):
        G = [{n: 60 + a * n for n in range(1, 61)} for a in (180, 190, 195, 200, 205, 210, 215, 220)]
        Q = [311, 723, 1091, 833, 411, 97, 505, 641]
        t = time.monotonic()
        C.chon(G, Q, Q, 10000, 80, 40, 8, 60, han=0.5)
        self.assertLess(time.monotonic() - t, 1.0)

    def test_chia_lop(self):
        self.assertEqual(C.chia_lop(100, 80), [50, 50])
        self.assertEqual(C.chia_lop(5, 2), [2, 2, 1])
        self.assertIsNone(C.chia_lop(5, 2, 2))
        self.assertIsNone(C.chia_lop(5, 80, 1, True))
        self.assertEqual(C.chia_lop(10, 7, 1, True), [6, 4])


class LapKeHoach(unittest.TestCase):
    """Vòng lập kế hoạch với bộ xếp rập giả và đồng hồ giả."""

    def chay(self, that, Q=(37, 83, 61), quy=280.0, **them):
        gio, cd = [0.0], {**D.MAC_DINH, **them}

        def xep(v, giay, phan, seed, tiep=False):
            gio[0] += giay * phan * 1.02
            d = that(v)
            return {"length": d, "placements": []} if d else None

        lap = Lap(xep, list(Q), [160 * 1500 * 0.8] * len(Q), cd, quy, dong_ho=lambda: gio[0])
        lap.han = 0.2
        return lap, lap.chay(), gio[0]

    def test_du_so_luong_va_dung_gio(self):
        for Q in ((37, 83, 61), (1, 1, 1), (2, 97, 3), (400,), (31, 72, 109, 83, 41)):
            for quy in (12.0, 280.0):
                lap, ok, t = self.chay(lambda v: 60 + 160 * sum(v), Q, quy)
                self.assertTrue(ok, (Q, quy))
                self.assertLessEqual(t, quy + 4)
                truoc = math.inf
                for kh in lap.phuong_an():
                    self.assertEqual([sum(v[s] * p for v, p in kh) for s in range(len(Q))], list(Q))
                    self.assertLessEqual(lap.so_lan(kh), 6)
                    self.assertLess(lap.vai(kh), truoc)
                    truoc = lap.vai(kh)
                    for v, _ in kh:
                        self.assertEqual(tuple(map(sum, zip(*lap.khoi(v)))), v)
                        self.assertLessEqual(lap.dai(v) + 40, 10000)

    def test_xep_lien_hon_hoac_kem_noi_khoi(self):
        lap, _, _ = self.chay(lambda v: 60 + 160 * sum(v))
        self.assertTrue(any(len(lap.khoi(v)) == 1 for kh in lap.phuong_an() for v, _ in kh))
        lap, _, _ = self.chay(lambda v: 20 + 160 * sum(v) + 90 * max(0, sum(v) - 9) + 300 * (sum(n > 0 for n in v) > 1))
        self.assertTrue(all(len(lap.khoi(v)) > 1 for kh in lap.phuong_an() for v, _ in kh if sum(v) > 12))

    def test_tam_co_som_va_rieng_duoc_xep_ky(self):
        """Đơn 5 phút: có phương án tạm trong nửa phút đầu; cách riêng được xếp liền như phương án của mình."""
        som, gio = [], [0.0]

        def xep(v, giay, phan, seed, tiep=False):
            gio[0] += giay * phan
            return {"length": 60 + 160 * sum(v), "placements": []}

        lap = Lap(xep, [37, 83, 61], [160 * 1500 * 0.8] * 3, dict(D.MAC_DINH), 285, tam=lambda x: som.append(gio[0]), dong_ho=lambda: gio[0])
        lap.han = 0.2
        self.assertTrue(lap.chay())
        self.assertLess(som[0], 30)
        self.assertTrue(all(len(lap.khoi(v)) == 1 for v, _ in lap.rieng()))

    def test_bai_chu_cot(self):
        """Mặc định: bài chủ chọn lại trên sơ đồ đã xếp, kế hoạch vẫn đúng số lượng và bàn; KH_COT=0 thì tắt."""
        with mock.patch.dict(os.environ, {"KH_COT": "do"}):
            lap, ok, t = self.chay(lambda v: 60 + 160 * sum(v))
        self.assertTrue(ok and lap.cot)
        self.assertLessEqual(t, 284)
        for kh in lap.phuong_an():
            self.assertEqual([sum(v[s] * p for v, p in kh) for s in range(3)], [37, 83, 61])
            self.assertLessEqual(lap.so_lan(kh), 6)
            self.assertTrue(all(lap.dai(v) <= lap.D for v, _ in kh))
        with mock.patch.dict(os.environ, {"KH_COT": "0"}):
            self.assertFalse(Lap(lambda *a, **k: None, [1], [1.0], dict(D.MAC_DINH), 60.0).cot)

    def test_tam_co_ba_nghin_bo(self):
        lap, ok, _ = self.chay(lambda v: 60 + 160 * sum(v), (3000,) * 8, 60.0, max_lan_cat=20)
        self.assertTrue(ok)
        self.assertTrue(lap.phuong_an())

    def test_khong_lam_duoc(self):
        self.assertFalse(self.chay(lambda v: None)[1])
        self.assertFalse(self.chay(lambda v: 60 + 160 * sum(v), min_lop=50, max_lan_cat=1)[1])


@unittest.skipUnless(tron_co.co_san(), "cần OR-Tools")
class TronCo(unittest.TestCase):
    """Bộ chọn trộn cỡ (CP-SAT) và mô hình chiều dài."""

    CD = {**D.MAC_DINH, "dai_ban_mm": 5040, "max_lop": 30, "max_bo": 6}

    def test_mo_hinh_hoc_dung(self):
        that = lambda v: 80 + 500 * v[0] + 700 * v[1]  # noqa: E731
        mh = tron_co.MoHinhDai({v: that(v) for v in ((1, 0), (0, 1), (2, 1), (1, 3), (4, 2))}, [600000, 840000], 1500)
        self.assertLess(abs(mh((3, 3)) / that((3, 3)) - 1), 0.01)
        self.assertGreater(tron_co.MoHinhDai({}, [600000], 1500)((1,)), 400)

    def test_chon_cot(self):
        bo = tron_co.BoChon([30, 30], [30, 30], self.CD, 8000.0)
        cot = {(1, 0): 500.0, (0, 1): 700.0, (1, 1): 1100.0}
        kh = bo.chon_cot(cot, 5.0)
        self.assertEqual(kh, [((1, 1), 30)])
        self.assertIsNone(bo.chon_cot({(1, 0): 500.0}, 2.0))  # thiếu cỡ 2

    def chon(self, Q, that=None, cam=(), **them):
        cd = {**self.CD, **them}
        tren = [tran_cat(q, cd) for q in Q]
        bo = tron_co.BoChon(Q, tren, cd, 8000.0)
        mh = tron_co.MoHinhDai({(1,) * len(Q): 700.0 * len(Q)}, [700 * 1500 * 0.8] * len(Q), 1500)
        kh = bo.chon(mh, that or {}, set(cam), 2.0)
        if kh:
            for s, (q, t) in enumerate(zip(Q, tren)):
                self.assertTrue(q <= sum(v[s] * p for v, p in kh) <= t, (kh, Q))
            self.assertLessEqual(bo.so_lan(kh), cd["max_lan_cat"])
            self.assertTrue(all(sum(v) <= cd["max_bo"] for v, _ in kh))
        return kh

    def test_tron_co_de_bot_lan_cat(self):
        self.assertEqual(self.chon([30, 30, 60]), [((1, 1, 2), 30)])

    def test_gioi_han(self):
        self.chon([37, 83, 61], min_lop=5)
        self.chon([37, 83, 61], lop_chan=True)
        self.chon([37, 83, 61, 20, 11], cat_du=3)
        self.chon([900, 700, 400], max_lan_cat=20)
        self.assertIsNone(self.chon([900, 700, 400], max_lan_cat=2))

    def test_so_do_cam_va_so_do_that(self):
        self.assertNotIn((1, 1, 2), dict(self.chon([30, 30, 60], cam=[(1, 1, 2)])))
        # sơ đồ (1,1,2) đo thật rất dài thì phải đổi sang cách khác
        self.assertNotIn((1, 1, 2), dict(self.chon([30, 30, 60], that={(1, 1, 2): 4900.0})))


@unittest.skipIf(os.name == "nt", "trên Windows hỏi thẳng hệ điều hành, không đọc /proc/cpuinfo")
class BanNhanh(unittest.TestCase):
    """Chọn `nest_avx2`: chỉ khi có file và CPU chạy được, còn lại dùng bản thường."""

    def test_chon(self) -> None:
        from ke_hoach.chay import ban_nhanh
        with tempfile.TemporaryDirectory() as t:
            nest = Path(t) / "nest"
            nest.write_bytes(b"")
            self.assertEqual(ban_nhanh(str(nest)), str(nest))
            nest.with_name("nest_avx2").write_bytes(b"")
            for chu, mong in (("flags : sse2 fma avx2", "nest_avx2"), ("flags : sse2", "nest")):
                with self.subTest(chu), mock.patch("os.name", "posix"), mock.patch.object(Path, "read_text", return_value=chu):
                    self.assertEqual(Path(ban_nhanh(str(nest))).name, mong)

    @unittest.skipUnless(tim_hoac_build_cpp(), "cần lõi C++")
    def test_ban_nhanh_sap(self) -> None:
        """`nest_avx2` sập (Windows từng bị) thì đổi về bản thường, vẫn ra kế hoạch."""
        from ke_hoach.chay import lap_ke_hoach
        with tempfile.TemporaryDirectory() as t:
            nest = Path(t) / "nest"
            shutil.copy2(tim_hoac_build_cpp(), nest)
            gia = Path(t) / "nest_avx2"
            gia.write_text("#!/bin/sh\necho x >> \"$0.dem\"\nkill -SEGV $$\n", encoding="utf-8")
            gia.chmod(0o755)
            vao = {"rap": {"mau": "r01_quan_jean"}, "co": [{"ten": "M", "so_luong": 20}], "cai_dat": {"giay": 15}}
            with mock.patch("ke_hoach.chay.tim_hoac_build_cpp", return_value=str(nest)), \
                    mock.patch("ke_hoach.chay.ban_nhanh", return_value=str(gia)):
                kq = lap_ke_hoach(vao, Path(t) / "ra")
            self.assertTrue(kq["phuong_an"])
            self.assertLessEqual(len(Path(f"{gia}.dem").read_text().split()), 8)  # chỉ các lượt đầu chạy song song mới gặp


@unittest.skipUnless(tim_hoac_build_cpp(), "cần lõi C++")
class ChiaLop(unittest.TestCase):
    """`nest chia`: chia đơn theo véc-tơ số lớp, không cần OR-Tools."""

    def chia(self, Q, b, giay=0.5, that=None, cam=(), gia=8333.3, **them):
        cd = {**D.MAC_DINH, "dai_ban_mm": 5040, "dau_ban_mm": 40, "max_lop": 30, "max_bo": 6, "max_lan_cat": 36, **them}
        tren = [tran_cat(q, cd) for q in Q]
        bo = tron_co.BoChon(Q, tren, cd, gia, 2)
        mh = tron_co.MoHinhDai.__new__(tron_co.MoHinhDai)
        mh.a, mh.b = 200.0, b
        kh = bo.chon_chia(tim_hoac_build_cpp(), mh, that or {}, set(cam), giay)
        if kh:
            for s, (q, t) in enumerate(zip(Q, tren)):
                self.assertTrue(q <= sum(v[s] * p for v, p in kh) <= t, (kh, Q))
            self.assertLessEqual(bo.so_lan(kh), cd["max_lan_cat"])  # so_lan khác None: đúng luật lớp
            self.assertTrue(all(sum(v) <= cd["max_bo"] and v not in cam and (that or {}).get(v, mh(v)) <= bo.D * 1.005
                                for v, _ in kh), kh)
            self.assertLessEqual(len(kh), 9)
        return kh

    def test_dung_so_va_moi_gioi_han(self):
        b = [700.0] * 3
        self.assertEqual(self.chia([30, 30, 60], b), [((1, 1, 2), 30)])
        self.chia([37, 83, 61], b, min_lop=5)
        self.chia([37, 83, 61], b, lop_chan=True)
        self.chia([37, 83, 61], b, cat_du=3)
        self.chia([900, 700, 400], b, max_lan_cat=20)
        self.assertIsNone(self.chia([900, 700, 400], b, 0.2, max_lan_cat=2))
        self.assertNotIn((1, 1, 2), dict(self.chia([30, 30, 60], b, cam=[(1, 1, 2)])))
        self.assertNotIn((1, 1, 2), dict(self.chia([30, 30, 60], b, that={(1, 1, 2): 4900.0})))

    def test_cc_000120(self):
        """Số lượng và diện tích của đơn train cc_000120: phải ra 2 lần cắt trong 1 giây."""
        Q = [240, 380, 475, 630, 590, 590, 555, 335, 225, 110, 60, 30]
        A = [41971, 43382, 44813, 46264, 47735, 49227, 50739, 52271, 53824, 55397, 56990, 58603]
        t0 = time.monotonic()
        kh = self.chia(Q, [a / 1400 / 0.84 for a in A], 0.8, dai_ban_mm=8000, max_lop=80, max_bo=60)
        self.assertLess(time.monotonic() - t0, 2.0)
        self.assertEqual(sum(-(-p // 80) for _, p in kh), 2)


class DocDon(unittest.TestCase):
    """Đơn sai phải bị chặn với câu dễ hiểu."""

    def test_bu_co(self):
        g = D.doc_mau("r01_quan_jean")["pieces"][0]["vertices"]
        v = D.doc_don({**VAO, "rap": {"mau": "r01_quan_jean"}, "co": [{"ten": "M", "so_luong": 1}],
                       "cai_dat": {"co_doc": 3, "co_ngang": 2}})["sizes"][0]["pieces"][0]["vertices"]
        self.assertAlmostEqual(v[4][0], g[4][0] / 0.97, 5)
        self.assertAlmostEqual(v[4][1], g[4][1] / 0.98, 5)

    def test_hai_muc_wash_chung_don(self):
        """Cùng cỡ M, hai mức wash: mỗi dòng bù co riêng, cùng dùng rập cỡ M."""
        cat = [{"ten": "M", "so_luong": 5}, {"ten": "M W2", "rap_co": "M", "so_luong": 3, "co_doc": 8, "co_ngang": 4}]
        g = D.doc_mau("r01_quan_jean")["pieces"][0]["vertices"]
        for rap in ({"mau": "r01_quan_jean"}, {"sizes": [{"size": "M", "pieces": D.doc_mau("r01_quan_jean")["pieces"]}]}):
            a, b = D.doc_don({**VAO, "rap": rap, "co": cat, "cai_dat": {"co_doc": 3, "co_ngang": 2}})["sizes"]
            self.assertAlmostEqual(a["pieces"][0]["vertices"][4][0], g[4][0] / 0.97, 5)
            self.assertAlmostEqual(b["pieces"][0]["vertices"][4][0], g[4][0] / 0.92, 5)
            self.assertAlmostEqual(b["pieces"][0]["vertices"][4][1], g[4][1] / 0.96, 5)
        with self.assertRaises(D.LoiDon):
            D.doc_don({**VAO, "co": [{**cat[0], "co_doc": 30}]})

    def test_tron_co_lech_van_bao_ngoai(self):
        q = D.phong([{"id": "o", "quantity": 1, "radius": 10}], 1.1, 1.0)[0]["vertices"]
        giua = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(q, q[1:] + q[:1])]
        self.assertTrue(all((x / 11) ** 2 + (y / 10) ** 2 >= 1 - 1e-6 for x, y in giua))

    def test_cat_du(self):
        cd = {**D.MAC_DINH, "cat_du": 3}
        self.assertEqual([D.tran_cat(n, cd) for n in (1, 33, 34, 100)], [1, 33, 35, 103])
        self.assertEqual(D.tran_cat(37, {**D.MAC_DINH, "lop_chan": True}), 38)

    def test_don_sai(self):
        vuong = [[0, 0], [100, 0], [100, 100], [0, 100]]
        sai = [
            {}, [], None, {**VAO, "co": []}, {**VAO, "co": [{"ten": "S", "so_luong": 0}]}, {**VAO, "co": [{"ten": "S", "so_luong": 1.5}]},
            {**VAO, "co": [{"ten": "S", "so_luong": True}]}, {**VAO, "co": [{"ten": "S", "so_luong": 1}] * 2}, {**VAO, "rap": {"mau": "../x"}},
            {**VAO, "rap": {"pieces": []}}, {**VAO, "cai_dat": {"kho_mm": float("nan")}}, {**VAO, "cai_dat": {"kho_mm": 100}},
            {**VAO, "cai_dat": {"min_lop": 90}}, {**VAO, "cai_dat": {"huong": "tu_do", "co_doc": 3}}, {**VAO, "cai_dat": {"la": 1}},
            {**VAO, "rap": {"pieces": [{"id": "a", "vertices": [[0, 0], [100, 100], [100, 0], [0, 100]]}]}},
            {**VAO, "rap": {"pieces": [{"id": "a", "vertices": [[0, 0], [10, 0], [10, 1600], [0, 1600]]}]}},
            {**VAO, "rap": {"pieces": [{"id": "a", "vertices": vuong}, {"id": "a", "vertices": vuong}]}},
            {**VAO, "co": [{"ten": "S", "so_luong": 10 ** 400}]}, {**VAO, "cai_dat": {"huong": {}}}, {**VAO, "cai_dat": [1]},
            {**VAO, "rap": {"pieces": [{"id": "a", "radius": 10 ** 400}]}}, {**VAO, "cai_dat": {"dai_ban_mm": 500, "dau_ban_mm": 450}},
            {**VAO, "rap": {"sizes": [{"size": "XL", "pieces": [{"id": "a", "vertices": vuong}]}]}},
        ]
        for x in sai:
            with self.assertRaises(D.LoiDon, msg=str(x)[:120]):
                D.doc_don(copy.deepcopy(x))

    def test_chieu_kim_dong_ho_van_nhan(self):
        d = D.doc_don({**VAO, "rap": {"pieces": [{"id": "a", "vertices": [[0, 0], [0, 100], [100, 100], [100, 0]]}]}})
        self.assertGreater(D._dien_tich_dau(d["sizes"][0]["pieces"][0]["vertices"]), 0)

    def test_don_qua_lon(self):
        with self.assertRaisesRegex(D.LoiDon, "lần cắt"):
            D.doc_don({**VAO, "co": [{"ten": "M", "so_luong": 20000}], "cai_dat": {"max_lan_cat": 1}})

    def test_so_lan_cat_tu_tinh_theo_don(self):
        lon = {**VAO, "rap": {"mau": "r01_quan_jean"}, "co": [{"ten": t, "so_luong": 2000} for t in ("S", "M", "L")], "cai_dat": {}}
        nen = D.doc_don(copy.deepcopy(lon))["cai_dat"]["max_lan_cat"]
        self.assertGreater(nen, D.MAC_DINH["max_lan_cat"])
        self.assertEqual(D.doc_don({**lon, "cai_dat": {"max_lan_cat": None}})["cai_dat"]["max_lan_cat"], nen)
        self.assertEqual(D.doc_don({**lon, "cai_dat": {"max_lan_cat": 40}})["cai_dat"]["max_lan_cat"], 40)
        nho = D.doc_don({**VAO, "cai_dat": {}})  # đơn nhỏ giữ mức mặc định
        self.assertEqual(nho["cai_dat"]["max_lan_cat"], D.MAC_DINH["max_lan_cat"])
        self.assertEqual(D.goi_y_don(lon)["goi_y"], nen)
        with self.assertRaisesRegex(D.LoiDon, rf"tăng số lần cắt tối đa lên {nen} \(ít nhất \d+\)"):
            D.doc_don({**lon, "cai_dat": {"max_lan_cat": 1}})

    def test_it_hon_so_lop_toi_thieu(self):
        with self.assertRaisesRegex(D.LoiDon, "giảm số lớp tối thiểu xuống không quá 7"):
            D.doc_don({**VAO, "cai_dat": {"min_lop": 60}})

    def test_phu_99_phan_tram_khong_bi_chan(self):
        o = {"pieces": [{"id": "a", "vertices": [[0, 0], [495, 0], [495, 900], [0, 900]]}]}
        D.doc_don({"rap": o, "co": [{"ten": "M", "so_luong": 100}],
                   "cai_dat": {"kho_mm": 900, "dai_ban_mm": 5040, "max_lop": 10, "max_lan_cat": 1}})

    def test_canh_bao_don_vi_va_co_la(self):
        nho = {"pieces": [{"id": "a", "vertices": [[0, 0], [50, 0], [50, 30], [0, 30]]}]}
        cb = " ".join(D.doc_don({**VAO, "rap": nho, "co": [{"ten": "28", "so_luong": 1}, {"ten": "M", "so_luong": 1}]})["canh_bao"])
        self.assertIn("đơn vị", cb)
        self.assertIn("28", cb)


class XuatFile(unittest.TestCase):
    """CSV, SVG, DXF."""

    SD = {"id": "s1", "W": 100, "dai_mm": 200.0, "bo": {"<S>": 1},
          "manh": [{"co": "<S>", "bo": 1, "id": "a&b", "nguoc": False, "dinh": [[0, 0], [50, 0], [0, 50]]},
                   {"co": "<S>", "bo": 1, "id": "nút", "nguoc": False, "tam": [100, 50], "r": 10}]}

    def test_svg_dxf(self):
        import xml.etree.ElementTree as ET
        goc = ET.fromstring(svg_so_do(self.SD))
        self.assertEqual(len(goc.findall(".//{http://www.w3.org/2000/svg}title")), 2)
        d = dxf_so_do(self.SD).decode("ascii").split("\r\n")
        self.assertEqual((d.count("POLYLINE"), d.count("CIRCLE"), d.count("VERTEX")), (2, 1, 7))
        ma = [int(x) for x in d[:-1][::2]]  # mã nhóm và giá trị xen kẽ
        self.assertTrue(all(0 <= m <= 70 for m in ma))

    def test_csv(self):
        pa = {"so_lan_cat": 1, "tong_vai_m": 1.5, "do_phu": 0.8, "so_do": [
            {"id": "s7", "stt": 1, "bo": {"=1+1": 2}, "so_bo": 2, "tong_lop": 5, "lop_tung_lan": [5], "dai_mm": 260.0, "do_phu": .8, "vai_m": 1.5}]}
        c = csv_ke_hoach(pa, ["=1+1"]).decode("utf-8-sig").splitlines()
        self.assertIn("Sơ đồ 1;2;2;5;5;0,260;80,0;1,50", c)
        self.assertTrue(c[-1].startswith("Tổng cắt;10;"))


@unittest.skipUnless(tim_hoac_build_cpp(), "chưa có lõi C++")
class SuaTay(unittest.TestCase):
    """Sửa sơ đồ bằng tay và chia cuộn vải, trên đơn mẫu đã tính sẵn."""

    @classmethod
    def setUpClass(cls):
        cls.goc = next(DON_MAU.glob("*/job.json")).parent
        cls.don = D.doc_don(json.loads((cls.goc / "don.json").read_text(encoding="utf-8")))
        cls.kq = json.loads((cls.goc / "ket_qua.json").read_text(encoding="utf-8"))
        s = cls.kq["phuong_an"][0]["so_do"][0]
        cls.sd = json.loads((cls.goc / "so-do" / f"{s['id']}.json").read_text(encoding="utf-8"))

    def test_khong_doi_thi_van_hop_le(self):
        tat_ca = {str(i): [0, 0, False] for i in range(len(self.sd["manh"]))}
        for doi in ({}, tat_ca):
            b = S.kiem(self.don, self.sd, S.ap_dung(self.sd, self.don["sizes"], doi))
            self.assertTrue(b["hop_le"], b["loi"])
            self.assertAlmostEqual(b["dai_mm"], self.sd["dai_mm"], 5)

    def test_de_len_nhau_va_ra_ngoai_bi_bat(self):
        b = S.kiem(self.don, self.sd, S.ap_dung(self.sd, self.don["sizes"], {"0": [40, 0, False]}))
        self.assertFalse(b["hop_le"])
        self.assertIn(0, b["cham"])
        self.assertIn("1 mm", b["loi"][0])
        self.assertIn("khổ vải", " ".join(S.kiem(self.don, self.sd, S.ap_dung(self.sd, self.don["sizes"], {"0": [0, 5000, False]}))["loi"]))

    def test_quay_giu_khung_bao(self):
        a, b = self.sd["manh"][0], S.ap_dung(self.sd, self.don["sizes"], {"0": [0, 0, True]})[0]
        for k in (0, 1):
            self.assertAlmostEqual(min(p[k] for p in a["dinh"]), min(p[k] for p in b["dinh"]), 5)
        self.assertNotEqual(a["nguoc"], b["nguoc"])

    def test_luu_doi_dung_tong_vai(self):
        cuoi = max(range(len(self.sd["manh"])), key=lambda i: max(p[0] for p in self.sd["manh"][i]["dinh"]))
        # kéo hẳn ra sau mọi mảnh: mảnh cuối có thể có mảnh nhỏ nằm lọt trong hõm bên phải, dời ít thì chạm mảnh đó
        dx = round(self.sd["dai_mm"] - min(p[0] for p in self.sd["manh"][cuoi]["dinh"])) + 5
        with tempfile.TemporaryDirectory() as t:
            tm = Path(t) / "x"
            shutil.copytree(self.goc, tm)
            manh = S.ap_dung(self.sd, self.don["sizes"], {str(cuoi): [dx, 0, False]})
            b = S.kiem(self.don, self.sd, manh)
            self.assertTrue(b["hop_le"], b["loi"])
            ma = S.luu(tm, self.don, copy.deepcopy(self.kq), self.sd, manh, b)
            p, q = self.kq["phuong_an"][0], json.loads((tm / "ket_qua.json").read_text(encoding="utf-8"))["phuong_an"][0]
            self.assertEqual(q["so_do"][0]["id"], ma)
            self.assertAlmostEqual(q["tong_vai_m"] - p["tong_vai_m"], dx / 1000 * p["so_do"][0]["tong_lop"], 1)
            self.assertLess(q["do_phu"], p["do_phu"])

    def test_du_lieu_xau(self):
        for doi in (None, [], {"a": [0, 0, False]}, {"99999": [0, 0, False]}, {"0": [0, 0]}, {"0": [float("nan"), 0, False]}, {"0": [1, 1, 1]}):
            with self.assertRaises(D.LoiDon):
                S.ap_dung(self.sd, self.don["sizes"], doi)

    def test_chia_cuon(self):
        sd = [{"stt": 1, "dai_mm": 5960, "tong_lop": 10}, {"stt": 2, "dai_mm": 2960, "tong_lop": 7}]  # 6 m và 3 m mỗi lớp kể cả 4 cm
        r = K.chia(sd, [("A", 30), ("B", 27), ("C", 27), ("D", 50)], [("1 M", 900)], 40)
        for j, s in enumerate(sd):
            self.assertEqual(sum(c["lop"].get(str(s["stt"]), 0) for c in r["cuon"]), s["tong_lop"])
        for c in r["cuon"]:
            self.assertGreaterEqual(c["con_m"], 0)
        self.assertEqual((r["mo"], r["dau_cuon_m"]), (3, 3.0) if K.cp_model else (r["mo"], r["dau_cuon_m"]))  # 84 m là ít nhất để đủ 81 m
        with self.assertRaisesRegex(D.LoiDon, "cần"):
            K.chia(sd, [("A", 30)], [], 40)
        with self.assertRaisesRegex(D.LoiDon, "trọn lớp"):
            K.chia(sd, [(str(i), 5.9) for i in range(20)], [], 40)


class ChayThat(unittest.TestCase):
    """Cả đường đi: máy chủ, tiến trình tính, lõi C++, tải file."""

    @classmethod
    def setUpClass(cls):
        cls.tam = tempfile.TemporaryDirectory()
        cls.sv = tao_may_chu("127.0.0.1", 0, Path(cls.tam.name))
        threading.Thread(target=cls.sv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.sv.shutdown()
        cls.sv.RequestHandlerClass.quan_ly.tat()
        cls.sv.server_close()
        cls.tam.cleanup()

    def goi(self, pp, d, than=None, dau=None):
        c = http.client.HTTPConnection("127.0.0.1", self.sv.server_address[1], timeout=20)
        c.request(pp, d, None if than is None else json.dumps(than), {"Content-Type": "application/json", **(dau or {})})
        r = c.getresponse()
        b = r.read()
        c.close()
        return r.status, (json.loads(b) if "json" in r.headers["Content-Type"] else b)

    def cho(self, ma, xong=("xong", "loi", "huy"), giay=40):
        het = time.time() + giay
        while time.time() < het:
            j = self.goi("GET", f"/api/jobs/{ma}")[1]
            if j["trang_thai"] in xong:
                return j
            time.sleep(0.2)
        self.fail(f"quá giờ: {j['trang_thai']} {j['buoc']}")

    def test_mot_don(self):
        ma = self.goi("POST", "/api/jobs", {**VAO, "cai_dat": {"giay": 15, "co_doc": 3, "lop_chan": True}})[1]["id"]
        hai = self.goi("POST", "/api/jobs", VAO)[1]["id"]
        self.assertEqual(self.goi("GET", f"/api/jobs/{hai}")[1]["trang_thai"], "cho")
        self.assertEqual(self.goi("POST", f"/api/jobs/{hai}/huy", {})[0], 200)
        j = self.cho(ma)
        self.assertEqual(j["trang_thai"], "xong", j["loi"])
        self.assertLessEqual(j["giay_da_chay"], 16.5)
        self.assertFalse(j["ket_qua"]["ban_tam"])
        for pa in j["ket_qua"]["phuong_an"]:
            cat = {t: sum(s["bo"].get(t, 0) * s["tong_lop"] for s in pa["so_do"]) for t in ("S", "M")}
            self.assertEqual(cat, {"S": 8, "M": 12})
            self.assertAlmostEqual(pa["tong_vai_m"], sum(s["tong_lop"] * (s["dai_mm"] + 40) for s in pa["so_do"]) / 1000, 2)
            for s in pa["so_do"]:
                self.assertTrue(all(x % 2 == 0 for x in s["lop_tung_lan"]))
                sd = self.goi("GET", f"/api/jobs/{ma}/so-do/{s['id']}.json")[1]
                self.assertEqual(sd["bo"], s["bo"])
                self.assertEqual(len(sd["manh"]), 16 * s["so_bo"])
                self.assertEqual(self.goi("GET", f"/api/jobs/{ma}/{pa['id']}/{s['stt']}.dxf")[0], 200)
            self.assertEqual(self.goi("GET", f"/api/jobs/{ma}/{pa['id']}.csv")[0], 200)
        self.assertEqual(self.goi("POST", f"/api/jobs/{hai}/xoa", {})[0], 200)
        self.assertNotIn(hai, [x["id"] for x in self.goi("GET", "/api/jobs")[1]])

    def test_don_mau_va_nap_lai(self):
        ma = self.goi("POST", "/api/jobs", VAO)[1]["id"]
        self.assertEqual(self.goi("GET", f"/api/jobs/{ma}/don.json")[1], VAO)
        self.assertEqual(self.goi("POST", f"/api/jobs/{ma}/xoa", {})[0], 200)
        for j in [x for x in self.goi("GET", "/api/jobs")[1] if x["mau"]]:
            d = self.goi("GET", f"/api/jobs/{j['id']}")[1]
            self.assertEqual(d["trang_thai"], "xong")
            for pa in d["ket_qua"]["phuong_an"]:
                for s in pa["so_do"]:
                    self.assertEqual(self.goi("GET", f"/api/jobs/{j['id']}/so-do/{s['id']}.json")[0], 200)
                    self.assertEqual(self.goi("GET", f"/api/jobs/{j['id']}/{pa['id']}/{s['stt']}.svg")[0], 200)
            self.assertEqual(self.goi("POST", f"/api/jobs/{j['id']}/xoa", {})[0], 404)

    def test_may_chu_thu_hai_khong_pha_don(self):
        ma = self.goi("POST", "/api/jobs", VAO)[1]["id"]
        self.cho(ma, ("chay",))
        with self.assertRaises(OSError):
            tao_may_chu("127.0.0.1", self.sv.server_address[1], Path(self.tam.name))
        with self.assertRaises(DangDung):
            tao_may_chu("127.0.0.1", 0, Path(self.tam.name))
        self.assertEqual(self.goi("GET", f"/api/jobs/{ma}")[1]["trang_thai"], "chay")
        self.goi("POST", f"/api/jobs/{ma}/xoa", {})

    def test_dung_giua_chung(self):
        ma = self.goi("POST", "/api/jobs", {**VAO, "cai_dat": {"giay": 60}})[1]["id"]
        self.cho(ma, ("chay",))
        time.sleep(1.5)
        t = time.time()
        self.assertEqual(self.goi("POST", f"/api/jobs/{ma}/huy", {})[0], 200)
        self.assertLess(time.time() - t, 3)
        self.assertEqual(self.goi("GET", f"/api/jobs/{ma}")[1]["trang_thai"], "huy")

    def test_chan_yeu_cau_la(self):
        self.assertEqual(self.goi("POST", "/api/jobs", VAO, {"Origin": "http://ke-xau.vn"})[0], 403)
        self.assertEqual(self.goi("POST", "/api/jobs", VAO, {"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.goi("GET", "/api/jobs", None, {"Host": "ke-xau.vn"})[0], 403)
        self.assertEqual(self.goi("POST", "/api/jobs", {"co": []})[0], 400)
        self.assertEqual(self.goi("POST", "/api/jobs", {**VAO, "ten": "\ud800"})[0], 400)
        for d in ("/static/../server.py", "/static/%2e%2e/server.py", "/api/jobs/..", "/api/jobs/x/so-do/s1.json", "/api/mau/x", "/static/%00"):
            self.assertEqual(self.goi("GET", d)[0], 404, d)


class MoLai(unittest.TestCase):
    """Tắt máy chủ giữa chừng thì lần sau tính lại."""

    def test_don_do_dang(self):
        from ke_hoach.server import QuanLy
        with tempfile.TemporaryDirectory() as t:
            tm = Path(t) / "20260101-000000-aaaaaa"
            tm.mkdir()
            (tm / "don.json").write_text(json.dumps({**VAO, "co": []}), encoding="utf-8")
            (tm / "job.json").write_text(json.dumps({
                "id": tm.name, "ten": "x", "tao_luc": "", "trang_thai": "chay", "loi": None, "canh_bao": [], "giay_toi_da": 15, "tong_bo": 1,
                "so_co": 1, "bat_dau": 1.0, "ket_thuc": None, "don": {}}), encoding="utf-8")
            q = QuanLy(Path(t))
            het = time.time() + 15
            while q.chi_tiet(tm.name)["trang_thai"] not in ("loi", "xong") and time.time() < het:
                time.sleep(0.1)
            j = q.chi_tiet(tm.name)
            q.tat()
            self.assertEqual((j["trang_thai"], j["loi"]), ("loi", "Đơn chưa có cỡ nào"))


if __name__ == "__main__":
    unittest.main()
