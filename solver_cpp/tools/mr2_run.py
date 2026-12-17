#!/usr/bin/env python3
"""Pipeline chay MR2 co kiem tra bat buoc (Luat 1: khong bao gio xuat nghiem chua qua checker).

Goi solver C++ (`nest --sets N`), kiem tra bang ca `solver_cpp/tools/checker.py`, `src/verifier.py`,
tuong thich dinh dang web (`piece_ref`, `rotation`, `x`, `y`, kiem canh song song `un()`), va tuy chon
`node <check.mjs>` neu co duong dan `--web-checker`. Neu kiem tra that bai, ghi nghiem rong hop le
va tra ma loi khac 0.

Vi du:
  python solver_cpp/tools/mr2_run.py ../ITHackathon/train/set_000000.json out.json --sets 6 --time 12 --report r.json
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
NEST = os.path.join(HERE, "..", "bin", "nest")
CHECKER = os.path.join(HERE, "checker.py")

sys.path.insert(0, ROOT)
from src import verifier as team_verifier  # noqa: E402


def _display_code(idx: int) -> str:
    t = idx + 1
    out = []
    while t > 0:
        t -= 1
        out.append(chr(ord("A") + (t % 26)))
        t //= 26
    return "".join(reversed(out))


def _web_un(e, t, n, i):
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


def verify_web_format(inst_path: str, sol_path: str, check_parallel: bool = True) -> list[str]:
    errs = []
    inst = json.load(open(inst_path))
    sol = json.load(open(sol_path))
    base = os.path.basename(inst_path)
    idx_by_id = {p["id"]: i for i, p in enumerate(inst["pieces"])}
    polys = []
    for k, pl in enumerate(sol.get("placements", [])):
        pid = pl.get("piece_id")
        if pid not in idx_by_id:
            errs.append(f"placement {k}: unknown piece_id {pid}")
            continue
        want_ref = f"{base}::{_display_code(idx_by_id[pid])}"
        if pl.get("piece_ref") != want_ref:
            errs.append(f"placement {k}: piece_ref {pl.get('piece_ref')!r} != {want_ref!r}")
        if "vertices" in pl:
            rot = pl.get("rotation")
            if not isinstance(rot, (int, float)) or not (0.0 <= rot < 360.0):
                errs.append(f"placement {k}: invalid rotation {rot!r}")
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
                        if _web_un(e0, e1, vb[b], vb[(b + 1) % len(vb)]):
                            errs.append(f"web parallel-edge hit between polygon {i} and {j}")
                            return errs
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description="Chay MR2 voi bo kiem tra bat buoc (Luat 1).")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--sets", type=int, required=True)
    ap.add_argument("--time", type=float, default=30.0)
    ap.add_argument("--threads", type=int, default=0)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--grain", action="store_true")
    ap.add_argument("--report", default="")
    ap.add_argument("--web-checker", default="", help="duong dan toi checker/check.mjs (neu co Node)")
    ap.add_argument("--extra", default="", help="co bo sung chuyen thang cho nest")
    a = ap.parse_args()

    with tempfile.TemporaryDirectory() as td:
        tmp_out = os.path.join(td, "out.json")
        tmp_rep = os.path.join(td, "rep.json")
        cmd = [NEST, a.input, tmp_out, "--sets", str(a.sets), "--time", str(a.time),
               "--seed", str(a.seed), "--quiet", "--report", tmp_rep]
        if a.threads > 0:
            cmd += ["--threads", str(a.threads)]
        if a.grain:
            cmd.append("--grain")
        if a.extra.strip():
            cmd += a.extra.split()
        p = subprocess.run(cmd, stderr=subprocess.DEVNULL)
        rep = json.load(open(tmp_rep)) if os.path.exists(tmp_rep) else {"status": "error", "sets": 0}

        # Gate 1: solver_cpp/tools/checker.py
        c1 = subprocess.run([sys.executable, CHECKER, a.input, tmp_out], capture_output=True, text=True)
        ok1 = c1.returncode == 0 and "valid=True" in c1.stdout
        # Gate 2: src/verifier.py (independent pure-Python verifier)
        v2 = team_verifier.verify(json.load(open(a.input)), json.load(open(tmp_out)))
        ok2 = bool(v2["valid"])
        # Gate 3: web checker format & parallel-edge guard
        w_errs = verify_web_format(a.input, tmp_out, check_parallel=not a.grain)
        ok3 = len(w_errs) == 0
        # Gate 4 (optional): Node check.mjs if provided and node is installed
        ok4 = True
        if a.web_checker and shutil.which("node"):
            c4 = subprocess.run(["node", a.web_checker, a.input, tmp_out], capture_output=True, text=True)
            ok4 = c4.returncode == 0

        if not (ok1 and ok2 and ok3 and ok4):
            json.dump({"placements": []}, open(a.output, "w"))
            err_rep = dict(rep, status="verify_failed", verified=False,
                           gates={"checker_py": ok1, "verifier_py": ok2, "web_format": ok3, "node_check": ok4},
                           web_errors=w_errs[:5])
            if a.report:
                json.dump(err_rep, open(a.report, "w"))
            print(json.dumps(err_rep), file=sys.stderr)
            return 1

        shutil.copyfile(tmp_out, a.output)
        rep["verified"] = True
        if a.report:
            json.dump(rep, open(a.report, "w"))
        print(json.dumps(rep))
        return p.returncode


if __name__ == "__main__":
    sys.exit(main())
