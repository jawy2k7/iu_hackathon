"""Mô hình nhẹ đoán chiều dài sơ đồ theo cách ghép cỡ, để lọc hàng trăm cách ghép trước khi xếp thật.

Mặc định bật. Biến môi trường KH_ML đổi được: 1 = cây đã học, 2 = công thức ba số, 0 = tắt.

Vì sao cần: mô hình đường thẳng của `tron_co.py` (dài = a + tổng b[cỡ] × số bộ) cho mọi cách ghép cùng tổng số lớp một giá
như nhau khi phải cắt đúng số lượng, nên nó không biết nên trộn cỡ nào với cỡ nào. Ở đây:
1. Cây quyết định (LightGBM, học trên sơ đồ xếp thật của các đơn train, xuất ra JSON) đoán độ phủ từ hình học của rập.
2. `HieuChinh` chỉnh lại theo các sơ đồ đã đo của chính đơn đang làm.
3. `tim` giữ các mức số lớp của một kế hoạch, đổi cách chia bộ giữa các sơ đồ sao cho tổng vải đoán được là ít nhất.
Lúc chạy chỉ cần Python thường và numpy (đi kèm OR-Tools), không cần LightGBM. Mọi sơ đồ được chọn vẫn xếp thật và kiểm như cũ.
"""
from __future__ import annotations

import json
import math
import random
import time
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

Vec = tuple[int, ...]
LON = 0.12   # mảnh lớn: diện tích từ 12% mảnh lớn nhất, giống lõi xếp
O_DAY = 5.0  # bước lưới khổ vải khi đoán cách chồng hàng (mm)
FILE = Path(__file__).with_name("doan_dai.json")


def _dt(v: Sequence[Sequence[float]]) -> float:
    return abs(sum(v[i - 1][0] * v[i][1] - v[i][0] * v[i - 1][1] for i in range(len(v)))) / 2


def _bao(v: Sequence[Sequence[float]]) -> float:
    """Diện tích bao lồi."""
    p = sorted((a[0], a[1]) for a in v)

    def nua(p: list[tuple[float, float]]) -> list[tuple[float, float]]:
        r: list[tuple[float, float]] = []
        for q in p:
            while len(r) > 1 and (r[-1][0] - r[-2][0]) * (q[1] - r[-2][1]) - (r[-1][1] - r[-2][1]) * (q[0] - r[-2][0]) <= 0:
                r.pop()
            r.append(q)
        return r[:-1]
    return _dt(nua(p) + nua(p[::-1]))


def _bien(v: Sequence[Sequence[float]], n: int = 32) -> tuple[list[float], list[float]]:
    """Biên trên và biên dưới của mảnh ở n cột đều nhau."""
    x0, x1 = min(p[0] for p in v), max(p[0] for p in v)
    tren, duoi = [], []
    for k in range(n):
        x = x0 + (k + 0.5) * (x1 - x0) / n
        y = []
        for i in range(len(v)):
            (a, b), (d, e) = v[i - 1], v[i]
            if (a <= x) != (d <= x):
                y.append(b + (e - b) * (x - a) / (d - a))
        tren.append(max(y) if y else 0.0)
        duoi.append(min(y) if y else 0.0)
    return tren, duoi


