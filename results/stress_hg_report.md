TRẠNG THÁI: XONG

# Stress 14 đề: trước và sau bản sửa hạn giờ `_bl_scan` (nhánh m6-8do)

- `nproc` = 4, `--jobs 2`, `--time 105`, chạy lần lượt B_moi → B_cu → C_moi.
- B_cu = code `7f51de4` (chưa sửa, worktree `../cu`); B_moi / C_moi = `m6-8do` (có `50da1be`).

| File | n B_cu | s B_cu | n B_moi | s B_moi | n C_moi | s C_moi | Lỗi |
|---|---|---|---|---|---|---|---|
| s01_circles_only | 200 | 31.18 | 200 | 30.47 | 200 | 24.12 | - |
| s02_circle_n0 | 0 | 7.14 | 0 | 6.94 | 0 | 0.5 | - |
| s03_rect_n0 | 0 | 0.49 | 0 | 0.49 | 0 | 0.51 | - |
| s04_rect_n1 | 1 | 0.59 | 1 | 0.51 | 1 | 0.57 | - |
| s05_rect_n2 | 2 | 0.45 | 2 | 0.52 | 2 | 0.51 | - |
| s06_diagonal_only | 2 | 0.44 | 2 | 0.48 | 2 | 95.13 | - |
| s07_exact_gap_strips | 9 | 0.52 | 9 | 0.52 | 9 | 0.45 | - |
| **s08_poly256** | **12** | **101.81** | **12** | **95.25** | **12** | **95.21** | - |
| s09_max_types | 10 | 95.38 | 10 | 95.18 | 10 | 95.13 | - |
| s10_concave_LTU_star | 10 | 49.74 | 10 | 50.91 | 10 | 51.03 | - |
| s11_mirror_pair | 49 | 3.88 | 49 | 4.09 | 49 | 4.17 | - |
| s12_slivers_collinear | 109 | 1.69 | 109 | 1.8 | 109 | 95.26 | - |
| s13_triangle_min | 10472 | 14.25 | 10472 | 14.45 | 10472 | 14.27 | - |
| s14_huge_plus_sand | 1 | 0.49 | 1 | 0.5 | 1 | 0.45 | - |

## Tổng

| Lần | Lỗi | Chậm nhất | Số đề > 100 s |
|---|---|---|---|
| B_cu | 0 | s08_poly256, 101,81 s | 1 |
| B_moi | 0 | s08_poly256, 95,25 s | 0 |
| C_moi | 0 | s12_slivers_collinear, 95,26 s | 0 |

Số đề có n khác nhau giữa B_cu và B_moi: **0**.

## Kết luận

- Bản sửa `50da1be` đưa s08 xuống **95,25 s** (B) và **95,21 s** (C), dưới 100 s; trước sửa trên cùng máy là 101,81 s. Số bộ giữ nguyên (n = 12) ở mọi đề, không đổi n ở đề nào giữa B_cu và B_moi.
- Sau sửa, mọi đề chậm nhất đều dừng quanh hạn nội bộ ~95 s, không còn đề nào vượt 100 s.
- Lưu ý: ở C_moi, s06_diagonal_only (95,13 s) và s12_slivers_collinear (95,26 s) chạy hết hạn ~95 s (do GLS gán), trong khi B chỉ mất < 2 s. Đây là hành vi của cấu hình C, không phải lỗi; n không đổi.
- Mỗi lần chỉ đo 1 lượt nên dao động giữa các lần chạy chưa được đánh giá.

![Stress 14 đề](fig/stress_hg.png)
