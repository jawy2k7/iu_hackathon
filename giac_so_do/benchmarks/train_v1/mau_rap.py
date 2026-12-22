"""Thư viện hình mảnh rập sinh bằng công thức (không dùng dữ liệu bên ngoài, giấy phép sạch).

Mỗi hàm `hinh_*` trả về đa giác đơn, ngược chiều kim đồng hồ, chuẩn hóa trong hộp [0,1]x[0,1].
`dung_hinh` co giãn theo (rộng, cao) mm, dời về gốc, làm tròn 3 chữ số, bỏ đỉnh trùng/quá gần.
Mảnh trái/phải là hai hình riêng (tham số `guong`), đúng quy ước của đề: không bao giờ phải lật mảnh.

Chạy thử:  python -m benchmarks.train_v1.mau_rap   (in số đỉnh, diện tích của từng hình mẫu)
"""
from __future__ import annotations

import math
import random
from typing import Callable, Sequence

import numpy as np

Diem = tuple[float, float]


# ----------------------------------------------------------------- công cụ đường cong
def bezier(p0: Diem, p1: Diem, p2: Diem, p3: Diem, n: int) -> list[Diem]:
    """n điểm trên đường Bezier bậc 3, bỏ điểm đầu (để nối đường không bị trùng đỉnh)."""
    out = []
    for i in range(1, n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def duong(start: Diem, *doan: tuple, n: int = 8) -> list[Diem]:
    """Nối các đoạn: ('l', p) đoạn thẳng, ('c', c1, c2, p) đường cong Bezier. Trả về mọi đỉnh gồm điểm đầu."""
    pts = [start]
    cur = start
    for d in doan:
        if d[0] == "l":
            pts.append(d[1])
            cur = d[1]
        else:
            pts.extend(bezier(cur, d[1], d[2], d[3], n))
            cur = d[3]
    return pts


def dien_tich_co_dau(v: Sequence[Diem]) -> float:
    """Diện tích có dấu (dương = ngược chiều kim đồng hồ)."""
    return 0.5 * sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))


def la_da_giac_don(v: Sequence[Diem], eps: float = 1e-9) -> bool:
    """Đa giác đơn: hai cạnh không kề nhau không chạm nhau; hai cạnh kề không gập ngược lên nhau."""
    p = np.asarray(v, dtype=float)
    n = len(p)
    if n < 3:
        return False
    a, b = p, np.roll(p, -1, axis=0)

    def cross(o, u, w):
        return (u[..., 0] - o[..., 0]) * (w[..., 1] - o[..., 1]) - (u[..., 1] - o[..., 1]) * (w[..., 0] - o[..., 0])

    ia, ib = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    chon = (ib > ia + 1) & ~((ia == 0) & (ib == n - 1))
    ia, ib = ia[chon], ib[chon]
    if len(ia):
        A, B, C, D = a[ia], b[ia], a[ib], b[ib]
        o1, o2, o3, o4 = cross(A, B, C), cross(A, B, D), cross(C, D, A), cross(C, D, B)
        giao = (o1 * o2 <= eps) & (o3 * o4 <= eps)
        # cạnh song song, thẳng hàng nhưng tách rời không tính là giao
        thang = (np.abs(o1) <= eps) & (np.abs(o2) <= eps)
        if thang.any():
            d = B - A
            dd = (d * d).sum(1)
            t0 = ((C - A) * d).sum(1) / np.where(dd == 0, 1, dd)
            t1 = ((D - A) * d).sum(1) / np.where(dd == 0, 1, dd)
            tach = (np.maximum(t0, t1) < 0) | (np.minimum(t0, t1) > 1)
            giao &= ~(thang & tach)
        if giao.any():
            return False
    # hai cạnh kề gập ngược (góc 0°): cross = 0 và tích vô hướng < 0
    e1, e2 = b - a, np.roll(b, -1, axis=0) - np.roll(a, -1, axis=0)
    gap = (np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) <= eps) & ((e1 * e2).sum(1) < 0)
    return not gap.any()


