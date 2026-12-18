# Báo Cáo Kết Quả Chính Thức 1.000 File, Context `SPOON v2 (≤ 8°)` & EDA Lộ Trình

> **Cập nhật:** 18/12/2026 (nhánh `mihu`)  
> **Dữ liệu chi tiết từng file (1.000 dòng):** [`results/kaggle_spoon8_1000.csv`](../results/kaggle_spoon8_1000.csv)  
> **Mục tiêu:** Tổng hợp kết quả đo thật trọn bộ **1.000 file train trên Kaggle** của phiên bản `≤ 8°` + **Spoon-Stacking v2**, bảng số liệu sẵn sàng trích vào **Hồ sơ Đề xuất Vòng loại (`20/12/2026`)**, cùng phân tích EDA dư địa còn lại và hướng cải tiến tiếp theo cho cả đội.

---

## 1. Kết quả chính thức toàn tập (1.000 file train, Kaggle, `100s/file`, 4 luồng, seed 1)

Cận trên diện tích thuần $\sum \lfloor LW / A_{\text{bộ}} \rfloor = \mathbf{22.508}$ bộ; cận trên trừ khe 1 mm (chuẩn `EXPERIMENTS.md`) $= \mathbf{22.126}$ bộ (cận chứng minh Brunn–Minkowski + Steiner $= 22.230$ bộ).

| Phiên bản | Quy tắc góc `≤ 8°` | Tổng bộ (`Σn`) | `/ cận diện tích` | `/ cận trừ khe` | Hiệu suất TB (`util`) | So cặp với `v4` (`18.781`) | Hợp lệ & thời gian |
|---|---|---:|---:|---:|---:|---|---|
| Baseline (`12/12`, `nesting-full`) | Không (`≤ 45°`) | `18.620` | `82,73%` | `84,15%` | `80,46%` | `-161 bộ` | 1.000/1.000, `0` lỗi |
| `v3` (`12/12`, 24 poles, `tile-frac 0.92`) | Không (`≤ 45°`) | `18.756` | `83,33%` | `84,77%` | `80,96%` | `-25 bộ` | 1.000/1.000, `0` lỗi |
| `v4` (`14/12`, `pool 20`, `noimp 100`) | **Vi phạm** (`799/1.000` file `> 8°`) | `18.781` | `83,44%` | `84,88%` | `81,06%` | mốc `0` | 1.000/1.000, `0` lỗi |
| **`nesting-8deg`** *(khóa `≤ 8°`, chưa spoon)* | **Đạt 100%** (`max_tilt = 8,00°`) | `18.823` | `83,63%` | `85,07%` | `81,26%` | **`+42 bộ`** (`82` thắng / `40` thua / `878` hòa; `+0,19 ± 0,06 pp`) | **1.000/1.000**, `0` lỗi, `max_t = 96,6s` |
| **`nesting-8deg` + `SPOON v2`** *(chính thức)* | **Đạt 100%** (`max_tilt = 8,00°`) | **`18.893`** | **`83,94%`** | **`85,39%`** *(84,99% BM)* | **`81,53%`** | **`+112 bộ`** (`140` thắng / `28` thua / `832` hòa; **`+0,46 ± 0,06 pp`, `7,7σ`**) | **1.000/1.000**, `0` lỗi, `max_t = 96,6s` |

> **Điểm nổi bật cho Hồ sơ Vòng loại:** Tổng mức vượt `v4` (**`+112 bộ`, `7,7σ`**) lớn gấp **4,5 lần** bước nhảy `v3 → v4` (`+25` bộ), đồng thời chuyển từ **vi phạm `≤ 8°` ở 799/1.000 file** sang **tuân thủ 100% (`max_tilt = 8,00°`, `0/1.000` lỗi)** và giữ `max_time = 96,6s < 120s`.

---

## 2. Phân rã kết quả theo 2 nhóm hình học & phân vị hiệu suất

### 2.1. Tách nhóm 688 file không dải cong vs 312 file có dải cong (`conv < 0,60`)

