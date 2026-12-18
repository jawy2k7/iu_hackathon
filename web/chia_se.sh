#!/usr/bin/env sh
# Chia sẻ web demo qua Internet bằng Cloudflare Quick Tunnel: link tạm https://….trycloudflare.com,
# solver vẫn chạy trên máy này. Máy phải bật suốt; Ctrl+C là tắt link và server.
#
# Dùng (từ thư mục repo):
#   sh web/chia_se.sh                      # tự sinh mật khẩu ngẫu nhiên
#   MAT_KHAU_DEMO='mat-khau-cua-ban' sh web/chia_se.sh
# Tùy chọn: PORT=8765  HANG_DOI=3 (số lần chạy chờ/chạy cùng lúc tối đa)
# Cần: brew install cloudflared
set -eu
cd "$(dirname "$0")/.."

if ! command -v cloudflared >/dev/null 2>&1; then
  echo "Chưa có cloudflared. Cài bằng: brew install cloudflared" >&2
  exit 1
fi
PORT="${PORT:-8765}"
HANG_DOI="${HANG_DOI:-3}"
if [ -z "${MAT_KHAU_DEMO:-}" ]; then
  MAT_KHAU_DEMO=$(LC_ALL=C tr -dc 'abcdefghjkmnpqrstuvwxyz23456789' </dev/urandom | head -c 10)
fi
export MAT_KHAU_DEMO
LOG_TUNNEL="$(mktemp -t chia_se_tunnel)"

# Server chỉ nghe trên 127.0.0.1: người ngoài chỉ vào được qua đường hầm (có mật khẩu)
env -u VIRTUAL_ENV uv run python web/server.py --port "$PORT" --hang-doi "$HANG_DOI" &
SERVER=$!
cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$PORT" >"$LOG_TUNNEL" 2>&1 &
TUNNEL=$!
caffeinate -dims -w "$TUNNEL" &   # giữ máy không ngủ khi link còn mở

don_dep() {
  kill "$TUNNEL" 2>/dev/null || true
  pkill -P "$SERVER" 2>/dev/null || true   # tiến trình python do uv run tạo
  kill "$SERVER" 2>/dev/null || true
  rm -f "$LOG_TUNNEL"
}
trap don_dep EXIT
trap 'exit 0' INT TERM

LINK=""
i=0
while [ -z "$LINK" ] && [ "$i" -lt 60 ]; do
  sleep 1
  i=$((i + 1))
  LINK=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$LOG_TUNNEL" | head -n 1 || true)
  kill -0 "$TUNNEL" 2>/dev/null || break
done
if [ -z "$LINK" ]; then
  echo "Không tạo được đường hầm. Log cloudflared:" >&2
  cat "$LOG_TUNNEL" >&2
  exit 1
fi
echo "Đã có link, đang chờ Cloudflare nối đường hầm (mạng có DNS chậm có thể mất tới 1 phút)..."
i=0
while ! grep -q "Registered tunnel connection" "$LOG_TUNNEL" && [ "$i" -lt 90 ]; do
  sleep 1
  i=$((i + 1))
done
grep -q "Registered tunnel connection" "$LOG_TUNNEL" || echo "Cảnh báo: chưa thấy đường hầm nối xong, link có thể chưa vào được." >&2

echo
echo "=============================================================="
echo " Link chia sẻ : $LINK"
echo " Mật khẩu     : $MAT_KHAU_DEMO   (tên đăng nhập gõ gì cũng được)"
echo " Hàng đợi     : tối đa $HANG_DOI lần chạy cùng lúc"
echo " Ctrl+C để tắt link và server."
echo "=============================================================="
wait "$TUNNEL"
