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

## Vải lỗi (nhánh mr2-defects)
`python solver_cpp/tools/mr2_defects.py de.json out.json --N 10 --seeds 1,2,3 --time 15`, đề thêm khóa `"obstacles"` (đa giác hoặc hình tròn). Cách làm: xếp khối N bộ bằng `nest --sets`, dời cả khối (và thử xoay 180° cả khối) tới cửa sổ không chạm lỗi; nếu không có thì tách thành hai khối (a, N−a) mỗi khối vào một cửa sổ; nếu vẫn không thì giảm N. Hạn chế: không né lỗi bằng cách luồn từng mảnh, nên chỉ hợp với lỗi thưa và N không sát sức chứa. Ví dụ set_000000, N = 10, 3 lỗi: 2 khối (3 bộ + 7 bộ), kết thúc ở 2325 mm, 0/120 mảnh chạm lỗi (kiểm bằng hàm khoảng cách trong chính công cụ, chưa kiểm bằng thư viện ngoài).
