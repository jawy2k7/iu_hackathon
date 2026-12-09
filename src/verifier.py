"""Kiểm tra lời giải giống checker của BTC (Đề thi IT Hackathon 2026).

Viết độc lập, chỉ dùng thư viện chuẩn của Python và không dùng chung code với
solver, để một lỗi hình học trong solver không bị lặp lại ở đây.

Các bước kiểm tra (theo mục "Quy ước hình học và cách checker kiểm tra"):
  1. Mỗi mảnh đa giác: tìm phép xoay + dời khớp nhất từ đỉnh đầu vào sang đỉnh
     nộp (trung bình đỉnh + phép quay số phức), mọi đỉnh lệch không quá EPS.
     Thiếu đỉnh, lật gương, đổi kích thước đều bị từ chối.
  2. Nằm trong vải [-EPS, L+EPS] x [-EPS, W+EPS] (tính trên bản khớp).
  3. Mỗi bộ (set_id) có đủ mọi loại mảnh với đúng quantity.
  4. Khoảng cách Euclid giữa hai mảnh bất kỳ >= g - EPS (kể cả cùng bộ;
     giao nhau, chạm nhau, nằm trong nhau đều = 0). Hình tròn tính chính xác.

Đề có hai cách hiểu về hình phạt, nên báo cáo cả hai:
  - n:        số bộ sau khi trừ các bộ bị vi phạm.
  - n_strict: bằng 0 nếu còn bất kỳ lỗi nào ("chỉ một vi phạm khe là n = 0").

Chạy:
    python -m src.verifier input.json output.json
    python -m src.verifier input.json output.json --gap 1.0005   # biên an toàn
    python -m src.verifier input.json output.json --json         # báo cáo đầy đủ
    python -m src.verifier input.json --check-input              # chỉ kiểm tra input
Mã thoát: 0 nếu hợp lệ, 1 nếu có lỗi.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Sequence

Point = tuple[float, float]

GAP = 1.0
EPS = 1e-6
MIN_GAP_REPORT_RANGE = 1.0  # đo khe nhỏ nhất tới tối đa gap + 1 mm


# ---------------------------------------------------------------- hình học cơ bản

def signed_area(pts: Sequence[Sequence[float]]) -> float:
    """Diện tích có dấu (công thức dây giày): dương nếu đỉnh ngược chiều kim đồng hồ."""
    s = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def orient(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> float:
    """Tích có hướng AB x AC: > 0 nếu C nằm bên trái AB, = 0 nếu thẳng hàng."""
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def point_seg_d2(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    """Bình phương khoảng cách từ điểm P tới đoạn AB."""
    dx = bx - ax
    dy = by - ay
    l2 = dx * dx + dy * dy
    if l2 == 0.0:
        ex = px - ax
        ey = py - ay
        return ex * ex + ey * ey
    t = ((px - ax) * dx + (py - ay) * dy) / l2
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    ex = px - (ax + t * dx)
    ey = py - (ay + t * dy)
    return ex * ex + ey * ey


def seg_seg_d2(ax: float, ay: float, bx: float, by: float,
               cx: float, cy: float, dx: float, dy: float) -> float:
    """Bình phương khoảng cách giữa hai đoạn thẳng (0 nếu cắt nhau)."""
    d1 = orient(ax, ay, bx, by, cx, cy)
    d2 = orient(ax, ay, bx, by, dx, dy)
    d3 = orient(cx, cy, dx, dy, ax, ay)
    d4 = orient(cx, cy, dx, dy, bx, by)
    if ((d1 > 0 > d2) or (d1 < 0 < d2)) and ((d3 > 0 > d4) or (d3 < 0 < d4)):
        return 0.0
    return min(
        point_seg_d2(ax, ay, cx, cy, dx, dy),
        point_seg_d2(bx, by, cx, cy, dx, dy),
        point_seg_d2(cx, cy, ax, ay, bx, by),
        point_seg_d2(dx, dy, ax, ay, bx, by),
    )


def point_in_polygon(px: float, py: float, pts: Sequence[Point]) -> bool:
    """Điểm có nằm trong đa giác không (bắn tia sang phải, đếm số lần cắt cạnh)."""
    inside = False
    xj, yj = pts[-1]
    for xi, yi in pts:
        if (yi > py) != (yj > py):
            xint = xi + (py - yi) * (xj - xi) / (yj - yi)
            if px < xint:
                inside = not inside
        xj, yj = xi, yi
    return inside


def _is_num(v: Any) -> bool:
    """Là số thực hữu hạn (không nhận bool, NaN, vô cực)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _is_point(p: Any) -> bool:
    """Là cặp [x, y] gồm hai số hợp lệ."""
    return isinstance(p, (list, tuple)) and len(p) == 2 and _is_num(p[0]) and _is_num(p[1])