def be_rong_nho_nhat(v: Sequence[Diem]) -> float:
    """Bề rộng nhỏ nhất của đa giác khi xoay (compa quay trên bao lồi); mảnh phải có giá trị này <= W mới vừa vải."""
    pts = sorted(set(map(tuple, v)))
    if len(pts) < 3:
        return 0.0

    def cr(o, a, c):
        return (a[0] - o[0]) * (c[1] - o[1]) - (a[1] - o[1]) * (c[0] - o[0])

    lo: list[Diem] = []
    up: list[Diem] = []
    for q in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(pts):
        while len(up) >= 2 and cr(up[-2], up[-1], q) <= 0:
            up.pop()
        up.append(q)
    h = np.asarray(lo[:-1] + up[:-1])
    best = math.inf
    for i in range(len(h)):
        d = h[(i + 1) % len(h)] - h[i]
        ln = math.hypot(*d)
        if ln == 0:
            continue
        u = d / ln
        w = np.abs((h[:, 0] - h[i, 0]) * u[1] - (h[:, 1] - h[i, 1]) * u[0])
        best = min(best, float(w.max()))
    return best


# ----------------------------------------------------------------- hình chuẩn hóa [0,1]^2
def hinh_chu_nhat(r: random.Random, **_) -> list[Diem]:
    return [(0, 0), (1, 0), (1, 1), (0, 1)]


def hinh_dai(r: random.Random, **_) -> list[Diem]:
    """Dải dài (cạp quần, nẹp, dây): hai đầu vát nhẹ."""
    v = r.uniform(0.0, 0.06)
    return [(0, v), (v / 2, 0), (1 - v / 2, 0), (1, v), (1, 1 - v), (1 - v / 2, 1), (v / 2, 1), (0, 1 - v)]


def hinh_hinh_thang(r: random.Random, **_) -> list[Diem]:
    t = r.uniform(0.55, 0.9)
    o = (1 - t) / 2
    return [(0, 0), (1, 0), (1 - o, 1), (o, 1)]


def hinh_ong_quan(r: random.Random, truoc: bool = True, dung: float = 0.72, lai: float = 0.52, **_) -> list[Diem]:
    """Thân quần đứng: lai ở y=0, cạp ở y=1, sườn bên trái, mũi đũng nhô ra bên phải.

    `dung`: độ cao đũng so với cả chiều dài (quần dài ~0,72; quần short ~0,42). `lai`: bề rộng lai.
    Thân sau có mũi đũng dài hơn và cạp nghiêng hơn thân trước.
    """
    cy = dung + r.uniform(-0.02, 0.02)
    lw = lai * r.uniform(0.92, 1.08)
    x0 = r.uniform(0.16, 0.22) * (1 - max(0.0, lai - 0.52) * 1.6)
    eo = r.uniform(0.76, 0.81) if truoc else r.uniform(0.62, 0.68)     # đầu đường đũng ở cạp
    mui = r.uniform(0.82, 0.86) if truoc else r.uniform(0.74, 0.79)    # điểm lõm nhất của đường đũng
    y_eo = 0.975 if truoc else 1.0
    cao = 1 - cy
    return duong((x0, 0), ("l", (x0 + lw, 0)),
                 ("c", (x0 + lw + 0.02, cy * 0.4), (0.90, cy * 0.8), (1.0, cy)),
                 ("c", (mui + 0.04, cy + 0.02 * cao), (mui - 0.03, cy + 0.25 * cao), (eo, y_eo)),
                 ("l", (0.09, 1.0 if truoc else 0.955)),
                 ("c", (0.02, cy + 0.6 * cao), (0.0, cy + 0.3 * cao), (0.02, cy * 0.92)),
                 ("c", (0.06, cy * 0.6), (x0 - 0.02, cy * 0.3), (x0, 0)), n=8)


def hinh_yoke(r: random.Random, **_) -> list[Diem]:
    """Ke lưng (yoke): dải cong chữ V ở cạnh dưới."""
    return duong((0, 1), ("l", (0, 0.4)), ("c", (0.3, 0.2), (0.4, 0.0), (0.5, 0.0)), ("c", (0.6, 0.0), (0.7, 0.2), (1, 0.4)),
              ("l", (1, 1)), n=5)


def hinh_tui_d(r: random.Random, **_) -> list[Diem]:
    """Túi lót hình chữ D: cạnh trên thẳng, đáy cong."""
    k = r.uniform(0.35, 0.6)
    return duong((0, 1), ("l", (0, k)), ("c", (0, 0.1), (0.3, 0), (0.55, 0)), ("c", (0.85, 0), (1, 0.15), (1, k)),
                 ("l", (1, 1)), n=6)


