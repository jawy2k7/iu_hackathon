# Context Kỹ Thuật, EDA 1.000 File & Lộ Trình Cải Tiến (`≤ 8°` + `SPOON v2`)

> **Cập nhật:** 16/12/2026 (nhánh `mihu`)  
> **Mục tiêu tài liệu:** Tổng hợp toàn bộ bối cảnh phiên bản `solver_cpp` hiện tại (`--max-tilt 8` + **Spoon-Stacking v2**), số liệu đo thật 1.000 file trên Kaggle, phân tích EDA dư địa còn lại, và các hướng cải tiến ưu tiên để cả đội theo dõi và phối hợp trước hạn Hồ sơ Vòng loại (`20/12`) và Chung kết 24h (`26–27/12`).

---

## 1. Tóm tắt tiến trình kết quả (1.000 file train, `100s/file`, 4 luồng)

| Phiên bản | Quy tắc góc `≤ 8°` | Tổng bộ (`Σn`) | Hiệu suất TB (`util`) | So với `v4` | Trạng thái |
|---|---|---:|---:|---:|---|
| Baseline (`12/12`, `nesting-full`) | Không (`≤ 45°`) | `18.620` | ~`80,3%` | `-161` | Đo thật 1.000 file (Kaggle) |
| `v3` (`12/12`, 24 poles, `tile-frac 0.92`) | Không (`≤ 45°`) | `18.756` | ~`80,9%` | `-25` | Đo thật 1.000 file (Kaggle) |
| `v4` (`14/12`, `pool_tries 20`, `noimp 100`) | **Vi phạm** (`799/1.000` file `> 8°`) | **`18.781`** | **`81,06%`** | mốc `0` | Đo thật 1.000 file (Kaggle) |
| **`nesting-8deg`** *(khóa `≤ 8°`, chưa spoon)* | **Đạt 100%** (`max_tilt = 8,00°`) | **`18.823`** | **`81,26%`** (`83,63%` UB) | **`+42 bộ`** (`+0,19 ± 0,06 pp`) | **Đo thật 1.000/1.000 file, 0 lỗi, `max_time = 96,6s`** |
| **`nesting-8deg` + `SPOON v2`** *(bản hiện tại)* | **Đạt 100%** (`≤ 8,00°`) | **Dự kiến `18.885–18.925+`** | **~`81,6%–81,8%`** | **Dự kiến `+100` đến `+145` bộ** | **Đang chạy 5 kernel `nesting-spoon-0..4` trên riêng 312 file dải cong** (xong ~22h15 16/12) |

### Tách kết quả thật `nesting-8deg` (1.000 file) theo 2 nhóm hình học

| Nhóm file | `v4` (`≤ 45°`) | `nesting-8deg` (`≤ 8°`, chưa spoon) | Chênh lệch (`Δn` / `Δutil`) | Nhận xét chính |
|---|---:|---:|---:|---|
| **688 file KHÔNG có dải cong** | `12.839` (`81,44%`) | **`12.879` (`81,71%`, `84,19%` UB)** | **`+40 bộ`** (`64` thắng / `24` thua; `+0,27 ± 0,08 pp`) | Đã chốt chắc — `SPOON v2` không đổi hành vi trên nhóm này (`0` hồi quy). |
| **312 file CÓ dải cong (`conv < 0,60`)** | `5.942` (`80,23%`) | `5.944` (`80,26%`, `82,44%` UB) | `+2 bộ` (`18` thắng / `16` thua; `+0,03 pp`) | **Mỏ vàng đang khai thác:** vẫn tụt `-1,45 pp` so với nhóm không cong — `nesting-spoon-0..4` đang chạy đúng 312 file này. |

---

## 2. Context kỹ thuật của bản hiện tại (`≤ 8°` + `SPOON v2`)

### 2.1. Các nâng cấp nền đã có trong `nesting-8deg` (`+42 bộ` vs `v4` dù khóa `≤ 8°`)
1. **Khóa góc nghiêm ngặt `≤ 8°` (`shape.hpp/cpp`, `checker.py`, `bench.py`):**
   - `normal_angle()` giới hạn góc khung chuẩn trong `[-max_tilt_deg, +max_tilt_deg]` quanh `0°/90°/180°/270°` (mặc định `--max-tilt 8`, chỉ fallback góc chéo nếu mảnh dài vượt `1500 mm` không thể vừa trục như `s06_diagonal_only`).
   - `prep_outline(..., keep_orientation=true)` giữ `comp.theta0 ∈ {0, π/2}` và kiểm tra an toàn `axis_deviation <= max_rad` cho từng mảnh con.
   - Cận trên có kerf 1 mm (`kerf_area`, Brunn–Minkowski / Steiner) để dừng sớm chính xác.
