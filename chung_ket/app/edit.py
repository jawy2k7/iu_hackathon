"""Các việc trên một sơ đồ mà đề yêu cầu: gợi ý số bộ, giác khi đã biết số bộ, kiểm đủ bộ, khóa rồi giác lại."""
from __future__ import annotations

import os
from collections import Counter

from .check import check
from .model import InputError, Problem
from .nest import Marker, NestError, NestJob, Placed, Settings, SoDoJob, so_do_can


def suggest_ratio(problem: Problem, max_sets: int | None = None) -> dict:
    """Mục 1.3, cách 2: tỷ lệ cỡ gần đơn hàng nhất. Chỉ thêm bộ khi một lần trải cắt được nhiều hơn hẳn."""
    best = None
    for n in range(1, min(max_sets or 5, problem.total) + 1):
        want = {s: n * problem.order[s] / problem.total for s in problem.sizes}
        r = {s: int(want[s]) for s in problem.sizes}
        for s in sorted(problem.sizes, key=lambda s: r[s] - want[s])[: n - sum(r.values())]:
            r[s] += 1
        if any(r[s] > problem.order[s] for s in problem.sizes):
            continue
        plies = min(problem.order[s] // r[s] for s in problem.sizes if r[s])
        covers = plies * n / problem.total
        if best is None or covers > best["covers"] + 0.02:
            best = {"ratio": {s: k for s, k in r.items() if k}, "plies": plies, "covers": covers}
    return best


def missing_pieces(problem: Problem, items: list[Placed]) -> dict[int, list[dict]]:
    """Từng bộ đang thiếu hay thừa chi tiết nào. Rỗng nghĩa là đủ bộ."""
    sets: dict[int, Counter] = {}
    for it in items:
        sets.setdefault(it.set_id, Counter())[it.piece] += 1
    out = {}
    for sid, have in sorted(sets.items()):
        size = problem.pieces[next(iter(have))].size
        diff = [{"piece": k, "id": p.id, "size": size, "missing": p.quantity - have[k]}
                for k, p in enumerate(problem.pieces) if p.size == size and p.quantity != have[k]]
        if diff:
            out[sid] = diff
    return out


def check_marker(problem: Problem, items: list[Placed], st: Settings, table_mm: float | None = None) -> list[dict]:
    """Lỗi của một sơ đồ đang sửa tay: ra ngoài vải, lấn biên, chồng nhau, sát quá khe, thiếu bộ, sai chiều, dài quá bàn cắt."""
    doc = {"markers": [{"marker_id": 1, "spreads": [1]}], "placements": [
        {"marker_id": 1, "set_id": it.set_id, "size": problem.pieces[it.piece].size, "piece_id": problem.pieces[it.piece].id,
         "vertices": it.vertices(problem)} for it in items]}
    res = check(problem, doc, st.mode, table_mm=table_mm, margin=st.margin, gap=st.gap)
    return [e | {"text": e["text"].removeprefix("Sơ đồ 1: ")} for e in res["errors"] if e["code"] != "order"]


def nest_marker(problem: Problem, st: Settings, seconds: float, ratio: dict[str, int] | None = None, items: list[Placed] | None = None,
                workers: int | None = None) -> Marker:
    """Giác một sơ đồ. Có `items` thì giữ yên các chi tiết đã khóa và chỉ xếp lại phần còn lại; không ngắn hơn thì trả bản cũ."""
    workers = workers or os.cpu_count() or 2
    old = None
    if items is not None:
        size_of = {it.set_id: problem.pieces[it.piece].size for it in items}
        ratio = dict(Counter(size_of.values()))
        for sid, diff in missing_pieces(problem, items).items():
            for d in diff:
                if d["missing"] < 0:
                    raise InputError(f"Bộ {sid} cỡ {d['size']} thừa {-d['missing']} chi tiết {d['id']}.")
                items = items + [Placed(d["piece"], sid) for _ in range(d["missing"])]  # chi tiết còn thiếu: tự thêm vào
        clash = [e["text"] for e in check_marker(problem, [it for it in items if it.locked], st) if e["code"] in ("overlap", "bounds", "margin", "gap")]
        if clash:
            raise InputError("Các chi tiết đã khóa đang chồng nhau, sát quá khe, lấn biên hoặc ra ngoài vải: " + " ".join(clash[:3]))
        if all(it.placed for it in items) and not check_marker(problem, items, st):
            old = Marker(ratio, items, max(v[0] for it in items for v in it.vertices(problem)))
    if not ratio:
        raise InputError("Cần nhập số bộ cho ít nhất một cỡ.")
    jobs, old_turns = [], (1,) if st.mode == "free" else (0, 1, 2)  # lõi nester xoay tự do tốt hơn lõi so-do
    for k in range(workers):
        if so_do_can(problem, st, ratio, items) and k % 4 in old_turns:
            jobs.append(SoDoJob(problem, ratio, st, seconds, 1 + k))
        elif old and k % 2 == 1:
            jobs.append(NestJob(problem, ratio, st, seconds, 1 + k, items, old.length))
        else:
            base = [Placed(i.piece, i.set_id, i.x, i.y, i.rot, i.locked, i.pin, i.locked) for i in items] if items else None
            jobs.append(NestJob(problem, ratio, st, seconds, 1 + k, base))
    for j in jobs:
        j.thread.join()
    found = [j.marker for j in jobs if j.marker] + ([old] if old else [])
    if not found:
        raise NestError(next((j.error for j in jobs if j.error), None) or "Chưa xếp được sơ đồ trong thời gian đã cho.")
    return min(found, key=lambda m: m.length)