def hinh_tui_nhon(r: random.Random, **_) -> list[Diem]:
    """Túi ốp ngũ giác (đáy nhọn hoặc cong)."""
    p = r.uniform(0.15, 0.4)
    return [(0, 1), (0, p), (0.5, 0), (1, p), (1, 1)]


def hinh_tay(r: random.Random, **_) -> list[Diem]:
    """Tay áo: nắp tay (đỉnh vòm) trên, cửa tay hẹp ở dưới; lệch nhẹ hai bên."""
    cuff = r.uniform(0.6, 0.85)
    c0 = (1 - cuff) / 2
    a = r.uniform(0.04, 0.12)
    v = duong((c0, 0), ("l", (c0 + cuff, 0)), ("c", (1 - 0.02, 0.35), (1.0, 0.6), (1 - a, 0.75)),
              ("c", (0.85, 0.95), (0.65, 1.0), (0.48, 1.0)), ("c", (0.25, 1.0), (0.08, 0.9), (a, 0.72)),
              ("c", (0.0, 0.6), (0.02, 0.35), (c0, 0)), n=6)
    return v


def hinh_than_truoc(r: random.Random, nua: bool = True, **_) -> list[Diem]:
    """Thân trước áo: cổ khoét, vai xuôi, nách cong lõm. `nua`: nửa thân (áo sơ mi có nẹp), nếu không thì đối xứng cả thân."""
    sh = r.uniform(0.82, 0.93)  # vị trí vai
    neck = r.uniform(0.2, 0.34)
    nd = r.uniform(0.82, 0.9)   # độ sâu cổ (chiều cao điểm cổ)
    ar = r.uniform(0.55, 0.7)   # chiều cao nách
    ax = r.uniform(0.84, 0.92)  # độ lõm nách
    hem = r.uniform(0.0, 0.03)
    if nua:
        v = duong((0, 0), ("l", (0.97, 0.0 + hem)), ("c", (1.0, 0.25), (1.0, ar - 0.2), (1.0, ar - 0.08)),
                  ("c", (ax, ar), (ax - 0.02, ar + 0.1), (ax + 0.02, sh - 0.02)), ("l", (0.6, 1.0)),
                  ("c", (0.45, 0.98), (0.0, 0.98 - 0.03), (0.0, nd)), n=7)
    else:
        v = duong((0.0, 0.0), ("l", (1.0, hem)), ("c", (1.02, 0.25), (1.0, ar - 0.2), (1.0, ar - 0.08)),
                  ("c", (ax - 0.02, ar), (ax - 0.05, ar + 0.12), (ax, sh)), ("l", (0.78 + 0.0, 0.99)),
                  ("c", (0.72, 0.92), (0.62, 0.78 - neck / 2), (0.5, 0.78 - neck / 2)),
                  ("c", (0.38, 0.78 - neck / 2), (0.28, 0.92), (0.22, 0.99)), ("l", (1 - ax, sh)),
                  ("c", (1 - ax + 0.05, ar + 0.12), (1 - ax + 0.02, ar), (0.0, ar - 0.08)),
                  ("c", (0.0, ar - 0.2), (-0.02, 0.25), (0.0, 0.0)), n=7)
    return v


def hinh_than_sau(r: random.Random, **_) -> list[Diem]:
    """Thân sau áo đối xứng, cổ nông."""
    sh = r.uniform(0.9, 0.97)
    ar = r.uniform(0.55, 0.7)
    ax = r.uniform(0.86, 0.93)
    return duong((0.0, 0.0), ("l", (1.0, 0.0)), ("c", (1.02, 0.25), (1.0, ar - 0.2), (1.0, ar - 0.08)),
                 ("c", (ax - 0.02, ar), (ax - 0.05, ar + 0.12), (ax, sh)), ("l", (0.75, 0.995)),
                 ("c", (0.65, 1.0), (0.58, 0.97), (0.5, 0.97)), ("c", (0.42, 0.97), (0.35, 1.0), (0.25, 0.995)),
                 ("l", (1 - ax, sh)), ("c", (1 - ax + 0.05, ar + 0.12), (1 - ax + 0.02, ar), (0.0, ar - 0.08)),
                 ("c", (0.0, ar - 0.2), (-0.02, 0.25), (0.0, 0.0)), n=7)


