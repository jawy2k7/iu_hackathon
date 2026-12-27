"""Bảng 8 chỉ tiêu và file JSON kết quả, đúng định nghĩa ở mục 3.2 của đề."""
from __future__ import annotations

import math

from .model import Problem
from .nest import Marker
from .plan import Limits, Plan


def marker_length(problem: Problem, m: Marker) -> float:
    return max(v[0] for it in m.items for v in it.vertices(problem))


def export(problem: Problem, plan: Plan) -> dict:
    markers, placements = [], []
    for k, row in enumerate(plan.rows, 1):
        markers.append({"marker_id": k, "spreads": row.spreads})
        for it in sorted(row.marker.items, key=lambda it: it.set_id):
            p = problem.pieces[it.piece]
            placements.append({"marker_id": k, "set_id": it.set_id, "size": p.size, "piece_id": p.id,
                               "vertices": [[round(x, 6) + 0.0, round(y, 6) + 0.0] for x, y in it.vertices(problem)]})
    return {"markers": markers, "placements": placements}


def metrics(problem: Problem, plan: Plan, seconds: float) -> dict:
    """8 chỉ tiêu. Độ dài tính bằng mét, thời gian bằng phút."""
    rows, fabric, by_size = [], 0.0, {s: 0.0 for s in problem.sizes}
    for k, row in enumerate(plan.rows, 1):
        length = marker_length(problem, row.marker) / 1000
        area = sum(problem.set_area[s] * n for s, n in row.marker.ratio.items())
        used = length * row.plies
        for s, n in row.marker.ratio.items():
            by_size[s] += used * problem.set_area[s] * n / area
        fabric += used
        rows.append({"marker_id": k, "ratio": row.marker.ratio, "sets": row.marker.sets, "plies": row.plies, "spreads": row.spreads,
                     "length_m": length, "efficiency": area / (length * 1000 * problem.W) * 100, "fabric_m": used})
    pieces_m = problem.order_area / problem.W / 1000
    return {
        "marker_count": len(rows), "spread_count": plan.spreads, "marker_avg_m": sum(r["length_m"] for r in rows) / len(rows), "markers": rows, "fabric_m": fabric,
        "efficiency": 100 * pieces_m / fabric, "avg_m": fabric / problem.total,
        "per_size_m": {s: by_size[s] / problem.order[s] for s in problem.sizes},
        "waste_m": fabric - pieces_m, "minutes": seconds / 60,
    }


def proposed(plan: Plan, limits: Limits, margin: float = 0.0) -> dict:
    """Ba giới hạn: giá trị người dùng nhập, hoặc giá trị phần mềm đề xuất từ phương án. Bàn cắt gồm cả biên cuối sơ đồ."""
    longest = max(r.marker.length for r in plan.rows) + margin
    return {
        "max_plies": {"value": limits.max_plies or max(n for r in plan.rows for n in r.spreads), "auto": not limits.max_plies},
        "max_sets": {"value": limits.max_sets or max(r.marker.sets for r in plan.rows), "auto": not limits.max_sets},
        "table_mm": {"value": limits.table_mm or math.ceil(longest / 10) * 10, "auto": not limits.table_mm},
    }
