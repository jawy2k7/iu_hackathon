# IT Hackathon 2026 — 2D Irregular Fabric Nesting Solver

Giải pháp xếp rập 2D bất quy tắc lên khổ vải `6000 × 1500 mm` (khe cắt `g ≥ 1 mm`, không lật mảnh, chỉ tính bộ đầy đủ, giới hạn `120 s/file`, **tuân thủ góc canh sợi `≤ 8°`** quanh `0°/90°/180°/270°`).

---

## 1. Kết quả chính thức (1.000 file train trên Kaggle, `100s/file`, 4 luồng)

| Phiên bản | Quy tắc `≤ 8°` | Tổng số bộ (`Σn`) | `/ cận diện tích` | `/ cận trừ khe 1mm` | Hiệu suất TB (`util`) | So với `v4` (`18.781`) | Hợp lệ |
|---|---|---:|---:|---:|---:|---|---|
| Baseline (`12/12`) | Không (`≤ 45°`) | `18.620` | `82,73%` | `84,15%` | `80,46%` | `-161 bộ` | 1.000/1.000 |
| `v4` (`14/12`) | Vi phạm (`799/1000` file) | `18.781` | `83,44%` | `84,88%` | `81,06%` | mốc `0` | 1.000/1.000 |
| `nesting-8deg` *(chưa spoon)* | **100% `≤ 8,00°`** | `18.823` | `83,63%` | `85,07%` | `81,26%` | **`+42 bộ`** (`+0,19 ± 0,06 pp`) | **1.000/1.000**, `0` lỗi |
| **`SPOON v2` (`≤ 8°`)** *(mặc định)* | **100% `≤ 8,00°`** | **`18.893`** | **`83,94%`** | **`85,39%`** | **`81,53%`** | **`+112 bộ`** (`140` thắng / `28` thua; **`+0,46 ± 0,06 pp`, `7,7σ`**) | **1.000/1.000**, `0` lỗi, `max_t = 96,6s` |

- **Báo cáo chi tiết, phân vị, EDA 1.000 file & lộ trình cải tiến:** [solver_cpp/CONTEXT_SPOON_EDA.md](solver_cpp/CONTEXT_SPOON_EDA.md)
- **Bảng kết quả đầy đủ 1.000 file:** [results/kaggle_spoon8_1000.csv](results/kaggle_spoon8_1000.csv)
- **Nhật ký thí nghiệm (đã thử / giữ / loại bỏ):** [solver_cpp/EXPERIMENTS.md](solver_cpp/EXPERIMENTS.md)

---

## 2. Tái lập & chạy nhanh dành cho Reviewer (Windows / Linux / macOS)

### Yêu cầu môi trường
- **Trình biên dịch C++17:** `g++ >= 9` (Linux/MSYS2-MinGW) hoặc `clang++` — **lõi solver không dùng bất kỳ thư viện ngoài nào**.
- **Python 3.10+** + `numpy` *(chỉ cần cho bộ kiểm định độc lập `src/verifier.py` và `solver_cpp/tools/checker.py`)*:
  ```bash
  pip install -r requirements.txt
  ```

### Kiểm chứng toàn diện chỉ bằng 1 lệnh
```bash
python scripts/reproduce.py
```
Lệnh trên tự động:
1. Biên dịch `solver_cpp/bin/nest` và `solver_cpp/bin/harness` (đa nền tảng, không cần sửa file).
2. Chạy toàn bộ **35 unit tests** cho bộ kiểm định độc lập `src/verifier.py`.
3. Chạy solver trên **14 ca stress test** (`tests/stress/s01..s14`: hình tròn, 256 đỉnh, 30 loại mảnh, hình lõm L/T/U/sao, `n = 0/1/2`, khe đúng `1 mm`, thanh chéo chỉ đặt góc `> 8°`) và kiểm định chéo bằng **cả hai checker độc lập**.

### Chạy trên một file bài toán bất kỳ (tự build nếu chưa có binary)
```bash
# Đúng cú pháp đề thi:
python solve.py input.json output.json

# Kèm kiểm định chéo 2 checker & vẽ hình SVG:
python solve.py input.json output.json --time 100 --threads 4 --max-tilt 8 --verify --svg out.svg
```

### Chạy benchmark nhiều file
```bash
python solver_cpp/tools/bench.py path/to/set_0000*.json --time 100 --jobs 2 --max-tilt 8 -- --threads 4 --max-tilt 8
```

---

## 3. Các tham số dễ dàng điều chỉnh qua CLI (không cần sửa code)

Toàn bộ tham số chạy được truyền trực tiếp qua `python solve.py` hoặc `solver_cpp/bin/nest`:

