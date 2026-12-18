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
| Huy | *(bổ sung vai trò)* | |
| *(bổ sung thành viên)* | | |

## Bảng công việc

| # | Việc | Người làm | Hạn | Trạng thái | Ghi chú |
|---|---|---|---|---|---|
| 1 | Chốt đội đủ 3–5 người | Huy | 10/12 | 🟡 | Điền đủ tên thành viên vào bảng trên |
| 2 | Clone dataset, dựng cấu trúc repo | Huy | 09/12 | ✅ | Đã có `README.md`, `solve.py`, `solver_cpp/`, `tests/`, `results/` |
| 3 | Đọc/ghi JSON chuẩn đề thi | | 10/12 | ✅ | Tích hợp trong `solver_cpp/src/{json.hpp,shape.cpp,output.cpp}` |
| 4 | `draw_svg.py` vẽ mảnh (lật trục y) | | 10/12 | ✅ | Vẽ sơ đồ cắt + vẽ các loại mảnh (`solve.py --svg`) |
| 5 | Hình học xoay/dời từ đỉnh gốc `float64` | | 10/12 | ✅ | Trong `solver_cpp/src/{geom,shape,output}.cpp`, in 10 chữ số |
| 6 | Thử web checker `it-hackathon-2026.vercel.app` | | 19/12 | 🟡 | Cần test chéo `≤ 8°` vs `0°` và hỏi BTC wall-clock vs CPU-time |
| 7 | `verifier.py` + `checker.py` độc lập | | 11/12 | ✅ | 34 unit tests PASS + kiểm tra góc `--max-tilt 8` |
| 8 | Quản lý ngân sách thời gian dừng an toàn `< 120 s` | | 12/12 | ✅ | `max_time = 96,6 s` trên 1.000 file (`--time 100`, có thể chỉnh `108`) |
| 9 | Solver lõi GLS + khối tuần hoàn + ghép đôi (`solver_cpp`) | | 14/12 | ✅ | `v1` (`18.620`) → `v3` (`18.756`) → `v4` (`18.781` tự do góc) |
| 10 | Benchmark 1.000 file train & xuất CSV | | 18/12 | ✅ | Đã chốt `results/kaggle_spoon8_1000.csv` (1.000/1.000 file, 0 lỗi) |
| 11 | Tối ưu hình học `≤ 8°`: vi nghiêng `±8°`, lồng hốc, **Spoon-Stacking v2** | | 18/12 | ✅ | Đạt **18.893 bộ** (`+112` vs `v4`, `+70` trên 312 file cong) |
| 12 | Thành phần AI (LightGBM prior góc xoay & chọn cấu hình) | | 18/12 | ✅ | Nhúng tĩnh trong `ml_trees.inc`; có thể retrain trên bản `≤ 8°` ở P2 |
| 13 | Test dữ liệu giống đề ẩn (hình tròn, 256 đỉnh, 14 stress tests) | | 18/12 | ✅ | **14/14 PASS** qua `python scripts/reproduce.py` (cả 2 verifier) |
| 14 | Viết Hồ sơ Vòng loại (B1–B6) | | 20/12 | 🟡 | Số liệu & EDA đã sẵn tại `solver_cpp/CONTEXT_SPOON_EDA.md` |
| 15 | Public repo + chốt `AI_USAGE.md` & merge `mihu` → `main` | | 25/12 | 🟡 | Đã cập nhật `AI_USAGE.md`, chờ kiểm tra cuối & merge `main` |
| 16 | Chuẩn bị slide, kịch bản video, pitch | | 25/12 | ⬜ | |

## Quyết định của team

| Ngày | Quyết định | Lý do | Người chốt |
|---|---|---|---|
| 10/12 | Lõi solver viết bằng **C++17 không thư viện ngoài** (`solver_cpp`), dùng **GLS kiểu sparrow + ghép khối tuần hoàn + knapsack** | Cần hàng triệu phép thử va chạm/phút trong 120 s; dễ build `-static` cho mọi máy chấm | Team |
| 10/12 | **Biên an toàn khe:** `1,0001 mm` khi tìm kiếm, kiểm lại `1 + 1e-7 mm` trong `finalize()` | Đạt `0/1.000` lỗi trên cả 2 checker độc lập | Team |
| 10/12 | **AI dùng LightGBM chạy 1 lần lúc khởi động** (prior góc xoay + chọn cấu hình), nhúng mảng C++ | Không làm chậm vòng lặp nóng GLS (`~2 µs/eval`), không cần thư viện ML lúc chạy | Team |
| 12/12 | **Khóa góc canh sợi `≤ 8°`** quanh `0°/90°/180°/270°` (`--max-tilt 8`) | Đúng thực tế cắt vải công nghiệp; chỉ fallback chéo khi mảnh dài `> 1500 mm` | Team |
| 16/12 | **Spoon-Stacking + bao ngoài `slab_envelope`** cho 312 file dải cong (`conv < 0,60`) | Thay `keyhole` nặng đỉnh bằng bao lát cắt số đỉnh hằng số; tăng `+70` bộ (`70` thắng / `3` thua) | Team |