# ---------------------------------------------------------------- đọc input

class PieceType:
    """Một loại mảnh trong input; tính sẵn diện tích và đỉnh đã trừ trung bình (để khớp)."""

    __slots__ = ("id", "quantity", "pts", "radius", "area", "centered", "mean")

    def __init__(self, pid: str, quantity: int,
                 pts: list[Point] | None = None, radius: float | None = None) -> None:
        self.id = pid
        self.quantity = quantity
        self.pts = pts
        self.radius = radius
        if pts is not None:
            self.area = abs(signed_area(pts))
            m = len(pts)
            mx = sum(x for x, _ in pts) / m
            my = sum(y for _, y in pts) / m
            self.mean = (mx, my)
            self.centered = [(x - mx, y - my) for x, y in pts]
        else:
            self.area = math.pi * radius * radius
            self.mean = None
            self.centered = None


def load_problem(inp: Any) -> tuple[float, float, dict[str, PieceType]]:
    """Trả về (L, W, {piece_id: PieceType}). Báo ValueError nếu input sai định dạng."""
    if not isinstance(inp, dict):
        raise ValueError("input phải là object JSON")
    L, W = inp.get("L"), inp.get("W")
    if not (_is_num(L) and _is_num(W) and L > 0 and W > 0):
        raise ValueError("L, W phải là số dương")
    pieces = inp.get("pieces")
    if not isinstance(pieces, list) or not pieces:
        raise ValueError("pieces phải là danh sách không rỗng")
    types = {}
    for k, p in enumerate(pieces):
        if not isinstance(p, dict):
            raise ValueError(f"pieces[{k}] không phải object")
        pid = p.get("id")
        q = p.get("quantity")
        if not isinstance(pid, str):
            raise ValueError(f"pieces[{k}].id phải là chuỗi")
        if pid in types:
            raise ValueError(f"id bị trùng: {pid}")
        if not isinstance(q, int) or isinstance(q, bool) or q < 1:
            raise ValueError(f"{pid}: quantity phải là số nguyên >= 1")
        has_v, has_r = "vertices" in p, "radius" in p
        if has_v == has_r:
            raise ValueError(f"{pid}: cần đúng một trong vertices hoặc radius")
        if has_v:
            v = p["vertices"]
            if not isinstance(v, list) or len(v) < 3 or not all(_is_point(pt) for pt in v):
                raise ValueError(f"{pid}: vertices phải là danh sách >= 3 điểm [x, y]")
            types[pid] = PieceType(pid, q, pts=[(float(x), float(y)) for x, y in v])
        else:
            r = p["radius"]
            if not _is_num(r) or r <= 0:
                raise ValueError(f"{pid}: radius phải là số dương")
            types[pid] = PieceType(pid, q, radius=float(r))
    return float(L), float(W), types


