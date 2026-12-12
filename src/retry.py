"""Tập nước đi để thử lại khi một lượt BLF tìm mục tiêu thất bại (dùng chung cho chính sách cố định, khám phá, và AI sau này).

Trạng thái = (thứ tự loại mảnh, bật/tắt cặp ghép 180° theo loại, kiểu ghép, tập góc theo loại). Mỗi nước đi biến một
trạng thái thành trạng thái khác. Nước đi: M1 đưa loại hỏng lên đầu; M2 đổi loại hỏng với loại đứng ngay trước;
M3 đổi hai loại kề nhau (ngẫu nhiên); M4 bật/tắt cặp ghép của loại hỏng; M5 đổi hai loại có diện tích gần nhau nhất;
M6 đổi tập góc của loại hỏng (0 = tập góc của cấu hình, 1 = tập còn lại: góc gốc <-> góc MBR, giữ giới hạn lệch trục);
M7 (ý 3 hướng c, team chốt 11/12/2026; trên nhánh phuong-an-moi tên cũ là M6) đổi kiểu ghép của loại hỏng:
cặp 180° <-> cặp khác loại (lồi + lõm).
"""
from __future__ import annotations

import random
from typing import NamedTuple

POLICY_ORDER = ("M7", "M1", "M2", "M4", "M6", "M3")  # chính sách không AI: nước đầu tiên cho ra trạng thái mới


class State(NamedTuple):
    order: tuple[int, ...]
    flags: tuple[bool, ...]  # cặp ghép đang bật theo loại (chỉ loại có cặp mới đổi được)
    pairing: tuple[int, ...] = ()  # M7: các "đơn vị ghép" đang dùng (chỉ số trong units); () = cặp mặc định
    ang: tuple[int, ...] = ()  # M6: tập góc theo loại (0 = của cấu hình, 1 = tập còn lại); () = tắt M6


# Một đơn vị ghép: (mức lợi, các loại trong đơn vị, chỉ số các hình của nó). Cặp 180°: 1 loại; cặp khác loại: 2 loại.
Unit = tuple[float, tuple[int, ...], list[int]]


def pair_groups_of(units: list[Unit], pairing: tuple[int, ...], n_types: int) -> list[list[int]]:
    """Danh sách hình cặp cho từng loại theo các đơn vị ghép đang dùng (mỗi loại tối đa một đơn vị).

    >>> pair_groups_of([(0.1, (0,), [5, 6]), (0.2, (0, 1), [7])], (1,), 3)
    [[7], [7], []]
    """
    pg: list[list[int]] = [[] for _ in range(n_types)]
    for u in pairing:
        for t in units[u][1]:
            pg[t] = list(units[u][2])
    return pg


def pair_alternatives(units: list[Unit], pairing: tuple[int, ...], t: int) -> list[tuple[int, ...]]:
    """Các cách ghép khác cho loại t, tốt trước (mức lợi giảm dần): dùng một đơn vị khác có t, bỏ các đơn vị
    đụng loại với nó; loại nào bị mất cặp thì lấy lại đơn vị tốt nhất còn dùng được (thường là cặp 180° của nó).

    >>> U = [(0.13, (0,), [1]), (0.08, (1,), [2]), (0.07, (0, 1), [3])]
    >>> pair_alternatives(U, (0, 1), 1)  # loại 1 bỏ cặp 180°, ghép khác loại với 0 (0 mất cặp 180°)
    [(2,)]
    >>> pair_alternatives(U, (2,), 0)  # ngược lại: loại 0 về cặp 180°, loại 1 lấy lại cặp 180° của nó
    [(0, 1)]
    """
    cur = next((u for u in pairing if t in units[u][1]), None)
    by_gain = sorted(range(len(units)), key=lambda u: -units[u][0])
    out: list[tuple[int, ...]] = []
    for u in by_gain:
        if u == cur or t not in units[u][1]:
            continue
        new = {v for v in pairing if not set(units[v][1]) & set(units[u][1])}
        freed = {x for v in pairing if v not in new for x in units[v][1]} - set(units[u][1])
        new.add(u)
        for ft in sorted(freed):
            used = {x for v in new for x in units[v][1]}
            if ft in used:
                continue
            v = next((v for v in by_gain if ft in units[v][1] and not set(units[v][1]) & used), None)
            if v is not None:
                new.add(v)
        out.append(tuple(sorted(new)))
    return out


