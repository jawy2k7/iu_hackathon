"""Chọn kế hoạch cắt: mỗi sơ đồ có mấy bộ từng cỡ, trải bao nhiêu lớp, để đủ đơn mà ít vải nhất.

Đầu vào chỉ là bảng "n bộ cỡ s dài bao nhiêu"; không gọi bộ xếp rập. Một sơ đồ nhiều cỡ dài bằng tổng các khối một
cỡ nối đuôi. Với mỗi số lần cắt k = 1..K, tìm kế hoạch ít vải nhất dùng không quá k lần cắt.

Cách tìm: với từng nhóm cỡ, dò tổng số lớp T từ nhỏ lên và thử mọi cách chia T cho 1–3 sơ đồ; cận dưới của lượng vải
là (vải tốt nhất có thể của từng cỡ) + T × (thừa hai đầu), nên dừng được khi cận không còn thấp hơn cái đang có. Sau đó
ghép các nhóm rời nhau, nhờ vậy có cả kế hoạch vài cỡ cắt chung, vài cỡ cắt riêng.
"""
from __future__ import annotations

import math
import time
from typing import Iterator

KHE = 1.001  # khe giữa hai khối nối đuôi (mm)
VO_CUNG = math.inf
KeHoach = list[tuple[tuple[int, ...], int]]  # [((số bộ từng cỡ), số lớp)]


class _HetGio(Exception):
    pass


def noi_duoi(dai: dict[int, float], tran: int) -> dict[int, tuple[float, list[int]]]:
    """{n: (chiều dài, [các khối])}: cách ngắn nhất để có n bộ khi nối đuôi các khối đã xếp."""
    tot: dict[int, tuple[float, list[int]]] = {0: (0.0, [])}
    for n in range(1, tran + 1):
        c = [(tot[n - k][0] + (KHE if n > k else 0) + d, tot[n - k][1] + [k]) for k, d in dai.items() if n - k in tot]
        if c:
            tot[n] = min(c)
    del tot[0]
    return tot


