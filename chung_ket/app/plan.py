"""Lập kế hoạch cắt: chọn tỷ lệ cỡ và số lớp để cắt đúng đơn hàng với ít mét vải nhất.

Ý chính (tạo cột): mỗi tỷ lệ cỡ đã giác là một "cột" có chiều dài. Quy hoạch nguyên chọn số lớp cho từng cột sao cho
đúng đơn hàng và tổng mét vải nhỏ nhất. "Giá bóng" của quy hoạch tuyến tính cho biết một bộ cỡ S, M, L, XL đang đáng bao
nhiêu mét vải; nhờ đó biết nên dồn giờ giác cho tỷ lệ nào.
"""
from __future__ import annotations

import itertools
import math
import os
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from ortools.linear_solver import pywraplp
from ortools.sat.python import cp_model

from .model import Problem
from .nest import BLOCKS, ROWS, Marker, NestError, NestJob, Settings, SoDoJob, so_do_can

TABLE = 10_000.0  # mm, mức dài nhất tự chọn khi người dùng không nhập bàn cắt
UNIT = 1000  # quy hoạch nguyên tính theo phần nghìn mm
FEW = 60  # đơn ít cỡ: tổng số cách phối vừa bàn cắt không quá chừng này thì giác thử hết
MIN_RESCUE = 3.0  # giây; còn từ chừng này thì giác tiếp bằng cách chỉ dùng sơ đồ ngắn khi vòng lặp chính lỗi
RETRY = 0.3  # giây cho lõi nester giác lại khi lõi so-do hỏng một sơ đồ
MANY = 6  # quá chừng này cỡ thì đổi cách sinh và chọn sơ đồ; đơn S đến XL không bị ảnh hưởng
SHORT_MIN = 0.45  # nhiều cỡ: giây trung bình ít nhất cho một sơ đồ ngắn, dùng để giới hạn số sơ đồ giác ở chặng đầu
MIN_LENGTH = 300  # mm vải; sơ đồ có diện tích rập ngắn hơn mức này thường không lấp đủ khổ
SURE = 0.4  # điểm độ khít; hai kiểu dựng chênh nhau ít hơn mức này thì coi như ngang nhau (sai số của phép so khoảng 0,2)
PROBE = 2.0  # giây; lượt giác ngắn hơn mức này chưa đủ để so hai kiểu dựng, nên giờ ít thì giữ cách cũ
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