def check_input(inp: Any) -> list[str]:
    """Kiểm tra input có đúng "Cam kết về dữ liệu đầu vào" và "Giới hạn" của đề.

    Trả về danh sách vấn đề (rỗng = đạt). Dùng để tự kiểm tra bộ test sinh ra.
    """
    try:
        L, W, types = load_problem(inp)
    except ValueError as e:
        return [str(e)]
    problems = []
    if L != int(L) or W != int(W):
        problems.append("L, W phải là số nguyên")
    if len(types) > 30:
        problems.append(f"{len(types)} loại mảnh > 30")
    total = sum(t.quantity for t in types.values())
    if total > 40:
        problems.append(f"tổng {total} mảnh > 40")
    for t in types.values():
        if t.pts is None:
            if t.radius != int(t.radius) or t.radius < 1:
                problems.append(f"{t.id}: bán kính phải là số nguyên >= 1")
            continue
        pts = t.pts
        n = len(pts)
        if not 3 <= n <= 256:
            problems.append(f"{t.id}: {n} đỉnh, ngoài khoảng 3-256")
        for x, y in pts:
            if abs(x - round(x, 6)) > 1e-9 or abs(y - round(y, 6)) > 1e-9:
                problems.append(f"{t.id}: tọa độ quá 6 chữ số thập phân ({x}, {y})")
                break
        if any(pts[i] == pts[(i + 1) % n] for i in range(n)):
            problems.append(f"{t.id}: có hai đỉnh liên tiếp trùng nhau")
            continue
        if signed_area(pts) <= 0:
            problems.append(f"{t.id}: đỉnh không theo chiều ngược kim đồng hồ")
        # đa giác đơn: hai cạnh không kề nhau không được chạm; hai cạnh kề không được gập ngược
        bad = False
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            cx, cy = pts[(i + 2) % n]
            if orient(ax, ay, bx, by, cx, cy) == 0 and (bx - ax) * (cx - bx) + (by - ay) * (cy - by) < 0:
                bad = True
                break
            for j in range(i + 2, n):
                if i == 0 and j == n - 1:
                    continue
                px, py = pts[j]
                qx, qy = pts[(j + 1) % n]
                if seg_seg_d2(ax, ay, bx, by, px, py, qx, qy) == 0.0:
                    bad = True
                    break
            if bad:
                break
        if bad:
            problems.append(f"{t.id}: không phải đa giác đơn")
    return problems


# ---------------------------------------------------------------- khớp bản sao cứng

def fit_rigid(ptype: PieceType, Q: list[Point]) -> tuple[list[Point], float, float]:
    """Khớp phép xoay + dời tốt nhất từ đa giác đầu vào sang các đỉnh nộp Q.

    Trả về (đỉnh của bản khớp, độ lệch lớn nhất, góc xoay rad).
    """
    m = len(Q)
    qmx = sum(x for x, _ in Q) / m
    qmy = sum(y for _, y in Q) / m
    re = im = 0.0
    for (px, py), (qx, qy) in zip(ptype.centered, Q):
        qx -= qmx
        qy -= qmy
        # (qx + i qy) * conj(px + i py)
        re += qx * px + qy * py
        im += qy * px - qx * py
    mag = math.hypot(re, im)
    if mag == 0.0:
        c, s = 1.0, 0.0
    else:
        c, s = re / mag, im / mag
    fitted = []
    dev = 0.0
    for (px, py), (qx, qy) in zip(ptype.centered, Q):
        fx = qmx + c * px - s * py
        fy = qmy + s * px + c * py
        fitted.append((fx, fy))
        d = math.hypot(fx - qx, fy - qy)
        if d > dev:
            dev = d
    return fitted, dev, math.atan2(s, c)


# ---------------------------------------------------------------- khoảng cách giữa hai mảnh

class Shape:
    """Một mảnh đã đặt trên vải (đa giác bản khớp hoặc hình tròn), kèm bbox và danh sách cạnh."""

    __slots__ = ("idx", "pts", "edges", "cx", "cy", "r", "minx", "miny", "maxx", "maxy")

    def __init__(self, idx: int, pts: list[Point] | None = None,
                 center: Point | None = None, r: float | None = None) -> None:
        self.idx = idx
        self.pts = pts
        if pts is not None:
            xs = [x for x, _ in pts]
            ys = [y for _, y in pts]
            self.minx, self.maxx, self.miny, self.maxy = min(xs), max(xs), min(ys), max(ys)
            n = len(pts)
            self.edges = []
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                self.edges.append((ax, ay, bx, by,
                                   min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)))
            self.cx = self.cy = self.r = None
        else:
            self.cx, self.cy = center
            self.r = r
            self.minx, self.maxx = self.cx - r, self.cx + r
            self.miny, self.maxy = self.cy - r, self.cy + r
            self.edges = None


