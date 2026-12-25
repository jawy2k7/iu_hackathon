#!/usr/bin/env python3
"""MR2 vai loi: xep N bo tren tam vai co cac vung loi (da giac hoac hinh tron) ma cac manh phai tranh >= gap.

Y tuong: sinh vai so do N bo (nest --sets, nhieu seed). Moi so do dang mot khoi dai L; thu doi ca khoi theo x
(buoc --step mm) va them ban xoay 180 do ca khoi; lay phuong an dau tien khong cham vung loi. Neu khong co thi
tach 2 khoi hoac giam N. Cap nhat dung rotation/x/y sau khi doi/xoay 180 do.
Dau vao: JSON de goc them khoa "obstacles": [ [[x,y],...], {"vertices":[...]}, {"center":[x,y],"radius":r} ].
  python solver_cpp/tools/mr2_defects.py de.json out.json --N 10 --seeds 1,2,3 --time 15
"""
import argparse, json, math, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NEST = os.path.join(HERE, "..", "bin", "nest")
GAP = 1.0005


def seg_dist(p, a, b):
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def seg_cross(a, b, c, d):
    def o(p, q, r): return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def inside(pt, poly):
    c = False
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        if (a[1] > pt[1]) != (b[1] > pt[1]) and pt[0] < (b[0] - a[0]) * (pt[1] - a[1]) / (b[1] - a[1]) + a[0]: c = not c
    return c


def poly_dist_lt(P, Q, g):
    """True neu khoang cach hai da giac < g (cham, chong hoac gan hon g)."""
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        for j in range(len(Q)):
            c, d = Q[j], Q[(j + 1) % len(Q)]
            if seg_cross(a, b, c, d): return True
            if seg_dist(a, c, d) < g or seg_dist(b, c, d) < g or seg_dist(c, a, b) < g or seg_dist(d, a, b) < g: return True
    return inside(P[0], Q) or inside(Q[0], P)


def circle_poly(c, r, n=64):
    rr = r / math.cos(math.pi / n)  # da giac ngoai tiep
    return [[c[0] + rr * math.cos(2 * math.pi * k / n), c[1] + rr * math.sin(2 * math.pi * k / n)] for k in range(n)]


def obstacles_of(d):
    out = []
    for o in d.get("obstacles", []):
        if isinstance(o, dict) and "center" in o: out.append(circle_poly(o["center"], o["radius"]))
        else: out.append(o["vertices"] if isinstance(o, dict) else o)
    return out


def shape_of(pl, radius):
    if "vertices" in pl: return pl["vertices"]
    return circle_poly(pl["center"], radius[pl["piece_id"]])


def bbox(P):
    xs = [p[0] for p in P]; ys = [p[1] for p in P]
    return min(xs), min(ys), max(xs), max(ys)


def try_shift(shapes, boxes, obs, obox, L, W, sheet_L, step, start=0.0):
    """Tra ve dx dau tien (>=0) de khoi dai L nam trong [0, sheet_L] va tranh vung loi."""
    dx = start
    while dx + L <= sheet_L + 1e-9:
        ok = True
        for s, b in zip(shapes, boxes):
            sb = (b[0] + dx - GAP, b[1] - GAP, b[2] + dx + GAP, b[3] + GAP)
            for o, ob in zip(obs, obox):
                if sb[2] < ob[0] or ob[2] < sb[0] or sb[3] < ob[1] or ob[3] < sb[1]: continue
                if poly_dist_lt([[p[0] + dx, p[1]] for p in s], o, GAP): ok = False; break
            if not ok: break
        if ok: return dx
        dx += step
    return None


def layout_n(path, d, N, seed, secs, tmp, threads=2):
    """Mot so do N bo (khoi): (placements, shapes, L) hoac None neu N bo khong vua vai khong loi."""
    out = os.path.join(tmp, f"o_{N}_{seed}.json"); rep = os.path.join(tmp, f"r_{N}_{seed}.json")
    subprocess.run([NEST, path, out, "--sets", str(N), "--time", str(secs), "--threads", str(threads),
                    "--seed", str(seed), "--quiet", "--report", rep], stderr=subprocess.DEVNULL)
    r = json.load(open(rep))
    if r["status"] != "ok": return None
    radius = {p["id"]: p["radius"] for p in d["pieces"] if "radius" in p}
    pls = json.load(open(out))["placements"]
    return pls, [shape_of(p, radius) for p in pls], r["length"]


