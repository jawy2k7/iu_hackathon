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
| 20 | Wave 2 + 2.1 (`W2-A` + `W2-B`): native vùng lỗi/canh sọc, đồng bộ đa mã vải, snap sọc, overlay CNC, Demo sọc+lỗi & tinh chỉnh `swim`/CCA | Team + AI | 23/12 | ✅ | Tích hợp sạch, vá 3 ghi chú LOW, build `0` warning, `27/27` `test_wave2` (5/5 E2E) + `11/11` `test_web_erp` + `144/144` PPJ-Core PASS (`85,14%` 2c / `85,17%` ±3° / `83,77%` CCA) |
| 21 | Swiss Industrial CAD UI + Wave 3 (Trục 1+2): C++ `--init` (`SS-Opt`), 6 chế độ góc ShapeShifter, `phan_tich.py`, Pareto 3 mục tiêu, API/UI khóa mảnh | Team + AI | 23/12 | ✅ | `255/255` unittest + `14/14` stress + QA trình duyệt thật `1440×900` & `375×812` PASS (`SS-Opt` rút ngắn `13,6 mm` live) |
| 22 | Wave 4 (`W4-A` + `W4-B`): tăng tốc C++ (`wm_`, coll-first `eval`, `bound_r`) & tổ hợp `CORE` (`FLIP3` + `SEAT` + `SHARE1` `SharedStrip`) | Team + AI | 24/12 | ✅ | `evals/s +13,0%`, ASan/UBSan `6/6`, `15/15` stress+train, `255/255` unittest, `333/333` PPJ-Bench v1 đỉnh mới (`85,26%` ±3° / `84,01%` CCA / `82,41%` 1c, 12 PO `-245,5 m` / `-15,29 tr`) |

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
| 23/12 | `giac-so-do / Wave 2` (W2-A+W2-B, 8 luồng, 2 seed) | 144 ca PPJ-Core | `set_000000` thi gốc: **n=30** (bit-exact) | 2c: 85,11% · 1c: **82,10%** · ±3°: **85,17%** · CCA: 83,57% | ~2,6 s/ca | **0/144** |
| 23/12 | `giac-so-do / Wave 2.1` (tinh chỉnh `swim`/CCA + UI) | 144 ca PPJ-Core | `set_000000` thi gốc: **n=30** (bit-exact) | 2c: **85,14%** · 1c: 82,04% · ±1°: **85,00%** · ±3°: **85,17%** · CCA: **83,77%** | ~2,6 s/ca | **0/144** |
| 23/12 | `giac-so-do / Wave 2.1` (mốc full đối chứng) | 333 ca PPJ-Bench v1 | — | 2c: 85,18% · 1c: 82,09% · ±1°: 84,96% · ±2°: 85,04% · ±3°: 85,08% · CCA: 83,78% | ~3,0 s/ca | **0/333** |
| 23/12 | `giac-so-do / Wave 3 + UI` (Trục 1+2 + Swiss CAD UI) | `255` unittest + `14` stress | `set_000000` thi gốc: **n=30** | `SS-Opt` live: `3708,6 → 3695,0 mm` (`-13,6 mm`, `83,76% → 84,07%`) | ~1,7 s (`SS-Opt`) | **0/269** |
| 24/12 | `giac-so-do / Wave 4` (A1.1+A1.4+`bound_r` + `CORE`) | 333 ca PPJ-Bench v1 | `set_000000`: **n=30** (`+13,0% evals/s`) | 2c: **85,18%** · 1c: **82,41%** · ±1°: **85,14%** · ±2°: **85,17%** · ±3°: **85,26%** · CCA: **84,01%** | ~3,0 s/ca | **0/333** |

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
- Đã làm: Hoàn tất & tích hợp sạch 28 file Wave 1 (`C1 + C2 + C3`), build `nest` + `harness` 0 warning; `205/205` unittest + E2E C1+C2+C3 (`14,34s`) + `12/12` giấy phép PASS; `PPJ-Bench v1` (`285/285` PASS) tăng toàn bộ 6/6 chế độ PPJ-Core (`+0,35..+0,53 đ%`) và `swim` (`+1,28/+1,72 đ%`); cập nhật `AI_USAGE.md`, `PROGRESS.md`, `giac_so_do/README.md`, commit `2260b57` & push nhánh `giac-so-do`
- Đã làm (Wave 2 + 2.1): Tích hợp native C++ `defects`/`--defects` & `pattern_repeat`/`match_group` (khớp đẳng thức tọa độ `tx = p.x - origin_off.x`), 2-pass `compact()` + Tail Re-Seat (ngưỡng `avg_fill < 0,65` tách `swim`), `ruin_recreate()` có rollback; đồng bộ đa mã vải `CHINH/LOT/KEO`, snap lưới sọc, overlay đường bay CNC, UI đa mã vải & nút 1-click `Demo sọc + lỗi`. Đạt `27/27` `test_wave2` (5/5 E2E) + `11/11` `test_web_erp` + `12/12` giấy phép PASS; `PPJ-Core` lập đỉnh mới `85,14%` (2c) / `85,00%` (±1°) / `85,17%` (±3°) / `83,77%` (CCA); `set_000000` thi gốc khớp bit-for-bit (`n=30`); hạn mức Claude Pro dừng an toàn `5h = 72%`, `7d = 70%`
- Vướng: Chưa mở thử giao diện Wave 2.1 trên trình duyệt thật và chưa kiểm chuẩn file DXF thật của xưởng
- Ngày mai: Mở demo trình duyệt kiểm trực quan `Demo sọc + lỗi` + `Đa mã vải`, chạy `PPJ-Full` (60 mã) và kiểm thử DXF thật nếu có

