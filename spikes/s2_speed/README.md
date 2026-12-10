# Thử nghiệm S2: Python + Numba hay Rust cho lõi solver?

Mục tiêu: có số liệu thật để team chốt dòng "Có viết lõi bằng C++/Numba không" trong `PROGRESS.md`.
Đây là code thử nghiệm, không phải solver. Có thể xóa sau khi team đã chốt.

## Đo cái gì

Việc tốn thời gian nhất của mọi hướng giải (Bottom-Left Fill, GLS…) là: **thử đặt một mảnh ở vị trí mới
rồi kiểm tra nó có chạm mảnh nào không**. Cả ba bản đều làm đúng việc đó trên cùng dữ liệu:

- 500 đa giác 20 đỉnh, lấy từ mảnh rập thật trong tập train;
- sơ đồ ban đầu dày, hợp lệ, nhiều mảnh cách nhau đúng ~1 mm (thả mảnh từ trên xuống như xếp gạch);
- 10.000 bước: chọn 1 mảnh, xoay ±0,15 rad, dời ±3 mm; nhận bước nếu vẫn nằm trong vải và cách mọi mảnh ≥ 1 mm.

Mỗi bước: tính 20 đỉnh mới → lọc 499 mảnh còn lại bằng bbox → với mảnh có bbox gần, kiểm tra 20 × 20 cặp cạnh
và trường hợp nằm trong nhau.

Ba bản dùng **cùng thuật toán, cùng thứ tự phép tính**, nên số bước được nhận và checksum phải gần như giống
nhau. Nếu khác nhiều là có bản bị sai, lúc đó so tốc độ không còn ý nghĩa.

| File | Nội dung |
|---|---|
| `gen_scene.py` | Sinh `scene.txt` (dữ liệu chung) từ `../../../ITHackathon/train` |
| `bench_py.py` | Bản Python: dùng Numba nếu đã cài, không thì chạy Python thuần |
| `bench_rs.rs` | Bản Rust, chỉ dùng thư viện chuẩn (không cần cargo) |

## Cách chạy

```bash
cd spikes/s2_speed
python3 gen_scene.py                     # khoảng 5 giây

# 1. Python thuần (chạy được ngay)
python3 bench_py.py --pure

# 2. Python + Numba (dùng môi trường chung của repo: Python 3.13 + numba, cài bằng `uv sync`)
uv run python bench_py.py

# 3. Rust
rustc -O -C target-cpu=native bench_rs.rs -o bench_rs
./bench_rs scene.txt
```

Cài công cụ nếu máy chưa có (cả hai đều giấy phép MIT/Apache, cài vào thư mục người dùng):
- `uv` (quản lý phiên bản Python): `brew install uv`, rồi chạy `uv sync` ở thư mục gốc repo
- Rust: `brew install rustup && rustup-init -y` hoặc xem https://rustup.rs

## Đọc kết quả và quy tắc chốt (theo báo cáo EDA, mục 6.2)

So **µs/bước khi chạy 1 luồng** và **số bước/giây khi chạy nhiều luồng**:

- Nếu Numba chậm hơn Rust **quá 5 lần**, hoặc khó chạy nhiều luồng → chọn Rust cho lõi.
- Nếu Numba chậm hơn Rust **dưới 5 lần** và đội chưa quen Rust → giữ Python + Numba.

Ngoài tốc độ, team nên cân nhắc thêm: số người trong đội viết được Rust, và thời gian còn lại tới 20/12.

## Kết quả đo (09/12/2026)

Máy: Apple M4, 10 nhân. Đo trên 100.000 bước (`gen_scene.py --steps 100000`), mỗi bản chạy 3 lần, lấy trung vị.
Đo 10.000 bước chỉ mất 0,05–0,2 s nên kết quả dao động nhiều, không dùng để kết luận.

| Bản | 1 luồng (µs/bước) | 10 luồng (bước/s) | Bước được nhận | Checksum |
|---|---|---|---|---|
| Python thuần 3.15.2 | 473 (đo 10.000 bước) | (không chạy song song được) | 6324/10000 | 1743544.104002 |
| Python 3.13 + Numba 0.68.1 | **6,16** (6,01–6,17) | **~1,08 triệu** (1,01–1,08 triệu) | 83836/100000 | 1744042.245853 |
| Rust 1.100.1 (`rustc -O`) | **4,49** (4,23–4,90) | **~1,31 triệu** (1,24–1,37 triệu) | 83836/100000 | 1744042.245853 |

- Cả ba bản cho cùng số bước được nhận và cùng checksum, nên chúng làm đúng cùng một việc.
- **Numba chậm hơn Rust khoảng 1,4 lần khi chạy 1 luồng và khoảng 1,2 lần khi chạy 10 luồng**, thấp xa ngưỡng 5 lần.
- Python thuần chậm hơn khoảng 100 lần, nên lõi solver không thể viết bằng Python thuần.
- Numba biên dịch lần đầu mất khoảng 0,85 s cho đoạn code này (tính vào 2 phút). Solver thật nhiều code hơn
  sẽ biên dịch lâu hơn; `cache=True` chỉ giúp từ lần chạy thứ hai trên cùng máy.

### Thử nghiệm này chưa đo được

- Chỉ đo **kiểm tra va chạm với mảng số đơn giản**. Solver thật cần cấu trúc dữ liệu phức tạp hơn
  (lưới không gian, danh sách đa giác số đỉnh khác nhau, hình tròn). Numba xử lý cấu trúc phức tạp kém hơn Rust,
  nên khoảng cách có thể lớn hơn 1,4 lần.
- Numba cần Python ≤ 3.13 (máy đang dùng 3.15), nên phải chạy qua `uv` hoặc một môi trường riêng.
  Cần hỏi BTC máy chấm cài sẵn gì (câu hỏi D4 số 2).
