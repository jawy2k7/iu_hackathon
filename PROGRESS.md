# Tiến độ nhóm — IT Hackathon 2026

**Mốc quan trọng**
- 20/12/2026, 23:59: nộp Hồ sơ Vòng loại (B1–B6, mục B3 có số liệu benchmark)
- Trước 26/12: public repo Vòng loại
- 26/12, 09:00 → 27/12, 11:00: thi 24 giờ (repo mới, commit ít nhất mỗi 2 giờ)
- 27/12, trước 11:15: nộp repo + README, slide ≤ 12 trang, video ≤ 3 phút
- 27/12, 13:00: thuyết trình

Trạng thái: ⬜ chưa làm · 🟡 đang làm · ✅ xong · 🔴 bị chặn

## Thành viên & vai trò

| Thành viên | Vai trò chính | Liên hệ |
|---|---|---|
| Huy | | |
| | | |
| | | |

## Bảng công việc

| # | Việc | Người làm | Hạn | Trạng thái | Ghi chú |
|---|---|---|---|---|---|
| 1 | Chốt đội đủ 3–5 người | Huy | 10/12 | 🟡 | |
| 2 | Clone dataset, dựng cấu trúc repo | Huy | 09/12 | 🟡 | |
| 3 | `io_json.py` đọc/ghi JSON | | 10/12 | 🟡 | |
| 4 | `draw_svg.py` vẽ mảnh (lật trục y) | | 10/12 | ✅ | Vẽ sơ đồ cắt + vẽ các loại mảnh |
| 5 | `geometry.py` xoay/dời từ đỉnh gốc | | 10/12 | 🟡 | Kiểm tra bằng ví dụ trong đề |
| 6 | Thử web checker it-hackathon-2026.vercel.app | | 11/12 | ⬜ | Ghi lại luật phạt thực tế |
| 7 | `verifier.py` (trong vải + khe ≥ 1 mm) | | 11/12 | 🟡 | 35 test qua; còn so sánh với web checker |
| 8 | `timer.py` dừng ở khoảng 105 giây | | 12/12 | ⬜ | |
| 9 | Solver v0/v1 Bottom-Left Fill | | 13/12 | ⬜ | |
| 10 | `benchmark.py` chạy trên các file train | | 13/12 | ⬜ | Xuất CSV vào `results/` |
| 11 | Tối ưu: mảnh lớn trước, mảnh nhỏ nhét vào hốc | | 17/12 | ⬜ | |
| 12 | Thành phần AI (chọn thứ tự / góc) | | 18/12 | ⬜ | Cần team chốt |
| 13 | Test dữ liệu giống đề ẩn (hình tròn, 256 đỉnh) | | 18/12 | 🟡 | 14 bộ trong `tests/stress/`; chưa có solver để chạy |
| 14 | Viết Hồ sơ Vòng loại | | 20/12 | ⬜ | Nộp sớm trước 20:00 |
| 15 | Public repo + cập nhật `AI_USAGE.md` | | 25/12 | ⬜ | |
| 16 | Chuẩn bị slide, kịch bản video, pitch | | 25/12 | ⬜ | |
| 17 | Bộ chuẩn `PPJ-Bench v1` & sửa 5 điểm nghẽn | Team + AI | 22/12 | ✅ | `318/333 → 333/333` PASS `verifier.py` (PO lớn 48/48, nghiêng nhẹ & cùng chiều áo tiết kiệm 7,2–8,1 tr/8 PO) |
| 18 | Wave 1 (`C1 + C2 + C3`): góc riêng, đa khổ cuộn/độ co Denim, CAD AAMA/CNC ISO `.cut`, Pre-Costing/Shadow Mode | Team + AI | 23/12 | ✅ | Tích hợp sạch 28 file (0 chồng chéo), build `nest` + `harness` 0 warning |
| 19 | Kiểm thử tích hợp Wave 1 & đối chứng `PPJ-Bench v1` | Team + AI | 23/12 | ✅ | `205/205` unittest + E2E C1+C2+C3 + `12/12` giấy phép sạch + `285/285` PPJ-Bench v1 PASS |

## Quyết định của team

| Ngày | Quyết định | Lý do | Người chốt |
|---|---|---|---|
| | Thuật toán xếp chính | | |
| | Biên an toàn khe (vd. 1,0005 mm) | | |
| | Phần AI dùng cho việc gì | | |
| | Có viết lõi bằng C++/Numba không | | |

## Kết quả benchmark

| Ngày | Phiên bản | Số file | n trung bình | Tỉ lệ dùng vải | Thời gian P90 | Lỗi verifier |
|---|---|---|---|---|---|---|
| 22/12 | `giac-so-do / sau_toi_uu` (sửa 5 điểm nghẽn) | 333 ca PPJ-Bench v1 | — | 2c: 84,65% · 1c: 81,52% · ±2°: 84,51% · CCA: 83,31% | ~3–4 s/ca | **0/333** |
| 23/12 | `giac-so-do / Wave 1` (C1+C2+C3, 8 luồng, 3 seed) | 285 ca ESICUP + PPJ-Core | `set_000000` thi gốc: **n=31** | 2c: **85,00%** · 1c: **82,04%** · ±2°: **85,04%** · CCA: **83,72%** | ~2,6–3,5 s/ca | **0/285** |

## Nhật ký hằng ngày

### 09/12
- Đã làm: verifier.py (35 test qua), draw_svg.py, gen_stress.py sinh 14 bộ test khó
- Vướng: chưa rõ 1 lỗi khe bị trừ bộ đó hay cả bài n = 0
- Ngày mai: thử web checker (việc 6) để so với verifier

### 22/12
- Đã làm: Dựng `PPJ-Bench v1` (12 mã Core / 60 mã Full, 7 ESICUP SOTA, 12 PO xuất khẩu); phân tích và sửa 5 điểm nghẽn (`solver_cpp/` + `ke_hoach.py`/`vong_lap.py`/`quy_tac.py`), nâng từ `318/333` lên `333/333` PASS `verifier.py`, đạt `137/137` unittest & `12/12` gói sạch giấy phép
- Vướng: `mot_chieu` (0°) và `shirts`/`swim` còn cách SOTA ~4–5 đ%
- Ngày mai: Triển khai Wave 1 song song 3 nhánh (`C1` lõi C++, `C2` planner/PPJ, `C3` CAD/CNC/ERP/Web)

### 23/12
- Đã làm: Hoàn tất & tích hợp sạch 28 file Wave 1 (`C1 + C2 + C3`), build `nest` + `harness` 0 warning; `205/205` unittest + E2E C1+C2+C3 (`14,34s`) + `12/12` giấy phép PASS; `PPJ-Bench v1` (`285/285` PASS) tăng toàn bộ 6/6 chế độ PPJ-Core (`+0,35..+0,53 đ%`) và `swim` (`+1,28/+1,72 đ%`); CNC giảm `58,66–65,42%` chạy không tải; cập nhật `AI_USAGE.md`, `PROGRESS.md`, `giac_so_do/README.md`, commit & push nhánh `giac-so-do`
- Vướng: Lõi C++ chưa tự né vùng lỗi vải & khóa pha sọc/caro trực tiếp trong GLS (mới có validator vector + UI); chưa kiểm trên file DXF thật của xưởng
- Ngày mai: Mở Wave 2 (native C++ vùng lỗi/sọc/caro, NFP/edge-sliding cho `shirts`/`swim`/`mot_chieu`, đồng bộ đa mã vải `CHINH/LOT/KEO`, benchmark `PPJ-Full` 60 mã)
