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
| 8 | `timer.py` dừng ở khoảng 105 giây | | 12/12 | ✅ | Đã sửa lố giờ trong `_bl_scan` (12/12) và giữa vòng GLS (13/12): chậm nhất 96,3 s trên 1000 đề Kaggle |
| 9 | Solver v0/v1 Bottom-Left Fill | | 13/12 | ✅ | v0 BLF; v1 thêm ghép cặp 180° + GLS co dải |
| 10 | `benchmark.py` chạy trên các file train | | 13/12 | ✅ | Kaggle 1000 file tự đẩy qua GitHub Actions khi sửa `scripts/kaggle/queue.txt` |
| 11 | Tối ưu: mảnh lớn trước, mảnh nhỏ nhét vào hốc | | 25/12 | ✅ | Portfolio BLF, MBR ≤ 8°, ghép C++ + Python 8 luồng: `thang-mihu-8luong` đạt **18,953** bộ/đề (`81,82%`); nhánh `thang-spoon-v2-8luong` (+ SPOON v2 + hot-loop + `abut_offset`) đạt **19,087** bộ/đề (**`82,40%`**, `86,18%` cận khe, `0` lỗi, `bad8=0`, max `112,11 s`); đã gộp `cai-tien-main` vào `main` (khối dựng bằng lõi `so-do`, ép tấm): **19,320** bộ/đề so với 19,026 của `main` cũ trên cùng máy GitHub 4 luồng |
| 12 | Thành phần AI (chọn thứ tự / góc / n̂) | | 18/12 | 🟡 | Đã có: LightGBM dự đoán số bộ (`--ml-oof`), LightGBM prior xoay & cấu hình trong C++ (`src/ml_trees.inc`), `gls_p`, `q_blf` (dưới ngưỡng nên chưa bật mặc định) |
| 13 | Test dữ liệu giống đề ẩn (hình tròn, 256 đỉnh) | | 18/12 | ✅ | 14 bộ trong `tests/stress/`: 0 lỗi, chậm nhất 95,3 s (13/12, chạy trên cloud) |
| 14 | Viết Hồ sơ Vòng loại | | 20/12 | 🟡 | Đã cập nhật số liệu đa luồng và ghép C++ + Python (`ho-so-vong-loai-nhap.md`, 16/12); chờ điền thông tin cá nhân & hình SVG |
| 15 | Public repo + cập nhật `AI_USAGE.md` | | 25/12 | 🟡 | Đã cập nhật `AI_USAGE.md` đến benchmark 1.000 đề `thang-spoon-v2-8luong` và web demo: tab Thuật toán, tab Hướng dẫn, phiên bản mihu (19/12); đã khai báo phần `cai-tien-main` (25/12) |
| 16 | Chuẩn bị slide, kịch bản video, pitch | | 25/12 | 🟡 | Có tab "Thuật toán" trên web demo để trình chiếu (10 trang, 8 hoạt cảnh); chưa có slide, video |
| 17 | Web demo cho người dùng thử (`web/`) | | 19/12 | ✅ | `uv run python web/server.py`: 4 phiên bản (thêm SPOON v2 của mihu, 4 luồng), đề mẫu + tải đề, hình PNG/SVG + JSON, bảng phân tích, khe tùy chỉnh, tab Thuật toán có hoạt cảnh, tab Hướng dẫn; chia sẻ ra ngoài bằng `sh web/chia_se.sh`; nhánh `web-thuat-toan` |

## Quyết định của team

