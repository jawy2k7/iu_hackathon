"""Test cho phương án mới (team chốt 11/12/2026): góc MBR < 5° (ý 4), thứ tự "rect" (ý 2),
cặp khác loại (ý 3) + nước thử lại M6 đổi kiểu ghép (hướng c), GLS chống lặp (ý 5).
Chạy: uv run --with pytest python -m pytest -q tests/test_pa_moi.py
"""
from __future__ import annotations

import math
import os
import random
import unittest

import numpy as np

from src import geometry as G
from src import placer as P
from src import retry as R
from src.gls import OV_TOL, init_overlap
from src.io_json import read_problem, to_placements
from src.timer import Deadline
from src.verifier import PieceType, load_problem, verify

HERE = os.path.dirname(os.path.abspath(__file__))
STRESS = os.path.join(HERE, "stress")

# chữ U 100 x 60, khe giữa rộng 40 sâu 40; khối 36 x 36 lọt khe (36 + 2 khe 1,001 < 40). Cặp U + khối gần thành hình chữ nhật,
# còn hai chữ U xoay 180° chỉ móc được một càng vào khe: cặp khác loại phải thắng cặp 180°.
U = [(0, 0), (100, 0), (100, 60), (70, 60), (70, 20), (30, 20), (30, 60), (0, 60)]
KHOI = [(0, 0), (36, 0), (36, 36), (0, 36)]


def _types() -> list[PieceType]:
    return [PieceType("U", 1, pts=[(float(x), float(y)) for x, y in U]),
            PieceType("khoi", 1, pts=[(float(x), float(y)) for x, y in KHOI])]


def _members_types(p: P.Prepared, s: int) -> set[int]:
    return {p.shapes[m].type_idx for m, _, _ in p.shapes[s].members}


def _layout(p: P.Prepared, types: list[PieceType], placed, n: int) -> list:
    pieces = [(t, s, x, y) for t in range(len(types)) for s, x, y in placed[t][: n * p.qty[t]]]
    return [(t, p.shapes[s].theta, x - p.shapes[s].ox, y - p.shapes[s].oy) for t, s, x, y in pieces]


def _inp(types: list[PieceType], L: float, W: float) -> dict:
    return {"L": L, "W": W, "pieces": [{"id": t.id, "quantity": t.quantity, "vertices": [list(v) for v in t.pts]}
                                       for t in types]}


class TestGoc5(unittest.TestCase):
    def test_tilt(self) -> None:
        r = [(0.0, 0.0), (50.0, 0.0), (50.0, 10.0), (0.0, 10.0)]
        for deg in (0.0, 3.0, 4.9, 5.1, 20.0, 44.0):
            self.assertAlmostEqual(P.tilt_deg(G.rotate(r, math.radians(deg))), deg, places=6)

    def test_mbr5_chon_goc(self) -> None:
        r = [(0.0, 0.0), (50.0, 0.0), (50.0, 10.0), (0.0, 10.0)]
        lech3 = G.rotate(r, math.radians(3))
        lech8 = G.rotate(r, math.radians(8))
        self.assertEqual(P.angle_set(lech3, 1000, 1000, "mbr5"), P.angle_set(lech3, 1000, 1000, "mbr"))
        self.assertEqual(P.angle_set(lech8, 1000, 1000, "mbr5"), P.angle_set(lech8, 1000, 1000, "goc"))


class TestThuTuRect(unittest.TestCase):
    def test_uu_tien(self) -> None:
        to_lom = PieceType("to_lom", 1, pts=[(0, 0), (90, 0), (90, 90), (45, 10), (0, 90)])  # to nhưng xa chữ nhật
        cn = PieceType("cn", 1, pts=[(0, 0), (60, 0), (60, 40), (0, 40)])  # gần chữ nhật, nhỏ hơn
        nho = PieceType("nho", 4, pts=[(0, 0), (5, 0), (5, 5), (0, 5)])  # chữ nhật nhưng quá nhỏ
        self.assertEqual(P.type_order([to_lom, cn, nho], [], [], "area"), [0, 1, 2])
        self.assertEqual(P.type_order([to_lom, cn, nho], [], [], "rect"), [1, 0, 2])


