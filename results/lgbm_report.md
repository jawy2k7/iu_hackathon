TRẠNG THÁI: ĐANG LÀM

# Báo cáo thành phần AI "vai trò 1": LightGBM dự đoán số bộ (nhánh `cloud-lgbm`)

> Nhánh `cloud-lgbm` tạo từ `origin/cloud-wip`. Máy cloud 4 CPU, Python 3.13.14.

## Môi trường

- `git checkout -b cloud-lgbm origin/cloud-wip`, `uv sync` (Python 3.13.14 có sẵn; `uv python install` bị chặn mạng nhưng không cần), dataset clone vào `../ITHackathon` (1000 file). Không lỗi.
- LightGBM 4.7.0 (giấy phép **MIT**; kéo theo narwhals MIT, scipy BSD-3) nằm trong nhóm phụ thuộc **không mặc định** `train`:
  `uv sync --group train` khi cần huấn luyện. `uv sync` / `uv sync --frozen` mặc định (Kaggle, máy chấm) **không** cài LightGBM.

(đang làm tiếp: mục 1 đặc trưng)