| Ngày | Quyết định | Lý do | Người chốt |
|---|---|---|---|
| 09/12/2026 | Thuật toán xếp chính: hướng 1 (BLF + ghép cặp 180° + GLS kiểu sparrow) | Nhanh có nghiệm hợp lệ, GLS cải thiện dần trong 105 s | Huy |
| | Biên an toàn khe (vd. 1,0005 mm) | | |
| | Phần AI dùng cho việc gì | | |
| 09/12/2026 | Lõi solver viết bằng Python + Numba (không dùng Rust/C++) | S2: Numba chậm hơn Rust ~1,4 lần (1 luồng), ~1,2 lần (10 luồng), dưới ngưỡng 5 lần; cả đội đã biết Python | |
| 11/12/2026 | Phương án mới: góc MBR chỉ cho mảnh lệch trục nhỏ, thứ tự "rect", ghép cặp khác loại (qua nước thử lại M6), GLS chống lặp | Ý tưởng của Huy; đo trên val100 rồi Kaggle | Huy |
| 11/12/2026 | Quy trình đo: val100 để lọc, Kaggle 1000 file để quyết định; mọi báo cáo hiệu quả phải có hình số liệu và hình bố cục | Tránh kết luận từ mẫu nhỏ | Huy |
| 11/12/2026 | Mô hình chọn nước thử lại học trên nhãn `placed_frac` (hồi quy) thay vì `success` | Chỉ 0,71 % lượt thử thành công, quá ít để học phân loại | Huy |
| 12/12/2026 | Chỉ dùng góc MBR khi mảnh lệch trục ≤ 8° (`--goc-mbr duoi8`) | Thực tiễn xưởng may: mảnh không được lệch nhiều so với canh sợi vải | Huy |
| 12/12/2026 | Mọi lần đo chạy trên cloud (Kaggle qua `queue.txt` + GitHub Actions, stress qua tác vụ cloud) | Không chiếm máy cá nhân hàng giờ | Huy |
| 13/12/2026 | Thử phương án AI A (GLS 45 s, co nhiều bản sửa theo `gls_p`) và bước 3 (AI chọn lúc chuyển BLF → GLS theo từng đề) | Dữ liệu GLS thu từ kernel `iu-mbr8-sua-thamdo` | Huy |
| 14/12/2026 | Chuyển hướng chính sang **tăng tốc lõi tính toán & song song hóa**: đo đa luồng Python (`--luong`) và ghép với lõi C++ (`solver_cpp/bin/nest`) từ nhánh `mihu` | Đo ghép cặp `iu-cap-b3` cho thấy máy nhanh 2,1× lời +0,165 bộ/đề, gấp ~12× bước 3 (+0,013) | Huy |
| 15–16/12/2026 | Chốt kiến trúc mặc định `--cpp ghep` (`3 C++ + 1 Py` trên 4 CPU), giữ `--goc-mbr duoi8` và `SAFE_GAP = 1,0005 mm` | `iu-ghep4` đạt **18,743** bộ/đề (+0,511 so với `iu-a-hg25`), 0 lỗi verifier, chậm nhất 96,43 s; cộng thêm nhánh `ghep-dong-bo` (`--py-min-ub 16`, `--floor-file`) | Huy |
| 18/12/2026 | Chốt bản **`thang-spoon-v2-8luong` + `web/` demo** làm nhánh chính **`main`** của dự án | A/B 24 đề × 25 s thắng `+5` bộ (`+0,82 pp`, `4/12/0` trên đề dải cong); 80 đề đầu benchmark 1.000 đề × 115 s thắng tuyệt đối `8/72/0` (`+8` bộ, `+0,45 pp`) trước `pc_8t_duoi8` (`18,953`) và `13/67/0` trước `mihu SPOON 4t`, `0` lỗi, `bad8 = 0`, `max_t = 111,97 s` | Huy |
| 25/12/2026 | Gộp `cai-tien-main` vào `main`: khối dựng bằng lõi `so-do`, ép tấm n+1 bộ, bật mặc định | 1.000 đề ghép cặp trên cùng máy GitHub (4 luồng, 110 s): 19.320 so với 19.026 bộ (`+294`, `301/692/7`), 0 lỗi, mảnh lệch tối đa 7,99° | Huy |

## Kết quả benchmark

