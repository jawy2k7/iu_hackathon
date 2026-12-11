"""Test cho danh mục cấu hình BLF (portfolio) và cận trên đã chứng minh (src/bounds.py)."""
from __future__ import annotations

import math
import os
import random
import unittest

from src import bounds as B
from src import geometry as G
from src.io_json import read_problem, to_placements
from src.placer import CONFIGS, PORTFOLIO, BlfConfig, portfolio_from_names, solve_layout, type_order, upper_bound
from src.timer import Deadline
from src.verifier import PieceType, verify

HERE = os.path.dirname(os.path.abspath(__file__))
STRESS = os.path.join(HERE, "stress")


def _star(k: int, r1: float, r2: float) -> list[tuple[float, float]]:
    return [(math.cos(i * math.pi / k) * (r1 if i % 2 == 0 else r2),
             math.sin(i * math.pi / k) * (r1 if i % 2 == 0 else r2)) for i in range(2 * k)]


class TestOffsetArea(unittest.TestCase):
    def test_convex_close_to_steiner(self) -> None:
        """Hình lồi: chặn dưới ≤ Steiner (đúng) và sát nó (< 0,01 mm²)."""
        sq = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0)]
        exact = 1e6 + 4000 * 0.5 + math.pi * 0.25
        lb = B.offset_area_lb(sq, 0.5)
        self.assertLessEqual(lb, exact)
        self.assertGreater(lb, exact - 0.01)
        self.assertAlmostEqual(B.offset_area_lb(sq[::-1], 0.5), lb, places=6)  # chiều đỉnh không ảnh hưởng

    def test_L_shape_below_exact(self) -> None:
        """Hình L: diện tích đúng = A + r·chu vi + r²(5π/4 − tan(π/4)); chặn dưới phải ≤ và sát."""
        Lsh = [(0, 0), (100, 0), (100, 20), (20, 20), (20, 100), (0, 100)]
        r = 0.5
        exact = G.polygon_area(Lsh) + r * G.perimeter(Lsh) + r * r * (5 * math.pi / 4 - 1)
        lb = B.offset_area_lb(Lsh, r)
        self.assertLessEqual(lb, exact + 1e-9)
        self.assertGreater(lb, exact - 0.05)

    def test_lower_bound_by_sampling(self) -> None:
        """Monte Carlo: chặn dưới không vượt diện tích P ⊕ đĩa r ước lượng (đếm điểm cách P ≤ r) quá sai số."""
        rng = random.Random(1)
        poly = _star(5, 30.0, 6.0)  # rất lõm, khe hẹp gần tâm
        r = 2.0
        lb = B.offset_area_lb(poly, r)
        xs = [x for x, _ in poly]
        ys = [y for _, y in poly]
        x0, x1, y0, y1 = min(xs) - r, max(xs) + r, min(ys) - r, max(ys) + r
        hit, N = 0, 60000
        n = len(poly)
        for _ in range(N):
            px, py = rng.uniform(x0, x1), rng.uniform(y0, y1)
            if B._inside(px, py, poly) or min(B._seg_dist(px, py, poly[i], poly[(i + 1) % n]) for i in range(n)) <= r:
                hit += 1
        est = hit / N * (x1 - x0) * (y1 - y0)
        sd = math.sqrt(hit * (1 - hit / N)) / N * (x1 - x0) * (y1 - y0)
        self.assertLessEqual(lb, est + 4 * sd)
        self.assertGreater(lb, G.polygon_area(poly))


