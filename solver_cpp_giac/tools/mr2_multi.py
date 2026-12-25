#!/usr/bin/env python3
"""MR2 da size: mot don gom nhieu loai bo (vd S, M, L) tren cung mot cuon vai.

Dau vao: {"L":6000,"W":1500,"kits":[{"name":"S","sets":4,"pieces":[...]}, {"name":"M","sets":3,"pieces":[...]}]}
Moi loai bo duoc xep thanh mot khoi bang nest --sets, cac khoi noi duoi nhau (T3: L(a+b) <= L(a)+L(b)+khe).
Tu dong xu ly ca hinh tron (center +- radius) va cap nhat toa do x khi dich chuyen khoi.
Dau ra: {"placements":[{"kit","set_id","piece_id","vertices"|"center",...}]}, in ra JSON bao cao (L, khuc ton).
  python solver_cpp/tools/mr2_multi.py don.json out.json --time 20
"""
import argparse, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NEST = os.path.join(HERE, "..", "bin", "nest")
CHECK = os.path.join(HERE, "checker.py")
GAP = 1.001


def _x_bounds(pls, radii):
    xs_min, xs_max = [], []
    for p in pls:
        if "vertices" in p:
            xs = [v[0] for v in p["vertices"]]
            xs_min.append(min(xs))
            xs_max.append(max(xs))
        else:
            r = radii[p["piece_id"]]
            xs_min.append(p["center"][0] - r)
            xs_max.append(p["center"][0] + r)
    return (min(xs_min), max(xs_max)) if xs_min else (0.0, 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input"); ap.add_argument("output"); ap.add_argument("--time", type=float, default=20)
    ap.add_argument("--threads", type=int, default=2); ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--extra", default="", help="co them cho nest")
    a = ap.parse_args()
    d = json.load(open(a.input)); kits = d["kits"]
    total = max(1, sum(k["sets"] for k in kits))
    extra = a.extra.split() if a.extra.strip() else []
    placements, x, sid, rep = [], 0.0, 0, []
    with tempfile.TemporaryDirectory() as tmp:
        for k in kits:
            inp = os.path.join(tmp, "i.json"); out = os.path.join(tmp, "o.json"); r = os.path.join(tmp, "r.json")
            json.dump({"L": d["L"], "W": d["W"], "pieces": k["pieces"]}, open(inp, "w"))
            secs = max(3.0, a.time * k["sets"] / total)
            subprocess.run([NEST, inp, out, "--sets", str(k["sets"]), "--time", str(secs),
                            "--threads", str(a.threads), "--seed", str(a.seed), "--quiet", "--report", r] + extra,
                           stderr=subprocess.DEVNULL)
            rr = json.load(open(r)); pls = json.load(open(out))["placements"]
            if rr["status"] != "ok":
                print(json.dumps({"status": "infeasible", "kit": k["name"], "sets": rr["sets"], "requested": k["sets"]}))
                return 3
            c = subprocess.run([sys.executable, CHECK, inp, out], capture_output=True, text=True).stdout.strip().splitlines()
            if not (c and c[-1].startswith("valid=True")):
                print(json.dumps({"status": "invalid_kit", "kit": k["name"]}))
                return 1
            radii = {p["id"]: p["radius"] for p in k["pieces"] if "radius" in p}
            x0, x1 = _x_bounds(pls, radii)
            shift = x - x0 if x > 0 else 0.0
            for p in pls:
                q = dict(p, kit=k["name"], set_id=p["set_id"] + sid)
                if "vertices" in p:
                    q["vertices"] = [[vx + shift, vy] for vx, vy in p["vertices"]]
                    if "x" in q:
                        q["x"] = q["x"] + shift
                else:
                    q["center"] = [p["center"][0] + shift, p["center"][1]]
                placements.append(q)
            end = x1 + shift
            rep.append({"kit": k["name"], "sets": k["sets"], "block_L": round(x1 - x0, 1)})
            x, sid = end + GAP, sid + k["sets"]
    L = max(0.0, x - GAP) if rep else 0.0
    json.dump({"placements": placements}, open(a.output, "w"))
    print(json.dumps({"status": "ok" if L <= d["L"] + 1e-6 else "infeasible", "length": round(L, 1),
                      "leftover_mm": round(max(0.0, d["L"] - L), 1), "kits": rep}))
    return 0 if L <= d["L"] + 1e-6 else 3


if __name__ == "__main__":
    sys.exit(main())