2. **Ghép cặp nâng cấp (`pairs.cpp`):**
   - **Micro-tilt `±8°`:** thử 10 cặp góc lệch `(δ_a, δ_b) ∈ [-8°, +8°]` (góc tương đối tới `±16°`) để khép khe hình nêm của thân quần mà mỗi mảnh vẫn `≤ 8°`.
   - **Lồng hốc lõm (`cavity_contact`):** lưới `7×7` trong hộp bao mảnh lõm (`fill < 0,88`), quét cả mảnh ngoài top-8 diện tích; thêm tiêu chí nuốt hốc (`swallow ≥ 55%`).
3. **Tăng tốc vòng lặp nóng GLS (`layout.hpp/cpp`):**
   - Mảng AABB phẳng `float bx0_/by0_/bx1_/by1_` cho layout `≤ 256` mảnh (bỏ overhead `Grid` + `stamp_`).
   - Trọng số GLS thưa `w_adj_` + mảng phẳng L1 `row_w_` thay `std::unordered_map` trong `Layout::eval()` → tăng **`+9,2%` đến `+10,5%` moves/s**.
4. **Cài răng lược khối & Stage B nhắm `n + 1` (`tiling.cpp`, `search.cpp`, `main.cpp`):**
   - Sinh siêu khối cài răng lược `T + rot180(T)` và trượt cài sát (`abut_offset < 0,001 mm`) ở cả đuôi khối tuần hoàn lẫn các khối thẳng tiếp theo.
   - `target_tiles(best, n_cur + 1)` ưu tiên co đúng các cỡ khối cần thiết để mở khóa bộ thứ `n_cur + 1`; `--tile-frac` mặc định `0.97` (giữ dự phòng pha toàn cục `min(2.5s, 25%)`).
   - Cải tiến `squeeze()` (32 bin chọn lát cắt thưa), `focused_samples` hai thang (`0.25` & `0.04 * size`), `swap_large()` an toàn góc, lọc trùng `persist()`, và `disrupt_hotspot()`.

### 2.2. Nâng cấp cốt lõi mới nhất: **Spoon-Stacking v1 + v2** (`pairs.hpp/cpp`, `main.cpp`, `ml/harness.cpp`)

**Phát hiện từ EDA & vẽ trực quan layout `v4`:**
- **312/1.000 file** (381 loại mảnh) chứa dải cạp cong chữ C (`conv = 0,417`, `box ≈ 55–64 × 298–341 mm`, `box_fill = 31,6%`, lặp `1–4` mảnh/bộ; một số file có tới `6–10` dải/bộ thuộc 2–4 loại khác nhau).
- **24,4% (93/381)** số loại dải cong nằm **ngoài top-8 diện tích** nên `make_pairs()` cũ không bao giờ ghép chúng.
- Ghép `--group 2` chỉ đẩy `box_fill` từ `31,6% → 46,5%` và tạo đa giác `keyhole` nặng đỉnh (`2 × 60 = 120` đỉnh). Trong khi đó, xếp tịnh tiến song song kiểu **"thìa"** (`step ≈ 20 mm`, **giữ nguyên góc `0° / ≤ 8°`**) đẩy `box_fill` lên `60,7%` (`k=4`), `67,7%` (`k=6`), `71,7%` (`k=8`), `76,3%` (`k=12`) — mật độ biên mỗi mảnh thêm đạt **`87,6%`**!

```mermaid
flowchart LR
    A["Quét toàn bộ mảnh đa giác<br/>(không giới hạn top-8)"] --> B["Kiểm tra bước xếp tịnh tiến<br/>step ≤ 0.78·dim, marg ≥ 75%, Δf4 ≥ +12pp"]
    B --> C1["Xếp thìa cùng loại<br/>k ∈ {2, 3, 4, 6, 8, 12}"]
    B --> C2["Gom họ liên loại cùng độ cong<br/>(0° / 180°, xếp từ ngắn → dài)"]
    C1 & C2 --> D["Dựng bao ngoài slab_envelope<br/>+ simplify_outer (số đỉnh HẰNG SỐ)"]
    D --> E["Stage A tự động cấp 75% luồng<br/>(full stack ≤16 + medium stack ≤6)"]
    E --> F["Expand mảnh rời (25% cuối Stage A)<br/>+ Stage B tuần hoàn & cài đuôi"]
```

