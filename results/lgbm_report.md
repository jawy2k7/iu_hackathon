TRẠNG THÁI: XONG

# Báo cáo thành phần AI "vai trò 1": LightGBM dự đoán số bộ (nhánh `cloud-lgbm`)

**Tóm tắt:** CV MAE 0,489 bộ (mốc `int(0.8·n_ub)` 0,583, `n_il` 0,789), đúng ±1 bộ 89%. 40 file: `--ml-oof` 22,55 so với `--ml off` 22,52 (3 hơn / 1 kém, trong nhiễu), lượt BLF hỏng 3,30 → 2,25/đề, 0 lỗi, max 95,7 s. Stress 14/14 không đổi, 0 lỗi. Mặc định `--ml on`. Đã sửa lỗi gói Kaggle không truyền được `--ml-oof`.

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

## Mục 3 — Gắn vào solver

### Cách solver dùng n̂ (`src/placer.py`)

- `solve_layout` được tách thành `prepare()` (dựng hình, cặp ghép, cận trên) + `interleave_pass()` (lượt BLF xen kẽ, có/không ghép cặp)
  + phần còn lại **không đổi**. Script đặc trưng gọi đúng 2 hàm này nên `n_il` lúc huấn luyện = `n_il` lúc giải.
- Sau lượt xen kẽ (đạt `best_n = n_il` bộ), solver gọi `predict(n_il, t_il)` → n̂ (số thực), rồi `ml_target`:
  - mục tiêu BLF đầu tiên = `round(n̂)` kẹp trong **[best_n + 1, n_ub]** (thay cho `max(best_n + 1, int(0.8 · n_ub))`);
  - cận `hi` của tìm nhị phân = `ceil(n̂ + 1)` (kẹp như trên) thay cho `n_ub`. Nhờ đó khi một lượt thành công, lượt sau không nhảy
    lên giữa khoảng [best+1, n_ub] (thường hỏng nặng, vd. nhắm 30 → 11 bộ), mà chỉ nhích quanh n̂. `hi` vẫn tự nới khi
    `best_n` vượt nó (luật cũ `hi = max(hi, best_n + 1)`), nên n̂ thấp không chặn được solver.
  - Mọi thứ còn lại (2 lần hỏng ở best+1 thì sang GLS, GLS + co dải) giữ nguyên → thời gian BLF tiết kiệm được tự dồn cho GLS.
- Tham số `bias` (0) và `hi_margin` (1) ghi trong JSON mô hình để chỉnh sau mà không sửa code (hiện code dùng giá trị mặc định của `ml_target`).

### Các lớp an toàn

1. `solve.py --ml off` hoặc không có mô hình → `predict = None` → đúng code cũ.
2. `make_predictor` bọc `try/except`: thiếu `models/`, JSON hỏng, thiếu `folds.json` (chế độ oof) → `None` (đã thử: xóa `models/` → log
   "không dùng được mô hình", vẫn ra 19 bộ như cũ).
3. `TargetModel.predict_n` trả `None` nếu thiếu đặc trưng, có NaN/vô cực, hoặc **bất kỳ đặc trưng nào nằm ngoài [min, max] lúc huấn luyện
   ± 10% bề rộng khoảng**. Đặc trưng hằng lúc huấn luyện (vd. `has_circle = 0`) phải đúng bằng giá trị đó → mọi đề có hình tròn đều về
   hành vi cũ. Trên 14 bộ stress: **cả 14 bộ đều rơi về hành vi cũ** (không bộ nào có dòng "ML: mục tiêu").
4. Trong `solve_layout`: lời gọi `predict` bọc `try/except`; n̂ None/NaN/vô cực → `ml_target` trả `None` → mục tiêu cũ.
   Mục tiêu luôn kẹp trong [best_n + 1, n_ub]; ML chỉ được gọi khi lượt xen kẽ đã có ≥ 1 bộ (nghiệm hợp lệ luôn có sẵn).
5. Verifier 1,0005 mm + lùi bộ lỗi ở `solve.py` giữ nguyên.
- Test (`tests/test_ml.py`, 8 test): cây viết tay, NaN/thiếu/ngoài khoảng → None, `ml_target` kẹp đúng, file mô hình thiếu/hỏng → None,
  `predict` ném lỗi / NaN / None / 1e9 / −5 → solver vẫn ra nghiệm hợp lệ n > 0, **`src/ml.py` khớp `booster.predict` tới 1e-9**
  (bỏ qua nếu chưa cài lightgbm), dự đoán mô hình thật **0,2 ms** (< 10 ms), đặc trưng tĩnh < 50 ms kể cả 256 đỉnh/30 loại/hình tròn.