class TestBounds(unittest.TestCase):
    def test_stress_expected_zero(self) -> None:
        """s02 (tròn 1502 > W), s03 (chữ nhật 1600 > W ở mọi góc): cận đã chứng minh = 0."""
        for f in ("s02_circle_n0.json", "s03_rect_n0.json"):
            _, L, W, types = read_problem(os.path.join(STRESS, f))
            self.assertEqual(B.proven_upper_bound(L, W, types)["best"], 0, f)

    def test_stress_bound_not_below_known(self) -> None:
        """Mọi bộ stress: cận ≥ n đã biết đạt được (s04: 1, s05: 2) và ≤ cận Steiner khe 1,0."""
        known = {"s04_rect_n1.json": 1, "s05_rect_n2.json": 2}
        for f in sorted(os.listdir(STRESS)):
            if not f.startswith("s"):
                continue
            _, L, W, types = read_problem(os.path.join(STRESS, f))
            b = B.proven_upper_bound(L, W, types)
            self.assertGreaterEqual(b["best"], known.get(f, 0), f)
            self.assertGreaterEqual(b["area"], upper_bound(L, W, types, 1.0), f)  # chặt chẽ thì không nhỏ hơn Steiner

    def test_disk_bound_formula(self) -> None:
        """Đĩa ρ = 700 trong khổ 6000 × 1500: d = √(1401² − 100²) ≈ 1397,4 → ⌊4600/d⌋ + 1 = 4."""
        self.assertEqual(B.max_disks_in_strip(6000, 1500, 700), 4)
        self.assertIsNone(B.max_disks_in_strip(6000, 1500, 300))  # có thể chồng 2 tầng: không áp dụng
        self.assertEqual(B.max_disks_in_strip(6000, 1500, 751), 0)
        # hình tròn R = 700: thật sự xếp được 4 (tâm 700, 2101.., ...) nên cận đúng phải ≥ 4
        circ = [PieceType("c", 1, radius=700.0)]
        self.assertGreaterEqual(B.disk_bound(6000, 1500, circ), 4)

    def test_min_width(self) -> None:
        self.assertAlmostEqual(B.min_width([(0, 0), (3000, 0), (3000, 1600), (0, 1600)]), 1600)
        tri = [(0, 0), (1500, 0), (1500, 1500)]
        self.assertAlmostEqual(B.min_width(tri), 1500 / math.sqrt(2))

    def test_empty(self) -> None:
        self.assertEqual(B.proven_upper_bound(6000, 1500, [])["best"], 0)


class TestPortfolio(unittest.TestCase):
    def test_configs(self) -> None:
        """Danh mục bắt đầu bằng cấu hình gốc; tên trong portfolio_from_names phải tồn tại."""
        self.assertEqual(PORTFOLIO[0].name, "goc")
        self.assertIn("mbr", [c.angles for c in PORTFOLIO])
        self.assertEqual([c.name for c in portfolio_from_names("xao1,dai")], ["goc", "xao1", "dai"])
        with self.assertRaises(KeyError):
            portfolio_from_names("khongco")
        self.assertEqual(len({(c.step, c.pairs, c.order, c.interleave, c.seed, c.angles) for c in CONFIGS.values()}),
                         len(CONFIGS))  # không có hai cấu hình trùng tham số

    def test_type_order_permutation(self) -> None:
        types = [PieceType(str(i), 1, pts=[(0, 0), (10 + i, 0), (10 + i, 5 + 3 * i), (0, 5 + 3 * i)]) for i in range(5)]
        for o in ("area", "length", "height", "shuffle:1", "shuffle:2"):
            self.assertEqual(sorted(type_order(types, [], [[] for _ in types], o)), list(range(5)), o)

    def _solve(self, inp: dict, seconds: float, **kw) -> tuple[int, dict, dict]:
        from src.verifier import load_problem
        L, W, tmap = load_problem(inp)
        types = list(tmap.values())
        stats: dict = {}
        n, layout = solve_layout(L, W, types, Deadline(seconds), stats=stats, **kw)
        rep = verify(inp, {"placements": to_placements(types, layout)}, gap=1.0005)
        return n, rep, stats

    def test_portfolio_valid_and_not_worse(self) -> None:
        """Portfolio cho nghiệm hợp lệ, ghi nhận cấu hình thắng, và không ít bộ hơn cấu hình gốc ở pha BLF."""
        inp = {"L": 600, "W": 150, "pieces": [
            {"id": "L", "quantity": 2, "vertices": [[0, 0], [60, 0], [60, 15], [15, 15], [15, 45], [0, 45]]},
            {"id": "T", "quantity": 1, "vertices": [[0, 0], [50, 0], [25, 40]]}]}
        n1, rep1, st1 = self._solve(inp, 6.0, use_gls=False)
        n2, rep2, st2 = self._solve(inp, 12.0, use_gls=False, portfolio=portfolio_from_names("khongcap,xao1,dai"))
        self.assertTrue(rep1["valid"] and rep2["valid"])
        self.assertEqual(rep2["n"], n2)
        self.assertGreaterEqual(n2, n1)
        self.assertEqual(st2["runs"][0][0], "goc")
        self.assertIn(st2["winner"], [r[0] for r in st2["runs"]])

    def test_floor_run_complete(self) -> None:
        """Hồi quy: cấu hình phụ (có sàn) không được nhận lượt BLF dừng giữa chừng (thiếu loại mảnh)."""
        from src.placer import blf_phase, prepare
        path = os.path.join(HERE, "..", "..", "ITHackathon", "train", "set_000000.json")
        if not os.path.exists(path):
            self.skipTest("không có dataset")
        _, L, W, types = read_problem(path)
        p = prepare(L, W, types)
        r0 = blf_phase(p, L, W, types, CONFIGS["goc"], Deadline(60), Deadline(60))
        for name in ("cao", "dai"):
            r = blf_phase(p, L, W, types, CONFIGS[name], Deadline(30), Deadline(30), floor=r0.n,
                          pair_hint=r0.pair_groups)
            for t, pt in enumerate(types):
                self.assertGreaterEqual(sum(q[0] == t for q in r.pieces), r.n * pt.quantity, name)

    def test_proven_stop(self) -> None:
        """Chữ nhật 2900 × 1450 trên 6000 × 1500: cận đã chứng minh 2 bộ; đạt 2 thì dừng ngay (không chạy hết giờ)."""
        import time
        inp = {"L": 6000, "W": 1500, "pieces": [{"id": "R", "quantity": 1,
                                                  "vertices": [[0, 0], [2900, 0], [2900, 1450], [0, 1450]]}]}
        from src.verifier import load_problem
        L, W, tmap = load_problem(inp)
        ub = B.proven_upper_bound(L, W, list(tmap.values()))["best"]
        self.assertEqual(ub, 2)
        t0 = time.monotonic()
        n, rep, st = self._solve(inp, 20.0, proven_ub=ub, portfolio=PORTFOLIO)
        self.assertEqual(n, 2)
        self.assertTrue(rep["valid"])
        self.assertTrue(st["proven_optimal"])
        self.assertLess(time.monotonic() - t0, 5.0)

    def test_proven_zero(self) -> None:
        inp = {"L": 6000, "W": 1500, "pieces": [{"id": "C", "quantity": 1, "radius": 751}]}
        n, rep, st = self._solve(inp, 5.0, proven_ub=0)
        self.assertEqual(n, 0)
        self.assertTrue(rep["valid"])


