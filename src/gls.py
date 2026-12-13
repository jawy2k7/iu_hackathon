"""GLS (Guided Local Search): ép chồng lấn về 0 để nhét thêm một bộ (hướng 1, tầng tối ưu).

Ý tưởng (rút gọn từ sparrow / jagua-rs):
- Cho trước một cách xếp mà các mảnh được phép chồng nhau tạm thời (placer.py tạo ra
  bằng cách co dải: xếp n+1 bộ trên dải dài hơn tấm vải rồi co dần về L).
- Độ lấn giữa hai mảnh = tổng độ sâu lấn của các cặp phần lồi (mm): độ dời
  ngắn nhất để tách cặp phần đó ra.
- Mỗi vòng: mọi mảnh còn bị lấn được dời tới chỗ có tổng lấn CÓ TRỌNG SỐ nhỏ nhất
  (thử ngẫu nhiên trên cả tấm + quanh chỗ cũ, rồi tinh chỉnh từng bước nhỏ dần).
- Hết vòng, tăng trọng số các cặp còn lấn: lần sau mảnh sẽ ưu tiên tránh các cặp
  "cứng đầu", nhờ vậy thoát được cực tiểu cục bộ.
- Tổng lấn = 0 thì có cách xếp n+1 bộ hợp lệ.
"""
from __future__ import annotations

import time

import numpy as np
from numba import objmode
from src.jit import njit

from src.nfp import _mink_line

_ROUND_S = [0.0]  # thời gian một vòng GLS đo được ở lần gọi trước (nhớ giữa các lần resolve)
OV_TOL = 1e-7  # độ sâu lấn nhỏ hơn mức này coi như không lấn (khe đã chừa dư 0,0005 mm)

_DX = np.array([1.0, -1.0, 0.0, 0.0, 0.7071067811865476, -0.7071067811865476, 0.7071067811865476, -0.7071067811865476])
_DY = np.array([0.0, 0.0, 1.0, -1.0, 0.7071067811865476, 0.7071067811865476, -0.7071067811865476, -0.7071067811865476])


@njit(cache=True)
def pair_overlap(si, xi, yi, sj, xj, yj, A):
    """Độ lấn giữa hình si đặt tại (xi, yi) và hình sj đặt tại (xj, yj); 0 nếu không chồng."""
    (S_p0, S_np, S_w, S_h, S_ix0, S_ix1, S_iy0, S_iy1, P_v0, P_nv, P_bot, P_top,
     P_x0, P_x1, P_y0, P_y1, V_x, V_y, V_a, V_an) = A
    if xi + S_ix1[si] <= xj + S_ix0[sj] or xj + S_ix1[sj] <= xi + S_ix0[si]:
        return 0.0
    if yi + S_iy1[si] <= yj + S_iy0[sj] or yj + S_iy1[sj] <= yi + S_iy0[si]:
        return 0.0
    tot = 0.0
    for pa in range(S_p0[sj], S_p0[sj] + S_np[sj]):
        ax0 = P_x0[pa] + xj
        ax1 = P_x1[pa] + xj
        ay0 = P_y0[pa] + yj
        ay1 = P_y1[pa] + yj
        for pb in range(S_p0[si], S_p0[si] + S_np[si]):
            if not (ax0 - P_x1[pb] < xi < ax1 - P_x0[pb]):
                continue
            if not (ay0 - P_y1[pb] < yi < ay1 - P_y0[pb]):
                continue
            d, _ = _mink_line(V_x, V_y, V_a, V_an, P_v0[pa], P_nv[pa], P_bot[pa], xj, yj,
                              P_v0[pb], P_nv[pb], P_top[pb], 2, xi, yi)
            tot += d
    return tot


@njit(cache=True)
def _cost(i, s, x, y, N, G_s, G_x, G_y, w, A, bound):
    """Tổng lấn có trọng số của mảnh i nếu đặt hình s tại (x, y); dừng sớm khi vượt bound."""
    c = 0.0
    for j in range(N):
        if j != i:
            o = pair_overlap(s, x, y, G_s[j], G_x[j], G_y[j], A)
            if o > 0.0:
                c += w[i, j] * o
                if c >= bound:
                    return c
    return c


