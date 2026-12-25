"""Hình học đa giác tối thiểu, chỉ dùng thư viện chuẩn (thay shapely, vì shapely kèm GEOS LGPL-2.1)."""
from __future__ import annotations

import math
from typing import Sequence

Diem = tuple[float, float]
DaGiac = tuple[Diem, ...]


def dien_tich_co_dau(pts: Sequence[Diem]) -> float:
    """Diện tích theo công thức dây giày; dương nếu đỉnh đi ngược chiều kim đồng hồ.

    >>> dien_tich_co_dau([(0, 0), (4, 0), (4, 3)])
    6.0
    """
    s = 0.0
    for i, (x0, y0) in enumerate(pts):
        x1, y1 = pts[(i + 1) % len(pts)]
        s += x0 * y1 - x1 * y0
    return s / 2


def dien_tich(pts: Sequence[Diem]) -> float:
    """Diện tích (không dấu)."""
    return abs(dien_tich_co_dau(pts))


def _cos_sin(goc_do: float) -> tuple[float, float]:
    """cos, sin của góc (độ); 0/90/180/270 ra số đúng tuyệt đối, tránh nhiễu 1e-16."""
    g = goc_do % 360.0
    bang = {0.0: (1.0, 0.0), 90.0: (0.0, 1.0), 180.0: (-1.0, 0.0), 270.0: (0.0, -1.0)}
    if g in bang:
        return bang[g]
    r = math.radians(g)
    return math.cos(r), math.sin(r)


def xoay(pts: Sequence[Diem], goc_do: float, tam: Diem = (0.0, 0.0)) -> DaGiac:
    """Xoay ngược chiều kim đồng hồ quanh `tam`.

    Ví dụ trong đề: R1 xoay 90° quanh (30, 40) rồi đặt tâm xoay ở (140, 30):
    >>> r1 = [(0, 0), (60, 0), (60, 80), (0, 80)]
    >>> doi(xoay(r1, 90, (30, 40)), 140 - 30, 30 - 40)
    ((180.0, 0.0), (180.0, 60.0), (100.0, 60.0), (100.0, 0.0))
    """
    c, s = _cos_sin(goc_do)
    cx, cy = tam
    return tuple((cx + c * (x - cx) - s * (y - cy), cy + s * (x - cx) + c * (y - cy)) for x, y in pts)


def doi(pts: Sequence[Diem], dx: float, dy: float) -> DaGiac:
    """Dời đa giác."""
    return tuple((x + dx, y + dy) for x, y in pts)


def phong(pts: Sequence[Diem], k: float) -> DaGiac:
    """Phóng đều theo hai trục quanh gốc tọa độ."""
    return tuple((x * k, y * k) for x, y in pts)


def phong_xy(pts: Sequence[Diem], kx: float, ky: float) -> DaGiac:
    """Phóng riêng theo từng trục quanh gốc tọa độ (bù độ co vải).

    >>> phong_xy([(1, 2), (3, 4)], 2, 0.5)
    ((2, 1.0), (6, 2.0))
    """
    if not (0 < kx < math.inf and 0 < ky < math.inf):
        raise ValueError(f"Hệ số phóng phải dương: kx={kx}, ky={ky}")
    return tuple((x * kx, y * ky) for x, y in pts)


def lat_doc(pts: Sequence[Diem]) -> DaGiac:
    """Lật gương qua trục x (y -> -y), giữ canh sợi nằm dọc trục x.

    >>> lat_doc([(1, 2), (3, 4)])
    ((1, -2), (3, -4))
    """
    return tuple((x, -y) for x, y in pts)