class TestCapKhacLoai(unittest.TestCase):
    def test_tat_thi_nhu_cu(self) -> None:
        p = P.prepare(400.0, 300.0, _types(), angles="goc")
        self.assertFalse(any(len(_members_types(p, s)) > 1 for g in p.pair_groups for s in g))

    def test_u_va_khoi(self) -> None:
        types = _types()
        p = P.prepare(400.0, 300.0, types, angles="goc", cross_budget=5.0)
        cross = [s for s in p.pair_groups[0] if _members_types(p, s) == {0, 1}]
        self.assertTrue(cross, "phải có cặp U + khối")
        self.assertEqual(sorted(p.pair_groups[0]), sorted(p.pair_groups[1]))  # cùng cặp ở cả hai loại
        sh = p.shapes[cross[0]]
        self.assertGreater((types[0].area + types[1].area) / (sh.w * sh.h), 0.9)

    def test_blf_hop_le_va_du_bo(self) -> None:
        types = [PieceType("U", 2, pts=[(float(x), float(y)) for x, y in U]),
                 PieceType("khoi", 3, pts=[(float(x), float(y)) for x, y in KHOI])]
        L, W = 700.0, 250.0
        p = P.prepare(L, W, types, angles="goc", cross_budget=5.0)
        for inter in (True, False):
            n, placed = P._blf_run(p.shapes, p.arr, p.groups, p.pair_groups, p.qty, p.base_order, p.n_ub, 0,
                                   L, W, 8.0, Deadline(60), interleave=inter)
            self.assertGreater(n, 0)
            for t in range(len(types)):  # mỗi mảnh nằm đúng danh sách loại của nó
                self.assertTrue(all(p.shapes[m].type_idx == t for m, _, _ in placed[t]))
            rep = verify(_inp(types, L, W), {"placements": to_placements(types, _layout(p, types, placed, n))},
                         gap=1.0005)
            self.assertTrue(rep["valid"], rep)
            self.assertEqual(rep["n"], n)

    def test_tat_cap_theo_co(self) -> None:
        types = _types()
        p = P.prepare(400.0, 300.0, types, angles="goc", cross_budget=5.0)
        self.assertEqual(P.pairs_on(p.pair_groups, (True, False), p.shapes)[0], [])  # khối tắt: bỏ cặp U + khối
        self.assertEqual(P.pairs_on(p.pair_groups, (True, True), p.shapes), p.pair_groups)


