"""Spike S2: 500 polygons x 20 vertices, 10000 moves; each move checks min vertex-edge distance vs all others (bbox filter)."""
import math, time, numpy as np
from numba import njit

@njit(cache=True)
def seg_d2(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    c = dx * dx + dy * dy
    t = 0.0 if c == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / c))
    ex, ey = px - (ax + t * dx), py - (ay + t * dy)
    return ex * ex + ey * ey

@njit(cache=True)
def poly_d2(P, Q):
    best = 1e300
    n, m = P.shape[0], Q.shape[0]
    for i in range(n):
        for j in range(m):
            d = seg_d2(P[i, 0], P[i, 1], Q[j, 0], Q[j, 1], Q[(j + 1) % m, 0], Q[(j + 1) % m, 1])
            if d < best: best = d
            d = seg_d2(Q[j, 0], Q[j, 1], P[i, 0], P[i, 1], P[(i + 1) % n, 0], P[(i + 1) % n, 1])
            if d < best: best = d
    return best

@njit(cache=True)
def run(polys, steps, seed):
    np.random.seed(seed)
    N = polys.shape[0]
    hits = 0
    bb = np.empty((N, 4))
    for j in range(N):
        bb[j, 0] = polys[j, :, 0].min(); bb[j, 1] = polys[j, :, 1].min(); bb[j, 2] = polys[j, :, 0].max(); bb[j, 3] = polys[j, :, 1].max()
    for s in range(steps):
        k = np.random.randint(N)
        dx, dy = np.random.uniform(-5, 5), np.random.uniform(-5, 5)
        polys[k, :, 0] += dx; polys[k, :, 1] += dy
        bb[k, 0] = polys[k, :, 0].min(); bb[k, 1] = polys[k, :, 1].min(); bb[k, 2] = polys[k, :, 0].max(); bb[k, 3] = polys[k, :, 1].max()
        x0 = bb[k, 0] - 1; x1 = bb[k, 2] + 1; y0 = bb[k, 1] - 1; y1 = bb[k, 3] + 1
        for j in range(N):
            if j == k: continue
            if bb[j, 2] < x0 or bb[j, 0] > x1 or bb[j, 3] < y0 or bb[j, 1] > y1:
                continue
            if poly_d2(polys[k], polys[j]) < 1.0: hits += 1
    return hits

rng = np.random.default_rng(1)
N, V = 500, 20
polys = np.zeros((N, V, 2))
for i in range(N):
    cx, cy = (i % 50) * 120.0, (i // 50) * 150.0
    a = np.linspace(0, 2 * np.pi, V, endpoint=False)
    r = 50 * rng.uniform(0.6, 1.0, V)
    polys[i, :, 0] = cx + r * np.cos(a); polys[i, :, 1] = cy + r * np.sin(a)
run(polys.copy(), 10, 0)
t = time.time(); h = run(polys.copy(), 10000, 0); dt = time.time() - t
print(f"numba: {dt*1000:.1f} ms hits={h}")
