#!/usr/bin/env bash
# Đóng gói code + dữ liệu train thành dataset Kaggle riêng tư, rồi đẩy kernel CPU chạy benchmark 1000 file.
#
# Chạy từ máy cá nhân (cần ~/.kaggle/kaggle.json hoặc KAGGLE_USERNAME/KAGGLE_KEY):
#   export KAGGLE_USER=<tên tài khoản Kaggle>
#   export KAGGLE_DATASET=iu-nesting-bench      # tên dataset (slug), tùy chọn
#   export KAGGLE_KERNEL=iu-nesting-bench-run   # tên kernel (slug), tùy chọn
#   bash scripts/kaggle/make.sh
#
# Biến tùy chọn: TRAIN_DIR (mặc định ../ITHackathon/train), BENCH_TIME (105), BENCH_FILES (1000),
#                BENCH_SOLVER_ARGS (tham số thêm cho solve.py), DRY_RUN=1 (chỉ đóng gói, không đẩy).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
: "${KAGGLE_USER:?Cần đặt KAGGLE_USER (tên tài khoản Kaggle)}"
DATASET="${KAGGLE_DATASET:-iu-nesting-bench}"
KERNEL="${KAGGLE_KERNEL:-iu-nesting-bench-run}"
TRAIN_DIR="${TRAIN_DIR:-$ROOT/../ITHackathon/train}"
BENCH_TIME="${BENCH_TIME:-105}"
BENCH_FILES="${BENCH_FILES:-1000}"
BENCH_SOLVER_ARGS="${BENCH_SOLVER_ARGS:-}"
BUILD="$ROOT/.kaggle_build"          # thư mục tạm, đã có trong .gitignore
KAGGLE="${KAGGLE_CMD:-uvx kaggle}"   # dùng uvx: không cần cài kaggle cố định

[ -d "$TRAIN_DIR" ] || { echo "Không thấy $TRAIN_DIR (git clone https://github.com/miqua2308/ITHackathon.git ../ITHackathon)"; exit 1; }
n_train=$(find "$TRAIN_DIR" -maxdepth 1 -name 'set_*.json' | wc -l)
echo "Dữ liệu train: $n_train file"

rm -rf "$BUILD"
mkdir -p "$BUILD/dataset" "$BUILD/kernel"

# 1) Dataset: một file bundle.tar.gz chứa code (đúng commit hiện tại, kể cả thay đổi chưa commit) + train/
STAGE="$BUILD/stage"
mkdir -p "$STAGE/repo"
( cd "$ROOT" && git ls-files -co --exclude-standard -z \
    | grep -zv -e '^results/' -e '^document/' -e '^spikes/' \
    | xargs -0 tar -cf - ) | tar -xf - -C "$STAGE/repo"
cp -r "$TRAIN_DIR" "$STAGE/train"
( cd "$ROOT" && git rev-parse --short HEAD 2>/dev/null || echo unknown ) > "$STAGE/REVISION"
tar -czf "$BUILD/dataset/bundle.tar.gz" -C "$STAGE" repo train REVISION
rm -rf "$STAGE"
sed -e "s/__KAGGLE_USER__/$KAGGLE_USER/g" -e "s/__DATASET_SLUG__/$DATASET/g" -e "s/__DATASET_TITLE__/$DATASET/g" \
    "$HERE/dataset-metadata.json" > "$BUILD/dataset/dataset-metadata.json"
echo "Đã đóng gói: $(du -h "$BUILD/dataset/bundle.tar.gz" | cut -f1)"

# 2) Kernel: run.py + metadata; tham số benchmark ghi vào đầu run.py (sau đó tự kiểm tra cú pháp)
{
  echo "BENCH_TIME = $BENCH_TIME"
  echo "BENCH_FILES = $BENCH_FILES"
  echo "BENCH_SOLVER_ARGS = \"$BENCH_SOLVER_ARGS\""
  cat "$HERE/run.py"
} > "$BUILD/kernel/run.py"
python3 -m py_compile "$BUILD/kernel/run.py"
sed -e "s/__KAGGLE_USER__/$KAGGLE_USER/g" -e "s/__DATASET_SLUG__/$DATASET/g" -e "s/__KERNEL_SLUG__/$KERNEL/g" \
    "$HERE/kernel-metadata.json" > "$BUILD/kernel/kernel-metadata.json"

if [ "${DRY_RUN:-0}" = "1" ]; then
  echo "DRY_RUN=1: dừng ở đây, xem $BUILD"
  exit 0
fi

# 3) Đẩy dataset (tạo mới, nếu đã có thì tạo phiên bản mới) rồi đẩy kernel
if $KAGGLE datasets status "$KAGGLE_USER/$DATASET" >/dev/null 2>&1; then
  $KAGGLE datasets version -p "$BUILD/dataset" -m "bench $(cat "$ROOT/.git/HEAD" 2>/dev/null | tail -c 9)"
else
  $KAGGLE datasets create -p "$BUILD/dataset"
fi
echo "Chờ Kaggle xử lý dataset..."
for _ in $(seq 1 60); do
  st=$($KAGGLE datasets status "$KAGGLE_USER/$DATASET" 2>/dev/null || true)
  echo "  trạng thái: $st"
  [ "$st" = "ready" ] && break
  sleep 10
done
$KAGGLE kernels push -p "$BUILD/kernel"
echo "Đã đẩy kernel. Theo dõi: $KAGGLE kernels status $KAGGLE_USER/$KERNEL"
