"""Hình học dùng cho solver: xoay/dời, rút gọn phình ra, chia phần lồi, nới khe.

Mọi phép biến đổi ở đây chỉ làm hình TO RA (chứa hình gốc), nên khi các hình đã
biến đổi không chồng lên nhau thì hình gốc chắc chắn cách nhau đủ khe.
"""
from __future__ import annotations

import math
from typing import Sequence

Point = tuple[float, float]


def cross(o: Point, a: Point, b: Point) -> float:
    """Tích có hướng OA x OB: > 0 nếu O->A->B quay trái."""
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def rotate(pts: Sequence[Point], theta: float) -> list[Point]:
    """Xoay các điểm quanh gốc tọa độ một góc theta (rad, ngược chiều kim đồng hồ)."""
    c, s = math.cos(theta), math.sin(theta)
    return [(c * x - s * y, s * x + c * y) for x, y in pts]


def place_vertices(pts: Sequence[Point], theta: float, tx: float, ty: float) -> list[Point]:
    """Tọa độ cuối trên vải: Q = Rot(theta) * P + (tx, ty), tính từ đỉnh gốc."""
    c, s = math.cos(theta), math.sin(theta)
    return [(c * x - s * y + tx, s * x + c * y + ty) for x, y in pts]


def polygon_area(pts: Sequence[Point]) -> float:
    """Diện tích có dấu (dương nếu ngược chiều kim đồng hồ)."""
    n = len(pts)
    return sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) / 2.0


def perimeter(pts: Sequence[Point]) -> float:
    """Chu vi đa giác."""
    n = len(pts)
    return sum(math.dist(pts[i], pts[(i + 1) % n]) for i in range(n))


def convex_hull(pts: Sequence[Point]) -> list[Point]:
    """Bao lồi (monotone chain), ngược chiều kim đồng hồ, bỏ điểm thẳng hàng."""
    p = sorted(set(pts))
    if len(p) <= 2:
        return p
    lower: list[Point] = []
    for q in p:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    upper: list[Point] = []
    for q in reversed(p):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    return lower[:-1] + upper[:-1]


def mbr_angle(pts: Sequence[Point]) -> float:
    """Góc xoay làm hình chữ nhật bao (theo trục) có diện tích nhỏ nhất."""
    hull = convex_hull(pts)
    best, best_a = math.inf, 0.0
    for i in range(len(hull)):
        (x1, y1), (x2, y2) = hull[i], hull[(i + 1) % len(hull)]
        a = -math.atan2(y2 - y1, x2 - x1)
        r = rotate(hull, a)
        xs = [x for x, _ in r]
        ys = [y for _, y in r]
        area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        if area < best - 1e-9:
            best, best_a = area, a
    return best_a % (math.pi / 2)


# ---------------------------------------------------------------- rút gọn phình ra

def _seg_cross_strict(a: Point, b: Point, c: Point, d: Point) -> bool:
    """Hai đoạn AB, CD cắt nhau (kể cả chạm) — dùng để chặn rút gọn làm hình tự cắt."""
    d1, d2 = cross(a, b, c), cross(a, b, d)
    d3, d4 = cross(c, d, a), cross(c, d, b)
    if d1 * d2 > 0 or d3 * d4 > 0:  # hai đầu của một đoạn nằm hẳn một phía
        return False
    if d1 == 0 and d2 == 0:  # thẳng hàng: chồng hình chiếu mới là chạm
        return (min(a[0], b[0]) <= max(c[0], d[0]) and min(c[0], d[0]) <= max(a[0], b[0])
                and min(a[1], b[1]) <= max(c[1], d[1]) and min(c[1], d[1]) <= max(a[1], b[1]))
    return True


def simplify_outer(pts: Sequence[Point], tol: float) -> list[Point]:
    """Bỏ đỉnh thẳng hàng và đỉnh lõm nông, đa giác mới luôn CHỨA đa giác cũ.

    Chỉ bỏ một đoạn chuỗi đỉnh khi mọi đỉnh gốc trong đoạn nằm phía trong cạnh mới
    và cách cạnh mới không quá tol (mm), và cạnh mới không chạm phần khác của hình.
    """
    orig = list(pts)
    n = len(orig)
    keep = list(range(n))  # chỉ số đỉnh gốc còn giữ, theo thứ tự
    changed = True
    while changed and len(keep) > 3:
        changed = False
        k = 0
        while k < len(keep) and len(keep) > 3:
            m = len(keep)
            ia, ic = keep[k - 1], keep[(k + 1) % m]
            a, c = orig[ia], orig[ic]
            ac = math.dist(a, c)
            if ac == 0.0:
                k += 1
                continue
            # chuỗi đỉnh gốc giữa a và c (không gồm a, c)
            chain = []
            j = (ia + 1) % n
            while j != ic:
                chain.append(j)
                j = (j + 1) % n
            ok = True
            for j in chain:
                cr = cross(a, c, orig[j])
                if cr < 0 or cr / ac > tol:  # nằm ngoài cạnh mới hoặc quá sâu
                    ok = False
                    break
            if ok:
                # cạnh mới AC không được chạm cạnh khác; đỉnh khác không được nằm trong dải lõm
                for t in range(m):
                    p, q = keep[t], keep[(t + 1) % m]
                    if p in (ia, keep[k]) or q in (keep[k], ic) or (p == ic) or (q == ia):
                        continue
                    if _seg_cross_strict(a, c, orig[p], orig[q]):
                        ok = False
                        break
                    v = orig[p]
                    cr = cross(a, c, v)
                    if cr >= 0 and cr / ac <= tol + 1e-9:
                        u = ((v[0] - a[0]) * (c[0] - a[0]) + (v[1] - a[1]) * (c[1] - a[1])) / ac
                        if -1e-9 <= u <= ac + 1e-9:
                            ok = False
                            break
            if ok:
                del keep[k]
                changed = True
            else:
                k += 1
    return [orig[i] for i in keep]


