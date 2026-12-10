"""Cận trên số bộ HỢP LỆ VỀ TOÁN HỌC (mảnh xoay góc bất kỳ, khe g giữa hai mảnh, không áp với mép vải).

Chứng minh từng cận: xem results/portfolio_report.md, mục A1. Tóm tắt:

- cận diện tích (`area_bound`): mỗi mảnh P nới r = g/2 (P ⊕ đĩa r) không chồng nhau và nằm trong
  vải nới r (hình chữ nhật bo góc). Diện tích P ⊕ đĩa r được chặn DƯỚI một cách chặt chẽ (không dùng
  công thức Steiner A + chu vi·r + πr², vì công thức đó chỉ đúng cho hình lồi).
- cận bề rộng (`width_zero`): nếu bề rộng nhỏ nhất (mọi hướng) của mảnh > W thì mảnh không lọt ở góc nào.
- cận đĩa (`disk_bound`): mảnh chứa đĩa bán kính ρ; các đĩa của hai mảnh khác nhau cách nhau ≥ g.
  Khi ρ > (W − g)/4 hai đĩa không thể chồng theo chiều dọc nên tâm cách nhau theo x ≥ d; đếm được.

Mọi hàm chỉ chặn số bộ từ TRÊN: sai số làm tròn luôn được nghiêng về phía cận lớn hơn.
"""
from __future__ import annotations

import math
from typing import Sequence

from src import geometry as G
from src.verifier import PieceType

Point = tuple[float, float]
GAP = 1.0  # khe của đề (không phải khe an toàn của solver)
REL_SLACK = 1e-9  # nới tương đối khi chia để làm tròn không bao giờ làm cận nhỏ đi


def _ccw(pts: Sequence[Point]) -> list[Point]:
    """Đa giác theo chiều ngược kim đồng hồ."""
    pts = list(pts)
    return pts if G.polygon_area(pts) >= 0 else pts[::-1]


def _clip(subject: list[Point], clipper: list[Point]) -> list[Point]:
    """Giao hai đa giác lồi (Sutherland–Hodgman); cả hai ngược chiều kim đồng hồ."""
    out = subject
    m = len(clipper)
    for i in range(m):
        a, b = clipper[i], clipper[(i + 1) % m]
        inp, out = out, []
        if not inp:
            break
        k = len(inp)
        for j in range(k):
            p, q = inp[j], inp[(j + 1) % k]
            sp, sq = G.cross(a, b, p), G.cross(a, b, q)
            if sp >= 0:
                out.append(p)
            if (sp >= 0) != (sq >= 0):
                t = sp / (sp - sq)
                out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
    return out


def _inscribed_offset(poly: list[Point], r: float, k: int = 8) -> list[Point]:
    """Đa giác NỘI TIẾP P ⊕ đĩa r (P lồi, ngược chiều kim đồng hồ): bao lồi các điểm nằm trên cung bo tròn.

    Mọi đỉnh nằm trên biên P ⊕ đĩa r, và hình này lồi, nên bao lồi của chúng nằm trong P ⊕ đĩa r.
    """
    m = len(poly)
    pts: list[Point] = []
    for i in range(m):
        (x0, y0), (x1, y1), (x2, y2) = poly[i - 1], poly[i], poly[(i + 1) % m]
        a1 = math.atan2(-(x1 - x0), y1 - y0)
        a2 = math.atan2(-(x2 - x1), y2 - y1)
        turn = (a2 - a1) % (2 * math.pi)
        for j in range(k + 1):
            a = a1 + turn * j / k
            pts.append((x1 + r * math.cos(a), y1 + r * math.sin(a)))
    return G.convex_hull(pts)


