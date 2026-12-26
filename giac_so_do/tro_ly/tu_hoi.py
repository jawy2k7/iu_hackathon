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
    ([("228.json", "moi_bo")], ["Nên chọn phương án nào?", "3 phuong án khác nhau ở đâu và tối ưu chỗ nào", "phương án nào ít bàn nhất, tốn thêm bao nhiêu vải", "khe giữa các chi tiết đang để bao nhiêu, tăng lên thì sao"]),
    ([("44720.json", "moi_bo")], ["điểm nối mảnh là gì", "điểm nối vải của sơ đồ 1 nằm ở đâu", "nút nén chặt để làm gì", "file kết quả nộp là gì", "canh sọc thì làm sao", "có tính được nhiều cuộn vải không",
                                  "đường cắt trước và sau là gì", "sửa số lượng cỡ M được không", "shadow mode là gì"]),
    ([], ["hiệu suất trung bình của giải pháp là bao nhiêu", "ý tôi là hiệu suất qua các lần thử và độ tin cậy của pp là bao nhiêu", "khả năng tối đa của mô hình là gì", "giải thích thuật toán xếp",
          "Giải thích kỹ hơn câu trả lời vừa rồi", "còn phần chia đơn thì thuật toán làm sao", "đơn 9968 thử ra bao nhiêu", "vì sao không dùng AI để xếp luôn", "tính lâu hơn thì được thêm bao nhiêu",
          "trợ lý này là mô hình gì, đã test thế nào", "so với phần mềm khác thì sao", "NFP là gì", "luyện kim là gì"]),
    ([], ["Phần mềm này dùng thế nào?", "ứng dụng này có thể làm gì", "đầu vào có thể có là gì, các thông số gì có thể sử dụng", "Giải thích kỹ hơn câu trả lời vừa rồi",
          "Hiệu suất là gì?", "Cho ví dụ dễ hiểu"]),
    ([("9968.json", "moi_bo"), ("9968.json", "tu_do")],
     ["Tóm tắt kết quả giúp tôi", "Vì sao hiệu suất chỉ được chừng này?", "Làm sao để bớt vải?", "Sơ đồ 1 với sơ đồ 2 cái nào khít hơn, vì sao?", "So với lần chạy trước thì sao?",
      "Tổng chi phí này tính thế nào?", "Giải thích kỹ hơn câu trả lời vừa rồi", "AI có tham gia xếp sơ đồ không?", "Xóa giúp tôi sơ đồ 1", "Đơn này đặt bao nhiêu cái?", "Kết quả này đáng tin tới đâu?", "hiệu suất đơn này so với các đơn đã thử thì cao hay thấp"]),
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
                while goi(goc, "/api/tro-ly/ranh")["giay"] < 90:  # có người đang hỏi thì nhường mô hình
                    time.sleep(5)
                goi(goc, "/api/tro-ly", {"hoi": c, "cua_so": cua_so, "phien": phien})
            except OSError as e:
                print("TU HOI lỗi:", c, e, flush=True)
    print("TU HOI: xong", flush=True)


if __name__ == "__main__":
    main()
