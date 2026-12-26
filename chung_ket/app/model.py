"""Đọc và kiểm tra dữ liệu đầu vào (mục 3.1 của đề)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

SIZES = ("S", "M", "L", "XL")
MODES = {"one_way": 0, "set_way": 1, "free": 2}  # tất cả 1 chiều, mỗi bộ 1 chiều, tự do 0°/180°


class InputError(ValueError):
    """Dữ liệu vào sai; nội dung lỗi hiển thị thẳng cho người dùng."""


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
    order = dict(sorted(order.items(), key=lambda kv: (SIZES.index(kv[0]) if kv[0] in SIZES else 99, kv[0])))
    if sum(order.values()) == 0:
        raise InputError("Đơn hàng không có sản phẩm nào.")
    pieces, seen = [], set()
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
    return Problem(float(W), order, pieces, name, warnings)