def offset_area_lb(pts: Sequence[Point], r: float) -> float:
    """Chặn DƯỚI diện tích P ⊕ đĩa r của đa giác đơn P (có thể lõm).

    Lấy max của hai chặn dưới đúng:
    (1) Brunn–Minkowski: |P ⊕ D| ≥ (√|P| + √|D|)² = A + 2r√(πA) + πr² (đúng cho mọi tập compact);
    (2) dải cạnh: R_e = hình chữ nhật dày r phía ngoài cạnh e, cộng hình quạt (nội tiếp) bán kính r ở mỗi
        đỉnh lồi giữa hai pháp tuyến — tất cả nằm trong P ⊕ D, gọi chung là R_e. Khi đó
        |P ⊕ D| ≥ |P ∪ ⋃R_e| ≥ A + Σ_e (|R_e| − |R_e ∩ P|) − Σ_{e<f} |R_e ∩ R_f|  (Bonferroni bậc 2),
        |R_e ∩ P| = Σ_i |R_e ∩ C_i| trên phân hoạch lồi P = ∪ C_i (tính đúng bằng cắt đa giác lồi).
        Chỉ dùng khi các phần lồi đúng là một phân hoạch (tổng diện tích khớp A).
    """
    pts = _ccw(pts)
    A = G.polygon_area(pts)
    bm = A + 2 * r * math.sqrt(math.pi * A) + math.pi * r * r
    parts = [_ccw(p) for p in G.convex_parts(pts)]
    if abs(sum(G.polygon_area(p) for p in parts) - A) > 1e-9 * max(1.0, A):
        return bm  # cắt tai thất bại (trả về bao lồi): không phải phân hoạch
    n = len(pts)
    rects: list[list[Point]] = []
    for k in range(n):
        (ax, ay), (bx, by) = pts[k], pts[(k + 1) % n]
        ln = math.hypot(bx - ax, by - ay)
        if ln <= 0:
            continue
        nx, ny = (by - ay) / ln * r, -(bx - ax) / ln * r  # pháp tuyến ngoài (đa giác ngược chiều kim đồng hồ)
        rects.append([(ax, ay), (ax + nx, ay + ny), (bx + nx, by + ny), (bx, by)][::-1])
    # hình quạt (đa giác nội tiếp) ở đỉnh lồi: nằm giữa hai pháp tuyến, cũng thuộc P ⊕ D
    for k in range(n):
        (x0, y0), (x1, y1), (x2, y2) = pts[k - 1], pts[k], pts[(k + 1) % n]
        if G.cross(pts[k - 1], pts[k], pts[(k + 1) % n]) <= 0:
            continue  # đỉnh lõm hoặc thẳng hàng
        a1 = math.atan2(-(x1 - x0), y1 - y0)
        turn = (math.atan2(-(x2 - x1), y2 - y1) - a1) % (2 * math.pi)
        rects.append([(x1, y1)] + [(x1 + r * math.cos(a1 + turn * j / 8), y1 + r * math.sin(a1 + turn * j / 8))
                                   for j in range(9)])
    rects = [_ccw(q) for q in rects]

    def box(q: list[Point]) -> tuple[float, float, float, float]:
        return min(x for x, _ in q), max(x for x, _ in q), min(y for _, y in q), max(y for _, y in q)

    def meet(a: tuple, b: tuple) -> bool:
        return not (a[1] < b[0] or b[1] < a[0] or a[3] < b[2] or b[3] < a[2])

    rb = [box(q) for q in rects]
    pb = [box(c) for c in parts]
    gain = 0.0
    for i, q in enumerate(rects):
        gain += abs(G.polygon_area(q))
        for c, cb in zip(parts, pb):
            if meet(rb[i], cb):
                x = _clip(q, c)
                if len(x) >= 3:
                    gain -= abs(G.polygon_area(x))
        for j in range(i + 1, len(rects)):
            if meet(rb[i], rb[j]):
                x = _clip(q, rects[j])
                if len(x) >= 3:
                    gain -= abs(G.polygon_area(x))
    return max(bm, A + gain * (1 - 1e-9))


def piece_offset_area_lb(t: PieceType, r: float) -> float:
    """Chặn dưới diện tích mảnh nới r (hình tròn: chính xác π(R + r)²)."""
    if t.pts is None:
        return math.pi * (t.radius + r) ** 2
    return offset_area_lb(t.pts, r)


