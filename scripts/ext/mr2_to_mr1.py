"""Cầu nối MR2 -> MR1: chuyển các khúc vải tồn (leftover) từ báo cáo MR2 sang input JSON của MR1.

Quy trình khép kín "không phí vải" (mo-rong-1-nhieu-tam.md mục 3):
1. MR2 lập sơ đồ ngắn nhất L cho đơn hàng trên cuộn vải khổ W -> sinh khúc tồn (leftover = 6000 - L).
2. Script này đọc danh sách report JSON của MR2 (hoặc danh sách độ dài khúc tồn --remnants)
   và đóng gói thành file input MR1 chuẩn với trường "sheets", "split_sets", "pieces" (và tùy chọn "target_sets").

Ví dụ:
    uv run python scripts/ext/mr2_to_mr1.py --pieces ../ITHackathon/train/set_000000.json \
        --remnants 1450x1500,1120x1500,980x1500,1320x1500 --split-sets -o mr1_from_mr2.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)


def sheets_from_mr2_reports(
    report_paths: list[str],
    default_width: float = 1500.0,
    min_length: float = 100.0,
) -> list[dict[str, Any]]:
    """Đọc các file --report JSON của MR2 (có khóa 'leftover', tùy chọn 'W'/'width') thành danh sách tấm MR1."""
    sheets: list[dict[str, Any]] = []
    idx = 1
    for path in report_paths:
        with open(path, encoding="utf-8") as f:
            rep = json.load(f)
        if isinstance(rep, dict):
            entries = [rep]
        elif isinstance(rep, list):
            entries = rep
        else:
            continue
        for item in entries:
            if not isinstance(item, dict):
                continue
            rem = item.get("leftover")
            if rem is None and "L_roll" in item and "length" in item:
                rem = float(item["L_roll"]) - float(item["length"])
            if rem is None:
                continue
            rem_f = float(rem)
            if rem_f < min_length:
                continue
            w = float(item.get("W", item.get("width", default_width)))
            sid = str(item.get("sheet_id", f"MR2_R{idx}"))
            sheets.append({"id": sid, "L": round(rem_f, 3), "W": round(w, 3)})
            idx += 1
    return sheets


def parse_remnant_spec(spec: str, default_width: float = 1500.0) -> list[dict[str, Any]]:
    """Phân tích chuỗi '1450x1500,1120,980x1200' thành danh sách tấm MR1."""
    sheets: list[dict[str, Any]] = []
    for idx, tok in enumerate(spec.split(","), 1):
        s = tok.strip().lower()
        if not s:
            continue
        if "x" in s:
            a, b = s.split("x", 1)
            L, W = float(a), float(b)
        else:
            L, W = float(s), default_width
        if L > 0 and W > 0:
            sheets.append({"id": f"REM{idx}", "L": L, "W": W})
    return sheets


def build_mr1_from_mr2(
    pieces_inp: dict[str, Any],
    sheets: list[dict[str, Any]],
    split_sets: bool = True,
    target_sets: int | None = None,
) -> dict[str, Any]:
    """Tạo file đầu vào MR1 chuẩn từ bộ rập và các khúc tồn MR2."""
    if not sheets:
        raise ValueError("Danh sách khúc tồn rỗng (không có tấm nào đủ độ dài tối thiểu)")
    out: dict[str, Any] = {
        "sheets": sheets,
        "split_sets": split_sets,
        "pieces": pieces_inp["pieces"],
        "meta": {"pipeline": "MR2_leftover_to_MR1"},
    }
    if target_sets is not None:
        out["target_sets"] = target_sets
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Chuyển khúc tồn MR2 thành input JSON cho MR1")
    ap.add_argument("--pieces", required=True, help="file đề gốc chứa bộ rập ('pieces')")
    ap.add_argument("--reports", nargs="*", default=[], help="danh sách file --report JSON của MR2")
    ap.add_argument("--remnants", default="", help="danh sách khúc tồn viết tay, vd '1450x1500,1100x1500,900x1500'")
    ap.add_argument("--width", type=float, default=1500.0, help="khổ vải mặc định (mm)")
    ap.add_argument("--min-length", type=float, default=100.0, help="bỏ qua khúc tồn ngắn hơn mức này (mm)")
    ap.add_argument("--no-split", action="store_true", help="tắt tách bộ (split_sets=false)")
    ap.add_argument("--target-sets", type=int, default=None, help="đơn hàng D bộ (Q3)")
    ap.add_argument("-o", "--output", required=True, help="file input MR1 JSON đầu ra")
    a = ap.parse_args(argv)

    with open(a.pieces, encoding="utf-8") as f:
        pieces_inp = json.load(f)

    sheets: list[dict[str, Any]] = []
    if a.reports:
        sheets.extend(sheets_from_mr2_reports(a.reports, default_width=a.width, min_length=a.min_length))
    if a.remnants:
        sheets.extend(parse_remnant_spec(a.remnants, default_width=a.width))

    mr1_inp = build_mr1_from_mr2(
        pieces_inp,
        sheets,
        split_sets=not a.no_split,
        target_sets=a.target_sets,
    )
    os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
    with open(a.output, "w", encoding="utf-8") as f:
        json.dump(mr1_inp, f, ensure_ascii=False, indent=2)
    print(f"Đã tạo {a.output} với {len(sheets)} khúc tồn (tổng diện tích {sum(s['L']*s['W'] for s in sheets)/1e6:.2f} m²)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
