"""Trọng tài: kiểm file kết quả theo đúng mục 6 của đề.

Cố ý không dùng lại mã của lõi giác. Mọi thứ được tính lại từ file đề và file kết quả, bằng thư viện hình học khác
(shapely), nên lỗi của lõi giác không thể tự che cho nó.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict

from shapely import make_valid
from shapely.geometry import Polygon
from shapely.strtree import STRtree

from .model import Problem

TOL = 0.01  # mm, sai số đề cho phép
MODE_NAMES = {"one_way": "Tất cả 1 chiều", "set_way": "Mỗi bộ 1 chiều", "free": "Tự do (xoay 180°)"}


def polygon(vertices) -> Polygon:
    p = Polygon(vertices)
    return p if p.is_valid else make_valid(p)


def overlap_depth(a, b) -> float:
    """Độ lún của phần chồng: bề dày của vùng giao (mm). Chỉ chạm biên thì bằng 0."""
    inter = a.intersection(b)
    if inter.area <= 1e-9:
        return 0.0
    # Bề dày của một dải mỏng xấp xỉ 2·diện tích/chu vi; dùng phép co biên để chắc chắn khi gần ngưỡng.
    rough = 2 * inter.area / max(inter.length, 1e-9)
    if inter.buffer(-TOL / 2).area > 0:
        return max(rough, TOL * 1.0001)
    return min(rough, TOL)


def overlaps(polys: list) -> list[tuple[int, int, float]]:
    tree, out = STRtree(polys), []
    for i, p in enumerate(polys):
        for j in tree.query(p):
            if j > i and (d := overlap_depth(p, polys[j])) > 0:
                out.append((i, int(j), d))
    return out


def close_pairs(polys: list, gap: float) -> list[tuple[int, int]]:
    """Các cặp không chồng nhau nhưng cách nhau dưới `gap` mm."""
    tree = STRtree(polys)
    return [(i, int(j)) for i, p in enumerate(polys) for j in tree.query(p, predicate="dwithin", distance=gap)
            if j > i and p.distance(polys[j]) < gap and overlap_depth(p, polys[j]) <= TOL]


def rotation_of(original, placed) -> tuple[int | None, float]:
    """Góc 0 hoặc 180 khớp với các đỉnh đã đặt, kèm sai lệch lớn nhất. Lật hay méo hình đều cho sai lệch lớn."""
    best = (None, math.inf)
    for rot, s in ((0, 1), (180, -1)):
        n = len(original)
        tx = sum(q[0] - s * p[0] for p, q in zip(original, placed)) / n
        ty = sum(q[1] - s * p[1] for p, q in zip(original, placed)) / n
        err = max(max(abs(q[0] - s * p[0] - tx), abs(q[1] - s * p[1] - ty)) for p, q in zip(original, placed))
        if err < best[1]:
            best = (rot, err)
    return best


def check(problem: Problem, result: dict, mode: str, max_plies=None, max_sets=None, table_mm=None, margin=0.0, gap=0.0) -> dict:
    """Trả về {ok, errors: [{code, text, marker, items}], markers: [...], efficiency, ...} tính lại từ file.

    margin: biên phải chừa ở bốn cạnh (mm). gap: khe tối thiểu giữa hai chi tiết (mm). Chiều dài sơ đồ vẫn theo đề: từ x = 0
    đến điểm xa nhất của các chi tiết, nên gồm biên đầu mà không gồm biên cuối.
    """
    errors: list[dict] = []

    def bad(code, text, marker=None, items=()):
        errors.append({"code": code, "text": text, "marker": marker, "items": list(items)})

    if not isinstance(result, dict) or not isinstance(result.get("markers"), list) or not isinstance(result.get("placements"), list):
        bad("format", "File kết quả phải có hai danh sách markers và placements.")
        return {"ok": False, "errors": errors, "markers": []}

    spreads: dict = {}
    for m in result["markers"]:
        mid, sp = m.get("marker_id"), m.get("spreads")
        if mid is None or mid in spreads:
            bad("format", f"marker_id {mid} bị thiếu hoặc trùng.", mid)
            continue
        if not isinstance(sp, list) or not sp or any(isinstance(n, bool) or not isinstance(n, int) or n <= 0 for n in sp):
            bad("format", f"Sơ đồ {mid}: spreads phải là danh sách số nguyên dương.", mid)
            sp = [n for n in sp if isinstance(n, int) and n > 0] if isinstance(sp, list) else []
        spreads[mid] = sp
        if max_plies and sp and max(sp) > max_plies:
            bad("plies", f"Sơ đồ {mid} có bàn trải {max(sp)} lớp, vượt giới hạn {max_plies} lớp.", mid)

    # Các mục rập cùng (size, id) có thể lặp lại, nên gộp theo hình.
    shapes = defaultdict(list)
    for p in problem.pieces:
        shapes[(p.size, p.id)].append(p)
    by_marker = defaultdict(list)
    for k, pl in enumerate(result["placements"]):
        by_marker[pl.get("marker_id")].append((k, pl))
    for mid in by_marker:
        if mid not in spreads:
            bad("format", f"Có chi tiết thuộc sơ đồ {mid} nhưng danh sách markers không có sơ đồ này.", mid)

    cut, fabric, area_all, info = Counter(), 0.0, 0.0, []
    for mid, sp in spreads.items():
        rows = by_marker.get(mid, [])
        if not rows:
            bad("format", f"Sơ đồ {mid} không có chi tiết nào.", mid)
            continue
        polys, keys, sets, used = [], [], defaultdict(list), 0.0
        for k, pl in rows:
            key = (pl.get("size"), pl.get("piece_id"))
            name = f"{key[1]} cỡ {key[0]} (bộ {pl.get('set_id')})"
            v = pl.get("vertices")
            if key not in shapes:
                bad("piece", f"Sơ đồ {mid}: không có chi tiết {name} trong bộ rập.", mid, [k])
                continue
            fits = [p for p in shapes[key] if isinstance(v, list) and len(v) == len(p.vertices)]
            if not fits:
                bad("shape", f"Sơ đồ {mid}: {name} không đủ số đỉnh như file rập.", mid, [k])
                continue
            piece, rot, err = min(((p, *rotation_of(p.vertices, v)) for p in fits), key=lambda t: t[2])
            if err > TOL:
                bad("shape", f"Sơ đồ {mid}: {name} bị lật, méo hoặc xoay sai góc (lệch {err:.3f} mm).", mid, [k])
            xs, ys = [q[0] for q in v], [q[1] for q in v]
            if min(xs) < -TOL or min(ys) < -TOL or max(ys) > problem.W + TOL:
                bad("bounds", f"Sơ đồ {mid}: {name} nằm ngoài tấm vải.", mid, [k])
            elif margin and (min(xs) < margin - TOL or min(ys) < margin - TOL or max(ys) > problem.W - margin + TOL):
                bad("margin", f"Sơ đồ {mid}: {name} lấn vào biên {margin:g} mm.", mid, [k])
            used = max(used, max(xs))
            polys.append(polygon(v))
            keys.append(k)
            sets[pl.get("set_id")].append((piece, rot, k))
        for i, j, d in overlaps(polys):
            if d > TOL:
                a, b = result["placements"][keys[i]], result["placements"][keys[j]]
                bad("overlap", f"Sơ đồ {mid}: {a['piece_id']} cỡ {a['size']} (bộ {a['set_id']}) chồng lên {b['piece_id']} cỡ {b['size']} (bộ {b['set_id']}).",
                    mid, [keys[i], keys[j]])
        for i, j in close_pairs(polys, gap - TOL) if gap else ():
            a, b = result["placements"][keys[i]], result["placements"][keys[j]]
            bad("gap", f"Sơ đồ {mid}: {a['piece_id']} cỡ {a['size']} (bộ {a['set_id']}) cách {b['piece_id']} cỡ {b['size']} (bộ {b['set_id']}) chưa đủ {gap:g} mm.",
                mid, [keys[i], keys[j]])
        ratio = Counter()
        rots = set()
        for sid, got in sets.items():
            sizes = {p.size for p, _, _ in got}
            if len(sizes) != 1:
                bad("sets", f"Sơ đồ {mid}: bộ {sid} lẫn nhiều cỡ {sorted(sizes)}.", mid, [k for *_, k in got])
                continue
            size = sizes.pop()
            ratio[size] += 1
            need = Counter()
            for p in problem.pieces:
                if p.size == size:
                    need[id(p)] += p.quantity
            have = Counter(id(p) for p, _, _ in got)
            for p in problem.pieces:
                if p.size == size and have[id(p)] != need[id(p)]:
                    word = "thiếu" if have[id(p)] < need[id(p)] else "thừa"
                    bad("sets", f"Sơ đồ {mid}: bộ {sid} cỡ {size} {word} {abs(need[id(p)] - have[id(p)])} chi tiết {p.id}.", mid, [k for *_, k in got])
            # Góc suy từ thứ tự đỉnh, kể cả chi tiết đối xứng tâm: máy chấm có thể không miễn cho chúng.
            dirs = {r for _, r, _ in got}
            rots |= dirs
            if mode == "set_way" and len(dirs) > 1:
                bad("direction", f"Sơ đồ {mid}: bộ {sid} có chi tiết ngược chiều nhau.", mid, [k for *_, k in got])
        if mode == "one_way" and 180 in rots:
            bad("direction", f"Sơ đồ {mid}: có chi tiết xoay 180° trong chế độ “Tất cả 1 chiều”.", mid)
        n = sum(ratio.values())
        if max_sets and n > max_sets:
            bad("max_sets", f"Sơ đồ {mid} có {n} bộ, vượt giới hạn {max_sets} bộ.", mid)
        if table_mm and used + margin > table_mm + TOL:
            bad("table", f"Sơ đồ {mid} dài {used + margin:.1f} mm, vượt bàn cắt {table_mm:g} mm.", mid)
        plies = sum(sp)
        for s, c in ratio.items():
            cut[s] += c * plies
        area = sum(problem.set_area.get(s, 0) * c for s, c in ratio.items())
        fabric += used * plies
        area_all += area * plies
        info.append({"marker_id": mid, "length_mm": used, "plies": plies, "ratio": dict(ratio), "efficiency": 100 * area / (used * problem.W) if used else 0})
    for s in {*problem.sizes, *cut}:
        if cut[s] != problem.order.get(s, 0):
            bad("order", f"Cỡ {s}: cắt được {cut[s]} sản phẩm, đơn hàng cần {problem.order.get(s, 0)}.")
    return {
        "ok": not errors, "errors": errors, "markers": info, "fabric_mm": fabric, "cut": dict(cut),
        "efficiency": 100 * area_all / (fabric * problem.W) if fabric else 0.0,
    }