| Nhóm file | Số file | `v4` (`≤ 45°`) | `nesting-8deg` (`≤ 8°`, chưa spoon) | **`SPOON v2` (`≤ 8°`)** | Đóng góp thuần của SPOON (`vs 8deg`) | Tổng vượt `v4` (`vs v4`) |
|---|---:|---:|---:|---:|---|---|
| **Không dải cong** | `688` | `12.839` (`81,44%`) | `12.879` (`81,71%`) | **`12.879` (`81,71%`)** | `0` *(không kích hoạt, 0 hồi quy)* | **`+40 bộ`** (`64` thắng / `24` thua; `+0,27 ± 0,08 pp`) |
| **Có dải cong chữ C** | `312` | `5.942` (`80,23%`) | `5.944` (`80,26%`) | **`6.014` (`81,12%`)** | **`+70 bộ`** (**`70` thắng / `3` thua = `23,3:1`**; **`+0,86 ± 0,11 pp`, `7,8σ`**) | **`+72 bộ`** (`76` thắng / `4` thua; **`+0,89 ± 0,11 pp`, `8,1σ`**) |
| **Tổng toàn tập** | **`1.000`** | **`18.781` (`81,06%`)** | **`18.823` (`81,26%`)** | **`18.893` (`81,53%`)** | **`+70 bộ`** (`+0,27 ± 0,04 pp`) | **`+112 bộ`** (`140` thắng / `28` thua; **`+0,46 ± 0,06 pp`**) |

- **Phân bố chênh lệch bộ của `SPOON v2` vs `nesting-8deg` trên 312 file dải cong:** `+2 bộ`: **3 file** · `+1 bộ`: **67 file** · hòa `0`: **239 file** · `-1 bộ`: **chỉ 3 file** (`set_000935`, `set_000305`, `set_000510`).
- **Phân bố chênh lệch bộ toàn tập `1.000` file (`SPOON v2 ≤ 8°` vs `v4 ≤ 45°`):** `+1 bộ`: **140 file** · hòa `0`: **832 file** · `-1 bộ`: **28 file** (`0` file thua từ 2 bộ trở lên).

### 2.2. Toàn bộ phân vị hiệu suất vải (`util %`) đều dịch chuyển đi lên

| Phiên bản / Nhóm | Min | P10 | P25 | Trung vị (P50) | P75 | P90 | Max | Số file `≥ 85%` | Số file `< 75%` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `v4` (`≤ 45°`, 1.000 file) | `67,98%` | `77,46%` | `79,34%` | `81,39%` | `83,01%` | `84,29%` | `88,12%` | `54` | `24` |
| **`SPOON v2` (`≤ 8°`, 1.000 file)** | **`69,62%`** | **`77,99%`** | **`79,85%`** | **`81,82%`** | **`83,39%`** | **`84,77%`** | **`88,57%`** | **`81` (+50%)** | **`15` (-37,5%)** |
| ↳ 312 file dải cong (`SPOON v2`) | `70,09%` | `77,53%` | `79,38%` | `81,47%` | `83,01%` | `84,40%` | `87,55%` | — | — |
| ↳ 688 file không cong (`nesting-8deg`) | `69,62%` | `78,36%` | `80,05%` | `82,02%` | `83,51%` | `84,84%` | `88,57%` | — | — |

### 2.3. Top 10 ca thắng mạnh nhất & toàn bộ 3 ca thua của `SPOON v2` trên 312 file dải cong

| Nhóm | File | `nesting-8deg` (`NO_SPOON`) | `SPOON v2` (`≤ 8°`) | Chênh lệch |
|---|---|---:|---:|---:|
| **Thắng `+2` bộ** | `set_000450.json` | `28 bộ` | **`30 bộ`** *(vượt cả `v4 = 29`)* | **`+2 bộ` (`+5,50 pp`)** |
| **Thắng `+2` bộ** | `set_000823.json` | `31 bộ` | **`33 bộ`** | **`+2 bộ` (`+4,92 pp`)** |
| **Thắng `+2` bộ** | `set_000308.json` | `33 bộ` | **`35 bộ`** | **`+2 bộ` (`+4,89 pp`)** |
| Thắng mạnh `+1` | `set_000144.json` | `9 bộ` | **`10 bộ`** | `+1 bộ` (`+8,28 pp`) |
| Thắng mạnh `+1` | `set_000912.json` | `10 bộ` | **`11 bộ`** | `+1 bộ` (`+7,44 pp`) |
| Thắng mạnh `+1` | `set_000509.json` | `11 bộ` | **`12 bộ`** | `+1 bộ` (`+6,99 pp`) |
| Thắng mạnh `+1` | `set_000657.json` | `12 bộ` | **`13 bộ`** | `+1 bộ` (`+6,40 pp`) |
| Thắng mạnh `+1` | `set_000336.json` | `12 bộ` | **`13 bộ`** | `+1 bộ` (`+6,32 pp`) |
| Thắng mạnh `+1` | `set_000918.json` | `13 bộ` | **`14 bộ`** | `+1 bộ` (`+6,11 pp`) |
| Thắng mạnh `+1` | `set_000281.json` | `13 bộ` | **`14 bộ`** | `+1 bộ` (`+6,08 pp`) |
| *3 ca thua duy nhất* | `set_000935`, `set_000305`, `set_000510` | `12`, `20`, `33` | `11`, `19`, `32` | `-1` bộ mỗi file |

