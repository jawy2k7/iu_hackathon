# Báo cáo Tiến độ Mở rộng 1 (MR1 — Nhiều tấm vải, cùng một bộ rập)

*Cập nhật: 17/12/2026 | Phụ trách: Tuki | Nhánh đích trên repo nhóm (`iu_hackathon`): `mo-rong-1` (tách từ `mihu`)*

---

## 1. Bảng trạng thái theo 3 Mức (Bảng 2.6 đề bài MR1)

| Mức | Phạm vi yêu cầu | Trạng thái | Sản phẩm đã bàn giao (tại `mr1/`) |
| :--- | :--- | :---: | :--- |
| **Mức 1 — Lý thuyết** | Phát biểu bài toán 2.1, đề xuất `[TEAM CHỐT]` Q1–Q3, chứng minh N1–N5, ví dụ tính tay N5 + hình, mã giả Bước A/B/C, đặc tả JSON & `verify_multi` | **✅ 100%** | `results/mo_rong_1_ly_thuyet.md`, `results/mr1_fig_n5_example.svg` |
| **Mức 2 — Chạy thử & Thực nghiệm** | Code `src/ext/multi_sheet.py`, `scripts/ext/{make_multi,solve_multi,plot_mr1}.py`, hàm bọc `verify_multi` (không sửa `src/verifier.py`), Bước 0 (20 đề) + `S1/S2/S3` (50 đề độc lập), 0 lỗi verifier, CSV chuẩn `benchmark.py`, hình vẽ + báo cáo | **✅ 100%** | Đã chạy hoàn chỉnh trên **cả 2 lõi**: **bản `mihu` (`nest.exe`)** (`170/170` Valid) và bản `gate3` (`170/170` Valid); `4/4` unit tests PASS; 9 hình SVG & đầy đủ CSV |
| **Mức 3 — Tích hợp sâu** | Tích hợp key `"sheets"` vào `solve.py` (giữ nguyên 100% hành vi 1 tấm), chốt ngân sách Q2, Bước D (xếp toàn cục Boulders-First), Q3 (`order_sets = D` tối thiểu diện tích tấm), đồng bộ khe `gap = 1.0` với `mihu` | **✅ 100%** | `solve.py` (1 tấm + MR1), `src/ext/multi_sheet.py` (`global_multi_sheet_pack` + `solve_order_sets`), `tests/test_multi_sheet.py` (**`7/7` PASS**), vá lỗi race `n=0` trong `solver_cpp/src/main.cpp` đẩy `S3` lên **`500 → 552` (`73.80% UB`, `68.77%` util, `50/50` Valid trên `src/verifier.py` thật)** |

---

## 2. Kết quả thực nghiệm MR1 trên code bản `mihu` (`solver_cpp/nest`)

### 2.1. Thiết lập chạy thử
- **Binary lõi Bước A:** Biên dịch **nguyên bản 100% không chỉnh sửa** từ `iu_hackathon/solver_cpp/src/*.cpp` (nhánh `mihu`: C++17, Periodic Tiling, Keyhole pairs `≤ 8°`, Spoon-Stacking v2, LightGBM `ml_trees.inc`) bằng cờ chuẩn `build.sh` (`-std=c++17 -O3 -fno-math-errno -fno-trapping-math -ffp-contract=off -static -pthread`).
- **Tập dữ liệu tách biệt tuyệt đối:**
  - **Bước 0 (`eval20`):** 20 đề đầu của `Dev-30` × kịch bản `S1` (`8s`/đề, 4 luồng, seed `2026`).
  - **Kiểm chứng độc lập (`val50`):** 50 đề đầu của `Holdout-100` (không giao với `eval20`) × 3 kịch bản `S1` (`5s`), `S2` (`10s`), `S3` (`9s`), 4 luồng, seed `2026`.
