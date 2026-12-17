#!/usr/bin/env python3
"""Automated regression & integration test suite for MR2 (solver C++ + tools + web checker parity).

Run:
    python tests/test_mr2.py
"""
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEST = os.path.join(ROOT, "solver_cpp", "bin", "nest")
CHECKER = os.path.join(ROOT, "solver_cpp", "tools", "checker.py")
STRESS_DIR = os.path.join(ROOT, "tests", "stress")
TRAIN_DIR = os.path.join(os.path.dirname(ROOT), "ITHackathon", "train")

sys.path.insert(0, ROOT)
from src import verifier as team_verifier  # noqa: E402


def display_code(idx: int) -> str:
    t = idx + 1
    out = []
    while t > 0:
        t -= 1
        out.append(chr(ord("A") + (t % 26)))
        t //= 26
    return "".join(reversed(out))


def web_area_centroid(pts):
    t = nx = ny = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        m = x0 * y1 - x1 * y0
        t += m
        nx += (x0 + x1) * m
        ny += (y0 + y1) * m
    return (0.0, 0.0) if t == 0.0 else (nx / (3.0 * t), ny / (3.0 * t))


def web_re(orig, rot_deg, x, y):
    gx, gy = web_area_centroid(orig)
    rad = max(math.hypot(vx - gx, vy - gy) for vx, vy in orig)
    a = rot_deg * math.pi / 180.0
    c, s = math.cos(a), math.sin(a)
    hx, hy = x + rad, y + rad
    return [[hx + (vx - gx) * c - (vy - gy) * s, hy + (vx - gx) * s + (vy - gy) * c] for vx, vy in orig]


def web_un(e, t, n, i):
    """Exact Python mirror of web_checker.mjs `un()` (including its parallel-edge bug)."""
    if (
        max(e[0], t[0]) < min(n[0], i[0]) - 1e-5
        or max(n[0], i[0]) < min(e[0], t[0]) - 1e-5
        or max(e[1], t[1]) < min(n[1], i[1]) - 1e-5
        or max(n[1], i[1]) < min(e[1], t[1]) - 1e-5
    ):
        return False
    r, o = t[0] - e[0], t[1] - e[1]
    a, c = i[0] - n[0], i[1] - n[1]
    m = r * c - o * a
    if abs(m) > 1e-12:
        h = ((n[0] - e[0]) * o - (n[1] - e[1]) * r) / m
        f = ((n[0] - e[0]) * c - (n[1] - e[1]) * a) / m
        return -1e-9 <= f <= 1 + 1e-9 and -1e-9 <= h <= 1 + 1e-9

    def et(p):
        return (
            min(e[0], t[0]) - 1e-9 <= p[0] <= max(e[0], t[0]) + 1e-9
            and min(e[1], t[1]) - 1e-9 <= p[1] <= max(e[1], t[1]) + 1e-9
            and min(n[0], i[0]) - 1e-9 <= p[0] <= max(n[0], i[0]) + 1e-9
            and min(n[1], i[1]) - 1e-9 <= p[1] <= max(n[1], i[1]) + 1e-9
        )

    return et(e) or et(t) or et(n) or et(i)


def _read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f)


def check_web_parity(inst_path, sol_path, check_parallel=True):
    inst = _read_json(inst_path)
    sol = _read_json(sol_path)
    basename = os.path.basename(inst_path)
    idx_by_id = {p["id"]: i for i, p in enumerate(inst["pieces"])}
    by_id = {p["id"]: p for p in inst["pieces"]}
    polys = []
    for pl in sol["placements"]:
        pid = pl["piece_id"]
        expected_ref = f"{basename}::{display_code(idx_by_id[pid])}"
        assert pl.get("piece_ref") == expected_ref, f"bad piece_ref: {pl.get('piece_ref')} != {expected_ref}"
        t = by_id[pid]
        if "radius" in t:
            assert "center" in pl and len(pl["center"]) == 2
        else:
            rot = pl["rotation"]
            assert isinstance(rot, (int, float)) and 0.0 <= rot < 360.0, f"bad rotation {rot}"
            recon = web_re(t["vertices"], rot, pl["x"], pl["y"])
            max_err = max(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(recon, pl["vertices"]))
            assert max_err < 1e-7, f"web re() mismatch: {max_err}"
            v = pl["vertices"]
            xs = [p[0] for p in v]
            ys = [p[1] for p in v]
            polys.append((v, (min(xs), min(ys), max(xs), max(ys))))
    if check_parallel:
        for i in range(len(polys)):
            va, ba = polys[i]
            for j in range(i + 1, len(polys)):
                vb, bb = polys[j]
                if ba[2] < bb[0] - 1e-4 or bb[2] < ba[0] - 1e-4 or ba[3] < bb[1] - 1e-4 or bb[3] < ba[1] - 1e-4:
                    continue
                for a in range(len(va)):
                    e0, e1 = va[a], va[(a + 1) % len(va)]
                    for b in range(len(vb)):
                        f0, f1 = vb[b], vb[(b + 1) % len(vb)]
                        assert not web_un(e0, e1, f0, f1), f"web_checker parallel-edge false hit between {i} and {j}"