def _buoc_hang(tren: list[float], duoi: list[float], lat: bool) -> float:
    """Hai hàng cùng loại mảnh cách nhau bao nhiêu khi chồng khít nhất; lat: được xen kẽ mảnh quay đầu 180 độ."""
    n = len(tren)

    def cach(u: list[float], d: list[float]) -> float:  # mảnh có biên dưới d nằm trên mảnh có biên trên u, được lệch ngang tới 1/4 mảnh
        return min(max(u[i] - d[i - k] for i in range(max(0, k), min(n, n + k))) for k in range(-n // 4, n // 4 + 1))

    ra = cach(tren, duoi)
    if lat:
        t2, d2 = [-y for y in reversed(duoi)], [-y for y in reversed(tren)]
        ra = min(ra, (cach(tren, d2) + cach(t2, duoi)) / 2)
    return max(ra, 0.0)


# Tên các đặc trưng, đúng thứ tự `Don.x` trả về. Đổi ở đây thì phải học lại mô hình.
TEN = ["huong", "dai_dt", "so_bo", "so_manh", "so_co", "entropy", "co_lon_nhat", "nho_dt", "rat_nho_dt", "lap_khung", "lap_day", "loi",
       "max_day", "max_dai", "day_tb", "dai_tb", "dai_rong", "du_1", "le_khong", "dai_tham", "du_tham", "so_lon", "lon_moi_cot", "lech_day",
       "chu_vi", "co_dung", "bo_le", "tong_le", "cot_le", "so_hang", "le_dai", "phu_1", "lech_bo", "co_nho_nhat",
       "khit_tb", "khit_day", "le_khit", "dai_khit", "du_khit", "du_khit_1",
       "loi", "log_tg"]  # loi: 1 = lõi xếp hiện nay; log_tg: log2(giây × luồng) của lượt xếp cần đoán


class Don:
    """Rập của một đơn; `x(v)` là đặc trưng của sơ đồ gồm v[s] bộ mỗi cỡ (khoảng 0,2 ms)."""

    def __init__(self, sizes: Sequence[Mapping[str, Any]], W: float, huong: str) -> None:
        self.W, self.huong = W, {"mot_chieu": 0, "moi_bo": 1, "manh_180": 2, "tu_do": 3}[huong]
        m: list[list[tuple[float, ...]]] = []  # theo cỡ: (dt, rộng theo x, cao theo y, bề dày, chu vi, dt bao lồi, số lượng, bước hàng khít nhất)
        for s in sizes:
            r: list[tuple[float, ...]] = []
            for p in s["pieces"]:
                if "radius" in p:
                    R = p["radius"]
                    r.append((math.pi * R * R, 2 * R, 2 * R, 2 * R, 2 * math.pi * R, math.pi * R * R, p["quantity"], 2 * R))
                else:
                    v = p["vertices"]
                    xs, ys = [q[0] for q in v], [q[1] for q in v]
                    cv = sum(math.hypot(v[i][0] - v[i - 1][0], v[i][1] - v[i - 1][1]) for i in range(len(v)))
                    tren, duoi = _bien(v)
                    r.append((_dt(v), max(xs) - min(xs), max(ys) - min(ys), max(a - b for a, b in zip(tren, duoi)), cv, _bao(v), p["quantity"],
                              _buoc_hang(tren, duoi, huong != "mot_chieu")))
            m.append(r)
        self.A = [sum(p[0] * p[6] for p in r) for r in m]
        am = max(p[0] for r in m for p in r)
        self.o = int(W / O_DAY)
        self.tong: list[tuple[float, ...]] = []            # các tổng theo một bộ của từng cỡ, cộng tuyến tính theo số bộ
        self.lon: list[tuple[float, float]] = []           # bề dày và chiều dài lớn nhất của mảnh lớn
        self.hang: list[list[tuple[int, float, float]]] = []  # (bề dày theo ô, chiều dài một bộ phải trải, chiều dài một mảnh)
        self.khit: list[list[tuple[int, float, float]]] = []  # như trên, bề dày là bước hàng khít nhất
        for r in m:
            L = [p for p in r if p[0] >= LON * am] or [max(r)]
            du = phu = du_k = 0.0
            hang, khit = [], []
            for a, w, _, t, _, _, q, b in L:
                k = max(1, int((W + 1) // (t + 1)))
                du += a * q * (1 - min(1.0, k * (t + 1) / W))
                phu += a * q * min(1.0, k * a / (w * W))
                hang.append((min(self.o, max(1, round((t + 1) / O_DAY))), w * q, w))
                khit.append((min(self.o, max(1, round((b + 1) / O_DAY))), w * q, w))
                k = 1 + max(0, int((W - t) // (b + 1)))  # hàng đầu cao bằng cả mảnh, mỗi hàng sau thêm một bước
                du_k += a * q * (1 - (t + (k - 1) * (b + 1)) / W)
            self.tong.append((
                sum(p[0] * p[6] for p in r), sum(p[6] for p in r), sum(p[4] * p[6] for p in r), sum(p[5] * p[6] for p in r),
                sum(p[0] * p[6] for p in r if p[0] < 0.02 * am), sum(p[0] * p[6] for p in L), sum(p[6] for p in L),
                sum(p[1] * p[2] * p[6] for p in L), sum(p[1] * p[3] * p[6] for p in L), sum(p[3] * p[0] * p[6] for p in L),
                sum(p[1] * p[0] * p[6] for p in L), sum(p[3] ** 2 * p[0] * p[6] for p in L), du, phu,
                sum(p[7] * p[0] * p[6] for p in L), du_k))
            self.lon.append((max(p[3] for p in L), max(p[1] for p in L)))
            self.hang.append(hang)
            self.khit.append(khit)
        self.nho: dict[Vec, list[float]] = {}
        self.log_tg: Callable[[Vec], float] = lambda v: 1.5  # lượt xếp cần đoán chạy bao lâu, `chay.py` đặt lại theo thời gian của đơn

    def dt(self, v: Vec) -> float:
        return sum(n * a for n, a in zip(v, self.A))

    def x(self, v: Vec) -> list[float]:
        if v not in self.nho:
            self.nho[v] = [*self._x(v), 1.0, self.log_tg(v)]
        return self.nho[v]

    def _chong(self, v: Vec, cac_hang: list[list[tuple[int, float, float]]]) -> tuple[float, float]:
        """Chồng hàng tham lam: mỗi cột lấy tập bề dày lấp khổ khít nhất từ các mảnh lớn còn lại. Trả về (chiều dài, tổng ô thừa × dài)."""
        con: dict[int, list[float]] = {}
        for n, hang in zip(v, cac_hang):
            if n:
                for h, w, w1 in hang:
                    a = con.setdefault(h, [0.0, 0.0])
                    a[0] += w * n
                    a[1] = max(a[1], w1)
        o, tran = self.o, (1 << (self.o + 1)) - 1
        dai = thua = 0.0
        for _ in range(12):
            if not con:
                break
            m, muc, vat = 1, [1], []  # m: tập tổng bề dày đạt được, dạng bit
            for h in sorted(con, key=lambda h: (-con[h][0], h)):
                for _ in range(min(o // h, max(1, int(con[h][0] / con[h][1] + 0.999)))):
                    m2 = m | (m << h) & tran
                    if m2 == m:
                        break
                    muc.append(m2)
                    vat.append(h)
                    m = m2
            t = day = m.bit_length() - 1
            dem: dict[int, int] = {}
            k = len(vat)
            while t:
                k -= 1
                if not muc[k] >> t & 1:
                    dem[vat[k]] = dem.get(vat[k], 0) + 1
                    t -= vat[k]
            buoc = min(con[h][0] / c for h, c in dem.items())
            dai += buoc
            thua += buoc * (o - day)
            for h, c in dem.items():
                con[h][0] -= buoc * c
                if con[h][0] < 1:
                    del con[h]
        return dai + sum(a[0] * h for h, a in con.items()) / o, thua

    def _x(self, v: Vec) -> list[float]:
        W = self.W
        dt, sm, cv, loi, rat_nho, dl, nl, khung, day, a_t, a_w, a_t2, du, phu, a_b, du_k = (
            sum(n * t[k] for n, t in zip(v, self.tong) if n) for k in range(16))
        co = [(n * a / dt, a, n) for n, a in zip(v, self.A) if n]
        L, bo = dt / W, sum(v)
        tb_bo = dt / bo
        day_tb, dai_tb = a_t / dl, a_w / dl
        dai, thua = self._chong(v, self.hang)
        dai2, thua2 = self._chong(v, self.khit)
        khit = a_b / dl
        so_hang = W / day_tb
        mx = [x for n, x in zip(v, self.lon) if n]
        return [self.huong, math.log(L / W), math.log(bo), math.log(sm), len(co), -sum(c * math.log(c) for c, _, _ in co), max(co)[0],
                1 - dl / dt, rat_nho / dt, dl / khung, dl / day, dt / loi, max(x[0] for x in mx) / W, max(x[1] for x in mx) / W,
                day_tb / W, dai_tb / W, dai_tb / day_tb, du / dl, so_hang % 1.0, dai / L, thua / dai / self.o, math.log(nl), nl * dai_tb / L,
                math.sqrt(max(0.0, a_t2 / dl - day_tb ** 2)) / day_tb, cv / dt, len(co) / len(self.A), sum(n % 2 for n in v) / bo, bo % 2,
                nl / max(1.0, int(so_hang)) % 1.0, so_hang, L / dai_tb % 1.0, phu / dl,
                math.sqrt(sum(n * (a - tb_bo) ** 2 for _, a, n in co) / bo) / tb_bo, min(co)[0],
                khit / W, khit / day_tb, (W - day_tb) / (khit + 1) % 1.0, dai2 / L, thua2 / dai2 / self.o, du_k / dl]


class Cay:
    """Cây LightGBM đã xuất ra JSON."""

    def __init__(self, d: Mapping[str, Any]) -> None:
        if d["ten"] != TEN:
            raise ValueError("mô hình học trên bộ đặc trưng khác")
        self.cay, self.sai = d["cay"], d["sai"]  # sai: độ lệch chuẩn còn lại trong một đơn, tính bằng điểm độ phủ

    def __call__(self, x: Sequence[float]) -> float:
        y = 0.0
        for dt, ng, tr, ph, la in self.cay:
            k = 0
            while k >= 0:
                k = tr[k] if x[dt[k]] <= ng[k] else ph[k]
            y += la[~k]
        return y


class CongThuc:
    """Công thức ba số khớp trên cùng dữ liệu, thay cho cây (KH_ML=2): để đo xem cây học được thêm bao nhiêu."""

    sai = 1.2
    SD = (3.0, 1.0, 1.5, 1.0)

    def __call__(self, x: Sequence[float]) -> float:
        return 82.93 + (1.72 if x[0] else 0.0) - 4.10 * (min(3.0, math.exp(-x[1])) - 0.4)


def doc_mo_hinh(f: Path = FILE) -> Cay:
    return Cay(json.loads(f.read_text(encoding="utf-8")))


class HieuChinh:
    """Độ phủ (%) = cây(v) + a + Σ b[cỡ] × tỉ lệ cỡ + c × (khổ / dài): hồi quy có tiên nghiệm quanh 0 trên các sơ đồ đã đo của đơn."""

    SD = (1.5, 0.4, 0.5, 0.8)  # độ lệch chuẩn tiên nghiệm của a, b, c và của một lần đo, tính bằng điểm độ phủ

    def __init__(self, don: Don, cay: Callable[[Sequence[float]], float], mau: Mapping[Vec, float], nho: dict[Vec, float] | None = None) -> None:
        import numpy as np
        self.np, self.don, self.cay, self.sai = np, don, cay, getattr(cay, "sai", 0.7)
        self.g = nho if nho is not None else {}
        sd_a, sd_b, sd_c, nhieu = getattr(cay, "SD", self.SD)
        self.sd = np.array([sd_a] + [sd_b] * len(don.A) + [sd_c])
        F = np.array([self.f(v) for v in mau]).reshape(len(mau), len(self.sd)) * self.sd
        r = np.array([100 * don.dt(v) / don.W / d - self.goc(v) for v, d in mau.items()])
        self.P = np.linalg.inv(F.T @ F / nhieu ** 2 + np.eye(len(self.sd)))
        self.w = self.P @ (F.T @ r) / nhieu ** 2 * self.sd

    def goc(self, v: Vec) -> float:
        if v not in self.g:
            self.g[v] = self.cay(self.don.x(v))
        return self.g[v]

    def f(self, v: Vec) -> list[float]:
        t = self.don.dt(v)
        return [1.0] + [n * a / t for n, a in zip(v, self.don.A)] + [min(3.0, self.don.W * self.don.W / t) - 0.4]

    def phu(self, v: Vec) -> float:
        return max(20.0, min(99.0, self.goc(v) + float(self.w @ self.np.array(self.f(v)))))

    def __call__(self, v: Vec) -> float:
        """Chiều dài đoán được (mm)."""
        return self.don.dt(v) / self.don.W / self.phu(v) * 100

    def thanh_thang(self, mh: Any, quanh: Sequence[Vec], D: float) -> None:
        """Thay hệ số của mô hình đường thẳng `mh` (tron_co.MoHinhDai) bằng đường thẳng khớp mô hình này quanh các sơ đồ dài gần hết bàn."""
        rd, S, may = random.Random(1), len(self.don.A), dict[Vec, float]()
        goc = [v for v in quanh if sum(v)] or [tuple(1 for _ in range(S))]
        for _ in range(60):
            u = list(rd.choice(goc))
            for _ in range(rd.randint(0, 3)):
                u[rd.randrange(S)] += rd.choice((-1, 1))
            u = [max(0, n) for n in u]
            while sum(u) and self.don.dt(tuple(u)) / self.don.W / 0.84 > 1.02 * D:
                u[rd.choice([s for s in range(S) if u[s]])] -= 1
            while self.don.dt(tuple(u)) / self.don.W / 0.84 < 0.75 * D:
                u[rd.randrange(S)] += 1
            may[tuple(u)] = self(tuple(u))
        np = self.np
        F, y = np.array([[1.0, *v] for v in may]), np.array(list(may.values()))
        x0 = np.array([mh.a, *mh.b])
        sd = np.array([200.0] + [0.05 * b for b in mh.b])
        nh = 0.004 * float(y.mean())
        Fs = F * sd / nh
        z = np.linalg.solve(Fs.T @ Fs + np.eye(S + 1), Fs.T @ ((y - F @ x0) / nh))
        x = x0 + sd * z
        mh.a = max(0.0, float(x[0]))
        mh.b = [max(a / self.don.W, float(b)) for a, b in zip(self.don.A, x[1:])]


def cach_chia(q: int, tren: int, ps: Sequence[int], tran: Sequence[int], rd: random.Random, nhieu: int = 600) -> list[tuple[int, ...]]:
    """Mọi (n1..nJ) với q ≤ Σ n·p ≤ tren, n ≤ tran; nhiều quá thì lấy ngẫu nhiên khoảng `nhieu` cách."""
    # toi[j]: bit t bằng 1 khi các sơ đồ từ j trở đi cắt được đúng t cái. Nhờ đó không đi vào nhánh cụt: khi phải cắt đúng số đặt
    # (tren = q) mà số lớp lẻ, dò mù có thể mất hàng phút.
    du = tren - q
    toi = [1] * (len(ps) + 1)
    for j in reversed(range(len(ps))):
        toi[j] = 0
        for n in range(min(tran[j], tren // ps[j]) + 1):
            toi[j] |= toi[j + 1] << (n * ps[j])
    ra: list[tuple[int, ...]] = []

    def di(j: int, con: int, ns: tuple[int, ...]) -> None:
        """con: còn phải cắt ít nhất chừng này, âm là đã cắt dư."""
        if len(ra) >= nhieu:
            return
        if j == len(ps):
            ra.append(ns)
            return
        ds = list(range(min(tran[j], (con + du) // ps[j]) + 1))
        rd.shuffle(ds)
        for n in ds:
            sau = con - n * ps[j]
            if toi[j + 1] >> max(0, sau) & ((1 << (sau + du - max(0, sau) + 1)) - 1):
                di(j + 1, sau, ns + (n,))

    di(0, q, ())
    return ra


def tim(hc: HieuChinh, kh: Sequence[tuple[Vec, int]], Q: Sequence[int], tren: Sequence[int], D: float, e: float, max_bo: int,
        that: Mapping[Vec, float], cam: Mapping[Vec, float], giay: float, lac_quan: float = 0.0, hat: int = 1,
        nhieu: int = 12) -> list[tuple[float, list[tuple[Vec, int]]]]:
    """Giữ nguyên số lớp từng sơ đồ của `kh`, đổi cách chia bộ giữa các sơ đồ để tổng vải đoán được ít nhất.

    that: chiều dài đã đo; cam: sơ đồ đã đo mà dài quá bàn; lac_quan: bớt chừng này phần chiều dài cho sơ đồ chưa đo.
    Trả về vài kế hoạch khác nhau rẻ nhất, mỗi cái kèm số mm vải (chưa tính tiền cắt).
    """
    ps = [p for _, p in kh]
    J, S, het = len(ps), len(Q), time.monotonic() + giay
    rd = random.Random(hat)
    bo_ban = [max(1, int(1.05 * D * hc.don.W * 0.95 / a)) for a in hc.don.A]
    R = [cach_chia(Q[s], tren[s], ps, [min(max_bo, bo_ban[s])] * J, rd) for s in range(S)]
    for s in range(S):
        r = tuple(v[s] for v, _ in kh)
        if r not in R[s]:
            R[s].append(r)
    nho: dict[Vec, float] = {}

    def gia(v: Vec) -> float:
        """mm vải một lớp, cộng phạt khi dài quá bàn."""
        if v not in nho:
            if not any(v):
                nho[v] = 0.0
            elif sum(v) > max_bo or v in cam:
                nho[v] = 10 * D
            else:
                d = that[v] if v in that else hc(v) * (1 - lac_quan)
                nho[v] = d + e + (20 * (d - D) + 0.02 * D if d > D else 0.0)
        return nho[v]

    r = [tuple(v[s] for v, _ in kh) for s in range(S)]
    vs = [v for v, _ in kh]
    c = sum(p * gia(v) for v, p in zip(vs, ps))
    tot: dict[tuple[Vec, ...], float] = {tuple(vs): c}
    doi = [s for s in range(S) if len(R[s]) > 1]
    if not doi:
        return [(c, list(kh))]
    nong, lanh, k, t0 = 4e-3 * c, 2e-4 * c, 0, time.monotonic()
    nhiet = nong
    while True:
        k += 1
        if k % 16 == 0:
            t = time.monotonic()
            if t >= het:
                break
            nhiet = nong * (lanh / nong) ** min(1.0, (t - t0) / max(1e-6, het - t0))
        moi = r[:]
        for s in rd.sample(doi, min(len(doi), 1 if rd.random() < 0.35 else 2 if rd.random() < 0.8 else 3)):
            moi[s] = rd.choice(R[s])
        if moi == r:
            continue
        v2 = [tuple(moi[s][j] for s in range(S)) for j in range(J)]
        c2 = sum(p * gia(v) for v, p in zip(v2, ps))
        if c2 <= c or rd.random() < math.exp((c - c2) / nhiet):
            r, vs, c = moi, v2, c2
            if len(tot) < 4000 or c < max(tot.values()):
                tot[tuple(vs)] = c
    ra = sorted((x, [(v, p) for v, p in zip(vs, ps) if any(v)]) for vs, x in tot.items())
    return ra[:nhieu]