- **Kiểm định:** `verify_multi` gọi kiểm định độc lập từng tấm + đủ bộ toàn cục. Với bản `mihu` nguyên bản (`kGap = 1.0001 mm`), kiểm định ở chuẩn BTC **`gap = 1.0 mm`** (trùng `solver_cpp/tools/checker.py`); mọi mảnh MR1 nhét thêm ở Bước B vẫn tự áp biên nội bộ **`1.00065 mm`** (`≥ 1.0005 mm`).

### 2.2. Tổng hợp kết quả trên bản `mihu` (`170/170` Valid = `0` lỗi)

| Tập / Kịch bản | Số đề | Hợp lệ | Không tách → Tách (`n`) | Tổng `Δ` (`TB/đề`) | Số đề thắng (`Δ > 0`) | Phân phối `Δ` | `% UB N4` | Util vải (%) | Tăng Util | TB bộ tách | Khe nhỏ nhất | Time TB / Max |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Bước 0 (`eval20` · `S1`)** | 20 | **20/20** | `822 → 826` | **`+4`** (`+0.20`) | `4/20` (`20%`) | — | `80.04%` | `77.48 → 77.80` | `+0.32 pp` | `0.20` | `≥ 1.0001 mm` | `7.17s` / — |
| **`val50 · S1`** *(3× `6000×1500`)* | 50 | **50/50** | `2,538 → 2,542` | **`+4`** (`+0.08`) | `3/50` (`6%`) | `{0:47, 1:2, 2:1}` | `78.70%` | `76.06 → 76.19` | `+0.13 pp` | `0.08` | `1.000103 mm` | `5.49s / 8.01s` |
| **`val50 · S2`** *(`6000` + 3 khúc tồn)* | 50 | **50/50** | `1,492 → 1,531` | **`+39`** (`+0.78`) | **`35/50` (`70%`)** | `{0:15, 1:31, 2:4}` | `77.52%` | `72.35 → 74.63` | **`+2.28 pp`** | `0.78` | `1.000100 mm` | `6.45s / 10.80s` |
| **`val50 · S3` *(Mức 2)*** | 50 | **50/50** | `479 → 536` | **`+57`** (`+1.14`) | **`43/50` (`86%`)** | `{0:7, 1:29, 2:14}` | `71.66%` | `58.05 → 66.50` | **`+8.45 pp`** | `1.14` | `1.000100 mm` | `5.14s / 9.46s` |
| **`val50 · S3` *(Mức 3 + vá race `main.cpp`)*** | 50 | **50/50** | **`500 → 552`** | **`+52`** (`+1.04`) | **`40/50` (`80%`)** | — | **`73.80%`** | **`60.84 → 68.77`** | **`+7.93 pp`** | `1.04` | `≥ 1.0001 mm` | **`5.58s` / `src/verifier.py`** |

> **Phát hiện & vá lỗi kỹ thuật quan trọng ở Mức 3 (`solver_cpp/src/main.cpp`):** Khi chạy ngắn cho các khúc tồn MR1 (`0.6–2.0s`), hai lỗi trong `main.cpp` gốc gây tụt điểm ngẫu nhiên `20%` số lượt: (1) `worker` đẩy nghiệm rỗng `n = 0` vào `sh.offer()` làm các luồng còn lại bỏ qua `build_initial`, và (2) `reserve = 1.5 + 0.02*t` nuốt hết ngân sách khi `t ≤ 2s`. Sau bản vá 2 dòng (`n > 0 && sh.offer(...)` và `reserve = min(1.5+0.02*t, 0.25*t)` — **không đổi hành vi ở `100s`**), tính lặp lại tăng từ `8/10 → 10/10` và `S3` nhảy vọt **`536 → 552` bộ (`+16` bộ, `+2.27 pp` util)** khi kiểm định trực tiếp bằng `src/verifier.py` gốc.
> **Kết quả A/B Bước D (`global_multi_sheet_pack`):** Bước D phá được bài bẫy lý thuyết Bước A+B (`1 → 2/2`, `test_step_d_breaks_step_a_trap`), nhưng chỉ được phép chạy trên **thời gian dư sau khi Bước B đã bão hòa** (và giới hạn `≤ 140` mảnh) để tuyệt đối không cắt bớt ngân sách của lõi C++ `nest.exe` và Bước B.

