#!/usr/bin/env bash
# Đẩy kernel benchmark Kaggle cho mọi dòng trong hàng đợi chưa có trên Kaggle.
# Dùng trong GitHub Actions (.github/workflows/kaggle-bench.yml); chạy tay trên máy cá nhân cũng được:
#   TRAIN_DIR=../ITHackathon/train bash scripts/kaggle/ci_push.sh scripts/kaggle/queue.txt
#
# Xác thực Kaggle: biến KAGGLE_API_TOKEN (GitHub secret) hoặc đăng nhập sẵn trên máy.
# Biến tùy chọn: KAGGLE_USER (mặc định lấy từ tài khoản đang đăng nhập),
#                KAGGLE_SLOT_WAIT_MIN (chờ slot Kaggle tối đa bao nhiêu phút, mặc định 180),
#                KAGGLE_RETRY_SEC (giãn cách giữa hai lần thử, mặc định 600).
set -euo pipefail

QUEUE="${1:?Cần đường dẫn file hàng đợi, vd. scripts/kaggle/queue.txt}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
BUILD="$ROOT/.kaggle_build"
# kaggle 2.2.5 dùng module six mà không khai báo phụ thuộc: cài mới (vd. trên GitHub Actions) sẽ lỗi nếu thiếu --with six
KAGGLE="${KAGGLE_CMD:-uvx --with six kaggle}"
export KAGGLE_CMD="$KAGGLE"   # make.sh dùng cùng lệnh
WAIT_MIN="${KAGGLE_SLOT_WAIT_MIN:-180}"
RETRY_SEC="${KAGGLE_RETRY_SEC:-600}"   # giãn cách giữa hai lần thử đẩy kernel

trim() { local s="$1"; s="${s#"${s%%[![:space:]]*}"}"; s="${s%"${s##*[![:space:]]}"}"; printf '%s' "$s"; }

entries=()
while IFS= read -r line || [ -n "$line" ]; do
  line="$(trim "${line%%#*}")"
  [ -n "$line" ] && entries+=("$line")
done < "$QUEUE"
if [ ${#entries[@]} -eq 0 ]; then echo "Hàng đợi trống, không có gì để đẩy."; exit 0; fi

if [ -z "${KAGGLE_USER:-}" ]; then
  KAGGLE_USER="$(uvx --with six --from kaggle python -c "from kaggle import api; print(api.config_values.get('username') or '')" 2>/dev/null | tail -1 || true)"
fi
[ -n "$KAGGLE_USER" ] || { echo "Không xác thực được Kaggle: thêm secret KAGGLE_API_TOKEN cho repo (Settings → Secrets and variables → Actions)."; exit 1; }
export KAGGLE_USER
# gọi API thật một lần: đăng nhập hỏng thì Kaggle trả "denied" cho mọi kernel, dễ bị hiểu nhầm là kernel chưa có
if ! auth_out="$($KAGGLE kernels list --mine --page-size 1 2>&1)"; then
  echo "Đăng nhập Kaggle không dùng được (kiểm tra secret KAGGLE_API_TOKEN):"; echo "$auth_out" | tail -5; exit 1
fi
echo "Tài khoản Kaggle: $KAGGLE_USER (đăng nhập OK)"

# In ra "exists" hoặc "missing". Lỗi mạng hay bị giới hạn tần suất (429) thì thử lại; không bao giờ đoán bừa là "missing",
# vì đẩy nhầm lên một kernel đã có sẽ tạo phiên bản mới và che mất kết quả cũ.
kernel_state() {
  local out
  for _ in 1 2 3 4 5; do
    if out="$($KAGGLE kernels status "$KAGGLE_USER/$1" 2>&1)"; then echo exists; return 0; fi
    case "$out" in *denied*|*"not found"*|*"Not Found"*|*404*) echo missing; return 0 ;; esac
    sleep 30
  done
  echo "Không kiểm tra được kernel $1: $out" >&2
  return 1
}

push_one() {
  local slug="$1" args="$2" files="$3" ds="$1-ds" out st deadline
  echo "== $slug: dataset $ds, $files file, tham số solve.py: '${args}'"
  KAGGLE_DATASET="$ds" KAGGLE_KERNEL="$slug" BENCH_FILES="$files" BENCH_SOLVER_ARGS="$args" DRY_RUN=1 \
    bash "$HERE/make.sh"

  if $KAGGLE datasets status "$KAGGLE_USER/$ds" >/dev/null 2>&1; then
    $KAGGLE datasets version -p "$BUILD/dataset" -m "ci $(git -C "$ROOT" rev-parse --short HEAD)" \
      || { echo "Lỗi tạo phiên bản dataset $ds."; return 1; }
  else
    $KAGGLE datasets create -p "$BUILD/dataset" || { echo "Lỗi tạo dataset $ds."; return 1; }
  fi
  st=""
  for _ in $(seq 1 60); do
    st="$($KAGGLE datasets status "$KAGGLE_USER/$ds" 2>/dev/null || true)"
    [ "$st" = "ready" ] && break
    sleep 10
  done
  [ "$st" = "ready" ] || { echo "Dataset $ds chưa sẵn sàng sau 10 phút (trạng thái: '$st')."; return 1; }

  deadline=$((SECONDS + WAIT_MIN * 60))
  while :; do
    out="$($KAGGLE kernels push -p "$BUILD/kernel" 2>&1 || true)"
    echo "$out" | tail -2
    case "$out" in
      *"successfully pushed"*) echo "Đã đẩy: https://www.kaggle.com/code/$KAGGLE_USER/$slug"; return 0 ;;
      *"Maximum batch"*|*429*|*"Too Many"*) ;;
      *) echo "Lỗi khi đẩy kernel $slug."; return 1 ;;
    esac
    if [ "$SECONDS" -ge "$deadline" ]; then echo "Chờ slot Kaggle quá $WAIT_MIN phút, bỏ $slug."; return 1; fi
    echo "Kaggle đang đủ 5 kernel hoặc giới hạn tần suất; thử lại sau $((RETRY_SEC / 60)) phút."
    sleep "$RETRY_SEC"
  done
}

fail=0
for e in "${entries[@]}"; do
  IFS='|' read -r slug args files <<< "$e"
  slug="$(trim "$slug")"; args="$(trim "${args:-}")"; files="$(trim "${files:-}")"; files="${files:-1000}"
  if ! [[ $slug =~ ^[a-z0-9][a-z0-9-]{4,39}$ ]]; then echo "Bỏ dòng '$e': tên kernel không hợp lệ."; fail=1; continue; fi
  # tham số được chèn vào run.py giữa hai dấu nháy kép: chỉ cho ký tự an toàn
  if ! [[ $args =~ ^[A-Za-z0-9\ ._,=:/+-]*$ ]]; then echo "Bỏ dòng '$e': tham số có ký tự lạ."; fail=1; continue; fi
  if ! [[ $files =~ ^[0-9]+$ ]]; then echo "Bỏ dòng '$e': số file không hợp lệ."; fail=1; continue; fi
  state="$(kernel_state "$slug")" || { fail=1; continue; }
  if [ "$state" = exists ]; then echo "Bỏ qua $slug: đã có trên Kaggle."; continue; fi
  push_one "$slug" "$args" "$files" || fail=1
done
exit "$fail"