def hop_bao(pts: Sequence[Diem]) -> tuple[float, float, float, float]:
    """(x nhỏ nhất, y nhỏ nhất, x lớn nhất, y lớn nhất)."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def ve_goc(pts: Sequence[Diem]) -> DaGiac:
    """Dời cho góc dưới trái của hộp bao về (0, 0)."""
    x0, y0, _, _ = hop_bao(pts)
    return doi(pts, -x0, -y0)


def lam_sach(pts: Sequence[Sequence[float]], tol: float = 1e-9) -> DaGiac:
    """Bỏ đỉnh trùng liên tiếp và đỉnh cuối trùng đỉnh đầu (đường kín của DXF lặp lại điểm đầu).

    >>> lam_sach([(0, 0), (1, 0), (1, 0), (1, 1), (0, 0)])
    ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0))
    """
    ra: list[Diem] = []
    for p in pts:
        q = (float(p[0]), float(p[1]))
        if not ra or math.dist(q, ra[-1]) > tol:
            ra.append(q)
    while len(ra) > 1 and math.dist(ra[0], ra[-1]) <= tol:
        ra.pop()
    return tuple(ra)


def _cat_nhau(a: Diem, b: Diem, c: Diem, d: Diem) -> bool:
    """Đoạn ab và cd có điểm chung (kể cả chạm)."""
    def huong(p: Diem, q: Diem, r: Diem) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    def tren_doan(p: Diem, q: Diem, r: Diem) -> bool:
        return min(p[0], q[0]) <= r[0] <= max(p[0], q[0]) and min(p[1], q[1]) <= r[1] <= max(p[1], q[1])

    d1, d2, d3, d4 = huong(c, d, a), huong(c, d, b), huong(a, b, c), huong(a, b, d)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and d1 and d2 and d3 and d4:
        return True
    return ((d1 == 0 and tren_doan(c, d, a)) or (d2 == 0 and tren_doan(c, d, b))
            or (d3 == 0 and tren_doan(a, b, c)) or (d4 == 0 and tren_doan(a, b, d)))


def tu_cat(pts: Sequence[Diem]) -> bool:
    """Đa giác có hai cạnh không kề nhau cắt hoặc chạm nhau (không phải đa giác đơn).

    >>> tu_cat([(0, 0), (2, 0), (2, 2), (0, 2)])
    False
    >>> tu_cat([(0, 0), (2, 2), (2, 0), (0, 2)])
    True
    """
    n = len(pts)
    if n < 3:
        return True
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue  # hai cạnh kề nhau qua đỉnh 0
            if _cat_nhau(a, b, pts[j], pts[(j + 1) % n]):
                return True
    return False


def _cach_doan(p: Diem, a: Diem, b: Diem) -> float:
    """Khoảng cách từ điểm p tới đoạn ab."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    dai2 = dx * dx + dy * dy
    t = 0.0 if dai2 == 0 else min(1.0, max(0.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / dai2))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def _nam_trong(p: Diem, pts: Sequence[Diem]) -> bool:
    """Điểm p nằm trong đa giác (đếm số lần tia ngang cắt biên)."""
    x, y = p
    trong = False
    for i, (x0, y0) in enumerate(pts):
        x1, y1 = pts[(i + 1) % len(pts)]
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            trong = not trong
    return trong


def _bao_cach(ngoai: DaGiac, trong: DaGiac, d: float) -> bool:
    """`ngoai` là đa giác đơn, chứa trọn `trong`, và hai biên cách nhau >= d (sai số 1e-7).

    Đủ để kết luận mọi điểm cách `trong` dưới d đều nằm trong `ngoai`.
    """
    if tu_cat(ngoai) or not _nam_trong(trong[0], ngoai):
        return False
    for i, a in enumerate(ngoai):
        b = ngoai[(i + 1) % len(ngoai)]
        x0, x1 = min(a[0], b[0]) - d, max(a[0], b[0]) + d
        y0, y1 = min(a[1], b[1]) - d, max(a[1], b[1]) + d
        for j, p in enumerate(trong):
            q = trong[(j + 1) % len(trong)]
            if max(p[0], q[0]) < x0 or min(p[0], q[0]) > x1 or max(p[1], q[1]) < y0 or min(p[1], q[1]) > y1:
                continue  # hai hộp bao đã cách nhau hơn d
            if _cat_nhau(a, b, p, q):
                return False
            if min(_cach_doan(a, p, q), _cach_doan(b, p, q), _cach_doan(p, a, b), _cach_doan(q, a, b)) < d - 1e-7:
                return False
    return True