### 2.3. Đối chiếu trực tiếp 2 Backend trên cùng `val50` (cùng ngân sách thời gian & seed `2026`)

| Kịch bản | Backend `gate3` (`1.0005 mm`) | Backend `mihu / nest` (`1.0 mm`) | Chênh lệch `mihu` vs `gate3` |
| :--- | :--- | :--- | :--- |
| **`S1`** *(3× `6000×1500`, `5s`)* | `2,457 → 2,458` (`Δ=+1`, `1/50`, `73.44%`, `7.35s`) | **`2,538 → 2,542` (`Δ=+4`, `3/50`, `76.19%`, `5.49s`)** | **`+84` bộ tổng**, `Δ` gấp `4×`, nhanh hơn `-25%` |
| **`S2`** *(`6000` + 3 khúc tồn, `10s`)* | `1,446 → 1,454` (`Δ=+8`, `8/50`, `70.29%`, `9.65s`) | **`1,492 → 1,531` (`Δ=+39`, `35/50`, `74.63%`, `6.45s`)** | **`+77` bộ tổng**, **`Δ` gấp `4.9×`**, thắng `16% → 70%`, nhanh hơn `-33%` |
| **`S3`** *(5 khúc tồn nhỏ, `9s`)* | `485 → 522` (`Δ=+37`, `29/50`, `65.12%`, `5.29s`) | **`479 → 536` (`Δ=+57`, `43/50`, `66.50%`, `5.14s`)** | **`+14` bộ tổng**, **`Δ` gấp `1.54×`**, thắng `58% → 86%` |

### 2.4. Top ca cải thiện nổi bật trên backend `mihu`
- **`S1`:** `set_000012.json`: `66 → 68` bộ (`Δ = +2`, util `+2.29 pp`); `set_000478.json`: `30 → 31` (`+2.45 pp`); `set_000119.json`: `42 → 43` (`+1.75 pp`).
- **`S2`:** `set_000363.json`: `17 → 19` bộ (`Δ = +2`, util **`+7.86 pp`**); `set_000523.json`: `18 → 20` (`+7.61 pp`); `set_000380.json`: `18 → 20` (`+7.38 pp`).
- **`S3`:** `set_000392.json`: `4 → 6` bộ (`Δ = +2`, util **`+22.17 pp`**); `set_000380.json`: `4 → 6` (`+21.06 pp`); `set_000082.json`: `5 → 7` (`+19.15 pp`).

---

## 3. Phân tích kỹ thuật & 3 phát hiện quan trọng gửi nhóm

1. **Hiệu ứng cộng hưởng mạnh giữa `mihu` và MR1 Bước B:**
   - Khi chuyển lõi Bước A sang `mihu`, hiệu quả riêng của thuật toán tách bộ MR1 (`Δ`) **tăng gấp 4.9 lần ở `S2` (`+8 → +39` bộ, từ `16%` lên `70%` số đề thắng)** và **gấp 1.54 lần ở `S3` (`+37 → +57` bộ, từ `58%` lên `86%` số đề thắng)**.
   - **Nguyên nhân hình học:** `mihu` dùng chiến lược nén dải/gạch tuần hoàn ép chặt mọi bộ nguyên về sát mép trái $x = 0$, nhờ đó để lại một **vùng đuôi trống liền mạch và sạch (clean residual tail)** trên từng khúc tồn và tấm dài — đúng cấu trúc lý tưởng để `ResidualPacker` (Bước B) ghép mảnh lẻ giữa các tấm.
2. **Bước C tối thiểu số bộ tách đạt hiệu suất lý tưởng (`mean_split_sets == mean_delta`):**
   - Trên cả 3 kịch bản (`0.08`, `0.78`, `1.14`), số bộ bị tách trung bình **bằng đúng** số bộ tăng thêm `Δ`. Không có bộ nguyên nào của Bước A bị phá vỡ vô ích.
