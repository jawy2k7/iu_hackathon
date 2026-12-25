"""Test cho src/verifier.py. Chạy: python3 -m unittest discover -s tests -v"""
import json
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.verifier import check_input, fit_rigid, load_problem, verify  # noqa: E402

L, W = 6000, 1500
EXAMPLE = {"L": L, "W": W, "pieces": [
    {"id": "R1", "quantity": 2, "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]},
    {"id": "C1", "quantity": 1, "radius": 50}]}
SET1 = [
    {"set_id": 1, "piece_id": "R1", "vertices": [[0, 0], [60, 0], [60, 80], [0, 80]]},
    {"set_id": 1, "piece_id": "R1", "vertices": [[180, 0], [180, 60], [100, 60], [100, 0]]},
    {"set_id": 1, "piece_id": "C1", "center": [260, 50]}]


def shifted(placements, dx, set_id):
    out = []
    for p in placements:
        q = {"set_id": set_id, "piece_id": p["piece_id"]}
        if "vertices" in p:
            q["vertices"] = [[x + dx, y] for x, y in p["vertices"]]
        else:
            q["center"] = [p["center"][0] + dx, p["center"][1]]
        out.append(q)
    return out


def rect_input(w, h, q=1, pid="R"):
    return {"L": L, "W": W, "pieces": [{"id": pid, "quantity": q,
                                         "vertices": [[0, 0], [w, 0], [w, h], [0, h]]}]}


def place(pts, theta, tx, ty):
    c, s = math.cos(theta), math.sin(theta)
    return [[tx + c * x - s * y, ty + s * x + c * y] for x, y in pts]


def run(inp, placements, **kw):
    return verify(inp, {"placements": placements}, **kw)


class ExampleFromStatement(unittest.TestCase):
    def test_n1(self):
        r = run(EXAMPLE, SET1)
        self.assertTrue(r["valid"], r["errors"])
        self.assertEqual(r["n"], 1)
        area = 2 * 4800 + math.pi * 2500
        self.assertAlmostEqual(r["WA"], L * W - area, places=6)

    def test_n2(self):
        r = run(EXAMPLE, SET1 + shifted(SET1, 400, 2))
        self.assertTrue(r["valid"], r["errors"])
        self.assertEqual(r["n"], 2)

    def test_empty_is_valid(self):
        r = run(EXAMPLE, [])
        self.assertTrue(r["valid"])
        self.assertEqual(r["n"], 0)
        self.assertEqual(r["WA"], L * W)


class Shape(unittest.TestCase):
    def test_statement_rotation_example(self):
        # Đề: R1 xoay 90° quanh trọng tâm (30, 40) rồi đặt trọng tâm tại (140, 30)
        # phải ra các đỉnh (180, 0), (180, 60), (100, 60), (100, 0).
        r1 = EXAMPLE["pieces"][0]["vertices"]
        q = [[140 + (-(y - 40)), 30 + (x - 30)] for x, y in r1]  # Rot(90°)·(P - G) + C
        for got, want in zip(q, [[180, 0], [180, 60], [100, 60], [100, 0]]):
            self.assertAlmostEqual(got[0], want[0], places=12)
            self.assertAlmostEqual(got[1], want[1], places=12)
        _, _, types = load_problem(EXAMPLE)
        fitted, dev, theta = fit_rigid(types["R1"], [tuple(p) for p in q])
        self.assertLess(dev, 1e-9)
        self.assertAlmostEqual(theta, math.pi / 2, places=12)

    def test_rotation_any_angle_ok(self):
        pts = EXAMPLE["pieces"][0]["vertices"]
        p = [{"set_id": 1, "piece_id": "R1", "vertices": place(pts, 0.7, 300, 200)},
             {"set_id": 1, "piece_id": "R1", "vertices": place(pts, 2.9, 600, 200)},
             {"set_id": 1, "piece_id": "C1", "center": [900, 300]}]
        self.assertTrue(run(EXAMPLE, p)["valid"])

    def test_mirror_rejected(self):
        p = [dict(SET1[0], vertices=[[60, 0], [0, 0], [0, 80], [60, 80]])] + SET1[1:]
        r = run(EXAMPLE, p)
        self.assertFalse(r["valid"])
        self.assertEqual(r["errors"][0]["code"], "shape")
        self.assertEqual(r["n"], 0)

    def test_scaled_rejected(self):
        p = [dict(SET1[0], vertices=[[0, 0], [61, 0], [61, 81], [0, 81]])] + SET1[1:]
        self.assertEqual(run(EXAMPLE, p)["errors"][0]["code"], "shape")

    def test_vertex_order_shift_rejected(self):
        v = SET1[0]["vertices"]
        p = [dict(SET1[0], vertices=v[1:] + v[:1])] + SET1[1:]
        self.assertEqual(run(EXAMPLE, p)["errors"][0]["code"], "shape")

    def test_missing_vertex_drops_only_that_set(self):
        bad = shifted(SET1, 400, 2)
        bad[0]["vertices"] = bad[0]["vertices"][:3]
        r = run(EXAMPLE, SET1 + bad)
        self.assertFalse(r["valid"])
        self.assertEqual(r["n"], 1)
        self.assertEqual(r["n_strict"], 0)
        self.assertEqual(r["bad_sets"], [2])

    def test_rounding_within_eps_ok(self):
        p = [dict(SET1[0], vertices=[[0, 0], [60 + 4e-7, 0], [60, 80], [0, 80]])] + SET1[1:]
        self.assertTrue(run(EXAMPLE, p)["valid"])


class Border(unittest.TestCase):
    def test_touch_border_ok(self):
        r = run(rect_input(6000, 1500), [{"set_id": 1, "piece_id": "R",
                                           "vertices": [[0, 0], [6000, 0], [6000, 1500], [0, 1500]]}])
        self.assertTrue(r["valid"])

    def test_outside_by_more_than_eps(self):
        r = run(rect_input(100, 100), [{"set_id": 1, "piece_id": "R",
                                         "vertices": [[-1e-5, 0], [100 - 1e-5, 0], [100 - 1e-5, 100], [-1e-5, 100]]}])
        self.assertEqual(r["errors"][0]["code"], "outside")

    def test_outside_within_eps_ok(self):
        r = run(rect_input(100, 100), [{"set_id": 1, "piece_id": "R",
                                         "vertices": [[-5e-7, 0], [100 - 5e-7, 0], [100 - 5e-7, 100], [-5e-7, 100]]}])
        self.assertTrue(r["valid"])

    def test_circle_outside(self):
        inp = {"L": L, "W": W, "pieces": [{"id": "C", "quantity": 1, "radius": 50}]}
        self.assertFalse(run(inp, [{"set_id": 1, "piece_id": "C", "center": [5960, 750]}])["valid"])
        self.assertTrue(run(inp, [{"set_id": 1, "piece_id": "C", "center": [5950, 50]}])["valid"])


def two_rects(dx, dy=0.0, w=100, h=50):
    return [{"set_id": 1, "piece_id": "R", "vertices": [[0, 0], [w, 0], [w, h], [0, h]]},
            {"set_id": 2, "piece_id": "R", "vertices": [[w + dx, dy], [2 * w + dx, dy],
                                                         [2 * w + dx, h + dy], [w + dx, h + dy]]}]


class Gap(unittest.TestCase):
    def test_exactly_1mm_ok(self):
        self.assertTrue(run(rect_input(100, 50), two_rects(1.0))["valid"])

    def test_just_under_1mm(self):
        r = run(rect_input(100, 50), two_rects(0.9999))
        self.assertEqual(r["errors"][0]["code"], "gap")
        self.assertEqual(r["n"], 0)

    def test_safety_gap_option(self):
        self.assertFalse(run(rect_input(100, 50), two_rects(1.0003), gap=1.0005)["valid"])
        self.assertTrue(run(rect_input(100, 50), two_rects(1.0003))["valid"])

    def test_diagonal_corner_distance(self):
        # góc chéo: khoảng cách = hypot(0.8, 0.8) = 1.131 > 1 dù từng trục < 1
        self.assertTrue(run(rect_input(100, 50), two_rects(0.8, 50.8))["valid"])
        self.assertFalse(run(rect_input(100, 50), two_rects(0.7, 50.7))["valid"])

    def test_same_set_also_checked(self):
        inp = rect_input(100, 50, q=2)
        p = two_rects(0.5)
        p[1]["set_id"] = 1
        self.assertFalse(run(inp, p)["valid"])

    def test_cross_without_vertex_inside(self):
        # dấu cộng: hai chữ nhật cắt nhau nhưng không đỉnh nào nằm trong mảnh kia
        inp = {"L": L, "W": W, "pieces": [
            {"id": "H", "quantity": 1, "vertices": [[0, 0], [300, 0], [300, 20], [0, 20]]},
            {"id": "V", "quantity": 1, "vertices": [[0, 0], [20, 0], [20, 300], [0, 300]]}]}
        p = [{"set_id": 1, "piece_id": "H", "vertices": [[100, 240], [400, 240], [400, 260], [100, 260]]},
             {"set_id": 1, "piece_id": "V", "vertices": [[240, 100], [260, 100], [260, 400], [240, 400]]}]
        r = run(inp, p)
        self.assertEqual(r["errors"][0]["code"], "gap")
        self.assertEqual(r["min_gap"], 0.0)

    def test_containment(self):
        inp = {"L": L, "W": W, "pieces": [
            {"id": "Big", "quantity": 1, "vertices": [[0, 0], [500, 0], [500, 500], [0, 500]]},
            {"id": "Small", "quantity": 1, "vertices": [[0, 0], [10, 0], [10, 10], [0, 10]]}]}
        p = [{"set_id": 1, "piece_id": "Big", "vertices": [[0, 0], [500, 0], [500, 500], [0, 500]]},
             {"set_id": 1, "piece_id": "Small", "vertices": [[200, 200], [210, 200], [210, 210], [200, 210]]}]
        self.assertFalse(run(inp, p)["valid"])

    def test_nest_in_concave_notch(self):
        # chữ L 300x300 dày 100; ô vuông 198x198 nằm trong hõm, cách 1 mm mỗi phía
        inp = {"L": L, "W": W, "pieces": [
            {"id": "L", "quantity": 1, "vertices": [[0, 0], [300, 0], [300, 100], [100, 100], [100, 300], [0, 300]]},
            {"id": "Sq", "quantity": 1, "vertices": [[0, 0], [198, 0], [198, 198], [0, 198]]}]}
        p = [{"set_id": 1, "piece_id": "L", "vertices": inp["pieces"][0]["vertices"]},
             {"set_id": 1, "piece_id": "Sq", "vertices": [[101, 101], [299, 101], [299, 299], [101, 299]]}]
        r = run(inp, p)
        self.assertTrue(r["valid"], r["errors"])
        self.assertAlmostEqual(r["min_gap"], 1.0, places=9)

    def test_circles(self):
        inp = {"L": L, "W": W, "pieces": [{"id": "C", "quantity": 1, "radius": 10}]}
        ok = [{"set_id": 1, "piece_id": "C", "center": [100, 100]},
              {"set_id": 2, "piece_id": "C", "center": [121, 100]}]
        bad = [ok[0], {"set_id": 2, "piece_id": "C", "center": [120.99, 100]}]
        self.assertTrue(run(inp, ok)["valid"])
        self.assertFalse(run(inp, bad)["valid"])

    def test_circle_near_polygon_corner(self):
        inp = {"L": L, "W": W, "pieces": [{"id": "C", "quantity": 1, "radius": 10},
                                          {"id": "R", "quantity": 1, "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]}]}
        k = 11 / math.sqrt(2)  # tâm cách góc (100,100) đúng 11 mm theo đường chéo
        ok = [{"set_id": 1, "piece_id": "R", "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
              {"set_id": 1, "piece_id": "C", "center": [100 + k + 1e-9, 100 + k + 1e-9]}]
        self.assertTrue(run(inp, ok)["valid"])
        bad = [ok[0], {"set_id": 1, "piece_id": "C", "center": [100 + k - 0.01, 100 + k - 0.01]}]
        self.assertFalse(run(inp, bad)["valid"])

    def test_circle_inside_polygon(self):
        inp = {"L": L, "W": W, "pieces": [{"id": "C", "quantity": 1, "radius": 5},
                                          {"id": "R", "quantity": 1, "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]}]}
        p = [{"set_id": 1, "piece_id": "R", "vertices": [[0, 0], [100, 0], [100, 100], [0, 100]]},
             {"set_id": 1, "piece_id": "C", "center": [50, 50]}]
        self.assertFalse(run(inp, p)["valid"])


class Sets(unittest.TestCase):
    def test_missing_piece(self):
        r = run(EXAMPLE, SET1[:2])
        self.assertEqual(r["errors"][0]["code"], "incomplete_set")
        self.assertEqual(r["n"], 0)

    def test_extra_piece(self):
        extra = {"set_id": 1, "piece_id": "C1", "center": [500, 50]}
        self.assertEqual(run(EXAMPLE, SET1 + [extra])["n"], 0)

    def test_unknown_piece(self):
        r = run(EXAMPLE, SET1 + [{"set_id": 1, "piece_id": "ZZ", "center": [900, 50]}])
        self.assertFalse(r["valid"])
        self.assertEqual(r["n"], 0)

    def test_bad_output_format(self):
        self.assertFalse(verify(EXAMPLE, {"oops": []})["valid"])
        self.assertFalse(verify(EXAMPLE, [])["valid"])


class StressSolutions(unittest.TestCase):
    """Dựng tay lời giải cho các ca stress có đáp án và kiểm tra verifier chấp nhận."""

    def load(self, name):
        with open(os.path.join(ROOT, "tests", "stress", name), encoding="utf-8") as f:
            return json.load(f)

    def test_diagonal_bar(self):
        inp = self.load("s06_diagonal_only.json")
        a, b = 6150, 20
        # tìm góc để bbox của thanh cao đúng 1499.9 mm
        lo, hi = 0.0, math.pi / 4
        for _ in range(100):
            th = (lo + hi) / 2
            if a * math.sin(th) + b * math.cos(th) < 1499.9:
                lo = th
            else:
                hi = th
        pts = place(inp["pieces"][0]["vertices"], th, 0, 0)
        mx = min(x for x, _ in pts)
        my = min(y for _, y in pts)
        pts = [[x - mx, y - my] for x, y in pts]
        r = run(inp, [{"set_id": 1, "piece_id": "Bar", "vertices": pts}])
        self.assertTrue(r["valid"], r["errors"])

    def test_exact_gap_strips(self):
        inp = self.load("s07_exact_gap_strips.json")
        v = inp["pieces"][0]["vertices"]
        p = [{"set_id": k + 1, "piece_id": "Strip", "vertices": [[x + k * 600.1, y] for x, y in v]}
             for k in range(10)]
        r = run(inp, p)
        self.assertTrue(r["valid"], r["errors"][:3])
        self.assertEqual(r["n"], 10)

    def test_stress_inputs_meet_statement(self):
        folder = os.path.join(ROOT, "tests", "stress")
        for name in sorted(os.listdir(folder)):
            if name.endswith(".json") and name != "manifest.json":
                with self.subTest(name=name):
                    self.assertEqual(check_input(self.load(name)), [])


class InputCheck(unittest.TestCase):
    def test_clockwise_rejected(self):
        inp = {"L": L, "W": W, "pieces": [{"id": "A", "quantity": 1,
                                          "vertices": [[0, 0], [0, 10], [10, 10], [10, 0]]}]}
        self.assertTrue(check_input(inp))

    def test_self_intersecting_rejected(self):
        inp = {"L": L, "W": W, "pieces": [{"id": "A", "quantity": 1,
                                          "vertices": [[0, 0], [10, 10], [10, 0], [0, 10], [-5, 5]]}]}
        self.assertTrue(check_input(inp))

    def test_example_ok(self):
        self.assertEqual(check_input(EXAMPLE), [])


if __name__ == "__main__":
    unittest.main()
