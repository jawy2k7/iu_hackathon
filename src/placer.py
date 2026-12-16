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
import time
from dataclasses import dataclass, field, replace

import numpy as np
from numba import objmode
from src.jit import njit

from src import geometry as G
from src.gls import OV_TOL, init_overlap, pair_overlap, resolve
from src.nfp import TWO_PI, _mink_line
from src.timer import Deadline
from src.retry import State, choose_move, first_fail, move_candidates, pair_groups_of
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
             Q_s, Q_x, Q_y, nq, buf_lo, buf_hi, t_end, x_limit):
    """Tìm điểm trái-dưới: X nhỏ nhất (theo lưới bước step, từ x_start, không vượt x_limit) có Y trống.

    Trả về (x, y); x = -1 nếu hết chỗ tới mép phải, x = -2 nếu quá t_end,
    x = -3 (kèm y = x kế tiếp chưa quét) nếu vượt x_limit (cắt sớm góc).
    """
    xmax = L - S_w[s]
    ymax = W - S_h[s]
    if xmax < 0.0 or ymax < 0.0:
        return -1.0, -1.0
    x = x_start
    last = False
    it = 0
    while True:
        it += 1
        if (it & 15) == 0:
            with objmode(now="float64"):
                now = time.monotonic()
            if now > t_end:
                return -2.0, -2.0
        if x >= xmax:
            if xmax > x_limit:
                return -3.0, x
            x = xmax
            last = True
        elif x > x_limit:
            return -3.0, x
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
KICK_MAX = 3  # GLS chống lặp (ý 5): hích liên tiếp bấy nhiêu lần mà dải không ngắn đi thì bỏ lượt co
BLF_TIEP_MIN_S = 2.0  # còn ít hơn bấy nhiêu giây thì không chạy tiếp BLF sau pha GLS
GLS_GAN_DU = 0.02  # phương án (a): chỉ chạy GLS khi bộ thêm vào làm dải dài hơn L không quá 2 %
GLS_SUA_K = 3  # GLS bản sửa: đo phần dư của bấy nhiêu bản sửa tốt nhất (placed_frac cao nhất), chọn bản dư ít nhất
# Mô hình xác suất GLS co được một bản sửa (phương án A, --gls-sua-co ai): hồi quy logistic học trên 746 lượt GLS có
# dư > 0 của kernel Kaggle iu-mbr8-sua-thamdo (13/12/2026). AUC kiểm định chéo 5 phần 0,930 (chỉ mm dư: 0,885).
# Hiệu chỉnh out-of-fold: p < 0,05 được thật 1 %, 0,05–0,2: 13 %, 0,2–0,5: 36 %, > 0,5: 72 %. Suy luận Python thuần.
GLS_P_HE_SO = (21.89253, -6.63051, -3.1226, 2.89085)  # chặn; √(mm dư / 100); ln(số mảnh); mảnh thiếu / số mảnh
GLS_P_MIN = 0.02  # --gls-sua-co ai: bản sửa có xác suất dưới mức này thì không co
# Bước 3 (--gls-chuyen ai): AI chọn lúc chuyển BLF -> GLS theo từng đề. Mô hình q_blf = xác suất lượt BLF kế tiếp ở
# mục tiêu best+1 thành công: hồi quy logistic học trên 21 954 lượt BLF ở best+1 của 5 kernel Kaggle (iu-mbr8-sua-thamdo,
# iu-a-hg25, iu-a-45-nhieu, iu-a-45-ai, iu-a-25-ai; 13/12/2026), AUC kiểm định chéo theo đề 0,929, hiệu chỉnh tốt.
# Luật: trong khoảng còn CHUYEN_SOM_S .. gls_gan giây, sau mỗi lượt hỏng ở best+1, chuyển sang GLS nếu tốc độ BLF kỳ
# vọng tới mốc chuyển muộn nhất (bộ/giây, theo q_blf) < CHUYEN_RHO và bản sửa tốt nhất đặt được > CHUYEN_THETA số mảnh.
# rho, theta chọn bằng kiểm định chéo trên kết quả thật của iu-a-45-ai (chuyển ở 50 s) và iu-a-hg25 (70 s): +0,015 bộ/đề.
CHUYEN_Q_HE_SO = (-15.01956, 12.63333, -1.7014, -0.06105, 0.58139)  # chặn; tỉ lệ giờ còn; fbest; số lượt hỏng; n_ub-lvl
CHUYEN_RHO = 5e-4
CHUYEN_THETA = 0.45
CHUYEN_SOM_S = 45.0  # sớm nhất: còn bấy nhiêu giây (dữ liệu đối chứng chỉ có ở mốc 45 s và 25 s)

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


ANGLE_SETS = ("goc", "mbr", "a8", "goc+mbr", "a12", "lon+mbr", "mbr5")  # xem angle_set()
BIG_TYPE_RATIO = 0.25  # "lon+mbr": chỉ thêm góc lẻ cho loại có diện tích >= 25% loại lớn nhất
MBR_TILT_MAX_DEG = 5.0  # "mbr5": chỉ xoay theo MBR khi mảnh lệch trục < 5° (team chốt 11/12/2026)
# Ràng buộc thực tiễn doanh nghiệp (team chốt 12/12/2026): chỉ xoay theo MBR khi mảnh lệch trục ≤ 8°
MBR_TILT_THUC_TE_DEG = 8.0


def cap_mbr(angles: str, cap: float = MBR_TILT_THUC_TE_DEG) -> str:
    """Gắn ngưỡng lệch trục cho tập góc có MBR: "mbr" -> "mbr@8" (xem angle_set); tập khác giữ nguyên.

    >>> [cap_mbr(a) for a in ("mbr", "goc+mbr", "lon+mbr", "goc", "a8", "mbr5", "mbr@8")]
    ['mbr@8', 'goc+mbr@8', 'lon+mbr@8', 'goc', 'a8', 'mbr5', 'mbr@8']
    """
    if "mbr" not in angles or "@" in angles or angles == "mbr5":
        return angles
    return f"{angles}@{cap:g}"


