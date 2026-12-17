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
- `mr2_predict.py de.json --N 10 --csv "results/mr2/p1_full1000_*.csv" --data ../ITHackathon/train --split solver_cpp/tools/mr2_split.json`: AI dự đoán u(N) và L(N) từ hình học đề không cần chạy solver (dùng GradientBoosting nếu có `scikit-learn`, tự động dùng RBF Kernel Ridge thuần NumPy khi không có `scikit-learn`; tự loại đề đầu vào khỏi tập huấn luyện để tránh rò rỉ dữ liệu). Trên 599 đề `huan_luyen` (1.360 mẫu): CV 5-fold MAE u ≈ 0,012.

## Tích hợp pipeline, mở rộng thực tế & kiểm thử (17/12)
- `solver_cpp/tools/mr2_run.py de.json out.json --sets 6 --time 12 --report r.json [--web-checker path/to/check.mjs]`: wrapper an toàn tuân thủ Luật 1 — chạy `nest --sets`, bắt buộc kiểm qua `solver_cpp/tools/checker.py`, `src/verifier.py`, kiểm định dạng web (`piece_ref`, `rotation`, `x`, `y`, lỗi cạnh song song `un()`), và `node check.mjs` nếu có trước khi ghi kết quả.
- `solver_cpp/tools/mr2_multi.py don.json out.json --time 20`: MR2 đa size (S/M/L nối khối theo T3, xử lý đủ đa giác lẫn hình tròn, kiểm hợp lệ từng khối).
- `solver_cpp/tools/mr2_defects.py de.json out.json --N 10 --seeds 1,2,3 --time 15`: MR2 tránh vùng lỗi trên vải (dời khối, xoay 180°, tách 2 khối hoặc giảm N, cập nhật đồng bộ `rotation/x/y`).
- Output của `nest` nay xuất đầy đủ `piece_ref` (`<tên file>::<A..Z,AA..>`), `rotation`, `x`, `y` tương thích web checker, kèm bảo vệ tự động tránh lỗi cạnh song song (tắt khi bật `--grain`), và luôn ghi `--report` kể cả khi `n = 0` (`infeasible`).
- Cờ tinh chỉnh MR2 bổ sung: `--stage1 F` (mặc định 0.40), `--focus-tol F` (1.02), `--shrink-init F` (MR2 mặc định 0.007), `--shrink-min F` (MR2 mặc định 0.0005), `--noimp N`, `--pool N`, `--strikes N`.
- Chạy toàn bộ test tự động: `python -m unittest tests/test_verifier.py tests/test_mr2.py -v`.
