"""Bộ lập kế hoạch của đội (ke_hoach/chay.py), chỉnh lại cho luật chung kết và nối vào chung_ket.

Giữ nguyên ý chính của bản cũ: học một mô hình "chừng này bộ mỗi cỡ thì dài bao nhiêu", để CP-SAT đề xuất các sơ đồ dài trộn cỡ,
giác thật, đo lại rồi chọn lại, sau đó dồn giờ cho các sơ đồ của kế hoạch tốt nhất. Phần thay đổi:
- Chỉ còn một mục tiêu là ít vải: không tính tiền một lần cắt, thừa đầu bàn, hay cách cắt riêng từng cỡ.
- Giữ mọi sơ đồ đã giác làm "cột"; cuối cùng quy hoạch nguyên chọn lại chính xác trên tất cả các cột đó.
"""
from __future__ import annotations

import math
import sys
import tempfile
import threading
from dataclasses import replace
from pathlib import Path

from .nest import SO_DO, SO_DO_MODE, Marker, NestJob, SoDoJob, so_do_can, tighter

sys.path.append(str(Path(__file__).resolve().parent.parent.parent))
from ke_hoach import chay as old  # noqa: E402
from ke_hoach import chon as old_chon  # noqa: E402
from ke_hoach import doan_dai  # noqa: E402

JOIN = 0.001  # mm chừa giữa hai khối nối đuôi, để sai số làm tròn không thành chồng
TABLE = 10_000.0  # mm, mức dài nhất tự chọn khi người dùng không nhập bàn cắt
ROWS = ("--hang", "1", "--hang-lon", "0.12", "--hang-phan", "0.5")  # dựng theo hàng: cờ của bản cũ, hợp với sơ đồ dài
BLOCKS = ("--hang", "0")  # dựng theo khối: hợp với sơ đồ ngắn
MIN_RUN = 2.0
SHORT = 3  # sơ đồ từ 4 bộ trở lên coi là dài