def tilt_deg(pts: list[G.Point]) -> float:
    """Độ lệch (độ) của hình chữ nhật bao nhỏ nhất so với trục gần nhất, trong [0, 45].

    >>> round(tilt_deg([(0, 0), (10, 0), (10, 5), (0, 5)]), 6)
    0.0
    >>> round(tilt_deg(G.rotate([(0, 0), (10, 0), (10, 5), (0, 5)], math.radians(7))), 6)
    7.0
    """
    d = math.degrees(G.mbr_angle(pts)) % 90.0
    return min(d, 90.0 - d)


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
    "mbr5": như mbr nếu mảnh lệch trục < MBR_TILT_MAX_DEG (5°), ngược lại như goc.
    "<tập có mbr>@<độ>" (vd "mbr@8", cap_mbr): như tập đó nếu mảnh lệch trục ≤ <độ>, ngược lại như goc.
    Không góc nào lọt thì lùi về candidate_angles (có dò góc xiên).
    >>> [round(math.degrees(a)) for a in angle_set([(0, 0), (10, 0), (10, 5), (0, 5)], 100, 100, "a8")]
    [0, 45, 90, 135, 180, 225, 270, 315]
    >>> r7 = G.rotate([(0, 0), (10, 0), (10, 5), (0, 5)], math.radians(7))
    >>> [round(math.degrees(a)) for a in angle_set(r7, 100, 100, "mbr5")]
    [0, 90, 180, 270]
    >>> [round(math.degrees(a)) % 90 for a in angle_set(G.rotate(r7, math.radians(-4)), 100, 100, "mbr5")]
    [87, 87, 87, 87]
    >>> [round(math.degrees(a)) % 90 for a in angle_set(r7, 100, 100, "mbr@8")]
    [83, 83, 83, 83]
    >>> r10 = G.rotate([(0, 0), (10, 0), (10, 5), (0, 5)], math.radians(10))
    >>> [round(math.degrees(a)) % 90 for a in angle_set(r10, 100, 100, "mbr@8")]
    [82, 82, 82, 82]
    >>> r20 = G.rotate([(0, 0), (10, 0), (10, 5), (0, 5)], math.radians(20))
    >>> [round(math.degrees(a)) for a in angle_set(r20, 100, 100, "mbr@8")]
    [0, 90, 180, 270]
    """
    clamp_rad: float | None = None
    if "@" in mode:  # ngưỡng lệch trục: ≤ cap dùng MBR; (cap, 2*cap] kẹp về đúng cap; > 2*cap giữ goc
        mode, cap_s = mode.split("@")
        cap = float(cap_s)
        td = tilt_deg(pts)
        if td > 2.0 * cap:
            mode = "goc"
        elif td > cap:
            clamp_rad = math.radians(cap - 0.01)
    if mode == "mbr5":
        mode = "mbr" if tilt_deg(pts) < MBR_TILT_MAX_DEG else "goc"
    if mode == "goc" or (mode == "lon+mbr" and not big):
        return candidate_angles(pts, L, W)
    q = math.pi / 2
    base = [k * q for k in range(4)]
    m = G.mbr_angle(pts)
    if clamp_rad is not None:
        d = math.degrees(m) % 90.0
        m = clamp_rad if d <= 45.0 else (q - clamp_rad)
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

    def __init__(self, shapes: list[Shape], arrays: Arrays, L: float, W: float, step: float, cap: int,
                 t_end: float = math.inf) -> None:
        self.shapes = shapes
        self.t_end = t_end  # time.monotonic() phải dừng quét (Deadline.end); quá hạn thì place trả None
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

    def _scan(self, s: int, x_limit: float = math.inf) -> tuple[float, float]:
        a = self.A
        return _bl_scan(s, self.ptr[s], self.step, self.L, self.W,
                        a.S_p0, a.S_np, a.S_w, a.S_h, a.S_ix0, a.S_ix1, a.S_iy0, a.S_iy1,
                        a.P_v0, a.P_nv, a.P_bot, a.P_top, a.P_x0, a.P_x1, a.P_y0, a.P_y1,
                        a.V_x, a.V_y, a.V_a, a.V_an,
                        self.Q_s, self.Q_x, self.Q_y, self.nq, self.buf_lo, self.buf_hi, self.t_end, x_limit)

    def _compact(self, s: int, x: float, y: float) -> tuple[float, float]:
        a = self.A
        return _compact(s, x, y, a.S_p0, a.S_np, a.S_ix0, a.S_ix1, a.S_iy0, a.S_iy1,
                        a.P_v0, a.P_nv, a.P_bot, a.P_top, a.P_x0, a.P_x1, a.P_y0, a.P_y1,
                        a.V_x, a.V_y, a.V_a, a.V_an,
                        self.Q_s, self.Q_x, self.Q_y, self.nq, self.buf_lo, self.buf_hi)

    def place(self, shape_ids: list[int]) -> int | None:
        """Đặt một mảnh, chọn góc có mép phải nhỏ nhất. Có cắt sớm quét góc khi không thể thắng best hiện có."""
        best = None
        for s in shape_ids:
            if self.ptr[s] < 0:
                continue
            x_limit = math.inf if best is None else best[0][0] - self.shapes[s].w + 1e-6
            x, y = self._scan(s, x_limit)
            if x == -2.0:  # hết giờ giữa lúc quét: không đặt gì, vòng gọi sẽ thấy deadline hết
                return None
            if x == -3.0:  # cắt sớm: mọi điểm lưới < y đã thử và hỏng; giữ tiến độ quét an toàn
                if y > self.ptr[s]:
                    self.ptr[s] = y
                continue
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
              L: float, W: float, samples: int = 120, area_b: float | None = None) -> tuple[float, float, float] | None:
    """Tìm chỗ đặt hình sb sát hình sa (đặt ở gốc) sao cho hình chữ nhật bao chung ít thừa nhất.

    Thử các đường ngang/dọc cắt qua hai hình; trên mỗi đường, mọi điểm chạm (mép khoảng cấm)
    còn trống đều là ứng viên. Trả về (hiệu suất = diện tích 2 mảnh / diện tích bao, dx, dy).
    area_b: diện tích mảnh sb nếu khác loại với sa (cặp khác loại); None = cùng loại (= area).
    Tính theo mảng numpy cho từng đường; kết quả giống hệt bản lặp từng điểm (chọn điểm đầu tiên
    đạt hiệu suất lớn nhất).
    """
    A, B = shapes[sa], shapes[sb]
    both = area + (area if area_b is None else area_b)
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
            v = np.concatenate([lo, hi])
            # điểm nằm trong một khoảng cấm khác thì bỏ
            free = ~((lo[None, :] < v[:, None]) & (v[:, None] < hi[None, :])).any(axis=1)
            v = v[free]
            if axis == 1:
                x, y = v, np.full(v.shape, c)
            else:
                x, y = np.full(v.shape, c), v
            bw = np.maximum(A.w, x + B.w) - np.minimum(0.0, x)
            bh = np.maximum(A.h, y + B.h) - np.minimum(0.0, y)
            ok = (bw <= L) & (bh <= W)
            if not ok.any():
                continue
            eff = np.where(ok, both / (bw * bh), -np.inf)
            i = int(np.argmax(eff))
            if best is None or eff[i] > best[0]:
                best = (float(eff[i]), float(x[i]), float(y[i]))
    return best


CROSS_CONCAVE_MAX = 0.9  # cặp khác loại: ít nhất một mảnh lõm rõ (diện tích / bao lồi < 0,9)
CROSS_BUDGET_S = 3.0  # tối đa số giây tìm cặp khác loại cho mỗi bộ hình (mỗi tập góc)
CROSS_BUDGET_FRAC = 0.03  # ... và không quá 3% thời gian còn lại


def convexity(t: PieceType) -> float:
    """Diện tích mảnh / diện tích bao lồi (1 = lồi; càng nhỏ càng lõm). Hình tròn = 1.

    >>> convexity(PieceType("L", 1, pts=[(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)]))
    0.8571428571428571
    """
    if t.pts is None:
        return 1.0
    hull = abs(G.polygon_area(G.convex_hull(t.pts)))
    return t.area / hull if hull > 0 else 1.0


def _pair_shape(shapes: list[Shape], sa: int, sb: int, dx: float, dy: float) -> Shape:
    """Hình gộp của sa (ở gốc) và sb (lệch dx, dy); members giữ chỉ số hình đơn của từng mảnh."""
    mx, my = min(0.0, dx), min(0.0, dy)
    A, B = shapes[sa], shapes[sb]
    parts = ([[(x - mx, y - my) for x, y in p] for p in A.parts]
             + [[(x + dx - mx, y + dy - my) for x, y in p] for p in B.parts])
    w = max(A.w, dx + B.w) - mx
    h = max(A.h, dy + B.h) - my
    return Shape(A.type_idx, A.theta, 0.0, 0.0, w, h, parts, [(sa, -mx, -my), (sb, dx - mx, dy - my)])


def _cross_candidates(types: list[PieceType], shapes: list[Shape], groups: list[list[int]], arr: Arrays,
                      L: float, W: float, min_gain: float, min_area_ratio: float, budget: float) -> list[tuple]:
    """Ứng viên cặp khác loại (ý 3): mảnh A lồi hơn đặt ở gốc, mảnh B lõm hơn ghép sát sao cho hình
    chữ nhật bao chung ít thừa nhất.

    Xét các cặp loại đều lớn (>= min_area_ratio × loại lớn nhất) và có ít nhất một loại lõm rõ, loại lõm
    nhất trước; dừng khi hết budget giây. Với mỗi cặp: A ở 2 góc đầu (θ, θ + 90°: hai góc còn lại cho cùng
    hình xoay 180°), B ở mọi góc; giữ góc lệch tương đối tốt nhất, với cả 2 hướng của A.
    Mức lợi = (a_A + a_B) / S_chung − (a_A + a_B) / (S_A + S_B). Trả về [(mức lợi, (A, B), [(sa, sb, dx, dy)])].
    """
    import time
    t_end = time.monotonic() + budget
    max_area = max(t.area for t in types)
    big = [t for t in range(len(types)) if types[t].pts is not None and groups[t]
           and types[t].area >= min_area_ratio * max_area]
    conv = {t: convexity(types[t]) for t in big}
    pairs = [(a, b) for i, a in enumerate(big) for b in big[i + 1:] if min(conv[a], conv[b]) < CROSS_CONCAVE_MAX]
    pairs.sort(key=lambda ab: min(conv[ab[0]], conv[ab[1]]))
    out = []
    for a, b in pairs:
        if time.monotonic() > t_end:
            break
        ta, tb = (a, b) if conv[a] >= conv[b] else (b, a)
        A0, B0 = shapes[groups[ta][0]], shapes[groups[tb][0]]
        sep_eff = (types[ta].area + types[tb].area) / (A0.w * A0.h + B0.w * B0.h)
        samples = max(12, min(120, 20000 // (len(A0.parts) * len(B0.parts))))
        by_rel: dict[float, list[tuple]] = {}
        for sa in groups[ta][:2]:
            for sb in groups[tb]:
                res = best_pair(shapes, arr, sa, sb, types[ta].area, L, W, samples=samples, area_b=types[tb].area)
                if res is not None:
                    rel = round(math.degrees((shapes[sb].theta - shapes[sa].theta) % (2 * math.pi)), 3) % 360.0
                    by_rel.setdefault(rel, []).append((res[0], sa, sb, res[1], res[2]))
        if not by_rel:
            continue
        top = max(by_rel.values(), key=lambda lst: max(e for e, *_ in lst))
        kept = [(e - sep_eff, sa, sb, dx, dy) for e, sa, sb, dx, dy in top if e >= sep_eff + min_gain]
        if kept:
            out.append((max(g for g, *_ in kept), (ta, tb), [(sa, sb, dx, dy) for _, sa, sb, dx, dy in kept]))
    return out


def add_pairs(types: list[PieceType], shapes: list[Shape], groups: list[list[int]],
              L: float, W: float, min_gain: float = 0.03, min_area_ratio: float = 0.25,
              general: bool = False, cross_budget: float = 0.0, units_out: dict | None = None) -> list[list[int]]:
    """Thêm hình "cặp ghép 180°" cho các loại mảnh lớn nếu cặp lấp đầy hình bao tốt hơn mảnh đơn.

    general=False: chỉ cặp (0°, 180°), (90°, 270°) như cũ; True: mọi cặp (θ, θ + 180°) trong nhóm.
    cross_budget > 0: thêm ứng viên cặp khác loại (lồi + lõm, _cross_candidates, tối đa cross_budget giây),
    rồi chọn theo mức lợi giảm dần, mỗi loại tham gia tối đa một cặp. cross_budget = 0: như cũ.

    Trả về danh sách chỉ số hình cặp cho từng loại (rỗng nếu không ghép). Cặp khác loại (A, B) nằm trong
    danh sách của cả A và B.
    units_out (dict): nhận "units" = mọi đơn vị ghép đã dựng hình [(mức lợi, các loại, chỉ số hình)] và
    "pairing" = chỉ số các đơn vị được chọn mặc định. Khi có cặp khác loại, dựng hình cho CẢ các ứng viên
    không được chọn, để nước thử lại M6 (src/retry.py) đổi kiểu ghép được.
    """
    arr = Arrays(shapes)
    max_area = max(t.area for t in types)
    pair_groups: list[list[int]] = [[] for _ in types]
    cands: list[tuple] = []  # (mức lợi, các loại, [(sa, sb, dx, dy)])
    for ti, t in enumerate(types):
        if t.pts is None or t.area < min_area_ratio * max_area:
            continue
        if general:
            # mọi cặp hình (θ, θ + 180°) với θ < 180° (tập góc mới)
            tc = [(sa, sb) for sa in groups[ti] for sb in groups[ti]
                  if shapes[sa].theta < math.pi - 1e-9
                  and abs((shapes[sb].theta - shapes[sa].theta) % (2 * math.pi) - math.pi) < 1e-7]
        else:
            by_theta = {round(shapes[s].theta / (math.pi / 2)) % 4: s for s in groups[ti]
                        if abs(shapes[s].theta / (math.pi / 2) - round(shapes[s].theta / (math.pi / 2))) < 1e-9}
            # cặp (0°, 180°) và (90°, 270°)
            tc = [(by_theta[q], by_theta[q + 2]) for q in (0, 1) if q in by_theta and q + 2 in by_theta]
        kept = []
        for sa, sb in tc:
            single_eff = t.area / (shapes[sa].w * shapes[sa].h)
            n_pp = len(shapes[sa].parts) * len(shapes[sb].parts)
            res = best_pair(shapes, arr, sa, sb, t.area, L, W, samples=max(12, min(120, 20000 // n_pp)))
            if res is None or res[0] < single_eff + min_gain:
                continue
            kept.append((res[0] - single_eff, (sa, sb, res[1], res[2])))
        if kept:
            cands.append((max(g for g, _ in kept), (ti,), [spec for _, spec in kept]))
    if cross_budget > 0:
        cands += _cross_candidates(types, shapes, groups, arr, L, W, min_gain, min_area_ratio, cross_budget)
        used: set[int] = set()
        chosen = []
        for c in sorted(range(len(cands)), key=lambda c: -cands[c][0]):  # mức lợi giảm dần
            if used.isdisjoint(cands[c][1]):
                used.update(cands[c][1])
                chosen.append(c)
        chosen.sort()  # dựng theo thứ tự sinh: cặp 180° theo loại, rồi cặp khác loại
    else:
        chosen = list(range(len(cands)))
    unit_shapes: dict[int, list[int]] = {}
    for c in (range(len(cands)) if cross_budget > 0 else chosen):
        ids = []
        for sa, sb, dx, dy in cands[c][2]:
            shapes.append(_pair_shape(shapes, sa, sb, dx, dy))
            ids.append(len(shapes) - 1)
        unit_shapes[c] = ids
    for c in chosen:
        for ty in cands[c][1]:
            pair_groups[ty].extend(unit_shapes[c])
    if units_out is not None:
        built = sorted(unit_shapes)
        units_out["units"] = [(cands[c][0], cands[c][1], unit_shapes[c]) for c in built]
        units_out["pairing"] = tuple(built.index(c) for c in chosen)
    return pair_groups


def _blf_run(shapes: list[Shape], arr: Arrays, groups: list[list[int]], pair_groups: list[list[int]],
             qty: list[int], order: list[int], target: int, best_n: int, L: float, W: float,
             step: float, deadline: Deadline, preload: list[tuple[int, int, float, float]] = (),
             interleave: bool = False) -> tuple[int, list[list[tuple[int, float, float]]]]:
    """Một lượt BLF với mục tiêu target bộ (không tính các mảnh nạp sẵn).

    interleave=False: xếp hết từng loại mảnh (lớn trước) cho cả target bộ; nhắm quá cao thì
    loại đầu chiếm hết chỗ và có thể ra 0 bộ. interleave=True: xếp trọn từng bộ một (trong bộ
    vẫn lớn trước); hết chỗ thì dừng và giữ các bộ đã đủ.
    Cặp khác loại (A, B) đặt khi gặp loại đứng trước trong order, chỉ khi cả A và B còn thiếu mảnh.
    Trả về (số bộ đủ, mảnh đơn mới đặt theo loại).
    """
    packer = Packer(shapes, arr, L, W, step, len(preload) + target * sum(qty) + 1, t_end=deadline.end)
    packer.preload(list(preload))
    placed: list[list[tuple[int, float, float]]] = [[] for _ in qty]
    unit_cnt: dict[int, list[tuple[int, int]]] = {}

    def counts(s: int) -> list[tuple[int, int]]:
        # số mảnh mỗi loại trong hình s: đơn [(t, 1)], cặp 180° [(t, 2)], cặp khác loại [(A, 1), (B, 1)]
        if s not in unit_cnt:
            d: dict[int, int] = {}
            for m, _, _ in shapes[s].members:
                d[shapes[m].type_idx] = d.get(shapes[m].type_idx, 0) + 1
            unit_cnt[s] = list(d.items())
        return unit_cnt[s]

    def fill(t: int, mult: int) -> None:
        # đặt theo cặp ghép trước (nếu có), hết chỗ cho cặp thì đặt mảnh đơn; mult = số bộ cần đủ
        for group in ([pair_groups[t]] if pair_groups[t] else []) + [groups[t]]:
            cnt = counts(group[0])
            while all(mult * qty[u] - len(placed[u]) >= k for u, k in cnt) and not deadline.expired():
                s = packer.place(group)
                if s is None:
                    break
                k = packer.nq - 1
                x, y = float(packer.Q_x[k]), float(packer.Q_y[k])
                for m, dx, dy in shapes[s].members:
                    placed[shapes[m].type_idx].append((m, x + dx, y + dy))

    if interleave:
        for r in range(1, target + 1):
            for t in order:
                fill(t, r)
                if len(placed[t]) < r * qty[t]:
                    return r - 1, placed
        return target, placed
    n_sets = target
    for t in order:
        fill(t, n_sets)
        n_sets = min(n_sets, len(placed[t]) // qty[t])
        if n_sets <= best_n:  # lượt này không thể hơn kết quả đang có
            break
    return n_sets, placed


def _state_key(G_s: np.ndarray, G_x: np.ndarray, G_y: np.ndarray) -> int:
    """Mã của một bố cục (hình + vị trí làm tròn 1 mm) để nhận ra trạng thái đã thử."""
    return hash((G_s.tobytes(), np.round(G_x).tobytes(), np.round(G_y).tobytes()))


def _kick(shapes: list[Shape], arr: Arrays, groups: list[list[int]], G_t: np.ndarray, G_s: np.ndarray,
          G_x: np.ndarray, G_y: np.ndarray, W: float, step: float) -> tuple[np.ndarray, ...] | None:
    """Hích bố cục (GLS chống lặp): nhấc lần lượt mảnh đang lấn nhiều nhất ra cho tới khi phần còn lại
    hết lấn, rồi đặt lại các mảnh đã nhấc bằng BLF (to trước) vào chỗ trống, kể cả bên phải dải.

    Bố cục không lấn thì nhấc 2 mảnh có mép phải xa nhất. Trả về (G_s, G_x, G_y) mới, hợp lệ (không lấn)
    nhưng có thể dài hơn; None nếu không đặt lại được.
    """
    N = len(G_t)
    A = arr.tup()
    ov = np.zeros((N, N))
    init_overlap(N, G_s, G_x, G_y, ov, A)
    out: list[int] = []
    tot = ov.sum(axis=1)
    while ov.sum() / 2 > OV_TOL:  # cùng tiêu chí "hết lấn" với resolve (tổng các cặp)
        i = int(np.argmax(tot))
        out.append(i)
        tot -= ov[:, i]
        tot[i] = 0.0
        ov[i, :] = 0.0
        ov[:, i] = 0.0
    right = G_x + arr.S_w[G_s]
    if not out:
        out = [int(i) for i in np.argsort(-right)[:2]]
    gone = set(out)
    L_big = float(np.max(right)) + float(sum(arr.S_w[G_s[i]] + arr.S_h[G_s[i]] for i in out)) + 1.0
    packer = Packer(shapes, arr, L_big, W, step, N + 1)
    packer.preload([(int(G_t[i]), int(G_s[i]), float(G_x[i]), float(G_y[i])) for i in range(N) if i not in gone])
    ns, nx, ny = G_s.copy(), G_x.copy(), G_y.copy()
    for i in sorted(out, key=lambda i: -arr.S_w[G_s[i]] * arr.S_h[G_s[i]]):
        s = packer.place(groups[int(G_t[i])])
        if s is None:
            return None
        k = packer.nq - 1
        ns[i], nx[i], ny[i] = s, packer.Q_x[k], packer.Q_y[k]
    return ns, nx, ny


def _compress(arr: Arrays, groups: list[list[int]], G_t: np.ndarray, G_s: np.ndarray, G_x: np.ndarray,
              G_y: np.ndarray, goal: float, W: float, deadline: Deadline, rng: random.Random,
              anti_repeat: bool = False, shapes: list[Shape] | None = None, step: float = 8.0,
              log=None) -> float:
    """Co dải chứa các mảnh từ độ dài hiện tại về goal; sau mỗi lần co, GLS gỡ lấn.

    Mảnh lòi ra ngoài dải mới bị đẩy vào trong. Co không được thì quay lại trạng thái trước
    và co bước nhỏ hơn. Dừng khi tới goal hoặc hết giờ; G_* luôn giữ trạng thái hợp lệ
    ngắn nhất. Trả về độ dài dải đạt được.
    anti_repeat (ý 5, cần shapes): nhớ (bố cục, độ dài thử) đã thử; sắp thử lại đúng việc cũ thì hích bố cục
    (_kick) thay vì lặp; hích KICK_MAX lần liền mà dải không ngắn đi thì bỏ lượt (trả giờ cho bước sau).
    """
    A = arr.tup()
    T_s0 = np.array([g[0] for g in groups], dtype=np.int64)
    T_ns = np.array([len(g) for g in groups], dtype=np.int64)
    S_w = arr.S_w
    cur = max(goal, float(np.max(G_x + S_w[G_s])))
    delta = max(20.0, (cur - goal) / 4)
    saved = (G_s.copy(), G_x.copy(), G_y.copy())
    tried: set = set()
    best_len, best_state, kicks, failed = cur, saved, 0, None
    while cur > goal and not deadline.expired():
        nxt = max(goal, cur - delta)
        if anti_repeat:
            key = (_state_key(*saved), round(nxt, 1))
            if key in tried:  # sắp lặp lại đúng lần thử cũ: hích bố cục
                if kicks >= KICK_MAX or failed is None:
                    break
                kicks += 1
                new = _kick(shapes, arr, groups, G_t, *failed, W, step)
                if new is None:
                    break
                G_s[:], G_x[:], G_y[:] = new
                cur = max(goal, float(np.max(G_x + S_w[G_s])))
                saved = (G_s.copy(), G_x.copy(), G_y.copy())
                delta = max(20.0, (cur - goal) / 4)
                failed = None
                if log:
                    log(f"GLS chống lặp: hích lần {kicks}, dải {cur:.1f} mm (ngắn nhất {best_len:.1f})")
                if cur < best_len - 1e-9:
                    best_len, best_state, kicks = cur, saved, 0
                continue
            tried.add(key)
        # mảnh rộng hơn dải mới: xoay sang góc hẹp nhất của loại đó (goal đảm bảo góc này lọt)
        for i in np.nonzero(S_w[G_s] > nxt)[0]:
            s = min(groups[G_t[i]], key=lambda q: S_w[q])
            G_s[i], G_y[i] = s, min(G_y[i], W - arr.S_h[s])
        # co kiểu sparrow: 70 % cắt lát dọc ngẫu nhiên để tận dụng khe giữa tấm, 30 % ép theo tỉ lệ
        if cur > nxt and cur > 0:
            if rng.random() < 0.7:
                xs = rng.random() * nxt
                cx = G_x + 0.5 * S_w[G_s]
                G_x[cx > xs] -= (cur - nxt)
            else:
                G_x *= (nxt / cur)
        np.clip(G_x, 0.0, nxt - S_w[G_s], out=G_x)
        if resolve(A, T_s0, T_ns, G_t, G_s, G_x, G_y, nxt, W, deadline, rng):
            cur = nxt
            saved = (G_s.copy(), G_x.copy(), G_y.copy())
            delta *= 1.5
            if anti_repeat and cur < best_len - 1e-9:
                best_len, best_state, kicks = cur, saved, 0
        else:
            if anti_repeat:
                failed = (G_s.copy(), G_x.copy(), G_y.copy())
            G_s[:], G_x[:], G_y[:] = saved
            delta /= 2
            if delta < 0.5:
                delta = 4.0  # bước quá nhỏ: thử lại (GLS ngẫu nhiên nên lần sau có thể khác)
    if anti_repeat:
        G_s[:], G_x[:], G_y[:] = best_state
        return best_len
    return cur


def _arrays(pieces: list[tuple[int, int, float, float]]) -> tuple[np.ndarray, ...]:
    """Tách danh sách (loại, hình, x, y) thành 4 mảng G_t, G_s, G_x, G_y."""
    return (np.array([p[0] for p in pieces], dtype=np.int64), np.array([p[1] for p in pieces], dtype=np.int64),
            np.array([p[2] for p in pieces], dtype=np.float64), np.array([p[3] for p in pieces], dtype=np.float64))


def _strip_phase(shapes: list[Shape], arr: Arrays, groups: list[list[int]], pair_groups: list[list[int]],
                 qty: list[int], order: list[int], best_n: int, best: list[tuple[int, int, float, float]],
                 n_ub: int, L: float, W: float, step: float, deadline: Deadline, rng: random.Random,
                 log=None, max_pieces: int = GLS_MAX_PIECES,
                 anti_repeat: bool = False, max_over: float | None = None,
                 info: dict | None = None) -> tuple[int, list[tuple[int, int, float, float]]]:
    """Nhét thêm từng bộ: BLF đặt bộ mới trên dải dài 2L (giữ cách xếp cũ), rồi co dải về L.

    anti_repeat (ý 5): co dải chống lặp; lượt hỏng thì thử lại MỘT lần với bộ mới đặt theo thứ tự loại
    ngược lại (một bố cục khác), hỏng nữa mới dừng.
    max_over (phương án a): chỉ co khi dải lúc đặt xong bộ mới dài không quá L × (1 + max_over) ("suýt được");
    dư nhiều hơn thì dừng ngay, không tốn giờ co. info: dict nhận "over" (mm dư của lượt đầu), "skipped", "ok".
    """
    info = {} if info is None else info
    info.setdefault("ok", 0)
    attempt, retried = 0, False
    while best_n < n_ub and deadline.left() > 1.0:
        if len(best) + sum(qty) > max_pieces:
            break  # ma trận N x N của GLS quá lớn
        n1, placed = _blf_run(shapes, arr, groups, pair_groups, qty, order[::-1] if retried else order, 1, 0,
                              2 * L, W, step, deadline, preload=best)
        if n1 < 1:
            break
        G_t, G_s, G_x, G_y = _arrays(best + [(t, s, x, y) for t in range(len(qty)) for s, x, y in placed[t][: qty[t]]])
        over = float(np.max(G_x + arr.S_w[G_s])) - L
        info.setdefault("over", over)
        if max_over is not None and over > L * max_over:
            info["skipped"] = True
            if log:
                log(f"GLS suýt được: {best_n + 1} bộ dư {over:.1f} mm ({over / L:.1%}) > {max_over:.0%}: bỏ GLS")
            break
        cur = _compress(arr, groups, G_t, G_s, G_x, G_y, L, W, deadline, rng,
                        anti_repeat=anti_repeat, shapes=shapes, step=step, log=log)
        attempt += 1
        ok = cur <= L
        if log:
            log(f"GLS lượt {attempt}: {best_n + 1} bộ -> {'được' if ok else f'chưa được (dải còn {cur:.1f} mm)'}"
                f", còn {deadline.left():.1f}s")
        if not ok:
            if anti_repeat and not retried:
                retried = True
                continue
            break
        retried = False
        best_n += 1
        info["ok"] += 1
        best = [(int(G_t[i]), int(G_s[i]), float(G_x[i]), float(G_y[i])) for i in range(len(G_t))]
    return best_n, best


def _r2(v: float | None) -> float | None:
    """Làm tròn 2 số cho log JSON; None hoặc vô cực thành None.

    >>> _r2(1.23456), _r2(None), _r2(math.inf)
    (1.23, None, None)
    """
    return None if v is None or not math.isfinite(v) else round(v, 2)


def gls_p(over: float, pieces: int, miss: int) -> float:
    """Xác suất GLS co được bản sửa dư over mm, bố cục pieces mảnh, trong đó miss mảnh vừa đặt nốt (GLS_P_HE_SO).

    Dư ≤ 0 thì chắc chắn được (không cần co).
    >>> round(gls_p(20, 300, 100), 2), round(gls_p(50, 500, 150), 2), round(gls_p(150, 800, 200), 3), gls_p(0, 10, 1)
    (0.89, 0.21, 0.002, 1.0)
    """
    if over <= 0:
        return 1.0
    b0, b1, b2, b3 = GLS_P_HE_SO
    z = b0 + b1 * math.sqrt(over / 100.0) + b2 * math.log(max(1, pieces)) + b3 * miss / max(1, pieces)
    return 1.0 / (1.0 + math.exp(-z)) if z > -700 else 0.0


def q_blf(tlf: float, fbest: float, k: int, gap: int) -> float:
    """Xác suất lượt BLF kế tiếp ở mục tiêu best+1 thành công (CHUYEN_Q_HE_SO).

    tlf: tỉ lệ thời gian còn lại; fbest: placed_frac cao nhất của các lượt hỏng ở mục tiêu này; k: số lượt đã hỏng;
    gap: cận trên trừ số bộ tốt nhất.
    >>> round(q_blf(0.9, 0.5, 1, 3), 3), round(q_blf(0.5, 0.6, 3, 5), 4), round(q_blf(0.3, 0.6, 8, 3), 6)
    (0.056, 0.0009, 1.7e-05)
    """
    b0, b1, b2, b3, b4 = CHUYEN_Q_HE_SO
    z = b0 + b1 * tlf + b2 * fbest + b3 * k + b4 * gap
    return 1.0 / (1.0 + math.exp(-z)) if z > -700 else 0.0


def toc_do_blf(tlf: float, fbest: float, k: int, gap: int, secs: float, win: float, t_total: float) -> float:
    """Số bộ BLF kỳ vọng mỗi giây nếu chạy tiếp win giây (mỗi lượt dài secs, lượt hỏng thì k tăng, tlf giảm).

    >>> round(toc_do_blf(0.5, 0.6, 3, 5, 5.0, 20.0, 93.0), 6)
    8.3e-05
    """
    m = max(1, int(win // max(secs, 0.05)))
    e, surv = 0.0, 1.0
    for j in range(m):
        q = q_blf(tlf - j * secs / t_total, fbest, k + j, gap)
        e += surv * q
        surv *= 1.0 - q
    return e / max(win, 1e-9)


def _co_nhieu(arr: Arrays, groups: list[list[int]], meas: list, L: float, W: float, deadline: Deadline,
              rng: random.Random, max_over: float, co: str, info: dict, log=None
              ) -> list[tuple[int, int, float, float]] | None:
    """Phương án A: co lần lượt nhiều bản sửa thay vì chỉ bản dư ít nhất.

    meas: các bản đã đo, mỗi bản (mm dư, placed_frac, (G_t, G_s, G_x, G_y), số mảnh thiếu).
    co = "nhieu": xếp theo mm dư tăng dần, bỏ bản dư > max_over × L (luật, không AI).
    co = "ai": xếp theo xác suất gls_p giảm dần, bỏ bản p < GLS_P_MIN (mô hình thay cho ngưỡng mm).
    Giờ còn lại chia cho các bản chưa co: "nhieu" chia đều; "ai" chia theo tỉ lệ xác suất (bản p cao được nhiều giờ
    hơn). Dừng ở bản đầu tiên co được.
    info["thu"]: mỗi bản đã co [mm dư, p, giây, dải sau co − L, được 0/1].
    """
    sc = [(gls_p(o, len(G[0]), m), o, f, G) for o, f, G, m in meas]
    if co == "ai":
        sc = sorted((x for x in sc if x[0] >= GLS_P_MIN), key=lambda x: -x[0])
    else:
        sc = sorted((x for x in sc if x[1] <= L * max_over), key=lambda x: x[1])
    info["thu"], info["t_gls"] = [], 0.0
    if not sc:
        info["skipped"] = True
        if log:
            log(f"GLS bản sửa ({co}): không bản nào đủ điều kiện co (dư ít nhất {info.get('over', 0):.1f} mm)")
        return None
    for i, (p, over, frac, (G_t, G_s, G_x, G_y)) in enumerate(sc):
        if deadline.left() <= 0.5:
            break
        t_b = time.monotonic()
        share = p / sum(x[0] for x in sc[i:]) if co == "ai" else 1.0 / (len(sc) - i)
        cur = over + L if over <= 0 else _compress(arr, groups, G_t, G_s, G_x, G_y, L, W,
                                                    Deadline(deadline.left() * share), rng)
        dt = time.monotonic() - t_b
        ok = cur <= L
        info["thu"].append([round(over, 1), round(p, 3), round(dt, 2), _r2(cur - L), int(ok)])
        info["t_gls"] += dt
        info["con_mm"] = cur - L
        if log:
            log(f"GLS bản sửa ({co}) bản {i + 1}/{len(sc)}: dư {over:.1f} mm, p={p:.2f} -> "
                f"{'được' if ok else f'chưa được (dải còn {cur:.1f} mm)'} sau {dt:.1f}s, còn {deadline.left():.1f}s")
        if ok:
            info["ok"] = 1
            return [(int(G_t[j]), int(G_s[j]), float(G_x[j]), float(G_y[j])) for j in range(len(G_t))]
    return None


def _gls_ban_sua(shapes: list[Shape], arr: Arrays, groups: list[list[int]], qty: list[int], order: list[int],
                 target: int, cands: list, L: float, W: float, step: float, deadline: Deadline,
                 rng: random.Random, max_over: float, info: dict, log=None, co: str = "mot"
                 ) -> list[tuple[int, int, float, float]] | None:
    """GLS cho bản sửa tốt nhất: mỗi bản sửa (lượt hỏng ở target, placed_frac cao trước) được đặt nốt các mảnh
    còn thiếu bằng BLF trên dải 2L (giữ nguyên mảnh đã đặt); chọn bản có dải dư ít nhất. Dư ≤ 0 thì xong luôn;
    dư ≤ max_over × L thì GLS co dải về L. Trả về mảnh của target bộ nếu được, không thì None.
    info nhận: "over" (mm dư nhỏ nhất), "frac" (placed_frac của bản đó), "k" (số bản đã đo), "skipped", "ok";
    thêm để thu dữ liệu cho AI (chỉ ghi, không đổi cách chạy): "cands" (mỗi bản đã đo: [placed_frac, mm dư hoặc None
    nếu dải 2L cũng không đặt nốt được, số mảnh thiếu, số loại thiếu, diện tích bbox mảnh thiếu m²]), "t_do" (giây đo
    các bản), "pieces" (số mảnh của bản chọn), "t_gls" (giây co dải), "con_mm" (dải sau khi co trừ L; ≤ 0 là được).
    co: "mot" = như trên (chỉ co bản dư ít nhất); "nhieu" / "ai" = co lần lượt nhiều bản (_co_nhieu, phương án A).
    """
    info.setdefault("ok", 0)
    info.setdefault("cands", [])
    t_a = time.monotonic()
    pick = None
    meas = []
    for frac, pieces in cands:
        if deadline.left() <= 1.0:
            break
        have = [0] * len(qty)
        for t, _, _, _ in pieces:
            have[t] += 1
        rem = [target * q - h for q, h in zip(qty, have)]
        rest = [t for t in order if rem[t] > 0]
        if not rest or len(pieces) + sum(rem) > GLS_MAX_PIECES:
            continue
        n1, placed = _blf_run(shapes, arr, groups, [[] for _ in qty], rem, rest, 1, 0, 2 * L, W, step,
                              deadline, preload=pieces)
        if n1 < 1:
            info["cands"].append([round(frac, 4), None, sum(rem), len(rest), None])
            continue
        add = [(t, s, x, y) for t in rest for s, x, y in placed[t][: rem[t]]]
        G = _arrays(pieces + add)
        over = float(np.max(G[2] + arr.S_w[G[1]])) - L
        info["cands"].append([round(frac, 4), round(over, 1), sum(rem), len(rest),
                              round(sum(float(arr.S_w[s] * arr.S_h[s]) for _, s, _, _ in add) / 1e6, 4)])
        info["k"] = info.get("k", 0) + 1
        meas.append((over, frac, G, sum(rem)))
        if pick is None or over < pick[0]:
            pick = (over, frac, G)
    info["t_do"] = time.monotonic() - t_a
    if pick is None:
        info["skipped"] = True
        return None
    over, frac, (G_t, G_s, G_x, G_y) = pick
    info["over"], info["frac"], info["pieces"] = over, frac, len(G_t)
    if co != "mot":
        return _co_nhieu(arr, groups, meas, L, W, deadline, rng, max_over, co, info, log)
    if over > L * max_over:
        info["skipped"] = True
        if log:
            log(f"GLS bản sửa: {target} bộ, bản tốt nhất (đặt {frac:.1%}) dư {over:.1f} mm ({over / L:.1%})"
                f" > {max_over:.0%}: bỏ GLS")
        return None
    t_b = time.monotonic()
    cur = over + L if over <= 0 else _compress(arr, groups, G_t, G_s, G_x, G_y, L, W, deadline, rng)
    info["t_gls"], info["con_mm"] = time.monotonic() - t_b, cur - L
    ok = cur <= L
    if log:
        log(f"GLS bản sửa: {target} bộ (đặt {frac:.1%}, dư {over:.1f} mm) -> "
            f"{'được' if ok else f'chưa được (dải còn {cur:.1f} mm)'}, còn {deadline.left():.1f}s")
    if not ok:
        return None
    info["ok"] = 1
    return [(int(G_t[i]), int(G_s[i]), float(G_x[i]), float(G_y[i])) for i in range(len(G_t))]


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
    units: list = field(default_factory=list)  # mọi đơn vị ghép (src/retry.py Unit), cho nước thử lại M7
    pairing0: tuple = ()  # các đơn vị được chọn mặc định (= pair_groups)
    # M6 (src/retry.py): tập góc thứ hai dựng sẵn, chỉ số hình nối sau các hình của tập đầu (cùng shapes/arr)
    alt_groups: list[list[int]] | None = None
    alt_pair_groups: list[list[int]] | None = None
    can_ang: list[bool] | None = None  # loại có tập góc thứ hai khác tập đầu
    alt_angles: str = ""
    alt_build_s: float = 0.0


def prepare(L: float, W: float, types: list[PieceType], gap: float = 1.001, tol: float = 0.2,
            use_pairs: bool = True, angles: str = "goc", order_base: str = "area",
            cross_budget: float = 0.0) -> Prepared:
    """Dựng hình, nhóm theo loại, cặp ghép 180° và cận trên (phần đầu của solve_layout).

    angles: tập góc (xem angle_set); mỗi tập góc là một bộ hình riêng, dùng chung cận trên.
    order_base: thứ tự gốc của các loại ("area" = to trước; "rect" = gần chữ nhật và to trước, ý 2).
    cross_budget: số giây tối đa tìm cặp khác loại (ý 3); 0 = chỉ cặp 180° như cũ.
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
    uo: dict = {}
    pair_groups = (add_pairs(types, shapes, groups, L, W, general=angles != "goc", cross_budget=cross_budget,
                             units_out=uo)
                   if use_pairs and n_ub > 0 else [[] for _ in types])
    arr = Arrays(shapes)
    base_order = (sorted(range(len(types)), key=lambda t: -types[t].area) if order_base == "area"
                  else type_order(types, shapes, groups, order_base, pair_groups))
    return Prepared(shapes, arr, groups, pair_groups, qty, n_ub, base_order, angles, time.monotonic() - t0,
                    uo.get("units", []), uo.get("pairing", ()))