def few_ratios(problem: Problem, sets: int) -> list[tuple[int, ...]]:
    """Đơn nhiều cỡ: các cách phối `sets` bộ (không duyệt tích mọi cỡ), nhiều hàng và cỡ gần nhau đứng trước."""
    need = [problem.order[s] for s in problem.sizes]
    out = []
    for pick in itertools.combinations_with_replacement(range(len(need)), sets):
        r = tuple(pick.count(i) for i in range(len(need)))
        if all(k <= n for k, n in zip(r, need)):
            out.append((min(need[i] // r[i] for i in set(pick)), pick[-1] - pick[0], r))
    return [r for *_, r in sorted(out, key=lambda x: (-x[0], x[1]))]


def balanced_ratios(problem: Problem, sets: int) -> list[tuple[int, ...]]:
    """Sơ đồ khoảng `sets` bộ theo đúng tỷ lệ đơn hàng, kèm sơ đồ cắt nốt phần lẻ, và sơ đồ chỉ gồm một cỡ."""
    need = [problem.order[s] for s in problem.sizes]
    plies = max(1, math.ceil(problem.total / sets))
    main = tuple(n // plies for n in need)
    out = [main, tuple(n - plies * k for n, k in zip(need, main))]
    out += [tuple(min(sets, n) if i == j else 0 for j in range(len(need))) for i, n in enumerate(need)]
    return [r for r in out if 0 < sum(r) <= sets]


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
               hint: dict[tuple, int] | None = None, ban: list[set] | None = None, most: float = math.inf) -> dict[tuple, int] | None:
        """most: tổng mm vải không được vượt mức này."""
        m = cp_model.CpModel()
        ub = {r: min(n // k for n, k in zip(self.need, r) if k) for r in cols}
        x = {r: m.NewIntVar(0, ub[r], "") for r in cols}
        for i, n in enumerate(self.need):
            m.Add(sum(r[i] * x[r] for r in cols) == n)
        length = {r: round(cols[r] * UNIT) for r in cols}
        fabric = sum(length[r] * x[r] for r in cols)
        big = sum(self.need) * max(length.values()) + 1
        if most < math.inf:
            m.Add(fabric <= round(most * UNIT))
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
    spare: Marker | None = None  # cách xếp khác của cùng tỷ lệ, kém bản tốt nhất; dùng khi cần thêm phương án
    seconds: float = 0.0
    runs: int = 0
    failed: str | None = None
    busy: bool = False

    def offer(self, m: Marker):
        """Nhận một sơ đồ vừa giác; giữ bản ngắn nhất và một bản dự phòng."""
        if self.marker is None or m.length < self.marker.length:
            m, self.marker = self.marker, m
        if m and m.items != self.marker.items and (self.spare is None or m.length < self.spare.length):
            self.spare = m


class Planner:
    def __init__(self, problem: Problem, st: Settings, limits: Limits, seconds: float, workers: int | None = None, on_change=None,
                 cores: str = "team", seed: int = 0):
        """cores: team (mặc định, thử cả sơ đồ ngắn lẫn dài), both (chỉ sơ đồ ngắn, hai lõi), so_do hoặc nester (đo từng lõi riêng)."""
        self.cores, self.seed = cores, seed
        self.ml = True
        self.share = (0.22, 0.25)  # phần thời gian cho chặng sơ đồ ngắn và chặng thử sơ đồ dài
        # Thứ tự các kiểu giác kỹ sơ đồ dài: dựng mới theo hàng, ép tiếp, ép tiếp và cho từng chi tiết xoay riêng.
        self.can_loosen = st.mode == "free" and not st.pins
        self.loose_build = self.can_loosen  # tự do: lõi so-do xoay riêng từng chi tiết ngay từ lúc dựng
        self.cycle = ("rows", "press", "loose") if self.can_loosen else ("rows", "press")
        self.breed = True  # đổi cỡ vài bộ của sơ đồ khít nhất để có sơ đồ mới (breed.py)
        self.press = True  # sơ đồ ngắn: ép tiếp bằng lõi so-do
        self.focus = True  # thử kế hoạch chỉ gồm một hoặc hai sơ đồ dài (team.py, _tap_trung)
        self.fill = True  # giác tiếp sơ đồ ngắn trong lúc bộ chọn kế hoạch đang tính
        self.learn = True  # sơ đồ ngắn: học xem đơn này hợp dựng theo hàng hay theo khối
        self.lean = 0.0  # dựng theo hàng khít hơn dựng theo khối bao nhiêu điểm ở đơn này
        self.trial: dict[tuple, dict[str, float]] = {}  # sơ đồ -> kiểu dựng -> độ khít (%)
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
        self.message = ""
        self.crashed = False  # vòng lặp sơ đồ dài đã lỗi hoặc quá hạn, kết quả vẫn dùng được
        self.short = self._short_ratios()  # các sơ đồ ngắn tự giác; sơ đồ dài do team.py đề xuất
        self.area = {r: self._area(r) for r in self.short}
        self.cols: dict[tuple, Column] = {r: Column(r) for r in self.short}

    def _area(self, ratio: tuple[int, ...]) -> float:
        return sum(self.p.set_area[s] * n for s, n in zip(self.p.sizes, ratio))

    def _short_ratios(self) -> list[tuple[int, ...]]:
        """Mọi cách phối 1 đến 6 bộ. Bộ quá nhỏ so với khổ vải thì vài bộ không lấp đủ khổ, nên thêm các sơ đồ nhiều bộ hơn."""
        W, most = self.p.W - 2 * self.st.margin, self.lim.max_sets or self.p.total
        table = self.lim.table_mm or TABLE
        fit = min(most, int(table * W / min(self.p.set_area[s] for s in self.p.sizes)))
        self.scan_all = math.comb(fit + len(self.p.sizes), fit) <= FEW
        many = len(self.p.sizes) > MANY
        if self.scan_all:  # chiều dài thật lên xuống theo bậc, với đơn một cỡ có khi 15 bộ khít hơn 25 bộ tới 2 điểm
            every = [r for k in range(1, fit + 1) for r in few_ratios(self.p, k)] if many else ratios(self.p, fit)
            return [r for r in every if self._area(r) / W <= table]
        unit = math.ceil(MIN_LENGTH * W * self.p.total / self.p.order_area)
        # Nhiều cỡ: một bộ từng cỡ đứng đầu để luôn được giác, rồi tới các cặp.
        found = ([r for k in range(1, min(most, 2) + 1) for r in few_ratios(self.p, k)] if many
                 else ratios(self.p, min(most, 6 if unit == 1 else 3)))
        if unit > 1:
            sizes = {min(most, self.p.total, max(1, round(unit * k))) for k in (0.5, 1, 2, 3, 4)}
            found += [r for n in sorted(sizes) for r in balanced_ratios(self.p, n)]
        table = self.lim.table_mm or math.inf
        return [r for r in dict.fromkeys(found) if self._area(r) / W <= table]  # diện tích đã vượt bàn cắt thì khỏi giác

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
        miss = [s for i, s in enumerate(self.p.sizes) if tuple(int(j == i) for j in range(len(self.p.sizes))) not in self.cols]
        if miss:
            raise Infeasible(f"Bàn cắt {self.lim.table_mm:g} mm ngắn hơn diện tích một bộ cỡ {', '.join(miss)}, không thể xếp vừa.")
        return self._run_team() if self.cores == "team" else self._run_columns()

    def team_better(self):
        """Vòng lặp của đội vừa có kế hoạch tốt hơn: ghi lại để vẽ biểu đồ và báo cho giao diện."""
        with self.lock:
            self._harvest()
            best = self.loop.re_nhat()
            if best is None:  # có sơ đồ rồi nhưng chưa ghép được thành kế hoạch đúng đơn
                return
            fabric = self.loop.vai(best)
            if fabric < self.fabric - 1e-6:
                self.current, self.fabric = dict(self.loop.re_nhat()), fabric
                self.history.append((self.elapsed(), fabric))
                if self.on_change:
                    self.on_change(self)

    def usable_markers(self) -> dict[tuple, Marker]:
        with self.lock:
            return {r: self.cols[r].marker for r in self.usable()}

    def short_pass(self, secs: float):
        """Giác nhanh mọi tỷ lệ 1 đến 3 bộ, mỗi luồng một sơ đồ, hai lõi thay nhau.

        Có đơn hợp dựng theo hàng, có đơn hợp dựng theo khối, chênh tới 3 điểm. Nên khi đủ giờ, mỗi sơ đồ từ 2 bộ giác hai lượt nửa giờ, mỗi lượt một kiểu:
        bản tốt hơn được giữ, còn chênh lệch trung bình cho biết kiểu nào hợp với đơn này để dùng cho các lượt dựng sau.
        """
        todo = [r for r in self.short if self.is_short(r)]
        floor = 0.0
        if len(self.p.sizes) > MANY:  # chia đều thì mỗi lượt dưới 0,2 giây và bị bỏ: chỉ giác phần đầu danh sách cho đủ giờ
            todo, floor = todo[: max(len(self.p.sizes), int(secs * self.workers / SHORT_MIN))], 0.25
            one = [r for r in todo if sum(r) == 1]  # mỗi cỡ một sơ đồ 1 bộ là phần bắt buộc, được lấn giờ của các chặng sau
            self._parallel([(self.cols[r], floor, "new") for r in one], 0.6 * self._left())
            todo = [r for r in todo if sum(r) > 1]
            secs = max(0.0, secs - self.elapsed())
            if not todo or not secs:
                return
        rate = secs * self.workers / sum(self.area[r] for r in todo)
        both = {r for r in todo if self.learn and sum(r) > 1 and rate * self.area[r] >= 2 * PROBE
                and so_do_can(self.p, self.st, {s: k for s, k in zip(self.p.sizes, r) if k})}
        jobs = [(self.cols[r], max(floor, rate * self.area[r] / (2 if r in both else 1)), how)
                for r in todo for how in (("rows", "blocks") if r in both else ("new",))]
        self._parallel(jobs, secs * 1.3)
        for r in both:
            self.cols[r].runs = 1
        done = {r: t["rows"] - t["blocks"] for r, t in self.trial.items() if len(t) == 2}
        most = min(3, max(map(sum, done), default=0))
        gap = sorted(d for r, d in done.items() if sum(r) >= most)
        if len(gap) > 2:  # bỏ cặp chênh nhất ở mỗi đầu rồi lấy trung bình
            self.lean = sum(gap[1:-1]) / (len(gap) - 2)

    def builder(self, turn: int) -> tuple:
        """Cờ của lượt dựng mới: kiểu hợp với đơn này; hai kiểu ngang nhau thì thay phiên."""
        return ROWS if (self.lean > 0 if abs(self.lean) > SURE else turn % 2) else BLOCKS

    def is_short(self, ratio: tuple[int, ...]) -> bool:
        """Sơ đồ thuộc chặng ngắn: tối đa 3 bộ, hoặc dài không quá vài bộ thường khi bộ rập nhỏ."""
        return sum(ratio) <= 3 or self.scan_all or (ratio in self.short and self.area[ratio] <= 4 * MIN_LENGTH * self.p.W)

    def short_burst(self, secs: float, jobs_at_once: int | None = None):
        """Mỗi luồng giác tiếp một sơ đồ ngắn có triển vọng bớt vải nhất theo giá bóng."""
        jobs = []
        for _ in range(jobs_at_once or self.workers):
            pick = self._pick()
            if pick is None:
                break
            self.cols[pick[0]].busy = True
            jobs.append((self.cols[pick[0]], secs, pick[2]))
        self._parallel(jobs, secs * 1.3)

    def _parallel(self, jobs, limit: float):
        end = self.elapsed() + limit

        def one(job):
            c, secs, how = job
            secs = min(secs, end - self.elapsed(), self._left() - 0.4)
            if sum(c.ratio) == 1 and c.marker is None and secs <= 0.2 and self._left() > 0.6:
                secs = min(0.35, self._left() - 0.4)
            if secs > 0.2 and not self.stop_event.is_set():
                self._attempt(c, secs, how)
            c.busy = False

        with ThreadPoolExecutor(self.workers) as ex:
            list(ex.map(one, jobs))

    def _attempt(self, c: Column, secs: float, how: str):
        """Một lượt giác cho một cột. Lỗi của lõi được ghi lại ở cột, không văng ra ngoài."""
        c.busy = True
        c.runs += 1
        seed = 1 + self.seed * 104_729 + c.runs * 7919 + sum(k * 31**i for i, k in enumerate(c.ratio))
        try:
            self._nest(c, secs, how, seed)
        except NestError as e:
            c.failed = str(e)
            if sum(c.ratio) == 1:
                self.message = str(e)
        finally:
            c.busy = False

    def _harvest(self):
        for v, m in self.loop.markers().items():
            c = self.cols.setdefault(v, Column(v))
            self.area.setdefault(v, self._area(v))
            if m is not c.marker:
                c.offer(m)

    def _run_team(self) -> list[Plan]:
        """Chạy vòng lặp của đội trong luồng riêng để luôn trả kết quả đúng hạn, kể cả khi vòng lặp kẹt hoặc gặp lỗi."""
        from .team import TeamLoop  # nạp khi cần, vì kéo theo cả gói ke_hoach

        self.loop = TeamLoop(self)

        def work():
            try:
                if not self.loop.chay() and len(self.p.sizes) > MANY:
                    self.crashed = True
            except Exception:  # lỗi ở phần sơ đồ dài không được làm mất các sơ đồ đã giác
                self.crashed = True
                traceback.print_exc()

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        thread.join(self._left() + 2)
        if thread.is_alive():
            self.crashed = True
            print("Vòng lặp sơ đồ dài quá hạn, dùng các sơ đồ đã có.", file=sys.stderr)
            self.stop()
        else:
            self._harvest()
        if self.crashed and self._left() > MIN_RESCUE:
            return self._run_columns()
        return self.plans()

    def _run_columns(self) -> list[Plan]:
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
        if len(self.p.sizes) > MANY:  # vào đây khi còn cỡ chưa có sơ đồ dùng được: giác các cỡ đó trước
            done = self.usable()
            singles = [r for r in singles if r not in done] or singles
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
            with self.lock:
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
                k = sum(r)
                if c.busy or c.failed or r not in self.short:  # sơ đồ dài do vòng lặp của đội lo
                    continue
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
        return best.ratio, step * (0.6 + 0.2 * k), self._turn(best)

    def _turn(self, c: Column) -> str:
        """Lượt kế tiếp của một sơ đồ ngắn: dựng mới hay ép tiếp bản đang có."""
        if self.press and self.cores == "team":
            return "warm" if c.marker and c.runs % 4 else "new"
        return "new" if c.runs < 2 or c.runs % 3 == 0 else "warm"

    def _worker(self):
        while not self.stop_event.is_set() and self._left() > 0.8:
            with self.lock:
                job = next(self.queue)
                if job:
                    ratio, secs, how = job
                    self.cols[ratio].busy = True
            if job is None:  # mọi cột đang bận hoặc đã lỗi
                time.sleep(0.1)
                continue
            self._attempt(self.cols[ratio], max(0.5, min(secs, self._left() - 0.3)), how)
            self._resolve()

    def _nest(self, c: Column, secs: float, how: str, seed: int):
        ratio = {s: k for s, k in zip(self.p.sizes, c.ratio) if k}
        warm = how == "warm" and c.marker
        # Ép tiếp bằng lõi so-do: từ cùng một bản, cùng số giây thì bớt vải hơn hẳn nester ép tiếp hoặc dựng lại từ đầu.
        press = (warm and self.cores == "team" and self.press and so_do_can(self.p, self.st, ratio)
                 and not (self.can_loosen and c.runs % 4 == 3))  # tự do: thỉnh thoảng để nester ép, vì có bản so-do không gỡ được chỗ chạm khít
        old_core = press or how in ("rows", "blocks") or not warm and so_do_can(self.p, self.st, ratio) and self._old_core_turn(c.runs)
        if self.cores in ("so_do", "nester"):
            old_core = self.cores == "so_do"
            warm = warm and not old_core
        if press:
            job = SoDoJob(self.p, ratio, self.st, secs, seed, start=c.marker, loose=self.can_loosen)
        elif old_core:
            kind = {"rows": ROWS, "blocks": BLOCKS}.get(how) or (self.builder(c.runs) if self.trial and sum(c.ratio) > 1 else ())
            job = SoDoJob(self.p, ratio, self.st, secs, seed, kind, loose=self.loose_build)
        else:
            job = NestJob(self.p, ratio, self.st, secs, seed, c.marker.items if warm else None, c.marker.length if warm else 0.0)
        while job.running():
            job.thread.join(0.2)
            # Lõi so-do chỉ ghi kết quả khi xong; nó tự dừng đúng hạn nên chỉ cắt ngang khi người dùng bấm dừng.
            if self.stop_event.is_set() or self._left() < (-3 if old_core else 0.1):
                job.stop()
        if old_core and not press and self._loose(c.ratio, job.marker):
            retry = NestJob(self.p, ratio, self.st, RETRY, seed)
            if retry.best() and (job.marker is None or retry.marker.length < job.marker.length):
                job = retry
        if job.marker is None:
            if job.error:
                raise NestError(job.error)
            return
        m = job.marker
        m.seconds = c.seconds = c.seconds + time.monotonic() - job.t0
        with self.lock:
            c.offer(m)
            if how in ("rows", "blocks"):
                self.trial.setdefault(c.ratio, {})[how] = 100 * self.area[c.ratio] / (self.p.W * m.length)

    def _old_core_turn(self, run: int) -> bool:
        """Hai lõi thay nhau để đổi cách tìm. Lõi so-do mở đầu, riêng chế độ tự do thì lõi nester: đo 8 sơ đồ ngắn hơn 0,4 điểm."""
        return run % 3 == 2 if self.st.mode == "free" and not self.loose_build else run % 3 != 0

    def _loose(self, ratio: tuple[int, ...], m: Marker | None) -> bool:
        """Lõi so-do đôi khi không gỡ được vài hình chữ nhật giống nhau và trả về sơ đồ dài vô lý."""
        widest = max(p.width for p, n in ((p, ratio[self.p.sizes.index(p.size)]) for p in self.p.pieces) if n)
        return m is None or m.length > max(1.02 * widest, 1.7 * self.area[ratio] / self.p.W)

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
        many = len(self.p.sizes) > MANY  # nhiều cỡ thì CP-SAT ít khi chứng minh xong, dùng hết giờ được cấp
        best = self.master.choose(cols, seconds=1.5 if many else 8, hint=self.current) if cols else None
        if best is None:
            if self.message:
                raise Infeasible(self.message)
            raise Infeasible(self._why())
        out, seen = [self._plan("fabric", "Ít vải nhất", best, cap)], [best]
        least = sum(cols[r] * n for r, n in best.items())
        for goal in ("spreads", "markers", "fabric", "fabric"):
            if len(out) >= 3:
                break
            sol = None
            for slack in (1.02, 1.05, math.inf):  # phương án ít bàn, ít sơ đồ vẫn phải tốn vải gần bằng phương án tốt nhất, nếu được
                sol = sol or self.master.choose(cols, goal, cap, 0.3 if many else 2, ban=[set(s) for s in seen], most=slack * least)
            if sol and sol not in seen:
                plan = self._plan(goal, "", sol, cap)
                # Chỉ gọi là "ít bàn nhất", "ít sơ đồ nhất" khi đúng là ít hơn mọi phương án đứng trước.
                if goal == "spreads" and plan.spreads < min(x.spreads for x in out):
                    plan.title = "Ít bàn trải nhất"
                elif goal == "markers" and len(sol) < min(len(x.rows) for x in out):
                    plan.title = "Ít sơ đồ khác nhau nhất"
                else:
                    plan.key, plan.title = f"other{len(out)}", "Tổ hợp sơ đồ khác"
                out.append(plan)
                seen.append(sol)
        self._same_ratio_plans(out, best, cap)
        return out

    def _same_ratio_plans(self, out: list[Plan], best: dict[tuple, int], cap: int):
        """Giới hạn quá chặt (ví dụ tối đa 1 bộ) thì chỉ có một cách chia bộ. Khi đó đổi cách xếp để vẫn có đủ 3 phương án."""
        lim = (self.lim.table_mm + 0.005) if self.lim.table_mm else math.inf
        used = [self.cols[r].marker.items for r in best]
        for r, m in self._other_layouts(best):
            if len(out) >= 3:
                return
            if m is None or m.length > lim or m.items in used:
                continue
            used.append(m.items)
            plan = self._plan(f"other{len(out)}", "Cùng tỷ lệ cỡ, cách xếp khác", best, cap)
            for row in plan.rows:
                if row.marker is self.cols[r].marker:
                    row.marker = m
            out.append(plan)

    def _other_layouts(self, best: dict[tuple, int]):
        """Cách xếp khác của các sơ đồ trong kế hoạch: bản dự phòng đang có trước, thiếu thì giác nhanh thêm."""
        cost = {r: (self.cols[r].spare.length - self.cols[r].marker.length) * n for r, n in best.items() if self.cols[r].spare}
        for r in sorted(cost, key=cost.get):
            yield r, self.cols[r].spare
        for seed in range(1, 4):
            for r in sorted(best, key=best.get):
                yield r, NestJob(self.p, {s: k for s, k in zip(self.p.sizes, r) if k}, self.st, RETRY, seed).best()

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