| Ngày | Phiên bản | Số file | n trung bình | Tỉ lệ dùng vải | Thời gian P90 | Lỗi verifier |
|---|---|---|---|---|---|---|
| 09/12/2026 | v0 BLF (40 s/file) | 20 | 17,85 (cận trên 22,95) | 74,5% | — | 0 |
| 09/12/2026 | v1 BLF + cặp 180° + GLS (40 s/file) | 20 | 18,50 | 76,8% | — | 0 |
| 09/12/2026 | v1 (105 s/file, dừng giữa chừng) | 156 | 17,85 (cận trên 21,85) | 78,1% | 95,9 s | 0 |
| 11/12/2026 | `mbr-nogls` (bản nộp 11/12), Kaggle | 1000 | 18,16 (82,0 % cận trên) | — | — | — |
| 12/12/2026 | `m6-8do-sua25`: MBR ≤ 8° + M6 + GLS bản sửa 25 s, Kaggle | 1000 | **18,250** (82,4 %) | 78,65% | 95,8 s | 0 |
| 13/12/2026 | `iu-a-hg25` (+ sửa lố giờ GLS), Kaggle | 1000 | 18,232 (82,3 %) | 78,55% | 95,8 s | 0 |
| 13/12/2026 | `iu-a-45-ai` (phương án A: GLS 45 s, co theo `gls_p`), Kaggle | 1000 | 18,236 (82,3 %) | 78,62% | 95,8 s | 0 |
| 13/12/2026 | `iu-a-45-nhieu` (GLS 45 s, co đều), Kaggle | 1000 | 18,203 (82,2 %) | 78,48% | 95,7 s | 0 |
| 13/12/2026 | `iu-a-25-ai` (GLS 25 s, co theo `gls_p`), Kaggle | 1000 | 18,220 (82,3 %) | 78,52% | 95,8 s | 0 |
| 14/12/2026 | `iu-cap-b3` A (mốc `a-hg25`, ghép cặp) / B (`--gls-chuyen ai`), Kaggle | 1000 | 18,314 / 18,327 | — | 96,2 s / 96,1 s | 0 |
| 15/12/2026 | `iu-luong3` A (`1 Py`) vs B (`3 Py`, `--luong 3`, ghép cặp 4 CPU), Kaggle | 1000 | 18,280 → 18,345 (+0,065) | — | max 96,06 s | 0 |
| 15/12/2026 | `iu-ghep2` A (`2 Py`) vs B (`1 C++ + 1 Py`, 2 nhân/cấu hình), Kaggle | 1000 | 18,320 → 18,533 (+0,213) | 78,93% → 80,00% | max 96,61 s | 0 |
| 16/12/2026 | **`iu-ghep4`** (`--jobs=1 --cpp ghep --luong 4`: `3 C++ + 1 Py`, `--goc-mbr duoi8`), Kaggle | 1000 | **18,743** (83,27 % cận trên) | **80,90%** | P99 95,79 s (max 96,43 s) | 0 |
| 12–13/12 | Tham chiếu `mihu v3` / `v4` (`4 luồng C++`, không giới hạn 8°, `kGap = 1,0001`), Kaggle | 1000 | 18,756 / 18,781 | 80,96% / 81,06% | max 96,6 s | 0 |
| 17/12/2026 | **`pc_8t_duoi8`** (`thang-mihu-8luong`, `8 luồng`, `115 s`, `--goc-mbr duoi8 --ml-oof`), PC | 1000 | **18,953** (85,58 % cận khe / 84,21 % cận DT) | **81,82%** | P90 111,94 s | 0 (`bad8 = 0`) |
| 18/12/2026 | Tham chiếu `mihu SPOON v2` (`4 luồng C++`, `100 s`, `≤ 8°`), Kaggle | 1000 | 18,893 (85,39 % cận khe / 83,94 % cận DT) | 81,53% | max 96,6 s | 0 (`bad8 = 0`) |
| 18/12/2026 | **`thang-spoon-v2-8luong`** (Kịch bản 2, A/B so cặp `8 luồng × 25 s`, `16` cong + `8` thường), PC | 24 | **18,92** (454 vs 449 cũ 25 s & 449 cũ 115 s) | **81,86%** (+0,82 pp) | ~23,6 s | 0 (`bad8 = 0`) |
| 19/12/2026 | **`pc_8t_spoon2_duoi8`** (`thang-spoon-v2-8luong`, `8 luồng`, `115 s`, `--goc-mbr duoi8 --ml-oof`), PC | 1000 | **19,087** (86,18 % cận khe / 84,80 % cận DT) | **82,40%** (+0,58 pp) | P90 111,86 s (max 112,11 s) | 0 (`bad8 = 0`) |
| 24/12/2026 | `main` cũ (`4785655`), đo lại làm mốc, GitHub Actions, `4 luồng`, `110 s` | 1000 | 19,026 (85,91 % cận khe) | 82,10% | P90 107,0 s (max 107,4 s) | 0 (lệch ≤ 7,99°) |
| 24/12/2026 | **`cai-tien-main`** (`--khoi moi --ep-tam 1`, `nest_avx2`), cùng máy với dòng trên | 1000 | **19,320** (87,24 % cận khe) | **83,43%** (+1,33 pp) | P90 107,0 s (max 107,3 s) | 0 (lệch ≤ 7,99°) |

