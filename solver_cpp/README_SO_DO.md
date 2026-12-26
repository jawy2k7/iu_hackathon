# Lõi giác sơ đồ `solver_cpp` (`nest so-do`)

Lõi C++17 (thuần thư viện chuẩn + `pthread`, chạy offline 100%) giải bài toán giác sơ đồ 2D theo ràng buộc `{0°, 180°}`, mặc định `khe = 0`.

## 1. Môi trường & Biên dịch

- **Yêu cầu:** `g++ >= 11` (Linux / macOS / Windows MSYS2 MinGW64) hoặc `clang++` hỗ trợ C++17. Không cần thư viện bên ngoài.
- **Biên dịch chuẩn (từ thư mục gốc repo):**

```bash
sh solver_cpp/build.sh
NATIVE=1 sh solver_cpp/build.sh          # bật AVX2/FMA
NATIVE=1 PGO=1 sh solver_cpp/build.sh    # thêm PGO (g++)
```

## 2. Cách chạy CLI (`nest so-do`)

```bash
solver_cpp/bin/nest so-do <don.json> <ra.json> --time 10 --threads 4 --seed 1 --quiet
```

### JSON đầu vào (`don.json`)
- `W` *(bắt buộc)*: khổ vải (mm).
- `huong`: `"mot_chieu"` (`0°`), `"moi_bo"` (`0°/180°` theo từng bộ), hoặc `"tu_do"` (`0°/180°` theo từng chi tiết; alias `"manh_180"`).
- `khe` *(tùy chọn, mặc định `0`)*: khe cắt tối thiểu (mm, `0..20`).
- `max_L` *(tùy chọn)*: chiều dài bàn cắt tối đa (mm), xuất cờ `fits_max_L`.
- `khoa_goc` *(tùy chọn, ở chế độ `tu_do`)*: `{"<piece_id>": 0 | 180}`, hoặc đặt `"goc": 0 | 180` trong từng phần tử của `sizes[].pieces[]`.
- `locked` *(tùy chọn — Pin & Re-nest)*: mảng chi tiết đã khóa `[{"size", "set_id", "piece_id", "vertices"}]`; lõi giữ nguyên tọa độ (`drift = 0 mm`) và tự giác phần còn lại.
- `sizes`: mảng `[{"size": "S", "sets": 2, "pieces": [{"id", "quantity", "vertices"}]}]`.

### JSON đầu ra (`ra.json`)
- Gồm `length`, `W`, `density`, `fits_max_L`, `time`, và `placements` (`size`, `set_id` duy nhất toàn sơ đồ kể cả khác cỡ, `piece_id`, `vertices` giữ nguyên chiều đỉnh gốc).

## 3. Kiểm chứng

- Biên dịch `-O3 -std=c++17 -Wall -Wextra`: `0` cảnh báo.
- `17/17` ca hợp đồng & biên qua bộ kiểm vector độc lập `src/verifier.py` (`--thu-nfp 50000` `0` lệch, `Pin & Re-nest` sai lệch `0.000000000 mm` trên cả 3 chế độ, giữ chiều đỉnh CW, tọa độ âm, cao bằng khổ vải, đa giác lõm móc nhau).
- `66/66` lượt hợp lệ trên 11 bộ kiểm chuẩn (`4` luồng, `10 s`, `khe = 0`, 2 hạt giống): trung bình 10 đơn đa cỡ `mot_chieu 84.73%` | `moi_bo 86.84%` | `tu_do 87.48%` (đỉnh 1 lượt `90.40%`).
