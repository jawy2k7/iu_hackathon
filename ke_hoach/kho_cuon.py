"""Kế hoạch cắt từ kho cuộn thật: mỗi cuộn có chiều dài và khổ riêng.

`cuon.py` chỉ chia lớp cho cuộn sau khi kế hoạch đã chốt, và coi mọi cuộn rộng như nhau. Ở đây chọn cùng lúc: cắt sơ đồ nào,
ở khổ nào, mấy lớp, và lớp nào lấy từ cuộn nào. Sơ đồ khổ W trải được trên mọi cuộn rộng từ W trở lên. Mỗi lớp lấy trọn từ một
cuộn (không nối vải), nên mỗi sản phẩm luôn cùng một cuộn, cùng tông màu.

Chi phí = vải trải + mẩu đầu cuộn ngắn hơn `giu_m` (coi như bỏ) + tiền mỗi lần cắt + 3 m cho mỗi cuộn mở dở phải cất lại kho
(đầu cuộn dài từ `giu_m` trở lên) + 0,2 m cho mỗi lần đưa lại lên bàn một cuộn đã mở. Cuộn chưa mở không tính tiền.

Cách giải, chỉ dùng các sơ đồ đã xếp thật nên chạy trong vài giây:
1. `_chon_nhom`: chọn sơ đồ và số lớp, coi vải mỗi khổ là một khối liền (bài toán nhỏ). Các sơ đồ dài gần bằng nhau thì đầu cuộn nào
   cũng thừa một khúc, nên lập thêm vài kế hoạch bắt buộc có đủ lớp của sơ đồ ngắn để trải trên các đầu cuộn đó.
2. `gan`: chia lớp của từng kế hoạch cho các cuộn, tính cả mẩu bỏ thật, giữ kế hoạch rẻ nhất.
3. `_chung`: kho ít cuộn thì cho đổi cả sơ đồ lẫn cuộn, bắt đầu từ kế hoạch tốt nhất ở bước 2.
Kho không đủ vải cho cả đơn thì tìm kế hoạch thiếu ít bộ nhất.
"""
from __future__ import annotations

import math
import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Mapping, NamedTuple, Sequence

from ke_hoach.chon import chia_lop
from ke_hoach.don import MAC_DINH, Cuon

try:
    from ortools.linear_solver import pywraplp
    from ortools.sat.python import cp_model
except ImportError:  # không có OR-Tools thì không có phần này
    cp_model = None

Vec = tuple[int, ...]
KHO_NHIEU = 3       # số khổ sơ đồ khác nhau nhiều nhất
LEN_LAI = 200       # mm vải quy đổi cho mỗi lần đưa lại lên bàn một cuộn đã mở: chừng 3 người trong 4 phút
LAN_CAN = 7         # nhiều cuộn hơn mức này thì chia cuộn bằng cách sửa dần
NGAN = 0.6          # sơ đồ không dài quá chừng này lần sơ đồ dài nhất thì coi là ngắn, trải được trên đầu cuộn
COT_CHUNG = 14      # bước chọn chung: chỉ khi không quá chừng ấy cuộn, và lấy chừng ấy sơ đồ
CAT_LAI = 3000      # mm vải quy đổi cho mỗi cuộn mở dở phải cất lại: đơn sau dùng nó sẽ lại thừa thêm một đầu cuộn
PHAT_THIEU = 100_000  # mm vải cho mỗi bộ thiếu: chỉ chịu thiếu khi kho không đủ vải


class Cot(NamedTuple):
    """Một sơ đồ đã xếp: số bộ từng cỡ, khổ, chiều dài (mm, chưa gồm thừa hai đầu)."""

    v: Vec
    kho_mm: float
    dai_mm: float


KeHoachKho = dict[tuple[Cot, int], int]  # (sơ đồ, số thứ tự cuộn) -> số lớp


def co_san() -> bool:
    """True nếu máy có OR-Tools."""
    return cp_model is not None


def chon_kho(cuon: Sequence[Cuon], nhieu: int = KHO_NHIEU) -> list[float]:
    """Các khổ nên lập sơ đồ, từ hẹp đến rộng: ít nhất `nhieu` mức sao cho diện tích biên bỏ đi nhỏ nhất. Luôn gồm khổ hẹp nhất."""
    muc = sorted({c.kho_mm for c in cuon})
    met = [sum(c.met for c in cuon if c.kho_mm == w) for w in muc]
    phi = lambda i, j: sum(met[k] * (muc[k] - muc[i]) for k in range(i, j))  # noqa: E731  các mức i..j-1 cắt theo khổ mức i
    tot: list[dict[int, tuple[float, list[float]]]] = [{} for _ in range(len(muc) + 1)]
    tot[0][0] = (0.0, [])
    for j in range(1, len(muc) + 1):
        for i in range(j):
            for n, (d, ds) in tot[i].items():
                if n < nhieu and (n + 1 not in tot[j] or d + phi(i, j) < tot[j][n + 1][0]):
                    tot[j][n + 1] = (d + phi(i, j), ds + [muc[i]])
    return min(tot[-1].values(), key=lambda x: (round(x[0], 6), len(x[1])))[1]