## Nhật ký hằng ngày

### 09/12
- Đã làm: verifier.py (35 test qua), draw_svg.py, gen_stress.py sinh 14 bộ test khó; thử nghiệm S2: Rust 4,5 µs/bước, Numba 6,2 µs/bước, Python thuần 473 µs/bước (xem spikes/s2_speed/README.md); chốt dùng Numba; dựng môi trường Python 3.13 + Numba bằng uv (pyproject.toml, README.md)
- Vướng: chưa rõ 1 lỗi khe bị trừ bộ đó hay cả bài n = 0
- Ngày mai: thử web checker (việc 6) để so với verifier; hỏi BTC máy chấm cài Python bản nào (Numba cần ≤ 3.13)

### 09/12 (tối)
- Đã làm: solver v0 BLF và v1 (ghép cặp 180° + GLS co dải); benchmark.py; chạy v1 trên 156/1000 file × 105 s (78,1% vải, 0 lỗi); phương án A lặp khối (42 test qua); đẩy benchmark 1000 file v1 và A lên Kaggle (CPU, không trừ quota tuần)
- Vướng: lặp khối chưa thắng BLF trên 2 file thử (mép khối phẳng, khối không lồng vào nhau); GLS chậm, thường chỉ thêm 1 bộ; khe nội bộ 1,001 mm làm mất ca s07
- Ngày mai: so kết quả v1 với A (20 file trên máy + 1000 file Kaggle), cân nhắc GLS biên tuần hoàn; team chốt biên an toàn khe

### 10/12
- Đã làm: tập đánh giá cố định 40 file; script Kaggle; sửa s07/s09 và khởi động thiếu cache Numba; thử 3 cải tiến (giữ rút gọn thô 0,5 mm, bỏ 2 cái không lời); LightGBM dự đoán số bộ n̂ (bật mặc định); cận trên đã chứng minh để dừng sớm; portfolio cấu hình BLF

### 11/12
- Đã làm: GitHub Actions tự đẩy kernel Kaggle; góc MBR làm cấu hình portfolio; cờ `--no-gls`; quy trình đo mới và luật báo cáo có hình; chính sách thử lại M1–M5 và log từng lượt; M6 và mô hình AI chọn nước thử lại; team chốt phương án mới

### 12/12
- Đã làm: chốt MBR ≤ 8°; GLS co bản sửa tốt nhất ở 25 s cuối; gộp M6 vào nhánh 8° (`m6-8do`); sửa lố giờ trong `_bl_scan` (s08 từ 101,8 s xuống 95,3 s); chuyển mọi lần đo lên cloud
- Vướng: M6 một mình gần như không lời dưới ràng buộc 8° (+0,001 bộ/đề)

### 13/12
- Đã làm: `m6-8do-sua25` đạt 18,250 bộ/đề (tốt nhất dưới 8°, 0 đề > 100 s); kernel thu dữ liệu GLS `iu-mbr8-sua-thamdo`; phương án A (4 kernel): sửa được lố giờ (chậm nhất 96,3 s) nhưng không cấu hình nào hơn ngưỡng +0,03 (tốt nhất `45-ai` +0,004 so với mốc cùng code); bước 3 AI chọn lúc chuyển BLF → GLS (mô phỏng +0,015) đang chạy kernel `iu-b3-ai`; 2 kernel đo nhiễu máy Kaggle (`iu-sua25-lai`, `iu-a-hg25-lai`); stress 14 đề đều đạt
- Vướng: `iu-a-hg25` kém `m6-8do-sua25` −0,018 bộ/đề, chưa rõ do code hay do máy Kaggle chậm hơn ~3 %
- Ngày mai: chấm 3 kernel, chọn bản nộp theo kết quả đo nhiễu; bắt đầu Hồ sơ Vòng loại (hạn 20/12)