**Điểm kỹ thuật quan trọng (tránh bẫy của `--group 4` trước đây):**
- **`slab_envelope()` + `simplify_outer()`:** Tính bao ngoài chính xác theo từng lát cắt dọc (vuông góc chiều xếp `u`), đệm `+1e-4 mm` và kiểm chứng 100% mọi đỉnh mảnh con nằm bên trong + kiểm tra khe từng cặp `≥ kGap + 1e-5`. Số đỉnh đầu ra **không tăng theo `k`** (~25–35 đỉnh thay vì `12 × 60 = 720` đỉnh của `keyhole`), đồng thời **giữ nguyên cung lồi/lõm hai đầu** để các khối vẫn tự đan vào nhau.
- **SPOON v2 (đa dạng kích thước stack & chia luồng thích ứng):** Khi `Pairing::has_spoon == true` (chỉ kích hoạt trên 312 file dải cong), Stage A tự động cấp **`75%` luồng** cho nhóm ghép khối (3/4 luồng thay vì 2/4, vẫn giữ 1 luồng đơn làm lưới an toàn), trong đó `variant 0, 1` dùng stack lớn (`≤ 16` mảnh) còn `variant >= 2` khám phá stack cỡ vừa linh hoạt (`≤ 6` mảnh).
- **Cờ điều khiển:** `--no-spoon` (trong `nest`) và `spoon=0` (trong `harness`) để đo A/B đối chứng sạch.

### 2.3. Bảng kiểm chứng A/B đã đo cho SPOON v1 + v2 (`--max-tilt 8`, 4 luồng)

| Bộ test | Thời gian | Đối chứng | Bản SPOON | Chênh lệch | Kiểm định (`checker` + `src.verifier`) |
|---|---:|---|---|---:|---|
| **14 Stress tests** (`tests/stress/s01..s14`) | 4s | — | Đạt đủ (`s06=5`, `s13=10011`) | — | **14/14 PASS** (`0` lỗi) |
| **4 file lõm sâu nhất** (`339, 450, 848, 902`) | 30s | `NO_SPOON`: `78 bộ` (`75,47%` / `77,46%` dens) | **SPOON v1**: **`81 bộ`** (`78,23%` / `79,15%`) | **`+3 bộ`, `+1,69 pp` dens** *(vượt `v4` 100s `80 bộ`!)* | **8/8 PASS** |
| **20 file dải cong phân tầng** (`curved20`) | 20s | `NO_SPOON`: `441 bộ` (`78,76%` / `80,31%` dens) | **SPOON v1**: **`449 bộ`** (`79,97%` / `81,76%`) | **`+8 bộ`, `+1,45 pp` dens** (16/20 thắng) | **40/40 PASS** |
| **20 file dải cong phân tầng** (`V1` vs `V2`) | 20s | `SPOON v1`: `441 bộ` (`78,62%` / `80,27%` dens) | **SPOON v2**: **`444 bộ`** (`79,07%` / `80,67%`) | **`+3 bộ`, `+0,40 pp` dens** (3 thắng / 0 thua) | **40/40 PASS** |
| **10 file benchmark chuẩn (`train10`)** | 20s | `NO_SPOON`: `185 bộ` (`79,15%`) | **SPOON v1**: **`186 bộ`** (`79,80%`) | **`+1 bộ`** (`0` hồi quy trên 7 file không cong) | **20/20 PASS** |

---

## 3. EDA 1.000 file từ kết quả thật `nesting-8deg` (`18.823` bộ)

Phân tích toàn bộ 1.000 file (`C:\CODING\hackathon\data\ITHackathon\train`) đối chiếu với kết quả thật `nesting-8deg`:

