#!/usr/bin/env bash
# Startup script cho máy Vultr: tự cài, tự chạy benchmark, tự push kết quả lên GitHub.
# KHÔNG chạy tay file này. scripts/vultr/vultr.py thay các biến @@...@@ rồi gửi lên Vultr làm user_data.
#
# Kết quả được push lên nhánh riêng vultr/<TAG> của repo (chỉ máy Vultr ghi nhánh này):
#   results/vultr/<TAG>/status.txt   trạng thái (dang-cai / dang-chay / xong / loi), cập nhật ~10 phút/lần
#   results/vultr/<TAG>/bench.csv    CSV của scripts/benchmark.py (có --resume nên chạy lại được)
#   results/vultr/<TAG>/bench.tsv    TSV kèm theo
#   results/vultr/<TAG>/machine.txt  cấu hình CPU (lscpu) để so sánh giữa các máy
#   results/vultr/<TAG>/unittest.txt kết quả test đơn vị
#   results/vultr/<TAG>/run.log      log cài đặt + benchmark (đuôi)
set -uo pipefail

REF="@@REF@@"                 # nhánh/commit code cần đo
TAG="@@TAG@@"                 # tên lần chạy, cũng là tên nhánh kết quả vultr/<TAG>
LIST="@@LIST@@"               # danh sách file, vd results/val100_files.txt; rỗng = dùng --files
FILES="@@FILES@@"             # số file khi LIST rỗng (0 = cả 1000)
TIME="@@TIME@@"               # giây mỗi đề
JOBS="@@JOBS@@"               # số đề chạy song song
SOLVER_ARGS="@@SOLVER_ARGS@@" # tham số thêm cho solve.py
REPO="jawy2k7/iu_hackathon"
DATA_REPO="https://github.com/miqua2308/ITHackathon.git"  # dataset công khai của BTC

WORK=/root/work
OUTREL="results/vultr/$TAG"
LOG=/root/run.log
exec > >(tee -a "$LOG") 2>&1
export HOME=/root DEBIAN_FRONTEND=noninteractive

# --- khóa deploy (chỉ ghi được vào repo này), được vultr.py chèn vào lúc tạo máy
mkdir -p /root/.ssh && chmod 700 /root/.ssh
cat > /root/.ssh/id_ed25519 <<'KEY'
@@DEPLOY_KEY@@
KEY
chmod 600 /root/.ssh/id_ed25519
ssh-keyscan -t ed25519 github.com >> /root/.ssh/known_hosts 2>/dev/null

# --- repo kết quả: clone nông, mỗi lần đẩy ghi đè nhánh vultr/<TAG>
push_status() {  # $1 = trạng thái
  local dir="$WORK/push"
  [ -d "$dir/.git" ] || return 0
  mkdir -p "$dir/$OUTREL"
  echo "$1 $(date -u +%FT%TZ)" > "$dir/$OUTREL/status.txt"
  for f in bench.csv bench.tsv machine.txt unittest.txt; do
    [ -f "$WORK/repo/$OUTREL/$f" ] && cp "$WORK/repo/$OUTREL/$f" "$dir/$OUTREL/"
  done
  tail -n 300 "$LOG" > "$dir/$OUTREL/run.log"
  (cd "$dir" && git add -A "$OUTREL" && git commit -q -m "vultr $TAG: $1" && \
     git push -q -f origin "HEAD:refs/heads/vultr/$TAG") || echo "push lỗi (sẽ thử lại lần sau)"
}

fail() { echo "LỖI: $*"; push_status "loi: $*"; exit 1; }

apt-get update -q && apt-get install -y -q git build-essential curl ca-certificates || fail "apt"

mkdir -p "$WORK" && cd "$WORK" || exit 1
git clone -q --depth 1 "git@github.com:$REPO.git" push || fail "clone push (deploy key?)"
(cd push && git config user.name "vultr-bench" && git config user.email "vultr-bench@users.noreply.github.com" \
   && git checkout -q --orphan "vultr-$TAG" && git rm -rq --cached . && git clean -fdq) || fail "chuẩn bị nhánh"
push_status "dang-cai"

git clone -q "https://github.com/$REPO.git" repo && (cd repo && git checkout -q "$REF") || fail "clone code $REF"
git clone -q --depth 1 "$DATA_REPO" ITHackathon || fail "clone dataset"

cd "$WORK/repo" || exit 1
mkdir -p "$OUTREL"
{ echo "ref: $REF ($(git rev-parse HEAD))"; echo "jobs=$JOBS time=$TIME args=$SOLVER_ARGS"; lscpu; free -h; } > "$OUTREL/machine.txt"

curl -LsSf https://astral.sh/uv/install.sh | sh || fail "cài uv"
export PATH="/root/.local/bin:$PATH"
sh solver_cpp/build.sh || fail "build C++"
uv sync -q || fail "uv sync"
uv run python -m unittest discover -s tests > "$OUTREL/unittest.txt" 2>&1 || echo "unittest có lỗi, xem unittest.txt"

SEL=(--files "$FILES"); [ -n "$LIST" ] && SEL=(--list "$LIST")
push_status "dang-chay"
( while sleep 600; do push_status "dang-chay"; done ) &
TICKER=$!
uv run python scripts/benchmark.py --data "$WORK/ITHackathon/train" "${SEL[@]}" --time "$TIME" --jobs "$JOBS" \
  --solver-args="$SOLVER_ARGS" --resume --out "$OUTREL/bench.csv" --tsv "$OUTREL/bench.tsv"
RC=$?
kill "$TICKER" 2>/dev/null
if [ "$RC" -eq 0 ]; then push_status "xong"; else push_status "loi: benchmark rc=$RC"; fi
# Máy vẫn chạy (và vẫn tính tiền) cho tới khi bị XÓA bằng: python scripts/vultr/vultr.py destroy <id>