def alt_angles(angles: str) -> str | None:
    """Tập góc thứ hai cho M6: tập có MBR (kể cả có giới hạn lệch trục) <-> góc gốc; tập khác thì không có.

    Từ góc gốc, M6 chỉ đổi sang MBR có giới hạn lệch trục thực tế (MBR_TILT_THUC_TE_DEG, team chốt 12/12), nên M6
    không bao giờ đưa vào góc MBR lệch quá giới hạn.
    >>> [alt_angles(a) for a in ("mbr", "mbr@8", "mbr5", "goc", "goc+mbr@8", "a8")]
    ['goc', 'goc', 'goc', 'mbr@8', None, None]
    """
    if angles in ("mbr", "mbr5") or (angles.startswith("mbr@") and "+" not in angles):
        return "goc"
    if angles == "goc":
        return cap_mbr("mbr")
    return None


ALT_MAX_SHARE = 0.05  # dựng tập góc thứ hai tốn quá 5 % ngân sách thì tắt M6


def with_alt_angles(p: Prepared, L: float, W: float, types: list[PieceType], gap: float, tol: float,
                    use_pairs: bool, budget_s: float, log=None) -> Prepared:
    """Dựng thêm tập góc thứ hai (alt_angles) cho M6, nối vào cùng bộ hình; trả về Prepared mới (p không đổi).

    Không dựng (trả về p) nếu tập góc không có tập thứ hai (alt_angles), không có bộ nào, hoặc ước/đo thời gian dựng
    vượt ALT_MAX_SHARE × budget_s. Hình của tập đầu giữ nguyên chỉ số, nên mọi chỉ số cũ (groups, pair_groups)
    vẫn đúng.
    """
    alt = alt_angles(p.angles)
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
    r = replace(p, shapes=shapes, arr=Arrays(shapes),
                alt_groups=[[s + off for s in g] for g in q.groups],
                alt_pair_groups=[[s + off for s in g] for g in q.pair_groups],
                can_ang=can_ang, alt_angles=alt, alt_build_s=q.build_s)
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


