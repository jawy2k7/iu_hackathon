#!/usr/bin/env python3
"""MR2 da size: mot don gom nhieu loai bo (vd S, M, L) tren cung mot cuon vai.

Dau vao: {"L":6000,"W":1500,"kits":[{"name":"S","sets":4,"pieces":[...]}, {"name":"M","sets":3,"pieces":[...]}]}
Moi loai bo duoc xep thanh mot khoi bang nest --sets, cac khoi noi duoi nhau (T3: L(a+b) <= L(a)+L(b)+khe).
Khoi nao ngan hon dat truoc? Khong quan trong cho tong L; mac dinh theo thu tu khai bao.
Dau ra: {"placements":[{"kit","set_id","piece_id","vertices"|"center"}...]}, in ra JSON bao cao (L, khuc ton).
  python solver_cpp/tools/mr2_multi.py don.json out.json --time 20
"""
import argparse, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NEST = os.path.join(HERE, "..", "bin", "nest")
GAP = 1.001


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input"); ap.add_argument("output"); ap.add_argument("--time", type=float, default=20)
    ap.add_argument("--seed", type=int, default=1); a = ap.parse_args()
    d = json.load(open(a.input)); kits = d["kits"]
    total = sum(k["sets"] for k in kits)
    placements, x, sid, rep = [], 0.0, 0, []
    with tempfile.TemporaryDirectory() as tmp:
        for k in kits:
            inp = os.path.join(tmp, "i.json"); out = os.path.join(tmp, "o.json"); r = os.path.join(tmp, "r.json")
            json.dump({"L": d["L"], "W": d["W"], "pieces": k["pieces"]}, open(inp, "w"))
            secs = max(3.0, a.time * k["sets"] / total)
            subprocess.run([NEST, inp, out, "--sets", str(k["sets"]), "--time", str(secs), "--seed", str(a.seed), "--quiet", "--report", r],
                           stderr=subprocess.DEVNULL)
            rr = json.load(open(r)); pls = json.load(open(out))["placements"]
            if rr["status"] != "ok":
                print(json.dumps({"status": "infeasible", "kit": k["name"], "sets": rr["sets"], "requested": k["sets"]})); return 3
            x0 = min(v[0] for p in pls for v in p.get("vertices", [[1e18, 0]]))
            shift = x - x0 if x > 0 else 0.0
            for p in pls:
                q = dict(p, kit=k["name"], set_id=p["set_id"] + sid)
                if "vertices" in p: q["vertices"] = [[vx + shift, vy] for vx, vy in p["vertices"]]
                else: q["center"] = [p["center"][0] + shift, p["center"][1]]
                placements.append(q)
            end = max(max((v[0] for v in q["vertices"]), default=0) if "vertices" in q else q["center"][0] for q in placements if q["kit"] == k["name"])
            rep.append({"kit": k["name"], "sets": k["sets"], "block_L": round(rr["length"], 1)})
            x, sid = end + GAP, sid + k["sets"]
    L = x - GAP
    json.dump({"placements": placements}, open(a.output, "w"))
    print(json.dumps({"status": "ok" if L <= d["L"] else "infeasible", "length": round(L, 1), "leftover_mm": round(d["L"] - L, 1), "kits": rep}))
    return 0 if L <= d["L"] else 3


if __name__ == "__main__":
    sys.exit(main())
