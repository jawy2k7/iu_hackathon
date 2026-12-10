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
| 2 | Clone dataset, dựng cấu trúc repo | Huy | 09/12 | ✅ | Môi trường chung: Python 3.13 + Numba qua `uv sync` |
| 3 | `io_json.py` đọc/ghi JSON | | 10/12 | ✅ | |
| 4 | `draw_svg.py` vẽ mảnh (lật trục y) | | 10/12 | ✅ | Vẽ sơ đồ cắt + vẽ các loại mảnh |
| 5 | `geometry.py` xoay/dời từ đỉnh gốc | | 10/12 | ✅ | Kiểm tra bằng ví dụ trong đề |
| 6 | Thử web checker it-hackathon-2026.vercel.app | | 11/12 | ⬜ | Ghi lại luật phạt thực tế |
| 7 | `verifier.py` (trong vải + khe ≥ 1 mm) | | 11/12 | 🟡 | 35 test qua; còn so sánh với web checker |
| 8 | `timer.py` dừng ở khoảng 105 giây | | 12/12 | ✅ | Mảnh rất nặng (256 đỉnh) có thể lố hạn vài giây |
| 9 | Solver v0/v1 Bottom-Left Fill | | 13/12 | ✅ | v0 BLF; v1 thêm ghép cặp 180° + GLS co dải |
| 10 | `benchmark.py` chạy trên các file train | | 13/12 | 🟡 | Xuất CSV vào `results/`; đang chạy đủ 1000 file trên Kaggle |
| 11 | Tối ưu: mảnh lớn trước, mảnh nhỏ nhét vào hốc | | 17/12 | 🟡 | Phương án A – lặp khối: đang so với v1 |
| 12 | Thành phần AI (chọn thứ tự / góc) | | 18/12 | ⬜ | Cần team chốt |
| 13 | Test dữ liệu giống đề ẩn (hình tròn, 256 đỉnh) | | 18/12 | 🟡 | 14 bộ trong `tests/stress/`; solver hợp lệ trên cả 14, s07 thiếu vì khe 1,001 mm, s09 kém v0 |
| 14 | Viết Hồ sơ Vòng loại | | 20/12 | ⬜ | Nộp sớm trước 20:00 |
| 15 | Public repo + cập nhật `AI_USAGE.md` | | 25/12 | ⬜ | |
| 16 | Chuẩn bị slide, kịch bản video, pitch | | 25/12 | ⬜ | |

## Quyết định của team

| Ngày | Quyết định | Lý do | Người chốt |
|---|---|---|---|
| 09/12/2026 | Thuật toán xếp chính: hướng 1 (BLF + ghép cặp 180° + GLS kiểu sparrow) | Nhanh có nghiệm hợp lệ, GLS cải thiện dần trong 105 s | Huy |
| | Biên an toàn khe (vd. 1,0005 mm) | | |
| | Phần AI dùng cho việc gì | | |
| 09/12/2026 | Lõi solver viết bằng Python + Numba (không dùng Rust/C++) | S2: Numba chậm hơn Rust ~1,4 lần (1 luồng), ~1,2 lần (10 luồng), dưới ngưỡng 5 lần; cả đội đã biết Python | |

## Kết quả benchmark

| Ngày | Phiên bản | Số file | n trung bình | Tỉ lệ dùng vải | Thời gian P90 | Lỗi verifier |
|---|---|---|---|---|---|---|
| 09/12/2026 | v0 BLF (40 s/file) | 20 | 17,85 (cận trên 22,95) | 74,5% | — | 0 |
| 09/12/2026 | v1 BLF + cặp 180° + GLS (40 s/file) | 20 | 18,50 | 76,8% | — | 0 |
| 09/12/2026 | v1 (105 s/file, dừng giữa chừng) | 156 | 17,85 (cận trên 21,85) | 78,1% | 95,9 s | 0 |

## Nhật ký hằng ngày

### 09/12
- Đã làm: verifier.py (35 test qua), draw_svg.py, gen_stress.py sinh 14 bộ test khó; thử nghiệm S2: Rust 4,5 µs/bước, Numba 6,2 µs/bước, Python thuần 473 µs/bước (xem spikes/s2_speed/README.md); chốt dùng Numba; dựng môi trường Python 3.13 + Numba bằng uv (pyproject.toml, README.md)
- Vướng: chưa rõ 1 lỗi khe bị trừ bộ đó hay cả bài n = 0
- Ngày mai: thử web checker (việc 6) để so với verifier; hỏi BTC máy chấm cài Python bản nào (Numba cần ≤ 3.13)

### 09/12 (tối)
- Đã làm: solver v0 BLF và v1 (ghép cặp 180° + GLS co dải); benchmark.py; chạy v1 trên 156/1000 file × 105 s (78,1% vải, 0 lỗi); phương án A lặp khối (42 test qua); đẩy benchmark 1000 file v1 và A lên Kaggle (CPU, không trừ quota tuần)
- Vướng: lặp khối chưa thắng BLF trên 2 file thử (mép khối phẳng, khối không lồng vào nhau); GLS chậm, thường chỉ thêm 1 bộ; khe nội bộ 1,001 mm làm mất ca s07
- Ngày mai: so kết quả v1 với A (20 file trên máy + 1000 file Kaggle), cân nhắc GLS biên tuần hoàn; team chốt biên an toàn khe