### 3.1. Tổng dư địa còn lại (so với mục tiêu lý thuyết `85%` và `88%` hiệu suất ròng)
- **Toàn bộ 1.000 file:** còn **`+301` bộ** ở mốc `85%` util (`+937` bộ ở mốc `88%` util).
  - **312 file dải cong:** `+163` bộ ở `85%` (`+384` ở `88%`) — **đang được `nesting-spoon-0..4` khai thác trực tiếp.**
  - **688 file không dải cong:** `+138` bộ ở `85%` (`+553` ở `88%`).

### 3.2. Phân khúc 688 file KHÔNG dải cong (`12.879` bộ, `81,71%` util)

| Phân khúc hình học (trong 688 file không cong) | Số file | `util` TB | `Δn` vs `v4` | Dư địa `g88` | Tỷ lệ dư địa/file |
|---|---:|---:|---:|---:|---:|
| **`c83_share ≥ 40%`** *(nhiều thân quần `conv ≈ 0,83`)* | **404** | `81,20%` | `+25` | **`+348` (63% tổng!)** | **`0,86` bộ/file** |
| **`w_conv < 0,88`** *(lõm sâu nhưng không có cạp chữ C)* | **72** | **`80,00%`** | `+8` | **`+87`** | **`1,21` bộ/file** |
| **`n8 ≥ 21`** *(nhiều bộ nhỏ, lặp nhiều chu kỳ tile)* | **252** | `83,19%` | `+25` | **`+274`** | **`1,09` bộ/file** |
| **`n8 ≤ 10`** *(bộ rất lớn, tổn thất làm tròn nguyên lớn)* | **102** | **`78,64%`** | `+3` | `+49` | `0,48` bộ/file |
| **`n_pcs ≥ 25`** *(nhiều mảnh/bộ, tìm kiếm nặng hơn)* | **334** | `81,19%` | `+11` | `+217` | `0,65` bộ/file |
| **`gt8_share ≥ 20%`** *(nhiều mảnh có MBR nghiêng `> 8°`)* | **42** | `82,21%` | **`-2`** | `+39` | `0,93` bộ/file |
| `w_conv ≥ 0,92` *(gần lồi hoàn toàn)* | 36 | `84,14%` | `+2` | `+22` | `0,61` bộ/file |

### 3.3. Phân tích 24 ca thua `-1` bộ so với `v4` trong nhóm không cong & Top file thấp nhất
- Trong 24 file không cong thua `v4` đúng `-1` bộ: **`21/24` file có mảnh có góc MBR tự nhiên `> 8°`** (phần lớn là chi phí cứng của luật góc `≤ 8°`), chỉ `3/24` không bị ảnh hưởng góc.
- Các file không cong có hiệu suất thấp nhất (ví dụ `set_000115`: `5/7`, `69,62%`, thua `v4` `5 vs 6`, chỉ `0,5%` mảnh `> 8°`, `40` mảnh/bộ, `c83 = 55,6%`; `set_000499`: `6/8`, `71,04%`, `c83 = 58,4%`; `set_000420`: `10/13`, `74,91%`, `c83 = 86,3%`, `gt8 = 0%`) đều hội tụ vào **2 đặc điểm rõ rệt**:
  1. **Tỷ trọng mảnh thân quần `conv ≈ 0,83` cực cao (`45–86%` diện tích)** kèm nhiều mảnh nhỏ lấp khe (`30–40` mảnh/bộ).
  2. **Số bộ `n ≤ 10` (mỗi bộ dài `~600–1000 mm`)**: `tile_sizes()` hiện chỉ thử `k = 1` và `k = 2` ở Stage A (`tile_mm = 800`), bỏ lỡ các cỡ khối là **ước số của `n_cur + 1`** (vd `k = 3` để ghép `2 × 3 = 6` bộ trên `set_000115`, hoặc co trực tiếp cả tấm `6000 mm` cho `n_cur + 1` bộ).

---

## 4. Lộ trình các hướng cải tiến tiếp theo (ưu tiên theo ROI / rủi ro)

### P0 — Bắt buộc làm trước khi nộp & chốt điểm (`16–20/12`)
1. **Gộp kết quả `nesting-spoon-0..4` (312 file dải cong) vào `nesting-8deg` (688 file):**
   - Dự kiến xong **~22h15 ngày 16/12**. Chạy 1 lệnh để lấy bảng điểm 1.000 file chính thức và xác nhận `invalid = 0`, `max_tilt ≤ 8,00°`:
     ```bash
     python solver_cpp/ml/compare_kaggle.py --fetch --prefix nesting-8deg --shards 5 --overlay nesting-spoon --overlay-shards 5
     ```