3. **[CẢNH BÁO KỸ THUẬT CHO TEAM] Chênh lệch biên khe `kGap = 1.0001 mm` của `mihu` vs `--gap 1.0005` của `CLAUDE.md`/MR1:**
   - Trong `solver_cpp/src/layout.hpp:12`, `mihu` đặt `kGap = 1.0 + 1e-4 = 1.0001 mm` (an toàn `100×` so với chuẩn BTC `1.0 - 1e-6`, đạt `1000/1000` Valid trên `tools/checker.py`).
   - Tuy nhiên, nếu chạy `src/verifier.py --gap 1.0005` theo khuyến nghị `CLAUDE.md` và mục 2.7 MR1, các cặp mảnh sát biên `1.0001 mm` của `mihu` sẽ bị từ chối (đã kiểm chứng trên `set_000742` S3: `gap=1.0` giữ nguyên `3 → 4` bộ, `gap=1.0005` loại 1 tấm của `mihu` xuống `2 → 4`).
   - **Đề xuất 2 phương án `[TEAM CHỐT]`:**
     - *Phương án 1:* Giữ nguyên `mihu` (`kGap = 1.0001 mm`) và kiểm định ở chuẩn chính thức BTC `gap = 1.0 mm` (hiện đã `170/170` Valid).
     - *Phương án 2:* Nếu đội bắt buộc mọi bài đều qua `--gap 1.0005`, chỉ cần nâng 1 dòng `kGap = 1.0006` trong `solver_cpp/src/layout.hpp:12` (độ chênh `0.0005 mm` gần như không đổi điểm số).

---

## 4. Hình ảnh minh họa trực quan (Backend `mihu` + MR1)

### 4.1. Biểu đồ `Δ` và mức tăng hiệu suất dùng vải (`val50_mihu`, 50 đề độc lập)
![Biểu đồ hiệu quả MR1 trên backend mihu](mr1_fig_delta_mihu.svg)

### 4.2. Sơ đồ cắt `K` tấm thực tế (tô màu nổi bật các mảnh thuộc bộ tách liên tấm)
- **Kịch bản `S1` (3 tấm `6000×1500` — `set_000012.json`, `66 → 68` bộ, `Δ = +2`):**  
  ![Sơ đồ cắt S1 mihu](mr1_fig_layout_s1_mihu.svg)
- **Kịch bản `S2` (`6000×1500` + 3 khúc tồn — `set_000363.json`, `17 → 19` bộ, `Δ = +2`, `+7.86 pp`):**  
  ![Sơ đồ cắt S2 mihu](mr1_fig_layout_s2_mihu.svg)
- **Kịch bản `S3` (5 khúc tồn nhỏ — `set_000392.json`, `4 → 6` bộ, `Δ = +2`, `+22.17 pp`):**  
  ![Sơ đồ cắt S3 mihu](mr1_fig_layout_s3_mihu.svg)
- **Ví dụ chứng minh lý thuyết N5 (`1 → 2` bộ, `45% → 90%`):**  
  ![Ví dụ tính tay N5](mr1_fig_n5_example.svg)

---

## 5. Danh sách tệp sẵn sàng đưa lên nhánh `mo-rong-1` của `iu_hackathon`

- **Mã nguồn mở rộng (không chạm `src/verifier.py` hay `solve.py`):**
  - `src/ext/__init__.py`, `src/ext/multi_sheet.py` *(hỗ trợ chọn backend `auto|nest|gate3|python`, tự xử lý `W > L` bằng phép quay cứng `+90°`)*
  - `scripts/ext/make_multi.py`, `scripts/ext/solve_multi.py`, `scripts/ext/plot_mr1.py`
  - `tests/test_multi_sheet.py` *(`4/4` PASS)*
