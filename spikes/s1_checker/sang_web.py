"""Đổi output của solver sang định dạng web checker (thêm piece_ref, rotation, x, y).

Web it-hackathon-2026.vercel.app tự đổi tên mảnh thành A, B, C… nên không nhận piece_id gốc.
Chạy:  uv run python spikes/s1_checker/sang_web.py input.json output.json output_web.json
Lưu ý: khi nạp lên web, file input phải giữ đúng tên, vì piece_ref ghi tên file input.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_files import web_placement  # noqa: E402


def main() -> None:
    """Đọc input và output, ghi bản web."""
    inp_path, out_path, web_path = sys.argv[1:4]
    with open(inp_path) as f:
        inp = json.load(f)
    with open(out_path) as f:
        out = json.load(f)
    ten = os.path.basename(inp_path)
    web = [web_placement(inp, ten, p) for p in out["placements"]]
    with open(web_path, "w") as f:
        json.dump({"placements": web}, f)
    print(f"{web_path}: {len(web)} mảnh (web chỉ nạp tối đa 400)")


if __name__ == "__main__":
    main()