def hinh_co_ao(r: random.Random, **_) -> list[Diem]:
    """Cổ áo sơ mi: hai mũi nhọn, cạnh trên cong."""
    d = r.uniform(0.35, 0.55)
    return duong((0.0, 0.45), ("c", (0.1, 0.1), (0.3, 0.0), (0.5, 0.0)), ("c", (0.7, 0.0), (0.9, 0.1), (1.0, 0.45)),
                 ("l", (0.97, 1.0)), ("c", (0.8, 1 - d / 3), (0.65, 0.5 + d / 2), (0.5, 0.5 + d / 2)),
                 ("c", (0.35, 0.5 + d / 2), (0.2, 1 - d / 3), (0.03, 1.0)), n=6)


def hinh_chan_co(r: random.Random, **_) -> list[Diem]:
    """Chân cổ / dải cong."""
    k = r.uniform(0.06, 0.15)
    return duong((0.0, 0.0), ("c", (0.3, k), (0.7, k), (1.0, 0.0)), ("l", (1.0, 0.7)),
                 ("c", (0.7, 0.7 + k), (0.3, 0.7 + k), (0.0, 0.7)), n=7)


def hinh_mu(r: random.Random, **_) -> list[Diem]:
    """Mũ hoodie: nửa vòm."""
    return duong((0.0, 0.0), ("l", (1.0, 0.0)), ("c", (1.0, 0.55), (0.95, 0.98), (0.55, 1.0)),
                 ("c", (0.3, 1.0), (0.05, 0.85), (0.0, 0.55)), n=8)


def hinh_vay(r: random.Random, **_) -> list[Diem]:
    """Múi váy chữ A: đáy rộng, eo hẹp, đường cong nhẹ hai bên."""
    t = r.uniform(0.35, 0.6)
    o = (1 - t) / 2
    return duong((0.0, 0.0), ("l", (1.0, 0.0)), ("c", (1 - o * 0.2, 0.3), (1 - o * 0.9, 0.7), (1 - o, 1.0)),
                 ("l", (o, 1.0)), ("c", (o * 0.9, 0.7), (o * 0.2, 0.3), (0.0, 0.0)), n=5)


def hinh_nap_tui(r: random.Random, **_) -> list[Diem]:
    """Nắp túi: chữ nhật đáy nhọn hoặc bo."""
    p = r.uniform(0.15, 0.3)
    return [(0, 1), (0, p), (0.5, 0), (1, p), (1, 1)] if r.random() < 0.5 else \
        duong((0, 1), ("l", (0, 0.3)), ("c", (0, 0.05), (0.2, 0), (0.5, 0)), ("c", (0.8, 0), (1, 0.05), (1, 0.3)), ("l", (1, 1)), n=4)


def hinh_nep_cong(r: random.Random, **_) -> list[Diem]:
    """Dải cong (nẹp viền, lót cổ): cung tròn dày."""
    k = r.uniform(0.2, 0.45)
    return duong((0, 0.35), ("c", (0.25, 1.0), (0.75, 1.0), (1, 0.35)), ("l", (1, 0.0 + 0.0)),
                 ("c", (0.75, 0.65 - k), (0.25, 0.65 - k), (0, 0.0)), n=8)


def hinh_chu_l(r: random.Random, **_) -> list[Diem]:
    """Mảnh chữ L (lõm), dùng cho mảnh keo/mếch kiểu khối."""
    t = r.uniform(0.3, 0.5)
    return [(0, 0), (1, 0), (1, t), (t, t), (t, 1), (0, 1)]


def hinh_chu_t(r: random.Random, **_) -> list[Diem]:
    t = r.uniform(0.3, 0.45)
    a, b = (1 - t) / 2, (1 + t) / 2
    return [(a, 0), (b, 0), (b, 1 - t), (1, 1 - t), (1, 1), (0, 1), (0, 1 - t), (a, 1 - t)]


def hinh_sao(r: random.Random, k: int = 5, **_) -> list[Diem]:
    ri = r.uniform(0.35, 0.55)
    return [(0.5 + 0.5 * (1 if i % 2 == 0 else ri) * math.cos(math.pi * i / k),
             0.5 + 0.5 * (1 if i % 2 == 0 else ri) * math.sin(math.pi * i / k)) for i in range(2 * k)]


