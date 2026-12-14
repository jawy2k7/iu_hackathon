# Benchmark 1000 file trên Kaggle (kernel CPU, riêng tư)

Chạy từ **máy cá nhân** (máy cloud không có khóa Kaggle). Không đưa khóa API hay dataset vào repo:
`.kaggle_build/`, `kaggle.json`, `ITHackathon/`, `train/` đã có trong `.gitignore`.

## 0. Chuẩn bị (một lần)

1. Cài [uv](https://docs.astral.sh/uv/). Kaggle CLI chạy qua `uvx kaggle`, không cần cài cố định.
2. Tạo khóa API: kaggle.com → Settings → API → *Create New Token*, lưu vào `~/.kaggle/kaggle.json`
   rồi `chmod 600 ~/.kaggle/kaggle.json`. (Hoặc đặt biến `KAGGLE_USERNAME` và `KAGGLE_KEY`.)
3. Tài khoản Kaggle phải xác minh số điện thoại thì kernel mới bật được Internet (cần để cài Python 3.13 + numba).
4. Có dataset cạnh repo: `git clone https://github.com/miqua2308/ITHackathon.git ../ITHackathon`.

## 1. Đóng gói và đẩy kernel

```bash
export KAGGLE_USER=<tên-tài-khoản-kaggle>
export KAGGLE_DATASET=iu-nesting-bench        # tùy chọn
export KAGGLE_KERNEL=iu-nesting-bench-run     # tùy chọn
bash scripts/kaggle/make.sh                    # DRY_RUN=1 để chỉ đóng gói, xem .kaggle_build/
```

`make.sh` đóng gói code hiện tại (kể cả thay đổi chưa commit, bỏ `results/`, `document/`, `spikes/`)
cùng `../ITHackathon/train` thành `bundle.tar.gz`, tạo dataset riêng tư (hoặc phiên bản mới nếu đã có),
rồi đẩy kernel `run.py` (CPU, riêng tư, bật Internet). Tham số đổi được qua biến môi trường:
`BENCH_TIME` (mặc định 105), `BENCH_FILES` (1000), `BENCH_SOLVER_ARGS` (vd `"--tile-share 0.3"`).

`run.py` trên Kaggle: giải nén bundle, cài Python 3.13 + numba bằng `uv sync --frozen`
(lỗi thì dùng pip với Python của Kaggle), chạy `scripts/benchmark.py` với `--jobs` = số CPU,
ghi `result.tsv` (cùng cột với `results/kaggle_v1_1000x105s.tsv`), `result.csv`, `bench.log`.
1000 file × 105 s / 4 CPU ≈ 7,5 giờ (Kaggle cho tối đa 12 giờ một phiên).

## 1b. Tự đẩy bằng GitHub Actions (không cần máy cá nhân)

Workflow `.github/workflows/kaggle-bench.yml` chạy mỗi khi `scripts/kaggle/queue.txt` được push lên GitHub, ở bất kỳ nhánh nào có workflow này.
Nó đẩy kernel cho các dòng chưa có trên Kaggle. Code được chạy là commit vừa push.

- **Thêm một lần chạy:** thêm một dòng `<tên kernel> | <tham số solve.py> | <số file>` vào `queue.txt`, commit rồi push.
  Agent trên cloud làm việc này ở commit cuối, thay cho việc chờ người đẩy tay.
- **Cờ riêng của `run.py`** (viết trong cột tham số, không chuyển cho `solve.py`):
  - `--luu-luot`: ghi log từng lượt thử, nén thành `trials.tar.gz`;
  - `--nua=0` / `--nua=1`: chỉ chạy các file ở vị trí chẵn / lẻ (nửa dataset);
  - `--manh=k/m`: chỉ chạy phần thứ k trong m phần (file ở vị trí k, k+m, …), để chia 1000 đề cho m kernel;
  - `--jobs=N`: mỗi cấu hình chạy N file cùng lúc (mặc định số CPU chia số cấu hình). Dùng khi đo `solve.py --luong`:
    `--jobs=1 --cap-b --luong 3` = A một tiến trình, B ba tiến trình, vừa đủ 4 CPU;
  - `--cap-b <cờ thêm>`: **ghép cặp**, chạy song song trên cùng máy cấu hình A (cờ trước `--cap-b`, ra `result.csv`) và
    B (cờ của A + cờ sau `--cap-b`, ra `result_b.csv`), mỗi bên một nửa CPU. Dùng khi cần so hai cấu hình chênh nhỏ:
    máy Kaggle có thể nhanh gấp 2,2 lần giữa hai kernel (14/12), đủ làm lệch +0,18 bộ/đề.
- **Mỗi tên chỉ chạy một lần:** tên đã có trên Kaggle thì bỏ qua, nên các dòng cũ thừa hưởng từ nhánh khác không bị chạy lại.
- **Khi Kaggle đã đủ 5 kernel:** workflow thử lại mỗi 10 phút, tối đa 3 giờ.
  Repo riêng tư nên thời gian chờ này trừ vào quota phút GitHub Actions (gói Free có 2000 phút/tháng).
- **Cài đặt một lần:** kaggle.com → Settings → API → *Generate New Token*. Thêm token vào repo:
  Settings → Secrets and variables → Actions → *New repository secret*, tên `KAGGLE_API_TOKEN`.
- **Xem log:** tab Actions của repo. Chạy lại một lần hỏng: mở lần chạy đó → *Re-run jobs*.
- **Chạy tay cùng logic:** `TRAIN_DIR=../ITHackathon/train bash scripts/kaggle/ci_push.sh scripts/kaggle/queue.txt`

## 2. Theo dõi và tải kết quả

```bash
uvx kaggle kernels status $KAGGLE_USER/$KAGGLE_KERNEL
uvx kaggle kernels output $KAGGLE_USER/$KAGGLE_KERNEL -p /tmp/kaggle_out
cp /tmp/kaggle_out/result.tsv results/kaggle_<tên-phiên-bản>_1000x105s.tsv
```

## 3. So sánh với v1

```bash
uv run python scripts/kaggle/compare.py results/kaggle_v1_1000x105s.tsv results/kaggle_<tên-phiên-bản>_1000x105s.tsv
```

In n trung bình, tỉ lệ dùng vải, khoảng cách tới cận trên, P90/max thời gian, số lỗi, số file > 110 s,
số file hơn/hòa/kém và 5 file kém nhất.

## Thử trên máy mình trước khi đẩy

```bash
DRY_RUN=1 KAGGLE_USER=x BENCH_FILES=2 BENCH_TIME=20 bash scripts/kaggle/make.sh
mkdir -p /tmp/kin/ds /tmp/kwork && cp .kaggle_build/dataset/bundle.tar.gz /tmp/kin/ds/
KAGGLE_INPUT_DIR=/tmp/kin KAGGLE_WORK_DIR=/tmp/kwork python3 .kaggle_build/kernel/run.py
```

Lưu ý: thời gian đo trên Kaggle gồm cả lần biên dịch Numba đầu tiên (cache chưa có),
và 4 tiến trình chạy song song nên mỗi file chậm hơn chạy một mình.