### Cờ `solve.py`

- `--ml {on,off}`: mặc định **`on`** (theo kết quả mục 4).
- `--ml-oof`: tra `models/folds.json` theo tên file input (vd. `set_000123`) → dùng `models/target_lgbm_fold{k}.json` (mô hình không thấy file này).
  File không có trong `folds.json` (đề ngoài tập train) → mô hình đủ (không có rò rỉ).

## Mục 4 — Đánh giá trên máy cloud

40 file `results/eval_files.txt`, `--time 105`, `--jobs 3`, cùng máy, chạy lần lượt (không chồng nhau). CSV: `results/eval40_mloff.csv`,
`eval40_mloof.csv`, `eval40_mlon.csv`; log `--verbose` thống kê bằng `scripts/log_stats.py`.

| Cấu hình | Nhóm | n tb | Tỉ lệ vải | P90 (s) | Max (s) | Lỗi verifier |
|---|---|---|---|---|---|---|
| `--ml off` (= cloud-wip) | (a) | 18,45 | 0,7657 | 95,4 | 95,5 | 0 |
| | (b) | 26,60 | 0,7590 | 95,4 | 95,6 | 0 |
| | tất cả | 22,52 | 0,7623 | 95,4 | 95,6 | 0 |
| **`--ml-oof`** (trung thực) | (a) | 18,40 | 0,7646 | 95,4 | 95,4 | 0 |
| | (b) | 26,70 | 0,7622 | 95,4 | 95,7 | 0 |
| | tất cả | **22,55** | 0,7634 | 95,4 | 95,7 | 0 |
| `--ml on` (mô hình đủ, có rò rỉ) | (a) | 18,45 | 0,7660 | 95,3 | 95,4 | 0 |
| | (b) | 26,70 | 0,7622 | 95,3 | 95,4 | 0 |
| | tất cả | 22,57 | 0,7641 | 95,3 | 95,4 | 0 |

| Cấu hình | Hơn / kém so với off | Lượt BLF tb | **Lượt BLF hỏng tb** | Thời gian còn cho GLS tb | Bộ GLS thêm tb |
|---|---|---|---|---|---|
| `--ml off` | — | 4,00 | 3,30 | 74,9 s | 0,35 |
| `--ml-oof` | 3 / 1 | 2,95 | **2,25** | 78,0 s | 0,38 |
| `--ml on` | 3 / 1 | 3,00 | 2,25 | 79,1 s | 0,40 |

File khác nhau (off / oof / on): set_000000 29/27/28, set_000950 22/23/23, set_000181 21/22/22, set_000068 26/27/27.
(Bản `cloud-wip` trước đó, `eval40_exp1b.csv`, đo 22,60 trên cùng 40 file: chênh 0,08 với lần `off` này chỉ là nhiễu.)

**Đọc kết quả:** mô hình làm đúng việc của nó — **bớt 1,05 lượt BLF hỏng mỗi đề (−32%)** và trả thêm ~3 s cho GLS. Nhưng mức tăng
n (+0,03 bộ/file với oof) **nằm trong nhiễu ±1 bộ/file** (xem cloud_report.md), nên chưa thể nói là tăng thật. Lý do: pha BLF chỉ
chiếm ~15–25 s (mỗi lượt 2–4 s) và mốc cũ `int(0.8 · n_ub)` đã trùng `round(n̂)` ở phần lớn file; phần lợi chủ yếu đến từ cận `hi`.

### Stress (14 bộ, `--ml on`, 105 s, `results/stress_mlon.csv`)

Verifier `--gap 1.0005`: **0 lỗi ở cả 14 bộ**. n giống hệt bản cloud-wip (`stress_exp1b.csv`): s01 200, s02 0, s03 0, s04 1, s05 2, s06 2,
s07 9, s08 11, s09 11, s10 10, s11 50, s12 110, s13 10472, s14 1. Max thời gian 95,7 s. Cả 14 bộ đều rơi về hành vi cũ (ngoài khoảng huấn luyện).

### Quyết định mặc định

Điều kiện: `--ml-oof` n tb ≥ gốc (22,55 ≥ 22,52 ✔), 0 lỗi verifier ✔, không file > 110 s (max 95,7 s ✔), stress không kém ✔
→ **`ML_DEFAULT = "on"`** trong `solve.py`. Lưu ý trung thực: phần tăng n là nhỏ, trong mức nhiễu; lợi ích chắc chắn đo được là ít lượt
BLF hỏng hơn. Benchmark Kaggle 1000 file với `--ml-oof` sẽ cho câu trả lời có ý nghĩa thống kê (so với `kaggle_v1`/bản cloud-wip).

