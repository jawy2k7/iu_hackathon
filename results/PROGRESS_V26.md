# PROGRESS.md — C++20 2D Irregular Nesting Solver (ITHackathon 2026)

*Cập nhật lần cuối: 14/12/2026 | Hạn nộp Proposal Vòng loại: 20/12/2026 | Mở public repo trước 26/12/2026 | Chung kết 24h: 26–27/12/2026*

---

## 1. Mục tiêu bài toán & Tiêu chí xếp hạng chính thức

* **Điểm xếp hạng duy nhất:** Tổng số bộ rập hoàn chỉnh $n$ (`n_sets`) xếp hợp lệ trên khổ vải $L \times W$ (mặc định $6000 \times 1500\text{ mm}$), tương đương tối thiểu hóa diện tích vải thừa $\text{WA} = L \times W - n \times A_{\text{set}}$. Nếu $\Delta \text{WA} < 0.01\text{ mm}^2$, lời giải chạy nhanh hơn thắng.
* **4 ràng buộc cứng (vi phạm 1 lỗi nhỏ trên 1 mảnh $\implies$ toàn bộ file tính $n = 0$):**
  1. Đủ bộ hoàn chỉnh: số lượng mỗi loại mảnh $= n \times \text{quantity}$.
  2. Nằm gọn trong khổ vải $[0, L] \times [0, W]$ (`OOB = 0`, chạm mép hợp lệ).
  3. Khoảng cách Euclidean giữa mọi cặp mảnh $\ge 1.0\text{ mm}$ (solver dùng biên an toàn `G_SAFE = 1.0005 mm`).
  4. Bảo toàn hình học (chỉ xoay liên tục $\theta \in [0, 2\pi)$ và tịnh tiến từ đỉnh gốc `raw_verts`, không lật gương), sai số Procrustes $\le 10^{-6}\text{ mm}$.
* **Định dạng đầu ra:** `--out-format internal` (`pieces[{id, vertices / center+radius}]`) và `--out-format official` (`placements[{set_id, piece_id, vertices / center}]`, hình tròn không ghi `radius`).
* **Quy định bản quyền & AI:** Chỉ dùng thư viện MIT/Apache-2.0/BSD (hiện dùng `earcut.hpp` ISC, `json.hpp` MIT); khai báo trung thực công cụ AI theo Điều 10 & Điều 32.

---

## 2. Quy tắc vận hành & Môi trường

* **Máy local (Windows PowerShell + MSYS2 UCRT64):** Biên dịch (`.\build.ps1`), kiểm chứng parity/OOD-5, debug logic, chạy thử 1–4 file. Luôn nối `C:\msys64\ucrt64\bin` vào **CUỐI** `$env:Path` để không ghi đè Windows Python.
* **Kaggle Notebook (Thuần CPU):** `Accelerator = None`, `Internet = On`, chạy song song 4 CPU workers (`--workers 4`). Clone dataset trực tiếp từ `https://github.com/miqua2308/ITHackathon.git` và copy `cp -rL` sang `/kaggle/working/` để tránh lỗi symlink/`ConcurrencyViolation`. Đóng gói ZIP bằng Python `zipfile` (dùng dấu `/`, tránh `Compress-Archive` của PowerShell).
* **Quy chuẩn ngôn ngữ:** `GEMINI.md` đã cấu hình chỉ sử dụng **tiếng Việt** khi trao đổi; mã nguồn và log nội bộ dùng tiếng Anh ngắn gọn.

---

## 3. Hiện trạng mã nguồn sau dọn dẹp (13/12/2026)

* Đã dọn dẹp các tệp cũ/tạm không còn sử dụng: xóa `gate1/`, `gate2/`, `src/gate1_bench.cpp`, `src/gate2_seeder.cpp`, `gate1_bench.exe`, `gate2_seeder.exe`, `gate2_dev30_bundle.zip`, `solver_src.zip`, `tmp_059.json`, `tmp_gate3/`, `tmp_out/`, `gate3/tmp_out/`, `gate0/__pycache__/`.
* Cấu trúc cốt lõi còn giữ lại:
  * `build.ps1` — Biên dịch `g++ -std=c++20 -O3 -march=native -fopenmp` tạo `gate3_compactor.exe`.
  * `third_party/earcut.hpp`, `third_party/json.hpp` — Header-only (ISC / MIT).
  * `src/geom_kernel.hpp` — Lõi hình học 2D (Earcut + Hertel–Mehlhorn, Conservative Outer Reflex Pruning `delta_proxy = 0.25 mm` / `0.6 mm` cho mảnh $\ge 120$ đỉnh, 0-sqrt SAT early-exit, `DynamicBVH`).
  * `src/gate3_compactor.cpp` — Solver 3 tầng (Multi-Order Portfolio + `OccupancyGrid` + `Dual-LDL` + Unbounded-$L$ Seeding + Strip Compaction + GLS + Xoay liên tục + `nudge_left_blocking_neighbors` / `relieve_right_arch` / `guided_relocate_and_evacuate` + `verify_layout_exact`), hỗ trợ `--mode portfolio|gls`, `--angle-mode free|90|180`, `--out-format internal|official`, `--threads`, `--seed`, `--time-limit`.
  * `gate3/make_splits.py` & `gate3/benchmark_splits.json` — Đóng băng `Dev-30` và `Holdout-100` cố định (`split_seed = 2026`) kèm `n_UB_exact` tính bằng Shapely (`buffer(0.5, join_style=1, quad_segs=32)`).
  * `gate3/run_gate3_bench.py` — Benchmark đa nền tảng hỗ trợ `--suite ood5|dev30|holdout100`, paired multi-seed (`--seeds`), `--threads`, báo cáo `n_min / n_avg / n_max`, `n_ub_exact`, `delta_pct`, và kiểm chứng độc lập Shapely `STRtree` + `Procrustes <= 1e-6`.
  * `gate0/` — Lưu trữ bộ kiểm thử sàn `B0`, kết quả EDA (`audit_summary.json`) và các probe checker chính thức (`gate0/probes/`).

