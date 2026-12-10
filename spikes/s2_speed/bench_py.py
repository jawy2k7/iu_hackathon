"""Thử nghiệm S2, bản Python: đo tốc độ kiểm tra va chạm.

Dùng Numba nếu đã cài, không thì chạy Python thuần (chậm, nên mặc định chỉ chạy
ít bước rồi quy ra 10.000 bước). Thuật toán giống hệt bench_rs.rs:

  mỗi bước: xoay + dời 1 mảnh -> kiểm tra nằm trong vải -> quét bbox của
  499 mảnh còn lại -> với mảnh có bbox cách < 1 mm thì kiểm tra khoảng cách
  từng cặp cạnh (20 x 20) và mảnh nằm trong nhau -> hợp lệ thì nhận bước đó.

Mảng được lưu phẳng (chỉ số i*V*2 + k*2) để cùng một code chạy được với
list (Python thuần) và numpy array (Numba).

Chạy:
    python3 bench_py.py                    # tự chọn Numba hoặc Python thuần
    python3 bench_py.py --pure --steps 1000
    python3 bench_py.py --threads 10       # chỉ Numba: chạy 10 bản song song
"""
from __future__ import annotations

import argparse
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))

try:
    if "--pure" in sys.argv or os.environ.get("S2_PURE"):
        raise ImportError
    import numba
    import numpy as np

    jit = numba.njit(cache=True)
    HAVE_NUMBA = True
except ImportError:
    HAVE_NUMBA = False

    def jit(f):  # type: ignore[no-redef]
        """Không có Numba: giữ nguyên hàm Python."""
        return f


@jit
def seg_seg_d2(ax: float, ay: float, bx: float, by: float,
               cx: float, cy: float, dx: float, dy: float) -> float:
    """Bình phương khoảng cách giữa hai đoạn thẳng AB và CD (0 nếu cắt nhau)."""
    d1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    d2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
    d3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
    d4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
    if ((d1 > 0.0 and d2 < 0.0) or (d1 < 0.0 and d2 > 0.0)) and \
       ((d3 > 0.0 and d4 < 0.0) or (d3 < 0.0 and d4 > 0.0)):
        return 0.0
    best = 1e300
    # 4 khoảng cách điểm - đoạn
    for k in range(4):
        if k == 0:
            px, py, sx, sy, ex, ey = ax, ay, cx, cy, dx, dy
        elif k == 1:
            px, py, sx, sy, ex, ey = bx, by, cx, cy, dx, dy
        elif k == 2:
            px, py, sx, sy, ex, ey = cx, cy, ax, ay, bx, by
        else:
            px, py, sx, sy, ex, ey = dx, dy, ax, ay, bx, by
        ux = ex - sx
        uy = ey - sy
        l2 = ux * ux + uy * uy
        t = 0.0
        if l2 > 0.0:
            t = ((px - sx) * ux + (py - sy) * uy) / l2
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
        qx = px - (sx + t * ux)
        qy = py - (sy + t * uy)
        d = qx * qx + qy * qy
        if d < best:
            best = d
    return best


@jit
def point_in_poly(px: float, py: float, P, off: int, V: int) -> bool:
    """Điểm (px, py) có nằm trong đa giác V đỉnh lưu ở P[off:off+2V] không."""
    inside = False
    j = V - 1
    for i in range(V):
        xi = P[off + 2 * i]
        yi = P[off + 2 * i + 1]
        xj = P[off + 2 * j]
        yj = P[off + 2 * j + 1]
        if (yi > py) != (yj > py):
            if px < xi + (py - yi) * (xj - xi) / (yj - yi):
                inside = not inside
        j = i
    return inside