### 14/12
- Đã làm: đo ghép cặp `iu-cap-b3` 1000 đề: AI chọn lúc chuyển BLF → GLS chỉ hơn +0,013 ±0,015 (dưới ngưỡng +0,03), nhưng phát hiện máy nhanh 2,1× lời +0,165 ±0,033 bộ/đề. Chuyển hướng sang song song hóa nhiều tiến trình (`src/song_song.py`, `--luong`) và chia shard Kaggle (`--shard`).

### 15/12
- Đã làm:
  - `iu-luong3` (ghép cặp 4 CPU): `3 Py` đạt 18,345 so với `1 Py` 18,280 (+0,065 ±0,016, 70 hơn / 5 kém, 0 lỗi).
  - Tích hợp `solver_cpp` (`nest`: khối tuần hoàn, cặp keyhole, GLS kiểu sparrow, LightGBM trong `src/ml_trees.inc`) vào nhánh `ghep-cpp` với `--max-tilt 8` (`--goc-mbr duoi8`) và verifier `SAFE_GAP = 1,0005 mm`.
  - `iu-ghep2` (ghép cặp 2 nhân/cấu hình): `1 C++ + 1 Py` đạt **18,533** so với `2 Py` **18,320** (+0,213 ±0,031, 229 hơn / 27 kém, 0 lỗi; riêng C++ 18.426, riêng Py 18.255, ghép 18.533).

### 16/12
- Đã làm:
  - Chạy hết cấu hình `3 C++ + 1 Py` (`iu-ghep4-m0..m3`, `--jobs=1 --luong 4`): đạt **18,743** bộ/đề (80,90 % vải, WA 1718,9 m², 0 lỗi, max 96,43 s; máy đều chuẩn 0,98–1,05×). C++ đơn 18.725, Py đơn 18.231, ghép 18.743 (Py thắng C++ ở 18 đề, cả 18 đề đều có `n_ub >= 17`). Khoảng cách tới `mihu v3` (18.756) chỉ còn 13 bộ trên 1000 đề dù bị ràng buộc ≤ 8° ở 799/1000 đề và dùng 3 luồng C++ thay vì 4.
  - Đẩy `iu-tn4-m0..m3` (nhánh `ghep-tiem-nang`) thử nghiệm cấu hình nâng cao (đang chạy).
  - Mở nhánh `ghep-dong-bo`: phân bổ CPU động theo `n_ub` (`--py-min-ub 16`, dồn cả 4 nhân cho C++ với đề nhỏ `n_ub < 16`) và đồng bộ `floor.txt` hai chiều (`--floor-file`) giữa C++ và `_ChungCppPy`; cập nhật `AI_USAGE.md`, `PROGRESS.md`, `TONG_HOP_BAN_TIEM_NANG.md`, `ho-so-vong-loai-nhap.md`.

### 17/12
- Đã làm: Vá `solve.py` giữ đúng `--luong 8` cho lõi C++ trên Windows; chạy trọn bộ benchmark 1.000 đề nhánh `thang-mihu-8luong` (`115 s`, `JOBS=2`, `--goc-mbr duoi8 --ml-oof`) đạt **18.953 bộ** (`81,82%` dùng vải, `85,58%` cận khe 1 mm, `0` lỗi verifier, `bad8 = 0` trên toàn bộ 447.396 mảnh đa giác); push kết quả `results/pc_8t_duoi8.{csv,tsv}`.

