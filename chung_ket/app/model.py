"""Đọc và kiểm tra dữ liệu đầu vào (mục 3.1 của đề)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

SIZES = ("S", "M", "L", "XL")  # bộ cỡ của đề; đơn khác bộ này vẫn chạy, xem size_rank
MODES = {"one_way": 0, "set_way": 1, "free": 2}  # tất cả 1 chiều, mỗi bộ 1 chiều, tự do 0°/180°


class InputError(ValueError):
    """Dữ liệu vào sai; nội dung lỗi hiển thị thẳng cho người dùng."""


def _chuan(label) -> str:
    """Bỏ khoảng trắng, không phân biệt hoa thường, 34,5 = 34.5, 34.0 = 34. Chỉ để so sánh, nhãn gốc giữ nguyên."""
    s = "".join(str(label).split()).upper().replace("×", "X")
    return re.sub(r"(\d)\.0+(?!\d)", r"\1", re.sub(r"(?<=\d),(?=\d)", ".", s))


def _letter(s: str) -> tuple | None:
    """XXXS..10XL và cỡ tall (MT, XLT, 2XLT) thành (nấc tính từ M, tall)."""
    m = re.fullmatch(r"(?:(\d{1,2})X|(X*))([SL])(T?)|M(T?)", s)
    if not m:
        return None
    if not m[3]:
        return 0, bool(m[5])
    step = 1 + (int(m[1]) if m[1] else len(m[2]))
    return step if m[3] == "L" else -step, bool(m[4])


def size_rank(label) -> tuple[str, tuple] | None:
    """(hệ cỡ, khóa xếp từ nhỏ tới lớn) của một nhãn, None nếu không nhận ra. Chỉ so khóa trong cùng một hệ."""
    s = _chuan(label)
    if s in ("OS", "F", "FREE", "FREESIZE", "ONESIZE", "ONE-SIZE"):
        return "chu", (2, 0, False)
    if one := _letter(s):
        return "chu", (0, *one)
    if m := re.fullmatch(r"([1-6])X", s):  # cỡ plus
        return "chu", (1, int(m[1]), False)
    parts = [_letter(x) for x in s.split("/")]
    if len(parts) == 2 and all(parts):  # cỡ gộp S/M, L/XL
        return "chu", (0, (parts[0][0] + parts[1][0]) / 2, False)
    if m := re.fullmatch(r"(\d{1,2})(?:-(\d{1,2}))?([MTY])", s):  # trẻ em: tính theo tháng
        k = 1 if m[3] == "M" else 12
        return "tuoi", (int(m[1]) * k, int(m[2] or m[1]) * k, "MTY".index(m[3]))
    if (m := re.fullmatch(r"(\d{1,2})[/-](\d{1,2})", s)) and int(m[1]) < int(m[2]) <= 18:  # khoảng tuổi 7/8; số lớn hơn là eo/dài
        return "tuoi", (int(m[1]) * 12, int(m[2]) * 12, 2)
    if m := re.fullmatch(r"W(\d+)L(\d+)|(\d+)[X/](\d+)", s):
        return "eo_dai", (int(m[1] or m[3]), int(m[2] or m[4]))
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)CM", s):
        return "cm", (float(m[1]),)
    if s in ("00", "000"):
        return "so", (1 - len(s), 0)
    if m := re.fullmatch(r"(\d+(?:\.\d+)?)([PSRLW]?)", s):  # 4P petite, 32S/32R/32L ngắn/thường/dài, 14W
        return "so", (float(m[1]), {"P": -2, "S": -1, "": 0, "R": 0, "L": 1, "W": 2}[m[2]])
    return None


def sort_sizes(order: dict[str, int], area: dict[str, float]) -> tuple[list[str], str | None]:
    """Các cỡ từ nhỏ tới lớn. Cùng một hệ thì theo hệ, không thì theo diện tích một bộ rập, kèm cảnh báo."""
    ranks = {s: size_rank(s) for s in order}
    live = [s for s in order if order[s]]
    systems = {ranks[s] and ranks[s][0] for s in live}
    if len(systems) == 1 and None not in systems:
        (system,) = systems
        return sorted(order, key=lambda s: (0, ranks[s][1], s) if ranks[s] and ranks[s][0] == system else (1, (), s)), None
    out = sorted(order, key=lambda s: (area.get(s, math.inf), s))
    note = "Tên cỡ không cùng một hệ quen thuộc nên các cỡ được xếp theo diện tích một bộ rập, từ nhỏ tới lớn."
    return out, note if len(live) > 1 else None


def _match_labels(order: dict[str, int], pieces: list) -> tuple[dict[str, str], list[str]]:
    """Nhãn cỡ trong bộ rập -> nhãn trong đơn. Khớp nguyên văn trước, rồi khác cách viết, rồi cùng nghĩa (2XL = XXL)."""
    ids: dict[str, set] = {}
    for p in pieces:
        ids.setdefault(p.size, set()).add(p.id)
    out = {s: s for s in ids if s in order}
    taken = {s: set(ids[s]) for s in out}
    notes, dropped = [], set()
    for key in (_chuan, size_rank):
        for raw in ids:
            if raw in out or raw in dropped or key(raw) is None:
                continue
            same = [s for s in order if key(s) == key(raw)]
            if len(same) != 1:
                continue
            target = same[0]
            if ids[raw] & taken.setdefault(target, set()):  # hai bộ rập cho một cỡ: không được nhân đôi chi tiết
                dropped.add(raw)
                if order[target]:
                    notes.append(f"Rập cỡ “{raw}” trùng tên chi tiết với cỡ “{target}” đã có nên không dùng.")
                continue
            out[raw] = target
            taken[target] |= ids[raw]
            if order[target]:
                notes.append(f"Rập ghi cỡ “{raw}” được hiểu là cỡ “{target}” trong đơn.")
    return out, notes


@dataclass(frozen=True)
class Piece:
    id: str
    size: str
    quantity: int
    vertices: tuple  # giữ nguyên thứ tự và số đỉnh của đề

    @property
    def area(self) -> float:
        v = self.vertices
        return abs(sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v)))) / 2

    @property
    def height(self) -> float:
        ys = [p[1] for p in self.vertices]
        return max(ys) - min(ys)

    @property
    def width(self) -> float:
        xs = [p[0] for p in self.vertices]
        return max(xs) - min(xs)


@dataclass
class Problem:
    W: float
    order: dict[str, int]
    pieces: list[Piece]
    name: str = ""
    warnings: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.sizes = [s for s in self.order if self.order[s] > 0]
        self.by_size = {s: [p for p in self.pieces if p.size == s] for s in self.sizes}
        self.set_area = {s: sum(p.area * p.quantity for p in ps) for s, ps in self.by_size.items()}

    @property
    def total(self) -> int:
        return sum(self.order[s] for s in self.sizes)

    @property
    def order_area(self) -> float:
        return sum(self.set_area[s] * self.order[s] for s in self.sizes)


def _whole(x, what: str) -> int:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or x != int(x) or x < 0:
        raise InputError(f"{what} phải là số nguyên không âm, đang là {x!r}.")
    return int(x)


def parse(data, name: str = "") -> Problem:
    if not isinstance(data, dict):
        raise InputError("File phải là một đối tượng JSON gồm W, order và pieces.")
    for key in ("W", "order", "pieces"):
        if key not in data:
            raise InputError(f"File thiếu mục “{key}”.")
    W = data["W"]
    if isinstance(W, bool) or not isinstance(W, (int, float)) or not math.isfinite(W) or W <= 0:
        raise InputError("Khổ vải W phải là số dương (mm).")
    if not isinstance(data["order"], dict) or not isinstance(data["pieces"], list):
        raise InputError("“order” phải là bảng cỡ: số lượng, “pieces” phải là danh sách.")
    order = {str(s): _whole(n, f"Số lượng cỡ {s}") for s, n in data["order"].items()}
    if sum(order.values()) == 0:
        raise InputError("Đơn hàng không có sản phẩm nào.")
    given, pieces, seen = [], [], set()
    warnings = [f"File có thêm mục “{k}” = {str(data[k])[:40]}, phần mềm chưa dùng. Nếu đó là giới hạn (bàn cắt, số lớp, số bộ) thì hãy nhập vào ô giới hạn."
                for k in data if k not in ("W", "order", "pieces")]
    for k, p in enumerate(data["pieces"], 1):
        try:
            pid, size, vs = str(p["id"]), str(p["size"]), p["vertices"]
            verts = tuple((float(v[0]), float(v[1])) for v in vs)
        except (KeyError, TypeError, ValueError, IndexError):
            raise InputError(f"Chi tiết thứ {k} thiếu id, size hoặc vertices, hoặc tọa độ không phải số.") from None
        q = _whole(p.get("quantity", 1), f"quantity của {pid} cỡ {size}")
        if not all(math.isfinite(c) for v in verts for c in v) or len(verts) < 3:
            raise InputError(f"Chi tiết {pid} cỡ {size} cần ít nhất 3 đỉnh có tọa độ hợp lệ.")
        piece = Piece(pid, size, q, verts)
        if piece.area < 1e-6:
            raise InputError(f"Chi tiết {pid} cỡ {size} có diện tích bằng 0.")
        given.append(piece)
    labels, notes = _match_labels(order, given)
    warnings += notes
    for piece in given:
        pid, size, q = piece.id, labels.get(piece.size, piece.size), piece.quantity
        if size != piece.size:
            piece = Piece(pid, size, q, piece.vertices)
        if order.get(size, 0) == 0:
            continue
        if q == 0:
            warnings.append(f"Chi tiết {pid} cỡ {size} có quantity = 0 nên bỏ qua.")
            continue
        if (pid, size) in seen:
            warnings.append(f"Cỡ {size} có nhiều mục cùng tên {pid}; mỗi mục được tính là một chi tiết riêng.")
        seen.add((pid, size))
        if piece.height > W + 1e-6:
            raise InputError(f"Chi tiết {pid} cỡ {size} cao {piece.height:.1f} mm, lớn hơn khổ vải {W:g} mm.")
        pieces.append(piece)
    for s, n in order.items():
        if n and not any(p.size == s for p in pieces):
            raise InputError(f"Đơn hàng có {n} sản phẩm cỡ {s} nhưng bộ rập không có chi tiết nào của cỡ này.")
    area: dict[str, float] = {}
    for p in pieces:
        area[p.size] = area.get(p.size, 0.0) + p.area * p.quantity
    ranked, note = sort_sizes(order, area)
    if note:
        warnings.append(note)
    return Problem(float(W), {s: order[s] for s in ranked}, pieces, name, warnings)
