# MR2: cho N bộ, tìm L ngắn nhất

Chạy: `solver_cpp/bin/nest input.json out.json --sets N --time 30 --report r.json`
hoặc đặt trong JSON đề: `"objective": "min_length"`, `"demands": {"sets": N}` (hoặc `"demands": N`).

`--report` ghi một dòng JSON: `status` (`ok` hoặc `infeasible` khi N bộ không vừa vải 6000 mm; khi đó
trả số bộ lớn nhất vừa), `sets`, `length` (L), `density`, `lower_bound` (cận diện tích), `leftover`
(`x0`, `length`, `width` của khúc vải tồn).
Đo nhiều đề: `python solver_cpp/tools/bench_mr2.py --data ../ITHackathon/train --ids 0-99 --N 5,10,15 --seeds 1,2 --out results/mr2_x.csv`.
Mọi output đã qua `solver_cpp/tools/checker.py`. 14 đề stress × N = 1, 3: 28/28 hợp lệ, không crash.

## Công cụ thêm (15/12)
- `solver_cpp/tools/mr2_table.py`: bảng L\*(N), u(N) cho một đề (bài c), sửa bằng T2. Ví dụ set_000000, N = 1–20, 10 s: u cao nhất 0,8485 tại N=5, u(N) răng cưa quanh 0,82–0,83. Kết quả: `results/mr2/bang_L_theo_N_set000000.csv`.
- `solver_cpp/tools/mr2_stock.py`: kho khúc tồn, gán đơn vào khúc ngắn nhất còn đủ dài (best-fit), khúc dư thành khúc tồn mới.
- Cờ `--block B` (ghép khối, mặc định tắt) và `bench_mr2.py --extra`.