RECT_MIN = 0.85  # "rect": độ chữ nhật (diện tích / hình chữ nhật bao nhỏ nhất) tối thiểu để vào nhóm ưu tiên
RECT_AREA_MIN = 0.5  # "rect": ... và diện tích > 50% diện tích trung bình một mảnh của bộ


def rectangularity(t: PieceType) -> float:
    """Diện tích mảnh / diện tích hình chữ nhật bao nhỏ nhất (1 = đúng hình chữ nhật; tròn = π/4).

    >>> rectangularity(PieceType("r", 1, pts=[(0, 0), (4, 0), (4, 2), (0, 2)]))
    1.0
    >>> round(rectangularity(PieceType("t", 1, pts=[(0, 0), (4, 0), (0, 2)])), 3)
    0.5
    """
    if t.pts is None:
        return math.pi / 4
    r = G.rotate(t.pts, G.mbr_angle(t.pts))
    xs = [x for x, _ in r]
    ys = [y for _, y in r]
    box = (max(xs) - min(xs)) * (max(ys) - min(ys))
    return min(1.0, t.area / box) if box > 0 else 0.0


def rect_order(types: list[PieceType], shapes: list[Shape], pair_groups: list[list[int]] | None) -> list[int]:
    """Thứ tự "rect" (ý 2): loại gần chữ nhật (>= RECT_MIN) và to (> RECT_AREA_MIN × diện tích trung bình
    một mảnh của bộ) xếp trước, trong nhóm to trước; rồi các loại còn lại, to trước.

    Loại đã có cặp ghép: độ chữ nhật lấy theo hình của cặp nếu cao hơn (cặp khớp tốt thì gần chữ nhật).
    >>> sq = PieceType("vuong", 2, pts=[(0, 0), (30, 0), (30, 30), (0, 30)])
    >>> tam = PieceType("tamgiac", 2, pts=[(0, 0), (60, 0), (0, 40)])
    >>> nho = PieceType("nho", 2, pts=[(0, 0), (5, 0), (5, 5), (0, 5)])
    >>> rect_order([tam, sq, nho], [], None)
    [1, 0, 2]
    """
    qsum = sum(t.quantity for t in types)
    mean_a = sum(t.quantity * t.area for t in types) / qsum if qsum else 0.0

    def rect_of(t: int) -> float:
        r = rectangularity(types[t])
        for s in (pair_groups[t] if pair_groups else []):
            sh = shapes[s]
            area = sum(types[shapes[m].type_idx].area for m, _, _ in sh.members)
            r = max(r, area / (sh.w * sh.h))
        return r

    prio = {t: rect_of(t) >= RECT_MIN and types[t].area > RECT_AREA_MIN * mean_a for t in range(len(types))}
    return sorted(range(len(types)), key=lambda t: (not prio[t], -types[t].area))