class TestM6DoiKieuGhep(unittest.TestCase):
    """Ý 3 hướng c: lượt hỏng thì đổi kiểu ghép của loại hỏng (cặp 180° <-> cặp khác loại)."""

    def test_don_vi_va_cach_ghep_khac(self) -> None:
        p = P.prepare(400.0, 300.0, _types(), angles="goc", cross_budget=5.0)
        kinds = {u: len(p.units[u][1]) for u in range(len(p.units))}
        self.assertEqual([kinds[u] for u in p.pairing0], [2])  # mặc định: cặp U + khối
        self.assertIn(1, kinds.values())  # vẫn dựng hình cặp 180° của U để M6 đổi sang
        alts = R.pair_alternatives(p.units, p.pairing0, 0)
        self.assertTrue(alts)
        self.assertEqual([len(p.units[u][1]) for u in alts[0]], [1])
        self.assertEqual(R.pair_groups_of(p.units, p.pairing0, 2), p.pair_groups)

    def test_m6_trong_nuoc_di(self) -> None:
        p = P.prepare(400.0, 300.0, _types(), angles="goc", cross_budget=5.0)
        st = R.State((0, 1), (True, True), p.pairing0)
        c = R.move_candidates(st, 0, [4400.0, 1296.0], [True, True], {st}, random.Random(0), p.units)
        self.assertIn("M7", c)
        new = c["M7"][1]
        self.assertNotEqual(new.pairing, st.pairing)
        self.assertEqual(new.order, st.order)
        self.assertIn("M7", R.move_candidates(st, 0, [1.0, 1.0], [True, True], set(), random.Random(0), p.units))
        self.assertNotIn("M7", R.move_candidates(st, 0, [1.0, 1.0], [True, True], set(), random.Random(0)))

    def test_blf_phase_dung_m6_va_hop_le(self) -> None:
        path = os.path.join(HERE, "..", "..", "ITHackathon", "train", "set_000058.json")
        if not os.path.exists(path):
            self.skipTest("thiếu dataset train")
        inp, L, W, types = read_problem(path)
        p = P.prepare(L, W, types, angles="mbr5", order_base="rect", cross_budget=3.0)
        self.assertGreater(len(p.units), len(p.pairing0))
        moves: list[str] = []
        cfg = P.replace(P.CONFIGS["xk_mbr"], angles="mbr5")
        r = P.blf_phase(p, L, W, types, cfg, Deadline(30.0), Deadline(30.0), use_gls=False, retry="moi",
                        trial_log=lambda d: moves.append(d["move"]))
        self.assertIn("M7", moves)
        lay = [(t, p.shapes[s].theta, x - p.shapes[s].ox, y - p.shapes[s].oy) for t, s, x, y in r.pieces]
        rep = verify(inp, {"placements": to_placements(types, lay)}, gap=1.0005)
        self.assertTrue(rep["valid"], rep)
        self.assertEqual(rep["n"], r.n)


class TestGlsChongLap(unittest.TestCase):
    def test_kick_het_lan(self) -> None:
        types = [PieceType("a", 6, pts=[(0.0, 0.0), (40.0, 0.0), (40.0, 25.0), (0.0, 25.0)])]
        per = P.build_shapes(types, 1.001, 0.2, 300.0, 100.0)
        shapes = [sh for g in per for sh in g]
        for k, sh in enumerate(shapes):
            sh.members = [(k, 0.0, 0.0)]
        groups = [list(range(len(shapes)))]
        arr = P.Arrays(shapes)
        rng = random.Random(1)
        G_t = np.zeros(6, dtype=np.int64)
        G_s = np.zeros(6, dtype=np.int64)
        G_x = np.array([rng.uniform(0, 60) for _ in range(6)])
        G_y = np.array([rng.uniform(0, 60) for _ in range(6)])
        new = P._kick(shapes, arr, groups, G_t, G_s, G_x, G_y, 100.0, 8.0)
        self.assertIsNotNone(new)
        ov = np.zeros((6, 6))
        init_overlap(6, new[0], new[1], new[2], ov, arr.tup())
        self.assertLessEqual(ov.sum() / 2, OV_TOL)

    def test_solve_cac_che_do(self) -> None:
        """Giải trọn đề stress lõm (L, T, U, sao) với mọi cờ mới: nghiệm hợp lệ."""
        path = os.path.join(STRESS, "s10_concave_LTU_star.json")
        inp, L, W, types = read_problem(path)
        pf = tuple(P.replace(c, angles="mbr5") if c.angles == "mbr" else c for c in P.PORTFOLIO)
        for mode in ("chonglap", "tat"):
            n, layout = P.solve_layout(L, W, types, Deadline(12.0), portfolio=pf, gls_share=0.4, retry="moi",
                                       order_base="rect", cross_pairs=True, gls_mode=mode)
            rep = verify(inp, {"placements": to_placements(types, layout)}, gap=1.0005)
            self.assertTrue(rep["valid"], (mode, rep))
            self.assertEqual(rep["n"], n)


