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
| 16 | Chuẩn bị slide, kịch bản video, pitch | | 25/12 | 🟡 | Đã xong slide 12 trang offline + kịch bản demo 3 phút, đã sửa số ESICUP và 12 PO (25/12); còn quay video <= 3 phút |
| 17 | Bộ chuẩn `PPJ-Bench v1` & sửa 5 điểm nghẽn | Team + AI | 22/12 | ✅ | `318/333 → 333/333` PASS `verifier.py` (PO lớn 48/48, nghiêng nhẹ & cùng chiều áo tiết kiệm 7,2–8,1 tr/8 PO) |
| 18 | Wave 1 (`C1 + C2 + C3`): góc riêng, đa khổ cuộn/độ co Denim, CAD AAMA/CNC ISO `.cut`, Pre-Costing/Shadow Mode | Team + AI | 23/12 | ✅ | Tích hợp sạch 28 file (0 chồng chéo), build `nest` + `harness` 0 warning |
| 19 | Kiểm thử tích hợp Wave 1 & đối chứng `PPJ-Bench v1` | Team + AI | 23/12 | ✅ | `205/205` unittest + E2E C1+C2+C3 + `12/12` giấy phép sạch + `285/285` PPJ-Bench v1 PASS |
| 20 | Wave 2 + 2.1 (`W2-A` + `W2-B`): native vùng lỗi/canh sọc, đồng bộ đa mã vải, snap sọc, overlay CNC, Demo sọc+lỗi & tinh chỉnh `swim`/CCA | Team + AI | 23/12 | ✅ | Tích hợp sạch, vá 3 ghi chú LOW, build `0` warning, `27/27` `test_wave2` (5/5 E2E) + `11/11` `test_web_erp` + `144/144` PPJ-Core PASS (`85,14%` 2c / `85,17%` ±3° / `83,77%` CCA) |
| 21 | Swiss Industrial CAD UI + Wave 3 (Trục 1+2): C++ `--init` (`SS-Opt`), 6 chế độ góc ShapeShifter, `phan_tich.py`, Pareto 3 mục tiêu, API/UI khóa mảnh | Team + AI | 23/12 | ✅ | `255/255` unittest + `14/14` stress + QA trình duyệt thật `1440×900` & `375×812` PASS (`SS-Opt` rút ngắn `13,6 mm` live) |
| 22 | Wave 4 (`W4-A` + `W4-B`): tăng tốc C++ (`wm_`, coll-first `eval`, `bound_r`) & tổ hợp `CORE` (`FLIP3` + `SEAT` + `SHARE1` `SharedStrip`) | Team + AI | 24/12 | ✅ | `evals/s +13,0%`, ASan/UBSan `6/6`, `15/15` stress+train, `255/255` unittest, `333/333` PPJ-Bench v1 đỉnh mới (`85,26%` ±3° / `84,01%` CCA / `82,41%` 1c, 12 PO vải 1 chiều `-122,8 m` / `-7,14 tr`) |
| 23 | Wave 5 (Kit Chung kết 25/12): vá 3 lỗi CSS QA, `/api/export-report` PDF offline, fallback SVG `so_sanh.py`, `README.md` 5.5, `chay_demo.sh`, kịch bản demo 3 phút, slide 12 trang offline, `test_wave5_prod.py` | Team + AI | 24/12 | ✅ | `275/275` unittest, `12/12` giấy phép, QA Web UI + Slide 12 trang PASS, `0` CDN ngoài; 5 ý `w5a` C++ không vượt nhiễu nên revert về Wave 4 |
| 24 | Wave 6 (Chạy lâu `4s→60s`): Stage 3 `exact_compress()` (`simplify_frac=0.0`, `>=10s`) + 4 bản vá Auditor | Team + AI | 24/12 | ✅ | `0` warning, `8/8` ASan/UBSan, `15/15` stress (`s13 n=9610`), `275/275` unittest, `full25 3s -0,006 pp`, `0` lỗi verifier (`trousers 60s 90,31%`, `DN03 60s 91,28%`, `DN02 30s` TB4 `+1,02 pp`) |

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
| 24/12 | `giac-so-do / Wave 5` (11 chế độ + Kit 25/12) | 618 ca (11 chế độ) + 275 unittest | `set_000000`: **n=30** | `bon_chieu`: **86,03%** · `chi_tiet_nho_4c`: **85,96%** · `nghieng_3`: **85,26%** · `hai_chieu`: **85,18%** · `tu_do`: **84,30%** | ~3,0 s/ca | **0/618** |
| 24/12 | `giac-so-do / Wave 6` (Stage 3 chạy lâu `4s→60s`) | Showdown `4–60s` + `25×2` + `15` stress + `8` ASan | `s13`: **n=9610** · `set_000000`: **n=30** | `trousers 60s`: **90,28%** (2c) / **90,31%** (±2°) · `DN03 60s`: **91,28%** · `DN01 30s`: **89,95%** · `DN02 30s` TB4: **87,66%** (`+1,02 pp`) · `DN04 60s`: **81,71%** | 4–60 s/ca | **0** |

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