2. **Kiểm tra chéo với web demo & xác nhận luật với BTC:**
   - Kiểm tra output `solver_cpp` (`--max-tilt 8` vs `--max-tilt 0`) trên `it-hackathon-2026.vercel.app` (đặc biệt lưu ý `web_checker.mjs` chỉ nhận diện góc `0/90/180/270°` nếu chỉ đọc `vertices`, khác với công thức Procrustes trong đề PDF).
   - Xác nhận với BTC: giới hạn `120 s` là **wall-clock** hay **CPU-time** (ảnh hưởng trực tiếp tới số `--threads` tối ưu), và biên độ khe an toàn (`1.0001 mm`).
3. **Tận dụng ~10% ngân sách thời gian đang bỏ trống (`--time 108` vs `100`):**
   - Trên 1.000 file Kaggle, `max_time = 96,6 s` trong khi giới hạn là `120 s` (đang dư tới `23,4 s`/file). Khi chốt bản nộp, nâng `--time 108` (giữ đệm an toàn `12 s` cho I/O + finalize) là điểm tăng miễn phí, rủi ro bằng 0.

### P1 — Cải tiến thuật toán ROI cao nhất trên **688 file không cong** (ăn thẳng vào `63%` dư địa còn lại)
4. **Nhét mảnh nhỏ vào hốc của cặp thân quần (`pair + pocket` 3 mảnh — nhắm 404 file `c83 ≥ 40%`):**
   - Hiện `make_pairs` chỉ tạo cặp 2 mảnh: *hoặc* ghép 2 thân quần `180°` *hoặc* nhét 1 mảnh nhỏ vào 1 thân quần, **không làm cả hai**.
   - Ý tưởng: sau khi tạo các cặp 2 thân quần `180°` có `gain` cao nhất (top 3–4 cặp), chạy thêm `cavity_contact()` để nhét 1 mảnh nhỏ (`area < 15%` cặp) vào hốc đũng/eo còn trống của cặp đó với điều kiện nở hộp `≤ 3%` và `swallow ≥ 60%`. Khác hoàn toàn `--group 3` chung (vốn ghép 3 mảnh lớn gây cồng kềnh), hướng này **không làm to khối** mà nuốt miễn phí mảnh nhỏ ngay từ Stage A!
   - *Cách kiểm chứng:* A/B 40 file holdout có `c83 ≥ 40%` (`--no-pair-cavity` vs bật).
5. **Chọn cỡ khối theo ước số của `n_cur + 1` & co trực tiếp `n_cur + 1` cho ca bộ lớn (`n_ub ≤ 12`, nhắm 102 file `util = 78,64%`):**
   - Khi `n_ub ≤ 12` (như `set_000115`, `set_000499`, `set_000570`), bổ sung cỡ khối ước của `n_ub` / `n_ub - 1` (vd `k = 3` cho `n = 6`, `k = 4` cho `n = 8`) vào đầu danh sách `tile_sizes()`, và cho 1 luồng Stage B / cuối pha khối thử **co trực tiếp toàn bộ `n_cur + 1` bộ về mục tiêu `6000 mm`** (bỏ hoàn toàn tổn thất vách giữa các tile).
   - *Cách kiểm chứng:* A/B trực tiếp trên 30 file `n_ub ≤ 12` (đặc biệt các file thua `v4` như `set_000115`, `set_000570`, `set_000631`).

### P2 — Cải tiến trung hạn (nếu còn thời gian trước Chung kết 24h)
6. **Tăng tốc sâu vòng lặp va chạm (`poly_poly` / `overlap_proxy`) — theo đường cong Best-of-N (`EXPERIMENTS.md`):**
   - Thí nghiệm Best-of-N (`16/12`, 40 file holdout) chứng minh **tăng tốc gấp 2× một lượt tìm kiếm mang lại `+0,33–0,41 pp` mật độ khối** (thắng 40/40 file, mạnh hơn chạy nhiều lượt ngắn). Các điểm nóng còn lại: biên độ AABB từng cạnh / BVH 2 tầng cho đa giác `≥ 30` đỉnh trong `poly_poly`, hoặc bộ nhớ đệm `transform_shape` theo 4 góc trục `0/90/180/270°` (bỏ hẳn `sin/cos` và xoay lại đỉnh mỗi lần `move_item` / `place_lbf`!).