class TestGlsSuytDuoc(unittest.TestCase):
    """Phương án (a): GLS chỉ cho lượt suýt được (dải dư ≤ gls_gan_du × L), ngân sách cố định cuối giờ."""

    def _pha_dai(self, max_over: float | None) -> tuple[int, int, dict]:
        types = [PieceType("a", 2, pts=[(0.0, 0.0), (40.0, 0.0), (40.0, 25.0), (0.0, 25.0)])]
        L, W = 170.0, 60.0
        p = P.prepare(L, W, types)
        r = P.blf_phase(p, L, W, types, P.BlfConfig("goc"), Deadline(5.0), Deadline(5.0), use_gls=False)
        info: dict = {}
        n, _ = P._strip_phase(p.shapes, p.arr, p.groups, r.pair_groups, p.qty, r.order, r.n, r.pieces,
                              p.n_ub, L, W, 8.0, Deadline(5.0), random.Random(0), max_over=max_over, info=info)
        return r.n, n, info

    def test_du_qua_nhieu_thi_bo(self) -> None:
        n0, n, info = self._pha_dai(max_over=-1.0)  # ngưỡng âm: lượt nào cũng "dư quá nhiều"
        self.assertTrue(info["skipped"])
        self.assertIn("over", info)
        self.assertEqual(n, n0)
        self.assertEqual(info["ok"], 0)

    def test_khong_nguong_thi_chay_nhu_cu(self) -> None:
        n0, n, info = self._pha_dai(max_over=None)
        self.assertNotIn("skipped", info)
        self.assertGreaterEqual(n, n0)
        self.assertEqual(info["ok"], n - n0)

    def _ban_sua(self, max_over: float, co: str = "mot") -> tuple[list | None, dict, P.Prepared, float]:
        """Bản sửa giả: lượt 3 bộ chỉ đặt được 7/12 mảnh (bỏ bớt mảnh cuối); dải rộng nên đặt nốt là vừa."""
        types = [PieceType("a", 2, pts=[(0.0, 0.0), (40.0, 0.0), (40.0, 25.0), (0.0, 25.0)]),
                 PieceType("b", 2, pts=[(0.0, 0.0), (20.0, 0.0), (20.0, 15.0), (0.0, 15.0)])]
        L, W = 400.0, 60.0
        p = P.prepare(L, W, types)
        no_pairs = [[] for _ in p.qty]
        n, placed = P._blf_run(p.shapes, p.arr, p.groups, no_pairs, p.qty, p.base_order, 3, 0, L, W, 8.0,
                               Deadline(5.0))
        self.assertEqual(n, 3)
        pieces = [(t, s, x, y) for t in range(len(p.qty)) for s, x, y in placed[t]][:7]
        info: dict = {}
        got = P._gls_ban_sua(p.shapes, p.arr, p.groups, p.qty, p.base_order, 3, [(7 / 12, pieces)], L, W, 8.0,
                             Deadline(5.0), random.Random(0), max_over, info, co=co)
        return got, info, p, L

    def test_ban_sua_dat_not(self) -> None:
        got, info, p, L = self._ban_sua(max_over=0.02)
        self.assertIsNotNone(got)
        self.assertEqual(info["ok"], 1)
        self.assertLessEqual(info["over"], 0.0)  # đặt nốt là vừa, không cần co
        cnt = [sum(1 for t, *_ in got if t == u) for u in range(len(p.qty))]
        self.assertEqual(cnt, [3 * q for q in p.qty])
        self.assertLessEqual(max(x + p.arr.S_w[s] for _, s, x, _ in got), L + 1e-9)

    def test_ban_sua_nguong_chan(self) -> None:
        got, info, _, _ = self._ban_sua(max_over=-1.0)
        self.assertIsNone(got)
        self.assertTrue(info["skipped"])

    def test_solve_hop_le(self) -> None:
        """Đề stress lõm, nền mbr-moi (không GLS, thử lại moi) + GLS suýt được: nghiệm hợp lệ, có ghi stats."""
        inp, L, W, types = read_problem(os.path.join(STRESS, "s10_concave_LTU_star.json"))
        for nguon, du in (("ban_sua", 0.02), ("ban_sua", 1.0), ("bo_moi", 0.02), ("bo_moi", 1.0)):
            stats: dict = {}
            pf = tuple(P.replace(c, angles=P.cap_mbr(c.angles)) for c in P.portfolio_from_names("=xk_mbr"))
            n, layout = P.solve_layout(L, W, types, Deadline(12.0), portfolio=pf, use_gls=False, retry="moi",
                                       gls_gan=4.0, gls_gan_du=du, gls_gan_nguon=nguon, stats=stats)
            rep = verify(inp, {"placements": to_placements(types, layout)}, gap=1.0005)
            self.assertTrue(rep["valid"], (nguon, du, rep))
            self.assertEqual(rep["n"], n)
            if n < P.prepare(L, W, types).n_ub:
                self.assertEqual(stats["gls_gan"]["nguon"], nguon)