### 24/12 (Wave 5 & Wave 6)
- Đã làm (Wave 5 — Kit Chung kết 25/12): Vá 3 lỗi CSS QA; thêm `/api/export-report` xuất báo cáo A4/PDF offline (SVG nhúng + KPI/Shadow/Pareto/Splice/Y-band + SHA-256); thêm fallback SVG thuần Python cho `so_sanh.py`; hoàn thiện mục 5.5 `giac_so_do/README.md`, `chay_demo.sh`, `KICH_BAN_DEMO_3PHUT.md`, bộ slide 12 trang Swiss CAD 100% offline (`slide_chung_ket.html`), và `test_wave5_prod.py` (20 test). Ablation 5 ý C++ `w5a` không vượt nhiễu nên revert sạch về Wave 4. Refresh benchmark 11 chế độ đạt `618/618 PASS` (`bon_chieu 86,03%`), vá 4 điểm Auditor, đạt `275/275` unittest + `12/12` giấy phép + QA Web UI & Slide 12 trang PASS.
- Đã làm (Wave 6 — Chạy lâu `4s→60s` & Stage 3 Exact-Outline Compression): Thêm `exact_compress()` (`simplify_frac=0.0`, chạy khi `time >= 10s && stage1_frac < 0.95`, bù góc `theta0` qua `move_to`) vào `solver_cpp/src/main.cpp` kèm 4 bản vá Auditor (`used_stage3`, `s2_frac` tương đối theo `stage1_frac`, kiểm `Lorig`, ngưỡng `1e-9`). Revert sạch các ý ablation không vượt nhiễu (`w6a` GLS carryover / basin-escape / schedule; `stage1_frac=0.25`, `make_pairs 1.5s`, `max_parts=3`). Kết quả (`gap=1,0005 mm`, `8t`, `0` lỗi verifier): `trousers/hai_chieu` `30s 90,15%` / `60s 90,28%`; `trousers/nghieng_2` `30s 90,17%` / `60s 90,31%`; `DN01` `30s 89,95%` (`+0,49 pp`); `DN03` `30s 90,30%` / `60s 91,28%`; `DN02` `30s` TB 4 seed `86,63% → 87,66%` (`+1,02 pp`, seed 2 thoát bẫy `+3,23 pp`, seed 4 `89,24%`); `DN04` `60s 81,71%`. Xác thực: `build.sh --ml` `0` warning, `8/8` ASan/UBSan, `defects+pattern_repeat` `defect_hits=0`, `15/15` stress (`s13 n=9610`), `275/275` Python tests, `full25 3s -0,006 pp`.
- Việc còn lại trước hạn `25/12`: Public repo Vòng loại, quay video demo `<= 3` phút theo `KICH_BAN_DEMO_3PHUT.md`, diễn tập thuyết trình và kiểm thử DXF thật từ xưởng nếu có.

### 25/12
- Đã làm: Đối chiếu lại số liệu trong slide, kịch bản demo và README, sửa hai chỗ sai. (1) Mốc ESICUP ghi thấp hơn thật: so với Sparrow (trung bình 100 lần × 20 phút, quy đổi khe 1 mm) còn cách từ `0,40 đ%` (`mao`) đến `4,03 đ%` (`shirts`), không phải `0,06–3,97 đ%`. (2) `245,5 m` / `15,29 tr` là tổng bốn chế độ của cùng 12 PO: tính riêng thì vải 1 chiều `-7,14 tr` (0,28% chi phí, 11/12 PO rẻ hơn), ba chế độ còn lại nằm trong sai số đo. `26/26` test của `test_wave5_prod`, `test_ppj_bench` đạt
- Vướng: `benchmarks/ppj_v1/danh_muc.py` ở nhánh này vẫn giữ mốc ESICUP cũ (đã sửa ở nhánh `claude/doi-loi`); chạy lại báo cáo benchmark ở đây sẽ ra lại số cũ
- Ngày mai: Quay video demo theo kịch bản đã sửa; chờ số đo hai lõi giác ở nhánh `claude/doi-loi` để quyết định có đổi lõi mặc định không