def type_order(types: list[PieceType], shapes: list[Shape], groups: list[list[int]], order: str,
               pair_groups: list[list[int]] | None = None) -> list[int]:
    """Thứ tự xếp các loại mảnh theo tên cấu hình (xem BlfConfig.order).

    >>> type_order([PieceType("a", 1, pts=[(0, 0), (1, 0), (1, 1)])], [], [[]], "area")
    [0]
    """
    if order == "rect":
        return rect_order(types, shapes, pair_groups)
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
    tried: dict | None = None  # --retry moi: {mục tiêu: các trạng thái đã thử} (để chạy tiếp không lặp)
    near: dict | None = None  # {mục tiêu: [(placed_frac, mảnh đã đặt)]}: các bản sửa tốt nhất (lượt hỏng ở best+1)


def pairs_on(pair_groups: list[list[int]], flags: tuple[bool, ...] | list[bool], shapes: list[Shape]) -> list[list[int]]:
    """Cặp ghép đang bật theo cờ từng loại; cặp khác loại chỉ dùng khi mọi loại trong cặp đều bật."""
    return [[s for s in g if all(flags[shapes[m].type_idx] for m, _, _ in shapes[s].members)] if flags[t] else []
            for t, g in enumerate(pair_groups)]


def blf_phase(p: Prepared, L: float, W: float, types: list[PieceType], cfg: BlfConfig,
              deadline: Deadline, blf_deadline: Deadline, use_gls: bool = True, log=None,
              predict=None, nh: float | None = None, stop_at: int | None = None,
              rng: random.Random | None = None, floor: int = 0,
              pair_hint: list[list[int]] | None = None, retry: str = "cu", trial_log=None,
              tried_init: dict | None = None, keep_near: int = 0, policy=None, chuyen=None,
              chung=None, bo_goc: bool = False) -> BlfResult:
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
    tried_init: trạng thái đã thử từ lần chạy trước của cùng cấu hình (BlfResult.tried): không thử lại.
    Có cặp khác loại (p.units nhiều hơn các đơn vị mặc định) và retry khác "cu": thêm nước M7 đổi kiểu ghép
    (cặp 180° <-> cặp khác loại) của loại hỏng (ý 3 hướng c).
    Nếu p có tập góc thứ hai (with_alt_angles), retry khác "cu" và không dùng M7: bật M6 (đổi tập góc theo loại).
    keep_near: giữ bấy nhiêu "bản sửa" tốt nhất (lượt hỏng ở best+1, placed_frac cao nhất) cho GLS bản sửa.
    chuyen: hàm ctx -> bool (bước 3, AI chọn lúc chuyển sang GLS): hỏi sau mỗi lượt hỏng ở best+1; True thì dừng BLF
    ngay. ctx: left (giây còn), win (giây tới hạn BLF), tlf, fbest (placed_frac bản sửa tốt nhất), k (số lượt hỏng),
    gap (n_ub - best), secs (giây của lượt vừa chạy), t_total.
    chung (--luong, src/song_song.py): số bộ tốt nhất dùng chung giữa các tiến trình, có get() và push(n). Trước mỗi
    lượt đọc get() làm floor (tiến trình khác đã xếp được thì nhắm luôn mức kế tiếp); xếp được thì push(n).
    bo_goc (tiến trình phụ của --luong): ở mỗi mục tiêu mới bỏ qua trạng thái gốc (tiến trình chính đã thử), lượt đầu
    dùng nước M3 (đổi chỗ 2 loại kề nhau, ngẫu nhiên theo seed) để các tiến trình không chạy trùng nhau.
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
            if chung is not None:
                chung.push(best_n)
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
    units = (p.units if retry != "cu" and len(p.units) > len(p.pairing0) and pair_groups == p.pair_groups
             else None)  # M7 chỉ khi đang dùng đúng cặp mặc định và có cách ghép khác
    # M6 không chạy cùng M7: loại đổi tập góc dùng cặp 180° của tập thứ hai, không khớp với đơn vị ghép khác loại
    use_alt = retry != "cu" and p.alt_groups is not None and units is None
    base_state = State(tuple(base_order), tuple(can_pair), pairing=p.pairing0 if units else (),
                       ang=(0,) * len(qty) if use_alt else ())
    cap_chung = any(pair_groups)  # cặp ghép bật chung (lượt xen kẽ có thể đã tắt hết), cho M6
    last_pairs = None  # cặp ghép (có/không theo loại) của lượt vừa chạy: đặc trưng cho policy
    tried_by = {k: set(v) for k, v in tried_init.items()} if tried_init else {}
    near: dict[int, list] = {}  # mục tiêu -> [(placed_frac, mảnh)], tốt trước, tối đa keep_near bản
    cur, last, state_target, prev_info = base_state, None, None, None
    mrng = random.Random(cfg.seed * 7919 + 13)  # rng riêng của nước đi: không đụng rng của chế độ cũ
    t_total = max(deadline.left(), 1e-9)

    def need_t(tg: int) -> list[int]:
        return [tg * q for q in qty]

    if use_gls and not gls_can_run():
        blf_deadline = deadline  # pha GLS sẽ không chạy (quá nhiều mảnh): BLF dùng hết thời gian
    while best_n < stop_at and not blf_deadline.expired() and not (gls_can_run() and fails >= 2):
        if chung is not None:
            g = chung.get()
            if g > floor:
                floor, fails = g, 0  # tiến trình khác đã xếp được g bộ
        lvl = max(best_n, floor)
        if target <= lvl:
            if chung is None:
                break
            if lvl >= stop_at:
                break
            target, hi = lvl + 1, max(hi, lvl + 1)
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
                if bo_goc:
                    tried_by.setdefault(target, set()).add(base_state)
            tried = tried_by.setdefault(target, set())
            if last is not None or cur in tried:
                fail_t = first_fail(cur.order, last[1], need_t(target)) if last is not None else None
                cp = can_pair if units is None else [bool(g) for g in pair_groups_of(units, cur.pairing, len(qty))]
                cands = move_candidates(cur, fail_t, areas, cp, tried, mrng, units=units,
                                        can_ang=p.can_ang if use_alt else None)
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
                if ch is None and bo_goc and last is None and "M3" in cands:
                    ch = ("M3", cands["M3"][0], cands["M3"][1])  # bước đầu ngẫu nhiên theo seed của tiến trình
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
            pg_base = pair_groups if units is None else pair_groups_of(units, cur.pairing, len(qty))
            pg_run = pairs_on(pg_base, cur.flags, shapes)
            if cur.ang:  # M6: loại có ang = 1 dùng hình (và cặp ghép) của tập góc thứ hai
                g_run = [p.alt_groups[t] if cur.ang[t] else groups[t] for t in range(len(qty))]
                pg_run = [(p.alt_pair_groups[t] if cap_chung and (cur.flags[t] or not can_pair[t]) else [])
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
        if keep_near and n_sets < target and target == lvl + 1:  # bản sửa ở best+1: giữ nếu thuộc nhóm tốt nhất
            lst, frac = near.setdefault(target, []), got / need_all
            if len(lst) < keep_near or frac > lst[-1][0]:
                lst.append((frac, [(t, s, x, y) for t in range(len(qty)) for s, x, y in placed[t][: target * qty[t]]]))
                lst.sort(key=lambda e: -e[0])
                del lst[keep_near:]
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
            if chung is not None:
                chung.push(best_n)
        lvl = max(best_n, floor)
        if n_sets < target:
            if target > lvl + 1:
                hi = target - 1  # tìm nhị phân: mục tiêu này quá cao
            else:
                fails += 1  # đã sát best_n + 1: thử lại với thứ tự xáo nhẹ
        hi = max(hi, lvl + 1)
        nxt = queue.pop(0) if queue else 0
        target = nxt if lvl < nxt <= hi else (lvl + 1 + hi) // 2
        if chuyen is not None and fails and target == lvl + 1:
            lst = near.get(target)
            if chuyen(dict(left=deadline.left(), win=blf_deadline.left(), tlf=max(0.0, deadline.left()) / t_total,
                           fbest=lst[0][0] if lst else 0.0, k=fails, gap=n_ub - lvl, secs=time.monotonic() - t1,
                           t_total=t_total)):
                break
    return BlfResult(cfg.name, best_n, best_pieces, pair_groups, base_order, time.monotonic() - t_start,
                     strip_length(shapes, best_pieces), n_il, t_il, nh, run_t / run_k if run_k else 0.0,
                     p.angles, tried_by, near)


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
                 trial_log=None, order_base: str = "area", cross_pairs: bool = False,
                 gls_mode: str = "cu", gls_gan: float = 0.0, gls_gan_du: float = GLS_GAN_DU,
                 gls_gan_nguon: str = "ban_sua", m6: bool = True,
                 policy=None, gls_sua_co: str = "mot", gls_chuyen: str = "co_dinh",
                 chung=None, bo_goc: bool = False
                 ) -> tuple[int, list[tuple[int, float, float, float]]]:
    """Tìm cách xếp nhiều bộ nhất trong thời gian cho phép: BLF (+ cặp ghép 180°) rồi GLS.

    predict: hàm tùy chọn (n_il, t_il) -> n̂ (số bộ dự đoán, có thể None). Nếu có và hợp lệ,
    pha 1 nhắm quanh n̂ thay cho 0,8 × cận trên. Mọi lỗi của predict → hành vi cũ.
    portfolio: None = một cấu hình (step, use_pairs, interleave như tham số); danh sách BlfConfig = chạy lần
    lượt từng cấu hình khi còn đủ giờ (luôn chừa gls_share thời gian cho GLS), giữ bố cục tốt nhất.
    proven_ub: cận trên ĐÃ CHỨNG MINH (src/bounds.py); đạt tới đó thì dừng mọi pha ngay.
    stats: dict tùy chọn, nhận thông tin chạy (kết quả từng cấu hình, cấu hình thắng, lý do dừng).
    order_base: thứ tự gốc của loại mảnh ("area" hoặc "rect", ý 2). cross_pairs: ghép cặp khác loại (ý 3).
    gls_mode: "cu" như cũ; "chonglap" = GLS chống lặp (ý 5) rồi trả giờ còn lại cho BLF;
    "tat" = các cấu hình vẫn dừng sau 2 lần hỏng như khi có GLS, nhưng không chạy GLS, giờ còn lại trả cho BLF.
    gls_gan (phương án a, chỉ khi use_gls=False): chừa gls_gan giây cuối; BLF dừng trước đó, rồi GLS co dải cho
    best+1 nếu "suýt được" (dải dư ≤ gls_gan_du × L), không thì giờ chừa trả lại cho BLF chạy tiếp.
    gls_gan_nguon: bố cục đưa vào GLS: "ban_sua" = bản sửa tốt nhất (lượt hỏng ở best+1 đặt được nhiều mảnh nhất,
    do chính sách thử lại moi/A2 chọn; đặt nốt mảnh thiếu rồi co), "bo_moi" = bố cục best + 1 bộ mới đặt thêm.
    m6: với retry khác "cu", dựng thêm tập góc thứ hai để thử lại bằng nước M6 (src/retry.py).
    policy: hàm chọn nước đi cho retry "ai"/"tanso" (xem blf_phase).
    gls_sua_co (với gls_gan_nguon "ban_sua"): "mot" = co bản dư ít nhất; "nhieu" = co lần lượt các bản dư ≤ ngưỡng;
    "ai" = co lần lượt theo xác suất của mô hình gls_p (phương án A, _co_nhieu).
    gls_chuyen (bước 3, cần gls_gan và nguồn "ban_sua"): "co_dinh" = BLF dừng khi còn gls_gan giây; "ai" = từ lúc còn
    CHUYEN_SOM_S giây, sau mỗi lượt hỏng ở best+1 hỏi luật q_blf (xem CHUYEN_Q_HE_SO) để chuyển sớm sang GLS; chuyển sớm
    thì co lần lượt theo gls_p ("ai"), không thì như gls_sua_co.
    chung, bo_goc (--luong, src/song_song.py): xem blf_phase. GLS bản sửa nhắm (số bộ chung) + 1.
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
    cb = min(CROSS_BUDGET_S, CROSS_BUDGET_FRAC * deadline.left()) if cross_pairs else 0.0
    p = prepare(L, W, types, gap, tol, use_pairs, angles=portfolio[0].angles, order_base=order_base, cross_budget=cb)
    preps = {p.angles: p}  # bộ hình theo tập góc, dựng lười khi cấu hình cần
    if log and p.angles != "goc":
        log(f"[{portfolio[0].name}] dựng hình góc {p.angles}: {len(p.shapes)} hình, {p.build_s:.2f}s")
    shapes, arr, groups, qty, n_ub = p.shapes, p.arr, p.groups, p.qty, p.n_ub
    stop_at = n_ub if proven_ub is None else min(n_ub, proven_ub)
    rng = random.Random(seed)
    t0_left = deadline.left()
    gan = gls_gan > 0 and not use_gls  # phương án (a): GLS chỉ cho lượt suýt được, ngân sách cố định
    reserve = (min(gls_gan, 0.5 * t0_left) if gan else
               0.0 if single or not use_gls or gls_mode == "tat" else t0_left * gls_share)
    runs: list[BlfResult] = []
    best: BlfResult | None = None
    nh = None
    chuyen_info: dict = {}
    chuyen = None
    if gan and gls_chuyen == "ai" and gls_gan_nguon == "ban_sua":
        def chuyen(ctx: dict) -> bool:
            if ctx["left"] > CHUYEN_SOM_S or ctx["win"] <= 0.0:
                return False
            v = toc_do_blf(ctx["tlf"], ctx["fbest"], ctx["k"], ctx["gap"], ctx["secs"], ctx["win"], ctx["t_total"])
            chuyen_info["hoi"] = chuyen_info.get("hoi", 0) + 1
            if v < CHUYEN_RHO and ctx["fbest"] > CHUYEN_THETA:
                chuyen_info.update(som=True, left_s=round(ctx["left"], 2), v=float(f"{v:.3g}"),
                                   fbest=round(ctx["fbest"], 4), k=ctx["k"])
                if log:
                    log(f"AI chuyển sang GLS: còn {ctx['left']:.1f}s, tốc độ BLF kỳ vọng {v:.2g} bộ/s,"
                        f" bản sửa đặt {ctx['fbest']:.1%}, đã hỏng {ctx['k']} lượt")
                return True
            return False
    base_cost = None  # giây cho một lượt BLF tìm mục tiêu của cấu hình đầu (ước lượng giá cấu hình sau)
    seen = set()  # (bước, cặp ghép, thứ tự, seed) đã chạy: cấu hình trùng thì bỏ (BLF tất định)
    for k, cfg in enumerate(portfolio):
        if best is not None and best.n >= stop_at or chuyen_info.get("som"):
            break  # đạt cận trên, hoặc AI đã chuyển sớm sang GLS (bước 3): không chạy cấu hình phụ
        budget = deadline.left() - reserve
        if k == 0:
            # cấu hình đầu giữ đúng hạn cũ (blf_share thời gian còn lại) để --portfolio off/on giống nhau ở lượt đầu
            blf_deadline = (Deadline(deadline.left() * blf_share) if use_gls else
                            Deadline(deadline.left() - reserve) if gan else deadline)
        else:
            if best is None or best.n == 0:
                break  # cấu hình đầu không xếp nổi bộ nào: các cấu hình phụ (nhắm best+1) cũng vô ích
            same = cfg.angles == best.angles
            pg = ([[] for _ in qty] if cfg.pairs == "off" else
                  (best.pair_groups if same else None) if cfg.pairs == "auto" and not cfg.interleave else
                  (p.pair_groups if same else None))
            key = (cfg.angles, cfg.step, None if pg is None else tuple(map(tuple, pg)),
                   tuple(preps.get(cfg.angles, p).base_order if cfg.order == "area"
                         else type_order(types, shapes, groups, cfg.order)), cfg.seed)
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
                q = prepare(L, W, types, gap, tol, use_pairs, angles=cfg.angles, order_base=order_base,
                            cross_budget=min(cb, CROSS_BUDGET_FRAC * deadline.left()))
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
                      keep_near=GLS_SUA_K if gan and gls_gan_nguon == "ban_sua" else 0,
                      policy=policy, chuyen=chuyen if k == 0 else None, chung=chung, bo_goc=bo_goc)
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
    if use_gls and gls_mode != "tat" and best_n < stop_at and not deadline.expired():
        best_n, best_pieces = _strip_phase(shapes, arr, groups, pair_groups, qty, order,
                                           best_n, best_pieces, stop_at, L, W, step, deadline, rng, log,
                                           anti_repeat=gls_mode == "chonglap")

    # pha 2b (phương án a): GLS cho best+1 chỉ khi suýt được; dư nhiều thì bỏ, giờ chừa trả cho pha 3
    if gan and best_n < stop_at and not deadline.expired():
        n0, info, left0 = best_n, {}, deadline.left()
        co_dung = "ai" if chuyen_info.get("som") else gls_sua_co
        if gls_gan_nguon == "ban_sua":
            lvl = best_n if chung is None else max(best_n, chung.get())  # --luong: tiến trình khác có thể đã hơn
            cands = (best.near or {}).get(lvl + 1, []) if best is not None and lvl < stop_at else []
            got = _gls_ban_sua(shapes, arr, groups, qty, order, lvl + 1, cands, L, W, step, deadline, rng,
                               gls_gan_du, info, log, co=co_dung) if cands else None
            if not cands:
                info["skipped"] = True
            if got is not None:
                best_n, best_pieces = lvl + 1, got
                if chung is not None:
                    chung.push(best_n)
        else:
            best_n, best_pieces = _strip_phase(shapes, arr, groups, pair_groups, qty, order, best_n, best_pieces,
                                               stop_at, L, W, step, deadline, rng, log, max_over=gls_gan_du,
                                               info=info)
        stats["gls_gan"] = dict(nguon=gls_gan_nguon, over_mm=round(info["over"], 1) if "over" in info else None,
                                frac=round(info["frac"], 4) if "frac" in info else None, k=info.get("k"),
                                skipped=bool(info.get("skipped")), n0=n0, n=best_n,
                                left_s=round(deadline.left(), 2), left0_s=round(left0, 2), du=gls_gan_du,
                                t_do=_r2(info.get("t_do")), t_gls=_r2(info.get("t_gls")),
                                con_mm=_r2(info.get("con_mm")), pieces=info.get("pieces"),
                                cands=info.get("cands"), co=co_dung, thu=info.get("thu"),
                                chuyen=gls_chuyen, chuyen_info=chuyen_info or None)
        if trial_log is not None:
            trial_log({"cfg": "gls_gan", **stats["gls_gan"]})

    # pha 3 (gls_mode tat/chonglap, hoặc phương án a): giờ còn lại trả cho BLF. Chạy tiếp cấu hình thắng, không
    # dừng sau 2 lần hỏng; với --retry moi không thử lại trạng thái đã thử ở cùng mục tiêu.
    if ((gls_mode in ("tat", "chonglap") or gan) and best is not None and best_n < stop_at
            and deadline.left() > BLF_TIEP_MIN_S):
        cfg_w = replace({c.name: c for c in portfolio}[best.name], interleave=False)
        r = blf_phase(preps[best.angles], L, W, types, cfg_w, deadline, deadline, use_gls=False, log=log,
                      predict=predict, nh=nh, stop_at=stop_at, floor=best_n, pair_hint=best.pair_groups,
                      retry=retry, tried_init=best.tried if best_n == best.n else None,
                      trial_log=(None if trial_log is None else
                                 lambda d, _n=cfg_w.name: trial_log({"cfg": _n + "+tiep", **d})),
                      chung=chung, bo_goc=bo_goc)
        stats["blf_tiep"] = (r.n, round(r.seconds, 2))
        if log:
            log(f"[{cfg_w.name}] BLF chạy tiếp: {r.n} bộ (trước {best_n}), {r.seconds:.1f}s")
        if r.n > best_n:
            best_n, best_pieces = r.n, r.pieces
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
