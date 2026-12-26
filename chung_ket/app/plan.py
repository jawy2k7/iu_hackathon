"""Lập kế hoạch cắt: chọn tỷ lệ cỡ và số lớp để cắt đúng đơn hàng với ít mét vải nhất.

Ý chính (tạo cột): mỗi tỷ lệ cỡ đã giác là một "cột" có chiều dài. Quy hoạch nguyên chọn số lớp cho từng cột sao cho
đúng đơn hàng và tổng mét vải nhỏ nhất. "Giá bóng" của quy hoạch tuyến tính cho biết một bộ cỡ S, M, L, XL đang đáng bao
nhiêu mét vải; nhờ đó biết nên dồn giờ giác cho tỷ lệ nào.
"""
from __future__ import annotations

import itertools
import math
import os
import threading
import time
from dataclasses import dataclass, field

from ortools.linear_solver import pywraplp
from ortools.sat.python import cp_model

from .model import Problem
from .nest import Marker, NestError, NestJob, Settings, SoDoJob, so_do_can

UNIT = 1000  # quy hoạch nguyên tính theo phần nghìn mm
DEFAULT_PLIES = 100  # số lớp dùng khi người dùng để trống; không ảnh hưởng tới lượng vải


@dataclass
class Limits:
    max_plies: int | None = None
    max_sets: int | None = None
    table_mm: float | None = None


@dataclass
class Row:
    marker: Marker
    plies: int
    spreads: list[int]


@dataclass
class Plan:
    key: str
    title: str
    rows: list[Row]

    @property
    def fabric(self) -> float:
        return sum(r.marker.length * r.plies for r in self.rows)

    @property
    def spreads(self) -> int:
        return sum(len(r.spreads) for r in self.rows)


