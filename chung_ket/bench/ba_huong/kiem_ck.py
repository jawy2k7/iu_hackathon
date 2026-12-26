"""Bộ kiểm độc lập theo mục 6 của đề chung kết (sai số 0,01 mm)."""
import json, math, sys
from collections import Counter, defaultdict
from shapely.geometry import Polygon
from shapely.strtree import STRtree
E = 0.01
def dt(v): return abs(sum(v[i-1][0]*v[i][1]-v[i][0]*v[i-1][1] for i in range(len(v))))/2
def kiem(vao, ra, huong, max_lop=None, max_bo=None, dai_ban=None):
    loi = []; W = vao["W"]; goc = {(p["size"], p["id"]): p for p in vao["pieces"]}
    lop = {}
    for m in ra["markers"]:
        if m["marker_id"] in lop: loi.append(f"trùng marker_id {m['marker_id']}")
        if any(not isinstance(x, int) or x < 1 for x in m["spreads"]): loi.append("số lớp sai")
        if max_lop and max(m["spreads"]) > max_lop: loi.append(f"sơ đồ {m['marker_id']}: quá số lớp")
        lop[m["marker_id"]] = sum(m["spreads"])
    theo = defaultdict(list)
    for p in ra["placements"]: theo[p["marker_id"]].append(p)
    if set(theo) != set(lop): loi.append("markers và placements không khớp")
    cat = Counter(); vai = ct = 0.0; dai = {}
    for k, ds in theo.items():
        bo = defaultdict(list); hinh = []; gocbo = defaultdict(set)
        for p in ds:
            g = goc.get((p["size"], p["piece_id"]))
            if not g: loi.append(f"chi tiết lạ {p['size']}/{p['piece_id']}"); continue
            a, q = g["vertices"], p["vertices"]
            if len(a) != len(q): loi.append(f"sơ đồ {k}: {p['piece_id']} sai số đỉnh"); continue
            ok = None
            for th, s in ((0, 1), (180, -1)):
                tx = sum(x for x, _ in q)/len(q) - s*sum(x for x, _ in a)/len(a); ty = sum(y for _, y in q)/len(q) - s*sum(y for _, y in a)/len(a)
                if max(math.hypot(tx+s*x-u, ty+s*y-w) for (x, y), (u, w) in zip(a, q)) <= E: ok = th; break
            if ok is None: loi.append(f"sơ đồ {k}: {p['size']}/{p['piece_id']} sai hình, góc hoặc thứ tự đỉnh"); continue
            if huong == "mot_chieu" and ok: loi.append(f"sơ đồ {k}: có chi tiết xoay 180° ở chế độ 1 chiều")
            gocbo[p["set_id"]].add(ok); bo[p["set_id"]].append((p["size"], p["piece_id"]))
            xs, ys = [x for x, _ in q], [y for _, y in q]
            if min(xs) < -E or min(ys) < -E or max(ys) > W+E: loi.append(f"sơ đồ {k}: {p['piece_id']} ra ngoài vải")
            hinh.append(Polygon(q))
        if huong == "moi_bo" and any(len(g) > 1 for g in gocbo.values()): loi.append(f"sơ đồ {k}: bộ có hai chiều")
        for s, c in bo.items():
            co = {x for x, _ in c}
            if len(co) != 1: loi.append(f"sơ đồ {k}: set_id {s} lẫn cỡ {sorted(co)}"); continue
            co = co.pop(); can = Counter({(z, i): p["quantity"] for (z, i), p in goc.items() if z == co})
            if Counter(c) != can: loi.append(f"sơ đồ {k}: bộ {s} ({co}) thiếu/thừa chi tiết")
            cat[co] += lop.get(k, 0)
        if max_bo and len(bo) > max_bo: loi.append(f"sơ đồ {k}: quá số bộ")
        co_lai = [h.buffer(-E/2) for h in hinh]; cay = STRtree(co_lai)
        for i, h in enumerate(co_lai):
            for j in cay.query(h, predicate="intersects"):
                if j > i and not h.touches(co_lai[j]): loi.append(f"sơ đồ {k}: chi tiết {i} và {j} chồng nhau")
        L = max(h.bounds[2] for h in hinh); dai[k] = L
        if dai_ban and L > dai_ban+E: loi.append(f"sơ đồ {k}: dài {L:.1f} quá bàn")
        vai += L*lop.get(k, 0); ct += sum(dt(goc[p["size"], p["piece_id"]]["vertices"]) for p in ds)*lop.get(k, 0)
    if dict(cat) != {k: n for k, n in vao["order"].items() if n}: loi.append(f"sai đơn hàng: cắt {dict(cat)}, đặt {vao['order']}")
    return {"dat": not loi, "loi": loi, "hieu_suat": 100*ct/(vai*W), "vai_m": vai/1000, "ct_m2": ct/1e6, "vai_m2": vai*W/1e6, "dai": dai}