class ChonKho:
    """Giữ đơn và kho cuộn; `giai` chọn kế hoạch từ các sơ đồ đã xếp. `A`: diện tích rập một bộ của từng cỡ (mm²)."""

    def __init__(self, Q: Sequence[int], tren: Sequence[int], A: Sequence[float], cd: Mapping[str, Any], cuon: Sequence[Cuon],
                 giu_m: float = MAC_DINH["giu_m"], luong: int = 0) -> None:
        self.Q, self.tren, self.A, self.cd, self.cuon = list(Q), list(tren), list(A), cd, list(cuon)
        self.gia_cat, self.luong, self.giu = round(1000 * cd["gia_cat_m"]), luong, round(1000 * giu_m)
        self.L = [math.floor(1000 * c.met + 1e-6) for c in cuon]
        self.b2 = 2 if cd["lop_chan"] else 1
        self.e = cd["dau_ban_mm"]

    # ------------------------------------------------------------ tính tiền
    def dai(self, c: Cot) -> int:
        """Vải cho một lớp (gồm thừa hai đầu), làm tròn lên mm."""
        return math.ceil(c.dai_mm + self.e - 1e-6)

    def lan_cat(self, p: int) -> list[int]:
        """Số lớp của từng lần cắt khi cần tất cả p lớp."""
        return chia_lop(p, self.cd["max_lop"], self.cd["min_lop"], self.cd["lop_chan"]) or []

    def tong(self, kh: KeHoachKho) -> dict[str, float]:
        """Vải trải, mẩu bỏ, phần trả kho (mét), số lần cắt, số cuộn mở, số bộ thiếu và chi phí quy ra mét vải."""
        dung = [0] * len(self.L)
        for (c, r), n in kh.items():
            dung[r] += self.dai(c) * n
        con = [l - u for l, u in zip(self.L, dung) if u]
        ra = {"trai_m": sum(dung) / 1000, "bo_m": sum(c for c in con if c < self.giu) / 1000,
              "tra_m": sum(c for c in con if c >= self.giu) / 1000, "cuon_mo": len(con), "cuon_do": sum(c >= self.giu for c in con),
              "len_lai": len(kh) - len(con),
              "lan_cat": sum(len(self.lan_cat(p)) for p in so_lop(kh).values()), "thieu_bo": sum(self.thieu(kh))}
        cong = self.gia_cat * ra["lan_cat"] + CAT_LAI * ra["cuon_do"] + LEN_LAI * ra["len_lai"] + PHAT_THIEU * ra["thieu_bo"]
        return {**ra, "chi_phi_m": ra["trai_m"] + ra["bo_m"] + cong / 1000}

    def thieu(self, kh: KeHoachKho) -> list[int]:
        """Số bộ còn thiếu của từng cỡ."""
        lop = so_lop(kh)
        return [max(0, q - sum(c.v[s] * p for c, p in lop.items())) for s, q in enumerate(self.Q)]

    # ------------------------------------------------------------ các mô hình CP-SAT
    def _giai(self, m: Any, giay: float) -> Any:
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = max(0.2, giay)
        if self.luong:
            s.parameters.num_workers = self.luong
        return s if s.solve(m) in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None

    def loc(self, cot: Sequence[Cot]) -> list[Cot]:
        """Bỏ sơ đồ dài quá bàn, quá số bộ, không cuộn nào trải được, và sơ đồ thua hẳn: cùng số bộ mà đã có bản vừa ngắn vừa hẹp hơn."""
        D, ra = self.cd["dai_ban_mm"] - self.e, []
        for c in sorted(set(cot), key=lambda c: (c.v, c.dai_mm, c.kho_mm)):
            if (c.dai_mm <= D + 1e-6 and 0 < sum(c.v) <= self.cd["max_bo"]
                    and any(w.kho_mm >= c.kho_mm and l >= self.dai(c) for w, l in zip(self.cuon, self.L))
                    and all(n * max(self.b2, self.cd["min_lop"]) <= t for n, t in zip(c.v, self.tren) if n)
                    and not any(o.v == c.v and o.kho_mm <= c.kho_mm for o in ra)):
                ra.append(c)
        return ra

    def _khung(self, m: Any, cot: Sequence[Cot], lop: Sequence[Any], K: int, cho_thieu: bool) -> Any:
        """Đủ số lượng, lớp tối thiểu, tối đa, chẵn, số lần cắt. Trả về tiền cắt cộng tiền phạt thiếu bộ."""
        lan = [m.new_int_var(0, K, "") for _ in cot]
        for p, n in zip(lop, lan):
            q = m.new_int_var(0, K * (self.cd["max_lop"] // self.b2), "")
            m.add(p == self.b2 * q)
            m.add(q <= self.cd["max_lop"] // self.b2 * n)
            m.add(q >= max(1, -(-self.cd["min_lop"] // self.b2)) * n)
        m.add(sum(lan) <= K)
        phat: Any = 0
        for s, (q, t) in enumerate(zip(self.Q, self.tren)):
            cat = sum(c.v[s] * p for c, p in zip(cot, lop))
            hut = m.new_int_var(0, q if cho_thieu else 0, "")
            m.add(cat + hut >= q)
            m.add(cat <= t)
            phat += PHAT_THIEU * hut
        return self.gia_cat * sum(lan) + phat

    def _chon_nhom(self, cot: Sequence[Cot], giay: float, K: int, hao: float, cho_thieu: bool, ngan: int = 0) -> dict[Cot, int] | None:
        """Coi vải mỗi khổ là một khối liền; mỗi cuộn trừ trước `hao` lớp dài nhất cho phần đầu cuộn. `ngan`: số lớp sơ đồ ngắn ít nhất.

        Dùng SCIP: bài này nhỏ và gần như tuyến tính, SCIP một luồng chừng 1 giây là ra lời giải tối ưu, CP-SAT mọi luồng 4 giây chưa chắc.
        """
        m = pywraplp.Solver.CreateSolver("SCIP")
        m.SetTimeLimit(max(100, round(1000 * giay)))
        cd, d, e = self.cd, [self.dai(c) for c in cot], range(len(cot))
        q = [m.IntVar(0, max(self.tren) // self.b2, "") for _ in e]  # số lớp chia cho b2
        lan = [m.IntVar(0, K, "") for _ in e]
        for x, n in zip(q, lan):
            m.Add(x <= cd["max_lop"] // self.b2 * n)
            m.Add(x >= max(1, -(-cd["min_lop"] // self.b2)) * n)
        m.Add(sum(lan) <= K)
        hut = [m.IntVar(0, n if cho_thieu else 0, "") for n in self.Q]
        for s, h in enumerate(hut):
            cat = sum(self.b2 * c.v[s] * x for c, x in zip(cot, q) if c.v[s])
            m.Add(cat + h >= self.Q[s])
            m.Add(cat <= self.tren[s])
        hep = min(c.kho_mm for c in cot)
        for w in {c.kho_mm for c in cot}:  # sơ đồ khổ từ w trở lên chỉ nằm được trên cuộn rộng từ w trở lên
            h = hao if w == hep else max(hao, 0.5)  # đầu cuộn rộng lấp bằng sơ đồ ngắn khổ hẹp, nên trung bình mất nửa lớp
            co = sum(max(0, l - round(h * max(d))) for c, l in zip(self.cuon, self.L) if c.kho_mm >= w)
            m.Add(sum(self.b2 * d[i] / 1000 * q[i] for i in e if cot[i].kho_mm >= w) <= co / 1000)
        if ngan and any(x <= NGAN * max(d) for x in d):
            m.Add(sum(self.b2 * q[i] for i in e if d[i] <= NGAN * max(d)) >= ngan)
        m.Minimize(sum(self.b2 * d[i] / 1000 * q[i] for i in e) + self.gia_cat / 1000 * sum(lan) + PHAT_THIEU / 1000 * sum(hut))
        if m.Solve() not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
            return None
        lop = {c: self.b2 * round(x.solution_value()) for c, x in zip(cot, q) if round(x.solution_value())}
        cat = [sum(c.v[s] * p for c, p in lop.items()) for s in range(len(self.Q))]
        du = all(n <= t and (cho_thieu or n >= q) for n, t, q in zip(cat, self.tren, self.Q))  # tính lại bằng số nguyên
        return lop if du and all(self.lan_cat(p) for p in lop.values()) else None

    def _chung(self, cot: Sequence[Cot], giay: float, K: int, cho_thieu: bool = False, goi_y: KeHoachKho | None = None,
               co_dinh: Mapping[Cot, int] | None = None, sua: set[int] | None = None) -> KeHoachKho | None:
        """Chọn số lớp của từng sơ đồ trên từng cuộn. `co_dinh`: số lớp mỗi sơ đồ đã chốt, chỉ còn chia cuộn. `sua`: chỉ xếp lại các cuộn
        này, cuộn khác giữ như `goi_y`."""
        m = cp_model.CpModel()
        x: dict[tuple[Cot, int], Any] = {}
        tien: list[Any] = []
        for r, (w, l) in enumerate(zip(self.cuon, self.L)):
            if sua is not None and r not in sua:
                x.update({(c, q): n for (c, q), n in goi_y.items() if q == r})
                continue
            dung: Any = 0
            for c in cot:
                n = l // self.dai(c)
                if c.kho_mm > w.kho_mm or not n:
                    continue
                x[c, r] = m.new_int_var(0, n, "")
                co = m.new_bool_var("")
                m.add(x[c, r] <= n * co)
                tien.append(LEN_LAI * co)
                dung += self.dai(c) * x[c, r]
                if goi_y is not None:
                    m.add_hint(x[c, r], goi_y.get((c, r), 0))
                    m.add_hint(co, (c, r) in goi_y)
            if isinstance(dung, int):  # không sơ đồ nào trải được trên cuộn này
                continue
            mo, tra = m.new_bool_var(""), m.new_bool_var("")
            m.add(dung <= l * mo)
            m.add(l - dung >= self.giu).only_enforce_if(tra)
            bo = m.new_int_var(0, min(l, self.giu), "")  # mẩu đầu cuộn bỏ đi
            m.add(bo >= l - dung).only_enforce_if([mo, ~tra])
            tien += [dung, bo, CAT_LAI * tra, -LEN_LAI * mo]
        lop = [sum(x[c, r] for r in range(len(self.L)) if (c, r) in x) for c in cot]
        if co_dinh is None:
            tien.append(self._khung(m, cot, lop, K, cho_thieu))
        else:
            for c, p in zip(cot, lop):
                m.add(p == co_dinh[c])
        m.minimize(sum(tien))
        s = self._giai(m, giay)
        return {k: n for k, v in x.items() if (n := v if isinstance(v, int) else s.value(v))} if s else None

    # ------------------------------------------------------------ dùng từ ngoài
    def gan(self, lop: Mapping[Cot, int], giay: float, tu: KeHoachKho | None = None, thieu: bool = False) -> KeHoachKho | None:
        """Chia lớp của một kế hoạch đã chốt cho các cuộn, bỏ ít đầu cuộn nhất. None nếu không chia được. `tu`: cách chia đang có, để sửa tiếp.
        `thieu`: không đủ chỗ thì vẫn trả phần đã chia được.

        Ít cuộn thì giải thẳng. Nhiều cuộn thì xếp đầy từng cuộn, rồi sửa dần: mỗi lượt gỡ vài cuộn đang bỏ mẩu và vài cuộn ngẫu
        nhiên, xếp đầy lại theo thứ tự khác, giữ nếu không tệ hơn. Lớp chưa có chỗ thì treo lại, xếp cùng lượt sau. Mỗi lượt chừng một
        phần nghìn giây.
        """
        if len(self.L) <= LAN_CAN:
            return self._chung(list(lop), giay, 0, goi_y=tu, co_dinh=lop) or (self._bot(self._do_day(lop, random.Random(1))[0]) if thieu else None)
        het, R = time.monotonic() + giay, random.Random(1)
        kh, treo = (tu, {}) if tu else self._do_day(lop, R)
        theo: dict[int, dict[Cot, int]] = {r: {} for r in range(len(self.L))}
        for (c, r), n in kh.items():
            theo[r][c] = n
        bo = {r: self._mau(r, x) for r, x in theo.items()}
        nang = lambda ds: 2 * sum(self.dai(c) * n for c, n in ds.items())  # noqa: E731  lớp còn treo nặng gấp đôi mẩu bỏ
        du = 0.0002 * sum(self.dai(c) * p for c, p in lop.items())  # còn dưới 0,02% vải trải thì thôi
        while (treo or sum(bo.values()) > du) and time.monotonic() < het:
            phi = [r for r in bo if bo[r]]
            chi = R.sample(phi, min(len(phi), R.randint(1, 3)))
            chi += R.sample([r for r in theo if r not in chi], min(R.randint(1, 5), len(theo) - len(chi)))
            can = dict(treo)
            for r in chi:
                for c, n in theo[r].items():
                    can[c] = can.get(c, 0) + n
            moi, con = self._do_day(can, R, chi)
            thu: dict[int, dict[Cot, int]] = {r: {} for r in chi}
            for (c, r), n in moi.items():
                thu[r][c] = n
            if nang(con) + sum(self._mau(r, x) for r, x in thu.items()) <= nang(treo) + sum(bo[r] for r in chi):
                theo.update(thu)
                bo.update((r, self._mau(r, x)) for r, x in thu.items())
                treo = con
        kh = {(c, r): n for r, x in theo.items() for c, n in x.items()}
        return kh if not treo else self._bot(kh) if thieu else None

    def _bot(self, kh: KeHoachKho) -> KeHoachKho:
        """Gỡ bớt lớp cho tới khi số lớp của mọi sơ đồ chia được đúng luật (lớp chẵn, lớp tối thiểu)."""
        kh = dict(kh)
        for c, p in so_lop(kh).items():
            while p and not self.lan_cat(p):
                k = min((k for k in kh if k[0] == c), key=kh.get)
                kh[k], p = kh[k] - 1, p - 1
                if not kh[k]:
                    del kh[k]
        return kh

    def _mau(self, r: int, x: Mapping[Cot, int]) -> int:
        """Phần mất (mm) khi cuộn r trải các lớp x: mẩu phải bỏ hoặc công cất lại kho, cộng công lên lại cuộn. 0 nếu chưa mở."""
        con = self.L[r] - sum(self.dai(c) * n for c, n in x.items())
        return (con if con < self.giu else CAT_LAI) + LEN_LAI * (len(x) - 1) if x else 0

    def _do_day(self, lop: Mapping[Cot, int], R: random.Random, chi: Sequence[int] | None = None) -> tuple[KeHoachKho, dict[Cot, int]]:
        """Lần lượt từng cuộn trong `chi` (rộng trước, thứ tự ngẫu nhiên): lấy tập lớp dài nhất vừa cuộn. Trả cách xếp và các lớp chưa có chỗ.

        Bài toán cái túi giải bằng số nguyên lớn: bit thứ x bật nghĩa là ghép được đúng x cm.
        """
        con, ra, d = dict(lop), {}, {c: -(-self.dai(c) // 10) for c in lop}
        ds = sorted(range(len(self.L)) if chi is None else chi, key=lambda r: (-self.cuon[r].kho_mm, R.random()))
        for i, r in enumerate(ds):
            L, W = self.L[r] // 10, self.cuon[r].kho_mm
            co = [c for c, p in con.items() if p and c.kho_mm <= W and d[c] <= L]
            for w in sorted({c.kho_mm for c in co}, reverse=True):  # sơ đồ rộng sắp hết chỗ thì cuộn này chỉ dành cho chúng
                if sum(d[c] * p for c, p in con.items() if c.kho_mm >= w) > 0.95 * sum(self.L[q] // 10 for q in ds[i:] if self.cuon[q].kho_mm >= w):
                    co = [c for c in co if c.kho_mm >= w]
                    break
            R.shuffle(co)
            tam, dat, buoc = (1 << (L + 1)) - 1, 1, []
            for c in co:
                n, k = min(con[c], L // d[c]), 1
                while n > 0:
                    t = min(k, n)
                    buoc.append((c, t, dat))
                    dat |= (dat << (t * d[c])) & tam
                    n, k = n - t, 2 * k
            x = dat.bit_length() - 1
            for c, t, truoc in reversed(buoc):
                if not truoc >> x & 1:
                    x -= t * d[c]
                    con[c] -= t
                    ra[c, r] = ra.get((c, r), 0) + t
        return ra, {c: n for c, n in con.items() if n}

    def lan_luot(self, lop: Mapping[Cot, int]) -> KeHoachKho:
        """Mốc so sánh, cách làm không cần máy tính: cắt từng sơ đồ một, mỗi lớp lấy từ cuộn đầu tiên trong danh sách còn đủ dài và đủ
        rộng (kể cả đầu cuộn của sơ đồ trước), không nối vải. Hết cuộn mà chưa đủ lớp thì `thieu` sẽ khác 0."""
        con, ra = list(self.L), {}
        for c, p in lop.items():
            for r, w in enumerate(self.cuon):
                if n := min(p, con[r] // self.dai(c)) if w.kho_mm >= c.kho_mm else 0:
                    ra[c, r] = n
                    con[r] -= n * self.dai(c)
                    p -= n
        return ra

    def giai(self, cot: Sequence[Cot], giay: float = 10.0, cu: Sequence[KeHoachKho] = ()) -> KeHoachKho | None:
        """Kế hoạch rẻ nhất tìm được, {(sơ đồ, cuộn): số lớp}. Kho không đủ vải thì trả kế hoạch thiếu ít bộ nhất (xem `thieu`).

        `cu`: các kế hoạch đang có; kết quả không bao giờ đắt hơn chúng. None nếu không trải được gì.
        """
        cot = self.loc([*cot, *(c for kh in cu for c, _ in kh)])
        if not cot:
            return None
        return self._tim(cot, giay, list(cu), False) or self._tim(cot, giay, list(cu), True)

    def _tim(self, cot: list[Cot], giay: float, cu: list[KeHoachKho], cho_thieu: bool) -> KeHoachKho | None:
        han, K = time.monotonic() + giay, self.cd["max_lan_cat"]
        ung = [kh for kh in cu if cho_thieu or not any(self.thieu(kh))]
        tot = lambda: min(ung, key=self._gia, default=None)  # noqa: E731
        it = len(self.L) <= COT_CHUNG  # ít cuộn thì còn chọn chung cả sơ đồ lẫn cuộn ở dưới
        dau = self._chon_nhom(cot, 0.12 * giay, K, 0.0, cho_thieu)
        if not dau:
            return tot()  # vải liền khối còn không đủ thì chia cuộn cũng không đủ
        # số cuộn sẽ mở: mỗi cuộn để thừa chừng một đầu cuộn, nên thử vài mức số lớp sơ đồ ngắn quanh con số đó
        mo = len(self.L) * sum(self.dai(c) * p for c, p in dau.items()) / sum(self.L)
        muc = [(0.0, x * mo) for x in (0.4, 0.8, 1.2, 1.8, 2.5)] + [(0.06, mo), (0.2, 1.5 * mo)]  # hai mức cuối cho kho vừa khít
        with ThreadPoolExecutor(min(len(muc), self.luong or os.cpu_count() or 4)) as nhieu:
            ds = [dau, *nhieu.map(lambda x: self._chon_nhom(cot, 0.15 * giay, K, x[0], cho_thieu, max(1, round(x[1]))), muc)]
        nhom = [lop for i, lop in enumerate(ds) if lop and lop not in ds[:i]]
        cuoi, R = time.monotonic() + (0.25 if it else 0.4) * (han - time.monotonic()), random.Random(7)
        thu: list[tuple[float, dict[Cot, int], KeHoachKho]] = []
        for i, lop in enumerate(nhom):
            if not ung or self._gia_lop(lop) < self._gia(tot()):  # không thì dù không bỏ mẩu nào cũng không rẻ hơn kế hoạch đang có
                if g := self.gan(lop, 0.6 * max(0.1, cuoi - time.monotonic()) / (len(nhom) - i)):
                    thu.append((self._gia(g), lop, g))
        if cho_thieu and not ung and not thu:  # kế hoạch nào cũng không chia trọn được: lấy phần đã chia, bước sau bù dần cho đủ
            for lop in nhom[-2:]:
                if (g := self.gan(lop, 0.05 * giay, None, True)) and len(so_lop(g)) <= K:
                    ung.append(g)
        for i, (_, lop, g) in enumerate(sorted(thu, key=lambda x: x[0])[:2]):  # hai kế hoạch khá nhất được chia kỹ hơn
            ung.append(self.gan(lop, max(0.1, cuoi - time.monotonic()) / (2 - i), g) or g)
        if not it:
            return self._sua_dan(cot, han, cho_thieu, tot(), R) if ung else None
        # chọn chung: các sơ đồ vừa được chọn, thêm vài sơ đồ ngắn để lấp đầu cuộn và các sơ đồ khít nhất
        phi = lambda c: self.dai(c) * c.kho_mm / sum(n * a for n, a in zip(c.v, self.A))  # noqa: E731
        khit = sorted(cot, key=phi)
        ngan = [c for c in khit if self.dai(c) <= 0.5 * max(map(self.dai, cot))]
        dau = list(dict.fromkeys([c for c, _ in tot() or {}] + [c for lop in nhom for c in lop]))
        chon = list(dict.fromkeys(dau + ngan[:4] + khit))[:max(COT_CHUNG, len(dau))]
        if g := self._chung(chon, han - time.monotonic(), K, cho_thieu, tot()):
            ung.append(g)
        return tot()

    def _sua_dan(self, cot: list[Cot], han: float, cho_thieu: bool, kh: KeHoachKho, R: random.Random) -> KeHoachKho:
        """Sửa dần tới lúc `han`: mỗi lượt xếp lại 8 cuộn (ưu tiên cuộn đang bỏ mẩu), được đổi cả sơ đồ lẫn số lớp trên các cuộn đó."""
        while (con := han - time.monotonic()) > 0.2:
            co = list(so_lop(kh))
            co += [c for c in cot if c not in co and any(c.v == o.v for o in co)]
            khac = [c for c in cot if c not in co]
            theo: dict[int, dict[Cot, int]] = {}
            for (c, r), n in kh.items():
                theo.setdefault(r, {})[c] = n
            bo = [r for r, x in theo.items() if self._mau(r, x)]
            sua = set(R.sample(bo, min(4, len(bo))))
            sua |= set(R.sample([r for r in range(len(self.L)) if r not in sua], 8 - len(sua)))
            moi = self._chung(co + R.sample(khac, min(3, len(khac))), min(0.35, con), self.cd["max_lan_cat"], cho_thieu, kh, sua=sua)
            if moi and self._gia(moi) <= self._gia(kh):
                kh = moi
        return kh

    def _gia_lop(self, lop: Mapping[Cot, int]) -> float:
        """Chi phí (mét vải) của một kế hoạch chưa chia cuộn, coi như không bỏ mẩu nào."""
        thieu = sum(max(0, q - sum(c.v[s] * p for c, p in lop.items())) for s, q in enumerate(self.Q))
        return (sum(self.dai(c) * p for c, p in lop.items()) + self.gia_cat * sum(len(self.lan_cat(p)) for p in lop.values()) + PHAT_THIEU * thieu) / 1000

    def _gia(self, kh: KeHoachKho) -> float:
        return self.tong(kh)["chi_phi_m"]


def so_lop(kh: KeHoachKho) -> dict[Cot, int]:
    """Tổng số lớp của từng sơ đồ, theo thứ tự nên cắt: sơ đồ cắt nhiều bộ nhất đứng trước, sơ đồ ngắn (trải trên đầu cuộn) đứng cuối."""
    ra: dict[Cot, int] = {}
    for (c, _), n in kh.items():
        ra[c] = ra.get(c, 0) + n
    dai = max((c.dai_mm for c in ra), default=0)
    return dict(sorted(ra.items(), key=lambda x: (x[0].dai_mm <= NGAN * dai, -x[1] * sum(x[0].v), x[0])))


def doc_lai(ck: ChonKho, pa: Mapping[str, Any], theo_ma: Mapping[str, Cot], ten: Sequence[str]) -> KeHoachKho | None:
    """Kế hoạch từ phương án "kho" đã lưu, nếu đúng các cuộn này; None nếu cuộn đã khác hoặc sơ đồ không còn."""
    cot = {str(s["stt"]): theo_ma.get(s["id"]) for s in pa["so_do"]}
    cu = pa["kho_cuon"]["cuon"]
    if None in cot.values() or [(c["ten"], c["met"], c["kho_mm"]) for c in cu] != [tuple(c) for c in ck.cuon]:
        return None
    kh = {(cot[k], r): n for r, c in enumerate(cu) for k, n in c["lop"].items()}
    vua = all(sum(ck.dai(c) * n for (c, q), n in kh.items() if q == r) <= l for r, l in enumerate(ck.L))
    cat = [sum(c.v[s] * p for c, p in so_lop(kh).items()) for s in range(len(ten))]
    return kh if vua and all(n <= t for n, t in zip(cat, ck.tren)) else None


def phuong_an(ck: ChonKho, kh: KeHoachKho, ma: Mapping[Cot, str], ten: Sequence[str], moc: Mapping[Cot, int] | None = None,
              sau: KeHoachKho | None = None) -> dict[str, Any]:
    """Kế hoạch ở dạng của `ket_qua.json` (id "kho"), kèm phiếu trải từng lần cắt và tình trạng từng cuộn.

    `ma`: mã file của từng sơ đồ; `moc`: kế hoạch cùng đơn lập theo khổ hẹp nhất, để so trên đúng kho cuộn này; `sau`: chính nó đã chia
    cuộn (`gan`), None nếu kho này không chia được.
    """
    so_do, phieu, thu_tu = [], [], {}
    mo: set[int] = set()  # cuộn đã mở cho các sơ đồ trước
    for c, p in so_lop(kh).items():
        stt = thu_tu[c] = len(so_do) + 1
        lan, bo = ck.lan_cat(p), {t: n for t, n in zip(ten, c.v) if n}
        so_do.append({"id": ma[c], "stt": stt, "bo": bo, "so_bo": sum(c.v), "kho_mm": c.kho_mm, "dai_mm": round(c.dai_mm, 1),
                      "do_phu": round(sum(n * a for n, a in zip(c.v, ck.A)) / (c.dai_mm * c.kho_mm), 4), "tong_lop": p,
                      "lop_tung_lan": lan, "vai_m": round(p * ck.dai(c) / 1000, 3)})
        nguon = [[r, kh[c, r]] for r in range(len(ck.cuon)) if (c, r) in kh]
        for lop in lan:
            lay = []
            while lop:
                n = min(lop, nguon[0][1])
                lay.append({"cuon": ck.cuon[nguon[0][0]].ten, "lop": n, "mo_do": nguon[0][0] in mo})
                lop, nguon[0][1] = lop - n, nguon[0][1] - n
                if not nguon[0][1]:
                    nguon.pop(0)
            phieu.append({"so_do": stt, "lop": sum(x["lop"] for x in lay), "cuon": lay})
        mo.update(r for r in range(len(ck.cuon)) if (c, r) in kh)
    cuon = []
    for r, w in enumerate(ck.cuon):
        lop = {str(thu_tu[c]): kh[c, r] for c in thu_tu if (c, r) in kh}
        con = (ck.L[r] - sum(ck.dai(c) * kh[c, r] for c in thu_tu if (c, r) in kh)) / 1000
        cuon.append({"ten": w.ten, "met": w.met, "kho_mm": w.kho_mm, "lop": lop, "con_m": round(con, 2),
                     "viec": "khong_dung" if not lop else "tra_kho" if con >= ck.giu / 1000 else "bo"})
    t, thieu = ck.tong(kh), ck.thieu(kh)
    cat = [sum(c.v[s] * p for c, p in so_lop(kh).items()) for s in range(len(ten))]
    dt = sum(n * a for n, a in zip(cat, ck.A))
    kho = {"giu_m": ck.giu / 1000, **_tron(t), "phieu": phieu, "cuon": cuon, "thieu": {x: n for x, n in zip(ten, thieu) if n}, "mua_them_m": 0.0,
           "moc": {}}
    if any(thieu):  # mua thêm vải khổ hẹp nhất, phủ như kế hoạch này, cộng 3% dè dặt
        phu = dt / sum(p * ck.dai(c) * c.kho_mm for c, p in so_lop(kh).items()) if kh else 0.75
        kho["mua_them_m"] = round(1.03 * sum(n * a for n, a in zip(thieu, ck.A)) / (phu * min(w.kho_mm for w in ck.cuon)) / 1000, 1)
    if moc:
        kho["moc"]["lan_luot"] = _tron(ck.tong(ck.lan_luot(moc)))
        kho["moc"]["chia_sau"] = _tron(ck.tong(sau)) if sau else None
    dai_kho = sum(p * ck.dai(c) * c.kho_mm for c, p in so_lop(kh).items())
    return {"id": "kho", "so_lan_cat": int(t["lan_cat"]), "tong_vai_m": round(t["trai_m"], 3), "do_phu": round(dt / dai_kho, 4), "nhan": ["kho_cuon"],
            "cat_du": {x: n - q for x, n, q in zip(ten, cat, ck.Q)}, "so_do": so_do, "kho_cuon": kho}


def doi_dai(pa: dict[str, Any], dau_ban_mm: float) -> bool:
    """Tính lại phần còn của từng cuộn sau khi một sơ đồ của phương án "kho" đổi chiều dài. False nếu có cuộn không còn đủ vải.

    Hai cách làm để so (`moc`) không còn đúng nên bỏ đi, tới khi người dùng bấm tính lại theo kho.
    """
    k, dai = pa["kho_cuon"], {str(s["stt"]): (s["dai_mm"] + dau_ban_mm) / 1000 for s in pa["so_do"]}
    cong = lambda: k["trai_m"] + k["bo_m"] + CAT_LAI / 1000 * k["cuon_do"]  # noqa: E731
    cu, con = cong(), [c["met"] - sum(dai[t] * n for t, n in c["lop"].items()) for c in k["cuon"]]
    if min(con) < -0.001:  # 1 mm: chiều dài trong kết quả đã làm tròn tới 0,1 mm
        return False
    for c, x in zip(k["cuon"], con):
        c.update(con_m=round(max(0.0, x), 2), viec="khong_dung" if not c["lop"] else "tra_kho" if x >= k["giu_m"] else "bo")
    mo = [(x, c["viec"]) for c, x in zip(k["cuon"], con) if c["lop"]]
    k.update(trai_m=pa["tong_vai_m"], bo_m=round(sum(x for x, v in mo if v == "bo"), 2), tra_m=round(sum(x for x, v in mo if v == "tra_kho"), 2),
             cuon_do=sum(v == "tra_kho" for _, v in mo), moc={})
    k["chi_phi_m"] = round(k["chi_phi_m"] + cong() - cu, 2)
    return True


def _tron(t: Mapping[str, float]) -> dict[str, float]:
    return {k: round(v, 2) for k, v in t.items()}
