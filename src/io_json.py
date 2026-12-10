"""Đọc input, ghi output."""
from __future__ import annotations

import json
from typing import Any

from src.geometry import place_vertices
from src.verifier import PieceType, load_problem


def read_problem(path: str) -> tuple[dict[str, Any], float, float, list[PieceType]]:
    """Đọc file đề: trả về (JSON gốc, L, W, danh sách loại mảnh theo thứ tự trong file)."""
    with open(path, encoding="utf-8") as f:
        inp = json.load(f)
    L, W, types = load_problem(inp)
    return inp, L, W, list(types.values())


def to_placements(types: list[PieceType],
                  layout: list[tuple[int, float, float, float]]) -> list[dict[str, Any]]:
    """Đổi (loại, theta, tx, ty) thành placements; gán set_id lần lượt theo từng loại."""
    count = [0] * len(types)
    out = []
    for t, theta, tx, ty in layout:
        pt = types[t]
        set_id = count[t] // pt.quantity + 1
        count[t] += 1
        if pt.pts is None:
            # hình tròn: tọa độ cục bộ có tâm tại gốc
            out.append({"set_id": set_id, "piece_id": pt.id, "center": [tx, ty]})
        else:
            v = place_vertices(pt.pts, theta, tx, ty)
            out.append({"set_id": set_id, "piece_id": pt.id, "vertices": [[x, y] for x, y in v]})
    return out


def write_output(path: str, placements: list[dict[str, Any]]) -> None:
    """Ghi output; json in số thực đủ 17 chữ số (repr) nên không mất chính xác."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"placements": placements}, f)