def check_both_verifiers(inst_path, sol_path):
    c = subprocess.run([sys.executable, CHECKER, inst_path, sol_path], capture_output=True, text=True)
    assert c.returncode == 0 and "valid=True" in c.stdout, f"checker.py failed: {c.stdout} {c.stderr}"
    inst = _read_json(inst_path)
    sol = _read_json(sol_path)
    rep = team_verifier.verify(inst, sol)
    assert rep["valid"], f"src.verifier failed: {rep['errors'][:5]}"
    return rep


class TestMR2(unittest.TestCase):
    def test_impossible_always_overwrites_report(self):
        for fname in ("s02_circle_n0.json", "s03_rect_n0.json"):
            inp = os.path.join(STRESS_DIR, fname)
            with tempfile.TemporaryDirectory() as td:
                out = os.path.join(td, "out.json")
                rep = os.path.join(td, "rep.json")
                with open(rep, "w", encoding="utf-8") as f:
                    f.write('{"stale": true}\n')
                p = subprocess.run(
                    [NEST, inp, out, "--sets", "5", "--time", "3", "--threads", "2", "--quiet", "--report", rep],
                    capture_output=True, text=True,
                )
                self.assertEqual(p.returncode, 3, f"{fname} should return exit 3")
                r = _read_json(rep)
                self.assertNotIn("stale", r)
                self.assertEqual(r["status"], "infeasible")
                self.assertEqual(r["sets"], 0)
                self.assertEqual(r["requested"], 5)
                check_both_verifiers(inp, out)

    def test_all_14_stress_cases_mr2(self):
        manifest = _read_json(os.path.join(STRESS_DIR, "manifest.json"))
        with tempfile.TemporaryDirectory() as td:
            for item in manifest:
                fname = item["file"]
                inp = os.path.join(STRESS_DIR, fname)
                out = os.path.join(td, fname + ".out.json")
                rep = os.path.join(td, fname + ".rep.json")
                p = subprocess.run(
                    [NEST, inp, out, "--sets", "3", "--time", "3", "--threads", "2", "--quiet", "--report", rep],
                    capture_output=True, text=True,
                )
                self.assertIn(p.returncode, (0, 3), f"{fname} unexpected rc={p.returncode}: {p.stderr}")
                r = _read_json(rep)
                self.assertEqual(p.returncode, 0 if r["status"] == "ok" else 3)
                vr = check_both_verifiers(inp, out)
                self.assertEqual(vr["n_strict"], r["sets"])
                check_web_parity(inp, out)

    def test_web_piece_ref_over_26_types(self):
        """s09_max_types has 30 piece types -> verifies A..Z, AA..AD mapping."""
        inp = os.path.join(STRESS_DIR, "s09_max_types.json")
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "out.json")
            rep = os.path.join(td, "rep.json")
            p = subprocess.run(
                [NEST, inp, out, "--sets", "2", "--time", "3", "--threads", "2", "--quiet", "--report", rep],
                capture_output=True, text=True,
            )
            self.assertEqual(p.returncode, 0)
            sol = _read_json(out)
            refs = {pl["piece_ref"] for pl in sol["placements"]}
            self.assertIn("s09_max_types.json::A", refs)
            self.assertIn("s09_max_types.json::AA", refs)
            self.assertIn("s09_max_types.json::AD", refs)
            check_web_parity(inp, out)

    def test_grain_preserves_exact_0_180(self):
        if not os.path.isdir(TRAIN_DIR):
            self.skipTest("train dir not present")
        inp = os.path.join(TRAIN_DIR, "set_000000.json")
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "out.json")
            rep = os.path.join(td, "rep.json")
            p = subprocess.run(
                [NEST, inp, out, "--sets", "4", "--time", "4", "--threads", "2", "--grain", "--quiet", "--report", rep],
                capture_output=True, text=True,
            )
            self.assertEqual(p.returncode, 0)
            check_both_verifiers(inp, out)
            sol = _read_json(out)
            for pl in sol["placements"]:
                rot = pl["rotation"]
                dev = min(abs(rot), abs(rot - 180.0), abs(rot - 360.0))
                self.assertLess(dev, 1e-6, f"grain deviated: {rot}")

    def test_mr2_multi_polygons_and_circles(self):
        s10 = _read_json(os.path.join(STRESS_DIR, "s10_concave_LTU_star.json"))
        s01 = _read_json(os.path.join(STRESS_DIR, "s01_circles_only.json"))
        with tempfile.TemporaryDirectory() as td:
            don = os.path.join(td, "multi.json")
            out = os.path.join(td, "out.json")
            _write_json(
                don,
                {
                    "L": 6000,
                    "W": 1500,
                    "kits": [
                        {"name": "S", "sets": 2, "pieces": s01["pieces"]},
                        {"name": "M", "sets": 2, "pieces": s10["pieces"]},
                    ],
                },
            )
            p = subprocess.run(
                [sys.executable, os.path.join(ROOT, "solver_cpp", "tools", "mr2_multi.py"), don, out, "--time", "6"],
                capture_output=True, text=True,
            )
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            res = json.loads(p.stdout)
            self.assertEqual(res["status"], "ok")
            self.assertGreater(res["length"], 0)
            self.assertLessEqual(res["length"], 6000)

    def test_mr2_defects_avoids_obstacle(self):
        if not os.path.isdir(TRAIN_DIR):
            self.skipTest("train dir not present")
        d = _read_json(os.path.join(TRAIN_DIR, "set_000000.json"))
        d["obstacles"] = [{"center": [1200, 750], "radius": 80}]
        with tempfile.TemporaryDirectory() as td:
            inp = os.path.join(td, "def.json")
            out = os.path.join(td, "out.json")
            _write_json(inp, d)
            p = subprocess.run(
                [
                    sys.executable, os.path.join(ROOT, "solver_cpp", "tools", "mr2_defects.py"),
                    inp, out, "--N", "4", "--seeds", "1", "--time", "4", "--step", "25",
                ],
                capture_output=True, text=True,
            )
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            res = json.loads(p.stdout)
            self.assertEqual(res["status"], "ok")
            self.assertEqual(res["sets"], 4)
            check_both_verifiers(inp, out)

    def test_mr2_predict_and_planning_tools(self):
        if not os.path.isdir(TRAIN_DIR):
            self.skipTest("train dir not present")
        # mr2_predict (works without scikit-learn via NumPy RBF fallback)
        p = subprocess.run(
            [
                sys.executable, os.path.join(ROOT, "solver_cpp", "tools", "mr2_predict.py"),
                os.path.join(TRAIN_DIR, "set_000000.json"), "--N", "10",
                "--csv", os.path.join(ROOT, "results", "mr2", "p1_full1000_*.csv"),
                "--data", TRAIN_DIR,
                "--split", os.path.join(ROOT, "solver_cpp", "tools", "mr2_split.json"),
            ],
            capture_output=True, text=True,
        )
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        pred = json.loads(p.stdout)
        self.assertGreater(pred["u_du_doan"], 0.65)
        self.assertLess(pred["sai_so_u_MAE"], 0.025)
        # mr2_cutplan + mr2_quote + mr2_stock on existing table
        tbl = os.path.join(ROOT, "results", "mr2", "bang_L_theo_N_set000000.csv")
        for cmd in (
            [sys.executable, os.path.join(ROOT, "solver_cpp", "tools", "mr2_cutplan.py"), tbl, "--N", "50"],
            [sys.executable, os.path.join(ROOT, "solver_cpp", "tools", "mr2_quote.py"), tbl, "--N", "12", "--price", "85000"],
            [sys.executable, os.path.join(ROOT, "solver_cpp", "tools", "mr2_stock.py"), tbl, "--stock", "1500,3000", "--orders", "5,10"],
        ):
            r = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{cmd}: {r.stdout} {r.stderr}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