def split_plies(n: int, cap: int) -> list[int]:
    return [cap] * (n // cap) + ([n % cap] if n % cap else [])


def ratios(problem: Problem, kmax: int) -> list[tuple[int, ...]]:
    """Mọi tỷ lệ cỡ từ 1 tới kmax bộ, không vượt số lượng đặt."""
    caps = [min(kmax, problem.order[s]) for s in problem.sizes]
    if math.prod(c + 1 for c in caps) > 200_000:
        kmax = 2
        caps = [min(2, c) for c in caps]
    out = [r for r in itertools.product(*(range(c + 1) for c in caps)) if 0 < sum(r) <= kmax]
    return sorted(out, key=lambda r: (sum(r), [-x for x in r]))


class Infeasible(RuntimeError):
    pass


class Master:
    """Hai bài toán chọn cột: bản tuyến tính (cho giá bóng) và bản nguyên (cho kế hoạch)."""

    def __init__(self, problem: Problem):
        self.sizes, self.need = problem.sizes, [problem.order[s] for s in problem.sizes]

    def prices(self, cols: dict[tuple, float]) -> tuple[list[float], dict[tuple, float]] | None:
        lp = pywraplp.Solver.CreateSolver("GLOP")
        rows = [lp.Constraint(n, n) for n in self.need]
        var = {}
        for r, length in cols.items():
            v = lp.NumVar(0, lp.infinity(), "")
            for c, k in zip(rows, r):
                if k:
                    c.SetCoefficient(v, k)
            lp.Objective().SetCoefficient(v, length)
            var[r] = v
        lp.Objective().SetMinimization()
        if lp.Solve() != pywraplp.Solver.OPTIMAL:
            return None
        return [c.dual_value() for c in rows], {r: v.solution_value() for r, v in var.items()}

    def choose(self, cols: dict[tuple, float], goal: str = "fabric", cap: int = DEFAULT_PLIES, seconds: float = 5,
               hint: dict[tuple, int] | None = None, ban: list[set] | None = None) -> dict[tuple, int] | None:
        m = cp_model.CpModel()
        ub = {r: min(n // k for n, k in zip(self.need, r) if k) for r in cols}
        x = {r: m.NewIntVar(0, ub[r], "") for r in cols}
        for i, n in enumerate(self.need):
            m.Add(sum(r[i] * x[r] for r in cols) == n)
        length = {r: round(cols[r] * UNIT) for r in cols}
        fabric = sum(length[r] * x[r] for r in cols)
        big = sum(self.need) * max(length.values()) + 1
        used = {}
        if goal != "fabric" or ban:
            for r in cols:
                used[r] = m.NewBoolVar("")
                m.Add(x[r] >= 1).OnlyEnforceIf(used[r])
                m.Add(x[r] == 0).OnlyEnforceIf(used[r].Not())
        for b in ban or []:  # khác hẳn các phương án đã có: không dùng lại đúng tập sơ đồ đó
            if all(r in used for r in b):
                m.Add(sum(used[r] for r in b) + sum(1 - used[r] for r in cols if r not in b) <= len(cols) - 1)
        if goal == "fabric":
            m.Minimize(fabric)
        elif goal == "markers":
            m.Minimize(big * sum(used.values()) + fabric)
        else:
            spread = {}
            for r in cols:
                spread[r] = m.NewIntVar(0, ub[r] // cap + 1, "")
                m.Add(cap * spread[r] >= x[r])
            m.Minimize(big * sum(spread.values()) + fabric)
        for r, v in (hint or {}).items():
            if r in x:
                m.AddHint(x[r], v)
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = seconds
        s.parameters.num_workers = 4 if goal != "fabric" else 2
        if s.Solve(m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None
        return {r: s.Value(v) for r, v in x.items() if s.Value(v)}


@dataclass
class Column:
    ratio: tuple[int, ...]
    marker: Marker | None = None
    seconds: float = 0.0
    runs: int = 0
    failed: str | None = None
    busy: bool = False


class Planner:
    def __init__(self, problem: Problem, st: Settings, limits: Limits, seconds: float, workers: int | None = None, on_change=None,
                 cores: str = "both", seed: int = 0):
        """cores: both (mặc định), so_do hoặc nester. Hai giá trị sau chỉ dùng để đo từng lõi riêng."""
        self.cores, self.seed = cores, seed
        self.p, self.st, self.lim, self.T = problem, st, limits, max(5.0, seconds)
        self.workers = workers or os.cpu_count() or 2
        self.on_change = on_change
        self.lock = threading.RLock()
        self.master = Master(problem)
        self.stop_event = threading.Event()
        self.t0 = time.monotonic()
        self.history: list[tuple[float, float]] = []  # (giây, tổng mm vải)
        self.current: dict[tuple, int] = {}
        self.fabric = math.inf
        self.cols: dict[tuple, Column] = {}
        self.focus: list[str] = []
        self.message = ""
        W = problem.W - 2 * st.margin
        self.area = {r: sum(problem.set_area[s] * k for s, k in zip(problem.sizes, r)) for r in ratios(problem, min(limits.max_sets or 6, 6))}
        for r, a in self.area.items():
            if limits.table_mm and a / W > limits.table_mm:
                continue  # diện tích đã vượt bàn cắt, khỏi giác
            self.cols[r] = Column(r)

    # ---- trạng thái -------------------------------------------------------------------------------------------------
    def elapsed(self) -> float:
        return time.monotonic() - self.t0

    def stop(self):
        self.stop_event.set()

    def _left(self) -> float:
        return self.T - self.elapsed()

    def usable(self) -> dict[tuple, float]:
        lim = (self.lim.table_mm + 0.005) if self.lim.table_mm else math.inf
        with self.lock:
            return {r: c.marker.length for r, c in self.cols.items() if c.marker and c.marker.length <= lim}

    # ---- chạy -------------------------------------------------------------------------------------------------------
    def run(self) -> list[Plan]:
        singles = [r for r in self.cols if sum(r) == 1]
        if len(singles) < len(self.p.sizes):
            miss = [s for i, s in enumerate(self.p.sizes) if tuple(int(j == i) for j in range(len(self.p.sizes))) not in self.cols]
            raise Infeasible(f"Bàn cắt {self.lim.table_mm:g} mm ngắn hơn diện tích một bộ cỡ {', '.join(miss)}, không thể xếp vừa.")
        slots = [threading.Thread(target=self._worker, daemon=True) for _ in range(self.workers)]
        self.queue = self._schedule()
        for t in slots:
            t.start()
        for t in slots:
            t.join()
        return self.plans()

    def _schedule(self):
        """Sinh việc cho các luồng: (cột, số giây, kiểu chạy)."""
        T, P = self.T, self.workers
        singles = [r for r in self.cols if sum(r) == 1]
        for r in singles:
            yield r, max(1.0, 0.03 * T), "new"
        rest = [r for r in self.cols if sum(r) in (2, 3)]
        quick = max(1.5, 0.30 * T * P / max(1, sum(sum(r) for r in rest)))  # giây cho mỗi bộ trên sơ đồ
        for r in rest:
            yield r, min(quick * sum(r), 12.0 * sum(r)), "new"
        while True:
            yield self._pick()

    def _pick(self):
        """Chọn cột có triển vọng bớt nhiều vải nhất trên mỗi giây máy."""
        cols = self.usable()
        sol = self.master.prices(cols) if cols else None
        step = min(max(4.0, self.T / 10), 30.0)
        if sol is None:  # bàn cắt quá chật cho vài bộ: dồn sức cho sơ đồ một bộ còn thiếu
            short = [c for r, c in self.cols.items() if r not in cols and not c.busy]
            c = min(short or list(self.cols.values()), key=lambda c: (sum(c.ratio), c.seconds))
            return c.ratio, step, "new" if c.runs % 2 == 0 else "warm"
        price, flow = sol
        W = self.p.W
        eff = max((self.area[r] / (W * cols[r]) for r, f in flow.items() if f > 1e-6), default=0.8)
        pooled = sum(self.area[r] * f for r, f in flow.items()) / (W * sum(cols[r] * f for r, f in flow.items()))
        best, best_score = None, -1.0
        with self.lock:
            for r, c in self.cols.items():
                if c.busy or c.failed:
                    continue
                k = sum(r)
                worth = sum(p * n for p, n in zip(price, r))  # chiều dài mà sơ đồ này phải thắng
                known = c.marker is not None and r in cols
                length = cols[r] if known else self.area[r] / (W * (pooled + eff) / 2)
                room = (0.035 if known else 0.012) * length / (1 + c.seconds / (5.0 * k))
                gain = room - max(0.0, length - worth)
                share = max(self.current.get(r, 0), flow.get(r, 0.0), 0.25 * min(n // q for n, q in zip(self.master.need, r) if q))
                score = gain * share / (1 + 0.15 * k)
                if score > best_score:
                    best, best_score = c, score
            if best is None or best_score <= 0:
                free = [c for c in self.cols.values() if not c.busy and not c.failed]
                best = max(free, key=lambda c: (self.current.get(c.ratio, 0) / (1 + c.seconds)), default=None)
            if best is None:
                return None
        k = sum(best.ratio)
        return best.ratio, step * (0.6 + 0.2 * k), "new" if best.runs < 2 or best.runs % 3 == 0 else "warm"

    def _worker(self):
        while not self.stop_event.is_set() and self._left() > 0.8:
            with self.lock:
                job = next(self.queue)
                if job is None:
                    time.sleep(0.1)
                    continue
                r, secs, how = job
                c = self.cols[r]
                c.busy = True
                c.runs += 1
                seed = 1 + self.seed * 104_729 + c.runs * 7919 + sum(k * 31**i for i, k in enumerate(r))
            secs = min(secs, self._left() - 0.3)
            try:
                self._nest(c, max(0.5, secs), how, seed)
            except NestError as e:
                c.failed = str(e)
                if sum(r) == 1:
                    self.message = str(e)
            finally:
                c.busy = False
            self._resolve()

    def _nest(self, c: Column, secs: float, how: str, seed: int):
        ratio = {s: k for s, k in zip(self.p.sizes, c.ratio) if k}
        warm = how == "warm" and c.marker
        # Lõi so-do (kế thừa) mở đầu mọi cột; lõi nester chen vào lượt thứ ba để đổi cách tìm, và ép tiếp bản đang có.
        old_core = not warm and so_do_can(self.st, None) and c.runs % 3 != 0
        if self.cores != "both":
            old_core = self.cores == "so_do"
            warm = warm and not old_core
        if old_core:
            job = SoDoJob(self.p, ratio, self.st, secs, seed)
        else:
            job = NestJob(self.p, ratio, self.st, secs, seed, c.marker.items if warm else None, c.marker.length if warm else 0.0)
        while job.running():
            job.thread.join(0.2)
            # Lõi so-do chỉ ghi kết quả khi xong; nó tự dừng đúng hạn nên chỉ cắt ngang khi người dùng bấm dừng.
            if self.stop_event.is_set() or self._left() < (-3 if old_core else 0.1):
                job.stop()
        if job.marker is None:
            if job.error:
                raise NestError(job.error)
            return
        m = job.marker
        m.seconds = c.seconds = c.seconds + time.monotonic() - job.t0
        with self.lock:
            if c.marker is None or m.length < c.marker.length:
                c.marker = m

    def _resolve(self):
        with self.lock:
            cols = self.usable()
            if not cols:
                return
            sol = self.master.choose(cols, seconds=1.5, hint=self.current)
            if sol is None:
                return
            fabric = sum(cols[r] * n for r, n in sol.items())
            if fabric < self.fabric - 1e-6:
                self.current, self.fabric = sol, fabric
                self.history.append((self.elapsed(), fabric))
                if self.on_change:
                    self.on_change(self)

    # ---- kết quả ----------------------------------------------------------------------------------------------------
    def _plan(self, key: str, title: str, sol: dict[tuple, int], cap: int) -> Plan:
        rows = [Row(self.cols[r].marker, n, split_plies(n, cap)) for r, n in sorted(sol.items(), key=lambda kv: (-kv[1] * sum(kv[0]), kv[0]))]
        return Plan(key, title, rows)

    def plans(self) -> list[Plan]:
        cols = self.usable()
        cap = self.lim.max_plies or DEFAULT_PLIES
        best = self.master.choose(cols, seconds=8, hint=self.current) if cols else None
        if best is None:
            if self.message:
                raise Infeasible(self.message)
            raise Infeasible(self._why())
        out, seen = [self._plan("fabric", "Ít vải nhất", best, cap)], [best]
        for goal, key, title in (("spreads", "spreads", "Ít bàn trải nhất"), ("markers", "markers", "Ít sơ đồ khác nhau nhất"),
                                 ("fabric", "other", "Ít vải thứ hai"), ("fabric", "other2", "Ít vải thứ ba")):
            if len(out) >= 3:
                break
            sol = self.master.choose(cols, goal, cap, 3, ban=[set(s) for s in seen])
            if sol and sol not in seen:
                out.append(self._plan(key, title, sol, cap))
                seen.append(sol)
        return out

    def tradeoff(self) -> dict:
        """Giải lại trên kho sơ đồ đã giác với từng mức bàn cắt và số bộ tối đa. Không giác thêm nên trả lời ngay."""
        cols, cap = self.usable(), self.lim.max_plies or DEFAULT_PLIES

        def row(value, sub):
            sol = self.master.choose(sub, seconds=1) if sub else None
            if sol is None:
                return None
            return {"value": value, "fabric_m": sum(cols[r] * n for r, n in sol.items()) / 1000, "markers": len(sol),
                    "spreads": sum(len(split_plies(n, cap)) for n in sol.values())}

        sets = [row(k, {r: v for r, v in cols.items() if sum(r) <= k}) for k in sorted({sum(r) for r in cols})]
        lo = max((v for r, v in cols.items() if sum(r) == 1), default=0)
        hi = max(cols.values(), default=0)
        steps = sorted({math.ceil((lo + (hi - lo) * k / 7) / 100) * 100 for k in range(8)}) if hi > lo else []
        table = [row(t, {r: v for r, v in cols.items() if v <= t}) for t in steps]
        return {"max_sets": [x for x in sets if x], "table_mm": [x for x in table if x]}

    def _why(self) -> str:
        short = []
        for i, s in enumerate(self.p.sizes):
            c = self.cols.get(tuple(int(j == i) for j in range(len(self.p.sizes))))
            if c and c.marker and self.lim.table_mm and c.marker.length > self.lim.table_mm:
                short.append(f"cỡ {s} cần ít nhất {c.marker.length:.0f} mm")
        if short:
            return f"Bàn cắt {self.lim.table_mm:g} mm quá ngắn cho một bộ: {'; '.join(short)} (theo cách xếp tốt nhất tìm được)."
        return "Chưa tìm được kế hoạch cắt đúng đơn hàng trong thời gian đã cho."