@njit(cache=True)
def _move(i, N, G_t, G_s, G_x, G_y, w, T_s0, T_ns, L, W, A, n_glob, n_loc, n_ref):
    """Dời mảnh i tới chỗ (và góc) có tổng lấn có trọng số nhỏ nhất tìm được."""
    S_w = A[2]
    S_h = A[3]
    t = G_t[i]
    bs = G_s[i]
    bx = G_x[i]
    by = G_y[i]
    bc = _cost(i, bs, bx, by, N, G_s, G_x, G_y, w, A, np.inf)
    if bc <= 0.0:
        return bc
    for k in range(n_glob + n_loc):
        if k < n_glob or np.random.random() < 0.25:
            s = T_s0[t] + np.random.randint(T_ns[t])
        else:
            s = bs
        xmax = L - S_w[s]
        ymax = W - S_h[s]
        if xmax < 0.0 or ymax < 0.0:
            continue
        if k < n_glob:
            x = np.random.random() * xmax
            y = np.random.random() * ymax
        else:
            sig = max(S_w[s], S_h[s]) * (0.3 if k % 2 == 0 else 0.03)
            x = min(max(bx + np.random.normal() * sig, 0.0), xmax)
            y = min(max(by + np.random.normal() * sig, 0.0), ymax)
        c = _cost(i, s, x, y, N, G_s, G_x, G_y, w, A, bc)
        if c < bc:
            bs, bx, by, bc = s, x, y, c
            if bc <= 0.0:
                break
    # tinh chỉnh: thử 8 hướng, không tốt hơn thì chia đôi bước
    xmax = L - S_w[bs]
    ymax = W - S_h[bs]
    step = 0.05 * max(S_w[bs], S_h[bs])
    evals = 0
    while step > 1e-4 and bc > 0.0 and evals < n_ref:
        improved = False
        for d in range(8):
            x = min(max(bx + _DX[d] * step, 0.0), xmax)
            y = min(max(by + _DY[d] * step, 0.0), ymax)
            c = _cost(i, bs, x, y, N, G_s, G_x, G_y, w, A, bc)
            evals += 1
            if c < bc:
                bx, by, bc = x, y, c
                improved = True
                break
        if not improved:
            step *= 0.5
    G_s[i] = bs
    G_x[i] = bx
    G_y[i] = by
    return bc


@njit(cache=True)
def _update_row(i, N, G_s, G_x, G_y, ov, A):
    """Tính lại độ lấn của mảnh i với mọi mảnh khác."""
    for j in range(N):
        if j != i:
            o = pair_overlap(G_s[i], G_x[i], G_y[i], G_s[j], G_x[j], G_y[j], A)
            ov[i, j] = o
            ov[j, i] = o


