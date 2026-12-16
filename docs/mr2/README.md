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

## Công cụ kế hoạch (nhánh mr2-tools)
- `mr2_cutplan.py bang.csv --N 100 --max-layers 30`: kế hoạch cắt nhiều lớp (quy hoạch động chọn sơ đồ k bộ × p lớp). Ví dụ set_000000, 100 bộ: 20 lớp sơ đồ 5 bộ = 20,12 m.
- `mr2_quote.py bang.csv --N 12 --price 85000`: báo giá nhanh, nội suy bảng, khoảng ±1%, ngoại suy có ghi rõ.
- `mr2_compose.py de.json N out.json` (LƯU Ý: lợi ích 1% là do ngân sách thời gian lớn hơn, xem EXPERIMENTS.md mục 9g; công bằng thời gian thì không khác biệt): ghép khối (T3, L(a+b) ≤ L(a)+L(b)+1,001). Chạy khối 1..K bộ, quy hoạch động chọn cách chia N, nối theo trục x. 19 ca (12 đề, N=10 và 20): L ngắn hơn trung bình 1,08% so với chạy thẳng, thắng 15/19, 19/19 hợp lệ (xem `mr2_compose_bench.py`). set_000000 N=10: 1970,8 mm so với 2042,4 mm chạy thẳng.
- `mr2_knife.py de.json out.json`: đường dao, thứ tự cắt bằng gần nhất + 2-opt. Ví dụ set_000000 N=10 (120 mảnh): chạy không tải 78,8 m → 14,7 m (−81%), chu vi cần cắt 67,2 m; 1,08 m cạnh song song cách ≤ 1,05 mm.
- `mr2_predict.py de.json --N 10 --csv "results/mr2/p1*.csv" --data ../ITHackathon/train`: AI (GradientBoosting, cần scikit-learn) dự đoán u(N) và L(N) từ hình học đề, không chạy solver. CV theo đề (5 phần): MAE 0,0124 so với 0,0174 nếu luôn dự đoán trung bình, tức tốt hơn 29%; 459 mẫu, 146 đề. Còn thô: nhiễu của số đo gốc khoảng 1%, và ví dụ set_000000 nằm trong tập huấn luyện.
