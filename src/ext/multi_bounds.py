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
from src.bounds import GAP, REL_SLACK, min_width, piece_offset_area_lb, proven_upper_bound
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


def _piece_can_possibly_fit(t: PieceType, L: float, W: float) -> bool:
    """Điều kiện CẦN (bảo thủ, không bao giờ loại nhầm mảnh thật sự lọt) để mảnh t lọt tấm L×W."""
    long_side = max(L, W)
    short_side = min(L, W)
    eps = 1e-6
    if t.pts is None:
        d = 2.0 * float(t.radius)
        return d <= short_side + eps
    w_min, diam = _piece_max_extent(t)
    if w_min > short_side + eps:
        return False
    # Đường chéo tấm vải là khoảng cách lớn nhất giữa hai điểm bất kỳ trong tấm
    diag = math.hypot(long_side, short_side)
    if diam > diag + eps:
        return False
    return True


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

    # Kiểm tra từng loại mảnh lọt được những tấm nào (N5)
    fit_sheets: list[tuple[int, ...]] = []
    sheet_has_any_piece = [False] * len(sheets)
    for t in types:
        ok = tuple(k for k, sh in enumerate(sheets) if _piece_can_possibly_fit(t, sh.L, sh.W))
        fit_sheets.append(ok)
        for k in ok:
            sheet_has_any_piece[k] = True

    feasible_types = all(len(ok) > 0 for ok in fit_sheets)

    # Tính x_k và cận từng tấm (không tách)
    per_sheet_x: list[float] = []
    per_sheet_ub: list[int] = []
    per_sheet_area_int: list[int] = []
    sheet_off_areas = [_sheet_offset_area(sh.L, sh.W, r) for sh in sheets]

    # Cache theo cỡ tấm chuẩn hóa (max, min) để tránh tính lại proven_upper_bound cho tấm giống cỡ
    ub_cache: dict[tuple[float, float], int] = {}
    for k, sh in enumerate(sheets):
        if sheet_has_any_piece[k]:
            xk = sheet_off_areas[k] / per_set_off
        else:
            xk = 0.0
        per_sheet_x.append(xk)
        per_sheet_area_int.append(int(math.floor(xk * (1.0 + REL_SLACK))))

        key = (max(sh.L, sh.W), min(sh.L, sh.W))
        if key not in ub_cache:
            b = proven_upper_bound(key[0], key[1], types, gap=gap)
            ub_cache[key] = int(b["best"])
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
