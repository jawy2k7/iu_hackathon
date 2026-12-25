#!/usr/bin/env python3
"""Khop khoi (A4): dat khoi B sat khoi A hon muc 'cong ca L'.
Thu 2 cach dat B: giu nguyen, hoac xoay 180 do quanh tam dai (de mep rang cua khop nhau).
Sau do doi B sang trai den khi khe nho nhat giua 2 khoi cham GAP. Chi dung hinh hoc vector."""
import numpy as np

GAP = 1.0005


def seg_dist(P: np.ndarray, Q: np.ndarray) -> float:
    """Khoang cach nho nhat giua bien hai da giac P, Q (mang Nx2), tinh tren moi cap canh."""
    a, b = P, np.roll(P, -1, 0)
    c, d = Q, np.roll(Q, -1, 0)

    def pt_seg(p, s0, s1):  # p: (m,2), s: (n,2) -> (m,n)
        v = s1 - s0
        w = p[:, None, :] - s0[None, :, :]
        t = np.clip((w * v[None]).sum(-1) / np.maximum((v * v).sum(-1), 1e-18)[None], 0, 1)
        proj = s0[None] + t[..., None] * v[None]
        return np.hypot(*(p[:, None, :] - proj).transpose(2, 0, 1))

    return float(min(pt_seg(a, c, d).min(), pt_seg(c, a, b).min()))


def inside(p, poly) -> bool:
    """Diem p nam trong da giac (ray casting)."""
    x, y = p; n = len(poly); ins = False
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            ins = not ins
    return ins


def ok_pair(P, Q) -> bool:
    """Hai manh cach nhau >= GAP va khong long nhau."""
    if seg_dist(P, Q) < GAP:
        return False
    return not (inside(P[0], Q) or inside(Q[0], P))


def min_shift(A: list, B: list, start: float, step: float = 2.0) -> float:
    """B dat o x+start (hop le). Doi sang trai tung buoc, roi chia doi; tra ve do doi nho nhat con hop le."""
    amax = max(p[:, 0].max() for p in A)
    bbA = [(p[:, 0].min(), p[:, 0].max(), p[:, 1].min(), p[:, 1].max()) for p in A]

    def valid(s):
        for q in B:
            qx0, qx1 = q[:, 0].min() + s, q[:, 0].max() + s
            if qx0 > amax + GAP:
                continue
            qy0, qy1 = q[:, 1].min(), q[:, 1].max()
            Q = q + np.array([s, 0.0])
            for P, (x0, x1, y0, y1) in zip(A, bbA):
                if x1 + GAP < qx0 or qx1 + GAP < x0 or y1 + GAP < qy0 or qy1 + GAP < y0:
                    continue
                if not ok_pair(P, Q):
                    return False
        return True

    s = start
    while s - step > 0 and valid(s - step):
        s -= step
    lo, hi = s - step, s  # hi hop le
    for _ in range(25):
        m = (lo + hi) / 2
        if valid(m): hi = m
        else: lo = m
    return hi + 1e-4


def rot180(polys: list, L: float, W: float) -> list:
    """Xoay 180 do quanh tam hinh chu nhat [0,L]x[0,W] (giu nguyen thu tu dinh)."""
    return [np.column_stack([L - p[:, 0], W - p[:, 1]]) for p in polys]