---

## 3. Context kỹ thuật của bản hiện tại (`≤ 8°` + `SPOON v2`)

### 3.1. Các nâng cấp nền trong `nesting-8deg` (`+42 bộ` vs `v4` dù khóa `≤ 8°`)
1. **Khóa góc nghiêm ngặt `≤ 8°` (`shape.hpp/cpp`, `checker.py`, `bench.py`):**
   - `normal_angle()` giới hạn góc khung chuẩn trong `[-max_tilt_deg, +max_tilt_deg]` quanh `0°/90°/180°/270°` (mặc định `--max-tilt 8`, chỉ fallback góc chéo nếu mảnh dài vượt `1500 mm` không thể vừa trục như `s06_diagonal_only`).
   - `prep_outline(..., keep_orientation=true)` giữ `comp.theta0 ∈ {0, π/2}` và kiểm tra cứng `axis_deviation <= max_rad` cho từng mảnh con.
   - Bổ sung cận trên có kerf 1 mm (`kerf_area`, Brunn–Minkowski / Steiner) để dừng sớm chính xác.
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

### 3.2. Nâng cấp đột phá: **Spoon-Stacking v1 + v2** (`pairs.hpp/cpp`, `main.cpp`, `ml/harness.cpp`)

**Phát hiện từ EDA & vẽ trực quan layout `v4`:**
- **312/1.000 file** (381 loại mảnh) chứa dải cạp cong chữ C (`conv = 0,417`, `box ≈ 55–64 × 298–341 mm`, `box_fill = 31,6%`, lặp `1–4` mảnh/bộ; một số file có `6–10` dải/bộ thuộc `2–4` loại khác nhau).
- **24,4% (93/381)** loại dải cong nằm **ngoài top-8 diện tích** nên `make_pairs()` cũ không bao giờ ghép chúng.
- Ghép `--group 2` chỉ đẩy `box_fill` từ `31,6% → 46,5%` và sinh đa giác `keyhole` nặng đỉnh (`2 × 60 = 120` đỉnh). Trong khi đó, xếp tịnh tiến song song kiểu **"thìa"** (`step ≈ 20 mm`, **giữ nguyên góc `0° / ≤ 8°`**) đẩy `box_fill` lên `60,7%` (`k=4`), `67,7%` (`k=6`), `71,7%` (`k=8`), `76,3%` (`k=12`) — mật độ biên mỗi mảnh thêm đạt **`87,6%`**.

```mermaid
flowchart LR
    A["Quét toàn bộ mảnh đa giác<br/>(không giới hạn top-8)"] --> B["Kiểm tra bước xếp tịnh tiến<br/>step ≤ 0.78·dim, marg ≥ 75%, Δf4 ≥ +12pp"]
    B --> C1["Xếp thìa cùng loại<br/>k ∈ {2, 3, 4, 6, 8, 12}"]
    B --> C2["Gom họ liên loại cùng độ cong<br/>(0° / 180°, xếp từ ngắn → dài)"]
    C1 & C2 --> D["Dựng bao ngoài slab_envelope<br/>+ simplify_outer (số đỉnh HẰNG SỐ)"]
    D --> E["Stage A tự động cấp 75% luồng<br/>(full stack ≤16 + medium stack ≤6)"]
    E --> F["Expand mảnh rời (25% cuối Stage A)<br/>+ Stage B tuần hoàn & cài đuôi"]
```

- **`slab_envelope()` + `simplify_outer()`:** Tính bao ngoài chính xác theo từng lát cắt vuông góc chiều xếp `u`, đệm `+1e-4 mm`, kiểm chứng 100% mọi đỉnh mảnh con nằm bên trong và khe từng cặp `≥ kGap + 1e-5`. Số đỉnh đầu ra **không tăng theo `k`** (~25–35 đỉnh thay vì `12 × 60 = 720` đỉnh), đồng thời **giữ nguyên cung lồi/lõm 2 đầu** để các khối vẫn tự đan vào nhau.
- **SPOON v2:** Khi `Pairing::has_spoon == true` (chỉ kích hoạt trên 312 file dải cong), Stage A tự động cấp **`75%` luồng** cho nhóm ghép khối (3/4 luồng, giữ 1 luồng đơn an toàn), với `variant 0, 1` chạy stack lớn (`≤ 16`) và `variant >= 2` khám phá stack cỡ vừa (`≤ 6`).
- **Kiểm định phụ trợ:** 14/14 stress tests (`tests/stress/s01..s14`) PASS cả `checker.py --max-tilt 8` lẫn `python -m src.verifier` (`0` lỗi); A/B local 20 file dải cong xác nhận V1 (`+8` bộ / `+1,45 pp` vs `NO_SPOON`) và V2 (`+3` bộ / `+0,40 pp` vs V1, `0` thua).

