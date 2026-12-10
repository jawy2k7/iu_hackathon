"""Thử nghiệm S1: sinh file để nộp thử lên web checker it-hackathon-2026.vercel.app.

Chạy:  uv run python spikes/s1_checker/make_files.py
Ghi vào spikes/s1_checker/files/ và tự kiểm tra từng file bằng src/verifier.py.
"""
from __future__ import annotations

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
from src.verifier import verify  # noqa: E402

L, W = 6000, 1500
R1 = [[0, 0], [60, 0], [60, 80], [0, 80]]
# Input ví dụ trong đề: mỗi bộ có 2 chữ nhật R1 và 1 hình tròn C1.
EXAMPLE = {"L": L, "W": W, "pieces": [
    {"id": "R1", "quantity": 2, "vertices": R1},
    {"id": "C1", "quantity": 1, "radius": 50}]}
TRI = [[0, 0], [100, 0], [0, 100]]
CIRCLES = {"L": L, "W": W, "pieces": [
    {"id": "C1", "quantity": 2, "radius": 50},
    {"id": "C2", "quantity": 1, "radius": 7},
    {"id": "T", "quantity": 1, "vertices": TRI}]}


def place(pts: list, deg: float, tx: float, ty: float) -> list[list[float]]:
    """Xoay quanh gốc tọa độ một góc deg độ rồi dời (tx, ty)."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [[tx + c * x - s * y, ty + s * x + c * y] for x, y in pts]


def tight_row() -> list[dict]:
    """3 bộ xếp sát nhau thành một hàng, mọi khe đúng 1 mm, cộng 1 bộ xoay góc lẻ."""
    out = []
    for k in range(3):
        x = 243 * k  # mỗi bộ rộng 242 mm, cộng khe 1 mm
        out += [
            {"set_id": k + 1, "piece_id": "R1", "vertices": place(R1, 0, x, 0)},
            # R1 xoay 90°, chiếm x [x+61, x+141]: cách R1 trước đúng 1 mm
            {"set_id": k + 1, "piece_id": "R1", "vertices": place(R1, 90, x + 141, 0)},
            # tâm cách cạnh x+141 đúng 50 + 1 mm, chạm mép dưới vải
            {"set_id": k + 1, "piece_id": "C1", "center": [x + 192, 50]},
        ]
    out += [
        {"set_id": 4, "piece_id": "R1", "vertices": place(R1, 37, 1000, 400)},
        {"set_id": 4, "piece_id": "R1", "vertices": place(R1, 123.456789, 1200, 400)},
        {"set_id": 4, "piece_id": "C1", "center": [1400, 450]},
    ]
    return out


def gap_error_in_set2() -> list[dict]:
    """Như tight_row nhưng R1 thứ hai của set 2 dịch trái 0,5 mm: khe trong set 2 còn 0,5 mm."""
    out = tight_row()
    out[4]["vertices"] = [[x - 0.5, y] for x, y in out[4]["vertices"]]
    return out


def circles() -> list[dict]:
    """Hình tròn sát nhau theo đường chéo, sát cạnh huyền tam giác, chạm mép và góc vải."""
    d = 101 / math.sqrt(2)  # hai tâm cách nhau 101 = 50 + 50 + 1
    n = 8 / math.sqrt(2)  # tâm C2 cách cạnh huyền 7 + 1
    return [
        {"set_id": 1, "piece_id": "C1", "center": [50, 50]},
        {"set_id": 1, "piece_id": "C1", "center": [50 + d, 50 + d]},
        {"set_id": 1, "piece_id": "T", "vertices": place(TRI, 0, 300, 0)},
        {"set_id": 1, "piece_id": "C2", "center": [350 + n, 50 + n]},
        {"set_id": 2, "piece_id": "C1", "center": [L - 50, W - 50]},
        {"set_id": 2, "piece_id": "C1", "center": [L - 151, W - 50]},
        {"set_id": 2, "piece_id": "T", "vertices": place(TRI, 0, 5000, 1400)},
        {"set_id": 2, "piece_id": "C2", "center": [4900, 1450]},
    ]


# (tên file output, input, placements, n mong đợi nếu chỉ trừ bộ lỗi, có hợp lệ không)
CASES = [
    ("1_hop_le_khe_1mm", "input_vi_du_de", EXAMPLE, tight_row(), 4, True),
    ("2_loi_khe_set2", "input_vi_du_de", EXAMPLE, gap_error_in_set2(), 3, False),
    ("3_hinh_tron", "input_hinh_tron", CIRCLES, circles(), 2, True),
]


def main() -> None:
    """Ghi file và kiểm tra bằng verifier."""
    out_dir = os.path.join(HERE, "files")
    os.makedirs(out_dir, exist_ok=True)
    for name, inp_name, inp, placements, n_want, valid_want in CASES:
        with open(os.path.join(out_dir, inp_name + ".json"), "w") as f:
            json.dump(inp, f, indent=1)
        with open(os.path.join(out_dir, name + ".json"), "w") as f:
            json.dump({"placements": placements}, f, indent=1)
        r = verify(inp, {"placements": placements})
        assert (r["n"], r["valid"]) == (n_want, valid_want), (name, r["n"], r["valid"], r["errors"])
        print(f"{name}.json (input {inp_name}.json): hợp lệ={r['valid']}, n={r['n']}, "
              f"n_strict={r['n_strict']}, WA={r['WA']:.4f}, khe nhỏ nhất={r['min_gap']:.9f}")


if __name__ == "__main__":
    main()