---

## 4. Tổng hợp kết quả Benchmark đã xác minh

### 4.1. Tiến độ qua các Gate & Phiên bản Gate 3

| Mốc / Phiên bản | OOD-5 | Dev-30 | Valid | Ghi chú kỹ thuật chính |
| :--- | :---: | :---: | :---: | :--- |
| **Gate 0 — Baseline B0** | `97 / 170` (`UB_ex`) | `456 / 676` (`UB_raw`) | 100% | `ood_05` vô nghiệm toán học ($n^* = 0$) |
| **Gate 1 — `geom_kernel` v2** | — | `52,342 evals/s` (`set_000749`) | PASS | Parity `max_dist_diff = 2.842e-14 mm` vs Shapely |
| **Gate 2 — `max(front, pair)`** | `113 / 175` (`0.37s`) | `460 / 676` (`0.39s`) | 100% | Greedy 1 chiều chạm trần ~68% |
| **Gate 3 v3 — Linear-L2 GLS** | `port: 117/175`, `gls: 106/175` | — | 100% | `ood_01` lên `23`, `ood_04` tụt `46->33` |
| **Gate 3 v4 — `portfolio` (Kaggle 15s)** | `118 / 175` (`2.71s`) | `499 / 676` (`1.61s`) | 100% (35/35) | `+39` bộ vs Gate 2 nhờ `OccupancyGrid` + `min_right_edge` |
| **Gate 3 v4 — `gls` (Kaggle 15s)** | `119 / 175` (`7.83s`) | **`511 / 676`** (`13.84s`) | 100% (35/35) | `+51` bộ vs Gate 2 (`+12` bộ vs `portfolio`, 0 file tụt) |
| **Gate 3 v5 — Cluster Ruin** | `118 / 175` (`7.74s`) | — | 100% | Thoái lui thông lượng (~`105k–131k evals/s`) |
| **Gate 3 v6 — LDL + Sand Evac** | `118 / 175` (`7.06s`) | — | 100% | `ood_03` lên `26/33`, `ood_04` tụt `44/80` |
| **Bản trước (`v8`, 3 seeds × 4T)** | `122 / 122.3 / 123` (`UB_ex=170`) | — | 100% (15/15) | `ood_03=26/26.3/27` (`ood_01 ~55.6M`, `ood_02 ~15.4M`, `ood_03 ~7.0M evals/s`) |
| **Bước 0+1 (`13/12`, 3 seeds × 4T, 15s)** | **`122 / 122.7 / 123` (`UB_ex=170`, 10s)** | **`515 / 519.0 / 523` (`UB_ex=666`, 15s)** | **100% (105/105)** | Vượt mốc v4 (`511`) cả ở `min` (`+4`), `avg` (`+8`), `max` (`+12`); `Dev-30` `avg solver=14.38s`, `P50 edges=32` (`max=90`), `restarts=219` |
| **Bước 3 — Scaling `45s` (`13/12`, 3 seeds × 4T)** | — | **`519 / 521.7 / 525` (`UB_ex=666`, 45s)** | **100% (90/90)** | `Avg Solver=43.50s`, `Avg Verify=0.35s`, `restarts=285`; tăng `+4 / +2.7 / +2` bộ so với `15s` (`gate3_report_dev30_45s.json`) |
| **Bước 3 — Scaling `90s` Kaggle (`14/12`, `--workers 1 --threads 4`, 3 seeds)** | — | **`529 / 531.3 / 535` (`UB_ex=666`, 90s)** | **100% (90/90)** | **`79.8%` avg (`80.3%` max) `UB_ex`**; `+12.3` bộ TB vs `15s`, `+9.6` vs `45s`, `+20.3` vs v4 (`511`); `Avg Solver=87.43s`, `Avg Verify=0.10s`, `0` file tụt điểm |
| **Bước 3b — `Holdout-100 @ 90s` Kaggle (`15/12`, `--workers 1 --threads 4`, 1 seed `2026`)** | — | **`1705 / 2116` (`UB_raw=2160`)** | **100% (100/100)** | **`80.58%` `UB_ex`** (`78.94%` `UB_raw`) — **cao hơn `Dev-30` (`79.77%`) `+0.81%`**, xác nhận không overfit; `Avg Solver=87.32s`, `Avg Verify=0.11s` (`gate3_report_holdout100_90s.json`) |
| **Hướng A1 — Fix bước nén mịn + `SharedElite` (`15/12`, local)** | **`126 / 126.0 / 126` (`UB_ex=170`, 10s)** | **`513 / 519.7 / 525` (`UB_ex=666`, 15s)** | **100% (105/105)** | `OOD-5` tăng **`+3.3` bộ TB** (`0` phương sai seed); `Dev-30 @ 15s` tăng `+0.7` TB / `+2` max (đã vượt/bằng mốc `45s` baseline trên 22/30 file); `evals/s ~1.215M` |
| **Hướng A2 — SAT MTV `eval_piece_pair_mtv` (A/B, bác bỏ)** | `125 / 125.3 / 126` (`10s`) | — | `15/15` | Tụt `ood_03` (`27 -> 26.3`), chậm thông lượng `ood_02` `-11.5%`, `ood_03` `-8.2%` → đã hoàn nguyên về A1 |
| **Gate A3 — A1 `Dev-30 @ 90s` Kaggle (`15/12`, `--workers 1 --threads 4`, 3 seeds)** | — | **`531 / 534.3 / 537` (`UB_ex=666`, 90s)** | **100% (90/90)** | **`80.23%` avg (`80.63%` max) `UB_ex`**; **`+3.0` bộ TB (`+2` min, `+2` max) vs Bước 3 `90s` (`531.3`)**, **`0/30` file tụt điểm**; `Avg Solver=87.37s`, `Avg Verify=0.10s` (`gate3_report_dev30_a1_90s.json`) |
| **Gate A3b — A1 `Holdout-100 @ 90s` Kaggle (`15/12`, `--workers 1 --threads 4`, 1 seed `2026`)** | — | **`1709 / 2116` (`UB_raw=2160`)** | **100% (100/100)** | **`80.77%` `UB_ex`** (`79.12%` `UB_raw`); **`+4` bộ vs Bước 3b (`1705`, `6` file tăng / `2` file dao động đơn seed)**; cao hơn `Dev-30` (`80.23%`) `+0.54%`; `Avg Solver=87.09s`, `Avg Verify=0.11s` (`gate3_report_holdout100_a1_90s.json`) |
| **Bước 4 — Full 1.000-File Train Sweep Kaggle (`15/12`, 5 shards × 200, `90s`, 4T, seed `2026`)** | — | **`17,821 / 22,147` (`UB_raw=22,508`)** | **100% (1000/1000)** | **`80.47%` `UB_ex`** (`79.18%` `UB_raw`); **`Mean Util = 77.04%`** (`max 85.12%`, GLS nâng `+5.24%` / **`+1,132` bộ** trên `847/1000` file); `P50/P90/Max = 89.12/89.12/89.16s` (`report_all1000_merged.json`) |
| **V2 / V2.5 — Layer-1 Structural + Cross-Pairs + Evo-Portfolio (`15/12`, local)** | **`125 / 126.7 / 128` (`UB_ex=170`, 10s)** | `HARD-10 @ 15s`: `L1=164/215` (`+5`), `GLS=169/215` (dù CPU throttle 2.4×; `V2_L1`/`V2_L1b` đạt `171/215` lúc không throttle) | **100% (25/25)** | Phá kỷ lục `OOD-5` (`ood_03=28`, `ood_04=50`); giảm `L_seed` `200–438 mm` trên các ca khó nhất; sẵn sàng test Kaggle `Dev-30 @ 90s` & `108s` |