### 23–24/12
- Đã làm (Swiss CAD UI + Wave 3 Trục 1+2): Thiết kế lại Web Demo chuẩn Swiss Industrial CAD (`#0f172a`/`#1d4ed8`/`#047857`, 100% offline không CDN); hoàn tất C++ `--init` (`SS-Optimiser`), 6 chế độ góc ShapeShifter (`bon_chieu`, `tu_do`, nghiêng độc lập), `phan_tich.py` (`Splice Marks`, `Y-band`, `Pin/Renest`, `nen_chat_so_do`), Pareto 3 mục tiêu, API `/api/{pin-renest,optimize-marker,pareto}` & UI tương tác; kiểm toán vá 4 điểm, QA trình duyệt thật `1440×900` & `375×812` PASS (`SS-Opt` rút ngắn `13,6 mm`).
- Đã làm (Wave 4): Tích hợp Worker A (`wm_` phẳng `N<=512` fallback map, coll-first `eval()` + guard `i>=0`, `bound_r=1e100`) và Worker B `CORE` (`FLIP3`, `SEAT` 1-pass rập lõm, `SHARE1` `SharedStrip` mutex `margin=0,2%` + `sync_phases`); kiểm toán độc lập `PASS`, ASan/UBSan `6/6`, stress+train `15/15`, Python tests `255/255`, giấy phép `12/12`, **`333/333` PPJ-Bench v1** đỉnh mới (`+13,0% evals/s`, `nghieng_3 85,26%`, `cung_chieu_ao 84,01%`, `mot_chieu 82,41%`, ESICUP `+0,133 pp` vs Wave 2.1, 12 PO tiết kiệm **`-245,5 m` / `-15,29 tr VNĐ`**).
- Vướng: Còn 3 lỗi CSS nhỏ từ QA trình duyệt (card 05 sticky sát đáy, nhãn `"Ít bàn cắt nhất"` xuống dòng ở `#pareto-card`, khoảng trống SVG mobile 375px); `so_sanh.py` thiếu `matplotlib` trong `.venv`; chưa thử DXF thật từ xưởng.
- Ngày mai: Cập nhật `giac_so_do/README.md`, làm slide `≤ 12` trang + video `≤ 3` phút trước hạn `25/12`, vá 3 lỗi CSS nhỏ, đánh giá `A2 kDirections=24` nếu cần và chuẩn bị kịch bản 24h Chung kết (`26–27/12`).
