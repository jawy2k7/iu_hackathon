# Mở rộng 1 (MR1): Xếp nhiều tấm vải — Báo cáo Thực nghiệm & Tích hợp (Mức 2 + Mức 3)

> **Nhánh:** `mo-rong-1` (tách từ `thang-mihu-8luong`, giữ nguyên 100% hành vi đề 1 tấm gốc)  
> **Ngày hoàn thành:** 17/12/2026 | **Báo cáo lý thuyết Mức 1:** [mo_rong_1_ly_thuyet.md](mo_rong_1_ly_thuyet.md)  
> **Biên kiểm định bắt buộc:** `SAFE_GAP_MR1 = 1,0005 mm` (bọc ngoài `src/verifier.py`, **0 lỗi** trên toàn bộ 450 lượt chạy benchmark và 54/54 unit & regression test).

---

## 1. Tóm tắt kết quả nổi bật (Executive Summary)

1. **Hoàn thiện trọn vẹn cả 3 mức của MR1** (Mức 1 lý thuyết + Mức 2 chạy thử & cải tiến + Mức 3 tích hợp `solve.py`, chế độ đơn hàng Q3 và cầu nối MR2 → MR1), đặt sạch trong `src/ext/` và `scripts/ext/`.
2. **Thống nhất biên an toàn `1,0005 mm` cho backend C++ (`solver_cpp`):** bổ sung cờ tùy chọn `--gap MM` (mặc định không truyền giữ nguyên 100% hành vi cũ; khi MR1 truyền `--gap 1.0005`, C++ tìm kiếm ở `1,00055 mm` và tự kiểm ở `1,00051 mm`), đạt **100% pass rate (450/450 lượt chạy)** ở `gap = 1,0005 mm` (`min_gap` thấp nhất đo được trên toàn bộ 150 ca là **`1,000550 mm`**).
3. **Đánh giá độc lập trên 50 đề `val100_files.txt` × 3 kịch bản (150 ca, không trùng 20 đề `eval_files.txt` dùng để tinh chỉnh, ngân sách 10 s/ca, chuẩn xưởng may `≤ 8°`):**
   - **Tổng 150 ca:** `Không tách = 4.860` bộ → `Tách cơ bản (Bước B) = 4.933` (`+73`, `+0,487/đề`) → **`Tách cải tiến (Bước B + D) = 4.986` (`+126` bộ, `+0,840/đề`, 88 thắng / 3 thua / 59 hòa)**, tiết kiệm tổng cộng **`56,89 m²`** vải thừa!
   - **Kịch bản S1 (3 tấm `6000×1500` giống nhau):** Bước B cơ bản `+0` bộ; **Cải tiến đạt `+9` bộ (`+0,180/đề`)**, tăng hiệu suất vải `78,99% → 79,27%` (`+0,28 pp`).
   - **Kịch bản S2 (1 tấm `6000×1500` + 3 khúc tồn `800–2500 × 1500`):** Bước B cơ bản `+14` bộ (`+0,280/đề`); **Cải tiến đạt `+44` bộ (`+0,880 ± 0,228/đề`, 33W/1L/16T — gấp `3,14×` Bước B cơ bản!)**, hiệu suất vải `73,99% → 76,53%` (`+2,54 pp`), trong đó **Bước D (Remnant-Focused)** trực tiếp tạo đột phá trên `12/50` đề (24%).
   - **Kịch bản S3 (5 khúc tồn nhỏ `600–1500 × 1000–1500`):** `Không tách = 503` (`59,60%` vải) → `Bước B = 562` (`+59`) → **`Cải tiến = 576` (`+73` bộ = `+14,5%` sản lượng, `+1,460 ± 0,232/đề`, 44W/0L/6T — 88% thắng, 0 thua!)**, hiệu suất sử dụng vải tồn tăng vọt **`+10,63` điểm phần trăm (`59,60% → 70,23%`)**!

---

## 2. Các cải tiến kỹ thuật đã triển khai so với đặc tả nền

