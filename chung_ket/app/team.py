"""Bộ lập kế hoạch của đội (ke_hoach/chay.py), chỉnh lại cho luật chung kết và nối vào chung_ket.

Giữ nguyên ý chính của bản cũ: học một mô hình "chừng này bộ mỗi cỡ thì dài bao nhiêu", để CP-SAT đề xuất các sơ đồ dài trộn cỡ,
giác thật, đo lại rồi chọn lại, sau đó dồn giờ cho các sơ đồ của kế hoạch tốt nhất. Phần thay đổi:
- Chỉ còn một mục tiêu là ít vải: không tính tiền một lần cắt, thừa đầu bàn, hay cách cắt riêng từng cỡ.
- Giữ mọi sơ đồ đã giác làm "cột"; cuối cùng quy hoạch nguyên chọn lại chính xác trên tất cả các cột đó.
"""
from __future__ import annotations

import math
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from .breed import PENALTY, moves, resize, twins
from .nest import SO_DO, SO_DO_MODE, Marker, NestJob, SoDoJob, so_do_can
from .plan import MANY, TABLE

sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from ke_hoach import chay as old  # noqa: E402
from ke_hoach import chon as old_chon  # noqa: E402
from ke_hoach import doan_dai  # noqa: E402

JOIN = 0.001  # mm chừa giữa hai khối nối đuôi, để sai số làm tròn không thành chồng
ROWS = ("--hang", "1", "--hang-lon", "0.12", "--hang-phan", "0.5")  # dựng theo hàng: cờ của bản cũ, hợp với sơ đồ dài
BLOCKS = ("--hang", "0")  # dựng theo khối: hợp với sơ đồ ngắn
MIN_RUN = 2.0
BREED_GAIN = 0.0005  # đoán bớt được ít hơn chừng này phần vải thì khỏi đổi cỡ
FOCUS = 4  # số sơ đồ dài giác thử cho kế hoạch tập trung
FILL = 1.5  # giây mỗi lượt giác chen vào lúc bộ chọn kế hoạch đang tính


def mixed(m: Marker) -> bool:
    """Có bộ nào gồm chi tiết khác chiều nhau không."""
    return len({(it.set_id, it.rot) for it in m.items}) > len({it.set_id for it in m.items})