def _box_inside(a: Shape, b: Shape) -> bool:
    """Bbox của a nằm trọn trong bbox của b."""
    return a.minx >= b.minx and a.maxx <= b.maxx and a.miny >= b.miny and a.maxy <= b.maxy


def _edges_near(edges: list[tuple], s: Shape, cap: float) -> list[tuple]:
    """Lọc các cạnh có bbox cách bbox của mảnh s dưới cap."""
    x0, y0, x1, y1 = s.minx - cap, s.miny - cap, s.maxx + cap, s.maxy + cap
    return [e for e in edges if e[6] >= x0 and e[4] <= x1 and e[7] >= y0 and e[5] <= y1]


def _poly_poly(a: Shape, b: Shape, cap: float) -> float:
    """Khoảng cách giữa hai đa giác (0 nếu cắt nhau hoặc nằm trong nhau), chặn ở cap."""
    if _box_inside(a, b) and point_in_polygon(a.pts[0][0], a.pts[0][1], b.pts):
        return 0.0
    if _box_inside(b, a) and point_in_polygon(b.pts[0][0], b.pts[0][1], a.pts):
        return 0.0
    ea = _edges_near(a.edges, b, cap)
    if not ea:
        return cap
    eb = _edges_near(b.edges, a, cap)
    if not eb:
        return cap
    best2 = cap * cap
    for ax, ay, bx, by, x0, y0, x1, y1 in ea:
        for cx, cy, dx, dy, u0, v0, u1, v1 in eb:
            gx = u0 - x1 if u0 > x1 else (x0 - u1 if x0 > u1 else 0.0)
            gy = v0 - y1 if v0 > y1 else (y0 - v1 if y0 > v1 else 0.0)
            if gx * gx + gy * gy >= best2:
                continue
            d2 = seg_seg_d2(ax, ay, bx, by, cx, cy, dx, dy)
            if d2 < best2:
                if d2 == 0.0:
                    return 0.0
                best2 = d2
    return math.sqrt(best2)


def _poly_circle(p: Shape, c: Shape, cap: float) -> float:
    """Khoảng cách giữa đa giác và hình tròn thật (0 nếu chồng lấn), chặn ở cap."""
    if point_in_polygon(c.cx, c.cy, p.pts):
        return 0.0
    lim = c.r + cap
    best2 = lim * lim
    cx, cy = c.cx, c.cy
    for ax, ay, bx, by, x0, y0, x1, y1 in p.edges:
        gx = x0 - cx if x0 > cx else (cx - x1 if cx > x1 else 0.0)
        gy = y0 - cy if y0 > cy else (cy - y1 if cy > y1 else 0.0)
        if gx * gx + gy * gy >= best2:
            continue
        d2 = point_seg_d2(cx, cy, ax, ay, bx, by)
        if d2 < best2:
            best2 = d2
    d = math.sqrt(best2) - c.r
    return max(0.0, min(d, cap))


def shape_distance(a: Shape, b: Shape, cap: float = math.inf) -> float:
    """Khoảng cách Euclid nhỏ nhất giữa hai mảnh, chặn trên bởi cap."""
    if a.pts is not None and b.pts is not None:
        return _poly_poly(a, b, cap)
    if a.pts is not None:
        return _poly_circle(a, b, cap)
    if b.pts is not None:
        return _poly_circle(b, a, cap)
    d = math.hypot(a.cx - b.cx, a.cy - b.cy) - a.r - b.r
    return max(0.0, min(d, cap))


# ---------------------------------------------------------------- kiểm tra lời giải