def put(blk, d, obs, obox, start, step):
    """Dat khoi tai x >= start (thu ca ban xoay 180). Tra ve (dx, flip, shapes_da_xoay) hoac None."""
    pls, shapes, L = blk
    for flip in (False, True):
        sh = [[[L - x, d["W"] - y] for x, y in s] for s in shapes] if flip else shapes
        dx = try_shift(sh, [bbox(s) for s in sh], obs, obox, L, d["W"], d["L"], step, start)
        if dx is not None: return dx, flip, sh
    return None


def _piece_max_radii(d):
    radii = {}
    for p in d["pieces"]:
        if "radius" in p:
            radii[p["id"]] = p["radius"]
        else:
            v = p["vertices"]
            t = n = i = 0.0
            for k in range(len(v)):
                x0, y0 = v[k]; x1, y1 = v[(k + 1) % len(v)]
                m = x0 * y1 - x1 * y0
                t += m; n += (x0 + x1) * m; i += (y0 + y1) * m
            gx, gy = (n / (3 * t), i / (3 * t)) if t else (0.0, 0.0)
            radii[p["id"]] = max(math.hypot(x - gx, y - gy) for x, y in v)
    return radii


def emit(parts, d):
    max_r = _piece_max_radii(d)
    out = []
    for (pls, shapes, L), (dx, flip, sh), sid0 in parts:
        for p, s in zip(pls, sh):
            q = dict(p); q["set_id"] = p["set_id"] + sid0
            if "vertices" in p:
                q["vertices"] = [[x + dx, y] for x, y in s]
                if "rotation" in q:
                    q["rotation"] = (q["rotation"] + (180.0 if flip else 0.0)) % 360.0
                if "x" in q and "y" in q:
                    r = max_r[p["piece_id"]]
                    cx = p["x"] + r; cy = p["y"] + r
                    ncx = (L - cx if flip else cx) + dx
                    ncy = (d["W"] - cy) if flip else cy
                    q["x"] = ncx - r
                    q["y"] = ncy - r
            else:
                c = p["center"]; q["center"] = [(L - c[0] if flip else c[0]) + dx, (d["W"] - c[1]) if flip else c[1]]
            out.append(q)
    return out


def solve_n(path, d, N, seeds, secs, step, tmp, threads=2):
    """1 khoi N bo; neu khong co cho thi tach 2 khoi (a, N-a), moi khoi dat vao cua so rieng."""
    obs = obstacles_of(d); obox = [bbox(o) for o in obs]
    for seed in seeds:
        blk = layout_n(path, d, N, seed, secs, tmp, threads)
        if blk:
            pos = put(blk, d, obs, obox, 0.0, step)
            if pos: return [(blk, pos, 0)], blk[2]
    if N >= 2:
        for a in sorted({N // 2, N // 3, (2 * N) // 3} - {0, N}):
            for seed in seeds[:2]:
                A, B = layout_n(path, d, a, seed, secs, tmp, threads), layout_n(path, d, N - a, seed, secs, tmp, threads)
                if not (A and B): continue
                pa = put(A, d, obs, obox, 0.0, step)
                if not pa: continue
                pb = put(B, d, obs, obox, pa[0] + A[2] + 2 * GAP, step)
                if pb: return [(A, pa, 0), (B, pb, a)], A[2] + B[2]
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input"); ap.add_argument("output"); ap.add_argument("--N", type=int, required=True)
    ap.add_argument("--seeds", default="1,2,3"); ap.add_argument("--time", type=float, default=15)
    ap.add_argument("--threads", type=int, default=2); ap.add_argument("--step", type=float, default=5.0)
    a = ap.parse_args()
    d = json.load(open(a.input)); seeds = [int(s) for s in a.seeds.split(",")]
    with tempfile.TemporaryDirectory() as tmp:
        for N in range(a.N, 0, -1):
            res, tot = solve_n(a.input, d, N, seeds, a.time, a.step, tmp, a.threads)
            if res:
                json.dump({"placements": emit(res, d)}, open(a.output, "w"))
                end = max(pos[0] + blk[2] for blk, pos, _ in res)
                print(json.dumps({"status": "ok" if N == a.N else "infeasible", "sets": N, "requested": a.N, "blocks": len(res),
                                  "blocks_len": [round(b[2], 1) for b, _, _ in res], "end_x": round(end, 1),
                                  "leftover_after_mm": round(d["L"] - end, 1)}))
                return 0 if N == a.N else 3
    json.dump({"placements": []}, open(a.output, "w")); print(json.dumps({"status": "infeasible", "sets": 0})); return 3


if __name__ == "__main__":
    sys.exit(main())
