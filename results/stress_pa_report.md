TRẠNG THÁI: XONG

- Commit: `697fdf9 Phương án A: hạn giờ trong GLS, co nhiều bản sửa theo xác suất gls_p; 4 kernel Kaggle`
- nproc: 4
- Lệnh (từ thư mục gốc, tuần tự, `--data tests/stress --files 100 --time 105 --jobs 2`):
  - NEN="--portfolio on --portfolio-set =xk_mbr --no-gls --retry moi --ml-oof --goc-mbr duoi8 --gls-gan-nguon ban_sua --gls-gan-du 0.02"
  - hg25: `$NEN --gls-gan 25` → results/stress_pa_hg25.csv
  - 45nhieu: `$NEN --gls-gan 45 --gls-sua-co nhieu` → results/stress_pa_45nhieu.csv
  - 45ai: `$NEN --gls-gan 45 --gls-sua-co ai` → results/stress_pa_45ai.csv
  - 25ai: `$NEN --gls-gan 25 --gls-sua-co ai` → results/stress_pa_25ai.csv

Ô dạng `n / giây`; **đậm** = thời gian > 100 s hoặc lỗi/không hợp lệ.

| Đề | hg25 | 45nhieu | 45ai | 25ai | Lỗi |
|---|---|---|---|---|---|
| s01_circles_only | 200 / 31.46 | 200 / 23.22 | 200 / 22.64 | 200 / 22.81 | - |
| s02_circle_n0 | 0 / 7.85 | 0 / 0.42 | 0 / 0.41 | 0 / 0.49 | - |
| s03_rect_n0 | 0 / 0.47 | 0 / 0.43 | 0 / 0.42 | 0 / 0.52 | - |
| s04_rect_n1 | 1 / 0.55 | 1 / 0.44 | 1 / 0.42 | 1 / 0.54 | - |
| s05_rect_n2 | 2 / 0.59 | 2 / 0.45 | 2 / 0.44 | 2 / 0.57 | - |
| s06_diagonal_only | 2 / 95.11 | 2 / 95.18 | 2 / 95.18 | 2 / 95.17 | - |
| s07_exact_gap_strips | 9 / 0.58 | 9 / 0.47 | 9 / 0.45 | 9 / 0.51 | - |
| s08_poly256 | 12 / 95.26 | 12 / 95.24 | 12 / 95.32 | 12 / 95.26 | - |
| s09_max_types | 10 / 95.13 | 10 / 95.17 | 10 / 95.20 | 10 / 95.17 | - |
| s10_concave_LTU_star | 10 / 49.36 | 10 / 49.09 | 10 / 48.39 | 10 / 49.36 | - |
| s11_mirror_pair | 49 / 4.05 | 49 / 4.01 | 49 / 3.99 | 49 / 3.99 | - |
| s12_slivers_collinear | 109 / 95.26 | 109 / 95.18 | 109 / 95.21 | 109 / 95.23 | - |
| s13_triangle_min | 10472 / 13.78 | 10472 / 13.86 | 10472 / 13.68 | 10472 / 13.65 | - |
| s14_huge_plus_sand | 1 / 0.43 | 1 / 0.53 | 1 / 0.55 | 1 / 0.44 | - |

| Cấu hình | Tổng n | Số đề lỗi | Thời gian lớn nhất (s) | Kết luận |
|---|---|---|---|---|
| hg25 | 10877 | 0 | 95.26 | ĐẠT |
| 45nhieu | 10877 | 0 | 95.24 | ĐẠT |
| 45ai | 10877 | 0 | 95.32 | ĐẠT |
| 25ai | 10877 | 0 | 95.26 | ĐẠT |