def verify(inp: Any, out: Any, gap: float = GAP, eps: float = EPS) -> dict[str, Any]:
    """Kiểm tra lời giải `out` cho bài `inp` (cả hai là dict đã đọc từ JSON).

    Trả về dict báo cáo. Khóa chính: valid, n, n_strict, WA, WA_strict,
    utilization, min_gap, errors, bad_sets, bad_placements.
    """
    L, W, types = load_problem(inp)
    set_area = sum(t.quantity * t.area for t in types.values())
    errors = []
    bad_sets = set()
    bad_placements = set()
    set_counts = {}

    def err(code: str, msg: str, placements: Sequence[int] = (), sets: Sequence[Any] = ()) -> None:
        errors.append({"code": code, "message": msg,
                       "placements": list(placements), "sets": list(sets)})
        bad_placements.update(placements)
        bad_sets.update(s for s in sets if s is not None)

    placements = out.get("placements") if isinstance(out, dict) else None
    if not isinstance(placements, list):
        err("format", "output phải là object có khóa 'placements' là danh sách")
        placements = []

    shapes = []
    info = []  # (set_id, piece_id) theo chỉ số placement
    for i, p in enumerate(placements):
        if not isinstance(p, dict):
            info.append((None, None))
            err("format", f"placement {i}: không phải object", [i])
            continue
        sid = p.get("set_id")
        pid = p.get("piece_id")
        info.append((sid, pid))
        if not isinstance(sid, int) or isinstance(sid, bool):
            err("format", f"placement {i}: set_id phải là số nguyên", [i])
            sid = None
        if pid not in types:
            err("unknown_piece", f"placement {i}: piece_id {pid!r} không có trong input", [i], [sid])
            continue
        if sid is not None:
            set_counts.setdefault(sid, {}).setdefault(pid, 0)
            set_counts[sid][pid] += 1
        t = types[pid]
        tag = f"placement {i} (set {sid}, {pid})"
        if t.pts is not None:
            v = p.get("vertices")
            if not isinstance(v, list) or not all(_is_point(q) for q in v):
                err("format", f"{tag}: thiếu hoặc sai 'vertices'", [i], [sid])
                continue
            if len(v) != len(t.pts):
                err("vertex_count", f"{tag}: nộp {len(v)} đỉnh, input có {len(t.pts)}", [i], [sid])
                continue
            fitted, dev, _ = fit_rigid(t, [(float(x), float(y)) for x, y in v])
            if dev > eps:
                err("shape", f"{tag}: không phải bản xoay + dời của input "
                             f"(lệch {dev:.3g} mm > {eps:g}; có thể bị lật, co giãn hoặc sai thứ tự đỉnh)",
                    [i], [sid])
                continue
            s = Shape(i, pts=fitted)
        else:
            c = p.get("center")
            if not _is_point(c):
                err("format", f"{tag}: thiếu hoặc sai 'center'", [i], [sid])
                continue
            s = Shape(i, center=(float(c[0]), float(c[1])), r=t.radius)
        if s.minx < -eps or s.miny < -eps or s.maxx > L + eps or s.maxy > W + eps:
            err("outside", f"{tag}: ra ngoài tấm vải (bbox x [{s.minx:.6f}, {s.maxx:.6f}], "
                           f"y [{s.miny:.6f}, {s.maxy:.6f}])", [i], [sid])
        shapes.append(s)

    for sid in sorted(set_counts):
        counts = set_counts[sid]
        wrong = [f"{t.id}: {counts.get(t.id, 0)}/{t.quantity}"
                 for t in types.values() if counts.get(t.id, 0) != t.quantity]
        if wrong:
            idxs = [i for i, (s, _) in enumerate(info) if s == sid]
            err("incomplete_set", f"set {sid}: sai số lượng mảnh ({', '.join(wrong[:5])}"
                                  f"{', ...' if len(wrong) > 5 else ''})", [], [sid])
            bad_placements.update(idxs)

    # khe cắt: quét theo trục x, chỉ đo cặp có bbox cách nhau < cap
    cap = gap + MIN_GAP_REPORT_RANGE
    limit = gap - eps
    min_gap = None
    shapes.sort(key=lambda s: s.minx)
    for a_i, a in enumerate(shapes):
        for b in shapes[a_i + 1:]:
            if b.minx > a.maxx + cap:
                break
            if b.miny > a.maxy + cap or a.miny > b.maxy + cap:
                continue
            d = shape_distance(a, b, cap)
            if d < cap and (min_gap is None or d < min_gap):
                min_gap = d
            if d < limit:
                (sa, pa), (sb, pb) = info[a.idx], info[b.idx]
                i, j = sorted((a.idx, b.idx))
                what = "chồng lấn hoặc chạm nhau" if d == 0.0 else f"cách nhau {d:.6f} mm"
                err("gap", f"placement {i} và {j} ({sa}/{pa} - {sb}/{pb}): {what} < {gap:g} mm",
                    [i, j], [sa, sb])

    all_sets = set(set_counts)
    n = len(all_sets - bad_sets)
    valid = not errors
    n_strict = n if valid else 0
    total = L * W
    return {
        "valid": valid,
        "n": n,
        "n_strict": n_strict,
        "n_submitted": len(all_sets),
        "WA": total - n * set_area,
        "WA_strict": total - n_strict * set_area,
        "utilization": n * set_area / total,
        "set_area": set_area,
        "num_placements": len(placements),
        "min_gap": min_gap,
        "gap": gap,
        "eps": eps,
        "errors": errors,
        "bad_sets": sorted(bad_sets),
        "bad_placements": sorted(bad_placements),
    }