7. **Huấn luyện lại LightGBM (`ml_trees.inc`) đúng trên solver `≤ 8°` + `SPOON v2`:**
   - Bộ cây hiện tại được huấn luyện từ bản cũ (xoay tự do tới `45°`, không có micro-tilt `±8°`, không có spoon-stack). Chạy lại pipeline `RUN["train"]` trên Kaggle để prior xoay `rot_w` và bộ chọn config (`base/fine/coarse/local/patient`) khớp đúng phân phối `≤ 8°`.
8. **1 luồng Stage A chạy thẳng chế độ tuần hoàn (`periodic-from-start`) cho ca nhiều bộ (`n_ub ≥ 20`, 252 file):**
   - Hiện Stage A chỉ xếp khối thẳng (có 2 vách đứng) rồi Stage B mới chuyển sang tuần hoàn. Với file lặp `8–12` chu kỳ trên `6000 mm`, chỉ cần giảm `10–15 mm`/chu kỳ là thêm trọn `+1` bộ. Thử cho 1 luồng Stage A chạy tuần hoàn ngay từ đầu (hoặc thử thêm `--tile-mm 600` song song với `800`).
9. **Chế độ dự phòng đa luồng mạnh (BTC máy `≥ 8–16` luồng):**
   - Khi `--threads ≥ 8`, chia Stage A đa dạng cả cỡ khối (`ks[0..2]`), cấu hình (`fine` + `patient`), và nhiều seed song song (`best-of-N`), tận dụng tối đa CPU của máy chấm BTC mà vẫn nằm gọn trong `108 s` wall-clock.

### P3 — Chỉ làm nếu đề ẩn xuất hiện đặc thù ở Chung kết 24h (`26–27/12`)
- **Kiểm tra đa dạng đề ẩn:** Nếu đề Chung kết có nhiều hình tròn, mảnh cực mảnh/kim, hoặc hình đa giác lõm dạng chữ L/U/T không có trong train, kiểm tra ngay `add_spoon_stacks` (đã tổng quát theo hình học `step/dim`, không hardcode rập quần) và tinh chỉnh `cavity_contact` cho các hình L/U/T.

---

## 5. Hướng dẫn nhanh cho thành viên đội tái lập & theo dõi

```bash
# 1. Build local (Linux / MSYS2-MinGW)
sh solver_cpp/build.sh --ml

# 2. Chạy solver với cấu hình mới nhất (<= 8 deg + SPOON v2)
solver_cpp/bin/nest input.json output.json --time 100 --threads 4 --max-tilt 8

# 3. Kiểm định chéo 2 checker độc lập
python solver_cpp/tools/checker.py input.json output.json --max-tilt 8
PYTHONIOENCODING=utf-8 python -m src.verifier input.json output.json --json

# 4. Gộp kết quả Kaggle 688 file (nesting-8deg) + 312 file dải cong (nesting-spoon) so với v4
python solver_cpp/ml/compare_kaggle.py --fetch --prefix nesting-8deg --shards 5 --overlay nesting-spoon --overlay-shards 5
```

- **Chạy song song trên Google Colab:** mở `solver_cpp/ml/colab_bench.ipynb` (mặc định `MODE="bench"`, `ONLY_CURVED_312=True`, tự lưu CSV lên Google Drive & tự resume). Đóng gói `colab_bundle.zip` bằng `python solver_cpp/ml/kaggle/push.py` hoặc nén `solver_cpp/{build.sh,src,ml,tools}` (bỏ `bin,out,data,kaggle_out*`).
- **Tệp liên quan mới thêm/cập nhật trong commit này:**
  - Thuật toán: `solver_cpp/src/{shape,layout,pairs,tiling,search,main}.{hpp,cpp}`, `solver_cpp/ml/harness.cpp`
  - Kiểm định & benchmark: `solver_cpp/tools/{checker,bench}.py`, `results/laptop_bench10_maxtilt8.csv`
  - Cloud & EDA: `solver_cpp/ml/kaggle/{push.py,run_kaggle.py,curved_312_ids.json}`, `solver_cpp/ml/{compare_kaggle.py,colab_bench.ipynb}`, `solver_cpp/CONTEXT_SPOON_EDA.md`
