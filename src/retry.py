"""Tập nước đi để thử lại khi một lượt BLF tìm mục tiêu thất bại (dùng chung cho chính sách cố định, khám phá, và AI sau này).

Trạng thái = (thứ tự loại mảnh, bật/tắt cặp ghép 180° theo loại). Mỗi nước đi biến một trạng thái thành trạng thái khác.
Nước đi: M1 đưa loại hỏng lên đầu; M2 đổi loại hỏng với loại đứng ngay trước; M3 đổi hai loại kề nhau (ngẫu nhiên);
M4 bật/tắt cặp ghép của loại hỏng; M5 đổi hai loại có diện tích gần nhau nhất.
"""
from __future__ import annotations

import random
from typing import NamedTuple

POLICY_ORDER = ("M1", "M2", "M4", "M3")  # chính sách không AI: nước đầu tiên cho ra trạng thái mới


class State(NamedTuple):
    order: tuple[int, ...]
    flags: tuple[bool, ...]  # cặp ghép đang bật theo loại (chỉ loại có cặp mới đổi được)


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
                    tried: set[State], rng: random.Random) -> dict[str, tuple[object, State]]:
    """Các nước đi cho ra trạng thái CHƯA thử: {tên: (tham số, trạng thái mới)}.

    >>> st = State((0, 1, 2), (False,) * 3)
    >>> sorted(move_candidates(st, 2, [3., 2., 1.], [False] * 3, {st}, random.Random(0)))
    ['M1', 'M2', 'M3', 'M5']
    """
    out: dict[str, tuple[object, State]] = {}
    order, n = st.order, len(st.order)

    def add(name: str, param: object, new: State) -> None:
        if new != st and new not in tried and name not in out:
            out[name] = (param, new)

    if fail_t is not None and fail_t in order:
        pos = order.index(fail_t)
        if pos > 0:
            add("M1", fail_t, State((fail_t,) + tuple(t for t in order if t != fail_t), st.flags))
            add("M2", fail_t, State(_swap(order, pos - 1, pos), st.flags))
        if can_pair[fail_t]:
            fl = list(st.flags)
            fl[fail_t] = not fl[fail_t]
            add("M4", fail_t, State(order, tuple(fl)))
    swaps = [i for i in range(n - 1) if State(_swap(order, i, i + 1), st.flags) not in tried]
    if swaps:
        i = rng.choice(swaps)
        add("M3", i, State(_swap(order, i, i + 1), st.flags))
    if n >= 2:
        a, b = min(((a, b) for a in range(n) for b in range(a + 1, n)), key=lambda ab: abs(areas[ab[0]] - areas[ab[1]]))
        add("M5", (a, b), State(_swap(order, order.index(a), order.index(b)), st.flags))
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