class TeamLoop(old.Lap):
    """Vòng lặp của bản cũ, thay phần gọi lõi và phần chia giờ."""

    def __init__(self, planner):
        self.pl, p, lim = planner, planner.p, planner.lim
        self.margin_w = p.W - 2 * planner.st.margin
        table = (lim.table_mm or TABLE) - planner.st.margin  # chiều dài sơ đồ đã gồm biên đầu, còn phải chừa biên cuối
        cd = {"kho_mm": self.margin_w, "dai_ban_mm": table + (0.005 if lim.table_mm else 0), "dau_ban_mm": 0, "max_bo": lim.max_sets or 60,
              "max_lop": max(p.order.values()), "min_lop": 1, "lop_chan": False, "cat_du": 0, "max_lan_cat": max(12, 2 * len(p.sizes)), "gia_cat_m": 0,
              "ten_co": list(p.sizes)}
        self.drafts: dict[tuple, Marker] = {}  # bản ngắn nhất của từng sơ đồ, kể cả bản còn dài hơn bàn cắt
        self.jobs: set = set()
        self.guard = threading.Lock()
        self.twin = twins(p)
        self.bred: set = set()  # (sơ đồ mới, sơ đồ gốc, chiều dài gốc) đã thử
        self.active = 0  # số lượt giác sơ đồ dài đang chạy
        old_chon.KHE = planner.st.gap + JOIN - planner.st.margin  # hai khối nối đuôi chỉ cần một biên đầu
        ml = None
        if planner.ml:  # mô hình cây học sẵn của đội (nhánh ml-ke-hoach) đoán sơ đồ nào sẽ khít trước khi giác thật
            sizes = [{"pieces": [{"vertices": x.vertices, "quantity": x.quantity} for x in p.pieces if x.size == s]} for s in p.sizes]
            ml = doan_dai.Don(sizes, self.margin_w, SO_DO_MODE[planner.st.mode]), doan_dai.doc_mo_hinh()
        super().__init__(self.nest_one, [p.order[s] for s in p.sizes], [p.set_area[s] for s in p.sizes], cd, planner.T - 0.8,
                         bao=lambda s: None, tam=lambda _: planner.team_better(), luong=planner.workers, tron=True, nest=str(SO_DO), ml=ml)

    def con(self) -> float:
        return 0.0 if self.pl.stop_event.is_set() else super().con()

    # ---- gọi lõi ----------------------------------------------------------------------------------------------------
    def nest_one(self, v, giay, phan, seed, tiep=False, flags=None, loose=False):
        p, st = self.pl.p, self.pl.st
        ratio = {s: n for s, n in zip(p.sizes, v) if n}
        if not so_do_can(p, st, ratio):  # mới ghim góc vài chi tiết: chỉ lõi nester theo được
            return self.nest_new(v, max(0.4, min(giay, self.con())), seed, max(1, int(self.luong * phan)))
        cur = self.drafts.get(v) if tiep else None
        # Bản đang có đã xoay riêng từng chi tiết thì phải ép tiếp ở dạng đó.
        loose = self.pl.can_loosen and (loose or self.pl.loose_build or bool(cur and mixed(cur)))
        if flags is None:
            flags = ROWS if sum(v) > 2 else BLOCKS
        giay = max(0.4, min(giay, self.con()))
        job = SoDoJob(p, ratio, st, giay, seed + 1000 * self.pl.seed, flags, max(1, int(self.luong * phan)), cur, loose)
        self.wait(job, giay + 3)
        return self.keep(v, job.marker)

    def nest_new(self, v, giay, seed, luong=None):
        """Lõi nester: mỗi luồng một lượt với seed riêng, một nửa đi tiếp từ bản đang có."""
        p, st = self.pl.p, self.pl.st
        ratio = {s: n for s, n in zip(p.sizes, v) if n}
        cur = self.drafts.get(v)
        jobs = [NestJob(p, ratio, st, giay, seed * 101 + k, *((cur.items, cur.length) if cur and k % 2 == 0 else ())) for k in range(luong or self.luong)]
        for j in jobs:
            self.wait(j, giay + 1)
        best = min((j.marker for j in jobs if j.marker), key=lambda m: m.length, default=None)
        return self.keep(v, best)

    def keep(self, v, m: Marker | None):
        """Nhớ bản ngắn nhất để lượt sau ép tiếp, trả về đúng dạng mà vòng lặp của bản cũ cần."""
        if m is None:
            return None
        if v not in self.drafts or m.length < self.drafts[v].length:
            self.drafts[v] = m
        return {"length": m.length, "marker": m}

    def wait(self, job, limit):
        with self.guard:
            self.active += 1
        try:
            while job.running() and job.thread.join(0.1) is None and job.running():
                limit -= 0.1
                if self.pl.stop_event.is_set() or limit < 0:
                    job.stop()
        finally:
            with self.guard:
                self.active -= 1

    def _fill(self, off: threading.Event):
        """Bộ chọn kế hoạch tính một mình thì gần 4 nhân ngồi chơi: dùng chúng ép tiếp sơ đồ ngắn, chừa một nhân cho bộ chọn.

        Chỉ ghi vào các cột của Planner; vòng lặp chính tự lấy về bằng `_take_short` ở chỗ an toàn.
        """
        while not off.is_set() and self.con() > FILL + 1:
            if self.active or not self.pl.usable_markers():
                off.wait(0.05)
            else:
                self.pl.short_burst(FILL, max(1, self.luong - 1))
                off.wait(0.01)  # không còn sơ đồ nào để giác thì cũng không quay vòng chiếm CPU

    def _xep_moi(self, viec, giay):
        self._take_short()
        super()._xep_moi(viec, giay)

    def chon_lai(self):
        """Nhiều cỡ: chon.py duyệt 3^S nhóm cỡ, không kịp giờ. Chọn thẳng trên các cột đã giác."""
        if self.S <= MANY:
            return super().chon_lai()
        cols = {v: k["length"] for v, k in self.so_do.items()}
        sol = self.pl.master.choose(cols, seconds=max(0.5, min(3.0, 0.03 * self.quy)), hint=dict(self.re_nhat() or []))
        if sol:
            self._them(sorted(sol.items(), key=lambda x: (-x[1], x[0])))

    def chay(self) -> bool:
        """Nhiều cỡ mà chưa ghép được kế hoạch thì để Planner giác tiếp theo cột; đường dự phòng cũ duyệt 2^S nhóm cỡ, hết bộ nhớ."""
        return super().chay() if self.S <= MANY else self._chay_tron()

    def _ket_vong(self, *a):
        if self.S <= MANY:  # nhiều cỡ: `_chon_cot` chốt chính xác trên cùng các sơ đồ đó, nhanh hơn
            super()._ket_vong(*a)

    def _chon_va_ghi(self):
        if self.S <= MANY:
            return super()._chon_va_ghi()
        self.chon_lai()  # không cần đủ bảng nối đuôi của từng cỡ
        if self.phuong_an():
            self.tam(self)

    # ---- chia giờ ---------------------------------------------------------------------------------------------------
    def _chay_tron(self) -> bool:
        """Ba chặng: giác nhanh mọi sơ đồ ngắn; thử các sơ đồ dài do mô hình đề xuất; dồn giờ cho kế hoạch tốt nhất trên cả hai loại.

        Có mã hợp sơ đồ ngắn, có mã hợp sơ đồ dài (đo ngày 26/12), nên thử cả hai rồi để quy hoạch nguyên quyết định.
        """
        self.pl.short_pass(self.pl.share[0] * self.quy)
        self._take_short()
        self.tinh_noi()
        self.da_thu = set(self.so_do)
        off = threading.Event()
        filler = threading.Thread(target=self._fill, args=(off,), daemon=True)
        if self.pl.fill and self.pl.press and self.luong >= 2:
            filler.start()
        self._chon_va_ghi()
        self._chon_cot()
        try:
            if 4 * min(self.dai(self.vec(s, 1)) for s in range(self.S)) < self.D and self.cd["max_bo"] > 3:
                if self.pl.focus:
                    self._tap_trung(FOCUS)
                den = (1 - self.pl.share[0] - self.pl.share[1]) * self.quy
                self._vong_ml(den) if self.ml else self._vong_tron(den)
        finally:
            off.set()
        if filler.is_alive():
            filler.join(FILL + 1)
        self._take_short()
        if not self.phuong_an():
            return False
        gio, lan, debt = {}, {}, {"dai": 0.0, "ngan": 0.0}
        rest = False
        while self.con() >= MIN_RUN:
            self._chon_cot()
            rest = not rest and self.pl.breed and self._breed(lan)
            if rest:
                continue
            best = self.re_nhat()
            total = self.vai(best)
            long_part = sum(n * self.dai(v) for v, n in best if not self.pl.is_short(v)) / total
            debt["dai"] += long_part
            debt["ngan"] += 1 - long_part
            kind = max(debt, key=debt.get)
            debt[kind] -= 1
            if kind == "dai":
                self._ep(gio, lan, [(v, n) for v, n in best if not self.pl.is_short(v)])
            else:
                giay = max(MIN_RUN, 0.08 * self.quy)
                self.pl.short_burst(self.con() if self.con() - giay < MIN_RUN else giay)
                self._take_short()
        self._chon_cot()
        return True

    def _tap_trung(self, k: int):
        """Kế hoạch tập trung: một hoặc hai sơ đồ dài phủ gần hết đơn, phần lẻ để cho sơ đồ ngắn.

        Ít sơ đồ khác nhau thì mỗi sơ đồ được giác lâu hơn. Phần lẻ tính theo giá bóng của các sơ đồ đã giác.
        """
        cols = {v: x["length"] for v, x in self.so_do.items()}
        sol = self.pl.master.prices(cols)
        if sol is None:
            return
        price, flow = sol
        W, S, Q = self.margin_w, range(self.S), self.Q
        eff = sum(self._A(v) * f for v, f in flow.items()) / (W * sum(cols[v] * f for v, f in flow.items()))
        total, most = sum(q * a for q, a in zip(Q, self.A)), self.cd["max_bo"]
        room = 0.985 * self.D * W * (eff + 0.01)  # diện tích rập nhiều nhất trên một sơ đồ

        def cost(v, p):  # mét vải đoán: sơ đồ chiếm nhiều vải được giác lâu nên khít hơn
            a = self._A(v)
            return p * a / (W * (eff + 0.012 + 0.004 * math.log2(p * a / total)))

        def mains(need):
            out = {}
            for p in range(1, max(need) + 1):
                v = tuple(n // p for n in need)
                if 4 <= sum(v) <= most and self._A(v) <= room and v not in out:
                    out[v] = min(n // x for n, x in zip(need, v) if x)  # số lớp nhiều nhất của cách phối này
            return out

        plans = []
        for v, p in mains(Q).items():
            for u, pu in ((v, p), *((tuple(x - (i == j) for i, x in enumerate(v)), p) for j in S if v[j] and sum(v) > 4)):
                pu = min(n // x for n, x in zip(Q, u) if x)
                rest = [n - pu * x for n, x in zip(Q, u)]
                one = cost(u, pu)
                plans.append((one + sum(r * c for r, c in zip(rest, price)), (u,)))
                for t, pt in mains(rest).items() if any(rest) else ():
                    left = [n - pt * x for n, x in zip(rest, t)]
                    plans.append((one + cost(t, pt) + sum(r * c for r, c in zip(left, price)), (u, t)))
        todo = []
        for _, vs in sorted(plans):
            todo += [v for v in vs if v not in todo and v not in self.so_do]
            if len(todo) >= k:
                break
        for v in todo[:k]:
            self.da_thu.add(v)
            self.nhan(v, self.nest_one(v, 0.03 * self.quy, 1.0, 5))
        self.tinh_noi()
        self._chon_cot()
        self.tam(self)

    def _take_short(self):
        for v, m in self.pl.usable_markers().items():
            self.nhan(v, self.keep(v, m))

    def _ep(self, gio, lan, rows):
        """Một lượt giác kỹ, dùng mọi luồng, cho sơ đồ dài đang ăn nhiều vải nhất."""
        load = {v: n * self.dai(v) for v, n in rows}
        total = sum(x ** 0.7 for x in load.values())
        left = self.con()
        v = max(load, key=lambda v: load[v] ** 0.7 / (gio.get(v, 0.0) + 0.02 * self.quy))
        giay = min(left, max(MIN_RUN, 0.014 * self.quy, 0.33 * left * load[v] ** 0.7 / total))
        if left - giay < MIN_RUN:
            giay = left
        n = lan.get(v, 0)
        lan[v], gio[v] = n + 1, gio.get(v, 0.0) + giay
        self.da_thu.add(v)
        kind = self.pl.cycle[n % len(self.pl.cycle)]
        if kind == "nester":
            k = self.nest_new(v, giay, 10 + n)
        else:
            flags = {"rows": ROWS, "turn": ROWS, "blocks": BLOCKS}.get(kind)
            k = self.nest_one(v, giay, 1.0, 10 + n, tiep=kind in ("press", "loose"), flags=flags, loose=kind in ("loose", "turn"))
        if self.nhan(v, k):
            self.tam(self)

    def _breed(self, lan) -> bool:
        """Đổi cỡ vài bộ của các sơ đồ khít nhất để có những sơ đồ mà kế hoạch còn thiếu. False nếu không thấy lợi."""
        p, W = self.pl.p, self.margin_w
        if self.twin is None or self.S < 2 or self.pl.st.pins or not SO_DO.exists():
            return False
        order = sorted(range(self.S), key=lambda i: self.A[i])
        cols = {v: k["length"] for v, k in self.so_do.items()}
        eff = {v: self._A(v) / W / d for v, d in cols.items()}
        parents = sorted((v for v in cols if sum(v) > 1), key=lambda v: -eff[v])[:8]
        guess, source = dict(cols), {}
        for v in parents:
            for u, far in moves(v, order, max(1, min(4, sum(v) // 2))).items():
                d = self._A(u) / W / eff[v] * (1 + PENALTY * far)
                if d <= self.D and d < guess.get(u, math.inf) * 0.999 and (u, v, cols[v]) not in self.bred and all(n <= q for n, q in zip(u, self.Q)):
                    guess[u], source[u] = d, v
        now, then = self.pl.master.prices(cols), self.pl.master.prices(guess)
        if not source or now is None or then is None:
            return False
        cost = [sum(c[v] * x for v, x in sol[1].items()) for c, sol in ((cols, now), (guess, then))]
        todo = sorted((u for u, x in then[1].items() if x > 0.5 and u in source), key=lambda u: -then[1][u] * guess[u])[: self.luong]
        if not todo or cost[1] > cost[0] * (1 - BREED_GAIN):
            return False
        threads = max(1, self.luong // len(todo))
        scale = max(1.0, (self.quy / 60) ** 0.5)

        def one(u):
            v = source[u]
            self.bred.add((u, v, cols[v]))
            m = resize(p, self.twin, self.so_do[v]["marker"], u, self.pl.st.margin)
            giay = max(MIN_RUN, min(8.0, 0.6 * sum(u)) * scale / threads)
            job = SoDoJob(p, m.ratio, self.pl.st, min(giay, self.con()), 1 + len(self.bred) + 1000 * self.pl.seed, ROWS, threads, m,
                          self.pl.can_loosen and mixed(m))
            self.wait(job, giay + 3)
            return self.keep(u, job.marker)

        with ThreadPoolExecutor(len(todo)) as ex:
            for u, k in zip(todo, ex.map(one, todo)):
                self.da_thu.add(u)
                lan.setdefault(u, 1)  # lượt sau ép tiếp, không dựng lại từ đầu
                self.nhan(u, k)
        self.tinh_noi()
        self._chon_cot()
        self.tam(self)
        return True

    def _phuong_an_khac(self, *a):
        """Bản cũ tìm thêm phương án hơn kém một lần cắt; ở đây các phương án khác chọn từ kho cột nên bỏ."""

    # ---- kết quả ----------------------------------------------------------------------------------------------------
    def markers(self) -> dict[tuple, Marker]:
        """Mọi sơ đồ đã có, kể cả sơ đồ ghép từ các khối nối đuôi trong những kế hoạch đã xét."""
        out = {v: k["marker"] for v, k in self.so_do.items()}
        for v in {v for kh in self.phuong_an() + self.kho_rieng for v, _ in kh}:
            parts = self.khoi(v)
            if v not in out or len(parts) > 1:
                items, x, sid = [], 0.0, 0
                for u in parts:
                    m = self.so_do[u]["marker"]
                    items += [replace(it, x=it.x + x, set_id=it.set_id + sid) for it in m.items]
                    x, sid = x + m.length + old_chon.KHE, sid + sum(u)
                ratio = {s: n for s, n in zip(self.pl.p.sizes, v) if n}
                out[v] = Marker(ratio, items, x - old_chon.KHE)
        return {v: m for v, m in out.items() if m.length <= self.D}