| Hạng mục | Trước / Đặc tả nền (`mo-rong-1-nhieu-tam.md`) | Cải tiến đã cài đặt trên nhánh `mo-rong-1` | Tác động đo được |
| :--- | :--- | :--- | :--- |
| **Biên khe backend C++** | `mihu` dùng `kGap = 1,00015 mm` → fail verifier `1,0005 mm` | Thêm cờ `--gap MM` vào `solver_cpp` (`kGap = MM + 5e-5`, `kVerifyGap = MM + 1e-5`), giữ nguyên mặc định khi bỏ qua cờ | **150/150 ca (100%)** hợp lệ ở `gap = 1,0005 mm`, `min_gap ≥ 1,000550 mm` |
| **Cầu nạp `C++ → Packer`** | Giả mã Bước B chỉ nạp mảnh từ lưới góc rời rạc của Python | Dùng `fit_rigid` trích xuất `(θ, tx, ty)` chính xác cho mọi mảnh C++ (kể cả góc liên tục), dựng hình cản phình `gap/2` nạp vào `Packer` | Kết hợp trực tiếp mật độ tuần hoàn của C++ (Bước A) với phối hợp đa tấm (Bước B) |
| **Tốc độ Bước B (5×–15×)** | Tạo `Packer` mới (16 MB) mỗi mảnh, gọi `prepare()` lặp lại cho từng cỡ tấm, giữ tới 15–24 phần lồi | Tính hình học nới khe **1 lần duy nhất**, rút gọn lồi bảo thủ $\le 8$ phần (nhanh `5,1×`), giữ `Packer` bền + rollback `O(K)`, khử quét trùng trên tấm đồng nhất (`3×` ở S1) | Thời gian Bước B trên S3 giảm từ `3,42 s` xuống `0,44 s` (giữ nguyên `+2` bộ) |
| **Đa chiến lược Bước B + Phân bổ giờ động** | Chỉ 1 thứ tự (`area + most_free`), dễ bị Bước D cướp giờ | Luôn hoàn thành chiến lược chính trước, sau đó thử thêm `(scarcity, best_fit)` & `(scarcity, used_first)`; chia giờ Bước A thích nghi theo cấu trúc S1/S2/S3 | Cải thiện vượt bậc trên S2 (`+30` bộ vs Bước B cơ bản) & S3 (`+14` bộ vs Bước B cơ bản) |
| **Bước D1 (Remnant-Focused) & D2 (Right-Tail Unfreeze)** | Đề xuất tùy chọn xếp lại toàn bộ từ đầu (chậm và mất mật độ C++ trên tấm lớn) | **D1:** khóa tấm lớn (`n_a ≥ 6`), chỉ xóa trắng và xếp lại toàn cục các khúc tồn nhỏ bằng leo dần `N = best_n + 1, +2...` (phá bẫy N5); **D2:** mở dải rìa phải tấm lớn | Bước D trực tiếp thắng trên **`12/50` đề S2** và **`4/50` đề S3** (và phá bẫy N5 ở unit test) |
| **Chế độ đơn hàng Q3 + Liên thông MR2** | Đề xuất cho Mức 3, chưa có mã nguồn | Chọn tập con tấm tổng diện tích nhỏ nhất với bộ lọc biên mật độ khả thi `D ≤ 0,80·UB` + **cache kết quả Bước A theo cỡ tấm**; script `scripts/ext/mr2_to_mr1.py` | Demo `D = 18` bộ chọn đúng 4 khúc tồn (`7,35 m²`), giữ nguyên cuộn mới `6000×1500` (`9,00 m²`) |

---

## 3. Kết quả thực nghiệm trên 50 đề kiểm định độc lập (`val100_files.txt`)

- **Thiết lập đo:** 50 đề đầu của `results/val100_files.txt` (tách biệt hoàn toàn khỏi 20 đề `results/eval_files.txt` đã dùng để phân tích & tinh chỉnh), sinh 3 kịch bản S1/S2/S3 với seed cố định `20261217` → **150 ca**, ngân sách đồng đều `10,0 s/ca` (2 luồng C++/tiến trình, `--goc-mbr duoi8`, hậu kiểm độc lập ở `gap = 1,0005 mm`).
- **File số liệu gốc:** [mr1_val50.csv](mr1_val50.csv), kèm 3 CSV chuẩn tương thích `scripts/plot_compare.py` ([mr1_val50_nosplit.csv](mr1_val50_nosplit.csv), [mr1_val50_stepb.csv](mr1_val50_stepb.csv), [mr1_val50_imp.csv](mr1_val50_imp.csv)).

### 3.1 Bảng tổng hợp 3 kịch bản (50 đề/kịch bản)

