TRẠNG THÁI: XONG

# Stress 14 đề — bước 3 (AI chọn lúc chuyển BLF → GLS)

- Commit: 5bdf52e (`Bước 3: AI chọn lúc chuyển BLF -> GLS theo từng đề (--gls-chuyen ai); kernel iu-b3-ai`)
- nproc: 4
- Lệnh (chạy lần lượt, từ gốc repo): `NEN="--portfolio on --portfolio-set =xk_mbr --no-gls --retry moi --ml-oof --goc-mbr duoi8 --gls-gan 25 --gls-gan-du 0.02 --gls-gan-nguon ban_sua"`
  1. `uv run python scripts/benchmark.py --data tests/stress --files 100 --time 105 --jobs 2 --out results/stress_b3_hg25.csv --solver-args="$NEN"`
  2. `uv run python scripts/benchmark.py --data tests/stress --files 100 --time 105 --jobs 2 --out results/stress_b3_ai.csv --solver-args="$NEN --gls-chuyen ai"`

| Đề | n (hg25) | giây (hg25) | n (b3-ai) | giây (b3-ai) | Lỗi |
|---|---|---|---|---|---|
| s01_circles_only | 200 | 38.54 | 200 | 31.07 | — |
| s02_circle_n0 | 0 | 8.85 | 0 | 0.55 | — |
| s03_rect_n0 | 0 | 0.52 | 0 | 0.51 | — |
| s04_rect_n1 | 1 | 0.5 | 1 | 0.58 | — |
| s05_rect_n2 | 2 | 0.56 | 2 | 0.6 | — |
| s06_diagonal_only | 2 | 95.11 | 2 | 95.11 | — |
| s07_exact_gap_strips | 9 | 0.67 | 9 | 0.57 | — |
| s08_poly256 | 12 | 95.19 | 12 | 95.29 | — |
| s09_max_types | 10 | 95.14 | 10 | 95.15 | — |
| s10_concave_LTU_star | 10 | 65.29 | 10 | 50.45 | — |
| s11_mirror_pair | 49 | 5.12 | 49 | 5.2 | — |
| s12_slivers_collinear | 109 | 95.22 | 109 | 95.2 | — |
| s13_triangle_min | 10472 | 18.23 | 10472 | 18.61 | — |
| s14_huge_plus_sand | 1 | 0.55 | 1 | 0.55 | — |

## Tổng kết
- **hg25**: tổng n = 10877; số đề lỗi = 0; thời gian lớn nhất = 95.22 s → **ĐẠT**
- **b3-ai**: tổng n = 10877; số đề lỗi = 0; thời gian lớn nhất = 95.29 s → **ĐẠT**

Hình: `results/fig/stress_b3.png`