def area_bound(L: float, W: float, types: list[PieceType], gap: float = GAP) -> int:
    """Cận diện tích chặt chẽ: ⌊|vải ⊕ đĩa r| / Σ q·(chặn dưới |P ⊕ đĩa r|)⌋, r = gap/2.

    Vải ⊕ đĩa r = hình chữ nhật bo góc, diện tích LW + 2r(L + W) + πr².
    """
    r = gap / 2.0
    per_set = sum(t.quantity * piece_offset_area_lb(t, r) for t in types)
    if per_set <= 0:
        return 0
    sheet = L * W + 2 * r * (L + W) + math.pi * r * r
    return int(math.floor(sheet / per_set * (1 + REL_SLACK)))


def min_width(pts: Sequence[Point]) -> float:
    """Bề rộng nhỏ nhất qua mọi hướng (rotating calipers trên bao lồi): min_cạnh max_đỉnh khoảng cách."""
    h = G.convex_hull(pts)
    if len(h) < 3:
        return 0.0
    best = math.inf
    m = len(h)
    for i in range(m):
        a, b = h[i], h[(i + 1) % m]
        ln = math.dist(a, b)
        if ln <= 0:
            continue
        best = min(best, max(abs(G.cross(a, b, p)) / ln for p in h))
    return best


def width_zero(L: float, W: float, types: list[PieceType]) -> bool:
    """True nếu CHỨNG MINH được có loại mảnh không lọt vải ở góc nào (→ 0 bộ).

    Ở góc xoay bất kỳ, chiều cao hình bao ≥ bề rộng nhỏ nhất; đường kính > đường chéo vải cũng không lọt.
    """
    diag = math.hypot(L, W)
    for t in types:
        if t.quantity <= 0:
            continue
        if t.pts is None:
            if 2 * t.radius > W * (1 + REL_SLACK) + 1e-9:
                return True
            continue
        if min_width(t.pts) > W * (1 + REL_SLACK) + 1e-9:
            return True
        h = G.convex_hull(t.pts)
        if max(math.dist(p, q) for p in h for q in h) > diag * (1 + REL_SLACK) + 1e-9:
            return True
    return False