## Kết quả benchmark (1.000 file train, Kaggle, `100s/file`, 4 luồng)

| Ngày | Phiên bản | Số file | Tổng bộ (`Σn`) | `n` trung bình | Tỉ lệ dùng vải | `/ cận trừ khe` | Max góc lệch | Max thời gian | Lỗi verifier |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 12/12 | Baseline (`nesting-full`) | 1.000 | `18.620` | `18,62` | `80,46%` | `84,15%` | `≤ 45°` | ~97 s | `0` |
| 12/12 | `v3` (24 pole, `tf 0.92`) | 1.000 | `18.756` | `18,76` | `80,96%` | `84,77%` | `≤ 45°` | ~97 s | `0` |
| 14/12 | `v4` (`pool 20`, `noimp 100`) | 1.000 | `18.781` | `18,78` | `81,06%` | `84,88%` | `45,00°` *(799 file >8°)* | ~97 s | `0` |
| 16/12 | `nesting-8deg` (`≤ 8°`, chưa spoon) | 1.000 | `18.823` | `18,82` | `81,26%` | `85,07%` | **`8,00°`** | `96,6 s` | **`0`** |
| 18/12 | **`SPOON v2` (`≤ 8°`, mặc định)** | **1.000** | **`18.893`** | **`18,89`** | **`81,53%`** | **`85,39%`** | **`8,00°`** | **`96,6 s`** | **`0`** |

## Nhật ký hằng ngày

### 09/12
- Đã làm: `verifier.py` (34 test qua), `draw_svg.py`, `gen_stress.py` sinh 14 bộ test khó.
- Vướng: chưa rõ 1 lỗi khe bị trừ bộ đó hay cả bài `n = 0`.

### 10–15/12
- Đã làm: xây dựng lõi `solver_cpp` (GLS, khối tuần hoàn, ghép đôi keyhole, LightGBM prior & config, `pool_tries 20`, `noimp 100`, tăng tốc `poly_poly`); đo toàn tập Kaggle đạt `18.781` bộ (`v4`) và đo Best-of-N 40 file holdout.

### 16/12
- Đã làm: khóa góc `--max-tilt 8`, ghép cặp vi nghiêng `±8°`, lồng hốc lõm, tối ưu AABB phẳng & `row_w_`, cài khối `T+rot180`, Stage B `n+1`, `--tile-frac 0.97`; chạy toàn tập Kaggle `nesting-8deg` đạt **18.823 bộ (`+42` vs `v4`, 100% `≤ 8°`)**. Phát hiện 312 file dải cong chữ C, cài đặt **Spoon-Stacking v1 + v2** và đẩy 5 kernel `nesting-spoon-0..4`.

### 18/12
- Đã làm: chốt đủ 312/312 file `nesting-spoon`, tổng hợp **18.893 bộ (`+112` vs `v4`, `7,7σ`, `0` lỗi)** và xuất `results/kaggle_spoon8_1000.csv`, `solver_cpp/CONTEXT_SPOON_EDA.md`. Dọn gọn repo cho reviewer: tạo `README.md` gốc, `solve.py` CLI tự build, `scripts/reproduce.py`, `requirements.txt`, `.gitattributes`, vá 3 lỗi biên C++ và tách `SpoonParams`.
- Vướng: còn kiểm thử chéo web demo `it-hackathon-2026.vercel.app`, xác nhận wall-clock vs CPU-time với BTC, điền danh sách thành viên và merge `mihu` → `main`.
- Tiếp theo: hoàn thiện Hồ sơ Vòng loại (`20/12`); nếu dư thời gian, thử A/B hướng P1 (`pair + pocket` 3 mảnh cho 404 file thân quần `conv ≈ 0,83` và cỡ khối ước số `n_cur + 1`).