| Cờ CLI | Mặc định | Tác dụng & gợi ý điều chỉnh |
|---|---:|---|
| `--time SEC` | `100` | Ngân sách thời gian wall-clock (giây, bao gồm xuất file). Nâng `108` để dùng sát trần `120 s` của đề. |
| `--threads N` | `min(CPU, 8)` | Số luồng song song. Nếu máy chấm có nhiều lõi và tính wall-clock, tăng `8` hoặc `16`. |
| `--max-tilt DEG` | `8` | Giới hạn góc lệch tối đa quanh `0°/90°/180°/270°` (`0`: chỉ góc vuông; `90` hoặc `-1`: xoay tự do). |
| `--no-spoon` | bật | Tắt chế độ **Spoon-Stacking** (dùng để chạy A/B đối chứng trên file dải cong). |
| `--no-pairs` | bật | Tắt toàn bộ ghép cặp / ghép nhóm. |
| `--no-periodic` | bật | Tắt khối tuần hoàn (chỉ dùng khối thẳng). |
| `--no-ml` | bật | Tắt prior góc xoay & chọn cấu hình bằng LightGBM (dùng prior cố định). |
| `--tile-frac F` | `0.97` | Tỷ lệ ngân sách cho pha ghép khối (`0` = chỉ chạy pha toàn cục). |
| `--tile-mm MM` | `800` | Chiều dài khối mục tiêu (mm) khi chọn số bộ mỗi khối `k`. |
| `--paired-share F` | `0.5` *(0.75 khi có spoon)* | Tỷ lệ luồng Stage A dùng nhóm ghép thay vì mảnh đơn. |
| `--config NAME` | ML chọn | Ép cấu hình: `base`, `fine`, `coarse`, `local`, `patient`. |
| `--pool-tries N` / `--noimp N` | `20` / `100` | Tham số khám phá GLS khi kẹt cực tiểu (`nest` CLI hoặc qua `--` từ `solve.py`). |
| `--seed S` | `1` | Seed ngẫu nhiên cố định để tái lập chính xác cùng một lần chạy. |
| `--verify` / `--svg PATH` | tắt | *(Riêng `solve.py`)* Tự kiểm định chéo 2 checker và vẽ sơ đồ cắt SVG. |

---

## 4. Kiến trúc & cấu trúc thư mục

```text
├── solve.py                        # Điểm vào chính: tự build C++17 + gọi solver + kiểm định tùy chọn
├── requirements.txt                # Gói Python cho công cụ kiểm định (numpy)
├── solver_cpp/                     # Lõi solver C++17 (không thư viện ngoài lúc chạy)
│   ├── build.sh                    # Script build POSIX (Linux / Git Bash)
│   ├── README.md                   # Mô tả thuật toán chi tiết (GLS, tuần hoàn, ghép đôi, ML)
│   ├── CONTEXT_SPOON_EDA.md        # Báo cáo 1.000 file chính thức, SPOON v2, EDA & lộ trình P0–P3
│   ├── EXPERIMENTS.md              # Nhật ký toàn bộ các hướng đã thử & đo A/B
│   ├── src/                        # Mã nguồn C++17:
│   │   ├── geom.{hpp,cpp}          #   Hình học vector float64, khoảng cách đoạn–đoạn, PIP
│   │   ├── shape.{hpp,cpp}         #   Tiền xử lý: đơn giản hóa phình ngoài, pole, khóa góc <=8°, cận kerf
│   │   ├── layout.{hpp,cpp}        #   Kiểm tra va chạm chính xác, AABB phẳng, đồ thị va chạm GLS
│   │   ├── pairs.{hpp,cpp}         #   Spoon-Stacking + slab_envelope, vi nghiêng ±8°, lồng hốc lõm
│   │   ├── search.{hpp,cpp}        #   GLS kiểu sparrow: tách chồng lấn, co dải, persist, hotspot
│   │   ├── tiling.{hpp,cpp}        #   Khối tuần hoàn, siêu khối T+rot180, trượt cài đuôi, knapsack
│   │   ├── features/learned/ml_trees.inc # LightGBM nhúng trực tiếp thành mảng C++
│   │   ├── output.{hpp,cpp}        #   Chốt chặn finalize() kiểm lại hình học gốc + ghi JSON 10 chữ số
│   │   └── main.cpp                #   Điều phối 2 giai đoạn khối + pha toàn cục đa luồng
│   ├── tools/                      # checker.py (độc lập), bench.py, viz.py
│   └── ml/                         # Pipeline train LightGBM, A/B harness, Kaggle & Colab notebooks
├── src/verifier.py                 # Bộ kiểm định độc lập thứ 2 (34 unit tests trong tests/)
├── scripts/
│   ├── reproduce.py                # 1 lệnh build + 34 unit tests + 14 stress tests
│   ├── draw_svg.py                 # Vẽ sơ đồ cắt & các loại mảnh ra SVG
│   └── gen_stress.py               # Bộ sinh 14 ca test khó (tests/stress/)
├── tests/                          # Unit tests verifier & 14 ca stress test
├── results/                        # Bảng CSV benchmark (1.000 file Kaggle & 10 file laptop)
├── AI_USAGE.md                     # Khai báo đầy đủ công cụ AI theo Thể lệ
└── PROGRESS.md                     # Tiến độ, bảng quyết định & kết quả benchmark của đội
```
