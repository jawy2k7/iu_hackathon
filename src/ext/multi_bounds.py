"""Cận trên toán học đã chứng minh cho MR1 (nhiều tấm vải), mở rộng N1–N5 từ src/bounds.py.

Tất cả các cận đều bảo thủ tuyệt đối (không bao giờ đánh giá thấp lời giải hợp lệ):
- N4 (cận diện tích cộng dồn theo khe g = 1.0 mm, r = g/2 = 0.5 mm):
    x_k = |tấm_k ⊕ đĩa r| / Σ_t q_t · offset_area_lb(P_t, r)
    - Không tách: n <= Σ_k proven_upper_bound(max(L_k, W_k), min(L_k, W_k))
    - Cho tách:   n <= ⌊Σ_{k khả dụng} x_k⌋
- N5 (mảnh không lọt bất kỳ tấm nào):
    - Kiểm tra bề rộng nhỏ nhất min_width(P_t) <= min(L_k, W_k) và đường kính/chiều dài khả dĩ.
    - Nếu một loại mảnh t không lọt tấm nào -> n_ub = 0.
    - Siết thêm: tấm k không chứa nổi bất kỳ loại mảnh đơn nào -> không đóng góp diện tích (x_k = 0).
    - Siết theo loại mảnh riêng lẻ: với mỗi loại mảnh t, tổng số mảnh t tối đa đặt được trên mọi tấm
      mà t lọt vào bị chặn bởi Σ_{k: t lọt k} ⌊|tấm_k ⊕ r| / offset_area_lb(P_t, r)⌋, do đó
      n <= min_t ⌊max_copies(t) / q_t⌋.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from src import geometry as G
from src.bounds import GAP, REL_SLACK, disk_bound, inradius_lb, min_width, piece_offset_area_lb
from src.ext.multi_verifier import SheetSpec
from src.verifier import PieceType


@dataclass(frozen=True)
class MultiBounds:
    """Tổng hợp cận trên chứng minh được cho đề MR1."""

    ub_split: int
    ub_nosplit: int
    ub_area_split: int
    ub_area_nosplit: int
    per_sheet_x: tuple[float, ...]
    per_sheet_ub: tuple[int, ...]
    piece_fit_sheets: tuple[tuple[int, ...], ...]  # mỗi loại mảnh -> chỉ số các tấm chứa nổi nó
    feasible_types: bool


def _piece_max_extent(t: PieceType) -> tuple[float, float]:
    """Trả về (bề rộng nhỏ nhất mọi hướng, đường kính tối đa giữa hai đỉnh) của mảnh."""
    if t.pts is None:
        d = 2.0 * float(t.radius)
        return d, d
    w_min = min_width(t.pts)
    hull = G.convex_hull(t.pts)
    diam = 0.0
    m = len(hull)
    for i in range(m):
        x1, y1 = hull[i]
        for j in range(i + 1, m):
            d = math.hypot(hull[j][0] - x1, hull[j][1] - y1)
            if d > diam:
                diam = d
    return w_min, diam


def _extent_can_fit(w_min: float, diam: float, L: float, W: float, is_circle: bool) -> bool:
    """Điều kiện CẦN (bảo thủ) để mảnh với (w_min, diam) lọt tấm L×W."""
    long_side = max(L, W)
    short_side = min(L, W)
    eps = 1e-6
    if w_min > short_side + eps:
        return False
    if is_circle:
        return True
    return diam <= math.hypot(long_side, short_side) + eps


def _piece_can_possibly_fit(t: PieceType, L: float, W: float) -> bool:
    """Điều kiện CẦN (bảo thủ, không bao giờ loại nhầm mảnh thật sự lọt) để mảnh t lọt tấm L×W."""
    w_min, diam = _piece_max_extent(t)
    return _extent_can_fit(w_min, diam, L, W, t.pts is None)


def _sheet_offset_area(L: float, W: float, r: float) -> float:
    """Diện tích |vải ⊕ đĩa r| = L·W + 2r(L + W) + πr²."""
    return L * W + 2.0 * r * (L + W) + math.pi * r * r


def multi_upper_bounds(
    sheets: list[SheetSpec],
    types: list[PieceType],
    gap: float = GAP,
) -> MultiBounds:
    """Tính cận trên toán học chứng minh được cho cả chế độ tách (ub_split) và không tách (ub_nosplit)."""
    if not sheets or not types:
        return MultiBounds(0, 0, 0, 0, (), (), (), False)

    r = gap / 2.0
    piece_off = [piece_offset_area_lb(t, r) for t in types]
    per_set_off = sum(t.quantity * a for t, a in zip(types, piece_off))
    if per_set_off <= 0.0:
        return MultiBounds(0, 0, 0, 0, tuple(0.0 for _ in sheets), tuple(0 for _ in sheets), (), False)

    # Tiền tính (w_min, diam) đúng 1 lần cho mỗi loại mảnh thay vì lặp lại K lần
    extents = [_piece_max_extent(t) for t in types]
    fit_sheets: list[tuple[int, ...]] = []
    sheet_has_any_piece = [False] * len(sheets)
    for ti, t in enumerate(types):
        w_min, diam = extents[ti]
        is_c = t.pts is None
        ok = tuple(k for k, sh in enumerate(sheets) if _extent_can_fit(w_min, diam, sh.L, sh.W, is_c))
        fit_sheets.append(ok)
        for k in ok:
            sheet_has_any_piece[k] = True

    feasible_types = all(len(ok) > 0 for ok in fit_sheets)

    # Tính x_k và cận từng tấm (không tách), tái dùng piece_off & extents (nhanh hơn 5–6×, đồng nhất toán học)
    per_sheet_x: list[float] = []
    per_sheet_ub: list[int] = []
    per_sheet_area_int: list[int] = []
    sheet_off_areas = [_sheet_offset_area(sh.L, sh.W, r) for sh in sheets]
    inrad_cache: dict[int, float] = {}
    active_idx = [ti for ti, t in enumerate(types) if t.quantity > 0]
    active_types = [types[ti] for ti in active_idx]

    ub_cache: dict[tuple[float, float], int] = {}
    for k, sh in enumerate(sheets):
        xk = (sheet_off_areas[k] / per_set_off) if sheet_has_any_piece[k] else 0.0
        area_ub_k = int(math.floor(xk * (1.0 + REL_SLACK)))
        per_sheet_x.append(xk)
        per_sheet_area_int.append(area_ub_k)

        key = (max(sh.L, sh.W), min(sh.L, sh.W))
        if key not in ub_cache:
            L_k, W_k = key
            diag_k = math.hypot(L_k, W_k)
            ub_k = area_ub_k
            if ub_k > 0:
                w_zero = False
                for ti in active_idx:
                    w_min, diam = extents[ti]
                    if w_min > W_k * (1.0 + REL_SLACK) + 1e-9:
                        w_zero = True
                        break
                    if types[ti].pts is not None and diam > diag_k * (1.0 + REL_SLACK) + 1e-9:
                        w_zero = True
                        break
                if w_zero:
                    ub_k = 0
                else:
                    thresh = (W_k - gap) / 2.0
                    big_ti = [ti for ti in active_idx if types[ti].pts is None or extents[ti][0] > thresh]
                    if big_ti:
                        radii: list[float] = []
                        big_set = set(big_ti)
                        for ti in active_idx:
                            if ti not in big_set:
                                radii.append(0.0)
                            else:
                                if ti not in inrad_cache:
                                    t_obj = types[ti]
                                    inrad_cache[ti] = float(t_obj.radius) if t_obj.pts is None else inradius_lb(t_obj.pts)
                                radii.append(inrad_cache[ti])
                        db = disk_bound(L_k, W_k, active_types, gap, radii)
                        if db is not None and db < ub_k:
                            ub_k = db
            ub_cache[key] = ub_k
        per_sheet_ub.append(ub_cache[key])

    if not feasible_types:
        return MultiBounds(
            ub_split=0,
            ub_nosplit=0,
            ub_area_split=0,
            ub_area_nosplit=0,
            per_sheet_x=tuple(per_sheet_x),
            per_sheet_ub=tuple(0 for _ in sheets),
            piece_fit_sheets=tuple(fit_sheets),
            feasible_types=False,
        )

    ub_area_split = int(math.floor(sum(per_sheet_x) * (1.0 + REL_SLACK)))
    ub_area_nosplit = sum(per_sheet_area_int)
    ub_nosplit = sum(per_sheet_ub)

    # Siết thêm ub_split bằng cận sức chứa theo từng loại mảnh (đặc biệt hiệu quả ở S3 có mảnh lớn kén tấm!)
    ub_by_type = ub_area_split
    for ti, t in enumerate(types):
        a_off = piece_off[ti]
        if a_off <= 0.0:
            continue
        max_copies = 0
        for k in fit_sheets[ti]:
            max_copies += int(math.floor(sheet_off_areas[k] / a_off * (1.0 + REL_SLACK)))
        ub_t = max_copies // t.quantity
        if ub_t < ub_by_type:
            ub_by_type = ub_t

    ub_split = min(ub_area_split, ub_by_type)
    # Bảo đảm không mâu thuẫn: ub_nosplit <= ub_split (N2)
    ub_nosplit = min(ub_nosplit, ub_split)

    return MultiBounds(
        ub_split=ub_split,
        ub_nosplit=ub_nosplit,
        ub_area_split=ub_area_split,
        ub_area_nosplit=ub_area_nosplit,
        per_sheet_x=tuple(per_sheet_x),
        per_sheet_ub=tuple(per_sheet_ub),
        piece_fit_sheets=tuple(fit_sheets),
        feasible_types=True,
    )