@jit
def too_close(A, aoff: int, B, boff: int, V: int, g2: float) -> bool:
    """Hai đa giác cách nhau dưới sqrt(g2), chồng lấn hoặc nằm trong nhau."""
    for k in range(V):
        k2 = (k + 1) % V
        ax = A[aoff + 2 * k]
        ay = A[aoff + 2 * k + 1]
        bx = A[aoff + 2 * k2]
        by = A[aoff + 2 * k2 + 1]
        for m in range(V):
            m2 = (m + 1) % V
            if seg_seg_d2(ax, ay, bx, by,
                          B[boff + 2 * m], B[boff + 2 * m + 1],
                          B[boff + 2 * m2], B[boff + 2 * m2 + 1]) < g2:
                return True
    if point_in_poly(A[aoff], A[aoff + 1], B, boff, V):
        return True
    return point_in_poly(B[boff], B[boff + 1], A, aoff, V)


@jit
def run(local, world, bbox, pose, mi, mf, nsteps: int, N: int, V: int,
        L: float, W: float, gap: float, cand):
    """Chạy nsteps bước di chuyển; trả về (số bước được nhận, số lần kiểm tra chi tiết)."""
    g2 = gap * gap
    accepted = 0
    narrow = 0
    for s in range(nsteps):
        i = mi[s]
        th = pose[3 * i] + mf[3 * s]
        tx = pose[3 * i + 1] + mf[3 * s + 1]
        ty = pose[3 * i + 2] + mf[3 * s + 2]
        c = math.cos(th)
        sn = math.sin(th)
        x0 = 1e300
        y0 = 1e300
        x1 = -1e300
        y1 = -1e300
        for k in range(V):
            x = local[(i * V + k) * 2]
            y = local[(i * V + k) * 2 + 1]
            wx = tx + c * x - sn * y
            wy = ty + sn * x + c * y
            cand[2 * k] = wx
            cand[2 * k + 1] = wy
            if wx < x0:
                x0 = wx
            if wx > x1:
                x1 = wx
            if wy < y0:
                y0 = wy
            if wy > y1:
                y1 = wy
        if x0 < 0.0 or y0 < 0.0 or x1 > L or y1 > W:
            continue
        ok = True
        for j in range(N):
            if j == i:
                continue
            if bbox[4 * j] - x1 >= gap or x0 - bbox[4 * j + 2] >= gap or \
               bbox[4 * j + 1] - y1 >= gap or y0 - bbox[4 * j + 3] >= gap:
                continue
            narrow += 1
            if too_close(cand, 0, world, j * V * 2, V, g2):
                ok = False
                break
        if ok:
            accepted += 1
            pose[3 * i] = th
            pose[3 * i + 1] = tx
            pose[3 * i + 2] = ty
            for k in range(2 * V):
                world[i * V * 2 + k] = cand[k]
            bbox[4 * i] = x0
            bbox[4 * i + 1] = y0
            bbox[4 * i + 2] = x1
            bbox[4 * i + 3] = y1
    return accepted, narrow


if HAVE_NUMBA:
    @numba.njit(parallel=True, cache=True)
    def run_replicas(local, world0, bbox0, pose0, mi, mf, nsteps, N, V, L, W, gap, R):
        """Chạy R bản giống nhau song song (mỗi luồng một bản), đo thông lượng đa luồng."""
        out = np.zeros(R, np.int64)
        for r in numba.prange(R):
            world = world0.copy()
            bbox = bbox0.copy()
            pose = pose0.copy()
            cand = np.empty(2 * V)
            a, _ = run(local, world, bbox, pose, mi, mf, nsteps, N, V, L, W, gap, cand)
            out[r] = a
        return out


def load_scene(path: str):
    """Đọc scene.txt; trả về (N, V, L, W, gap, local, pose, mi, mf) dạng list phẳng."""
    with open(path) as f:
        tok = f.read().split()
    pos = 0

    def take(n: int) -> list[str]:
        nonlocal pos
        pos += n
        return tok[pos - n:pos]

    N, V = int(tok[0]), int(tok[1])
    L, W, gap = float(tok[2]), float(tok[3]), float(tok[4])
    pos = 5
    local = [float(x) for x in take(N * V * 2)]
    pose = [float(x) for x in take(N * 3)]
    M = int(take(1)[0])
    mi, mf = [], []
    for _ in range(M):
        i, a, b, c = take(4)
        mi.append(int(i))
        mf.extend((float(a), float(b), float(c)))
    return N, V, L, W, gap, local, pose, mi, mf