class TestPhuongAnA(unittest.TestCase):
    """Phương án A (13/12/2026): hạn giờ bên trong GLS, co nhiều bản sửa, mô hình xác suất gls_p."""

    def test_gls_rounds_dung_khi_het_gio(self) -> None:
        import time
        from src.gls import gls_rounds
        types = [PieceType("a", 1, pts=[(0.0, 0.0), (40.0, 0.0), (40.0, 25.0), (0.0, 25.0)])]
        p = P.prepare(200.0, 60.0, types)
        N, s0 = 8, p.groups[0][0]
        G_t, G_s = np.zeros(N, dtype=np.int64), np.full(N, s0, dtype=np.int64)
        G_x, G_y = np.zeros(N), np.zeros(N)  # 8 mảnh chồng hết lên nhau
        A = p.arr.tup()
        ov = np.zeros((N, N)); w = np.ones((N, N))
        init_overlap(N, G_s, G_x, G_y, ov, A)
        T_s0 = np.array([g[0] for g in p.groups], dtype=np.int64)
        T_ns = np.array([len(g) for g in p.groups], dtype=np.int64)
        tot = gls_rounds(5, N, G_t, G_s, G_x, G_y, w, ov, T_s0, T_ns, 200.0, 60.0, A, 30, 60, 120, 1,
                         time.monotonic() - 1.0)
        self.assertEqual(tot, -1.0)  # hạn đã qua: dừng ngay sau 4 lần dời, không chạy hết 5 vòng

    def test_gls_p_giam_theo_du(self) -> None:
        ps = [P.gls_p(o, 500, 100) for o in (0, 10, 30, 60, 120, 300)]
        self.assertEqual(ps[0], 1.0)
        self.assertTrue(all(a > b for a, b in zip(ps, ps[1:])), ps)
        self.assertGreater(P.gls_p(50, 200, 50), P.gls_p(50, 1000, 50))  # bố cục lớn khó co hơn

    def test_co_nhieu_dat_not(self) -> None:
        for co in ("nhieu", "ai"):
            got, info, p, L = TestGlsSuytDuoc()._ban_sua(max_over=0.02, co=co)
            self.assertIsNotNone(got, co)
            self.assertEqual(info["ok"], 1)
            self.assertEqual(len(info["thu"]), 1)
            self.assertEqual(info["thu"][0][-1], 1)
            cnt = [sum(1 for t, *_ in got if t == u) for u in range(len(p.qty))]
            self.assertEqual(cnt, [3 * q for q in p.qty])

    def test_co_nhieu_nguong_chan(self) -> None:
        got, info, _, _ = TestGlsSuytDuoc()._ban_sua(max_over=-1.0, co="nhieu")
        self.assertIsNone(got)
        self.assertTrue(info["skipped"])

    def test_solve_hop_le(self) -> None:
        inp, L, W, types = read_problem(os.path.join(STRESS, "s10_concave_LTU_star.json"))
        pf = tuple(P.replace(c, angles=P.cap_mbr(c.angles)) for c in P.portfolio_from_names("=xk_mbr"))
        for co, du in (("nhieu", 0.05), ("ai", 0.02)):
            stats: dict = {}
            n, layout = P.solve_layout(L, W, types, Deadline(12.0), portfolio=pf, use_gls=False, retry="moi",
                                       gls_gan=4.0, gls_gan_du=du, gls_gan_nguon="ban_sua", stats=stats,
                                       gls_sua_co=co)
            rep = verify(inp, {"placements": to_placements(types, layout)}, gap=1.0005)
            self.assertTrue(rep["valid"], (co, rep))
            self.assertEqual(rep["n"], n)
            if "gls_gan" in stats:
                self.assertEqual(stats["gls_gan"]["co"], co)