### Kiểm tra khác

- `uv run python -m unittest discover -s tests`: **51 test, 0 fail** (thêm 8 test mới; cả khi có `--group train`).
- `DRY_RUN=1 KAGGLE_USER=test bash scripts/kaggle/make.sh`: đóng gói được (3,5 MB), bundle có `repo/models/` (6 JSON + `folds.json`), `src/ml.py`, `src/features.py`.
- **Lỗi đã sửa:** `run.py` cũ truyền `["--solver-args", BENCH_SOLVER_ARGS]` → argparse của `benchmark.py` hiểu `--ml-oof` là cờ riêng và báo
  "expected one argument" (kernel sẽ chết ngay). Nay truyền `--solver-args=--ml-oof`. Đã kiểm tra bản `run.py` trong gói có `BENCH_SOLVER_ARGS = "--ml-oof"`.
- `uv export --frozen` (mặc định) không có lightgbm; `--group train` có.

## Lệnh chạy lại

```bash
git fetch origin cloud-lgbm && git checkout cloud-lgbm
uv sync --group train                                                     # chỉ cần khi huấn luyện
uv run python scripts/make_features.py --jobs 3                          # (nếu đổi solver/đặc trưng) ~47 phút, có --resume
uv run --group train python scripts/train_target.py results/kaggle_NEW_1000x105s.tsv     # một lệnh: CV + ghi models/
# nhiều TSV: nhãn = trung bình n
uv run --group train python scripts/train_target.py results/a.tsv results/b.tsv
```

Benchmark Kaggle 1000 file (trung thực, mô hình theo fold):

```bash
KAGGLE_USER=... KAGGLE_DATASET=iu-nesting-bench-lgbm KAGGLE_KERNEL=iu-nesting-bench-lgbm-run BENCH_SOLVER_ARGS="--ml-oof" bash scripts/kaggle/make.sh
```

Đánh giá 40 file trên máy cá nhân: `uv run python scripts/benchmark.py --list results/eval_files.txt --time 105 --jobs 3 --out results/eval40_X.csv --solver-args="--ml-oof --verbose"`
rồi `uv run python scripts/eval_summary.py results/eval40_X.csv` và `uv run python scripts/log_stats.py results/outputs/eval40_X`.
(Giá trị `--solver-args` bắt đầu bằng `--` phải viết liền dấu `=`.)

## Đoạn mô tả thành phần AI cho hồ sơ vòng loại (~150 chữ)

> Thành phần AI của đội là một mô hình LightGBM (giấy phép MIT) **dự đoán số bộ mà bộ xếp sẽ đạt được** cho từng đề, không tự xếp mảnh.
> Đầu vào là 25 đặc trưng hình học rẻ (cận trên diện tích, độ lồi, độ thon, số đỉnh, kích thước mảnh lớn nhất…) cộng số bộ của lượt
> xếp xen kẽ đầu tiên; mô hình học tỉ lệ n / n_xen_kẽ trên 1000 đề huấn luyện, nhãn lấy từ benchmark 105 giây. Dự đoán dùng để chọn
> mục tiêu cho pha tìm kiếm BLF, giảm các lượt nhắm sai và dồn thời gian cho pha tối ưu cục bộ. Đánh giá bằng 5-fold cross-validation
> chia theo đề: MAE 0,49 bộ (công thức cũ 0,58), đúng trong ±1 bộ ở 89% đề; trên 40 đề, số lượt BLF hỏng giảm 32%. Mô hình chạy bằng
> Python thuần (0,2 ms). An toàn: thiếu mô hình, lỗi, giá trị NaN hay đặc trưng ngoài vùng đã học đều tự quay về thuật toán gốc; nghiệm
> luôn được kiểm tra hình học trước khi xuất.

## Hạn chế và bước tiếp

- **Nhãn từ Kaggle v1** (code cũ, máy chậm hơn): trên cloud solver đạt cao hơn nhãn (n_il đôi khi đã ≥ nhãn) → n̂ hơi thấp; lớp kẹp
  [best_n + 1, n_ub] che được, nhưng nên **huấn luyện lại bằng TSV Kaggle của chính code `cloud-lgbm`** (chạy `--ml off` hoặc `--ml-oof`, cùng định dạng).