# ---------------------------------------------------------------- CLI

def _print_report(r: dict[str, Any], max_errors: int) -> None:
    """In báo cáo dễ đọc ra màn hình."""
    print(f"Hợp lệ:                 {'CÓ' if r['valid'] else 'KHÔNG'} ({len(r['errors'])} lỗi)")
    print(f"Số bộ nộp:              {r['n_submitted']}")
    print(f"n (trừ bộ lỗi):         {r['n']}")
    print(f"n (1 lỗi = cả bài 0):   {r['n_strict']}")
    print(f"WA:                     {r['WA']:.4f} mm²  (cách hiểu khắt khe: {r['WA_strict']:.4f})")
    print(f"Tỉ lệ dùng vải:         {r['utilization']:.6f}")
    print(f"Diện tích 1 bộ:         {r['set_area']:.4f} mm²")
    mg = r["min_gap"]
    print(f"Khe nhỏ nhất đo được:   "
          + (f"{mg:.9f} mm" if mg is not None else f">= {r['gap'] + MIN_GAP_REPORT_RANGE:g} mm"))
    if r["errors"]:
        print(f"Lỗi ({min(max_errors, len(r['errors']))}/{len(r['errors'])} đầu tiên):")
        for e in r["errors"][:max_errors]:
            print(f"  [{e['code']}] {e['message']}")


def main(argv: list[str] | None = None) -> int:
    """Chạy từ dòng lệnh; trả về mã thoát."""
    ap = argparse.ArgumentParser(description="Kiểm tra lời giải giống checker IT Hackathon 2026.")
    ap.add_argument("input")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--gap", type=float, default=GAP, help="khe tối thiểu (mặc định 1; dùng 1.0005 để chừa biên an toàn)")
    ap.add_argument("--eps", type=float, default=EPS)
    ap.add_argument("--json", action="store_true", help="in báo cáo đầy đủ dạng JSON")
    ap.add_argument("--max-errors", type=int, default=20)
    ap.add_argument("--check-input", action="store_true", help="chỉ kiểm tra file input")
    args = ap.parse_args(argv)

    with open(args.input, encoding="utf-8") as f:
        inp = json.load(f)
    if args.check_input or args.output is None:
        problems = check_input(inp)
        for p in problems:
            print(p)
        print("Input đạt yêu cầu." if not problems else f"{len(problems)} vấn đề.")
        return 0 if not problems else 1
    with open(args.output, encoding="utf-8") as f:
        out = json.load(f)
    r = verify(inp, out, gap=args.gap, eps=args.eps)
    if args.json:
        json.dump(r, sys.stdout, ensure_ascii=False, indent=1)
        print()
    else:
        _print_report(r, args.max_errors)
    return 0 if r["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