def world_and_bbox(local: list[float], pose: list[float], N: int, V: int):
    """Tính tọa độ trên vải và bbox ban đầu của mọi mảnh."""
    world = [0.0] * (N * V * 2)
    bbox = [0.0] * (N * 4)
    for i in range(N):
        th, tx, ty = pose[3 * i:3 * i + 3]
        c, s = math.cos(th), math.sin(th)
        xs, ys = [], []
        for k in range(V):
            x, y = local[(i * V + k) * 2], local[(i * V + k) * 2 + 1]
            wx, wy = tx + c * x - s * y, ty + s * x + c * y
            world[(i * V + k) * 2], world[(i * V + k) * 2 + 1] = wx, wy
            xs.append(wx)
            ys.append(wy)
        bbox[4 * i:4 * i + 4] = [min(xs), min(ys), max(xs), max(ys)]
    return world, bbox


def main() -> None:
    """Đo và in kết quả."""
    ap = argparse.ArgumentParser(description="Thử nghiệm S2 bản Python/Numba.")
    ap.add_argument("--scene", default=os.path.join(HERE, "scene.txt"))
    ap.add_argument("--steps", type=int, default=0, help="số bước (mặc định: tất cả; Python thuần: 1000)")
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--pure", action="store_true", help="bỏ qua Numba")
    args = ap.parse_args()

    N, V, L, W, gap, local, pose, mi, mf = load_scene(args.scene)
    M = len(mi)
    steps = args.steps or (M if HAVE_NUMBA else min(M, 1000))
    world, bbox = world_and_bbox(local, pose, N, V)
    name = f"Numba {numba.__version__}" if HAVE_NUMBA else f"Python thuần {sys.version.split()[0]}"

    if HAVE_NUMBA:
        local_a, mi_a, mf_a = np.array(local), np.array(mi, np.int64), np.array(mf)
        world_a, bbox_a, pose_a = np.array(world), np.array(bbox), np.array(pose)
        # chạy nháp để Numba biên dịch (không tính giờ)
        run(local_a, world_a.copy(), bbox_a.copy(), pose_a.copy(), mi_a, mf_a, 10, N, V, L, W, gap, np.empty(2 * V))
        args_run = (local_a, world_a, bbox_a, pose_a, mi_a, mf_a)
        cand = np.empty(2 * V)
    else:
        args_run = (local, world, bbox, pose, mi, mf)
        cand = [0.0] * (2 * V)

    t = time.perf_counter()
    acc, narrow = run(*args_run, steps, N, V, L, W, gap, cand)
    dt = time.perf_counter() - t
    pose_end = args_run[3]
    checksum = sum(pose_end[k] for k in range(3 * N))
    print(f"[{name}] 1 luồng: {steps} bước trong {dt:.3f} s = {dt / steps * 1e6:.2f} µs/bước"
          f" -> quy ra {M} bước: {dt / steps * M:.3f} s")
    print(f"  nhận {acc}/{steps} bước, {narrow} lần kiểm tra chi tiết, checksum {checksum:.6f}")

    if HAVE_NUMBA and args.threads > 1:
        R = args.threads
        run_replicas(local_a, world_a, bbox_a, pose_a, mi_a, mf_a, 10, N, V, L, W, gap, R)  # biên dịch
        t = time.perf_counter()
        run_replicas(local_a, np.array(world), np.array(bbox), np.array(pose), mi_a, mf_a, steps, N, V, L, W, gap, R)
        dt2 = time.perf_counter() - t
        print(f"[{name}] {R} luồng: {R} x {steps} bước trong {dt2:.3f} s = "
              f"{R * steps / dt2:,.0f} bước/s (1 luồng: {steps / dt:,.0f} bước/s, tăng {dt * R / dt2:.1f}x)")


if __name__ == "__main__":
    main()