- Lợi ích n nhỏ vì BLF chỉ chiếm ~20% thời gian; cải thiện lớn hơn phải nằm ở GLS (quyết định đang chờ team, cloud_report.md).
- `verts_total` quan trọng → mô hình học cả "tốc độ máy" ẩn trong nhãn; trên máy chấm nhanh/chậm hơn, n̂ lệch theo. Có kẹp nên không nguy hiểm.
- Lượt hỏng ở best+1 vẫn nhảy lên `(best+1+hi)//2`; với hi = n̂+1 thì ít tốn hơn trước, nhưng có thể thử "hỏng ở best+1 → không nhắm cao hơn".
- Đề ẩn có hình tròn / nhiều loại / 256 đỉnh: hiện luôn về hành vi cũ (đúng thiết kế an toàn, nhưng không được lợi).
- **Vai trò 2 (đề xuất):** dùng cùng bảng đặc trưng để chọn cấu hình theo đề (bật/tắt ghép cặp, `tile_share`, dung sai rút gọn, tỉ lệ BLF/GLS) —
  dữ liệu đã có một phần (`kaggle_tile_1000x105s.tsv` so với `kaggle_v1`): bài toán phân loại "cấu hình nào thắng".
  Hoặc dự đoán **khoảng tin cậy** (hồi quy phân vị 10%/90%) để đặt `hi` theo độ chắc chắn.

## Gợi ý cho AI_USAGE.md (bảng "Nhật ký sử dụng")

```
| 10/12/2026 | src/features.py, scripts/make_features.py, results/features_1000.csv | Claude Code trên cloud | Sinh toàn bộ | Đặc trưng hình học của đề + số bộ lượt BLF xen kẽ cho 1000 file train | |
| 10/12/2026 | scripts/train_target.py, models/ (target_lgbm*.json, folds.json), pyproject.toml (nhóm train) | Claude Code trên cloud | Sinh toàn bộ | Huấn luyện LightGBM dự đoán số bộ, 5-fold CV theo file, xuất JSON | |
| 10/12/2026 | src/ml.py, tests/test_ml.py | Claude Code trên cloud | Sinh toàn bộ | Dự đoán bằng Python thuần từ JSON LightGBM, các lớp an toàn, test khớp booster.predict | |
| 10/12/2026 | src/placer.py (prepare, interleave_pass, ml_target), solve.py (--ml, --ml-oof) | Claude Code trên cloud | Sinh toàn bộ | Pha BLF nhắm quanh n̂ thay cho 0,8 × cận trên; quay về hành vi cũ khi có lỗi | |
| 10/12/2026 | scripts/kaggle/run.py, scripts/benchmark.py, scripts/log_stats.py | Claude Code trên cloud | Sinh một phần | Sửa truyền BENCH_SOLVER_ARGS dạng --solver-args=...; thống kê lượt BLF hỏng từ log | |
| 10/12/2026 | results/lgbm_report.md, README.md | Claude Code trên cloud | Sinh toàn bộ | Báo cáo đánh giá thành phần AI vai trò 1 | |
```

## Gợi ý cho PROGRESS.md

- **Bảng công việc:** việc thành phần AI (vai trò 1: dự đoán số bộ) ⬜/🟡 → 🟡 (code + mô hình xong, chờ benchmark Kaggle 1000 file `--ml-oof` để chuyển ✅).
  Việc 10 (benchmark): ghi chú thêm "đã sửa run.py truyền --solver-args=...".
- **Nhật ký hằng ngày — 10/12:**
  - Đã làm: (cloud) đặc trưng 1000 file + LightGBM dự đoán n (CV MAE 0,49 so với 0,58 của 0,8·n_ub); gắn vào solver với 4 lớp an toàn;
    40 file: n tb 22,52 → 22,55 (oof), lượt BLF hỏng −32%, 0 lỗi; stress không đổi; mặc định --ml on.
  - Vướng: mức tăng n nằm trong nhiễu; nhãn lấy từ code cũ trên Kaggle.
  - Ngày mai: chạy Kaggle 1000 file với --ml-oof, huấn luyện lại bằng TSV mới; bàn vai trò 2 (chọn cấu hình theo đề).
- **Kết quả benchmark (thêm dòng):**
  - `| 10/12/2026 | cloud-lgbm --ml-oof (105 s, cloud 4 CPU, 3 luồng) | 40 | 22,55 (--ml off cùng máy 22,52) | 76,3% | 95,7 s | 0 |`
- **Quyết định của team (gợi ý ghi):** "Thành phần AI vai trò 1 = LightGBM dự đoán n, mặc định bật, chỉ dùng lúc huấn luyện; runtime Python thuần."
