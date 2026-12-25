# IT Hackathon 2026: xếp mảnh rập lên tấm vải

Bài dự thi IT Hackathon 2026: xếp nhiều bộ mảnh rập (đa giác, hình tròn) nhất lên tấm vải 6000 × 1500 mm,
các mảnh cách nhau ít nhất 1 mm, được xoay góc bất kỳ nhưng không được lật.

## Cài đặt

Cần [uv](https://docs.astral.sh/uv/) để quản lý Python. Lõi solver dùng Numba, mà Numba chưa hỗ trợ
Python 3.15, nên cả đội dùng chung **Python 3.13** (ghi trong `.python-version`).

```bash
brew install uv          # hoặc xem https://docs.astral.sh/uv/getting-started/installation/
uv sync                  # tự tải Python 3.13 và cài numba, numpy vào .venv/
```

Dataset nằm ngoài repo, cạnh thư mục này:

```bash
git clone https://github.com/miqua2308/ITHackathon.git ../ITHackathon
```

## Chạy

Mọi lệnh đều chạy qua `uv run` để dùng đúng Python 3.13 và thư viện trong `.venv/`.

**Chạy một lần trước khi giải đề đầu tiên** (cần `sh` và `g++`). Bỏ qua bước này thì `solve.py` vẫn tự biên dịch lõi C++, nhưng
tốn tới 40 giây trong 2 phút của đề đầu tiên, và không có bản AVX2 nhanh hơn:

```bash
sh chuan_bi.sh
```

```bash
uv run python solve.py input.json output.json                          # giải một bộ
uv run python -m src.verifier input.json output.json --gap 1.0005      # kiểm tra lời giải
uv run python scripts/draw_svg.py input.json output.json --labels      # vẽ sơ đồ ra results/
uv run python scripts/gen_stress.py                                    # sinh bộ test khó vào tests/stress/
uv run python scripts/benchmark.py --files 20 --time 40 --jobs 5       # benchmark trên dataset train
uv run python -m unittest discover -s tests                            # chạy test
```

### Thành phần AI: dự đoán số bộ (LightGBM)

`solve.py` mặc định dùng `models/target_lgbm.json` (`--ml off` để tắt, `--ml-oof` để benchmark trung thực bằng mô hình fold
không chứa file đang giải). Lúc chạy chỉ cần Python thuần (`src/ml.py`), **không** cần LightGBM.
Huấn luyện lại (LightGBM nằm trong nhóm phụ thuộc không mặc định `train`):

```bash
uv sync --group train
uv run python scripts/make_features.py --jobs 3                       # results/features_1000.csv (~47 phút)
uv run --group train python scripts/train_target.py results/kaggle_v1_1000x105s.tsv   # ghi models/
```

Chi tiết: `results/lgbm_report.md`.

### Danh mục cấu hình BLF (portfolio) và cận trên đã chứng minh

- `--portfolio {on,off}` (mặc định `on`): sau pha BLF gốc, chạy thêm các cấu hình BLF khác (bước quét, cặp ghép, thứ tự loại mảnh;
  danh sách `PORTFOLIO` trong `src/placer.py`, chọn tay bằng `--portfolio-set khongcap,dai`) khi còn đủ giờ, luôn chừa
  `--gls-share` (0,4) thời gian cho GLS; giữ bố cục nhiều bộ nhất (bằng bộ thì dải ngắn hơn).
- `--bound-stop {on,off}` (mặc định `on`): `src/bounds.py` tính cận trên số bộ đã chứng minh; đạt cận thì dừng ngay.
- Chi tiết, số liệu, chứng minh: `results/portfolio_report.md`.

## Cấu trúc

| Đường dẫn | Nội dung |
|---|---|
| `solve.py` | Điểm vào: đọc input, chạy solver, ghi output |
| `src/` | Đọc/ghi JSON, hình học, thuật toán xếp, hẹn giờ, verifier |
| `scripts/` | Vẽ SVG, benchmark, sinh bộ test khó |
| `tests/` | Test và bộ test khó (`tests/stress/`) |
| `spikes/` | Code thử nghiệm để team chốt quyết định (ví dụ S2: Numba so với Rust) |
| `results/` | Kết quả benchmark và ảnh SVG |

## Khai báo sử dụng AI

Đội có dùng công cụ AI khi phát triển. Chi tiết từng phần ghi trong [AI_USAGE.md](AI_USAGE.md).

## Thư viện và giấy phép

- [Numba](https://numba.pydata.org/): BSD-2-Clause
- [NumPy](https://numpy.org/): BSD-3-Clause
- [LightGBM](https://github.com/microsoft/LightGBM): MIT (chỉ dùng khi huấn luyện, nhóm `train`; kéo theo SciPy BSD-3, narwhals MIT)
