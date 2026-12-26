"""Tự hỏi trợ lý một bộ câu qua đúng API của web, để đọc lại câu trả lời sau mỗi lần sửa khung.

    MAT_KHAU_DEMO=... uv run python -m tro_ly.tu_hoi http://127.0.0.1:8765
Web phải mở với --nhat-ky: câu hỏi và câu trả lời nằm trong nhật ký của web.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.request
from typing import Any

# (đề và chế độ hướng cần chạy trước, các câu hỏi liền mạch trong một cửa sổ)
BO_CAU: list[tuple[list[tuple[str, str]], list[str]]] = [
    ([], ["Phần mềm này dùng thế nào?", "ứng dụng này có thể làm gì", "đầu vào có thể có là gì, các thông số gì có thể sử dụng", "Giải thích kỹ hơn câu trả lời vừa rồi",
          "Hiệu suất là gì?", "Cho ví dụ dễ hiểu"]),
    ([("9968.json", "moi_bo"), ("9968.json", "tu_do")],
     ["Tóm tắt kết quả giúp tôi", "Vì sao hiệu suất chỉ được chừng này?", "Làm sao để bớt vải?", "Sơ đồ 1 với sơ đồ 2 cái nào khít hơn, vì sao?", "So với lần chạy trước thì sao?",
      "Tổng chi phí này tính thế nào?", "Giải thích kỹ hơn câu trả lời vừa rồi", "AI có tham gia xếp sơ đồ không?", "Xóa giúp tôi sơ đồ 1", "Đơn này đặt bao nhiêu cái?"]),
]


def goi(goc: str, duong: str, than: dict[str, Any] | None = None) -> dict[str, Any]:
    ma = base64.b64encode(f"demo:{os.environ.get('MAT_KHAU_DEMO', '')}".encode()).decode()
    r = urllib.request.Request(goc + duong, None if than is None else json.dumps(than).encode(), {"Content-Type": "application/json", "Authorization": f"Basic {ma}"})
    with urllib.request.urlopen(r, timeout=200) as x:
        return json.load(x)


def main() -> None:
    goc = sys.argv[1]
    print("TU HOI: bắt đầu", flush=True)
    for i, (don, cau) in enumerate(BO_CAU):
        phien = [goi(goc, "/api/plan", {"de": goi(goc, f"/api/de-co-san/{f}"), "ten_file": f, "huong": h, "giay_moi_so_do": 2, "so_lan_giac": 8, "song_song_so_do": 2,
                                        "dung_uoc_tinh_thong_minh": True})["session_id"] for f, h in don]
        cua_so = f"tu-hoi-{i}-{time.time_ns()}"
        for c in cau:
            try:
                goi(goc, "/api/tro-ly", {"hoi": c, "cua_so": cua_so, "phien": phien})
            except OSError as e:
                print("TU HOI lỗi:", c, e, flush=True)
    print("TU HOI: xong", flush=True)


if __name__ == "__main__":
    main()
