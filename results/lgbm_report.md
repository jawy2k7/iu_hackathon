TRẠNG THÁI: ĐANG LÀM

# Báo cáo thành phần AI "vai trò 1": LightGBM dự đoán số bộ (nhánh `cloud-lgbm`)

> Nhánh `cloud-lgbm` tạo từ `origin/cloud-wip`. Máy cloud 4 CPU, Python 3.13.14.

## Môi trường

- `git checkout -b cloud-lgbm origin/cloud-wip`, `uv sync` (Python 3.13.14 có sẵn; `uv python install` bị chặn mạng nhưng không cần), dataset clone vào `../ITHackathon` (1000 file). Không lỗi.
- LightGBM 4.7.0 (giấy phép **MIT**; kéo theo narwhals MIT, scipy BSD-3) nằm trong nhóm phụ thuộc **không mặc định** `train`:
  `uv sync --group train` khi cần huấn luyện. `uv sync` / `uv sync --frozen` mặc định (Kaggle, máy chấm) **không** cài LightGBM.

## Mục 1 — Đặc trưng và dữ liệu huấn luyện

`src/features.py` (đặc trưng tĩnh, **1–5 ms/đề**, max 5,4 ms trên 1000 file) + `scripts/make_features.py` (lượt BLF xen kẽ).
Bảng: `results/features_1000.csv` (1000 dòng, chỉ số đặc trưng, không chứa đỉnh của đề).

| Đặc trưng | Ý nghĩa |
|---|---|
| `n_ub`, `ub_real`, `ub_frac` | Cận trên diện tích (khe 1,001 như solver), giá trị thực và phần lẻ |
| `n_types`, `pieces_per_set` | Số loại mảnh, số mảnh mỗi bộ |
| `set_area_frac`, `big_area_frac`, `area_ratio_max_min` | Diện tích bộ / tấm; tỉ trọng loại lớn nhất; tỉ lệ mảnh lớn nhất / nhỏ nhất |
| `max_diam_L`, `max_diam_W`, `max_minwidth_W`, `max_h0_W` | Đường kính / bề rộng nhỏ nhất / chiều cao ở góc 0°–90° của mảnh lớn nhất so với L, W |
| `convexity_wmean`, `convexity_min` | Diện tích / diện tích bao lồi (trung bình theo diện tích, nhỏ nhất) |
| `rect_wmean`, `rect_min` | Diện tích / hình chữ nhật bao nhỏ nhất ("độ vuông") |
| `aspect_wmean`, `aspect_max` | Đường kính / bề rộng nhỏ nhất (độ thon dài) |
| `verts_total`, `verts_max`, `perim_area_ratio` | Số đỉnh; chu vi / √diện tích |
| `has_circle`, `circle_area_frac` | Có hình tròn; tỉ trọng diện tích hình tròn |
| **`n_il`, `il_ratio`** (lúc chạy) | Số bộ của lượt BLF xen kẽ đầu tiên trong `solve_layout` (giữ cách tốt hơn giữa có/không ghép cặp), và `n_il / n_ub` |
| `t_il` (chỉ lưu, **không** đưa vào mô hình) | Thời gian lượt xen kẽ: phụ thuộc máy (cloud 3 tiến trình ≠ Kaggle ≠ máy chấm) nên bỏ để mô hình không đổi hành vi theo máy |

- Hiệu suất ghép cặp 180°: không đưa vào (cần chạy `best_pair` vài trăm ms/loại); `n_il` đã gói ảnh hưởng của cặp ghép.
- `n_il` cho 1000 file: chạy `prepare` + `interleave_pass` (tách từ `solve_layout`, **cùng code** solver dùng), hạn 57 s như pha BLF.
  `t_il` trung bình 7,8 s, max 19 s; tổng 1000 file ≈ 47 phút với `--jobs 3` (nproc − 1) → làm đủ 1000 file, không cần cắt.
  Có `--resume` để chạy tiếp khi bị ngắt.
- **Nhãn**: n trong `kaggle_v1_1000x105s.tsv` (bỏ dòng không `OK`). **Mục tiêu học = tỉ lệ**, chọn tự động bằng CV giữa
  `n/n_ub`, `n/n_il`, `n − n_il`. Tỉ lệ thì phân phối gần như giống nhau ở đề nhỏ và đề lớn (n từ 5 tới 40), cây hồi quy
  học tốt hơn n tuyệt đối (một lá ≈ một mức "hiệu suất" chứ không phải một con số bộ). CV chọn **`n/n_il`** (MAE thấp nhất).

## Mục 2 — Huấn luyện (`scripts/train_target.py`)

- LightGBM 4.7.0, objective L1 (nhãn là số nguyên, đo bằng MAE), **150 cây × 7 lá**, lr 0,05, `num_threads=1`, `deterministic`.
  Thử thêm 15 lá/200 cây (MAE 0,486, gần như bằng), 4 lá (0,498), 80 cây (0,499) → giữ mặc định nhỏ.
- 5-fold CV chia theo file (hoán vị seed 0), `models/folds.json` lưu tên file → fold.
- Mô hình: `models/target_lgbm.json` (huấn luyện trên cả 1000 file) và `models/target_lgbm_fold{k}.json` (bỏ fold k).
  Mỗi file JSON = `booster.dump_model()` + tên đặc trưng, loại nhãn, khoảng [min, max] của từng đặc trưng lúc huấn luyện, kết quả CV. ~340 KB/file.

### Kết quả CV (1000 file, sai số trên n, nhãn Kaggle v1)

| Cách | MAE | \|sai\| < 0,5 bộ | \|sai\| < 1 bộ | Lệch tb |
|---|---|---|---|---|
| (a) `int(0.8 * n_ub)` (hiện tại) | 0,583 | 61,6% | 61,6% | −0,225 |
| (b) `n_il` | 0,789 | 41,3% | 41,3% | −0,541 |
| LGBM, chỉ đặc trưng tĩnh (`n/n_ub`) | 0,538 | 64,8% | 86,7% | +0,065 |
| LGBM `n/n_ub` | 0,498 | 66,3% | 89,2% | +0,069 |
| **LGBM `n/n_il` (chọn)** | **0,489** | 66,0% | 88,8% | +0,087 |
| LGBM `n − n_il` | 0,498 | 64,5% | 88,3% | +0,096 |

Nhận xét: mốc (a) đã rất mạnh (n/n_ub trên Kaggle v1 rất ổn định, độ lệch chuẩn 0,049). LGBM giảm MAE ~16% và đúng trong ±1 bộ
ở 89% file thay vì 62%. Mốc (b) thấp hơn vì lượt xen kẽ chưa có pha tìm mục tiêu và GLS.

### Độ quan trọng đặc trưng (gain, mô hình đủ)

`il_ratio` 29,7% · `verts_total` 23,1% · `set_area_frac` 8,3% · `aspect_wmean` 6,3% · `ub_real` 6,3% · `n_ub` 6,0% · `ub_frac` 2,5% ·
`max_diam_L` 2,1% · còn lại ≤ 1,8% mỗi đặc trưng; `has_circle`, `circle_area_frac` 0% (train không có hình tròn).
`verts_total` quan trọng vì nó quyết định tốc độ BLF/GLS (số phần lồi) → trong 105 s, đề nhiều đỉnh đạt tỉ lệ thấp hơn.

(đang làm tiếp: mục 3–4)
