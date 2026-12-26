"""Gọi lõi giác C++ (engine/nester) và chuyển qua lại giữa rập và vị trí đặt."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .model import MODES, Problem

ROOT = Path(__file__).resolve().parent.parent
ENGINE = Path(os.environ.get("NESTER", ROOT / "engine" / ("nester.exe" if os.name == "nt" else "nester")))


class NestError(RuntimeError):
    pass


@dataclass
class Placed:
    """Một chi tiết trên sơ đồ. (x, y) là vectơ dời T trong công thức Q = T + Rot(θ)·P của đề."""

    piece: int  # chỉ số trong Problem.pieces
    set_id: int
    x: float = 0.0
    y: float = 0.0
    rot: int = 0  # 0 hoặc 180
    locked: bool = False
    pin: int | None = None  # góc người dùng ghim ở chế độ tự do
    placed: bool = False

    def vertices(self, problem: Problem) -> list[list[float]]:
        s = -1.0 if self.rot == 180 else 1.0
        return [[self.x + s * x, self.y + s * y] for x, y in problem.pieces[self.piece].vertices]


@dataclass
class Marker:
    ratio: dict[str, int]
    items: list[Placed]
    length: float = float("inf")
    seconds: float = 0.0  # tổng thời gian máy đã dùng cho sơ đồ này

    @property
    def sets(self) -> int:
        return sum(self.ratio.values())


@dataclass
class Settings:
    mode: str = "set_way"
    margin: float = 0.0  # chừa biên mỗi bên khổ vải (mm)
    gap: float = 0.0  # khe tối thiểu giữa hai chi tiết (mm)
    pins: dict[str, int] = field(default_factory=dict)  # "id|size" hoặc "id" -> 0/180, chỉ dùng ở chế độ tự do


def pin_of(problem: Problem, st: Settings, piece: int) -> int | None:
    if st.mode != "free":
        return None
    p = problem.pieces[piece]
    return st.pins.get(f"{p.id}|{p.size}", st.pins.get(p.id))


def new_items(problem: Problem, ratio: dict[str, int], st: Settings) -> list[Placed]:
    items, sid = [], 0
    for size, n in ratio.items():
        for _ in range(n):
            sid += 1
            for k, p in enumerate(problem.pieces):
                if p.size == size:
                    items += [Placed(k, sid, pin=pin_of(problem, st, k)) for _ in range(p.quantity)]
    return items


def _encode(problem: Problem, items: list[Placed], st: Settings, seconds: float, seed: int, start: float) -> str:
    types = sorted({it.piece for it in items})
    tid = {p: k for k, p in enumerate(types)}
    sets = {s: k for k, s in enumerate(dict.fromkeys(it.set_id for it in items))}
    set_dir: dict[int, int] = {}
    if st.mode == "set_way":  # một chi tiết bị khóa thì cả bộ phải theo chiều của nó
        for it in items:
            if it.locked and set_dir.setdefault(it.set_id, it.rot) != it.rot:
                raise NestError("Một bộ có hai chi tiết đã khóa ngược chiều nhau, trái với chế độ “Mỗi bộ 1 chiều”.")
    out = [f"{problem.W!r} {st.margin!r} {st.gap!r} {MODES[st.mode]} {seconds!r} {seed} {start!r}", str(len(types))]
    for k in types:
        v = problem.pieces[k].vertices
        out.append(f"{len(v)} " + " ".join(f"{x!r} {y!r}" for x, y in v))
    sizes = {s: k for k, s in enumerate(problem.sizes)}
    out.append(str(len(items)))
    for it in items:
        pin = set_dir.get(it.set_id) if st.mode == "set_way" else it.pin
        out.append(
            f"{tid[it.piece]} {sets[it.set_id]} {sizes[problem.pieces[it.piece].size]} {int(it.locked)} "
            f"{-1 if pin is None else pin // 180} {int(it.placed)} {it.x!r} {it.y!r} {it.rot // 180}"
        )
    return "\n".join(out) + "\n"


class NestJob:
    """Một lượt giác chạy trong tiến trình riêng. Đọc `marker` bất cứ lúc nào để lấy bản tốt nhất đang có."""

    def __init__(self, problem: Problem, ratio: dict[str, int], st: Settings, seconds: float, seed: int = 1,
                 items: list[Placed] | None = None, start: float = 0.0, on_better=None):
        self.ratio, self.items, self.on_better = ratio, items or new_items(problem, ratio, st), on_better
        self.marker: Marker | None = None
        self.error: str | None = None
        self.t0 = time.monotonic()
        text = _encode(problem, self.items, st, seconds, seed, start)
        self.proc = subprocess.Popen([str(ENGINE), "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        self.thread = threading.Thread(target=self._read, args=(text,), daemon=True)
        self.thread.start()

    def _read(self, text: str):
        try:
            self.proc.stdin.write(text)
            self.proc.stdin.close()
        except OSError:
            pass
        for line in self.proc.stdout:
            tag, _, rest = line.partition(" ")
            if tag == "B":
                v = rest.split()
                if len(v) != 1 + 3 * len(self.items):
                    continue  # dòng bị cắt khi dừng giữa chừng
                items = [
                    Placed(it.piece, it.set_id, *((it.x, it.y) if it.locked else (float(v[3 * k + 1]), float(v[3 * k + 2]))),
                           180 * int(v[3 * k + 3]), it.locked, it.pin, True)
                    for k, it in enumerate(self.items)
                ]
                self.marker = Marker(dict(self.ratio), items, float(v[0]), time.monotonic() - self.t0)
                if self.on_better:
                    self.on_better(self.marker)
            elif tag == "E":
                self.error = rest.strip()
        self.proc.wait()

    def running(self) -> bool:
        return self.thread.is_alive()

    def stop(self):
        if self.proc.poll() is None:
            self.proc.kill()

    def best(self) -> Marker | None:
        """Chờ xong rồi trả bản tốt nhất, hoặc None khi không xếp được."""
        self.thread.join()
        return self.marker

    def result(self) -> Marker:
        self.thread.join()
        if self.marker is None:
            raise NestError(self.error or "Lõi giác dừng mà chưa có kết quả.")
        self.marker.seconds = time.monotonic() - self.t0
        return self.marker


def _old_core() -> Path:
    """Bản biên dịch PGO nhanh hơn, nên dùng khi có; không thì dùng bản thường."""
    base, ext = ROOT.parent / "solver_cpp" / "bin", ".exe" if os.name == "nt" else ""
    fast = base / f"nest_pgo{ext}"
    core = fast if fast.exists() else base / f"nest{ext}"
    newest = max((f.stat().st_mtime for f in (base.parent / "src").glob("*.*pp")), default=0)
    if core.exists() and core.stat().st_mtime < newest:  # lõi cũ không hiểu cờ mới nên mọi lượt giác bằng lõi này đều hỏng, mất vài điểm hiệu suất
        print("LƯU Ý: lõi giác cũ hơn mã nguồn, hãy chạy lại chung_ket/build.sh.", file=sys.stderr)
    return core


SO_DO = Path(os.environ.get("SO_DO") or _old_core())
LOOSE = ("--quet", "3", "--phat-can", "1")  # xoay riêng từng chi tiết: bật quét NFP và phạt căn như hai chế độ kia
HOLES = ("--pha-hoc", "2")  # tự do: khi kẹt thì kéo chi tiết khác vào quanh hốc trống lớn rồi gỡ lại
SO_DO_MODE = {"one_way": "mot_chieu", "set_way": "moi_bo", "free": "manh_180"}


def fixed_angles(problem: Problem, st: Settings, sizes) -> dict[int, int] | None:
    """Góc của từng chi tiết khi người dùng đã đặt góc cho MỌI chi tiết của các cỡ này; còn chi tiết để tự chọn thì trả None."""
    got = {k: pin_of(problem, st, k) for k, p in enumerate(problem.pieces) if p.size in sizes}
    return got if None not in got.values() else None


def so_do_can(problem: Problem, st: Settings, sizes, items: list[Placed] | None = None) -> bool:
    """Lõi so-do (kế thừa từ vòng trước) không biết khóa vị trí, và chỉ theo được góc ghim khi mọi chi tiết đều đã ghim."""
    if not SO_DO.exists() or any(it.locked or it.pin is not None for it in items or []):
        return False
    return st.mode != "free" or not st.pins or fixed_angles(problem, st, sizes) is not None


def _centroid(v: list[tuple[float, float]]) -> tuple[float, float]:
    cross = [a[0] * b[1] - b[0] * a[1] for a, b in zip(v, v[1:] + v[:1])]
    total = 3 * sum(cross)
    return tuple(sum((a[i] + b[i]) * c for a, b, c in zip(v, v[1:] + v[:1], cross)) / total for i in (0, 1))


def _raw_layout(problem: Problem, st: Settings, start: Marker, kinds: dict[int, int], way: str) -> str:
    """Bản xếp thô để lõi so-do ép tiếp: dòng đầu là "1 chiều_dài", mỗi chi tiết một dòng "loại góc x y" với x, y là trọng tâm.

    Theo "mỗi bộ 1 chiều" thì chi tiết thứ k có hai loại: 2k để xuôi và 2k+1 quay ngược; các chế độ khác chỉ có loại k.
    """
    rows = [f"1 {start.length!r}"]
    for it in start.items:
        cx, cy = _centroid(problem.pieces[it.piece].vertices)
        k, turned, sign = kinds[it.piece], it.rot == 180, -1 if it.rot == 180 else 1
        kind = 2 * k + turned if way == "set_way" else k
        angle = math.pi if turned and way == "free" else 0.0
        rows.append(f"{kind} {angle!r} {it.x + sign * cx!r} {it.y - st.margin + sign * cy!r}")
    return "\n".join(rows) + "\n"


SHARED_LIMIT = 10_000  # cặp mảnh (khoảng 40 KB mỗi cặp): quá mức này thì chỉ đọc, không ghi thêm
_shared_lock = threading.Lock()


def shared_tables(problem: Problem) -> tuple[str, ...]:
    """Cờ cho các lần giác của cùng một đơn dùng chung bảng va chạm, khỏi dựng lại (mất 7 đến 14% giờ CPU). Thư mục tự xóa cùng `problem`."""
    try:
        with _shared_lock:
            if "_tables" not in vars(problem):
                problem._tables = tempfile.TemporaryDirectory(prefix="bang", ignore_cleanup_errors=True)
        full = len(os.listdir(problem._tables.name)) >= SHARED_LIMIT
        return ("--bang", problem._tables.name, *(("--bang-ghi", "0") if full else ()))
    except OSError:  # đĩa đầy hoặc thư mục tạm bị dọn: mỗi lần giác tự dựng như cũ
        return ()


ROWS = ("--hang", "1", "--hang-lon", "0.12", "--hang-phan", "0.5")  # lõi so-do dựng theo hàng: cờ của bản cũ, hợp với sơ đồ dài
BLOCKS = ("--hang", "0")  # dựng theo khối: hợp với sơ đồ ngắn


class SoDoJob:
    """Một lượt giác bằng lõi so-do của đội. Cùng cách dùng với NestJob, nhưng chỉ có kết quả khi chạy xong."""

    def __init__(self, problem: Problem, ratio: dict[str, int], st: Settings, seconds: float, seed: int = 1, extra: tuple = ("--hang", "0"),
                 threads: int = 1, start: Marker | None = None, loose: bool = False):
        """start: ép tiếp từ bản đang có, của lõi nào cũng được. loose: chế độ tự do, cho từng chi tiết xoay riêng."""
        self.problem, self.st, self.ratio, self.marker, self.error, self.t0 = problem, st, ratio, None, None, time.monotonic()
        self.dir = tempfile.TemporaryDirectory(prefix="sodo")
        # Đã ghim góc mọi chi tiết: xoay rập trước rồi giác một chiều, góc thật được suy lại từ vị trí các đỉnh.
        fixed = (fixed_angles(problem, st, ratio) if st.mode == "free" and st.pins else None) or {}
        shape = {k: [(-x, -y) for x, y in p.vertices] if fixed.get(k) == 180 else p.vertices for k, p in enumerate(problem.pieces)}
        # Chế độ tự do vẫn dựng theo "mỗi bộ 1 chiều": hợp lệ, và lõi này dựng tự do từ đầu kém hơn 0,6 điểm (đo 8 sơ đồ ngắn).
        way = "one_way" if fixed or st.mode == "one_way" else "free" if loose else "set_way"
        don = {"W": problem.W - 2 * st.margin, "huong": SO_DO_MODE[way], "khe": st.gap, "sizes": [
            {"size": s, "sets": n, "pieces": [{"id": str(k), "quantity": p.quantity, "vertices": shape[k]}
                                               for k, p in enumerate(problem.pieces) if p.size == s]} for s, n in ratio.items()]}
        src, self.out = Path(self.dir.name) / "don.json", Path(self.dir.name) / "ra.json"
        src.write_text(json.dumps(don))
        if way == "free":
            extra = (*LOOSE, *extra)
        if st.mode == "free" and not st.pins:
            extra = (*extra, *HOLES)
        if start:
            kinds = [int(p["id"]) for size in don["sizes"] for p in size["pieces"]]
            raw = src.with_name("tho.txt")
            raw.write_text(_raw_layout(problem, st, start, {k: i for i, k in enumerate(kinds)}, way))
            extra = (*extra, "--load-start", str(raw))
        if start:
            extra = (*extra, "--luyen", "1")
        self.proc = subprocess.Popen([str(SO_DO), "so-do", str(src), str(self.out), "--time", f"{seconds:.2f}", "--threads", str(threads), "--seed", str(seed), "--quiet",
                                      *shared_tables(problem), *extra],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        self.thread = threading.Thread(target=self._wait, daemon=True)
        self.thread.start()

    def _wait(self):
        err = self.proc.stderr.read()
        self.proc.wait()
        try:
            rows = json.loads(self.out.read_text())["placements"]
            items, sets = [], {}
            for r in rows:
                k = int(r["piece_id"])
                p, v = self.problem.pieces[k].vertices, r["vertices"]
                far = max(range(len(p)), key=lambda i: math.dist(p[i], p[0]))
                s = 1 if (v[far][0] - v[0][0]) * (p[far][0] - p[0][0]) + (v[far][1] - v[0][1]) * (p[far][1] - p[0][1]) > 0 else -1
                items.append(Placed(k, sets.setdefault((r["size"], r["set_id"]), len(sets) + 1), v[0][0] - s * p[0][0], v[0][1] - s * p[0][1] + self.st.margin,
                                    0 if s > 0 else 180, pin=pin_of(self.problem, self.st, k), placed=True))
            if items:
                length = max(q[0] for it in items for q in it.vertices(self.problem))
                self.marker = Marker(dict(self.ratio), items, length, time.monotonic() - self.t0)
        except (OSError, ValueError, KeyError):
            self.error = err.strip()[-300:] or None
        finally:
            self.dir.cleanup()

    running, stop, best, result = NestJob.running, NestJob.stop, NestJob.best, NestJob.result


def nest(problem, ratio, st, seconds, seed=1, items=None, start=0.0) -> Marker:
    return NestJob(problem, ratio, st, seconds, seed, items, start).result()