class TestBuoc3(unittest.TestCase):
    """Bước 3 (13/12/2026): AI (mô hình q_blf) chọn lúc chuyển BLF -> GLS theo từng đề (--gls-chuyen ai)."""

    def test_q_blf_don_dieu(self) -> None:
        self.assertGreater(P.q_blf(0.8, 0.5, 1, 3), P.q_blf(0.4, 0.5, 1, 3))  # còn nhiều giờ: dễ thành công hơn
        self.assertGreater(P.q_blf(0.5, 0.5, 1, 3), P.q_blf(0.5, 0.5, 9, 3))  # hỏng nhiều lượt: khó hơn
        v = P.toc_do_blf(0.5, 0.6, 3, 5, 5.0, 20.0, 93.0)
        self.assertGreaterEqual(v, 0.0)
        self.assertLessEqual(v, 1.0 / 20.0)  # tối đa 1 bộ trong cửa sổ

    def _chay(self, **patch) -> tuple[dict, int]:
        from unittest import mock
        inp, L, W, types = read_problem(os.path.join(STRESS, "s10_concave_LTU_star.json"))
        pf = tuple(P.replace(c, angles=P.cap_mbr(c.angles)) for c in P.portfolio_from_names("=xk_mbr"))
        stats: dict = {}
        with mock.patch.multiple(P, **patch):
            n, layout = P.solve_layout(L, W, types, Deadline(12.0), portfolio=pf, use_gls=False, retry="moi",
                                       gls_gan=4.0, gls_gan_du=0.02, gls_gan_nguon="ban_sua", stats=stats,
                                       gls_chuyen="ai")
        rep = verify(inp, {"placements": to_placements(types, layout)}, gap=1.0005)
        self.assertTrue(rep["valid"], rep)
        self.assertEqual(rep["n"], n)
        return stats, n

    def test_chuyen_som_hop_le(self) -> None:
        # luật luôn đồng ý từ đầu: chuyển ngay lần hỏi đầu tiên, GLS co theo xác suất ("ai")
        stats, _ = self._chay(CHUYEN_SOM_S=1e9, CHUYEN_RHO=1.0, CHUYEN_THETA=-1.0)
        g = stats.get("gls_gan")
        if g is not None and g.get("chuyen_info"):
            ci = g["chuyen_info"]
            self.assertTrue(ci["som"])
            self.assertEqual(ci["hoi"], 1)  # dừng BLF ngay lần hỏi đầu
            self.assertEqual(g["co"], "ai")
            self.assertGreater(g["left0_s"], 4.0)  # GLS được nhiều giờ hơn mốc cố định

    def test_khong_chuyen_som(self) -> None:
        # luật không bao giờ đồng ý: như mốc cố định, co theo gls_sua_co mặc định ("mot")
        stats, _ = self._chay(CHUYEN_SOM_S=1e9, CHUYEN_RHO=-1.0)
        g = stats.get("gls_gan")
        if g is not None:
            self.assertFalse((g.get("chuyen_info") or {}).get("som", False))
            self.assertEqual(g["co"], "mot")
            self.assertEqual(g["chuyen"], "ai")


if __name__ == "__main__":
    unittest.main()