def chia_lop(p: int, max_lop: int, min_lop: int = 1, chan: bool = False) -> list[int] | None:
    """Chia p lớp thành ít lần trải nhất, các lần gần bằng nhau; None nếu không chia hợp luật được."""
    b = 2 if chan else 1
    if p < 1 or p % b or max_lop < b:
        return None
    q, tran = p // b, max_lop // b
    k = -(-q // tran)
    ra = [(q // k + (i < q % k)) * b for i in range(k)]
    return ra if ra[-1] >= min_lop else None


def _chia(T: int, k: int, lop: list[int], tran: int) -> Iterator[tuple[int, ...]]:
    """Mọi cách viết T = p1 + … + pk, tran ≥ p1 ≥ … ≥ pk, mỗi p có lop[p] > 0."""
    if k == 1:
        if 1 <= T <= tran and lop[T]:
            yield (T,)
        return
    for p in range(min(tran, T - k + 1), 0, -1):
        if p * k < T:
            return
        if lop[p]:
            for r in _chia(T - p, k - 1, lop, p):
                yield (p,) + r


def _cach_mot_co(f: dict[int, float], q: int, tren: int, ps: tuple[int, ...], gia: float, du: float,
                 het: float) -> list[tuple[float, tuple[int, ...]]]:
    """Các (vải dư, (n1..nk)) với q ≤ Σ n_j × p_j ≤ tren và vải dư so với mức tốt nhất nhỏ hơn du, tốt nhất đứng đầu."""
    ra = []
    cuoi = len(ps) - 1

    def di(j: int, con: int, vai: float, ns: tuple[int, ...]) -> None:
        if time.monotonic() > het:
            raise _HetGio
        p = ps[j]
        if j == cuoi:
            a = max(0, -(-con // p))
            for n in range(a, (con + tren - q) // p + 1):
                if n and n not in f:
                    continue
                v = vai + (p * f[n] if n else 0.0) - gia * q
                if v < du:
                    ra.append((v, ns + (n,)))
            return
        di(j + 1, con, vai, ns + (0,))
        for n, d in f.items():
            if n * p <= con + tren - q and vai + p * d + gia * max(0, con - n * p) - gia * q < du:
                di(j + 1, con - n * p, vai + p * d, ns + (n,))

    di(0, q, 0.0, ())
    ra.sort()
    return ra


def _nhom(f: list[dict[int, float]], Q: list[int], tren: list[int], D: float, lop: list[int], max_lop: int, e: float,
          max_bo: int, tot: list[tuple[float, KeHoach | None]], ds_loai: tuple[int, ...], het: float) -> None:
    """Dò các kế hoạch mà mọi sơ đồ dùng chung cho cả nhóm cỡ; cập nhật tot[k] = (vải, kế hoạch) tại chỗ."""
    S, K = len(Q), len(tot) - 1
    if any(not x for x in f):
        return
    gia = [min(d / n for n, d in x.items()) for x in f]
    nen = sum(g * q for g, q in zip(gia, Q))
    thu_tu = sorted(range(S), key=lambda s: -Q[s] * gia[s])
    pmax = max(tren)
    for T in range(max(1, math.ceil(nen / D - 1e-9)), max(ds_loai) * pmax + 1):
        kmin = -(-T // max_lop)
        if kmin > K:
            return
        can = nen + e * T
        if can >= tot[kmin][0]:
            return
        for loai in ds_loai:
            for ps in _chia(T, loai, lop, pmax):
                if time.monotonic() > het:
                    raise _HetGio
                ban = sum(lop[p] for p in ps)
                if ban > K or can >= tot[ban][0] - 1e-6:
                    continue
                lua = []
                for s in thu_tu:
                    lua.append(_cach_mot_co(f[s], Q[s], tren[s], ps, gia[s], tot[ban][0] - can, het))
                    if not lua[-1]:
                        break
                if not lua[-1]:
                    continue
                sau = [0.0] * (len(lua) + 1)
                for i in range(len(lua) - 1, -1, -1):
                    sau[i] = sau[i + 1] + lua[i][0][0]

                def di(i: int, du: float, dai: tuple[float, ...], bo: tuple[int, ...], chon: list[tuple[int, ...]]) -> None:
                    if time.monotonic() > het:
                        raise _HetGio
                    if i == len(lua):
                        if min(bo) == 0:
                            return
                        nguoc = dict(zip(thu_tu, chon))
                        kh = [(tuple(nguoc[s][j] for s in range(S)), ps[j]) for j in range(loai)]
                        for k in range(ban, K + 1):
                            if can + du < tot[k][0]:
                                tot[k] = (can + du, kh)
                        return
                    fs = f[thu_tu[i]]
                    for v, ns in lua[i]:
                        if can + du + v + sau[i + 1] >= tot[ban][0] - 1e-6:
                            return
                        d2 = tuple(d + (fs[n] if n else 0.0) for d, n in zip(dai, ns))
                        b2 = tuple(b + n for b, n in zip(bo, ns))
                        if max(d2) <= D + 1e-9 and max(b2) <= max_bo:
                            di(i + 1, du + v, d2, b2, chon + [ns])

                di(0, 0.0, (0.0,) * loai, (0,) * loai, [])


def chon(F: list[dict[int, float]], Q: list[int], tren: list[int], dai_ban: float, max_lop: int, dau_ban: float, K: int,
         max_bo: int, min_lop: int = 1, chan: bool = False, han: float = 3.0) -> list[tuple[float, KeHoach] | None]:
    """Trả về danh sách dài K + 1; phần tử k là (tổng vải mm, kế hoạch) ít vải nhất với ≤ k lần cắt, hoặc None.

    F[s] = {n bộ cỡ s: chiều dài}. Mỗi cỡ s được cắt từ Q[s] đến tren[s] bộ. Hết `han` giây thì trả cái tốt nhất đã thấy.
    """
    S = len(Q)
    e, D = dau_ban - KHE, dai_ban + KHE
    het_chung = time.monotonic() + han
    f = [{n: d + KHE for n, d in F[s].items() if d <= dai_ban and n <= min(max_bo, tren[s])} for s in range(S)]
    lop = [len(chia_lop(p, max_lop, min_lop, chan) or ()) for p in range(max(tren) + 1)]
    mlc = max_lop // 2 * 2 if chan else max_lop
    nhom = sorted(range(1, 1 << S), key=lambda m: (m.bit_count(), m))
    # chia giờ: từng cỡ 25%, nhóm đủ mọi cỡ 40%, các nhóm ở giữa phần còn lại. Quá 5 cỡ thì chỉ dò các nhóm cỡ liền
    # nhau và các cặp, những nhóm khác chỉ ghép từ nhóm nhỏ hơn
    lien = {((1 << n) - 1) << i for n in range(2, S) for i in range(S - n + 1)}
    do_giua = {m for m in nhom if 1 < m.bit_count() < S and (S <= 5 or m in lien or m.bit_count() == 2)}
    bang: dict[int, list[tuple[float, KeHoach | None]]] = {}
    for m in nhom:
        co = [s for s in range(S) if m >> s & 1]
        tot: list[tuple[float, KeHoach | None]] = [(VO_CUNG, None)] * (K + 1)
        thap = m & -m
        a = (m - 1) & m
        while a:  # ghép hai nhóm rời nhau; `thap` luôn ở phía a để không xét trùng
            if a & thap:
                x, y = bang[a], bang[m ^ a]
                for i in range(1, K):
                    if x[i][0] >= x[i - 1][0]:  # không bớt vải so với ít lần cắt hơn (kể cả vô cùng)
                        continue
                    for j in range(1, K - i + 1):
                        if y[j][0] < y[j - 1][0] and x[i][0] + y[j][0] < tot[i + j][0]:
                            tot[i + j] = (x[i][0] + y[j][0], _ghep_nhom(a, x[i][1], m ^ a, y[j][1], co))
            a = (a - 1) & m
        for k in range(1, K + 1):
            if tot[k - 1][0] <= tot[k][0]:
                tot[k] = tot[k - 1]
        gio = time.monotonic()
        if m == nhom[-1]:
            con = max(0.4 * han, het_chung - gio)
        elif len(co) == 1:
            con = 0.25 * han / S
        elif m in do_giua:
            con = max(0.0, (het_chung - 0.4 * han - gio) / len(do_giua))
            do_giua.remove(m)
        else:
            bang[m] = tot
            continue
        try:
            for ds_loai, phan in (((1, 2), 0.7), ((3,), 1.0)):  # 1–2 sơ đồ trước: nhanh, và làm cận tốt cho lượt 3 sơ đồ
                if ds_loai != (3,) or K >= 3:
                    _nhom([f[s] for s in co], [Q[s] for s in co], [tren[s] for s in co], D, lop, mlc, e, max_bo, tot,
                          ds_loai, gio + phan * con)
        except _HetGio:
            pass
        bang[m] = tot
    return [None if v == VO_CUNG else (v, kh) for v, kh in bang[nhom[-1]]]


def _ghep_nhom(a: int, x: KeHoach, b: int, y: KeHoach, co: list[int]) -> KeHoach:
    """Đổi kế hoạch của hai nhóm cỡ về vector theo nhóm lớn `co`."""
    ra = []
    for m, kh in ((a, x), (b, y)):
        trong = [s for s in co if m >> s & 1]
        for v, p in kh:
            d = dict(zip(trong, v))
            ra.append((tuple(d.get(s, 0) for s in co), p))
    return ra


def uoc_luong(mau: dict[int, float], A: float, W: float):
    """Từ {n: chiều dài đo được} trả về hàm ước lượng L(n) = a + b·n, với b không tốt hơn độ phủ 95%."""
    (n1, l1), *khac = sorted(mau.items())
    if not khac:
        return lambda n: l1 * n / n1
    n2, l2 = khac[-1]
    b = max((l2 - l1) / (n2 - n1), A / (0.95 * W))
    a = max(0.0, l2 - b * n2)
    return lambda n: a + b * n