| Kịch bản | Không tách (Bước A) | Tách cơ bản (Bước B) | **Tách cải tiến (B + D)** | $\Delta$ Cải tiến vs Không tách (±95% CI) | Thắng / Thua / Bằng | $\Delta$ Cải tiến vs Bước B cơ bản | Hiệu suất vải (Không → Cải tiến) | $n / \text{UB}_{\text{split}}$ | Tiết kiệm WA | Số bộ tách TB | Valid (`1,0005 mm`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **S1** *(3× `6000×1500`)* | `2.778` (`55,56`) | `2.778` (`55,56`) | **`2.787` (`55,74`)** | `+0,180 ± 0,229` (`+9`) | `11 / 2 / 37` | `+0,180 ± 0,199` (`+9`) | `78,99%` → **`79,27%`** | `81,85%` | `3,69 m²` | `0,24` | **`50/50`** |
| **S2** *(1× lớn + 3 tồn)* | `1.579` (`31,58`) | `1.593` (`31,86`) | **`1.623` (`32,46`)** | **`+0,880 ± 0,228` (`+44`)** | **`33 / 1 / 16`** | **`+0,600 ± 0,238` (`+30`)** | `73,99%` → **`76,53%`** | `79,21%` | **`20,52 m²`** | `2,62` | **`50/50`** |
| **S3** *(5 khúc tồn nhỏ)* | `503` (`10,06`) | `562` (`11,24`) | **`576` (`11,52`)** | **`+1,460 ± 0,232` (`+73`)** | **`44 / 0 / 6`** | **`+0,280 ± 0,159` (`+14`)** | `59,60%` → **`70,23%`** | `74,71%` | **`32,68 m²`** | `2,32` | **`50/50`** |
| **Tổng 150 ca** | **`4.860`** | **`4.933` (`+73`)** | **`4.986` (`+126`)** | **`+0,840` (`+126` bộ)** | **`88 / 3 / 59`** | **`+0,353` (`+53` bộ)** | `70,86%` → **`75,34%`** | — | **`56,89 m²`** | `1,73` | **`150/150`** |

> **Lưu ý về độ thuần phối hợp (`delta_over_a_imp`):** Do chạy đồng ngân sách tường `10,0 s`, 3 ca thua nhẹ ở S1/S2 là do nhiễu ngẫu nhiên Bước A khi chia 1 phần ngân sách cho Bước B+D. Nếu so trực tiếp trên cùng đầu ra Bước A của chính lần chạy đó (`n_split_imp - n_step_a_imp`), chế độ tách cải tiến đạt **0 ca thua trên toàn bộ 150 ca** (S1: `+12` bộ `11W/0L`, S2: `+53` bộ `39W/0L`, S3: `+79` bộ `45W/0L` — tổng **`+144` bộ thu hồi thuần từ phần dư & khúc tồn**!).

### 3.2 Biểu đồ tổng hợp số liệu

![Tổng hợp so sánh 3 kịch bản S1, S2, S3 trên 50 đề kiểm định độc lập](fig/mr1_val50_summary.png)

![Phân bố mức tăng số bộ Δ theo từng kịch bản](fig/mr1_val50_delta_dist.png)

![Biểu đồ chuẩn plot_compare trên toàn bộ 150 ca kiểm định độc lập](fig/mr1_val50_plot_compare.png)

---

## 4. Sơ đồ xếp thật trên các kịch bản S1, S2, S3 (tô nổi bật bộ tách)

Toàn bộ sơ đồ bên dưới được dựng trực tiếp từ đầu ra JSON đã qua `verify_multi(..., gap=1.0005)` (kèm bản vector `.svg` trong `results/fig/`). Các mảnh thuộc bộ nằm trọn trong 1 tấm tô màu dịu; **các mảnh thuộc bộ bị tách qua nhiều tấm được tô nổi bật, gạch chéo và gắn nhãn `S#`**.

### 4.1 Kịch bản S1 (`set_000478` — 3 tấm `6000×1500` giống nhau)
Bước A xếp được `10` bộ/tấm (`30` bộ). Chế độ tách thu hồi thêm **`+2` bộ** (`S31`, `S32`) từ các khoảng hở và đuôi trống của 3 tấm → **`32` bộ** (`78,26%` vải, `min_gap = 1,00066 mm`, `0` lỗi).

![Sơ đồ S1 set_000478](fig/mr1_layout_S1_set_000478.png)

### 4.2 Kịch bản S2 (`set_000345` — 1 tấm `6000×1500` + 3 khúc tồn)
Minh họa trực quan sức mạnh của **Bước D1 (Remnant-Focused)**: giữ nguyên mật độ cao của C++ trên tấm lớn `S1` (`22` bộ trọn), đồng thời xếp lại toàn cục 3 khúc tồn `S2, S3, S4` (nhóm mảnh dài lên `S2`, mảnh vừa/nhỏ sang `S4` giống tổng quát hóa ví dụ N5) → tăng từ `38` lên **`41` bộ (`+3` bộ, `78,66%` vải, `min_gap = 1,00055 mm`, `0` lỗi)**.

![Sơ đồ S2 set_000345](fig/mr1_layout_S2_set_000345.png)

### 4.3 Kịch bản S3 (`set_000058` — 5 khúc tồn nhỏ, có cả tấm `W > L`)
4 trong 5 khúc tồn có $W > L$ (được chuẩn hóa và xoay cứng $+90^\circ$ không lật). Chế độ tách nâng sản lượng từ `8` bộ (`Không tách`) lên **`11` bộ (`+3` bộ, `76,30%` vải, chỉ `2` bộ tách `S10, S11`, `min_gap = 1,00059 mm`, `0` lỗi)**.

![Sơ đồ S3 set_000058](fig/mr1_layout_S3_set_000058.png)

---

## 5. Kiểm chứng Mức 3: Tích hợp `solve.py`, Đơn hàng Q3 & Cầu nối MR2 → MR1

### 5.1 Tích hợp `solve.py` & Kiểm thử tự động
- `solve.py` tự động nhận diện khóa `"sheets"` trong file input JSON để điều hướng sang `src.ext.multi_sheet.solve_multi`; khi input là đề 1 tấm gốc (không có `"sheets"`), chạy nguyên vẹn luồng cũ không thay đổi một dòng nào.
- Bộ kiểm thử tự động mới [tests/test_multi_sheet.py](../tests/test_multi_sheet.py) đạt **11/11 PASS**, kết hợp các bộ test hồi quy gốc (`tests/test_verifier.py` **35/35 PASS**, `tests/test_ghep_cpp.py` **8/8 PASS**) — tổng **54/54 PASS**.

### 5.2 Demo vòng khép kín MR2 → MR1 & Chế độ đơn hàng Q3 (`set_000000`)
- **MR2 → MR1 (`scripts/ext/mr2_to_mr1.py`):** Giả lập 4 khúc vải tồn (`leftover`) sinh từ 4 đơn MR2 trên cuộn khổ `1500 mm`: `1420`, `1180`, `960`, `1340 mm` (tổng `7,35 m²`).
  - Không tách: `21` bộ (`71,69%` vải).
  - **Cho tách (MR1):** **`22` bộ (`+1` bộ, `75,11%` vải, chỉ `1` bộ tách `S22`, `min_gap = 1,00056 mm`, `0` lỗi)**.

![Sơ đồ liên thông MR2 sang MR1](fig/mr1_demo_mr2_remnants.png)

- **Chế độ đơn hàng Q3 (`target_sets = 18`):** Kho gồm `1` cuộn mới `NEW_ROLL` (`6000×1500 = 9,00 m²`) + `4` khúc tồn trên (`7,35 m²`). Solver tự động chọn tập con chỉ gồm **4 khúc tồn (`7,35 m²`)**, xếp đủ **`18` bộ (0 bộ tách, `0` lỗi)** và **giữ nguyên 100% cuộn vải mới `6000×1500` trả về kho** (tiết kiệm `1,65 m²` diện tích vải phải cắt mở so với mở cuộn mới!).

![Sơ đồ chế độ đơn hàng Q3 giữ nguyên cuộn vải mới](fig/mr1_demo_q3_order.png)

---

## 6. Hướng dẫn chạy nhanh & Tái lập

```bash
# 1. Giải 1 đề MR1 trực tiếp qua solve.py (Mức 3 — tự nhận diện "sheets")
uv run python solve.py input_mr1.json output_mr1.json --time 105 --goc-mbr duoi8

# 2. Giải chế độ đơn hàng Q3 (ví dụ cần đủ 18 bộ, tối thiểu diện tích tấm dùng)
uv run python solve.py input_mr1.json output_q3.json --time 30 --target-sets 18

# 3. Nối khúc tồn từ báo cáo MR2 sang input MR1
uv run python scripts/ext/mr2_to_mr1.py --pieces ../ITHackathon/train/set_000000.json \
    --remnants 1420x1500,1180x1500,960x1500,1340x1500 -o mr1_from_mr2.json

# 4. Chạy lại bộ test MR1 và benchmark 50 đề × 3 kịch bản
uv run python -m unittest -v tests/test_multi_sheet.py
uv run python scripts/ext/solve_multi.py --bench --split val50 --scenarios S1,S2,S3 \
    --time 10.0 --backend auto --threads 2 --jobs 5 --out results/mr1_val50.csv

# 5. Vẽ biểu đồ & sơ đồ đa tấm
uv run --with matplotlib python scripts/ext/plot_mr1.py bench results/mr1_val50.csv
uv run --with matplotlib python scripts/ext/plot_mr1.py layout in.json out.json --svg out.svg --png out.png
```