def _dich_canh(p: DaGiac, d: float) -> tuple[DaGiac, list[int]]:
    """Dời từng cạnh của `p` (ngược chiều kim đồng hồ) ra ngoài d rồi nối lại ở các đỉnh.

    Trả về (đa giác mới, các đỉnh lõm ở đầu những cạnh bị đảo chiều vì khe lõm hẹp hơn 2d).
    """
    n = len(p)
    huong = []  # vector đơn vị của cạnh i -> i+1; pháp tuyến ngoài là (y, -x)
    for i, (x0, y0) in enumerate(p):
        x1, y1 = p[(i + 1) % n]
        dai = math.hypot(x1 - x0, y1 - y0)
        huong.append(((x1 - x0) / dai, (y1 - y0) / dai))
    thay: list[list[Diem]] = []  # 1 hoặc 2 điểm mới thay cho mỗi đỉnh
    lom: list[bool] = []
    for i, (x, y) in enumerate(p):
        (ax, ay), (bx, by) = huong[i - 1], huong[i]
        cheo, cham = ax * by - ay * bx, ax * bx + ay * by
        lom.append(cheo < 0)
        if cheo >= 0 and 1 + cham < 0.5:
            # Góc nhọn dưới 60°: giao điểm hai cạnh xa hơn 2d, nên cắt vát bằng đường vuông góc
            # với phân giác, cách đỉnh gốc đúng d
            dai = math.hypot(ax - bx, ay - by)
            mx, my = (ax - bx) / dai, (ay - by) / dai
            cos_phi = ay * mx - ax * my
            t = math.sqrt((1 - cos_phi) / (1 + cos_phi))
            thay.append([(x + d * (mx + t * my), y + d * (my - t * mx)),
                         (x + d * (mx - t * my), y + d * (my + t * mx))])
        else:
            k = d / max(1 + cham, 1e-12)
            thay.append([(x + k * (ay + by), y - k * (ax + bx))])
    dao: set[int] = set()
    for i, (hx, hy) in enumerate(huong):
        j = (i + 1) % n
        (x0, y0), (x1, y1) = thay[i][-1], thay[j][0]
        if (x1 - x0) * hx + (y1 - y0) * hy <= 1e-9:
            dao |= {k for k in (i, j) if lom[k]}
    return tuple(q for nhom in thay for q in nhom), sorted(dao)


def _lap_dinh_lom(p: DaGiac, uu_tien: Sequence[int]) -> DaGiac:
    """Bỏ một đỉnh lõm, tức là lấp tam giác nằm ngoài đa giác: hình mới bao trọn hình cũ.

    Chọn tam giác nhỏ nhất không chứa đỉnh nào khác, xét các đỉnh `uu_tien` trước.
    """
    n = len(p)

    def cheo(a: Diem, b: Diem, c: Diem) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def trong(a: Diem, v: Diem, b: Diem, q: Diem) -> bool:  # tam giác a, v, b đi theo chiều kim đồng hồ
        return cheo(a, v, q) <= 0 and cheo(v, b, q) <= 0 and cheo(b, a, q) <= 0

    for nhom in (uu_tien, range(n)):
        chon: tuple[float, int] | None = None
        for i in nhom:
            a, v, b = p[i - 1], p[i], p[(i + 1) % n]
            s = cheo(a, v, b)
            if s >= 0 or (chon and -s >= chon[0]):
                continue
            if not any(trong(a, v, b, p[k]) for k in range(n) if k not in ((i - 1) % n, i, (i + 1) % n)):
                chon = (-s, i)
        if chon:
            return p[:chon[1]] + p[chon[1] + 1:]
    raise ValueError("Không nới được đa giác")


def noi_da_giac(pts: Sequence[Diem], d: float) -> DaGiac:
    """Nới đa giác đơn ra ngoài: mọi cạnh dời đúng d mm theo pháp tuyến ngoài, giữ chiều đỉnh.

    Hình mới luôn là đa giác đơn, chứa trọn hình gốc và biên cách hình gốc >= d. Đỉnh dưới 60° được cắt
    vát nên không nhô quá 2d. Khe lõm hẹp hơn 2d thì được lấp, vì phần nới của hai bên đã chạm nhau.

    >>> noi_da_giac([(0, 0), (10, 0), (10, 5), (0, 5)], 1)
    ((-1.0, -1.0), (11.0, -1.0), (11.0, 6.0), (-1.0, 6.0))
    """
    if not 0 < d < math.inf:
        raise ValueError(f"Khoảng nới phải dương: {d}")
    goc = lam_sach(pts)
    if tu_cat(goc) or dien_tich(goc) < 1e-9:
        raise ValueError("Chỉ nới được đa giác đơn có diện tích")
    nguoc = dien_tich_co_dau(goc) < 0
    if nguoc:
        goc = goc[::-1]
    p = goc
    while True:
        moi, dao = _dich_canh(p, d)
        if not dao and _bao_cach(moi, goc, d):
            return moi[::-1] if nguoc else moi
        p = _lap_dinh_lom(p, dao)


def trong_tam(pts: Sequence[Diem]) -> Diem:
    """Trọng tâm diện tích (để đặt nhãn).

    >>> trong_tam([(0, 0), (4, 0), (4, 2), (0, 2)])
    (2.0, 1.0)
    """
    a = dien_tich_co_dau(pts)
    if abs(a) < 1e-12:
        return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    cx = cy = 0.0
    for i, (x0, y0) in enumerate(pts):
        x1, y1 = pts[(i + 1) % len(pts)]
        k = x0 * y1 - x1 * y0
        cx += (x0 + x1) * k
        cy += (y0 + y1) * k
    return cx / (6 * a), cy / (6 * a)