class TestAngles(unittest.TestCase):
    """Tập góc xoay lẻ (A4): góc đúng, hình dựng đúng đường cũ, nghiệm vẫn hợp lệ ở khe 1,0005."""

    def test_angle_sets(self) -> None:
        from src.placer import angle_set, candidate_angles
        rect = [(0.0, 0.0), (100.0, 0.0), (100.0, 40.0), (0.0, 40.0)]
        self.assertEqual(angle_set(rect, 6000, 1500, "goc"), candidate_angles(rect, 6000, 1500))
        self.assertEqual(len(angle_set(rect, 6000, 1500, "a8")), 8)
        self.assertEqual(len(angle_set(rect, 6000, 1500, "a12")), 12)
        self.assertEqual(len(angle_set(rect, 6000, 1500, "goc+mbr")), 4)  # MBR của chữ nhật = 0°: trùng goc
        tilted = G.rotate(rect, 0.3)
        m = G.mbr_angle(tilted)
        ths = angle_set(tilted, 6000, 1500, "mbr")
        self.assertEqual(len(ths), 4)
        self.assertAlmostEqual(ths[0], m)
        r = G.rotate(tilted, ths[0])  # xoay theo góc MBR -> hình bao 100 × 40 (hoặc 40 × 100)
        w = max(x for x, _ in r) - min(x for x, _ in r)
        self.assertAlmostEqual(min(w, 140 - w), 40.0, places=6)
        self.assertEqual(len(angle_set(tilted, 6000, 1500, "goc+mbr")), 8)
        self.assertEqual(angle_set(tilted, 6000, 1500, "lon+mbr", big=False), candidate_angles(tilted, 6000, 1500))
        # mảnh dài chỉ lọt ở góc xiên: lùi về dò góc xiên như cũ
        long = [(0.0, 0.0), (6100.0, 0.0), (6100.0, 10.0), (0.0, 10.0)]
        self.assertEqual(angle_set(long, 6000, 1500, "a8"), candidate_angles(long, 6000, 1500))

    def test_angle_portfolio_valid(self) -> None:
        """Mảnh xiên 0,3 rad: cấu hình mbr có lượt xen kẽ (chạy một mình) và portfolio có góc lẻ đều hợp lệ."""
        tri = G.rotate([(0.0, 0.0), (300.0, 0.0), (300.0, 120.0), (120.0, 120.0), (0.0, 60.0)], 0.3)
        inp = {"L": 1200, "W": 400, "pieces": [
            {"id": "A", "quantity": 1, "vertices": [list(v) for v in tri]},
            {"id": "C", "quantity": 1, "radius": 30}]}
        for names in ("=xk_mbr", "=xk_a8,gocmbr", "mbr,a8,gocmbr,lonmbr"):
            n, rep, st = TestPortfolio._solve(self, inp, 8.0, portfolio=portfolio_from_names(names))
            self.assertTrue(rep["valid"], names)
            self.assertEqual(rep["n"], n)
            self.assertGreater(n, 0)
            self.assertIn(st["winner"], [r[0] for r in st["runs"]])


if __name__ == "__main__":
    unittest.main()