### 18/12
- Đã làm:
  - Mở nhánh `thang-spoon-v2-8luong`: hợp nhất trọn gói **SPOON v2** (`add_spoon_stacks`, `slab_envelope` tương thích Zero-Copy, lịch 8 luồng `6 paired/spoon + 2 single`, 75/25 expand polish) + tối ưu vòng lặp nóng (AABB phẳng `bx0_/by0_/bx1_/by1_`, `w_adj_`/`row_w_` L1, `current_cost` `O(deg)`, `squeeze` 32 bin, `disrupt_hotspot`) + cài răng lược `T + rot180(T)` / `abut_offset` / `target_tiles(n+1)`.
  - Kiểm định `14/14` stress test (`tests/stress/s01..s14`): `0` lỗi verifier, `bad8 = 0`.
  - Benchmark A/B so cặp `24` đề (`16` cong + `8` thường, `8 luồng × 25 s`): bản mới đạt **454 bộ (`81,86%`)** so với bản cũ 25 s **449 bộ (`81,04%`)** (`+5` bộ, `+0,82 pp`, riêng 16 đề cong thắng `4/12/0` = `+0,95 pp`), vượt cả mốc bản cũ 115 s (`449`) và `mihu SPOON 4t 100 s` (`452`).
  - Web demo `web/` (việc 17): chọn 1 trong 3 phiên bản, 11 đề mẫu hoặc tải đề mới, xuất hình xếp PNG/SVG và JSON đúng định dạng đề, bảng phân tích + lịch sử chạy, khe tùy chỉnh 1–20 mm, chia sẻ Cloudflare quick tunnel (`web/chia_se.sh`).
  - Bắt đầu chạy benchmark trọn bộ 1.000 đề (`115 s`, `8 luồng`, `JOBS=2`, `--resume`) ghi vào `results/pc_8t_spoon2_duoi8.{csv,tsv}` (80 đề đầu: `8/72/0` = `+8` bộ vs `pc_8t_duoi8`, `13/67/0` vs `mihu SPOON 4t`, `0` lỗi, `bad8 = 0`).
  - Hợp nhất `thang-spoon-v2-8luong` + `web/` demo và **chốt đẩy lên nhánh chính `main`** của dự án.
  - Web demo thêm tab "Thuật toán" (nhánh `web-thuat-toan`): 10 trang trình chiếu thuật toán đã chốt, hình và 8 hoạt cảnh lấy từ lần chạy thật trên `set_000012`, `set_000450`.
- Vướng: Benchmark 1.000 đề bản `main` mới đang chạy (~14 giờ nữa hoàn tất); link tunnel đổi mỗi lần chạy.
- Ngày mai: Kiểm định 1.000 đầu ra (`bad8 = 0`, `0` lỗi), cập nhật kết quả cuối `results/pc_8t_spoon2_duoi8.{csv,tsv}` lên `main`, hoàn thiện Hồ sơ Vòng loại (hạn 20/12 23:59) và chụp hình demo.

### 19/12
- Đã làm:
  - Hoàn tất benchmark trọn bộ 1.000 đề nhánh `thang-spoon-v2-8luong` (`115 s`, `8 luồng`, `JOBS=2`, `--goc-mbr duoi8 --ml-oof`, `results/pc_8t_spoon2_duoi8.{csv,tsv}`): đạt **19.087 bộ** (trung bình **19,0870** bộ/đề, **86,18%** cận khe `22.147` / **84,80%** cận diện tích `22.508`), tỉ lệ dùng vải trung bình **82,40%** (P50 `82,70%`, P90 `85,71%`, `165` đề `≥ 85%`, `8` đề `< 75%`), tổng `WA = 1.583.897.788,60 mm²` (trung bình `1.583.897,79 mm²`), thời gian P90 `111,86 s`, P99 `111,97 s`, max `112,11 s` (`0` đề `> 115 s`).
  - Kiểm định chặt toàn bộ 1.000 file đầu ra: **`0/1.000` lỗi verifier** (`100% valid=True`), **`bad8 = 0`** trên toàn bộ `450.722` vị trí mảnh đa giác (`max_tilt = 7,9900°`).
  - So sánh đối đầu 1.000 đề:
    - vs `pc_8t_duoi8` (`18.953`, `81,82%`): **`+134` bộ (`+0,58 pp`)**, thắng/hòa/thua **`147 / 840 / 13`** (`11,3 : 1`), giảm `WA` `-52,2 triệu mm²` (nhóm `312` đề cong: `+64` bộ, `66/244/2` = `33 : 1`; nhóm `688` đề thường: `+70` bộ, `81/596/11`).
    - vs `mihu SPOON v2` `4t 100 s` (`18.893`, `81,53%`): **`+194` bộ (`+0,87 pp`)**, thắng/hòa/thua **`197 / 800 / 3`** (`65,7 : 1`, riêng `688` đề thường `135/553/0` không thua đề nào).
    - vs các mốc trước: `iu-kb3` (`18.785`, `+302`), `mihu v4` (`18.781`, `+306`), `mihu v3` (`18.756`, `+331`), `iu-ghep4` (`18.743`, `+344`).
  - Cập nhật `PROGRESS.md`, `AI_USAGE.md`, commit và push số liệu lên `origin/thang-spoon-v2-8luong` phục vụ viết Hồ sơ Vòng loại (hạn 20/12 23:59).
  - Web demo thêm phiên bản 4 "SPOON v2 của mihu": chạy `solve.py` nhánh `mihu` (`6dcc307`) qua worktree `../mihu-spoon-v2`, 4 luồng, góc ≤ 8°, đúng cấu hình mihu đo 1.000 đề (18,893 bộ/đề); chạy thử qua web hợp lệ ở khe 1 mm và 3 mm, 0 mảnh lệch > 8°.
  - Tab "Hướng dẫn" sử dụng web demo: sơ đồ màn hình đánh số, từng bước chạy, ý nghĩa bảng số liệu, so sánh phiên bản, xử lý lỗi; bảng phiên bản và tham số tự sinh từ `web/config.py`.
  - Sửa số liệu bản chốt trên web thành 19,087 bộ/đề (benchmark 1.000 đề nhánh `thang-spoon-v2-8luong`).
  - Làm lại tab "Hướng dẫn" ít chữ, nhiều hình: 5 bước kèm sơ đồ màn hình tô sáng, thẻ phiên bản, 4 ô số kết quả mẫu, mẹo có biểu tượng, hỏi đáp gập/mở.
  - Gộp `web-thuat-toan` và `thang-spoon-v2-8luong` vào `main`.
  - Tab Thuật toán: trang 9–10 cập nhật số liệu bản chốt 19,087 bộ/đề (86,18 % cận trên, +134 bộ so với 18,953), thêm hoạt cảnh tiến hóa 14 mốc; thay ảnh tiến hóa bằng bản mới của hồ sơ.