@njit(cache=True)
def gls_rounds(n_rounds, N, G_t, G_s, G_x, G_y, w, ov, T_s0, T_ns, L, W, A, n_glob, n_loc, n_ref, seed,
               t_end=np.inf):
    """Chạy tối đa n_rounds vòng GLS. Trả về tổng lấn (không trọng số); 0 là hợp lệ.

    Xem giờ sau mỗi 4 lần dời mảnh: quá t_end (time.monotonic) thì trả về -1 ngay, bố cục dở dang (bên gọi
    khôi phục trạng thái cũ). Một vòng trên bố cục ~1000 mảnh có thể mất vài giây, nên không chờ hết vòng.
    """
    np.random.seed(seed)
    total = 0.0
    for _ in range(n_rounds):
        coll = np.empty(N, dtype=np.int64)
        m = 0
        for i in range(N):
            rs = 0.0
            for j in range(N):
                rs += ov[i, j]
            if rs > OV_TOL:
                coll[m] = i
                m += 1
        if m == 0:
            return 0.0
        order = coll[:m][np.random.permutation(m)]
        it = 0
        for i in order:
            it += 1
            if (it & 3) == 0:
                with objmode(now="float64"):
                    now = time.monotonic()
                if now > t_end:
                    return -1.0
            rs = 0.0
            for j in range(N):
                rs += ov[i, j]
            if rs > OV_TOL:  # có thể đã được gỡ nhờ mảnh khác dời đi
                _move(i, N, G_t, G_s, G_x, G_y, w, T_s0, T_ns, L, W, A, n_glob, n_loc, n_ref)
                _update_row(i, N, G_s, G_x, G_y, ov, A)
        # cập nhật trọng số: cặp còn lấn tăng (lấn càng sâu tăng càng mạnh), cặp đã tách giảm dần về 1
        mx = 0.0
        total = 0.0
        for i in range(N):
            for j in range(i + 1, N):
                if ov[i, j] > mx:
                    mx = ov[i, j]
                total += ov[i, j]
        for i in range(N):
            for j in range(i + 1, N):
                if ov[i, j] > OV_TOL:
                    v = w[i, j] * (1.2 + 0.8 * ov[i, j] / mx)
                else:
                    v = max(1.0, w[i, j] * 0.95)
                w[i, j] = v
                w[j, i] = v
        if total <= OV_TOL:
            return 0.0
    return total



@njit(cache=True)
def init_overlap(N, G_s, G_x, G_y, ov, A):
    """Tính toàn bộ ma trận độ lấn."""
    for i in range(N):
        for j in range(i + 1, N):
            o = pair_overlap(G_s[i], G_x[i], G_y[i], G_s[j], G_x[j], G_y[j], A)
            ov[i, j] = o
            ov[j, i] = o


def resolve(A: tuple, T_s0: np.ndarray, T_ns: np.ndarray, G_t: np.ndarray, G_s: np.ndarray,
            G_x: np.ndarray, G_y: np.ndarray, L: float, W: float, deadline, rng,
            chunk: int = 3, patience: int = 8, n_glob: int = 30, n_loc: int = 60, n_ref: int = 120) -> bool:
    """Chạy GLS trên tấm dài L tới khi hết lấn (True) hoặc không tiến triển / hết giờ (False).

    Sửa trực tiếp G_s, G_x, G_y. Mọi mảnh phải nằm sẵn trong tấm L x W.
    """
    N = len(G_t)
    w = np.ones((N, N))
    ov = np.zeros((N, N))
    init_overlap(N, G_s, G_x, G_y, ov, A)
    if ov.sum() <= OV_TOL:
        return True
    best_tot, stall = np.inf, 0
    # thời gian một vòng (s), lấy từ lần resolve trước; ngoài ra gls_rounds tự xem giờ giữa vòng (deadline.end)
    per_round = _ROUND_S[0]
    while not deadline.expired():
        # mỗi lần gọi tối đa ~0,3 s để không lố hạn khi N lớn; còn ít giờ hơn một vòng thì dừng
        k = chunk if per_round <= 0.0 else max(1, min(chunk, int(0.3 / per_round)))
        if per_round > 0.0 and deadline.left() < per_round * k:
            return False
        t0 = time.monotonic()
        tot = gls_rounds(k, N, G_t, G_s, G_x, G_y, w, ov, T_s0, T_ns, L, W, A,
                         n_glob, n_loc, n_ref, rng.randrange(1 << 30), deadline.end)
        per_round = max(per_round * 0.5, (time.monotonic() - t0) / k)
        _ROUND_S[0] = per_round
        if tot < 0.0:  # hết giờ giữa vòng
            return False
        if tot <= 0.0:
            return True
        if tot < best_tot * 0.98:
            best_tot, stall = tot, 0
        else:
            stall += k  # đếm theo số vòng: patience lần gọi x chunk vòng như trước
            if stall >= patience * chunk:
                return False
    return False