# ---------------------------------------------------------------- chia phần lồi

def _in_tri(p: Point, a: Point, b: Point, c: Point) -> bool:
    """P nằm trong hoặc trên cạnh tam giác ABC (ABC ngược chiều kim đồng hồ)."""
    return cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0


def triangulate(pts: Sequence[Point]) -> list[tuple[int, int, int]] | None:
    """Cắt tai (ear clipping). Trả về None nếu không tìm được tai (hình suy biến)."""
    idx = list(range(len(pts)))
    tris: list[tuple[int, int, int]] = []
    k = 0
    while len(idx) > 3:
        m = len(idx)
        reflex = [j for t, j in enumerate(idx) if cross(pts[idx[t - 1]], pts[j], pts[idx[(t + 1) % m]]) <= 0]
        found = False
        for step in range(m):
            t = (k + step) % m
            i0, i1, i2 = idx[t - 1], idx[t], idx[(t + 1) % m]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if cross(a, b, c) <= 0:
                continue
            if any(j not in (i0, i1, i2) and pts[j] not in (a, b, c) and _in_tri(pts[j], a, b, c) for j in reflex):
                continue
            tris.append((i0, i1, i2))
            del idx[t]
            k = t % len(idx)
            found = True
            break
        if not found:
            return None
    if cross(pts[idx[0]], pts[idx[1]], pts[idx[2]]) > 0:
        tris.append((idx[0], idx[1], idx[2]))
    return tris


def _is_convex(poly: Sequence[Point]) -> bool:
    """Đa giác ngược chiều kim đồng hồ có lồi không (cho phép thẳng hàng)."""
    m = len(poly)
    return all(cross(poly[t - 1], poly[t], poly[(t + 1) % m]) >= 0 for t in range(m))


def convex_parts(pts: Sequence[Point]) -> list[list[Point]]:
    """Chia đa giác đơn thành các phần lồi (cắt tai rồi gộp tam giác: Hertel-Mehlhorn).

    Hợp các phần luôn chứa đa giác gốc; nếu cắt tai thất bại thì trả về bao lồi.
    """
    pts = list(pts)
    if _is_convex(pts):
        return [_drop_collinear(pts)]
    tris = triangulate(pts)
    if tris is None:
        return [convex_hull(pts)]
    parts: dict[int, list[int]] = {k: list(t) for k, t in enumerate(tris)}
    owner: dict[tuple[int, int], int] = {}
    for k, poly in parts.items():
        for t in range(3):
            owner[(poly[t], poly[(t + 1) % 3])] = k
    diagonals = [e for e in owner if (e[1], e[0]) in owner and e[0] < e[1]]
    for a, b in diagonals:
        p1, p2 = owner.get((a, b)), owner.get((b, a))
        if p1 is None or p2 is None or p1 == p2:
            continue
        P1, P2 = parts[p1], parts[p2]
        i, j = P1.index(b), P2.index(a)
        r1 = P1[i:] + P1[:i]  # b ... a
        r2 = P2[j:] + P2[:j]  # a ... b
        merged = r1 + r2[1:-1]
        if not _is_convex([pts[v] for v in merged]):
            continue
        del parts[p2]
        del owner[(a, b)], owner[(b, a)]
        parts[p1] = merged
        for t in range(len(merged)):
            owner[(merged[t], merged[(t + 1) % len(merged)])] = p1
    return [_drop_collinear([pts[v] for v in poly]) for poly in parts.values()]


def _drop_collinear(poly: list[Point]) -> list[Point]:
    """Bỏ đỉnh thẳng hàng hoặc trùng trong đa giác lồi."""
    out = list(poly)
    t = 0
    while len(out) > 3 and t < len(out):
        if cross(out[t - 1], out[t], out[(t + 1) % len(out)]) <= 0:
            del out[t]
            t = max(t - 1, 0)
        else:
            t += 1
    return out


# ---------------------------------------------------------------- nới khe

def inflate_convex(poly: Sequence[Point], r: float, max_step: float = math.pi / 4) -> list[Point]:
    """Nới đa giác lồi ra r mm; góc bo tròn được thay bằng đa giác ngoại tiếp (luôn to hơn)."""
    m = len(poly)
    out: list[Point] = []
    for i in range(m):
        (x0, y0), (x1, y1), (x2, y2) = poly[i - 1], poly[i], poly[(i + 1) % m]
        a1 = math.atan2(-(x1 - x0), y1 - y0)  # pháp tuyến ngoài của cạnh trước
        a2 = math.atan2(-(x2 - x1), y2 - y1)  # pháp tuyến ngoài của cạnh sau
        turn = (a2 - a1) % (2 * math.pi)
        k = max(1, math.ceil(turn / max_step - 1e-12))
        step = turn / k
        rr = r / math.cos(step / 2)
        for j in range(k):
            a = a1 + (j + 0.5) * step
            out.append((x1 + rr * math.cos(a), y1 + rr * math.sin(a)))
    return out


def circle_polygon(cx: float, cy: float, radius: float, slack: float = 0.05) -> list[Point]:
    """Đa giác đều NGOẠI TIẾP hình tròn, phình ra không quá slack mm (tối đa 256 cạnh)."""
    k = 8
    while k < 256 and radius * (1 / math.cos(math.pi / k) - 1) > slack:
        k *= 2
    rr = radius / math.cos(math.pi / k)
    return [(cx + rr * math.cos(2 * math.pi * j / k), cy + rr * math.sin(2 * math.pi * j / k)) for j in range(k)]