### 4.2. Chi tiết trạng thái & phân tích dữ liệu `Dev-30` (`gate3_report_dev30.json`)

1. **Kết quả kiểm chứng Web Demo & `Dev-30`:**
   * **Web Demo (`https://it-hackathon-2026.vercel.app/`):** Xác nhận Web Demo hiện giới hạn 400 mảnh, khóa góc `{0°, 90°, 180°, 270°}` và lỗi đồng bộ `Open JSON file`; bám sát đặc tả đề thi chính thức và verifier Shapely độc lập (`90/90` Valid trên `Dev-30`, `15/15` Valid trên `OOD-5`).
   * **Phân bố `edges` khi dừng trên `Dev-30` (89/90 lượt không đạt $n+1$):** `min/P25/P50/P75/max = 2 / 20 / 32 / 42 / 90` (không còn nổ `104–385` cạnh). Chỉ **5/89 lượt (5.6%)** có `edges <= 8`, trong khi nhiều ca sát biên như `set_000244` (`d=4.56%`, `L=6013.0`, `e=55`) và `set_000532` (`d=5.58%`, `L=6016.8`, `e=18`) đứng ở mức `18–55` cạnh.
   * **Nhóm ca sát biên nổi bật (`delta_pct < 30%`):** `set_000244` (`4.56%`, `e=55`), `set_000532` (`5.58%`, `e=18`), `set_000825` (`11.31%`, `e=31`), `set_000309` (`21.56%`, `e=37`), `set_000479` (`25.83%`, `e=2`).
   * **Thống kê thứ tự Layer 1 (`90` lượt):** `best_port_order`: `diff_void_re` (42), `pair_void_re` (21), `diff_void_lx` (11), `diff_void_re_ldl` (4), `perturb_*` (12). `best_unb_order`: `diff_void_lx` (14), `perturb_3` (13), `pair_void_re` (13), `perturb_2` (8), `diff_void_re_ldl` (8), `width_void_ldl` (7), `perturb_1` (7).
