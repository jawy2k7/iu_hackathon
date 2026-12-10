"""Lõi hình học Numba: tổng Minkowski của hai phần lồi (dùng chung cho BLF và GLS).

Mảnh P đặt tại điểm (X, Y) chồng lên phần lồi Q khi (X, Y) nằm TRONG M = Q ⊕ (−P).
Cạnh của M có được bằng cách trộn cạnh của Q và −P theo góc tăng dần.
"""
from __future__ import annotations

import math

import numpy as np
from src.jit import njit

TWO_PI = 2.0 * math.pi
ANG_TIE = 1e-12


@njit(cache=True)
def _mink_line(V_x, V_y, V_a, V_an, a0, an, abot, offx, offy,
               b0, bn, btop, axis, c, c2):
    """Duyệt tổng Minkowski M = (A + off) ⊕ (−B) của hai phần lồi A, B.

    axis = 0: giao M với đường X = c, trả về khoảng (lo, hi) của Y.
    axis = 1: giao M với đường Y = c, trả về khoảng (lo, hi) của X.
    lo > hi nghĩa là đường không đi qua phần trong của M.
    axis = 2: độ sâu lấn khi B đặt tại điểm (c, c2) = khoảng cách từ điểm tới biên M
              (độ dời ngắn nhất để tách hai phần); trả về (độ sâu, 0), 0 nếu không lấn.
    """
    cx = V_x[a0 + abot] + offx - V_x[b0 + btop]
    cy = V_y[a0 + abot] + offy - V_y[b0 + btop]
    sx = cx
    sy = cy
    lo = np.inf
    hi = -np.inf
    i = 0
    j = 0
    while i < an or j < bn:
        ia = a0 + (abot + i) % an
        jb = b0 + (btop + j) % bn
        if j >= bn:
            take = 1
        elif i >= an:
            take = 2
        else:
            da = V_a[ia] - V_an[jb]
            if da < -ANG_TIE:
                take = 1
            elif da > ANG_TIE:
                take = 2
            else:
                take = 3
        nx = cx
        ny = cy
        if take & 1:
            ia2 = a0 + (abot + i + 1) % an
            nx += V_x[ia2] - V_x[ia]
            ny += V_y[ia2] - V_y[ia]
            i += 1
        if take & 2:
            jb2 = b0 + (btop + j + 1) % bn
            nx -= V_x[jb2] - V_x[jb]
            ny -= V_y[jb2] - V_y[jb]
            j += 1
        if i >= an and j >= bn:  # cạnh cuối phải khép đúng điểm đầu, nếu không sai số cộng dồn làm sót giao điểm
            nx = sx
            ny = sy
        if axis == 2:
            ex = nx - cx
            ey = ny - cy
            ln = math.sqrt(ex * ex + ey * ey)
            if ln > 0.0:
                d = (ex * (c2 - cy) - ey * (c - cx)) / ln
                if d <= 0.0:
                    return 0.0, 0.0
                if d < lo:
                    lo = d
            cx = nx
            cy = ny
            continue
        if axis == 0:
            u0, u1, w0, w1 = cx, nx, cy, ny
        else:
            u0, u1, w0, w1 = cy, ny, cx, nx
        if u0 == c:
            if w0 < lo:
                lo = w0
            if w0 > hi:
                hi = w0
        elif (u0 < c < u1) or (u1 < c < u0):
            w = w0 + (c - u0) * (w1 - w0) / (u1 - u0)
            if w < lo:
                lo = w
            if w > hi:
                hi = w
        cx = nx
        cy = ny
    if axis == 2:
        return lo, 0.0
    return lo, hi
