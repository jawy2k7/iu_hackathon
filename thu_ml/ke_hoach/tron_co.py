"""Chọn kế hoạch cắt với sơ đồ trộn nhiều cỡ, theo chi phí (mét vải + mét quy đổi cho mỗi lần cắt).

`chon.py` coi sơ đồ nhiều cỡ dài bằng tổng các khối một cỡ, nên không thấy được lợi ích của việc trộn cỡ. Ở đây:
1. `MoHinhDai` học từ các sơ đồ đã xếp thật: dài(v) = a + tổng b[cỡ] × số bộ. Đây là hồi quy có tiên nghiệm: chưa có số
   liệu thì mỗi bộ dài theo diện tích, càng nhiều số liệu càng theo số đo.
2. `BoChon.chon` là mô hình CP-SAT chọn cùng lúc số bộ từng cỡ và số lớp của từng bàn. Sơ đồ đã xếp dùng chiều dài thật.

Ý tưởng "ghép bàn" bằng CP-SAT và vòng lặp "chọn, xếp thật, chọn lại" lấy từ `giac/ke_hoach.py` và `giac/vong_lap.py` của
nhánh giac-so-do (jawy2k7). Mô hình ở đây viết lại để có số lớp tối thiểu, lớp chẵn, cắt dư, và mô hình chiều dài tuyến tính.
OR-Tools (Apache-2.0) là tùy chọn: thiếu nó thì `co_san()` trả False và chương trình chỉ dùng `chon.py`.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

from ke_hoach.chon import KeHoach, chia_lop

try:
    from ortools.sat.python import cp_model
except ImportError:  # máy không cài OR-Tools
    cp_model = None

Vec = tuple[int, ...]
TI_LE = 10          # mô hình nguyên tính bằng 0,1 mm
BAN_NHIEU = 9       # số sơ đồ khác nhau nhiều nhất trong một kế hoạch
SUA_NHIEU = 36      # số sơ đồ đã xếp được sửa về chiều dài thật trong mô hình


def co_san() -> bool:
    """True nếu máy có OR-Tools."""
    return cp_model is not None


def _giai_he(m: list[list[float]], y: list[float]) -> list[float]:
    """Giải hệ tuyến tính nhỏ (khử Gauss, chọn trụ)."""
    n = len(y)
    a = [r[:] + [v] for r, v in zip(m, y)]
    for i in range(n):
        t = max(range(i, n), key=lambda k: abs(a[k][i]))
        a[i], a[t] = a[t], a[i]
        for k in range(i + 1, n):
            f = a[k][i] / a[i][i]
            for j in range(i, n + 1):
                a[k][j] -= f * a[i][j]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (a[i][n] - sum(a[i][j] * x[j] for j in range(i + 1, n))) / a[i][i]
    return x


class MoHinhDai:
    """dài(v) = a + Σ b[s]·v[s], khớp trên các sơ đồ đã xếp. `lech`: sai số tương đối còn lại."""

    A_SD, B_SD, NHIEU = 200.0, 0.05, 0.008  # tiên nghiệm: a lệch 200 mm, mỗi b lệch 5%, mỗi số đo lệch 0,8%

    def __init__(self, mau: Mapping[Vec, float], A: Sequence[float], W: float) -> None:
        S = len(A)
        a0 = 0.02 * sum(mau.values()) / max(1, len(mau))
        dt = lambda v: sum(n * x for n, x in zip(v, A)) / W  # noqa: E731
        # độ phủ chung: trung bình theo chiều dài, sơ đồ dài đáng tin hơn
        u = sum(dt(v) * d for v, d in mau.items()) / sum(max(d - a0, 0.5 * d) * d for d in mau.values()) if mau else 0.8
        x0 = [a0] + [x / W / u for x in A]
        sd = [self.A_SD] + [self.B_SD * x for x in x0[1:]]
        m = [[1.0 if i == j else 0.0 for j in range(S + 1)] for i in range(S + 1)]
        y = [0.0] * (S + 1)
        for v, d in mau.items():  # ẩn là độ lệch so với tiên nghiệm, chia theo sd
            w = 1 / (self.NHIEU * d)
            f = [w * sd[0]] + [w * n * s for n, s in zip(v, sd[1:])]
            r = w * (d - x0[0] - sum(n * b for n, b in zip(v, x0[1:])))
            for i in range(S + 1):
                y[i] += f[i] * r
                for j in range(S + 1):
                    m[i][j] += f[i] * f[j]
        z = _giai_he(m, y)
        self.a = max(0.0, x0[0] + sd[0] * z[0])
        self.b = [max(x / W, b + s * q) for x, b, s, q in zip(A, x0[1:], sd[1:], z[1:])]  # không vượt độ phủ 100%
        r2 = [((d - self(v)) / d) ** 2 for v, d in mau.items()]
        self.lech = min(0.04, max(0.002, math.sqrt(sum(r2) / len(r2)))) if r2 else 0.015

    def __call__(self, v: Vec) -> float:
        return self.a + sum(n * b for n, b in zip(v, self.b))


class BoChon:
    """Giữ các giới hạn của đơn; `chon` có thể gọi nhiều lần khi có thêm sơ đồ."""

    def __init__(self, Q: Sequence[int], tren: Sequence[int], cd: Mapping[str, Any], gia_cat: float, luong: int = 0) -> None:
        self.Q, self.tren, self.cd, self.gia_cat, self.luong = list(Q), list(tren), cd, gia_cat, luong
        self.S, self.e = len(Q), cd["dau_ban_mm"]
        self.D = cd["dai_ban_mm"] - cd["dau_ban_mm"]
        self.b2 = 2 if cd["lop_chan"] else 1
        self.mlc = cd["max_lop"] // self.b2           # số bước lớp nhiều nhất một lần cắt
        self.it = max(1, -(-cd["min_lop"] // self.b2))  # và ít nhất

    def so_lan(self, kh: KeHoach) -> int | None:
        """Số lần cắt, None nếu có sơ đồ không chia lớp đúng luật được."""
        n = 0
        for _, p in kh:
            c = chia_lop(p, self.cd["max_lop"], self.cd["min_lop"], self.cd["lop_chan"])
            if not c:
                return None
            n += len(c)
        return n

    def chi_phi(self, kh: KeHoach, dai: Any) -> float:
        """Chi phí (mm vải) với hàm chiều dài `dai`."""
        n = self.so_lan(kh)
        return math.inf if n is None else sum(p * (dai(v) + self.e) for v, p in kh) + self.gia_cat * n

    def chon(self, mh: MoHinhDai, that: Mapping[Vec, float], cam: set[Vec], giay: float, K: int | None = None,
             lac_quan: float = 0.0, goi_y: KeHoach | None = None, uu_tien: Sequence[Vec] = (),
             gia_cat: float | None = None) -> KeHoach | None:
        """Kế hoạch rẻ nhất tìm được trong `giay` giây, hoặc None.

        that: chiều dài thật của các sơ đồ đã xếp; cam: các sơ đồ đã xếp mà dài quá bàn; lac_quan: bớt bao nhiêu phần
        chiều dài cho sơ đồ chưa xếp, để vòng lặp chịu thử cái mới; uu_tien: các sơ đồ phải được sửa về chiều dài thật;
        gia_cat: tiền một lần cắt khác với của đơn, để tìm phương án thiên về ít vải.
        """
        m = cp_model.CpModel()
        K = min(K or self.cd["max_lan_cat"], self.cd["max_lan_cat"])
        J = min(K, BAN_NHIEU)
        a = round(TI_LE * mh.a * (1 - lac_quan))
        b = [round(TI_LE * x * (1 - lac_quan)) for x in mh.b]
        doan = lambda v: a + sum(n * x for n, x in zip(v, b))  # noqa: E731
        chenh = {v: round(TI_LE * d) - doan(v) for v, d in that.items()}
        truoc = {v: i for i, v in enumerate(uu_tien)}
        sua = sorted(that, key=lambda v: (truoc.get(v, len(truoc)), chenh[v] / doan(v)))[:SUA_NHIEU]
        D = math.floor(TI_LE * self.D)
        bo_max = [min(self.cd["max_bo"], t // (self.b2 * self.it)) for t in self.tren]
        # một sơ đồ chưa xếp được phép dài hơn bàn 0,5% theo mô hình: mô hình có thể đoán thừa
        noi_long = round(0.005 * D)
        nhieu_lan = self.it == 1 and J < K  # cho một sơ đồ cắt nhiều lần; khi có lớp tối thiểu thì mỗi bàn một lần
        if nhieu_lan:
            J = max(J, min(K, BAN_NHIEU))
        cat: list[Any] = [0] * self.S
        vai: Any = 0
        tong_lan: Any = 0
        ban = []
        for j in range(J):
            lan = m.new_int_var(0, K - J + 1 if nhieu_lan else 1, "")
            tran_p = self.mlc * (K - J + 1 if nhieu_lan else 1)
            tran_p = min(tran_p, max(self.tren) // self.b2)
            p = m.new_int_var(0, tran_p, "")
            dung = m.new_bool_var("")
            m.add(lan >= 1).only_enforce_if(dung)
            m.add(lan == 0).only_enforce_if(~dung)
            m.add(p <= self.mlc * lan)
            m.add(p >= self.it * lan)
            n = [m.new_int_var(0, x, "") for x in bo_max]
            m.add(sum(n) <= self.cd["max_bo"] * dung)
            m.add(sum(n) >= dung)
            m.add(a * dung + sum(x * y for x, y in zip(b, n)) <= D + noi_long)
            if ban:
                m.add(p <= ban[-1][0])
            ban.append((p, n, dung, lan))
            for s in range(self.S):
                t = m.new_int_var(0, self.tren[s] // self.b2, "")
                m.add_multiplication_equality(t, [p, n[s]])
                cat[s] += t
                vai += b[s] * t
            vai += (a + round(TI_LE * self.e)) * p
            tong_lan += lan
            la: dict[tuple[int, int], Any] = {}

            def bang(s: int, k: int) -> Any:
                if (s, k) not in la:
                    x = la[s, k] = m.new_bool_var("")
                    m.add(n[s] == k).only_enforce_if(x)
                    m.add(n[s] != k).only_enforce_if(~x)
                return la[s, k]

            for v in cam:
                if all(k <= t for k, t in zip(v, bo_max)):
                    m.add_bool_or([~bang(s, k) for s, k in enumerate(v)])
            for v in sua:
                if abs(chenh[v]) < 5 or any(k > t for k, t in zip(v, bo_max)):
                    continue
                la_v = m.new_bool_var("")
                m.add_bool_or([la_v] + [~bang(s, k) for s, k in enumerate(v)])
                for s, k in enumerate(v):
                    m.add_implication(la_v, bang(s, k))
                pv = m.new_int_var(0, tran_p, "")
                m.add(pv == p).only_enforce_if(la_v)
                m.add(pv == 0).only_enforce_if(~la_v)
                vai += chenh[v] * pv
        for s in range(self.S):
            m.add(self.b2 * cat[s] >= self.Q[s])
            m.add(self.b2 * cat[s] <= self.tren[s])
        m.add(tong_lan <= K)
        m.minimize(self.b2 * vai + round(TI_LE * (self.gia_cat if gia_cat is None else gia_cat)) * tong_lan)
        if goi_y:
            self._goi_y(m, ban, goi_y, nhieu_lan)
        g = cp_model.CpSolver()
        g.parameters.max_time_in_seconds = giay
        if self.luong:
            g.parameters.num_workers = self.luong
        if g.solve(m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None
        gop: dict[Vec, int] = {}
        for p, n, dung, _ in ban:
            if g.value(dung):
                v = tuple(g.value(x) for x in n)
                gop[v] = gop.get(v, 0) + self.b2 * g.value(p)
        kh = sorted(gop.items(), key=lambda x: (-x[1], x[0]))
        so = self.so_lan(kh)
        return kh if so is not None and so <= K else None

    def chon_chia(self, nest: str, mh: MoHinhDai, that: Mapping[Vec, float], cam: set[Vec], giay: float, K: int | None = None,
                  lac_quan: float = 0.0, gia_cat: float | None = None) -> KeHoach | None:
        """Như `chon` nhưng tìm theo véc-tơ số lớp bằng `nest chia`: lõi trả vài kế hoạch, ở đây tính tiền lại và chọn."""
        ds = self.cac_cach_chia(nest, mh, that, cam, giay, K, lac_quan, gia_cat)
        return ds[0][1] if ds else None

    def cac_cach_chia(self, nest: str, mh: MoHinhDai, that: Mapping[Vec, float], cam: set[Vec], giay: float, K: int | None = None,
                      lac_quan: float = 0.0, gia_cat: float | None = None) -> list[tuple[float, KeHoach]]:
        """Mọi kế hoạch hợp lệ `nest chia` trả về (nhiều nhất 20), kèm tiền, rẻ nhất đứng đầu."""
        K = min(K or self.cd["max_lan_cat"], self.cd["max_lan_cat"])
        gia = self.gia_cat if gia_cat is None else gia_cat
        vao = {"Q": self.Q, "tren": self.tren, "a": mh.a * (1 - lac_quan), "b": [x * (1 - lac_quan) for x in mh.b],
               "e": self.e, "D": self.D, "gia_cat": gia, "max_lan_cat": K, "cam": [list(v) for v in cam],
               "that": [[list(v), d] for v, d in that.items()],
               **{k: self.cd[k] for k in ("max_lop", "min_lop", "lop_chan", "max_bo")}}
        try:
            with tempfile.TemporaryDirectory(prefix="chia_") as tam:
                f_vao, f_ra = Path(tam) / "vao.json", Path(tam) / "ra.json"
                f_vao.write_text(json.dumps(vao), encoding="utf-8")
                subprocess.run([nest, "chia", str(f_vao), str(f_ra), "--time", f"{giay:.2f}", "--threads",
                                str(self.luong or os.cpu_count() or 2)], check=True, capture_output=True, timeout=giay + 30)
                ds = json.loads(f_ra.read_text(encoding="utf-8"))["ke_hoach"]
        except (OSError, subprocess.SubprocessError, ValueError) as e:  # lõi hỏng thì còn CP-SAT hoặc kế hoạch cũ
            print(f"nest chia hỏng: {e}", file=sys.stderr, flush=True)
            return []
        dai = lambda v: that[v] if v in that else mh(v) * (1 - lac_quan)  # noqa: E731
        ra: list[tuple[float, KeHoach]] = []
        for x in ds:
            kh = [(tuple(v), p) for v, p in x]
            cat = [sum(v[s] * p for v, p in kh) for s in range(self.S)]
            so = self.so_lan(kh)
            if so is not None and so <= K and all(q <= c <= t for q, c, t in zip(self.Q, cat, self.tren)):
                ra.append((sum(p * (dai(v) + self.e) for v, p in kh) + gia * so, kh))
        return sorted(ra, key=lambda x: x[0])

    def chon_cot(self, cot: Mapping[Vec, float], giay: float, K: int | None = None,
                 goi_y: KeHoach | None = None) -> KeHoach | None:
        """Bài chủ tuyến tính (tắt: KH_COT=0): mỗi cột là một sơ đồ biết chắc chiều dài; chọn số lớp và số lần cắt của từng cột."""
        m = cp_model.CpModel()
        K = min(K or self.cd["max_lan_cat"], self.cd["max_lan_cat"])
        cu = dict(goi_y or [])
        bien = []
        phu: list[list[Any]] = [[] for _ in range(self.S)]
        for v, d in cot.items():
            if d > self.D or sum(v) > self.cd["max_bo"]:
                continue
            tran = min([self.mlc * K] + [t // self.b2 // n for t, n in zip(self.tren, v) if n])
            if tran < self.it:
                continue
            p, lan = m.new_int_var(0, tran, ""), m.new_int_var(0, min(K, -(-tran // self.it)), "")
            m.add(p <= self.mlc * lan)
            m.add(p >= self.it * lan)
            for s, n in enumerate(v):
                if n:
                    phu[s].append(n * p)
            bien.append((v, d, p, lan))
            if goi_y:
                q = cu.get(v, 0)
                m.add_hint(p, q // self.b2)
                m.add_hint(lan, len(chia_lop(q, self.cd["max_lop"], self.cd["min_lop"], self.cd["lop_chan"]) or []))
        for s in range(self.S):
            tong = sum(phu[s])
            m.add(self.b2 * tong >= self.Q[s])
            m.add(self.b2 * tong <= self.tren[s])
        m.add(sum(x[3] for x in bien) <= K)
        m.minimize(sum(self.b2 * round(TI_LE * (d + self.e)) * p + round(TI_LE * self.gia_cat) * lan for _, d, p, lan in bien))
        g = cp_model.CpSolver()
        g.parameters.max_time_in_seconds = giay
        if self.luong:
            g.parameters.num_workers = self.luong
        if g.solve(m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None
        kh = sorted(((v, self.b2 * g.value(p)) for v, _, p, _ in bien if g.value(p)), key=lambda x: (-x[1], x[0]))
        so = self.so_lan(kh)
        return kh if so is not None and so <= K else None

    def _goi_y(self, m: Any, ban: list[Any], kh: KeHoach, nhieu_lan: bool) -> None:
        """Đưa kế hoạch đang có làm điểm xuất phát."""
        ds = []
        for v, p in kh:
            lop = chia_lop(p, self.cd["max_lop"], self.cd["min_lop"], self.cd["lop_chan"]) or [p]
            ds += [(p, len(lop), v)] if nhieu_lan else [(q, 1, v) for q in lop]
        if len(ds) > len(ban):
            return
        ds.sort(key=lambda x: -x[0])
        ds += [(0, 0, (0,) * self.S)] * (len(ban) - len(ds))
        for (p, n, dung, lan), (q, k, v) in zip(ban, ds):
            m.add_hint(p, q // self.b2)
            m.add_hint(lan, k)
            m.add_hint(dung, k > 0)
            for x, y in zip(n, v):
                m.add_hint(x, y)
