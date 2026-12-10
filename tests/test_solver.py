"""Test cho geometry, placer và solve (chạy: uv run python -m unittest discover -s tests)."""
from __future__ import annotations

import json
import math
import os
import random
import unittest

from src import geometry as G
from src.io_json import to_placements
from src.placer import solve_layout
from src.timer import Deadline
from src.verifier import load_problem, point_in_polygon, verify

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = {"L": 6000, "W": 1500, "pieces": [
    {"id": "R1", "quantity": 2, "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]},
    {"id": "C1", "quantity": 1, "radius": 50}]}


class TestGeometry(unittest.TestCase):
    def test_de_example(self) -> None:
        """Ví dụ trong đề: R1 xoay 90° quanh (30, 40), đặt trọng tâm tại (140, 30)."""
        pts = [(0, 0), (60, 0), (60, 80), (0, 80)]
        th = math.pi / 2
        gx, gy = G.rotate([(30, 40)], th)[0]
        got = G.place_vertices(pts, th, 140 - gx, 30 - gy)
        for (x, y), (ex, ey) in zip(got, [(180, 0), (180, 60), (100, 60), (100, 0)]):
            self.assertAlmostEqual(x, ex, places=9)
            self.assertAlmostEqual(y, ey, places=9)

    def test_parts_cover_polygon(self) -> None:
        """Rút gọn + chia lồi + nới: mọi điểm của hình gốc nằm trong hợp các phần đã nới."""
        rng = random.Random(3)
        star = [(math.cos(k * math.pi / 5) * (100 if k % 2 == 0 else 40),
                 math.sin(k * math.pi / 5) * (100 if k % 2 == 0 else 40)) for k in range(10)]
        L_shape = [(0, 0), (100, 0), (100, 20), (20, 20), (20, 100), (0, 100)]
        for poly in (star, L_shape):
            parts = [G.inflate_convex(p, 0.5) for p in G.convex_parts(G.simplify_outer(poly, 0.2))]
            for p in parts:  # phần lồi, ngược chiều kim đồng hồ
                self.assertGreater(G.polygon_area(p), 0)
            n = len(poly)
            for i in range(n):
                a, b = poly[i], poly[(i + 1) % n]
                for _ in range(20):
                    t = rng.random()
                    q = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                    self.assertTrue(any(point_in_polygon(q[0], q[1], p) for p in parts))

    def test_inflate_distance(self) -> None:
        """Đa giác nới r: mọi cạnh cách hình gốc ít nhất r (kiểm tra tại đỉnh của hình nới)."""
        sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
        for x, y in G.inflate_convex(sq, 0.5):
            dx = max(0 - x, 0, x - 10)
            dy = max(0 - y, 0, y - 10)
            self.assertGreaterEqual(math.hypot(dx, dy), 0.5 - 1e-12)


class TestOverlap(unittest.TestCase):
    def test_zero_overlap_means_gap(self) -> None:
        """Độ lấn GLS = 0 thì hai mảnh gốc cách nhau >= 1,0005 mm; > 0 thì hình đã nới chồng nhau."""
        from src import placer as P
        from src.gls import pair_overlap
        from src.verifier import Shape as VS, shape_distance
        with open(os.path.join(HERE, "stress", "s10_concave_LTU_star.json"), encoding="utf-8") as f:
            L, W, types = load_problem(json.load(f))
        types = list(types.values())
        shapes = [s for g in P.build_shapes(types, 1.001, 0.2, L, W) for s in g]
        A = P.Arrays(shapes).tup()

        def exact(s: int, x: float, y: float) -> VS:
            sh, t = shapes[s], types[shapes[s].type_idx]
            if t.pts is None:
                return VS(0, center=(x - sh.ox, y - sh.oy), r=t.radius)
            return VS(0, pts=G.place_vertices(t.pts, sh.theta, x - sh.ox, y - sh.oy))

        rng = random.Random(7)
        hits = 0
        for _ in range(3000):
            a, b = rng.randrange(len(shapes)), rng.randrange(len(shapes))
            xb, yb = rng.uniform(-150, 150), rng.uniform(-150, 150)
            ov = pair_overlap(b, xb, yb, a, 0.0, 0.0, A)
            d = shape_distance(exact(a, 0.0, 0.0), exact(b, xb, yb))
            if ov == 0.0:
                self.assertGreaterEqual(d, 1.0005)
            else:
                hits += 1
                self.assertLess(d, 1.002)  # chồng nhau sau khi nới 0,5005 mm (+ phần phình khi rút gọn)
        self.assertGreater(hits, 100)


class TestTile(unittest.TestCase):
    def test_tile_phase_valid(self) -> None:
        """Lặp khối (có hình tròn và mảnh lõm) cho cách xếp hợp lệ với khe 1,0005 mm."""
        from src import placer as P
        with open(os.path.join(HERE, "stress", "s10_concave_LTU_star.json"), encoding="utf-8") as f:
            inp = json.load(f)
        L, W, types = load_problem(inp)
        types = list(types.values())
        per_type = P.build_shapes(types, 1.001, 0.2, L, W)
        shapes = [s for g in per_type for s in g]
        for k, sh in enumerate(shapes):
            sh.members = [(k, 0.0, 0.0)]
        groups, k = [], 0
        for g in per_type:
            groups.append(list(range(k, k + len(g))))
            k += len(g)
        qty = [t.quantity for t in types]
        area = sum(q * (math.pi * t.radius ** 2 if t.pts is None else t.area) for q, t in zip(qty, types))
        n_ub = P.upper_bound(L, W, types, 1.001)
        n, pieces = P._tile_phase(shapes, P.Arrays(shapes), groups, [[] for _ in types], qty,
                                  list(range(len(types))), area, n_ub, L, W, 8.0, 1.001, Deadline(6),
                                  random.Random(0))
        self.assertGreater(n, 0)
        layout = [(t, shapes[s].theta, x - shapes[s].ox, y - shapes[s].oy) for t, s, x, y in pieces]
        rep = verify(inp, {"placements": to_placements(types, layout)}, gap=1.0005)
        self.assertTrue(rep["valid"], rep["errors"][:3])
        self.assertEqual(rep["n"], n)


class TestSolve(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        # biên dịch Numba trước (chưa có cache mất ~8 s), nếu không các test hạn 3-5 s ra n = 0
        from src.placer import warmup
        warmup()

    def _solve(self, inp: dict, seconds: float) -> tuple[int, dict]:
        L, W, types = load_problem(inp)
        types = list(types.values())
        n, layout = solve_layout(L, W, types, Deadline(seconds))
        out = {"placements": to_placements(types, layout)}
        return n, verify(inp, out, gap=1.0005)

    def test_example_valid(self) -> None:
        n, rep = self._solve(EXAMPLE, 3)
        self.assertTrue(rep["valid"], rep["errors"][:3])
        self.assertEqual(rep["n"], n)
        self.assertGreater(n, 100)

    def test_stress_expectations(self) -> None:
        """Các bộ test khó có đáp án biết trước (n = 0, 1, 2, góc xiên)."""
        with open(os.path.join(HERE, "stress", "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        for m in manifest:
            exp = m["expect"]
            if "n" not in exp and "n_min" not in exp or m["file"].startswith("s07"):
                continue  # s07 cần khe đúng 1 mm: xem test_s07_margin_optimal
            with open(os.path.join(HERE, "stress", m["file"]), encoding="utf-8") as f:
                inp = json.load(f)
            n, rep = self._solve(inp, 5)
            self.assertTrue(rep["valid"], m["file"])
            if "n" in exp:
                self.assertEqual(n, exp["n"], m["file"])
            else:
                self.assertGreaterEqual(n, exp["n_min"], m["file"])

    def test_s07_margin_optimal(self) -> None:
        """s07: 10 bộ chỉ có khi khe đúng 1 mm. Với khe 1,0005 mm, cận trên diện tích (đã nới)
        chứng minh tối đa 9 bộ; solver phải đạt đúng 9 và mọi khe >= 1,0005 mm."""
        from src.placer import upper_bound
        with open(os.path.join(HERE, "stress", "s07_exact_gap_strips.json"), encoding="utf-8") as f:
            inp = json.load(f)
        L, W, types = load_problem(inp)
        types = list(types.values())
        self.assertEqual(upper_bound(L, W, types, 1.0005), 9)
        self.assertEqual(upper_bound(L, W, types, 1.0), 10)
        n, rep = self._solve(inp, 5)
        self.assertTrue(rep["valid"], rep["errors"][:3])
        self.assertEqual(n, 9)


if __name__ == "__main__":
    unittest.main()
