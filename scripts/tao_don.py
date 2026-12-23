"""Tạo đơn hàng thử nhiều cỡ từ một đề train: các cỡ là bản phóng của rập gốc (rập thật có thể khác).

Ví dụ: uv run python scripts/tao_don.py ../ITHackathon/train/set_000000.json don.json --sets S=5,M=10,L=5
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

# (tỉ lệ chiều x, tỉ lệ chiều y) so với cỡ M; trục x của đề là chiều dài quần
TI_LE = {"XS": (0.94, 0.90), "S": (0.97, 0.95), "M": (1.0, 1.0), "L": (1.03, 1.05), "XL": (1.06, 1.10),
         "XXL": (1.08, 1.15), "3XL": (1.10, 1.20)}


def tao_don(de: dict[str, Any], sets: dict[str, int], huong: str = "moi_bo", max_L: float | None = None) -> dict[str, Any]:
    """Đơn hàng với `sets` = {tên cỡ: số bộ}; đỉnh làm tròn 6 chữ số."""
    don: dict[str, Any] = {"W": de["W"], "huong": huong, "sizes": []}
    if max_L:
        don["max_L"] = max_L
    for co, n in sets.items():
        a, b = TI_LE[co]
        manh = []
        for p in de["pieces"]:
            q = {"id": p["id"], "quantity": p["quantity"]}
            if "vertices" in p:
                q["vertices"] = [[round(x * a, 6), round(y * b, 6)] for x, y in p["vertices"]]
            else:
                q["radius"] = p["radius"]
            manh.append(q)
        don["sizes"].append({"size": co, "sets": n, "pieces": manh})
    return don


def main() -> None:
    """Đọc đề, ghi đơn."""
    ap = argparse.ArgumentParser()
    ap.add_argument("de")
    ap.add_argument("ra")
    ap.add_argument("--sets", default="S=5,M=10,L=5")
    ap.add_argument("--huong", default="moi_bo")
    ap.add_argument("--max-L", type=float, default=None)
    a = ap.parse_args()
    sets = {k: int(v) for k, v in (x.split("=") for x in a.sets.split(","))}
    de = json.loads(Path(a.de).read_text(encoding="utf-8-sig"))
    Path(a.ra).write_text(json.dumps(tao_don(de, sets, a.huong, a.max_L)), encoding="utf-8")


if __name__ == "__main__":
    main()