- Vướng: máy khác muốn có phiên bản 4 của web demo phải chạy `git worktree add ../mihu-spoon-v2 origin/mihu`.
- Ngày mai: chạy thử web trên máy dùng để thuyết trình, hoàn thiện Hồ sơ Vòng loại (hạn 20/12).

### 25/12
- Đã làm:
  - Gộp `cai-tien-main` (21 commit) vào `main`: khối dựng bằng lõi `so-do`, ép tấm n+1 bộ. 1.000 đề, cùng máy GitHub, 4 luồng, 110 s: **19.320 bộ** so với 19.026 của `main` cũ (`+294`, hơn/bằng/kém `301/692/7`), 0 lỗi verifier. Số 19.087 đo trên PC 8 luồng, 115 s nên không so thẳng với 19.320.
  - Sau khi gộp: 17/17 đề khó trong `tests/stress` hợp lệ; 152 test, 2 bỏ qua, 2 hỏng.
  - Phân tích: mỗi điểm phủ vải tăng thêm được khoảng 0,23 bộ/đề; nút thắt là độ phủ của lõi `so-do` (khoảng 86 %), không phải chỗ nối khối.
  - `--ca-tam 0.5` (xếp thẳng cả tấm ở nửa thời gian cuối, đang tắt): `+19` bộ trên 200 đề `huan_luyen` (`25/169/6`).
  - Web demo: cập nhật số liệu 19,320 bộ/đề ở thẻ phiên bản và trang 9–10 tab Thuật toán. Khai báo AI cho phần `cai-tien-main`.
- Vướng:
  - 2 test hỏng ở `tests/test_ghep_cpp.py` (`test_cpp_chi_duoi8_va_khe_an_toan`, `test_kich_ban_3_duoi8_pairs_and_tail_window`), có từ trước khi gộp: test đòi mảnh nghiêng sẵn nhiều phải giữ góc bội 90°, còn solver cho mọi mảnh lệch tối đa 8°. Cần chốt luật rồi sửa test hoặc solver.
  - Trang 1–8 tab Thuật toán còn mô tả cách dựng khối cũ (commit `20d6b2f`).
- Tiếp theo: xem kết quả đo 1.000 đề của `--ca-tam 0.5` rồi quyết định có bật không; public repo trước 26/12.