---

## 4. EDA dư địa còn lại SAU `SPOON v2` (`18.893` bộ)

### 4.1. Tổng dư địa còn lại (so với mốc lý thuyết `85%` và `88%` hiệu suất ròng)

| Nhóm file | Sau `nesting-8deg` (`18.823`) | **Sau `SPOON v2` (`18.893`)** | Tỷ trọng dư địa `g88` còn lại |
|---|---:|---:|---:|
| **Toàn bộ 1.000 file** | `+301` (`g85`) / `+937` (`g88`) | **`+242` (`g85`) / `+867` (`g88`)** | `100%` |
| **688 file KHÔNG dải cong** | `+138` (`g85`) / `+553` (`g88`) | **`+138` (`g85`) / `+553` (`g88`)** | **`63,8%`** *(trọng tâm mới!)* |
| **312 file CÓ dải cong** | `+163` (`g85`) / `+384` (`g88`) | **`+104` (`g85`) / `+314` (`g88`)** | `36,2%` *(đã ăn gần nửa `g85`)* |

### 4.2. Phân khúc dư địa trong 688 file KHÔNG dải cong (`12.879` bộ, `81,71%` util)

| Phân khúc hình học (trong 688 file không cong) | Số file | `util` TB | `Δn` vs `v4` | Dư địa `g88` | Dư địa/file |
|---|---:|---:|---:|---:|---:|
| **`c83_share ≥ 40%`** *(nhiều thân quần `conv ≈ 0,83`)* | **404** | `81,20%` | `+25` | **`+348` (63% nhóm!)** | **`0,86` bộ/file** |
| **`w_conv < 0,88`** *(lõm sâu nhưng không có cạp chữ C)* | **72** | **`80,00%`** | `+8` | **`+87`** | **`1,21` bộ/file** |
| **`n8 ≥ 21`** *(nhiều bộ nhỏ, lặp nhiều chu kỳ tile)* | **252** | `83,19%` | `+25` | **`+274`** | **`1,09` bộ/file** |
| **`n8 ≤ 10`** *(bộ rất lớn, tổn thất làm tròn nguyên lớn)* | **102** | **`78,64%`** | `+3` | `+49` | `0,48` bộ/file |
| **`n_pcs ≥ 25`** *(nhiều mảnh/bộ, tìm kiếm nặng hơn)* | **334** | `81,19%` | `+11` | `+217` | `0,65` bộ/file |
| **`gt8_share ≥ 20%`** *(nhiều mảnh có MBR nghiêng `> 8°`)* | **42** | `82,21%` | `-2` | `+39` | `0,93` bộ/file |
| `w_conv ≥ 0,92` *(gần lồi hoàn toàn)* | 36 | `84,14%` | `+2` | `+22` | `0,61` bộ/file |

- Trong **24 ca thua `-1` bộ** so với `v4` ở nhóm không cong: **`21/24` file có mảnh MBR tự nhiên `> 8°`** (chi phí cứng của luật góc `≤ 8°`), chỉ `3/24` không bị ảnh hưởng góc.
- Các file không cong thấp nhất (`set_000115`: `5/7`, `69,62%`, thua `v4` `5 vs 6`, `c83 = 55,6%`, `40` mảnh/bộ; `set_000499`: `6/8`, `71,04%`, `c83 = 58,4%`; `set_000420`: `10/13`, `74,91%`, `c83 = 86,3%`, `gt8 = 0%`) đều tập trung vào **thân quần `conv ≈ 0,83`** và **cỡ bộ lớn (`n ≤ 10`)**.

---

## 5. Lộ trình cải tiến tiếp theo (ưu tiên P0 → P3)