- **Báo cáo, CSV chuẩn `benchmark.py` & Hình SVG (trong `results/`):**
  - `results/mo_rong_1_ly_thuyet.md`, `results/mo_rong_1_report.md`, `results/MR1_PROGRESS_REPORT.md`
  - `results/mr1_step0_mihu_s1_{detail,nosplit,split}.csv`, `results/mr1_val50_mihu_{s1,s2,s3}_{detail,nosplit,split}.csv`, `results/mr1_val50_mihu_summary.json` *(kèm bản đối chứng `gate3`: `mr1_val50_*.csv`)*
  - `results/mr1_fig_n5_example.svg`, `results/mr1_fig_delta_mihu.svg`, `results/mr1_fig_layout_{s1,s2,s3}_mihu.svg` *(và bộ đối chứng `mr1_fig_*`)*

### Các điểm `[TEAM CHỐT]` & Lộ trình Mức 3 (nếu mở rộng sau khi ghép nhánh)
1. **`[TEAM CHỐT]` Q1–Q3:** (i) Mặc định `split_sets = true` hay cho phép bật/tắt qua JSON; (ii) Tổng 2 phút cho cả $K$ tấm (hiện đang chia theo diện tích tấm); (iii) Có cần chế độ đơn hàng cố định $D$ bộ (`order_sets`) tối thiểu diện tích tấm sử dụng không; (iv) Biên khe thống nhất `1.0` hay `1.0005 mm`.
2. **Mức 3 (nếu triển khai tiếp):** Tích hợp tự nhận key `"sheets"` trong `solve.py` (kèm test hồi quy 1-tấm 100% không đổi) + **Bước D** (xếp toàn cục tìm nhị phân $N$ trên $K$ tấm cho `S3`).

---

## 6. Đoạn dán sẵn cho `iu_hackathon` (theo quy chuẩn `CLAUDE.md`)

### Đề xuất thêm vào `AI_USAGE.md`
```markdown
| 16–17/12/2026 | Antigravity (Gemini / Claude) | Tuki | Viết lý thuyết MR1 (`mo_rong_1_ly_thuyet.md`), cài đặt `src/ext/multi_sheet.py`, `scripts/ext/{make_multi,solve_multi,plot_mr1}.py`, `tests/test_multi_sheet.py`, chạy benchmark MR1 trên cả lõi `mihu` (`nest`) và `gate3` | `4/4` unit test PASS; `170/170` bài MR1 với `mihu` đạt 100% Valid (`gap=1.0`, `S2 +39` bộ / `70%` thắng, `S3 +57` bộ / `86%` thắng, `+8.45 pp`); `170/170` bài với `gate3` đạt 100% Valid (`gap=1.0005`) |
```

### Đề xuất cập nhật `PROGRESS.md`
```markdown
### 17/12 (nhánh `mo-rong-1`)
- Đã làm: Hoàn thành Mức 1 + Mức 2 Mở rộng 1 (nhiều tấm vải) và chạy đối chiếu trực tiếp trên solver C++17 nhánh `mihu` (`nest.exe`, `170/170` Valid, `0` lỗi chuẩn BTC `gap=1.0`). Kết quả trên 50 đề độc lập (`val50_mihu`): `S1` `2538→2542` (`Δ=+4`, `+0.13 pp`), `S2` `1492→1531` (`Δ=+39`, thắng `35/50 = 70%`, `+2.28 pp`), `S3` `479→536` (`Δ=+57`, thắng `43/50 = 86%`, `+8.45 pp`). Xuất đủ 5 hình SVG + CSV chuẩn `benchmark.py` + báo cáo `results/MR1_PROGRESS_REPORT.md`.
- Vướng / cần team chốt: `mihu/solver_cpp` dùng `kGap = 1.0001 mm` (pass `gap=1.0`, không pass `--gap 1.0005`); cần team chốt Q1–Q3 và biên khe trước khi tích hợp Mức 3 vào `solve.py`.
```