2. **Thử nghiệm Bước 2 (13/12 — Đã bác bỏ & hoàn nguyên):**
   * Đã thử nghiệm `ruin_and_recreate_cluster` có rollback, vector đẩy tách trục AABB và tỉa 4 thứ tự Layer 1: kết quả `Dev-30` tụt xuống `507/512.3/516` (`-6.7` bộ) và ngay cả khi cô lập riêng `ruin_and_recreate_cluster` ở chặng cuối `excess <= 80 mm`, `OOD-5` vẫn tụt từ `122.7` xuống `120.7` (`-2.0` bộ) do tốn ngân sách CPU ở giai đoạn cuối.
   * **Quyết định:** Hoàn nguyên sạch về mốc **Bước 0+1** (`OOD-5 = 122/122.7/123`, `Dev-30 = 515/519.0/523`, `100%` Valid).
3. **Bước 3 — Đường cong mở rộng thời gian (`15s → 45s → 90s`, 13–14/12):**
   * **Mốc `15s` (Local, `gate3_report_dev30.json`):** `515 / 519.0 / 523` (`77.9%` avg `UB_ex`), `90/90` Valid.
   * **Mốc `45s` (Local, `gate3_report_dev30_45s.json`):** `519 / 521.7 / 525` (`+4 / +2.7 / +2` bộ vs `15s`), `90/90` Valid, `Avg Solver = 43.50s`, `Avg Verify = 0.35s`.
   * **Mốc `90s` (Kaggle CPU `--workers 1 --threads 4`, 3 seeds `2026,2027,2028`):** **`529 / 531.3 / 535`** (`79.8%` avg, `80.3%` max `UB_ex`), **`90/90` Valid**, `Avg Solver = 87.43s`, `Avg Verify = 0.10s`. Tăng **`+12.3` bộ trung bình so với `15s`** và **`+9.6` bộ trung bình so với `45s`** (`0` file tụt điểm so với `15s`, `24/30` file cho kết quả ổn định tuyệt đối cả 3 seed). Các ca ăn thêm đáng chú ý ở `90s`: `set_000825` (`11 -> 12`), `set_000283` (`14 -> 15`), `set_000132` (`14.3 -> 15`), `set_000244` (`20 -> 21`), `set_000078` (`23.3 -> 24`), `set_000215` (`25.0 -> 26.0`), `set_000453` (`16 -> 16.3`, max `17`), `set_000276` (`17 -> 17.7`, max `18`), `set_000979` (`18 -> 18.3`, max `19`), `set_000246` (`18 -> 18.3`, max `19`), `set_000532` (`20 -> 20.3`, max `21`), `set_000107` (`29.7 -> 30.3`, max `31`), `set_000329` (`32.7 -> 33.0`).
   * **Nhóm siêu sát biên còn lại tại `90s` (`delta < 10%`):** `set_000157` (`6011 mm`, `d=2.0%`), `set_000055` (`6013 mm`, `d=3.3%`), `set_000793` (`6045 mm`, `d=6.7%`).
4. **Bước 3b — Kiểm chứng tổng quát hóa `Holdout-100 @ 90s` (Kaggle, 15/12):**
   * **Tổng điểm:** **`1705 / 2116` (`80.58%` `UB_ex`, `78.94%` `UB_raw`)**, **`100/100` Valid**, `Avg Solver = 87.32s`, `Avg Verify = 0.11s` (`gate3_report_holdout100_90s.json`, `105 KB`).
   * **Tổng quát hóa:** Tỷ lệ đạt `UB_ex` trên `Holdout-100` (`80.58%`) cao hơn trung bình `Dev-30 @ 90s` (`79.77%`) `+0.81%`, chứng minh không có hiện tượng overfit `Dev-30`.
   * **3 ca thoát sớm hợp lệ do bộ lọc `L_used > 1.25 * L` (`7500 mm`):** `set_000096` (`20.76s`, `L=7617`), `set_000622` (`24.03s`, `L=7576`), `set_000948` (`42.68s`, `L=7892`) — đều là bài toán `n=6/7` có `d > 183%`.
   * **Nhóm siêu sát biên trên `Holdout-100` (`delta < 10%`):** `set_000751` (`6011 mm`, `d=1.6%`, `e=64`), `set_000342` (`6010 mm`, `d=3.3%`, `e=72`), `set_000511` (`6015 mm`, `d=6.8%`, `e=136`), `set_000095` (`6024 mm`, `d=8.4%`, `e=13`). Tương tự `Dev-30`, nhiều ca còn cách `6000 mm` chỉ `10–15 mm` nhưng kẹt với số cạnh chồng lấn cao (`e=37–136`).
