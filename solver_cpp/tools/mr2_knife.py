#!/usr/bin/env python3
"""Duong dao: thu tu cat cac manh de giam quang duong chay khong tai (may cat laser/dao).

Moi manh duoc cat bat dau tai dinh dau tien (hoac tam voi hinh tron) -> bai TSP tren cac diem do, bat dau tu goc (0,0).
Thuat toan: gan nhat (nearest neighbour) roi 2-opt. In: tong chu vi can cat, quang duong khong tai theo thu tu file va sau toi uu,
va chieu dai canh song song cach nhau <= --near mm (ung vien cat chung duong; chi tinh khi khe cho phep).
  python solver_cpp/tools/mr2_knife.py de.json out.json [--order-out thu_tu.json]
"""
import argparse, json, math


def perimeter(pl, radius):
    if "vertices" in pl:
        v = pl["vertices"]; return sum(math.dist(v[i], v[(i + 1) % len(v)]) for i in range(len(v)))
    return 2 * math.pi * radius[pl["piece_id"]]


def start_pt(pl): return tuple(pl["vertices"][0]) if "vertices" in pl else tuple(pl["center"])


def tour_len(pts, order):
    cur, tot = (0.0, 0.0), 0.0
    for i in order: tot += math.dist(cur, pts[i]); cur = pts[i]
    return tot


def nn(pts):
    left, cur, order = set(range(len(pts))), (0.0, 0.0), []
    while left:
        j = min(left, key=lambda i: math.dist(cur, pts[i])); order.append(j); left.remove(j); cur = pts[j]
    return order


def two_opt(pts, order, passes=20):
    best = tour_len(pts, order)
    for _ in range(passes):
        imp = False
        for i in range(len(order) - 1):
            for j in range(i + 1, len(order)):
                cand = order[:i] + order[i:j + 1][::-1] + order[j + 1:]
                c = tour_len(pts, cand)
                if c < best - 1e-9: order, best, imp = cand, c, True
        if not imp: break
    return order, best


def near_parallel(pls, near):
    segs = []
    for k, p in enumerate(pls):
        if "vertices" in p:
            v = p["vertices"]
            for i in range(len(v)):
                a, b = v[i], v[(i + 1) % len(v)]
                if math.dist(a, b) > 5: segs.append((k, a, b))
    tot = 0.0
    for i in range(len(segs)):
        ki, a, b = segs[i]; la = math.dist(a, b); ux, uy = (b[0] - a[0]) / la, (b[1] - a[1]) / la
        for j in range(i + 1, len(segs)):
            kj, c, d = segs[j]
            if kj == ki: continue
            if max(min(a[0], b[0]), min(c[0], d[0])) - near > min(max(a[0], b[0]), max(c[0], d[0])) or \
               max(min(a[1], b[1]), min(c[1], d[1])) - near > min(max(a[1], b[1]), max(c[1], d[1])): continue
            lc = math.dist(c, d); vx, vy = (d[0] - c[0]) / lc, (d[1] - c[1]) / lc
            if abs(ux * vy - uy * vx) > 0.003: continue
            dist = abs((c[0] - a[0]) * uy - (c[1] - a[1]) * ux)
            if dist > near: continue
            t0, t1 = sorted([(c[0] - a[0]) * ux + (c[1] - a[1]) * uy, (d[0] - a[0]) * ux + (d[1] - a[1]) * uy])
            ov = min(la, t1) - max(0.0, t0)
            if ov > 0: tot += ov
    return tot


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("input"); ap.add_argument("output")
    ap.add_argument("--near", type=float, default=1.05); ap.add_argument("--order-out")
    a = ap.parse_args()
    d = json.load(open(a.input)); pls = json.load(open(a.output))["placements"]
    radius = {p["id"]: p["radius"] for p in d["pieces"] if "radius" in p}
    pts = [start_pt(p) for p in pls]
    file_len = tour_len(pts, list(range(len(pts))))
    o1 = nn(pts); nn_len = tour_len(pts, o1); o2, opt_len = two_opt(pts, o1)
    saving = round(100 * (1 - opt_len / file_len), 1) if file_len > 0 else 0.0
    print(json.dumps({"pieces": len(pls), "cut_perimeter_m": round(sum(perimeter(p, radius) for p in pls) / 1000, 2),
                      "air_travel_file_order_m": round(file_len / 1000, 2), "air_travel_nn_m": round(nn_len / 1000, 2),
                      "air_travel_2opt_m": round(opt_len / 1000, 2), "saving_pct": saving,
                      "parallel_edges_near_m": round(near_parallel(pls, a.near) / 1000, 2)}))
    if a.order_out: json.dump(o2, open(a.order_out, "w"))


if __name__ == "__main__":
    main()
