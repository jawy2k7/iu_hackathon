"""Sinh bộ test khó ngoài phân phối tập train.

Tập train chỉ có rập quần: không có hình tròn, tối đa 16 loại mảnh, 96 đỉnh, n >= 6.
Bộ test ẩn có thể có hình tròn, 30 loại / 40 mảnh, 256 đỉnh, hình chữ L/T/sao lõm
và mảnh rất to (n = 0, 1, 2). Script này sinh các ca đó để thử solver.

Chạy:
    python scripts/gen_stress.py                     # ghi vào tests/stress/
    python scripts/gen_stress.py --random 50 --seed 7  # thêm 50 bộ ngẫu nhiên

Mỗi file đều được kiểm tra bằng src.verifier.check_input (đúng cam kết dữ liệu
của đề). tests/stress/manifest.json ghi mô tả và kết quả mong đợi của từng ca.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
from typing import Any

Point = tuple[float, float]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.verifier import check_input, signed_area  # noqa: E402

L, W = 6000, 1500


# ---------------------------------------------------------------- hình mẫu

def rect(w: float, h: float) -> list[Point]:
    """Chữ nhật w x h."""
    return [(0, 0), (w, 0), (w, h), (0, h)]


def l_shape(w: float, h: float, t: float) -> list[Point]:
    """Chữ L rộng w, cao h, dày t."""
    return [(0, 0), (w, 0), (w, t), (t, t), (t, h), (0, h)]


def t_shape(w: float, h: float, t: float) -> list[Point]:
    """Chữ T rộng w, cao h, dày t."""
    a, b = (w - t) / 2, (w + t) / 2
    return [(a, 0), (b, 0), (b, h - t), (w, h - t), (w, h), (0, h), (0, h - t), (a, h - t)]


def u_shape(w: float, h: float, t: float) -> list[Point]:
    """Chữ U rộng w, cao h, dày t."""
    return [(0, 0), (w, 0), (w, h), (w - t, h), (w - t, t), (t, t), (t, h), (0, h)]


def star(k: int, r_out: float, r_in: float) -> list[Point]:
    """Ngôi sao lõm k cánh (2k đỉnh)."""
    return [((r_out if i % 2 == 0 else r_in) * math.cos(math.pi * i / k),
             (r_out if i % 2 == 0 else r_in) * math.sin(math.pi * i / k)) for i in range(2 * k)]


def wavy(n: int, r: float, amp: float, waves: int) -> list[Point]:
    """Đường tròn lượn sóng n đỉnh, giống mép rập cong có nhiều đỉnh."""
    return [((r + amp * math.sin(waves * 2 * math.pi * i / n)) * math.cos(2 * math.pi * i / n),
             (r + amp * math.sin(waves * 2 * math.pi * i / n)) * math.sin(2 * math.pi * i / n))
            for i in range(n)]


def radial(rng: random.Random, n: int, rmin: float, rmax: float) -> list[Point]:
    """Đa giác hình sao ngẫu nhiên quanh gốc: góc tăng dần nên luôn là đa giác đơn."""
    angles = sorted(rng.uniform(0, 2 * math.pi) for _ in range(n))
    angles = [a for i, a in enumerate(angles) if i == 0 or a - angles[i - 1] > 1e-3]
    radii = [rng.uniform(rmin, rmax) for _ in angles]
    return [(r * math.cos(a), r * math.sin(a)) for r, a in zip(radii, angles)]


def mirror(pts: list[Point]) -> list[Point]:
    """Ảnh gương qua trục y (chiều đỉnh bị đảo, finish() sẽ sửa lại)."""
    return [(-x, y) for x, y in pts]


def collinear_rect(w: float, h: float, k: int) -> list[Point]:
    """Chữ nhật có k đỉnh thẳng hàng trên mỗi cạnh và vài cạnh siêu ngắn."""
    pts = []
    for a, b in (((0, 0), (w, 0)), ((w, 0), (w, h)), ((w, h), (0, h)), ((0, h), (0, 0))):
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy)
        pts.append(a)
        pts.append((a[0] + dx / d * 1e-5, a[1] + dy / d * 1e-5))  # cạnh dài 0.00001 mm
        for i in range(1, k):
            pts.append((a[0] + dx * i / k, a[1] + dy * i / k))
    return pts


def finish(pts: list[Point], offset: Point = (0.0, 0.0)) -> list[list[float]]:
    """Dời, làm tròn 6 chữ số, bỏ đỉnh trùng, đảm bảo ngược chiều kim đồng hồ."""
    ox, oy = offset
    out = []
    for x, y in pts:
        q = [round(x + ox, 6), round(y + oy, 6)]
        if not out or q != out[-1]:
            out.append(q)
    while len(out) > 1 and out[0] == out[-1]:
        out.pop()
    if signed_area(out) < 0:
        out.reverse()
    return out


def poly(pid: str, q: int, pts: list[Point], offset: Point = (0.0, 0.0)) -> dict[str, Any]:
    """Một loại mảnh đa giác theo định dạng input."""
    return {"id": pid, "quantity": q, "vertices": finish(pts, offset)}


def circle(pid: str, q: int, r: float) -> dict[str, Any]:
    """Một loại mảnh hình tròn (bán kính nguyên) theo định dạng input."""
    return {"id": pid, "quantity": q, "radius": int(r)}


def problem(pieces: list[dict[str, Any]]) -> dict[str, Any]:
    """Một file input hoàn chỉnh."""
    return {"L": L, "W": W, "pieces": pieces}


# ---------------------------------------------------------------- các ca cố định

def fixed_cases() -> list[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    """Các ca cố định: (tên, mô tả, input, kết quả mong đợi)."""
    rng = random.Random(2026)
    cases = []

    def add(name: str, desc: str, pieces: list[dict[str, Any]], expect: dict | None = None) -> None:
        cases.append((name, desc, problem(pieces), expect or {}))

    add("s01_circles_only", "Chỉ có hình tròn, kể cả bán kính 1 mm",
        [circle("C40", 4, 40), circle("C25", 6, 25), circle("C10", 10, 10), circle("C1", 2, 1)])
    add("s02_circle_n0", "Hình tròn đường kính 1502 mm > W: không xếp được bộ nào",
        [circle("C751", 1, 751)], {"n": 0})
    add("s03_rect_n0", "Chữ nhật 3000x1600: xoay góc nào cũng không lọt khổ 1500",
        [poly("R", 1, rect(3000, 1600))], {"n": 0})
    add("s04_rect_n1", "Chữ nhật 4000x1400: chỉ xếp được 1 bộ",
        [poly("R", 1, rect(4000, 1400))], {"n": 1})
    add("s05_rect_n2", "Chữ nhật 2900x1450: đúng 2 bộ (2900 + 1 + 2900 <= 6000)",
        [poly("R", 1, rect(2900, 1450))], {"n": 2})
    add("s06_diagonal_only", "Thanh 6150x20 dài hơn L: chỉ lọt khi xoay chéo (~13.9°)",
        [poly("Bar", 1, rect(6150, 20))], {"n_min": 1})
    add("s07_exact_gap_strips", "Dải 599.1x1500: đúng 10 bộ chỉ khi khe đúng 1 mm (10*599.1 + 9 = 6000)",
        [poly("Strip", 1, rect(599.1, 1500))], {"n": 10})
    add("s08_poly256", "Đa giác 256 đỉnh: đường cong lượn sóng và sao lõm 128 cánh",
        [poly("Wavy", 2, wavy(256, 200, 25, 12), (-300, 450)),
         poly("Star128", 1, star(128, 250, 150), (1000, -2000)),
         poly("Rand256", 2, radial(rng, 256, 60, 140))])
    pieces = []
    for k in range(30):
        q = 2 if k < 10 else 1
        kind = k % 6
        if kind == 0:
            pieces.append(circle(f"T{k:02d}", q, rng.randint(5, 80)))
        elif kind == 1:
            pieces.append(poly(f"T{k:02d}", q, rect(rng.uniform(20, 300), rng.uniform(10, 200))))
        elif kind == 2:
            pieces.append(poly(f"T{k:02d}", q, l_shape(200, 160, 40)))
        elif kind == 3:
            pieces.append(poly(f"T{k:02d}", q, star(rng.randint(3, 9), 90, 35)))
        else:
            pieces.append(poly(f"T{k:02d}", q, radial(rng, rng.randint(3, 60), 20, 120)))
    add("s09_max_types", "Đủ giới hạn: 30 loại mảnh, tổng 40 mảnh, có hình tròn", pieces)
    add("s10_concave_LTU_star", "Mảnh lõm L/T/U/sao kèm mảnh nhỏ vừa hốc lõm",
        [poly("L", 1, l_shape(600, 600, 100)), poly("T", 1, t_shape(500, 450, 90)),
         poly("U", 2, u_shape(500, 400, 80)), poly("Star5", 1, star(5, 300, 110)),
         poly("Sq60", 6, rect(60, 60)), circle("C30", 4, 30)])
    asym = [(0, 0), (220, 0), (220, 40), (120, 60), (90, 180), (30, 180), (0, 90)]
    add("s11_mirror_pair", "Mảnh trái và ảnh gương của nó là hai loại riêng (không được lật)",
        [poly("Left", 3, asym), poly("Right", 3, mirror(asym)), poly("Pocket", 2, l_shape(90, 70, 25))])
    add("s12_slivers_collinear", "Tam giác mảnh dẹt, đỉnh thẳng hàng, cạnh 0.00001 mm, tọa độ âm/lớn",
        [poly("Sliver", 4, [(0, 0), (400, 0), (200.123456, 0.75)]),
         poly("Colin", 2, collinear_rect(300, 120, 7), (-4321.5, -987.654321)),
         poly("Needle", 2, [(0, 0), (500, 3), (0, 6), (1e-5, 3)], (12345.678901, 0))])
    add("s13_triangle_min", "Bộ nhỏ nhất: 1 tam giác 3 đỉnh",
        [poly("Tri", 1, [(0, 0), (50, 0), (10, 30)])])
    add("s14_huge_plus_sand", "1 mảnh rất to + 39 mảnh nhỏ: tối đa 1 bộ",
        [poly("Huge", 1, rect(5000, 1000)), poly("Sand", 25, rect(20, 20)), circle("Dot", 14, 8)],
        {"n": 1})
    return cases


# ---------------------------------------------------------------- bộ ngẫu nhiên

def random_case(rng: random.Random) -> dict[str, Any]:
    """Một bộ ngẫu nhiên trong giới hạn của đề (1–30 loại, tối đa 40 mảnh, 3–256 đỉnh)."""
    n_types = rng.randint(1, 30)
    total = rng.randint(n_types, 40)
    qty = [1] * n_types
    for _ in range(total - n_types):
        qty[rng.randrange(n_types)] += 1
    size = rng.choice([30, 80, 200, 400, 800])
    pieces = []
    for k, q in enumerate(qty):
        pid = f"P{k:02d}"
        s = size * rng.uniform(0.2, 1.0)
        kind = rng.random()
        if kind < 0.15:
            pieces.append(circle(pid, q, max(1, int(s / 2))))
        elif kind < 0.3:
            pieces.append(poly(pid, q, rect(s, s * rng.uniform(0.1, 1))))
        elif kind < 0.45:
            pieces.append(poly(pid, q, rng.choice([l_shape, t_shape, u_shape])(s, s * 0.8, s * 0.25)))
        elif kind < 0.55:
            pieces.append(poly(pid, q, star(rng.randint(3, 12), s / 2, s / 2 * rng.uniform(0.3, 0.8))))
        else:
            off = (rng.uniform(-5000, 5000), rng.uniform(-5000, 5000))
            pieces.append(poly(pid, q, radial(rng, rng.randint(3, 256), s / 6, s / 2), off))
    return problem(pieces)


def area_upper_bound(inp: dict[str, Any]) -> int:
    """Cận trên thô của n: floor(L*W / diện tích một bộ)."""
    a = 0.0
    for p in inp["pieces"]:
        if "radius" in p:
            a += p["quantity"] * math.pi * p["radius"] ** 2
        else:
            a += p["quantity"] * abs(signed_area(p["vertices"]))
    return int(L * W // a)


def main(argv: list[str] | None = None) -> int:
    """Chạy từ dòng lệnh; trả về 1 nếu có ca không đạt cam kết input."""
    ap = argparse.ArgumentParser(description="Sinh bộ test khó.")
    ap.add_argument("--out", default=os.path.join(ROOT, "tests", "stress"))
    ap.add_argument("--random", type=int, default=0, help="số bộ ngẫu nhiên sinh thêm")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    cases = fixed_cases()
    rng = random.Random(args.seed)
    for k in range(args.random):
        cases.append((f"r{args.seed:03d}_{k:04d}", "Bộ ngẫu nhiên", random_case(rng), {}))

    manifest = []
    failed = 0
    for name, desc, inp, expect in cases:
        problems = check_input(inp)
        if problems:
            failed += 1
            print(f"{name}: KHÔNG ĐẠT cam kết input: {problems[:3]}", file=sys.stderr)
            continue
        with open(os.path.join(args.out, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(inp, f, separators=(",", ":"))
        manifest.append({"file": name + ".json", "description": desc,
                         "types": len(inp["pieces"]),
                         "pieces_per_set": sum(p["quantity"] for p in inp["pieces"]),
                         "n_upper_bound_area": area_upper_bound(inp), "expect": expect})
    with open(os.path.join(args.out, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print(f"Đã ghi {len(manifest)} file vào {args.out}" + (f", {failed} ca lỗi" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