5. **Hướng A — Cải tiến nút thắt cuối & kiểm định A/B (15/12):**
   * **Gate A1 (Giữ lại — [gate3_compactor.cpp](file:///c:/ITHackathon2026/own_verse_hackathon/src/gate3_compactor.cpp)):**
     - Sửa lỗi bước nhảy `excess <= 16.0` ép nhảy thẳng về `6000 mm` (hạ `min_step_eff = 1.5 mm` khi `excess <= 24 mm` và siết `max_step = max(min_step_eff, min(max_step, step) * 0.5)` khi thất bại để tránh thử lặp cùng bước nhảy).
     - Bổ sung `SharedElite` (mutex nhẹ giữa các lần restart của 4 luồng OpenMP, kéo elite khi tụt `> 2.0 mm` ở `2/3` lượt restart và giữ `1/3` nhánh riêng) + biên độ nhiễu thích nghi (`8/13/18 mm` khi `excess <= 45 mm`).
     - **Kết quả local:** `OOD-5 @ 10s` = **`126 / 126.0 / 126`** (`15/15` Valid, `Avg Solver=7.69s`, `gate3_report_ood5_a1.json`, `+3.3` bộ TB so với `122.7`); `Dev-30 @ 15s` = **`513 / 519.7 / 525`** (`90/90` Valid, `Avg Solver=14.38s`, `gate3_report_dev30_a1.json`, đã đuổi kịp/vượt mốc `45s` baseline trên 22/30 file).
   * **Gate A2 (Đã bác bỏ & hoàn nguyên):** Thử `eval_piece_pair_mtv` trong `geom_kernel.hpp` thay vector tâm AABB → `OOD-5 @ 10s` tụt về `125 / 125.3 / 126` (`gate3_report_ood5_a2.json`), giảm thông lượng `ood_02` (`-11.5%`) và `ood_03` (`-8.2%`). Đã hoàn nguyên sạch về **Gate A1**, kiểm tra build & smoke test (`ood_03 @ 3s`: `n=26`, `ok=True`), đóng gói `kaggle_bundle.zip` (`202,869` bytes, 14 file).
   * **Thí nghiệm Đòn bẩy #1 & #2a + Hạ tầng Sweep song song (15/12):**
     - **Đòn bẩy #1 (Incremental Warm-Start Seeding — bác bỏ & hoàn nguyên):** Lỗi truy cập `rot_idx=-1` trên đa giác và làm tụt `ood_01` hình tròn thuần từ `24 -> 23` do khối `n` bộ đóng cứng chèn ép seed tươi trong `active_seeds`.
     - **Đòn bẩy #2a (`±0.004 rad` khi `best_r < 3.0` + `min_step 0.75 mm` — tạm hoàn nguyên):** Lượt đo bị nhiễu do CPU máy local đột ngột throttle 3× (`evals/s` tụt `85.6M -> 28.9M`, `build.ps1` `13s -> 49s`) → hoàn nguyên sạch về **Gate A1** để không đưa mã chưa kiểm định vào bundle.
     - **Hạ tầng Sweep 1.000 file:** Đã nâng cấp [run_gate3_bench.py](file:///c:/ITHackathon2026/own_verse_hackathon/gate3/run_gate3_bench.py) thêm `--suite all1000`, `--shard k/M`, `--cleanup-out`, tạo [merge_shards.py](file:///c:/ITHackathon2026/own_verse_hackathon/gate3/merge_shards.py), kiểm thử tự động thành công (`all1000` chia `[200,200,200,200,200]`, `ood5` `1/2`+`2/2` `5/5` Valid + xóa sạch `tmp_out` + gộp chuẩn) và đóng gói lại `kaggle_bundle.zip` (`204,708` bytes, 15 file).
6. **Gate A3 — Kiểm chứng Kaggle `Dev-30 @ 90s` cho bản A1 (15/12):**
   * **Tổng điểm:** **`531 / 534.3 / 537` (`80.23%` avg, `80.63%` max `UB_ex=666`)**, **`90/90` Valid**, `Avg Solver = 87.37s`, `Avg Verify = 0.10s` (`gate3_report_dev30_a1_90s.json`).
   * **So sánh trực tiếp với Bước 3 `90s` (`529 / 531.3 / 535`):** Tăng **`+3.0` bộ trung bình (`+2 min / +2 max`)** với **`0/30` file tụt điểm**. 7 file tăng điểm trực tiếp: `set_000793` (`8.0 -> 9.0`), `set_000157` (`10.0 -> 10.3`, phá tường `6011 mm`), `set_000276` (`17.7 -> 18.0`), `set_000453` (`16.3 -> 16.7`), `set_000979` (`18.3 -> 18.7`), `set_000246` (`18.3 -> 18.7`), `set_000532` (`20.3 -> 20.7`).
   * **Độ nén `L` cải thiện mạnh trên toàn diện:** `set_000055` tụt từ `6013 -> 6002 mm` (`d=0.6%`, `e=14`), `set_000443` `6128 -> 6023 mm` (`-105 mm`), `set_000010` `6061 -> 6018 mm` (`-43 mm`), `set_000309` `6095 -> 6030 mm` (`-65 mm`), `set_000329` `6090 -> 6032 mm` (`-58 mm`), `set_000479` `6182 -> 6095 mm` (`-87 mm`).
7. **Gate A3b — Khóa kiểm chứng tổng quát hóa `Holdout-100 @ 90s` cho bản A1 (15/12):**
   * **Tổng điểm:** **`1709 / 2116` (`80.77%` `UB_ex`, `79.12%` `UB_raw`)**, **`100/100` Valid**, `Avg Solver = 87.09s`, `Avg Verify = 0.11s` (`gate3_report_holdout100_a1_90s.json`).
   * **So với trước A1 (`1705 / 2116`, `80.58%`):** Tăng ròng **`+4` bộ** (`6` file ăn thêm `+1`: `set_000095`, `set_000307`, `set_000313`, `set_000342` phá tường `6010 mm`, `set_000446`, `set_000751` phá tường `6011 mm`; `2` file dao động `-1` trên 1 seed ở sát biên: `set_000110` `6009 mm` và `set_000772` `6008 mm, e=2`).
   * **Chốt bản Final (`Gate A1`):** Thắng nhất quán trên cả `OOD-5` (`126.0`, `+3.3`), `Dev-30 @ 90s` (`534.3`, `+3.0`, `80.23%`) và `Holdout-100 @ 90s` (`1709`, `+4`, `80.77%`), `100%` Valid → **khóa bản Gate A1 để chạy Sweep 1.000 file**.
8. **Bước 4a — Full 1.000-File Train Sweep (`90s`, 5 shard Kaggle Commit, 15/12):**
   * **Báo cáo gộp chuẩn:** [report_all1000_merged.json](file:///c:/ITHackathon2026/own_verse_hackathon/gate3/report_all1000_merged.json) (`1,000/1,000` Valid — `100.0%` pass rate, 0 crash, 0 vi phạm kerf/Procrustes).
   * **Hiệu suất tổng thể:** **`17,821 / 22,147` (`80.47%` `UB_ex`, `79.18%` `UB_raw`)**; per-file `% UB_ex`: `mean 80.36%`, `median 80.49%`, `P10 76.67%`, `P90 83.87%`, `max 88.89%`.
   * **Tận dụng vải (Fabric Utilization) & Đóng góp GLS:** Layer 1 đạt `16,689` bộ (`mean util = 71.80%`, `Mean WA = 2,537,945 mm²`) → GLS nâng lên **`17,821` bộ (`+1,132` bộ / `+6.78%`, cải thiện `847/1,000` file: `593` file `+1`, `223` file `+2`, `31` file `+3`)**, đạt **`mean util = 77.04%`** (`median 77.33%`, `P90 80.12%`, `max 85.12%` trên `set_000313.json`), `Mean WA = 2,066,485 mm²` (tiết kiệm **`471,459 mm²/tấm`**).
   * **Tổng quát hóa & Mở rộng quy mô:** `Dev-30 = 80.03%` (`533/666`), `Holdout-100 = 80.77%` (`1,709/2,116`), `Rest-870 = 80.45%` (`15,579/19,365`) → đồng nhất tuyệt đối, 0 overfit. Theo quy mô `UB_ex`: `<=15` (`79.96%`), `16–25` (`80.36%`), `26–35` (`80.56%`), `36+` (`80.96%` — bài lớn nghìn mảnh còn hiệu quả hơn).
   * **Thời gian & Thông lượng:** `Solver mean = 88.44s`, `P50/P90/P99/Max = 89.12 / 89.12 / 89.14 / 89.16s` (`12` file dừng sớm `<85s`); `Verify mean = 0.110s` (`max 0.269s`); thông lượng TB `770,763 evals/s` (`P90 = 1.188M evals/s`).
9. **Vòng đột phá V2 → V2.5 (15/12 — Đánh thẳng vào nút thắt vượt `81–83%+`):**
   * **Chẩn đoán hình học trực tiếp trên bố cục Layer 1:** Phát hiện 4 lỗ hổng lớn làm phí 11–15% chiều rộng `W = 1500 mm`: (i) `min_right_edge` ép mảnh quần dài đứng dọc (`set_000132` để trống cả dải `300 mm` ở giữa chỉ đạt `37.0%`), (ii) lỗi lượng tử hóa `SKY_RES = 5.0 mm` gây phạt sai cho vị trí tiếp xúc `y1 = max_y + g`, (iii) `place_super_pair` thiếu `slide_down_pair` để hở `20.5 mm` giữa các cặp trên `set_000443`, (iv) ngưỡng `num_parts <= 16` vô hiệu hóa LDL trên rập quần `74–89` đỉnh.
   * **Thử nghiệm A/B có kỷ luật trên `Dev-10 Hard @ 15s` (baseline A1 = `L1 159 / GLS 168 / 215`):**
     - `V2.1` (`Direct-6000` 2 luồng): tụt `167/215` → bác bỏ.
     - `V2_L1` (`SKY_RES=1.0`, `query_sky_x_est`, `slide_down_pair`, `num_parts <= 40`, `wfit_*` + `horiz_*`): nhảy vọt **`L1 159 → 164` (`+5` bộ, `+2.33%`), `GLS 168 → 171` (`+3` bộ, `0/10` tụt)**; `set_000329` đạt `35/42` (`83.3%`) chỉ trong `15s`.
     - `V2_L1b` (+ **Cross-Type Pairs** khác loại + **Spoon-Nesting `(0°,0°)`**): giữ `171/215` (`1.855M evals/s`), đẩy `set_000479` lên `27/33` (`81.8%`) trong `15s` và giảm `L_final` thêm `127–268 mm` trên 8/10 ca khó nhất.
     - `V2_GLS` (Sample-and-Polish `near_w=2.5×` + `push_mode=3`): làm giảm thông lượng `-30%` → hoàn nguyên phần GLS, chỉ giữ lại **Song song hóa OpenMP Layer 1**.
     - `V2.5` (tổng hợp toàn bộ phần thắng + **Evo-Portfolio Seeding**: đột biến top-3 thứ tự gốc thành `48` nhánh con song song ở `>=30s` / `12` ở `15s`): đạt **`125 / 126.7 / 128`** trên `OOD-5 @ 10s` (`15/15` Valid, kỷ lục mới) và `L1 = 164`, `GLS = 169/215` trên `Dev-10 Hard @ 15s` dù CPU local bị giảm xung nhiệt 2.4× (`719k` vs `1.74M evals/s`), giảm `L_seed` `200–438 mm` trên hầu hết các ca khó nhất.
   * **Đóng gói mới:** Đã cập nhật [kaggle_bundle.zip](file:///c:/ITHackathon2026/own_verse_hackathon/kaggle_bundle.zip) (`V2.5`, 15 file).
10. **Kiểm chứng Kaggle `Dev-30 @ 90s` cho bản V2.5 (16/12 — Bước nhảy lịch sử):**
   * **Tổng điểm:** **`538 / 544.3 / 548` (`81.73%` avg / `82.28%` max `UB_ex=666`, `81.07%` max `UB_raw=676`)**, **`90/90` Valid (100.0%)**, `Avg Solver = 89.13s`, `Avg Verify = 0.10s` (`report_dev30_v25_90s.json`).
   * **So với Gate A1 `90s` (`531 / 534.3 / 537`, `80.23%`):** Tăng **`+10.0` bộ trung bình (`+7 min / +11 max`, `+1.50% UB_ex`)** với **`14` file thắng, `16` hòa, `0/30` tụt điểm**. Ngay cả seed tệ nhất của V2.5 (`538`) cũng vượt seed tốt nhất của A1 (`537`).
   * **Tận dụng vải thực (Shoelace) trên Dev-30:** Tăng từ `76.93%` → **`78.31%` avg (`+1.38%`, `78.71%` max)**; `Mean WA` giảm từ `2,076,691` → **`1,952,383 mm²`** (tiết kiệm **`124,308 mm²/tấm`**).
   * **Chẩn đoán 2 nút thắt mới để vươn tới `83%+`:**
     1. **Evo clone monopolization:** Trên 20 file cùng `n_max`, `L_seed` giảm TB `-222.3 mm` nhưng `L_final` chỉ giảm `-87.4 mm`, thậm chí 6 file (`set_000979`, `532`, `503`, `842`, `825`, `078`) có `L_final` xấu đi `+26..+141 mm` vì 48 con Evo của 1 họ gốc chiếm hết `active_seeds`/`ordered_seeds` (không khử trùng theo họ hình học, cộng thêm ngưỡng `+280 mm` loại mất seed `non-LDL` thoáng hơn).
     2. **Dao động biên (`10/30` file `max > min`, chênh `10` bộ `538..548`, trong đó `8/10` đạt `2/3` seeds):** cộng với `7` file sát biên `d <= 45%` (`set_000244` `6036 mm`, `set_000309` `6056 mm`, `set_000697`, `set_000494`, `set_000864`, `set_000132`, `set_000479`).
11. **Phiên bản V2.6 (16/12 — Family Diversity + Periodic `k`-Set Tiling + Live Streaming):**
   * **Cải tiến lõi trong [gate3_compactor.cpp](file:///c:/ITHackathon2026/own_verse_hackathon/src/gate3_compactor.cpp):**
     1. **Family-Diverse Evo & Seed Pool (`portfolio_family_key`):** Evo chọn tối đa `4` cha từ `4` họ hình học khác nhau; `active_seeds` lấy đại diện tốt nhất mỗi họ trước rồi mới lấp thêm (tối đa 2 bản/họ), mở trần `non-LDL` lên `+450 mm`; `ordered_seeds` đảm bảo 4 luồng GLS khởi đầu luôn chạy 4 họ hình học khác nhau (luôn có cả nhánh `LDL` và `non-LDL`). Thêm 2 nhánh nền thoáng `wfit_void_noldl` & `horiz_void_noldl`.
     2. **Periodic `k`-Set Tiling (`k = 1..4`, xoay `180°` xen kẽ):** Nén sẵn 4 viên gạch cơ sở song song 1 đợt (`~0.3s@15s`, `~1.0s@90s+`, thử đủ `horiz_*`), lát ngang bằng tìm kiếm nhị phân bước nhảy `dx_pitch` chính xác (cả tịnh tiến thuần và đảo `180°` quanh tâm tấm, bảo toàn kerf và 0 lật gương), rồi cho `gravity_slide` ổn định biên gạch và cạnh tranh như 2 họ độc lập (`family 99/100`) trong `raw_cands`.
     3. **Ổn định `ood_04` 256 đỉnh:** Giữ sàn `unb_budget >= min(rem * 0.45, 1.2s)` tránh bỏ cuộc sớm khi ngân sách còn lại ngắn.
   * **Cải tiến tiện ích [run_gate3_bench.py](file:///c:/ITHackathon2026/own_verse_hackathon/gate3/run_gate3_bench.py):** Stream & `flush=True` từng file ngay sau khi xong + lưu JSON checkpoint sau mỗi file.
   * **Kiểm chứng Local (0 warning, `100%` Exact Shapely+Procrustes Verifier, CPU local throttle ~2.5×):**
     - `OOD-5 @ 10s` (3 seeds trước tinh chỉnh): `15/15` Valid (`125/125.7/127`), `tile_alt_t3_ldl` giảm `L_seed` `ood_01` `-259 mm`, `ood_02` `-165 mm`, `ood_04` đạt `50/50.0/50`. Sau tinh chỉnh 1-wave (`seed 2026`): **`5/5` Valid (`126/170`)**, `ood_01 = 24/28`, `ood_04 = 50/77`.
     - `Dev-10 Hard @ 15s`: **`10/10` Valid**, **`L1 = 165/215 (76.74%)`** (kỷ lục Layer 1 mới), `GLS = 169/215` dù throttle `783k evals/s`.
     - Chẩn đoán `30s` (đều pass Shapely Verifier): `set_000979` đạt `L: 6443 → 6231 mm` (vượt bản V2.5 `90s` Kaggle `-278 mm`), `set_000244` xuống `L_seed = 6234 mm` nhờ `tile_t3_ldl` (`-136 mm` so với V2.5).
   * **Đóng gói sẵn sàng:** [kaggle_bundle.zip](file:///c:/ITHackathon2026/own_verse_hackathon/kaggle_bundle.zip) (`210,854` bytes, 15 file) đã kiểm chứng chứa mã V2.6 + streaming bench.
12. **Hạng mục tiếp theo (Chốt thuật toán chậm nhất 17/12 → Sweep 1.000 file & Proposal trước `20/12`):**
   * Chạy Kaggle `Dev-30 @ 108s` (3 seeds, tận dụng đúng trần thi đấu `120s`, hoặc `90s` nếu muốn so ngang từng giây với V2.5) → kiểm chứng `Holdout-100` → chạy Sweep 5 shard song song + Ablation Layer 1 + vẽ 4 hình SVG cho Proposal.

---

## 5. Nhật ký sử dụng công cụ AI (Điều 10 & Điều 32)

| Ngày | Công cụ AI | Phạm vi hỗ trợ | Ghi chú kiểm chứng |
| :--- | :--- | :--- | :--- |
| 11/12/2026 | Antigravity / Claude / Gemini | Thiết kế kiến trúc 4 tầng, EDA, Gate 0–2 (`geom_kernel.hpp`, `gate2_seeder.cpp`, verifier) | Đối chiếu parity GEOS/Shapely (`2.842e-14 mm`), pass 100% verifier |
| 12/12/2026 | Antigravity | Phát triển `gate3_compactor.cpp` (v3–v8), `make_splits.py`, `run_gate3_bench.py` | Benchmark Dev-30 v4 (`511/676`) & OOD-5 3-seed (`122.3/170`), 100% Valid |
| 13/12/2026 | Antigravity | Dọn dẹp repo, Bước 0+1, kiểm chứng Web Demo, thí nghiệm Bước 2 (hoàn nguyên), Bước 3 `Dev-30 @ 45s` & đóng gói `kaggle_bundle.zip` | `OOD-5` `122.7` (`15/15`); `Dev-30` `15s = 515/519.0/523`, `45s = 519/521.7/525` (`90/90` Valid) |
| 14/12/2026 | Antigravity | Tổng hợp & ghi nhận kết quả Kaggle `Dev-30 @ 90s` vào `PROGRESS.md` | Kaggle `Dev-30 @ 90s` (3 seeds × 4T): `529/531.3/535` (`90/90` Valid, `80.3%` max `UB_ex`) |
| 15/12/2026 | Antigravity | Phân tích `Holdout-100`; Gate A1; Full 1.000-File Sweep (`80.47%`); chẩn đoán hình học Layer 1 & xây dựng bản **V2.5** (W-quantization, `SKY_RES=1`, `slide_down_pair`, Cross-Type Pairs, Spoon-Nesting, Parallel Layer-1 + Evo-Portfolio) | Sweep A1 = `17,821/22,147` (`80.47%`, `1000/1000`); V2/V2.5 phá kỷ lục `OOD-5 = 126.7/170` (`15/15`), `HARD-10 L1 +5` bộ (`+2.33%`), `GLS 168→171/215` |
| 16/12/2026 | Antigravity | Phân tích V2.5 `Dev-30 @ 90s`; triển khai **V2.6** (Family-Diverse Evo/Seed Pool, `wfit/horiz_noldl`, Periodic `k`-Set Tiling xoay 180°, live streaming `run_gate3_bench.py`) & đóng gói `kaggle_bundle.zip` | V2.5 `Dev-30 @ 90s` = `538/544.3/548` (`81.73%` avg / `82.28%` max, `90/90` Valid); V2.6 build 0 warning, `OOD-5` `5/5` (`126/170`), `HARD-10 L1 = 165/215`, `set_000979 @ 30s` vượt V2.5 `90s` `-278 mm` |
