"""Thử nghiệm S1: sinh file để nộp thử lên web checker it-hackathon-2026.vercel.app.

Chạy:  uv run python spikes/s1_checker/make_files.py
Ghi vào spikes/s1_checker/files/ và tự kiểm tra từng file bằng src/verifier.py.
Mỗi output có thêm bản <tên>_web.json kèm piece_ref/rotation/x/y, phòng khi web
checker không nhận định dạng chỉ có piece_id như trong đề.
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
# Mỗi bộ có 2 tam giác T: dùng để thử lỗi "cạnh song song" của web checker.
TRI_PAIR = {"L": L, "W": W, "pieces": [{"id": "T", "quantity": 2, "vertices": TRI}]}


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


def parallel_180() -> list[dict]:
    """T và bản xoay 180°, hai cạnh huyền song song cách 8/√2 ≈ 5,657 mm: hợp lệ theo đề.

    Hàm un() của web checker (dò ở nhánh mr2-improve) coi hai cạnh song song có hộp bao
    chồng nhau là chạm nhau, nên set 1 có thể bị báo lỗi khe oan.
    Set 2 giống set 1 nhưng xoay lệch thêm 0,001°, là cách né lỗi mà nhánh C++ dùng.
    Tọa độ đều là số nguyên để hai cạnh song song đúng tuyệt đối trong float.
    """
    out = []
    for k, (x0, delta) in enumerate([(200, 0.0), (600, 0.001)]):
        # T chiếm x [x0, x0+100], cạnh huyền nằm trên đường x + y = x0 + 300.
        # Bản 180° có góc vuông tại (a, b), cạnh huyền trên x + y = a + b - 100 = x0 + 308;
        # dời thêm (+20, -20) dọc cạnh huyền để hộp bao của hai cạnh huyền chồng nhau.
        a, b = x0 + 124, 284
        out += [
            {"set_id": k + 1, "piece_id": "T", "vertices": place(TRI, 0, x0, 200)},
            {"set_id": k + 1, "piece_id": "T", "vertices": place(TRI, 180 + delta, a, b)},
        ]
    return out


# (tên file output, input, placements, n mong đợi nếu chỉ trừ bộ lỗi, có hợp lệ không)
CASES = [
    ("1_hop_le_khe_1mm", "input_vi_du_de", EXAMPLE, tight_row(), 4, True),
    ("2_loi_khe_set2", "input_vi_du_de", EXAMPLE, gap_error_in_set2(), 3, False),
    ("3_hinh_tron", "input_hinh_tron", CIRCLES, circles(), 2, True),
    ("4_canh_song_song_180", "input_tam_giac_doi", TRI_PAIR, parallel_180(), 2, True),
]


def area_centroid(pts: list) -> tuple[float, float]:
    """Trọng tâm đa giác theo công thức dây giày."""
    a = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
        c = x1 * y2 - x2 * y1
        a += c
        cx += (x1 + x2) * c
        cy += (y1 + y2) * c
    return cx / (3 * a), cy / (3 * a)


def piece_code(idx: int) -> str:
    """Tên web checker đặt cho loại mảnh thứ idx (0 → A, 25 → Z, 26 → AA)."""
    s, t = "", idx + 1
    while t > 0:
        t -= 1
        s = chr(ord("A") + t % 26) + s
        t //= 26
    return s


def web_placement(inp: dict, inp_file: str, pl: dict) -> dict:
    """Thêm piece_ref, rotation, x, y như output C++ nhánh mr2-improve (định dạng web dò ra, chưa kiểm chứng).

    rotation: góc xoay (độ, [0, 360)); (x, y) = trọng tâm sau khi đặt trừ bán kính bao lớn nhất.
    """
    k = [p["id"] for p in inp["pieces"]].index(pl["piece_id"])
    out = {"set_id": pl["set_id"], "piece_id": pl["piece_id"],
           "piece_ref": f"{inp_file}::{piece_code(k)}"}
    if "center" in pl:
        out["center"] = pl["center"]
        return out
    p, q = inp["pieces"][k]["vertices"], pl["vertices"]
    gx, gy = area_centroid(p)
    qx, qy = area_centroid(q)
    # góc xoay khớp nhất: arg của tổng (P_i - G)* · (Q_i - C) theo số phức
    cross = sum((x - gx) * (v - qy) - (y - gy) * (u - qx) for (x, y), (u, v) in zip(p, q))
    dot = sum((x - gx) * (u - qx) + (y - gy) * (v - qy) for (x, y), (u, v) in zip(p, q))
    deg = math.degrees(math.atan2(cross, dot)) % 360.0
    if deg > 360.0 - 1e-11 or deg < 1e-11:
        deg = 0.0
    r = max(math.hypot(x - gx, y - gy) for x, y in p)
    out.update(rotation=deg, x=qx - r, y=qy - r, vertices=q)
    return out


def main() -> None:
    """Ghi file và kiểm tra bằng verifier."""
    out_dir = os.path.join(HERE, "files")
    os.makedirs(out_dir, exist_ok=True)
    for name, inp_name, inp, placements, n_want, valid_want in CASES:
        with open(os.path.join(out_dir, inp_name + ".json"), "w") as f:
            json.dump(inp, f, indent=1)
        with open(os.path.join(out_dir, name + ".json"), "w") as f:
            json.dump({"placements": placements}, f, indent=1)
        web = [web_placement(inp, inp_name + ".json", p) for p in placements]
        with open(os.path.join(out_dir, name + "_web.json"), "w") as f:
            json.dump({"placements": web}, f, indent=1)
        r = verify(inp, {"placements": placements})
        assert (r["n"], r["valid"]) == (n_want, valid_want), (name, r["n"], r["valid"], r["errors"])
        assert verify(inp, {"placements": web})["n"] == n_want, name
        gap = "> 2 mm" if r["min_gap"] is None else f"{r['min_gap']:.9f}"
        print(f"{name}.json (input {inp_name}.json): hợp lệ={r['valid']}, n={r['n']}, "
              f"n_strict={r['n_strict']}, WA={r['WA']:.4f}, khe nhỏ nhất={gap}")


if __name__ == "__main__":
    main()
