TRẠNG THÁI: XONG

# Stress 14 đề — nhánh m6-8do (40036d3)

- `nproc` máy cloud: 4 (chạy `--jobs 2`, nên thời gian có thể chậm hơn Kaggle/máy cá nhân).
- pytest: **88 qua / 8 bỏ qua / 0 hỏng** (169,8 s).

| file | n_ub | n A | n B | n C | t A (s) | t B (s) | t C (s) | lỗi |
|---|---|---|---|---|---|---|---|---|
| s01_circles_only | 247 | 200 | 200 | 200 | 24.88 | 25.03 | 24.38 | - |
| s02_circle_n0 | 5 | 0 | 0 | 0 | 0.51 | 0.48 | 0.48 | - |
| s03_rect_n0 | 1 | 0 | 0 | 0 | 0.5 | 0.48 | 0.43 | - |
| s04_rect_n1 | 1 | 1 | 1 | 1 | 0.52 | 0.48 | 0.5 | - |
| s05_rect_n2 | 2 | 2 | 2 | 2 | 0.52 | 0.55 | 0.43 | - |
| s06_diagonal_only | 69 | 2 | 2 | 2 | 0.51 | 0.47 | 95.13 | - |
| s07_exact_gap_strips | 10 | 9 | 9 | 9 | 0.54 | 0.55 | 0.58 | - |
| s08_poly256 | 19 | 12 | 12 | 12 | 101.74 | 103.53 | 99.21 | - |
| s09_max_types | 17 | 10 | 10 | 10 | 95.73 | 95.46 | 95.42 | - |
| s10_concave_LTU_star | 17 | 10 | 10 | 10 | 51.74 | 50.49 | 50.94 | - |
| s11_mirror_pair | 60 | 49 | 49 | 49 | 4.18 | 3.97 | 4.17 | - |
| s12_slivers_collinear | 113 | 109 | 109 | 109 | 1.76 | 1.79 | 95.23 | - |
| s13_triangle_min | 11030 | 10472 | 10472 | 10472 | 14.4 | 14.84 | 13.99 | - |
| s14_huge_plus_sand | 1 | 1 | 1 | 1 | 0.53 | 0.49 | 0.53 | - |

## Tổng

- Số lỗi (cột error / valid sai): A 0, B 0, C 0.
- Đề chậm nhất A: s08_poly256 = 101.74 s
- Đề chậm nhất B: s08_poly256 = 103.53 s
- Đề chậm nhất C: s08_poly256 = 99.21 s
- Tổng số bộ: A 10877, B 10877, C 10877.
- Đề > 100 s: A: s08_poly256 (101.74 s); B: s08_poly256 (103.53 s)

**Kết luận: ĐẠT** ngưỡng (0 lỗi, đề chậm nhất ≤ 105 s ở cả A, B, C). Lưu ý B chạm 103,5 s, sát ngưỡng 105 s.

![stress](fig/stress_m68.png)
