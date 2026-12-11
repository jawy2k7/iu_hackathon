"""Thuật toán xếp v0: Bottom-Left Fill (BLF) trên các phần lồi đã nới khe.

Ý tưởng (hướng 1, tầng xếp nền):
- Mỗi loại mảnh x mỗi góc xoay = một "hình" (shape). Đa giác được rút gọn phình
  ra, chia thành phần lồi, rồi nới mỗi phần thêm r = khe/2. Hai hình đã nới không
  chồng lên nhau thì hai mảnh gốc cách nhau >= khe.
- Mảnh P đặt tại điểm (X, Y) đụng phần lồi Q_j khi (X, Y) nằm TRONG tổng Minkowski
  Q_j ⊕ (−P_i) (một đa giác lồi). Giao tổng này với một đường thẳng cho ra một
  khoảng cấm, nên tìm chỗ trống trên một đường thẳng là bài toán gộp khoảng.
- BLF: quét X từ trái sang theo bước `step`; trên mỗi đường thẳng đứng tìm Y thấp
  nhất không bị cấm; được chỗ rồi thì trượt sang trái và xuống cho tới khi chạm.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

import numpy as np
from src.jit import njit

from src import geometry as G
from src.gls import OV_TOL, pair_overlap, resolve
from src.nfp import TWO_PI, _mink_line
from src.timer import Deadline
from src.retry import State, choose_move, first_fail, move_candidates
from src.verifier import PieceType



# ---------------------------------------------------------------- lõi Numba

@njit(cache=True)
def _line_intervals(s, axis, c, lim,
                    S_p0, S_np, S_ix0, S_ix1, S_iy0, S_iy1,
                    P_v0, P_nv, P_bot, P_top, P_x0, P_x1, P_y0, P_y1,
                    V_x, V_y, V_a, V_an,
                    Q_s, Q_x, Q_y, nq, buf_lo, buf_hi):
    """Gom các khoảng cấm của hình s trên đường axis (0: X = c, 1: Y = c).

    lim: chỉ xét mảnh đã đặt có cạnh dưới/trái (đã nới) nhỏ hơn lim theo trục còn lại.
    """
    cnt = 0
    for q in range(nq):
        qs = Q_s[q]
        qx = Q_x[q]
        qy = Q_y[q]
        if axis == 0:
            # phần trong của khoảng X của hai hình đã nới phải chồng nhau
            if qx + S_ix1[qs] <= c + S_ix0[s] or qx + S_ix0[qs] >= c + S_ix1[s]:
                continue
            if qy + S_iy0[qs] >= lim:
                continue
        else:
            if qy + S_iy1[qs] <= c + S_iy0[s] or qy + S_iy0[qs] >= c + S_iy1[s]:
                continue
            if qx + S_ix0[qs] >= lim:
                continue
        for pa in range(S_p0[qs], S_p0[qs] + S_np[qs]):
            ax0 = P_x0[pa] + qx
            ax1 = P_x1[pa] + qx
            ay0 = P_y0[pa] + qy
            ay1 = P_y1[pa] + qy
            for pb in range(S_p0[s], S_p0[s] + S_np[s]):
                if axis == 0:
                    if not (ax0 - P_x1[pb] < c < ax1 - P_x0[pb]):
                        continue
                else:
                    if not (ay0 - P_y1[pb] < c < ay1 - P_y0[pb]):
                        continue
                lo, hi = _mink_line(V_x, V_y, V_a, V_an, P_v0[pa], P_nv[pa], P_bot[pa], qx, qy,
                                    P_v0[pb], P_nv[pb], P_top[pb], axis, c, 0.0)
                if lo < hi:
                    if cnt == buf_lo.shape[0]:
                        return -1
                    buf_lo[cnt] = lo
                    buf_hi[cnt] = hi
                    cnt += 1
    return cnt


@njit(cache=True)
def _lowest_free(cnt, buf_lo, buf_hi, vmax):
    """Giá trị nhỏ nhất trong [0, vmax] không nằm trong khoảng mở nào; -1 nếu không có."""
    order = np.argsort(buf_lo[:cnt])
    v = 0.0
    for k in order:
        if buf_lo[k] >= v:
            break
        if buf_hi[k] > v:
            v = buf_hi[k]
            if v > vmax:
                return -1.0
    return v if v <= vmax else -1.0


@njit(cache=True)
def _slide_stop(cnt, buf_lo, buf_hi, cur):
    """Trượt về phía giảm từ cur: dừng ở mép phải gần nhất của khoảng cấm phía trước."""
    best = 0.0
    for k in range(cnt):
        if buf_lo[k] < cur - 1e-9:
            v = min(buf_hi[k], cur)
            if v > best:
                best = v
    return best


@njit(cache=True)
def _bl_scan(s, x_start, step, L, W,
             S_p0, S_np, S_w, S_h, S_ix0, S_ix1, S_iy0, S_iy1,
             P_v0, P_nv, P_bot, P_top, P_x0, P_x1, P_y0, P_y1,
             V_x, V_y, V_a, V_an,
             Q_s, Q_x, Q_y, nq, buf_lo, buf_hi):
    """Tìm điểm trái-dưới: X nhỏ nhất (theo lưới bước step, từ x_start) có Y trống.

    Trả về (x, y); x < 0 nếu không đặt được.
    """
    xmax = L - S_w[s]
    ymax = W - S_h[s]
    if xmax < 0.0 or ymax < 0.0:
        return -1.0, -1.0
    x = x_start
    last = False
    while True:
        if x >= xmax:
            x = xmax
            last = True
        cnt = _line_intervals(s, 0, x, np.inf, S_p0, S_np, S_ix0, S_ix1, S_iy0, S_iy1,
                              P_v0, P_nv, P_bot, P_top, P_x0, P_x1, P_y0, P_y1,
                              V_x, V_y, V_a, V_an, Q_s, Q_x, Q_y, nq, buf_lo, buf_hi)
        if cnt < 0:
            return -1.0, -1.0
        y = _lowest_free(cnt, buf_lo, buf_hi, ymax)
        if y >= 0.0:
            return x, y
        if last:
            return -1.0, -1.0
        x += step


@njit(cache=True)
def _compact(s, x, y,
             S_p0, S_np, S_ix0, S_ix1, S_iy0, S_iy1,
             P_v0, P_nv, P_bot, P_top, P_x0, P_x1, P_y0, P_y1,
             V_x, V_y, V_a, V_an,
             Q_s, Q_x, Q_y, nq, buf_lo, buf_hi):
    """Trượt mảnh sang trái rồi xuống dưới, lặp tới khi không nhúc nhích được."""
    for _ in range(30):
        cnt = _line_intervals(s, 1, y, x + S_ix1[s], S_p0, S_np, S_ix0, S_ix1, S_iy0, S_iy1,
                              P_v0, P_nv, P_bot, P_top, P_x0, P_x1, P_y0, P_y1,
                              V_x, V_y, V_a, V_an, Q_s, Q_x, Q_y, nq, buf_lo, buf_hi)
        if cnt < 0:
            return x, y
        nx = _slide_stop(cnt, buf_lo, buf_hi, x)
        cnt = _line_intervals(s, 0, nx, y + S_iy1[s], S_p0, S_np, S_ix0, S_ix1, S_iy0, S_iy1,
                              P_v0, P_nv, P_bot, P_top, P_x0, P_x1, P_y0, P_y1,
                              V_x, V_y, V_a, V_an, Q_s, Q_x, Q_y, nq, buf_lo, buf_hi)
        if cnt < 0:
            return nx, y
        ny = _slide_stop(cnt, buf_lo, buf_hi, y)
        moved = (x - nx) + (y - ny)
        x = nx
        y = ny
        if moved < 1e-6:
            break
    return x, y


# ---------------------------------------------------------------- dựng hình

MAX_PARTS = 24  # số phần lồi tối đa mong muốn cho một mảnh
COARSE_TOL = 0.5  # dung sai rút gọn thô (mm), dùng khi giảm được nhiều phần lồi
COARSE_MIN_GAIN = 0.75  # dùng bản thô nếu số phần lồi <= 75% bản mịn
GLS_MAX_PIECES = 2500  # quá số mảnh này thì ma trận N x N của GLS quá lớn: bỏ pha GLS

@dataclass
class Shape:
    """Một loại mảnh ở một góc xoay. Tọa độ cục bộ: bbox hình gốc bắt đầu ở (0, 0)."""
    type_idx: int
    theta: float
    ox: float  # điểm đặt (x, y) -> dời (x - ox, y - oy) sau khi xoay đỉnh gốc
    oy: float
    w: float
    h: float
    parts: list[list[G.Point]] = field(default_factory=list)
    # các mảnh đơn bên trong: (chỉ số hình đơn, dx, dy). Hình đơn: [(chính nó, 0, 0)];
    # cặp ghép 180°: hai mảnh đơn, mảnh thứ hai đặt lệch (dx, dy).
    members: list[tuple[int, float, float]] = field(default_factory=list)


def _fits(pts: list[G.Point], th: float, L: float, W: float) -> float:
    """Độ dư nhỏ nhất (mm) khi xoay góc th; âm nghĩa là không lọt tấm vải."""
    r = G.rotate(pts, th)
    xs = [x for x, _ in r]
    ys = [y for _, y in r]
    return min(L - (max(xs) - min(xs)), W - (max(ys) - min(ys)))


def candidate_angles(pts: list[G.Point], L: float, W: float) -> list[float]:
    """Các góc thử: 0/90/180/270 độ. Nếu không góc nào lọt tấm vải thì tìm góc xiên lọt được."""
    base = [k * math.pi / 2 for k in range(4)]
    ok = [th for th in base if _fits(pts, th, L, W) >= 0]
    if ok:
        return ok
    # mảnh quá dài: dò góc xiên theo bước 0,05 độ, lấy góc có độ dư lớn nhất
    best, best_th = -math.inf, 0.0
    for k in range(1800):
        th = k * math.pi / 3600
        f = _fits(pts, th, L, W)
        if f > best:
            best, best_th = f, th
    return [best_th, best_th + math.pi] if best >= 0 else []


ANGLE_SETS = ("goc", "mbr", "a8", "goc+mbr", "a12", "lon+mbr")  # xem angle_set()
BIG_TYPE_RATIO = 0.25  # "lon+mbr": chỉ thêm góc lẻ cho loại có diện tích >= 25% loại lớn nhất


def _dedup_angles(ths: list[float]) -> list[float]:
    """Bỏ góc trùng (theo mod 2π, sai số 1e-7 rad), giữ thứ tự xuất hiện đầu tiên."""
    out: list[float] = []
    for th in ths:
        th = th % (2 * math.pi)
        if all(min(abs(th - u), 2 * math.pi - abs(th - u)) > 1e-7 for u in out):
            out.append(th)
    return out


def angle_set(pts: list[G.Point], L: float, W: float, mode: str = "goc", big: bool = True) -> list[float]:
    """Các góc thử cho một loại mảnh theo tập góc `mode` (chỉ giữ góc lọt tấm vải).

    "goc": 0/90/180/270 (= candidate_angles, hành vi cũ). "mbr": góc hình chữ nhật bao nhỏ nhất + k·90°.
    "a8": bước 45°. "a12": bước 30°. "goc+mbr": hợp của goc và mbr (≤ 8 góc).
    "lon+mbr": như goc+mbr nhưng chỉ cho loại lớn (big=True), loại nhỏ giữ goc.
    Không góc nào lọt thì lùi về candidate_angles (có dò góc xiên).
    >>> [round(math.degrees(a)) for a in angle_set([(0, 0), (10, 0), (10, 5), (0, 5)], 100, 100, "a8")]
    [0, 45, 90, 135, 180, 225, 270, 315]
    """
    if mode == "goc" or (mode == "lon+mbr" and not big):
        return candidate_angles(pts, L, W)
    q = math.pi / 2
    base = [k * q for k in range(4)]
    m = G.mbr_angle(pts)
    mbr = [m + k * q for k in range(4)]
    if mode == "mbr":
        ths = mbr
    elif mode == "a8":
        ths = [k * math.pi / 4 for k in range(8)]
    elif mode == "a12":
        ths = [k * math.pi / 6 for k in range(12)]
    elif mode in ("goc+mbr", "lon+mbr"):
        ths = base + mbr
    else:
        raise ValueError(f"tập góc không biết: {mode}")
    ok = [th for th in _dedup_angles(ths) if _fits(pts, th, L, W) >= 0]
    return ok if ok else candidate_angles(pts, L, W)


def build_shapes(types: list[PieceType], gap: float, tol: float,
                 L: float, W: float, angles: str = "goc") -> list[list[Shape]]:
    """Dựng các hình (mỗi góc xoay) cho từng loại mảnh: rút gọn, chia lồi, nới gap/2."""
    r = gap / 2.0
    out: list[list[Shape]] = []
    max_area = max((t.area for t in types if t.pts is not None), default=0.0)
    for ti, t in enumerate(types):
        if t.pts is None:
            R = t.radius
            poly = G.circle_polygon(R, R, R + r)
            out.append([Shape(ti, 0.0, -R, -R, 2 * R, 2 * R, [poly])])
            continue
        # hình quá nhiều phần lồi thì mọi phép va chạm chậm theo bình phương: nới dung sai rút gọn
        # (vẫn phình ra ngoài nên an toàn, chỉ tốn thêm chút vải)
        for tl in (tol, 0.5, 1.0, 2.0):
            cparts = G.convex_parts(G.simplify_outer(t.pts, tl))
            if len(cparts) <= MAX_PARTS:
                break
        # thời gian va chạm tỉ lệ bình phương số phần lồi: nếu rút gọn thô hơn (COARSE_TOL) bớt được
        # nhiều phần lồi thì dùng bản thô (diện tích chỉ tăng ~0,4%, BLF/GLS nhanh ~2 lần)
        if tl < COARSE_TOL:
            coarse = G.convex_parts(G.simplify_outer(t.pts, COARSE_TOL))
            if len(coarse) <= COARSE_MIN_GAIN * len(cparts):
                cparts = coarse
        parts = [G.inflate_convex(p, r) for p in cparts]
        shapes = []
        big = t.area >= BIG_TYPE_RATIO * max_area
        for th in angle_set(t.pts, L, W, angles, big):
            rot = G.rotate(t.pts, th)
            ox = min(x for x, _ in rot)
            oy = min(y for _, y in rot)
            w = max(x for x, _ in rot) - ox
            h = max(y for _, y in rot) - oy
            rp = [[(x - ox, y - oy) for x, y in G.rotate(p, th)] for p in parts]
            shapes.append(Shape(ti, th, ox, oy, w, h, rp))
        out.append(shapes)
    return out


class Arrays:
    """Gom mọi hình thành mảng phẳng cho Numba."""

    def __init__(self, shapes: list[Shape]) -> None:
        S_p0, S_np, P_v0, P_nv = [], [], [], []
        P_x0, P_x1, P_y0, P_y1, V_x, V_y = [], [], [], [], [], []
        S_ix0, S_ix1, S_iy0, S_iy1 = [], [], [], []
        for sh in shapes:
            S_p0.append(len(P_v0))
            S_np.append(len(sh.parts))
            allx = [x for p in sh.parts for x, _ in p]
            ally = [y for p in sh.parts for _, y in p]
            S_ix0.append(min(allx)); S_ix1.append(max(allx))
            S_iy0.append(min(ally)); S_iy1.append(max(ally))
            for p in sh.parts:
                P_v0.append(len(V_x))
                P_nv.append(len(p))
                xs = [x for x, _ in p]
                ys = [y for _, y in p]
                P_x0.append(min(xs)); P_x1.append(max(xs))
                P_y0.append(min(ys)); P_y1.append(max(ys))
                V_x.extend(xs)
                V_y.extend(ys)
        f = lambda a: np.asarray(a, dtype=np.float64)
        i = lambda a: np.asarray(a, dtype=np.int64)
        self.S_p0, self.S_np = i(S_p0), i(S_np)
        self.S_w = f([sh.w for sh in shapes])
        self.S_h = f([sh.h for sh in shapes])
        self.S_ix0, self.S_ix1, self.S_iy0, self.S_iy1 = f(S_ix0), f(S_ix1), f(S_iy0), f(S_iy1)
        self.P_v0, self.P_nv = i(P_v0), i(P_nv)
        self.P_x0, self.P_x1, self.P_y0, self.P_y1 = f(P_x0), f(P_x1), f(P_y0), f(P_y1)
        self.V_x, self.V_y = f(V_x), f(V_y)
        # góc cạnh (đỉnh k -> k+1) trong [0, 2π); V_an: góc của cạnh sau khi lật dấu (−B)
        V_a = np.zeros(len(V_x))
        for p0, n in zip(P_v0, P_nv):
            for k in range(n):
                a, b = p0 + k, p0 + (k + 1) % n
                V_a[a] = math.atan2(V_y[b] - V_y[a], V_x[b] - V_x[a]) % TWO_PI
        self.V_a = V_a
        self.V_an = np.where(V_a < math.pi, V_a + math.pi, V_a - math.pi)
        # điểm xuất phát khi trộn cạnh = đầu cạnh có góc nhỏ nhất, tự khớp với thứ tự góc
        # (chọn theo tọa độ "đỉnh thấp nhất" có thể lệch khi hai đỉnh gần ngang nhau)
        self.P_bot = i([int(np.argmin(V_a[p0:p0 + n])) for p0, n in zip(P_v0, P_nv)])
        self.P_top = i([int(np.argmin(self.V_an[p0:p0 + n])) for p0, n in zip(P_v0, P_nv)])

    def tup(self) -> tuple:
        """Bộ mảng theo thứ tự mà src/gls.py giải nén."""
        return (self.S_p0, self.S_np, self.S_w, self.S_h, self.S_ix0, self.S_ix1, self.S_iy0, self.S_iy1,
                self.P_v0, self.P_nv, self.P_bot, self.P_top, self.P_x0, self.P_x1, self.P_y0, self.P_y1,
                self.V_x, self.V_y, self.V_a, self.V_an)


# ---------------------------------------------------------------- BLF một lượt

class Packer:
    """Xếp lần lượt từng mảnh bằng BLF; giữ danh sách mảnh đã đặt."""

    def __init__(self, shapes: list[Shape], arrays: Arrays, L: float, W: float, step: float, cap: int) -> None:
        self.shapes = shapes
        self.A = arrays
        self.L, self.W, self.step = L, W, step
        self.Q_s = np.zeros(cap, dtype=np.int64)
        self.Q_x = np.zeros(cap)
        self.Q_y = np.zeros(cap)
        self.nq = 0
        self.buf_lo = np.empty(1 << 20)
        self.buf_hi = np.empty(1 << 20)
        self.ptr = [0.0] * len(shapes)  # điểm X bắt đầu quét cho mỗi hình (chỉ tăng)

    def preload(self, pieces: list[tuple[int, int, float, float]]) -> None:
        """Nạp sẵn các mảnh đơn đã đặt (loại, hình, x, y)."""
        for _, s, x, y in pieces:
            k = self.nq
            self.Q_s[k], self.Q_x[k], self.Q_y[k] = s, x, y
            self.nq += 1

    def _scan(self, s: int) -> tuple[float, float]:
        a = self.A
        return _bl_scan(s, self.ptr[s], self.step, self.L, self.W,
                        a.S_p0, a.S_np, a.S_w, a.S_h, a.S_ix0, a.S_ix1, a.S_iy0, a.S_iy1,
                        a.P_v0, a.P_nv, a.P_bot, a.P_top, a.P_x0, a.P_x1, a.P_y0, a.P_y1,
                        a.V_x, a.V_y, a.V_a, a.V_an,
                        self.Q_s, self.Q_x, self.Q_y, self.nq, self.buf_lo, self.buf_hi)

    def _compact(self, s: int, x: float, y: float) -> tuple[float, float]:
        a = self.A
        return _compact(s, x, y, a.S_p0, a.S_np, a.S_ix0, a.S_ix1, a.S_iy0, a.S_iy1,
                        a.P_v0, a.P_nv, a.P_bot, a.P_top, a.P_x0, a.P_x1, a.P_y0, a.P_y1,
                        a.V_x, a.V_y, a.V_a, a.V_an,
                        self.Q_s, self.Q_x, self.Q_y, self.nq, self.buf_lo, self.buf_hi)

    def place(self, shape_ids: list[int]) -> int | None:
        """Đặt một mảnh, chọn góc có mép phải nhỏ nhất. Trả về chỉ số hình, None nếu hết chỗ."""
        best = None
        for s in shape_ids:
            if self.ptr[s] < 0:
                continue
            x, y = self._scan(s)
            if x < 0:
                self.ptr[s] = -1.0  # vùng trống chỉ thu hẹp: hình này không bao giờ đặt được nữa
                continue
            self.ptr[s] = x
            key = (x + self.shapes[s].w, y)
            if best is None or key < best[0]:
                best = (key, s, x, y)
        if best is None:
            return None
        _, s, x, y = best
        x, y = self._compact(s, x, y)
        k = self.nq
        self.Q_s[k], self.Q_x[k], self.Q_y[k] = s, x, y
        self.nq += 1
        return s


# ---------------------------------------------------------------- vòng lặp anytime

def upper_bound(L: float, W: float, types: list[PieceType], gap: float) -> int:
    """Cận trên số bộ: mỗi mảnh nới gap/2 chiếm A + P*gap/2 + π(gap/2)², vải nới thêm gap/2 mỗi phía."""
    r = gap / 2.0
    per_set = 0.0
    for t in types:
        if t.pts is None:
            a = math.pi * (t.radius + r) ** 2
        else:
            a = t.area + G.perimeter(t.pts) * r + math.pi * r * r
        per_set += t.quantity * a
    return int((L + gap) * (W + gap) // per_set)


def _line(arr: Arrays, s: int, axis: int, c: float, Q_s: np.ndarray, Q_x: np.ndarray, Q_y: np.ndarray,
          nq: int, buf_lo: np.ndarray, buf_hi: np.ndarray) -> int:
    """Gọi _line_intervals với bộ mảng arr (tiện cho phần ghép cặp)."""
    a = arr
    return _line_intervals(s, axis, c, np.inf, a.S_p0, a.S_np, a.S_ix0, a.S_ix1, a.S_iy0, a.S_iy1,
                           a.P_v0, a.P_nv, a.P_bot, a.P_top, a.P_x0, a.P_x1, a.P_y0, a.P_y1,
                           a.V_x, a.V_y, a.V_a, a.V_an, Q_s, Q_x, Q_y, nq, buf_lo, buf_hi)


def best_pair(shapes: list[Shape], arr: Arrays, sa: int, sb: int, area: float,
              L: float, W: float, samples: int = 120) -> tuple[float, float, float] | None:
    """Tìm chỗ đặt hình sb sát hình sa (đặt ở gốc) sao cho hình chữ nhật bao chung ít thừa nhất.

    Thử các đường ngang/dọc cắt qua hai hình; trên mỗi đường, mọi điểm chạm (mép khoảng cấm)
    còn trống đều là ứng viên. Trả về (hiệu suất = diện tích 2 mảnh / diện tích bao, dx, dy).
    """
    A, B = shapes[sa], shapes[sb]
    Q_s = np.array([sa], dtype=np.int64)
    Q_x = np.zeros(1)
    Q_y = np.zeros(1)
    buf_lo, buf_hi = np.empty(1 << 16), np.empty(1 << 16)
    best = None
    for axis, lo_c, hi_c in ((1, -B.h, A.h), (0, -B.w, A.w)):
        for k in range(1, samples):
            c = lo_c + (hi_c - lo_c) * k / samples
            cnt = _line(arr, sb, axis, c, Q_s, Q_x, Q_y, 1, buf_lo, buf_hi)
            if cnt <= 0:
                continue
            lo, hi = buf_lo[:cnt], buf_hi[:cnt]
            for v in np.concatenate([lo, hi]):
                if np.any((lo < v) & (v < hi)):
                    continue  # điểm này nằm trong khoảng cấm khác
                x, y = (v, c) if axis == 1 else (c, v)
                bw = max(A.w, x + B.w) - min(0.0, x)
                bh = max(A.h, y + B.h) - min(0.0, y)
                if bw > L or bh > W:
                    continue
                eff = 2 * area / (bw * bh)
                if best is None or eff > best[0]:
                    best = (eff, float(x), float(y))
    return best


def add_pairs(types: list[PieceType], shapes: list[Shape], groups: list[list[int]],
              L: float, W: float, min_gain: float = 0.03, min_area_ratio: float = 0.25,
              general: bool = False) -> list[list[int]]:
    """Thêm hình "cặp ghép 180°" cho các loại mảnh lớn nếu cặp lấp đầy hình bao tốt hơn mảnh đơn.

    general=False: chỉ cặp (0°, 180°), (90°, 270°) như cũ; True: mọi cặp (θ, θ + 180°) trong nhóm.

    Trả về danh sách chỉ số hình cặp cho từng loại (rỗng nếu không ghép).
    """
    arr = Arrays(shapes)
    max_area = max(t.area for t in types)
    pair_groups: list[list[int]] = [[] for _ in types]
    for ti, t in enumerate(types):
        if t.pts is None or t.area < min_area_ratio * max_area:
            continue
        if general:
            # mọi cặp hình (θ, θ + 180°) với θ < 180° (tập góc mới)
            cands = [(sa, sb) for sa in groups[ti] for sb in groups[ti]
                     if shapes[sa].theta < math.pi - 1e-9
                     and abs((shapes[sb].theta - shapes[sa].theta) % (2 * math.pi) - math.pi) < 1e-7]
        else:
            by_theta = {round(shapes[s].theta / (math.pi / 2)) % 4: s for s in groups[ti]
                        if abs(shapes[s].theta / (math.pi / 2) - round(shapes[s].theta / (math.pi / 2))) < 1e-9}
            # cặp (0°, 180°) và (90°, 270°)
            cands = [(by_theta[q], by_theta[q + 2]) for q in (0, 1) if q in by_theta and q + 2 in by_theta]
        for sa, sb in cands:
            single_eff = t.area / (shapes[sa].w * shapes[sa].h)
            n_pp = len(shapes[sa].parts) * len(shapes[sb].parts)
            res = best_pair(shapes, arr, sa, sb, t.area, L, W, samples=max(12, min(120, 20000 // n_pp)))
            if res is None or res[0] < single_eff + min_gain:
                continue
            _, dx, dy = res
            mx, my = min(0.0, dx), min(0.0, dy)
            A, B = shapes[sa], shapes[sb]
            parts = ([[(x - mx, y - my) for x, y in p] for p in A.parts]
                     + [[(x + dx - mx, y + dy - my) for x, y in p] for p in B.parts])
            w = max(A.w, dx + B.w) - mx
            h = max(A.h, dy + B.h) - my
            shapes.append(Shape(ti, A.theta, 0.0, 0.0, w, h, parts, [(sa, -mx, -my), (sb, dx - mx, dy - my)]))
            pair_groups[ti].append(len(shapes) - 1)
    return pair_groups


def _blf_run(shapes: list[Shape], arr: Arrays, groups: list[list[int]], pair_groups: list[list[int]],
             qty: list[int], order: list[int], target: int, best_n: int, L: float, W: float,
             step: float, deadline: Deadline, preload: list[tuple[int, int, float, float]] = (),
             interleave: bool = False) -> tuple[int, list[list[tuple[int, float, float]]]]:
    """Một lượt BLF với mục tiêu target bộ (không tính các mảnh nạp sẵn).

    interleave=False: xếp hết từng loại mảnh (lớn trước) cho cả target bộ; nhắm quá cao thì
    loại đầu chiếm hết chỗ và có thể ra 0 bộ. interleave=True: xếp trọn từng bộ một (trong bộ
    vẫn lớn trước); hết chỗ thì dừng và giữ các bộ đã đủ.
    Trả về (số bộ đủ, mảnh đơn mới đặt theo loại).
    """
    packer = Packer(shapes, arr, L, W, step, len(preload) + target * sum(qty) + 1)
    packer.preload(list(preload))
    placed: list[list[tuple[int, float, float]]] = [[] for _ in qty]

    def fill(t: int, need: int) -> None:
        # đặt theo cặp ghép trước (nếu có), hết chỗ cho cặp thì đặt mảnh đơn
        for group in ([pair_groups[t]] if pair_groups[t] else []) + [groups[t]]:
            size = len(shapes[group[0]].members)
            while need - len(placed[t]) >= size and not deadline.expired():
                s = packer.place(group)
                if s is None:
                    break
                k = packer.nq - 1
                x, y = float(packer.Q_x[k]), float(packer.Q_y[k])
                placed[t].extend((m, x + dx, y + dy) for m, dx, dy in shapes[s].members)

    if interleave:
        for r in range(1, target + 1):
            for t in order:
                fill(t, r * qty[t])
                if len(placed[t]) < r * qty[t]:
                    return r - 1, placed
        return target, placed
    n_sets = target
    for t in order:
        fill(t, n_sets * qty[t])
        n_sets = min(n_sets, len(placed[t]) // qty[t])
        if n_sets <= best_n:  # lượt này không thể hơn kết quả đang có
            break
    return n_sets, placed


def _compress(arr: Arrays, groups: list[list[int]], G_t: np.ndarray, G_s: np.ndarray, G_x: np.ndarray,
              G_y: np.ndarray, goal: float, W: float, deadline: Deadline, rng: random.Random) -> float:
    """Co dải chứa các mảnh từ độ dài hiện tại về goal; sau mỗi lần co, GLS gỡ lấn.

    Mảnh lòi ra ngoài dải mới bị đẩy vào trong. Co không được thì quay lại trạng thái trước
    và co bước nhỏ hơn. Dừng khi tới goal hoặc hết giờ; G_* luôn giữ trạng thái hợp lệ
    ngắn nhất. Trả về độ dài dải đạt được.
    """
    A = arr.tup()
    T_s0 = np.array([g[0] for g in groups], dtype=np.int64)
    T_ns = np.array([len(g) for g in groups], dtype=np.int64)
    S_w = arr.S_w
    cur = max(goal, float(np.max(G_x + S_w[G_s])))
    delta = max(20.0, (cur - goal) / 4)
    saved = (G_s.copy(), G_x.copy(), G_y.copy())
    while cur > goal and not deadline.expired():
        nxt = max(goal, cur - delta)
        # mảnh rộng hơn dải mới: xoay sang góc hẹp nhất của loại đó (goal đảm bảo góc này lọt)
        for i in np.nonzero(S_w[G_s] > nxt)[0]:
            s = min(groups[G_t[i]], key=lambda q: S_w[q])
            G_s[i], G_y[i] = s, min(G_y[i], W - arr.S_h[s])
        np.minimum(G_x, nxt - S_w[G_s], out=G_x)
        if resolve(A, T_s0, T_ns, G_t, G_s, G_x, G_y, nxt, W, deadline, rng):
            cur = nxt
            saved = (G_s.copy(), G_x.copy(), G_y.copy())
            delta *= 1.5
        else:
            G_s[:], G_x[:], G_y[:] = saved
            delta /= 2
            if delta < 0.5:
                delta = 4.0  # bước quá nhỏ: thử lại (GLS ngẫu nhiên nên lần sau có thể khác)
    return cur


def _arrays(pieces: list[tuple[int, int, float, float]]) -> tuple[np.ndarray, ...]:
    """Tách danh sách (loại, hình, x, y) thành 4 mảng G_t, G_s, G_x, G_y."""
    return (np.array([p[0] for p in pieces], dtype=np.int64), np.array([p[1] for p in pieces], dtype=np.int64),
            np.array([p[2] for p in pieces], dtype=np.float64), np.array([p[3] for p in pieces], dtype=np.float64))


def _strip_phase(shapes: list[Shape], arr: Arrays, groups: list[list[int]], pair_groups: list[list[int]],
                 qty: list[int], order: list[int], best_n: int, best: list[tuple[int, int, float, float]],
                 n_ub: int, L: float, W: float, step: float, deadline: Deadline, rng: random.Random,
                 log=None, max_pieces: int = GLS_MAX_PIECES) -> tuple[int, list[tuple[int, int, float, float]]]:
    """Nhét thêm từng bộ: BLF đặt bộ mới trên dải dài 2L (giữ cách xếp cũ), rồi co dải về L."""
    attempt = 0
    while best_n < n_ub and deadline.left() > 1.0:
        if len(best) + sum(qty) > max_pieces:
            break  # ma trận N x N của GLS quá lớn
        n1, placed = _blf_run(shapes, arr, groups, pair_groups, qty, order, 1, 0, 2 * L, W, step,
                              deadline, preload=best)
        if n1 < 1:
            break
        G_t, G_s, G_x, G_y = _arrays(best + [(t, s, x, y) for t in range(len(qty)) for s, x, y in placed[t][: qty[t]]])
        cur = _compress(arr, groups, G_t, G_s, G_x, G_y, L, W, deadline, rng)
        attempt += 1
        ok = cur <= L
        if log:
            log(f"GLS lượt {attempt}: {best_n + 1} bộ -> {'được' if ok else f'chưa được (dải còn {cur:.1f} mm)'}"
                f", còn {deadline.left():.1f}s")
        if not ok:
            break
        best_n += 1
        best = [(int(G_t[i]), int(G_s[i]), float(G_x[i]), float(G_y[i])) for i in range(len(G_t))]
    return best_n, best


def _period(A: tuple, S_w: np.ndarray, S_h: np.ndarray, G_s: np.ndarray, G_x: np.ndarray, G_y: np.ndarray,
            Lb: float, gap: float) -> float:
    """Chu kỳ lặp nhỏ nhất P: khối dời sang phải P không lấn khối gốc (tìm nhị phân).

    P >= (Lb + gap) / 2 để khối cách một (dời 2P) chắc chắn không chạm nhau.
    P = Lb + gap luôn hợp lệ (mảnh gốc cách nhau >= gap theo trục x).
    """
    lo, hi = (Lb + gap) / 2, Lb + gap
    # chỉ xét cặp (i, bản sao j) có hình bao (nới gap) giao nhau với một P nào đó trong [lo, hi]
    x0, x1, y0, y1 = G_x, G_x + S_w[G_s] + gap, G_y, G_y + S_h[G_s] + gap
    I, J = np.nonzero((x0[None, :] + lo < x1[:, None]) & (x0[:, None] < x1[None, :] + hi)
                      & (y0[None, :] < y1[:, None]) & (y0[:, None] < y1[None, :]))

    def ok(P: float) -> bool:
        return all(pair_overlap(G_s[i], G_x[i], G_y[i], G_s[j], G_x[j] + P, G_y[j], A) <= OV_TOL
                   for i, j in zip(I, J))

    if ok(lo):
        return lo
    while hi - lo > 0.05:
        mid = (lo + hi) / 2
        if ok(mid):
            hi = mid
        else:
            lo = mid
    return hi


def _tile_phase(shapes: list[Shape], arr: Arrays, groups: list[list[int]], pair_groups: list[list[int]],
                qty: list[int], order: list[int], set_area: float, n_ub: int, L: float, W: float,
                step: float, gap: float, deadline: Deadline, rng: random.Random, log=None,
                ks: tuple[int, ...] = (1, 2, 3), max_pieces: int = 2500
                ) -> tuple[int, list[tuple[int, int, float, float]]]:
    """Lặp khối: xếp chặt k bộ trong một khối cao W (BLF rồi co bằng GLS), nhân khối dọc
    chiều dài tấm vải với chu kỳ nhỏ nhất, BLF lấp phần dư. Thử vài k, giữ kết quả nhiều bộ nhất.
    """
    A = arr.tup()
    ks = [k for k in ks if 2 * k <= n_ub and k * sum(qty) <= max_pieces]
    # khối không thể ngắn hơn diện tích / W, cũng không hẹp hơn mảnh hẹp nhất của mỗi loại
    min_w = max(min(arr.S_w[s] for s in g) for g in groups)
    best: tuple[int, list[tuple[int, int, float, float]]] = (0, [])
    for i, k in enumerate(ks):
        sub = Deadline(deadline.left() / (len(ks) - i) * 0.8)  # chừa 20% cho phần lấp
        n1, placed = _blf_run(shapes, arr, groups, pair_groups, qty, order, k, 0, L, W, step, sub)
        if n1 < k:
            continue
        G_t, G_s, G_x, G_y = _arrays([(t, s, x, y) for t in range(len(qty)) for s, x, y in placed[t][: k * qty[t]]])
        _compress(arr, groups, G_t, G_s, G_x, G_y, max(min_w, k * set_area / W), W, sub, rng)
        Lb = float(np.max(G_x + arr.S_w[G_s]))
        P = _period(A, arr.S_w, arr.S_h, G_s, G_x, G_y, Lb, gap)
        m = int((L - Lb) // P) + 1
        tiled = [(int(G_t[q]), int(G_s[q]), float(G_x[q]) + j * P, float(G_y[q]))
                 for j in range(m) for q in range(len(G_t))]
        n_extra, extra = 0, []
        if n_ub > m * k:
            # chỉ lấp phần đuôi: gốc tọa độ dời tới khối kề cuối, nạp sẵn 2 khối cuối
            # (khối trước nữa nằm hẳn bên trái vì P >= (Lb + gap) / 2)
            x0 = max(0, m - 2) * P
            tail = [(t, s, x - x0, y) for t, s, x, y in tiled[max(0, m - 2) * len(G_t):]]
            n_extra, placed = _blf_run(shapes, arr, groups, pair_groups, qty, order, n_ub - m * k, 0,
                                       L - x0, W, step, deadline, preload=tail)
            extra = [(t, s, x + x0, y) for t in range(len(qty)) for s, x, y in placed[t][: n_extra * qty[t]]]
        n = m * k + n_extra
        if log:
            log(f"Lặp khối k={k}: khối dài {Lb:.1f} mm, chu kỳ {P:.1f} mm, {m} khối + {n_extra} bộ lấp"
                f" = {n} bộ, còn {deadline.left():.1f}s")
        if n > best[0]:
            best = (n, tiled + extra)
    return best


@dataclass
class Prepared:
    """Dữ liệu dựng sẵn cho một đề: các hình (loại × góc), nhóm theo loại, cặp ghép, cận trên."""
    shapes: list
    arr: "Arrays"
    groups: list[list[int]]
    pair_groups: list[list[int]]
    qty: list[int]
    n_ub: int
    base_order: list[int]
    angles: str = "goc"
    build_s: float = 0.0  # giây dựng hình + cặp ghép
    # M6 (src/retry.py): tập góc thứ hai dựng sẵn, chỉ số hình nối sau các hình của tập đầu (cùng shapes/arr)
    alt_groups: list[list[int]] | None = None
    alt_pair_groups: list[list[int]] | None = None
    can_ang: list[bool] | None = None  # loại có tập góc thứ hai khác tập đầu
    alt_angles: str = ""
    alt_build_s: float = 0.0


def prepare(L: float, W: float, types: list[PieceType], gap: float = 1.001, tol: float = 0.2,
            use_pairs: bool = True, angles: str = "goc") -> Prepared:
    """Dựng hình, nhóm theo loại, cặp ghép 180° và cận trên (phần đầu của solve_layout).

    angles: tập góc (xem angle_set); mỗi tập góc là một bộ hình riêng, dùng chung cận trên.
    """
    import time
    t0 = time.monotonic()
    per_type = build_shapes(types, gap, tol, L, W, angles)
    shapes = [sh for group in per_type for sh in group]
    for k, sh in enumerate(shapes):
        sh.members = [(k, 0.0, 0.0)]
    groups, k = [], 0
    for group in per_type:
        groups.append(list(range(k, k + len(group))))
        k += len(group)
    qty = [t.quantity for t in types]
    n_ub = upper_bound(L, W, types, gap)
    if any(all(sh.w > L or sh.h > W for sh in group) for group in per_type):
        n_ub = 0  # có loại mảnh không lọt tấm vải ở góc nào: không xếp được bộ nào
    pair_groups = (add_pairs(types, shapes, groups, L, W, general=angles != "goc") if use_pairs and n_ub > 0
                   else [[] for _ in types])
    arr = Arrays(shapes)
    base_order = sorted(range(len(types)), key=lambda t: -types[t].area)
    return Prepared(shapes, arr, groups, pair_groups, qty, n_ub, base_order, angles, time.monotonic() - t0)


ALT_ANGLES = {"mbr": "goc", "goc": "mbr"}  # M6: tập góc còn lại của mỗi tập
ALT_MAX_SHARE = 0.05  # dựng tập góc thứ hai tốn quá 5 % ngân sách thì tắt M6


def with_alt_angles(p: Prepared, L: float, W: float, types: list[PieceType], gap: float, tol: float,
                    use_pairs: bool, budget_s: float, log=None) -> Prepared:
    """Dựng thêm tập góc thứ hai (ALT_ANGLES) cho M6, nối vào cùng bộ hình; trả về Prepared mới (p không đổi).

    Không dựng (trả về p) nếu tập góc không có cặp trong ALT_ANGLES, không có bộ nào, hoặc ước/đo thời gian dựng
    vượt ALT_MAX_SHARE × budget_s. Hình của tập đầu giữ nguyên chỉ số, nên mọi chỉ số cũ (groups, pair_groups)
    vẫn đúng.
    """
    alt = ALT_ANGLES.get(p.angles)
    if alt is None or p.n_ub <= 0 or p.build_s > ALT_MAX_SHARE * budget_s:
        return p
    q = prepare(L, W, types, gap, tol, use_pairs, angles=alt)
    if q.build_s > ALT_MAX_SHARE * budget_s:
        if log:
            log(f"M6: dựng góc {alt} mất {q.build_s:.2f}s > {ALT_MAX_SHARE:.0%} ngân sách, tắt M6")
        return p
    off = len(p.shapes)
    extra = []
    for sh in q.shapes:
        extra.append(Shape(sh.type_idx, sh.theta, sh.ox, sh.oy, sh.w, sh.h, sh.parts,
                           [(m + off, dx, dy) for m, dx, dy in sh.members]))
    shapes = p.shapes + extra
    sig = lambda pr, t: sorted(round(pr.shapes[s].theta % (2 * math.pi), 6) for s in pr.groups[t])
    can_ang = [types[t].pts is not None and sig(p, t) != sig(q, t) for t in range(len(types))]
    r = Prepared(shapes, Arrays(shapes), p.groups, p.pair_groups, p.qty, p.n_ub, p.base_order, p.angles, p.build_s,
                 [[s + off for s in g] for g in q.groups], [[s + off for s in g] for g in q.pair_groups],
                 can_ang, alt, q.build_s)
    if log:
        log(f"M6: dựng thêm góc {alt}: {len(q.shapes)} hình, {q.build_s:.2f}s, {sum(can_ang)} loại đổi được")
    return r


def interleave_pass(p: Prepared, L: float, W: float, step: float, blf_deadline: Deadline,
                    deadline: Deadline | None = None, log=None) -> tuple[int, list]:
    """Lượt BLF xếp xen kẽ từng bộ (có cặp ghép, rồi thử không ghép cặp).

    Xếp xen kẽ cho ngay số bộ "an toàn", không sụp khi nhắm cao. Cặp ghép 180° không phải lúc
    nào cũng tốt (vd. 30 loại mảnh, s09): thử cả không ghép cặp, giữ cách cho nhiều bộ hơn
    (ghi vào p.pair_groups) để các lượt BLF sau dùng tiếp. Trả về (số bộ, mảnh đơn theo loại).
    """
    deadline = deadline or blf_deadline
    n_sets, placed = _blf_run(p.shapes, p.arr, p.groups, p.pair_groups, p.qty, p.base_order, p.n_ub, 0,
                              L, W, step, blf_deadline, interleave=True)
    if log:
        log(f"BLF xen kẽ: {n_sets} bộ (cận trên {p.n_ub}), còn {deadline.left():.1f}s")
    if any(p.pair_groups) and n_sets < p.n_ub and not blf_deadline.expired():
        no_pairs = [[] for _ in p.qty]
        n2, placed2 = _blf_run(p.shapes, p.arr, p.groups, no_pairs, p.qty, p.base_order, p.n_ub, 0,
                               L, W, step, blf_deadline, interleave=True)
        if log:
            log(f"BLF xen kẽ không ghép cặp: {n2} bộ, còn {deadline.left():.1f}s")
        if n2 > n_sets:
            n_sets, placed, p.pair_groups = n2, placed2, no_pairs
    return n_sets, placed


def ml_target(nh: float | None, best_n: int, n_ub: int, bias: float = 0.0,
              hi_margin: float = 1.0) -> tuple[int, int] | None:
    """Từ dự đoán n̂ (số bộ cuối cùng) ra (mục tiêu BLF đầu tiên, cận hi của tìm nhị phân).

    Mục tiêu = round(n̂ + bias) kẹp trong [best_n + 1, n_ub]; hi = ceil(n̂ + hi_margin) (cũng kẹp).
    n̂ None/NaN/vô cực → None (dùng hành vi cũ).
    >>> ml_target(20.4, 15, 30)
    (20, 22)
    >>> ml_target(float("nan"), 15, 30) is None
    True
    """
    if nh is None or not isinstance(nh, (int, float)) or not math.isfinite(nh) or best_n >= n_ub:
        return None
    target = min(n_ub, max(best_n + 1, int(round(nh + bias))))
    hi = min(n_ub, max(target, int(math.ceil(nh + hi_margin))))
    return target, hi


@dataclass(frozen=True)
class BlfConfig:
    """Một cấu hình của pha BLF (xen kẽ + tìm nhị phân mục tiêu). BLF tất định: cấu hình khác thì kết quả khác.

    step: bước quét X (mm). pairs: "auto" (thử có/không cặp ghép 180°, giữ cách tốt hơn), "on", "off".
    order: thứ tự loại mảnh — "area" (diện tích giảm dần), "length" (chiều dài hình bao lớn nhất giảm dần),
    "height" (bề cao nhỏ nhất qua các góc, giảm dần), "shuffle:<seed>" (diện tích nhân nhiễu ±35%).
    interleave: có chạy lượt xếp xen kẽ từng bộ trước không (cấu hình phụ thường tắt: chúng nhắm thẳng
    vào best+1 của bố cục tốt nhất đang có, rẻ hơn nhiều). seed: cho các lần thử lại xáo thứ tự.
    cost: hệ số thời gian một lượt BLF so với cấu hình gốc (để quyết định còn đủ giờ chạy không).
    angles: tập góc xoay (xem angle_set): "goc" = 0/90/180/270; tập khác dựng bộ hình riêng (lười, lần đầu cần).
    """
    name: str
    step: float = 8.0
    pairs: str = "auto"
    order: str = "area"
    interleave: bool = True
    seed: int = 0
    cost: float = 1.0
    angles: str = "goc"


# Danh mục cấu hình cho --portfolio on, chạy lần lượt theo thứ tự này khi còn đủ giờ.
# Cấu hình đầu PHẢI có lượt xen kẽ (để luôn có lời giải và dự đoán n̂ cho các cấu hình sau); mặc định là "goc"
# (giống --portfolio off) để portfolio không bao giờ kém pha BLF cũ.
# Sửa danh sách này để thử cấu hình khác (xem results/portfolio_report.md).
CONFIGS: dict[str, BlfConfig] = {c.name: c for c in (
    BlfConfig("goc"),
    BlfConfig("buoc4", step=4.0, interleave=False, cost=2.4),
    BlfConfig("buoc6", step=6.0, interleave=False, cost=1.4),
    BlfConfig("khongcap", pairs="off", interleave=False, seed=2),
    BlfConfig("cocap", pairs="on", interleave=False, seed=3),
    BlfConfig("xao1", order="shuffle:1", interleave=False, seed=1),
    BlfConfig("xao2", order="shuffle:2", interleave=False, seed=4),
    BlfConfig("dai", order="length", interleave=False, seed=5),
    BlfConfig("cao", order="height", interleave=False, seed=6),
    BlfConfig("xk_buoc4", step=4.0, cost=2.4, seed=7),
    BlfConfig("xk_xao1", order="shuffle:1", seed=8),
    # góc xoay lẻ (results/angles_report.md). cost ~ số góc / 4 (mỗi lần đặt thử mọi góc của loại)
    BlfConfig("mbr", angles="mbr", interleave=False, seed=11),
    BlfConfig("a8", angles="a8", interleave=False, seed=12, cost=2.0),
    BlfConfig("gocmbr", angles="goc+mbr", interleave=False, seed=13, cost=2.0),
    BlfConfig("a12", angles="a12", interleave=False, seed=14, cost=3.0),
    BlfConfig("lonmbr", angles="lon+mbr", interleave=False, seed=15, cost=1.5),
    # bản có lượt xen kẽ riêng: để đo một tập góc chạy một mình (--portfolio-set "=xk_mbr")
    BlfConfig("xk_mbr", angles="mbr", seed=21),
    BlfConfig("xk_a8", angles="a8", seed=22, cost=2.0),
    BlfConfig("xk_gocmbr", angles="goc+mbr", seed=23, cost=2.0),
    BlfConfig("xk_lonmbr", angles="lon+mbr", seed=25, cost=1.5),
)}
# Bản góc MBR của các cấu hình trên (results/angles_report.md): "m_goc" = goc nhưng mỗi loại mảnh xoay theo
# góc hình chữ nhật bao nhỏ nhất + k·90°; "g4" = góc 0/90/180/270 làm cấu hình phụ (nhắm best+1, không xen kẽ).
for _k in ("goc", "khongcap", "cocap", "buoc6", "xao1", "xao2", "dai", "cao"):
    _c = CONFIGS[_k]
    CONFIGS["m_" + _k] = BlfConfig("m_" + _k, step=_c.step, pairs=_c.pairs, order=_c.order,
                                   interleave=_c.interleave, seed=_c.seed + 100, cost=_c.cost, angles="mbr")
CONFIGS["g4"] = BlfConfig("g4", interleave=False, seed=31)
# Danh mục cũ (góc 0/90/180/270), thứ tự theo số lần đạt nhiều bộ hơn "goc" trên 40 file (results/portfolio_report.md)
PORTFOLIO_GOC: tuple[BlfConfig, ...] = tuple(CONFIGS[k] for k in (
    "goc", "khongcap", "dai", "buoc6", "cocap", "xao1", "cao", "xao2"))
# Mặc định (A4, results/angles_report.md): giữ "goc" đứng đầu (không bao giờ kém pha BLF cũ), ngay sau là "mbr"
# (mỗi loại mảnh xoay theo góc hình chữ nhật bao nhỏ nhất + k·90°), rồi các cấu hình thắng nhiều nhất. 40 file: 22,68 -> 22,85.
PORTFOLIO: tuple[BlfConfig, ...] = tuple(CONFIGS[k] for k in (
    "goc", "mbr", "m_dai", "m_buoc6", "khongcap", "dai", "buoc6", "cocap", "xao1"))
# Bản đo thử: mọi cấu hình đều xoay theo góc MBR (22,82 nhưng stress s09 kém 1 bộ) — dùng --portfolio-set "=m_goc,..."
PORTFOLIO_MBR: tuple[BlfConfig, ...] = tuple(CONFIGS[k] for k in (
    "m_goc", "m_khongcap", "m_dai", "m_buoc6", "m_cocap", "g4", "m_xao1", "m_cao", "m_xao2"))


def portfolio_from_names(names: str) -> tuple[BlfConfig, ...]:
    """Chuỗi "goc,xao1,dai" -> danh sách cấu hình; luôn bắt đầu bằng "goc".

    Bắt đầu bằng "=" thì dùng đúng danh sách đó (không tự thêm "goc"), để đo một cấu hình chạy một mình;
    cấu hình đầu khi đó nên có lượt xen kẽ (vd. "=xk_mbr").
    >>> [c.name for c in portfolio_from_names("xao1,dai")]
    ['goc', 'xao1', 'dai']
    >>> [c.name for c in portfolio_from_names("=xk_mbr,dai")]
    ['xk_mbr', 'dai']
    """
    exact = names.startswith("=")
    out = [] if exact else [CONFIGS["goc"]]
    for k in names.lstrip("=").split(","):
        k = k.strip()
        if k and (exact or k != "goc"):
            out.append(CONFIGS[k])
    return tuple(out) if out else (CONFIGS["goc"],)
PORTFOLIO_GLS_SHARE = 0.4  # phần thời gian (sau khi dựng hình) luôn chừa cho GLS khi chạy portfolio


def type_order(types: list[PieceType], shapes: list[Shape], groups: list[list[int]], order: str) -> list[int]:
    """Thứ tự xếp các loại mảnh theo tên cấu hình (xem BlfConfig.order).

    >>> type_order([PieceType("a", 1, pts=[(0, 0), (1, 0), (1, 1)])], [], [[]], "area")
    [0]
    """
    idx = list(range(len(types)))
    if order == "length" and shapes:
        return sorted(idx, key=lambda t: (-max(max(shapes[s].w, shapes[s].h) for s in groups[t]), -types[t].area))
    if order == "height" and shapes:
        return sorted(idx, key=lambda t: (-min(shapes[s].h for s in groups[t]), -types[t].area))
    if order.startswith("shuffle:"):
        r = random.Random(int(order.split(":")[1]))
        noise = [r.uniform(0.65, 1.35) for _ in idx]
        return sorted(idx, key=lambda t: -types[t].area * noise[t])
    return sorted(idx, key=lambda t: -types[t].area)


def strip_length(shapes: list[Shape], pieces: list[tuple[int, int, float, float]]) -> float:
    """Mép phải xa nhất của các mảnh (mm): bố cục ngắn hơn để lại nhiều chỗ hơn cho GLS."""
    return max((x + shapes[s].w for _, s, x, _ in pieces), default=0.0)


@dataclass
class BlfResult:
    """Kết quả pha BLF của một cấu hình."""
    name: str
    n: int
    pieces: list  # mảnh đơn (loại, hình, x, y)
    pair_groups: list[list[int]]
    order: list[int]
    seconds: float
    strip: float
    n_il: int = 0
    t_il: float = 0.0
    nh: float | None = None  # dự đoán n̂ đã dùng (để cấu hình sau dùng lại)
    run_s: float = 0.0  # thời gian trung bình một lượt tìm mục tiêu
    angles: str = "goc"  # tập góc (bộ hình) mà pieces/pair_groups tham chiếu tới


def blf_phase(p: Prepared, L: float, W: float, types: list[PieceType], cfg: BlfConfig,
              deadline: Deadline, blf_deadline: Deadline, use_gls: bool = True, log=None,
              predict=None, nh: float | None = None, stop_at: int | None = None,
              rng: random.Random | None = None, floor: int = 0,
              pair_hint: list[list[int]] | None = None, retry: str = "cu", trial_log=None,
              policy=None) -> BlfResult:
    """Pha BLF của một cấu hình: lượt xen kẽ rồi tìm nhị phân mục tiêu; dừng khi hội tụ (2 lần hỏng ở
    best+1, nếu GLS chạy được), hết blf_deadline, hoặc đạt stop_at (cận trên đã chứng minh).

    predict: hàm (n_il, t_il) -> n̂, chỉ gọi khi nh là None; nh: n̂ đã có sẵn (dùng chung giữa các cấu hình).
    rng: dùng cho các lần thử lại xáo thứ tự (mặc định Random(cfg.seed)). Không sửa p (cặp ghép chọn riêng
    trong kết quả). floor: số bộ của bố cục tốt nhất đã có (cấu hình trước): tìm mục tiêu bắt đầu từ
    floor + 1 và hội tụ khi hỏng 2 lần ở floor + 1, vì kết quả ≤ floor bộ không còn ích.
    pair_hint: cặp ghép đã chọn ở cấu hình trước, dùng khi cfg.pairs = "auto" mà không chạy lượt xen kẽ.
    retry: "cu" (đổi một cặp kề từ thứ tự gốc, như cũ), "moi" (không lặp trạng thái, nước đi cộng dồn, src/retry.py),
    "khampha" (như moi nhưng chọn nước đi ngẫu nhiên đều, để thu dữ liệu), "ai"/"tanso" (như moi nhưng chọn nước bằng
    policy(cands, ctx) -> tên nước; lỗi thì quay về moi). trial_log: hàm nhận dict, gọi mỗi lượt tìm mục tiêu.
    Nếu p có tập góc thứ hai (with_alt_angles) và retry khác "cu" thì bật M6 (đổi tập góc theo loại).
    """
    import time
    t_start = time.monotonic()
    shapes, arr, groups, qty, n_ub = p.shapes, p.arr, p.groups, p.qty, p.n_ub
    stop_at = n_ub if stop_at is None else min(stop_at, n_ub)
    no_pairs = [[] for _ in qty]
    pair_groups = no_pairs if cfg.pairs == "off" else p.pair_groups
    if cfg.pairs == "auto" and not cfg.interleave and pair_hint is not None:
        pair_groups = pair_hint
    base_order = p.base_order if cfg.order == "area" else type_order(types, shapes, groups, cfg.order)
    rng = random.Random(cfg.seed) if rng is None else rng
    best_n, best_pieces = 0, []  # mảnh đơn: (loại, hình, x, y)
    hi = n_ub
    n_il, t_il = 0, 0.0
    # lượt đầu chỉ 1 bộ (rất nhanh) để luôn có lời giải; sau đó nhắm ~80% cận trên vì BLF
    # thường đạt cỡ đó, nhắm thẳng cận trên thường hỏng nặng và tốn giờ
    queue = [1, max(1, int(0.8 * n_ub))]
    target, fails, attempt = queue.pop(0), 0, 0
    run_t, run_k = 0.0, 0  # thời gian các lượt tìm mục tiêu (để ước lượng giá một lượt)
    if floor > 0 and not cfg.interleave:
        tg = ml_target(nh, floor, n_ub)
        target, hi = tg if tg is not None else (min(n_ub, floor + 1), n_ub)
        queue = []
    if cfg.interleave and n_ub > 0:
        t0 = time.monotonic()
        n_sets, placed = _blf_run(shapes, arr, groups, pair_groups, qty, base_order, n_ub, 0,
                                  L, W, cfg.step, blf_deadline, interleave=True)
        if log:
            log(f"[{cfg.name}] BLF xen kẽ: {n_sets} bộ (cận trên {n_ub}), còn {deadline.left():.1f}s")
        if cfg.pairs == "auto" and any(pair_groups) and n_sets < n_ub and not blf_deadline.expired():
            n2, placed2 = _blf_run(shapes, arr, groups, no_pairs, qty, base_order, n_ub, 0,
                                   L, W, cfg.step, blf_deadline, interleave=True)
            if log:
                log(f"[{cfg.name}] BLF xen kẽ không ghép cặp: {n2} bộ, còn {deadline.left():.1f}s")
            if n2 > n_sets:
                n_sets, placed, pair_groups = n2, placed2, no_pairs
        t_il = time.monotonic() - t0
        n_il = n_sets
        if n_sets > 0:
            best_n = n_sets
            best_pieces = [(t, s, x, y) for t in range(len(types)) for s, x, y in placed[t][: n_sets * qty[t]]]
            queue = [max(max(best_n, floor) + 1, int(0.8 * n_ub))]
            target = queue.pop(0)
            if nh is None and predict is not None:
                try:
                    nh = predict(n_sets, t_il)
                except Exception as e:  # mô hình lỗi: giữ hành vi cũ
                    nh = None
                    if log:
                        log(f"ML lỗi ({type(e).__name__}: {e}), dùng mục tiêu cũ")
            tg = ml_target(nh, max(best_n, floor), n_ub)
            if tg is not None:
                target, hi = tg
                if log:
                    log(f"[{cfg.name}] ML: mục tiêu {target}, hi {hi} (cũ: {queue[-1] if queue else target})")

    def gls_can_run() -> bool:
        return use_gls and (best_n + 1) * sum(qty) <= GLS_MAX_PIECES

    areas = [t.area for t in types]
    can_pair = [bool(g) for g in pair_groups]
    use_alt = retry != "cu" and p.alt_groups is not None
    base_state = State(tuple(base_order), tuple(can_pair), (0,) * len(qty) if use_alt else ())
    pairs_on = any(pair_groups)  # cặp ghép bật chung (lượt xen kẽ có thể đã tắt hết)
    last_pairs = None  # cặp ghép (có/không theo loại) của lượt vừa chạy: đặc trưng cho policy
    cur, last, state_target, tried_by, prev_info = base_state, None, None, {}, None
    mrng = random.Random(cfg.seed * 7919 + 13)  # rng riêng của nước đi: không đụng rng của chế độ cũ
    t_total = max(deadline.left(), 1e-9)

    def need_t(tg: int) -> list[int]:
        return [tg * q for q in qty]

    if use_gls and not gls_can_run():
        blf_deadline = deadline  # pha GLS sẽ không chạy (quá nhiều mảnh): BLF dùng hết thời gian
    while best_n < stop_at and not blf_deadline.expired() and not (gls_can_run() and fails >= 2):
        lvl = max(best_n, floor)
        if target <= lvl:
            break
        pg_run, g_run, move, n_tried, cand_log = pair_groups, groups, ("none", None), 0, None
        if retry == "cu":
            if not fails:
                prev_info = None
            order = list(base_order)
            if fails and len(order) > 1:  # lượt trước thất bại ở cùng mục tiêu: đổi chỗ 2 loại kề nhau
                i = rng.randrange(len(order) - 1)
                order[i], order[i + 1] = order[i + 1], order[i]
                move = ("cu_swap", i)
        else:
            if state_target != target:  # mục tiêu mới: về trạng thái gốc
                state_target, cur, last, prev_info = target, base_state, None, None
            tried = tried_by.setdefault(target, set())
            if last is not None or cur in tried:
                fail_t = first_fail(cur.order, last[1], need_t(target)) if last is not None else None
                cands = move_candidates(cur, fail_t, areas, can_pair, tried, mrng, p.can_ang if use_alt else None)
                ch = None
                if policy is not None and cands:
                    try:
                        ctx = dict(target=target, lvl=lvl, n_ub=n_ub, state=cur, prev=prev_info, n_tried=len(tried),
                                   pairs=last_pairs,
                                   time_left_frac=max(0.0, deadline.left()) / t_total)
                        name = policy(cands, ctx)
                        ch = (name, cands[name][0], cands[name][1]) if name in cands else None
                    except Exception as e:  # mô hình lỗi: quay về moi
                        if log:
                            log(f"[{cfg.name}] chính sách {retry} lỗi ({type(e).__name__}: {e}), dùng moi")
                        policy = None
                if ch is None:
                    ch = choose_move(cands, "khampha" if retry == "khampha" else "moi", mrng)
                if trial_log is not None:  # tập nước khả dụng (để chấm chính sách khác trên dữ liệu khám phá)
                    cand_log = [[nm, list(prm) if isinstance(prm, tuple) else prm, list(ns.order),
                                 ns.ang[fail_t] if (ns.ang and fail_t is not None) else None]
                                for nm, (prm, ns) in sorted(cands.items())]
                if ch is None:  # hết trạng thái mới ở mục tiêu này: hội tụ
                    if target > lvl + 1:
                        hi = target - 1
                        target = (lvl + 1 + hi) // 2
                        continue
                    break
                move, cur = (ch[0], ch[1]), ch[2]
            tried.add(cur)
            n_tried = len(tried)
            order = list(cur.order)
            pg_run = [pair_groups[t] if cur.flags[t] else [] for t in range(len(qty))]
            if cur.ang:  # M6: loại có ang = 1 dùng hình (và cặp ghép) của tập góc thứ hai
                g_run = [p.alt_groups[t] if cur.ang[t] else groups[t] for t in range(len(qty))]
                pg_run = [(p.alt_pair_groups[t] if pairs_on and (cur.flags[t] or not can_pair[t]) else [])
                          if cur.ang[t] else pg_run[t] for t in range(len(qty))]
        pre = None
        if trial_log is not None:
            pre = dict(attempt=attempt + 1, target=target, lvl=lvl, n_ub=n_ub, order=order,
                       pairs=[int(bool(g)) for g in pg_run], ang=list(cur.ang) if retry != "cu" else [],
                       prev=prev_info, move=move[0], move_param=move[1], cands=cand_log,
                       n_tried=n_tried, time_left_frac=round(max(0.0, deadline.left()) / t_total, 4))
        t1 = time.monotonic()
        n_sets, placed = _blf_run(shapes, arr, g_run, pg_run, qty, order, target, lvl,
                                  L, W, cfg.step, blf_deadline)
        run_t += time.monotonic() - t1
        run_k += 1
        attempt += 1
        if log:
            log(f"[{cfg.name}] BLF lượt {attempt}: mục tiêu {target} -> {n_sets} bộ (cận trên {n_ub}), "
                f"còn {deadline.left():.1f}s")
        # lượt không xen kẽ dừng giữa chừng khi n ≤ lvl (các loại sau chưa xếp): chỉ nhận khi mọi loại đủ mảnh
        complete = all(len(placed[t]) >= n_sets * qty[t] for t in range(len(qty)))
        need_all = max(1, target * sum(qty))
        got = sum(min(len(placed[t]), target * qty[t]) for t in range(len(qty)))
        ft = first_fail(tuple(order), [len(x) for x in placed], need_t(target))
        last = (n_sets, [len(x) for x in placed])
        last_pairs = [int(bool(g)) for g in pg_run]
        prev_info = dict(n_sets=n_sets, placed_frac=round(got / need_all, 4), fail_type=ft,
                         fail_pos=None if ft is None else order.index(ft),
                         fail_placed=None if ft is None else len(placed[ft]), fail_need=None if ft is None else target * qty[ft],
                         target=target)
        if trial_log is not None:
            pre.update(success=n_sets >= target, n_sets=n_sets, placed_frac=round(got / need_all, 4),
                       secs=round(time.monotonic() - t1, 4))
            trial_log(pre)
        if n_sets > best_n and complete:
            if n_sets > lvl:
                fails = 0
            best_n = n_sets
            best_pieces = [(t, s, x, y) for t in range(len(types)) for s, x, y in placed[t][: n_sets * qty[t]]]
        lvl = max(best_n, floor)
        if n_sets < target:
            if target > lvl + 1:
                hi = target - 1  # tìm nhị phân: mục tiêu này quá cao
            else:
                fails += 1  # đã sát best_n + 1: thử lại với thứ tự xáo nhẹ
        hi = max(hi, lvl + 1)
        nxt = queue.pop(0) if queue else 0
        target = nxt if lvl < nxt <= hi else (lvl + 1 + hi) // 2
    return BlfResult(cfg.name, best_n, best_pieces, pair_groups, base_order, time.monotonic() - t_start,
                     strip_length(shapes, best_pieces), n_il, t_il, nh, run_t / run_k if run_k else 0.0,
                     p.angles)


def _better(a: BlfResult, b: BlfResult | None) -> bool:
    """a tốt hơn b: nhiều bộ hơn, bằng bộ thì dải ngắn hơn."""
    return b is None or a.n > b.n or (a.n == b.n and a.strip < b.strip - 1e-6)


def solve_layout(L: float, W: float, types: list[PieceType], deadline: Deadline,
                 gap: float = 1.001, tol: float = 0.2, step: float = 8.0, seed: int = 0,
                 use_pairs: bool = True, use_gls: bool = True, blf_share: float = 0.6,
                 tile_share: float = 0.0, interleave: bool = True, log=None,
                 predict=None, portfolio: tuple[BlfConfig, ...] | None = None,
                 gls_share: float = PORTFOLIO_GLS_SHARE, proven_ub: int | None = None,
                 stats: dict | None = None, retry: str = "cu",
                 trial_log=None, m6: bool = True,
                 policy=None) -> tuple[int, list[tuple[int, float, float, float]]]:
    """Tìm cách xếp nhiều bộ nhất trong thời gian cho phép: BLF (+ cặp ghép 180°) rồi GLS.

    predict: hàm tùy chọn (n_il, t_il) -> n̂ (số bộ dự đoán, có thể None). Nếu có và hợp lệ,
    pha 1 nhắm quanh n̂ thay cho 0,8 × cận trên. Mọi lỗi của predict → hành vi cũ.
    portfolio: None = một cấu hình (step, use_pairs, interleave như tham số); danh sách BlfConfig = chạy lần
    lượt từng cấu hình khi còn đủ giờ (luôn chừa gls_share thời gian cho GLS), giữ bố cục tốt nhất.
    proven_ub: cận trên ĐÃ CHỨNG MINH (src/bounds.py); đạt tới đó thì dừng mọi pha ngay.
    stats: dict tùy chọn, nhận thông tin chạy (kết quả từng cấu hình, cấu hình thắng, lý do dừng).
    m6: với retry khác "cu", dựng thêm tập góc thứ hai để thử lại bằng nước M6 (src/retry.py).
    policy: hàm chọn nước đi cho retry "ai"/"tanso" (xem blf_phase).
    Trả về (n, [(type_idx, theta, tx, ty)]) với tx, ty là phép dời áp lên đỉnh gốc đã xoay.
    """
    stats = {} if stats is None else stats
    if proven_ub is not None and proven_ub <= 0:
        stats["proven_optimal"] = True  # đã chứng minh không xếp được bộ nào
        return 0, []
    single = portfolio is None
    if single:
        portfolio = (BlfConfig("goc", step=step, pairs="auto" if use_pairs else "off",
                               interleave=interleave, seed=seed),)
    p = prepare(L, W, types, gap, tol, use_pairs, angles=portfolio[0].angles)
    preps = {p.angles: p}  # bộ hình theo tập góc, dựng lười khi cấu hình cần
    if log and p.angles != "goc":
        log(f"[{portfolio[0].name}] dựng hình góc {p.angles}: {len(p.shapes)} hình, {p.build_s:.2f}s")
    shapes, arr, groups, qty, n_ub = p.shapes, p.arr, p.groups, p.qty, p.n_ub
    stop_at = n_ub if proven_ub is None else min(n_ub, proven_ub)
    rng = random.Random(seed)
    t0_left = deadline.left()
    reserve = 0.0 if single or not use_gls else t0_left * gls_share
    runs: list[BlfResult] = []
    best: BlfResult | None = None
    nh = None
    base_cost = None  # giây cho một lượt BLF tìm mục tiêu của cấu hình đầu (ước lượng giá cấu hình sau)
    seen = set()  # (bước, cặp ghép, thứ tự, seed) đã chạy: cấu hình trùng thì bỏ (BLF tất định)
    for k, cfg in enumerate(portfolio):
        if best is not None and best.n >= stop_at:
            break
        budget = deadline.left() - reserve
        if k == 0:
            # cấu hình đầu giữ đúng hạn cũ (blf_share thời gian còn lại) để --portfolio off/on giống nhau ở lượt đầu
            blf_deadline = Deadline(deadline.left() * blf_share) if use_gls else deadline
        else:
            if best is None or best.n == 0:
                break  # cấu hình đầu không xếp nổi bộ nào: các cấu hình phụ (nhắm best+1) cũng vô ích
            same = cfg.angles == best.angles
            pg = ([[] for _ in qty] if cfg.pairs == "off" else
                  (best.pair_groups if same else None) if cfg.pairs == "auto" and not cfg.interleave else
                  (p.pair_groups if same else None))
            key = (cfg.angles, cfg.step, None if pg is None else tuple(map(tuple, pg)),
                   tuple(type_order(types, shapes, groups, cfg.order)), cfg.seed)
            if key in seen:
                if log:
                    log(f"[{cfg.name}] bỏ qua: trùng cấu hình đã chạy")
                continue
            need = 1.2 * 2 * base_cost * cfg.cost  # ~2 lượt BLF ở best+1
            if cfg.interleave:
                need += 1.2 * runs[0].t_il * cfg.cost
            if cfg.angles not in preps:
                need += 1.2 * p.build_s * cfg.cost  # dựng bộ hình mới
            if budget < need:
                if log:
                    log(f"[{cfg.name}] bỏ qua: còn {budget:.1f}s cho BLF, ước cần {need:.1f}s")
                continue
            if cfg.angles not in preps:
                q = prepare(L, W, types, gap, tol, use_pairs, angles=cfg.angles)
                preps[cfg.angles] = q
                if log:
                    log(f"[{cfg.name}] dựng hình góc {cfg.angles}: {len(q.shapes)} hình, {q.build_s:.2f}s")
            blf_deadline = Deadline(deadline.left() - reserve)
        pc = preps[cfg.angles]
        if m6 and retry != "cu" and pc.alt_groups is None and pc.alt_angles == "":
            pc = with_alt_angles(pc, L, W, types, gap, tol, use_pairs, t0_left, log)
            pc.alt_angles = pc.alt_angles or "-"  # đã thử dựng (kể cả khi tắt M6): không dựng lại
            preps[cfg.angles] = pc
            stats["m6_build_s"] = round(pc.alt_build_s, 3)
            if k == 0:
                p, shapes, arr = pc, pc.shapes, pc.arr
        if best is None:
            hint = None
        elif best.angles == cfg.angles:
            hint = best.pair_groups
        else:  # bố cục tốt nhất dùng bộ hình khác: chỉ mượn quyết định có/không ghép cặp
            hint = pc.pair_groups if any(best.pair_groups) else [[] for _ in qty]
        r = blf_phase(pc, L, W, types, cfg, deadline, blf_deadline, use_gls=use_gls, log=log,
                      predict=predict, nh=nh, stop_at=stop_at, rng=rng if k == 0 else None,
                      floor=best.n if best is not None else 0, pair_hint=hint,
                      retry=retry, trial_log=(None if trial_log is None else
                                              lambda d, _n=cfg.name: trial_log({"cfg": _n, **d})),
                      policy=policy)
        nh = r.nh
        if k == 0:
            base_cost = max(r.run_s or r.seconds, 0.05) / cfg.cost
            seen.add((cfg.angles, cfg.step, tuple(map(tuple, r.pair_groups)), tuple(r.order), cfg.seed))
        else:
            seen.add(key)
        runs.append(r)
        if log:
            log(f"[{cfg.name}] xong: {r.n} bộ, dải {r.strip:.1f} mm, {r.seconds:.1f}s, còn {deadline.left():.1f}s")
        if _better(r, best):
            best = r
    stats["runs"] = [(r.name, r.n, round(r.strip, 1), round(r.seconds, 2)) for r in runs]
    stats["winner"] = best.name if best else None
    stats["build_s"] = {a: round(q.build_s, 3) for a, q in preps.items()}
    if best is not None:  # các pha sau dùng bộ hình của bố cục thắng
        p = preps[best.angles]
        shapes, arr, groups = p.shapes, p.arr, p.groups
    if log and len(portfolio) > 1 and best is not None:
        log(f"portfolio: thắng {best.name} ({best.n} bộ, dải {best.strip:.1f} mm); "
            + ", ".join(f"{r.name}={r.n}" for r in runs))
    best_n, best_pieces = (best.n, best.pieces) if best else (0, [])
    pair_groups = best.pair_groups if best else p.pair_groups
    order = best.order if best else p.base_order
    stats["n_blf"] = best_n

    # pha 1b: lặp khối; nếu được nhiều bộ hơn BLF thì pha 2 đi tiếp từ cách xếp này
    if tile_share > 0 and best_n < stop_at and not deadline.expired():
        set_area = sum(q * (math.pi * t.radius ** 2 if t.pts is None else t.area) for q, t in zip(qty, types))
        tn, tp = _tile_phase(shapes, arr, groups, pair_groups, qty, order, set_area, n_ub, L, W, step,
                             gap, Deadline(deadline.left() * tile_share), rng, log)
        if tn > best_n:
            best_n, best_pieces = tn, tp

    # pha 2: GLS + co dải để nhét thêm từng bộ một
    if use_gls and best_n < stop_at and not deadline.expired():
        best_n, best_pieces = _strip_phase(shapes, arr, groups, pair_groups, qty, order,
                                           best_n, best_pieces, stop_at, L, W, step, deadline, rng, log)
    stats["proven_optimal"] = proven_ub is not None and best_n >= proven_ub
    if log and stats["proven_optimal"]:
        log(f"đạt cận trên đã chứng minh ({proven_ub} bộ): dừng sớm, còn {deadline.left():.1f}s")
    layout = [(t, shapes[s].theta, x - shapes[s].ox, y - shapes[s].oy) for t, s, x, y in best_pieces]
    return best_n, layout



def warmup() -> float:
    """Biên dịch trước mọi hàm Numba (BLF + GLS) trên một bài rất nhỏ; trả về số giây đã tốn.

    Gọi ngay khi khởi động để thời gian biên dịch (khi chưa có cache) nằm ở đầu, đã tính
    vào ngân sách, thay vì rơi vào giữa pha GLS sát hạn chót.
    """
    import time
    t0 = time.monotonic()
    L, W = 100.0, 60.0
    types = [PieceType("w", 1, pts=[(0.0, 0.0), (30.0, 0.0), (30.0, 10.0), (10.0, 10.0), (10.0, 25.0), (0.0, 25.0)])]
    per_type = build_shapes(types, 1.001, 0.2, L, W)
    shapes = [sh for g in per_type for sh in g]
    for k, sh in enumerate(shapes):
        sh.members = [(k, 0.0, 0.0)]
    groups = [list(range(len(shapes)))]
    add_pairs(types, shapes, groups, L, W, min_gain=-1.0, min_area_ratio=0.0)  # best_pair (_line_intervals)
    arr = Arrays(shapes)
    packer = Packer(shapes, arr, L, W, 8.0, 8)
    for _ in range(3):
        packer.place(groups[0])  # _bl_scan, _line_intervals, _lowest_free, _compact, _slide_stop, _mink_line
    G_t, G_s, G_x, G_y = _arrays([(0, groups[0][0], 0.0, 0.0), (0, groups[0][0], 5.0, 3.0)])
    resolve(arr.tup(), np.array([0], dtype=np.int64), np.array([len(groups[0])], dtype=np.int64),
            G_t, G_s, G_x, G_y, L, W, Deadline(2.0), random.Random(0), chunk=1, patience=1)
    return time.monotonic() - t0