def first_fail(order: tuple[int, ...], placed_len: list[int], need: list[int]) -> int | None:
    """Loại đầu tiên (theo thứ tự) chưa đủ mảnh; None nếu mọi loại đủ.

    >>> first_fail((1, 0, 2), [5, 3, 5], [5, 4, 5])
    1
    """
    for t in order:
        if placed_len[t] < need[t]:
            return t
    return None


def _swap(order: tuple[int, ...], i: int, j: int) -> tuple[int, ...]:
    o = list(order)
    o[i], o[j] = o[j], o[i]
    return tuple(o)


def move_candidates(st: State, fail_t: int | None, areas: list[float], can_pair: list[bool],
                    tried: set[State], rng: random.Random,
                    units: list[Unit] | None = None,
                    can_ang: list[bool] | None = None) -> dict[str, tuple[object, State]]:
    """Các nước đi cho ra trạng thái CHƯA thử: {tên: (tham số, trạng thái mới)}.

    units: các đơn vị ghép (cặp 180° và cặp khác loại); có thì thêm nước M7 đổi kiểu ghép của loại hỏng.
    can_ang: loại nào có tập góc thứ hai khác tập đầu (M6 chỉ dùng khi st.ang khác rỗng).

    >>> st = State((0, 1, 2), (False,) * 3)
    >>> sorted(move_candidates(st, 2, [3., 2., 1.], [False] * 3, {st}, random.Random(0)))
    ['M1', 'M2', 'M3', 'M5']
    """
    out: dict[str, tuple[object, State]] = {}
    order, n = st.order, len(st.order)

    def add(name: str, param: object, new: State) -> None:
        if new != st and new not in tried and name not in out:
            out[name] = (param, new)

    if units and fail_t is not None:
        for pr in pair_alternatives(units, st.pairing, fail_t):
            fl = list(st.flags)
            for u in pr:
                for x in units[u][1]:
                    fl[x] = True  # đơn vị mới ghép: bật cặp cho các loại của nó
            new = st._replace(flags=tuple(fl), pairing=pr)
            if new != st and new not in tried:
                add("M7", fail_t, new)
                break
    if fail_t is not None and fail_t in order:
        pos = order.index(fail_t)
        if pos > 0:
            add("M1", fail_t, st._replace(order=(fail_t,) + tuple(t for t in order if t != fail_t)))
            add("M2", fail_t, st._replace(order=_swap(order, pos - 1, pos)))
        if can_pair[fail_t]:
            fl = list(st.flags)
            fl[fail_t] = not fl[fail_t]
            add("M4", fail_t, st._replace(flags=tuple(fl)))
        if st.ang and can_ang is not None and can_ang[fail_t]:
            an = list(st.ang)
            an[fail_t] = 1 - an[fail_t]
            add("M6", fail_t, st._replace(ang=tuple(an)))
    swaps = [i for i in range(n - 1) if st._replace(order=_swap(order, i, i + 1)) not in tried]
    if swaps:
        i = rng.choice(swaps)
        add("M3", i, st._replace(order=_swap(order, i, i + 1)))
    if n >= 2:
        a, b = min(((a, b) for a in range(n) for b in range(a + 1, n)), key=lambda ab: abs(areas[ab[0]] - areas[ab[1]]))
        add("M5", (a, b), st._replace(order=_swap(order, order.index(a), order.index(b))))
    return out


def choose_move(cands: dict[str, tuple[object, State]], mode: str, rng: random.Random) -> tuple[str, object, State] | None:
    """moi: theo POLICY_ORDER; khampha: ngẫu nhiên đều trong các nước còn dùng được."""
    if not cands:
        return None
    if mode == "khampha":
        name = rng.choice(sorted(cands))
    else:
        name = next((m for m in POLICY_ORDER if m in cands), None) or sorted(cands)[0]
    return name, cands[name][0], cands[name][1]


if __name__ == "__main__":
    import doctest
    print(doctest.testmod())