def _seg_dist(px: float, py: float, a: Point, b: Point) -> float:
    """Khoảng cách từ điểm tới đoạn thẳng ab."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    t = 0.0 if d2 <= 0 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / d2))
    return math.hypot(px - a[0] - t * dx, py - a[1] - t * dy)


def _inside(px: float, py: float, pts: Sequence[Point]) -> bool:
    """Điểm nằm trong đa giác (tia ngang)."""
    c = False
    n = len(pts)
    for i in range(n):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
        if (y1 > py) != (y2 > py) and px < x1 + (py - y1) * (x2 - x1) / (y2 - y1):
            c = not c
    return c


def inradius_lb(pts: Sequence[Point], grid: int = 24) -> float:
    """Chặn dưới bán kính đĩa lớn nhất nằm trong đa giác: tìm điểm trong xa biên nhất (lưới + tinh chỉnh).

    Bất kỳ điểm c nằm trong P với khoảng cách tới biên d thì đĩa (c, d) ⊂ P, nên d là chặn dưới đúng.
    Trả về d · (1 − 1e-9) để bù sai số làm tròn.
    """
    pts = list(pts)
    n = len(pts)
    xs = [x for x, _ in pts]
    ys = [y for _, y in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)

    def dist(px: float, py: float) -> float:
        if not _inside(px, py, pts):
            return -1.0
        return min(_seg_dist(px, py, pts[i], pts[(i + 1) % n]) for i in range(n))

    best, bx, by = -1.0, 0.0, 0.0
    for i in range(grid):
        for j in range(grid):
            px = x0 + (x1 - x0) * (i + 0.5) / grid
            py = y0 + (y1 - y0) * (j + 0.5) / grid
            d = dist(px, py)
            if d > best:
                best, bx, by = d, px, py
    step = max(x1 - x0, y1 - y0) / grid
    while step > 1e-3 * max(1.0, best):  # leo đồi đơn giản quanh điểm tốt nhất
        moved = False
        for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step),
                       (step, step), (-step, -step), (step, -step), (-step, step)):
            d = dist(bx + dx, by + dy)
            if d > best:
                best, bx, by, moved = d, bx + dx, by + dy, True
        if not moved:
            step /= 2
    return max(0.0, best) * (1 - 1e-9)


def max_disks_in_strip(L: float, W: float, rho: float, gap: float = GAP) -> int | None:
    """Số đĩa bán kính rho tối đa trong vải, đôi một cách nhau ≥ gap. None nếu công thức không áp dụng
    (rho ≤ (W − gap)/4: đĩa có thể chồng 2 tầng theo chiều dọc).

    Tâm nằm trong [rho, L − rho] × [rho, W − rho]. Khi 2rho + gap > W − 2rho thì |Δy| ≤ W − 2rho < 2rho + gap,
    nên |Δx| ≥ d = √((2rho + gap)² − (W − 2rho)²); xếp tâm theo x: số đĩa ≤ ⌊(L − 2rho)/d⌋ + 1.
    """
    if rho <= 0:
        return None
    if 2 * rho > W or 2 * rho > L:
        return 0
    s = 2 * rho + gap
    v = W - 2 * rho
    if s <= v:
        return None
    d = math.sqrt(s * s - v * v)
    return int(math.floor((L - 2 * rho) / d * (1 + REL_SLACK))) + 1


def disk_bound(L: float, W: float, types: list[PieceType], gap: float = GAP,
               radii: list[float] | None = None) -> int | None:
    """Cận theo đĩa nội tiếp: với mỗi ngưỡng ρ, các mảnh có bán kính nội tiếp ≥ ρ (c mảnh/bộ) chứa đĩa ρ,
    nên n · c ≤ max_disks_in_strip(ρ). None nếu không ngưỡng nào áp dụng được.
    """
    if radii is None:
        radii = [t.radius if t.pts is None else inradius_lb(t.pts) for t in types]
    best = None
    for rho in sorted(set(radii), reverse=True):
        c = sum(t.quantity for t, rr in zip(types, radii) if rr >= rho)
        m = max_disks_in_strip(L, W, rho, gap)
        if m is None or c <= 0:
            continue
        b = m // c
        best = b if best is None else min(best, b)
    return best


def proven_upper_bound(L: float, W: float, types: list[PieceType], gap: float = GAP) -> dict:
    """Mọi cận đã chứng minh và cận tốt nhất ("best"). Trả về dict {tên: giá trị}."""
    types = [t for t in types if t.quantity > 0]
    if not types:
        return {"area": 0, "width": None, "disk": None, "best": 0}
    out: dict = {"area": area_bound(L, W, types, gap)}
    out["width"] = 0 if width_zero(L, W, types) else None
    big = [t for t in types if t.pts is None or min_width(t.pts) > (W - gap) / 2]  # chỉ mảnh to mới có thể áp dụng
    # bán kính nội tiếp ≤ bề rộng nhỏ nhất / 2, nên mảnh hẹp không bao giờ đạt ρ > (W − g)/4: cho 0, khỏi tính
    radii = [(t.radius if t.pts is None else inradius_lb(t.pts)) if t in big else 0.0 for t in types]
    out["disk"] = disk_bound(L, W, types, gap, radii) if big else None
    out["best"] = min(v for v in out.values() if v is not None)
    return out


if __name__ == "__main__":
    # ví dụ: hình vuông 1000 × 1000, chu vi 4000 → |P ⊕ D_0,5| = 1e6 + 2000 + π/4 (lồi: Steiner đúng)
    sq = [(0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0)]
    print(offset_area_lb(sq, 0.5), 1e6 + 2000 + math.pi / 4)
    print(min_width(sq), inradius_lb(sq))