class TeamLoop(old.Lap):
    """Vòng lặp của bản cũ, thay phần gọi lõi và phần chia giờ."""

    def __init__(self, planner):
        self.pl, p, lim = planner, planner.p, planner.lim
        self.margin_w = p.W - 2 * planner.st.margin
        table = lim.table_mm or TABLE
        cd = {"kho_mm": self.margin_w, "dai_ban_mm": table + (0.005 if lim.table_mm else 0), "dau_ban_mm": 0, "max_bo": lim.max_sets or 60,
              "max_lop": max(p.order.values()), "min_lop": 1, "lop_chan": False, "cat_du": 0, "max_lan_cat": 12, "gia_cat_m": 0,
              "ten_co": list(p.sizes)}
        self.tmp = tempfile.TemporaryDirectory(prefix="ck")
        self.saved: dict[tuple, float] = {}
        self.saved_mode: dict[tuple, str] = {}
        self.runs: dict[tuple, int] = {}
        self.jobs: set = set()
        self.guard = threading.Lock()
        old_chon.KHE = planner.st.gap + JOIN
        ml = None
        if planner.ml:  # mô hình cây học sẵn của đội (nhánh ml-ke-hoach) đoán sơ đồ nào sẽ khít trước khi giác thật
            sizes = [{"pieces": [{"vertices": x.vertices, "quantity": x.quantity} for x in p.pieces if x.size == s]} for s in p.sizes]
            ml = doan_dai.Don(sizes, self.margin_w, SO_DO_MODE[planner.st.mode]), doan_dai.doc_mo_hinh()
        super().__init__(self.nest_one, [p.order[s] for s in p.sizes], [p.set_area[s] for s in p.sizes], cd, planner.T - 0.8,
                         bao=lambda s: None, tam=lambda _: planner.team_better(), luong=planner.workers, tron=True, nest=str(SO_DO), ml=ml)

    def con(self) -> float:
        return 0.0 if self.pl.stop_event.is_set() else super().con()

    # ---- gọi lõi ----------------------------------------------------------------------------------------------------
    def nest_one(self, v, giay, phan, seed, tiep=False, flags=None):
        p, st = self.pl.p, self.pl.st
        ratio = {s: n for s, n in zip(p.sizes, v) if n}
        if not so_do_can(p, st, ratio):  # mới ghim góc vài chi tiết: chỉ lõi nester theo được
            return self.nest_new(v, max(0.4, min(giay, self.con())), seed, max(1, int(self.luong * phan)))
        n = self.runs[v] = self.runs.get(v, 0) + 1
        mode = self.saved_mode.get(v, st.mode) if tiep else tighter(st) if n % 3 else st.mode
        keep = Path(self.tmp.name) / ("_".join(map(str, v)) + ".txt")
        fresh = keep.with_suffix(f".{seed}.{int(tiep)}")
        if flags is None:
            flags = ROWS if sum(v) > 2 else BLOCKS
        giay = max(0.4, min(giay, self.con()))
        job = SoDoJob(p, ratio, st, giay, seed + 1000 * self.pl.seed, flags, max(1, int(self.luong * phan)),
                      keep if tiep and v in self.saved else None, fresh, mode)
        self.wait(job, giay + 3)
        m = job.marker
        if m is None:
            return None
        if fresh.exists() and m.length < self.saved.get(v, math.inf):
            self.saved[v], self.saved_mode[v] = m.length, mode
            fresh.replace(keep)
        return {"length": m.length, "marker": m}

    def nest_new(self, v, giay, seed, luong=None):
        """Lõi nester: mỗi luồng một lượt với seed riêng, một nửa đi tiếp từ bản đang có."""
        p, st = self.pl.p, self.pl.st
        ratio = {s: n for s, n in zip(p.sizes, v) if n}
        cur = self.so_do[v]["marker"] if v in self.so_do else None
        jobs = [NestJob(p, ratio, st, giay, seed * 101 + k, *((cur.items, cur.length) if cur and k % 2 == 0 else ())) for k in range(luong or self.luong)]
        for j in jobs:
            self.wait(j, giay + 1)
        best = min((j.marker for j in jobs if j.marker), key=lambda m: m.length, default=None)
        return {"length": best.length, "marker": best} if best else None

    def wait(self, job, limit):
        while job.running() and job.thread.join(0.1) is None and job.running():
            limit -= 0.1
            if self.pl.stop_event.is_set() or limit < 0:
                job.stop()

    # ---- chia giờ ---------------------------------------------------------------------------------------------------
    def _chay_tron(self) -> bool:
        """Ba chặng: giác nhanh mọi sơ đồ ngắn; thử các sơ đồ dài do mô hình đề xuất; dồn giờ cho kế hoạch tốt nhất trên cả hai loại.

        Có mã hợp sơ đồ ngắn, có mã hợp sơ đồ dài (đo ngày 26/12), nên thử cả hai rồi để quy hoạch nguyên quyết định.
        """
        self.pl.short_pass(self.pl.share[0] * self.quy)
        self._take_short()
        self.tinh_noi()
        self.da_thu = set(self.so_do)
        self._chon_va_ghi()
        self._chon_cot()
        if 4 * min(self.dai(self.vec(s, 1)) for s in range(self.S)) < self.D and self.cd["max_bo"] > 3:
            den = (1 - self.pl.share[0] - self.pl.share[1]) * self.quy
            self._vong_ml(den) if self.ml else self._vong_tron(den)
        if not self.phuong_an():
            return False
        gio, lan, debt = {}, {}, {"dai": 0.0, "ngan": 0.0}
        while self.con() >= MIN_RUN:
            self._chon_cot()
            best = self.re_nhat()
            total = self.vai(best)
            long_part = sum(n * self.dai(v) for v, n in best if sum(v) > SHORT) / total
            debt["dai"] += long_part
            debt["ngan"] += 1 - long_part
            kind = max(debt, key=debt.get)
            debt[kind] -= 1
            if kind == "dai":
                self._ep(gio, lan, [(v, n) for v, n in best if sum(v) > SHORT])
            else:
                giay = max(MIN_RUN, 0.08 * self.quy)
                self.pl.short_burst(self.con() if self.con() - giay < MIN_RUN else giay)
                self._take_short()
        self._chon_cot()
        return True

    def _take_short(self):
        for v, m in self.pl.usable_markers().items():
            self.nhan(v, {"length": m.length, "marker": m})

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
            flags = {"rows": ROWS, "blocks": BLOCKS}.get(kind)
            k = self.nest_one(v, giay, 1.0, 10 + n, tiep=kind == "press", flags=flags)
        if self.nhan(v, k):
            self.tam(self)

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

    def close(self):
        self.tmp.cleanup()
