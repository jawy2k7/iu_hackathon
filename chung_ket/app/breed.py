"""Nhân giống sơ đồ: lấy sơ đồ khít nhất đang có, đổi vài bộ sang cỡ khác rồi ép tiếp, thành sơ đồ mới gần khít như bản gốc.

Kế hoạch phải cắt đúng số lượng từng cỡ nên cần vài sơ đồ khác tỷ lệ; giác lại từng sơ đồ đó từ đầu thì mỗi cái tốn hàng chục giây
mà vẫn kém bản khít nhất. Đổi cỡ thì giữ được cách xếp đã tìm ra: đo 9 sơ đồ 8 đến 12 bộ, 6 giây một luồng, đổi 2 đến 5 bộ,
bản đổi cỡ kém bản gốc trung bình dưới 0,3 điểm còn bản giác mới kém 2 điểm trở lên.
"""
from __future__ import annotations

from dataclasses import replace

from .model import Problem
from .nest import Marker, _centroid

PENALTY = 0.0015  # mỗi bậc cỡ đổi đi thì đoán sơ đồ dài thêm chừng này phần
FAR = 4  # đổi tối đa chừng này bậc cỡ trong một lần


def moves(v: tuple[int, ...], order: list[int], far: int = FAR) -> dict[tuple[int, ...], int]:
    """Mọi sơ đồ cùng số bộ, cách v không quá `far` bậc cỡ (đổi S sang M là một bậc). order: các cỡ xếp từ nhỏ tới lớn."""
    seen, front = {v: 0}, [v]
    for step in range(1, far + 1):
        new = []
        for u in front:
            for a, b in [*zip(order, order[1:]), *zip(order[1:], order)]:
                if u[a]:
                    w = tuple(n - (i == a) + (i == b) for i, n in enumerate(u))
                    if w not in seen:
                        seen[w] = step
                        new.append(w)
        front = new
    del seen[v]
    return seen


def twins(problem: Problem) -> dict[tuple[int, str], int] | None:
    """(chi tiết, cỡ khác) -> chi tiết cùng mã ở cỡ đó. None nếu các cỡ không có cùng danh sách chi tiết."""
    at, kinds = {(p.id, p.size): k for k, p in enumerate(problem.pieces)}, {}
    for p in problem.pieces:
        kinds.setdefault(p.size, set()).add((p.id, p.quantity))
    if len({frozenset(x) for x in kinds.values()}) != 1 or len(at) != len(problem.pieces):
        return None
    return {(k, s): at[p.id, s] for k, p in enumerate(problem.pieces) for s in problem.sizes}


def resize(problem: Problem, twin: dict, m: Marker, child: tuple[int, ...], margin: float = 0.0) -> Marker:
    """Bản nháp còn chồng: đổi cỡ vài bộ của m để thành tỷ lệ `child`, giữ trọng tâm và chiều từng chi tiết, giãn theo diện tích."""
    rank = sorted(problem.sizes, key=problem.set_area.get)
    size_of = {it.set_id: problem.pieces[it.piece].size for it in m.items}
    sets = sorted(size_of, key=lambda s: (rank.index(size_of[s]), s))
    want = sorted((s for s, n in zip(problem.sizes, child) for _ in range(n)), key=rank.index)
    to = dict(zip(sets, want, strict=True))
    k = sum(problem.set_area[s] for s in want) / sum(problem.set_area[s] for s in size_of.values())
    items = []
    for it in m.items:
        sign, new = -1 if it.rot == 180 else 1, twin[it.piece, to[it.set_id]]
        (ax, ay), (bx, by) = (_centroid(problem.pieces[i].vertices) for i in (it.piece, new))
        items.append(replace(it, piece=new, x=margin + (it.x - margin + sign * ax) * k - sign * bx, y=it.y + sign * (ay - by)))
    return Marker({s: n for s, n in zip(problem.sizes, child) if n}, items, margin + (m.length - margin) * k)
