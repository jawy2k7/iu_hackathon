"""Sinh bộ test sát thực tế: rập quần jean dựng theo số đo thật, và vài ca giới hạn.

Từ vòng Chung kết đề hướng tới thực tế (chủ yếu quần denim), nên các ca hình lạ cũ (toàn hình tròn, sao lõm,
chữ L/T/U, tam giác dẹt, thanh chéo) đã được bỏ.

Chạy:
    python scripts/gen_stress.py                     # ghi vào tests/stress/
    python scripts/gen_stress.py --out /tmp/x --random 50 --seed 7  # thêm 50 quần ngẫu nhiên

Mỗi file đều được kiểm tra bằng src.verifier.check_input (đúng cam kết dữ liệu
của đề). tests/stress/manifest.json ghi mô tả và kết quả mong đợi của từng ca.
"""
from __future__ import annotations

import argparse
import json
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


def quan_jean(ti_le: float = 1.0, ong: float = 1.0, rong: float = 1.0) -> list[dict[str, Any]]:
    """Rập một quần jean 5 túi: trục x dọc ống quần (canh sợi). `ti_le` phóng cả bộ; `ong`, `rong` chỉnh dài và ngang.

    Kích thước gốc gần quần nam cỡ 32 (mm). Mảnh trái và phải là hai loại riêng vì không được lật.
    """
    than_truoc = [(0, 0), (380, 12), (700, 4), (850, 14), (1040, 26), (1046, 120), (1030, 226), (930, 236),
                  (850, 246), (800, 264), (770, 296), (750, 316), (700, 304), (560, 274), (380, 252), (0, 228)]
    than_sau = [(0, 0), (380, -6), (700, -22), (850, -12), (985, 14), (1000, 120), (1030, 262), (930, 290),
                (850, 318), (800, 350), (775, 392), (752, 424), (700, 402), (560, 344), (380, 296), (0, 262)]
    de_cup = [(0, 0), (232, -18), (246, 34), (120, 62), (8, 92)]
    tui_sau = [(0, 0), (150, 0), (156, 128), (78, 160), (-6, 128)]
    lot_tui = [(0, 0), (170, 0), (170, 110), (120, 116), (70, 100), (30, 64)]
    baget = [(0, 0), (190, 0), (190, 42), (60, 44), (24, 32), (6, 14)]
    cap = rect(860, 84)
    dong_ho = rect(84, 92)
    day = rect(520, 32)

    def m(pid: str, q: int, pts: list[Point], guong: bool = False) -> dict[str, Any]:
        """Một loại mảnh; guong = True lấy ảnh gương (mảnh bên phải)."""
        pts = [(x * ti_le * ong, y * ti_le * rong) for x, y in pts]
        return poly(pid, q, [(x, -y) for x, y in pts] if guong else pts)

    return [m("ThanTruocTrai", 1, than_truoc), m("ThanTruocPhai", 1, than_truoc, True),
            m("ThanSauTrai", 1, than_sau), m("ThanSauPhai", 1, than_sau, True),
            m("DeCupTrai", 1, de_cup), m("DeCupPhai", 1, de_cup, True), m("TuiSau", 2, tui_sau),
            m("LotTuiTrai", 1, lot_tui), m("LotTuiPhai", 1, lot_tui, True), m("BaGet", 2, baget),
            m("Cap", 2, cap), m("TuiDongHo", 1, dong_ho), m("DayPassant", 1, day)]


def problem(pieces: list[dict[str, Any]]) -> dict[str, Any]:
    """Một file input hoàn chỉnh."""
    return {"L": L, "W": W, "pieces": pieces}


# ---------------------------------------------------------------- các ca cố định

def fixed_cases() -> list[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    """Các ca cố định: (tên, mô tả, input, kết quả mong đợi)."""
    cases = []

    def add(name: str, desc: str, pieces: list[dict[str, Any]], expect: dict | None = None) -> None:
        cases.append((name, desc, problem(pieces), expect or {}))

    add("s03_rect_n0", "Chữ nhật 3000x1600: xoay góc nào cũng không lọt khổ 1500",
        [poly("R", 1, rect(3000, 1600))], {"n": 0})
    add("s04_rect_n1", "Chữ nhật 4000x1400: chỉ xếp được 1 bộ",
        [poly("R", 1, rect(4000, 1400))], {"n": 1})
    add("s05_rect_n2", "Chữ nhật 2900x1450: đúng 2 bộ (2900 + 1 + 2900 <= 6000)",
        [poly("R", 1, rect(2900, 1450))], {"n": 2})
    add("s07_exact_gap_strips", "Dải 599.1x1500: đúng 10 bộ chỉ khi khe đúng 1 mm (10*599.1 + 9 = 6000)",
        [poly("Strip", 1, rect(599.1, 1500))], {"n": 10})
    add("r01_quan_jean", "Quần jean 5 túi cỡ thật (ống dài khoảng 1 m), mảnh trái và phải riêng", quan_jean())
    add("r02_quan_jean_nho", "Cùng rập thu nhỏ 0,36 lần, cỡ mảnh giống tập train", quan_jean(0.36))
    add("r03_quan_short", "Quần short denim: ống ngắn, thân rộng", quan_jean(0.8, ong=0.55, rong=1.1))
    return cases


# ---------------------------------------------------------------- bộ ngẫu nhiên

def random_case(rng: random.Random) -> dict[str, Any]:
    """Một quần jean ngẫu nhiên: cỡ, độ dài ống và độ rộng thay đổi."""
    return problem(quan_jean(rng.uniform(0.3, 1.0), rng.uniform(0.5, 1.1), rng.uniform(0.9, 1.25)))


def area_upper_bound(inp: dict[str, Any]) -> int:
    """Cận trên thô của n: floor(L*W / diện tích một bộ)."""
    a = 0.0
    for p in inp["pieces"]:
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
        cases.append((f"r{args.seed:03d}_{k:04d}", "Quần ngẫu nhiên", random_case(rng), {}))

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