### P0 — Bắt buộc trước khi nộp Hồ sơ (`20/12`) & công khai repo (`< 26/12`)
1. **Kiểm tra chéo web demo & chốt luật với BTC:**
   - Kiểm tra output `solver_cpp` (`--max-tilt 8` vs `--max-tilt 0`) trên `it-hackathon-2026.vercel.app` (lưu ý `web_checker.mjs` chỉ nhận diện `0/90/180/270°` khi đọc `vertices`, khác công thức Procrustes trong đề PDF).
   - Xác nhận với BTC: giới hạn `120 s` là **wall-clock** hay **CPU-time** (ảnh hưởng số `--threads` tối ưu) và biên an toàn khe `1,0001 mm`.
2. **Tận dụng `~12 s` thời gian đang dư (`--time 108` thay vì `100`):**
   - Toàn tập 1.000 file Kaggle dừng ở **`max_time = 96,6 s`**, bỏ trống `23,4 s`/file so với trần `120 s`. Nâng `--time 108` (giữ đệm an toàn `12 s`) tăng điểm miễn phí với rủi ro bằng 0.

### P1 — ROI cao nhất trên 688 file không cong (nhắm thẳng mốc `18.930–18.960+` bộ)
3. **Nhét mảnh nhỏ vào hốc của cặp thân quần `conv ≈ 0,83` (`pair + pocket` 3 mảnh — 404 file, `63%` dư địa không cong):**
   - Sau khi tạo top 3–4 cặp thân quần `180°` có `gain` cao nhất, chạy thêm `cavity_contact()` nhét 1 mảnh nhỏ (`< 15%` diện tích cặp) vào hốc đũng/eo còn trống của cặp đó với nở hộp `≤ 3%` và `swallow ≥ 60%`. Không làm to khối như `--group 3` chung, nuốt miễn phí mảnh nhỏ từ Stage A.
4. **Chọn cỡ khối theo ước số của `n_cur + 1` & co trực tiếp `n_cur + 1` cho ca bộ lớn (`n_ub ≤ 12`, 102 file `util = 78,64%`):**
   - Đưa cỡ khối là ước của `n_ub` / `n_ub - 1` (vd `k = 3` để ghép `2 × 3 = 6` trên `set_000115`) lên đầu `tile_sizes()`, và cho 1 luồng Stage B thử co trực tiếp toàn bộ `n_cur + 1` bộ về `6000 mm` (loại bỏ vách giữa các tile).

### P2 — Trung hạn (trước Chung kết 24h `26–27/12`)
5. **Tăng tốc sâu vòng lặp va chạm (`poly_poly` / cache 4 góc trục `transform_shape`):** Theo thí nghiệm Best-of-N (`EXPERIMENTS.md`, 40 file holdout), **tăng tốc gấp 2× một lượt mang lại `+0,33–0,41 pp` mật độ khối** (thắng 40/40 file).
6. **Huấn luyện lại LightGBM (`ml_trees.inc`) đúng trên solver `≤ 8°` + `SPOON v2`:** Đồng bộ prior xoay `rot_w` và bộ chọn config với luật góc `≤ 8°`.
7. **1 luồng Stage A chạy thẳng tuần hoàn (`periodic-from-start`)** cho `252` file nhiều bộ (`n ≥ 21`, `+274` bộ `g88`) và **đa dạng đa luồng mạnh** khi máy chấm BTC có `≥ 8–16` luồng.

### P3 — Dự phòng cho đề ẩn Chung kết (`26–27/12`)
- Nếu đề ẩn xuất hiện nhiều hình tròn, mảnh cực mảnh hoặc hình L/U/T lõm sâu khác rập quần: `add_spoon_stacks()` đã tổng quát theo tỷ số hình học `step/dim` (không hardcode rập quần) và toàn bộ 14 stress tests đã pass 100%; cần theo dõi thêm và tinh chỉnh `cavity_contact` nếu gặp nhiều hình L/U/T.

---

## 6. Lệnh tái lập nhanh

```bash
# Build local (C++17, không thư viện ngoài)
sh solver_cpp/build.sh --ml

# Chạy 1 file với cấu hình chính thức (<= 8 deg + SPOON v2)
solver_cpp/bin/nest input.json output.json --time 100 --threads 4 --max-tilt 8

# Kiểm định chéo 2 checker độc lập
python solver_cpp/tools/checker.py input.json output.json --max-tilt 8
PYTHONIOENCODING=utf-8 python -m src.verifier input.json output.json --json

# Đối chiếu lại đúng con số 18.893 bộ (+112 vs v4) từ kết quả Kaggle đã tải
python solver_cpp/ml/compare_kaggle.py --prefix nesting-8deg --shards 5 --overlay nesting-spoon --overlay-shards 5
```