def hinh_ellip(r: random.Random, n: int = 24, **_) -> list[Diem]:
    return [(0.5 + 0.5 * math.cos(2 * math.pi * i / n), 0.5 + 0.5 * math.sin(2 * math.pi * i / n)) for i in range(n)]


def hinh_da_giac_ngau_nhien(r: random.Random, n: int = 40, **_) -> list[Diem]:
    """Hình sao ngẫu nhiên (bán kính đổi dần theo góc): luôn là đa giác đơn, có thể rất lõm."""
    ks = [r.uniform(0.3, 1.0) for _ in range(6)]
    pts = []
    for i in range(n):
        th = 2 * math.pi * i / n
        rad = 0.5 * (0.6 + 0.4 * (ks[0] * math.cos(th) + ks[1] * math.sin(2 * th) + ks[2] * math.cos(3 * th) +
                                  ks[3] * math.sin(5 * th) * 0.3) / 2.5)
        pts.append((0.5 + rad * math.cos(th), 0.5 + rad * math.sin(th)))
    return pts


HINH: dict[str, Callable[..., list[Diem]]] = {
    "chu_nhat": hinh_chu_nhat, "dai": hinh_dai, "hinh_thang": hinh_hinh_thang,
    "ong_truoc": lambda r, **k: hinh_ong_quan(r, truoc=True, **k),
    "ong_sau": lambda r, **k: hinh_ong_quan(r, truoc=False, **k),
    "yoke": hinh_yoke, "tui_d": hinh_tui_d, "tui_nhon": hinh_tui_nhon, "tay": hinh_tay,
    "than_truoc_nua": lambda r, **k: hinh_than_truoc(r, nua=True, **k),
    "than_truoc": lambda r, **k: hinh_than_truoc(r, nua=False, **k),
    "than_sau": hinh_than_sau, "co_ao": hinh_co_ao, "chan_co": hinh_chan_co, "mu": hinh_mu, "vay": hinh_vay,
    "nap_tui": hinh_nap_tui, "nep_cong": hinh_nep_cong, "chu_l": hinh_chu_l, "chu_t": hinh_chu_t,
    "sao": hinh_sao, "ellip": hinh_ellip, "ngau_nhien": hinh_da_giac_ngau_nhien,
}


def dung_hinh(ten: str, rong: float, cao: float, r: random.Random, guong: bool = False,
              xoay_90: bool = False, **tham_so) -> list[Diem]:
    """Hình `ten` co giãn tới (rong x cao) mm. Trả về đỉnh ngược chiều kim đồng hồ, làm tròn 3 chữ số, bám gốc (0,0).

    `guong=True` lật gương hình mẫu (mảnh trái/phải là hai loại riêng). `xoay_90` đổi trục (mảnh nằm ngang).
    Hình không bao giờ tự cắt: nếu làm tròn gây lỗi thì thử lại với số chữ số thập phân cao hơn.
    """
    v = HINH[ten](r, **tham_so)
    if guong:
        v = [(1 - x, y) for x, y in v][::-1]
    xs, ys = [p[0] for p in v], [p[1] for p in v]
    x0, y0 = min(xs), min(ys)
    dx, dy = (max(xs) - x0) or 1.0, (max(ys) - y0) or 1.0
    v = [((x - x0) / dx * rong, (y - y0) / dy * cao) for x, y in v]
    if xoay_90:
        v = [(cao - y, x) for x, y in v]
    if dien_tich_co_dau(v) < 0:
        v = v[::-1]
    for nd in (3, 4, 5, 6):
        w: list[Diem] = []
        for x, y in v:
            q = (round(x, nd), round(y, nd))
            if not w or math.dist(q, w[-1]) >= 0.5:
                w.append(q)
        while len(w) > 3 and math.dist(w[0], w[-1]) < 0.5:
            w.pop()
        if len(w) >= 3 and dien_tich_co_dau(w) > 0 and la_da_giac_don(w):
            return w
    raise ValueError(f"hình {ten} {rong}x{cao} không thành đa giác đơn")


if __name__ == "__main__":
    rng = random.Random(1)
    for ten in HINH:
        v = dung_hinh(ten, 300, 500, rng)
        print(f"{ten:16} {len(v):3} đỉnh  diện tích {dien_tich_co_dau(v):10.0f}  bề rộng min {be_rong_nho_nhat(v):7.1f}")
