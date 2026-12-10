# Báo cáo chạy trên cloud (Claude Code) — nhánh `cloud-wip`

> Bản nháp, cập nhật sau mỗi mục. Máy cloud: 4 CPU (nproc = 4), Python 3.13.14, numba 0.68.1.
> Mọi số đo trước/sau trong báo cáo này đo lại trên chính máy cloud (không so trực tiếp với số Kaggle).

## Môi trường và số đo gốc

- `git checkout cloud-wip`, `uv sync` (Python 3.13.14, numba 0.68.1, numpy 2.5.5), dataset clone vào `../ITHackathon` (1000 file). Không có lỗi.
- Test gốc (`uv run python -m unittest discover -s tests`): 42 test. Lần chạy đầu (chưa có cache Numba) **1 fail**:
  `TestSolve.test_example_valid` ra n = 0, vì biên dịch Numba (~8 s) ăn hết hạn 3 s của test. Chạy lại (đã có cache): 42/42 qua.
  Đây cũng là dấu hiệu của vấn đề khởi động nguội ở mục 2.3.
- Tập đánh giá cố định: `results/eval_files.txt` = (a) 20 file trong `results/ab_v1_20x105s.csv` + (b) 20 file có n_ub − n lớn nhất trong `kaggle_v1_1000x105s.tsv` (không trùng (a)).
- `scripts/benchmark.py` thêm `--list` (danh sách file), `--tsv` (cùng cột với file Kaggle), thư mục output riêng cho mỗi lần chạy; bỏ qua `manifest.json` khi chạy trên `tests/stress`.
- `scripts/eval_summary.py`: tóm tắt CSV theo nhóm (a)/(b).
