#!/usr/bin/env sh
# Khởi động web demo NestFlow bằng một lệnh, chạy được từ mọi thư mục:
#   sh giac_so_do/scripts/chay_demo.sh          (đổi cổng: PORT=9000 sh ...)
set -e
cd "$(dirname "$0")/.."

PORT="${PORT:-8765}"

if [ ! -x .venv/bin/python ]; then
  echo "LỖI: chưa có môi trường Python tại $(pwd)/.venv" >&2
  echo "Hãy chạy 'uv sync' trong thư mục $(pwd) rồi chạy lại script này." >&2
  exit 1
fi

if [ ! -x ../solver_cpp/bin/nest ] || [ ! -x ../solver_cpp/bin/nest_giac ]; then
  echo "Chưa có lõi C++ (solver_cpp/bin/nest, nest_giac), đang biên dịch..."
  sh ../solver_cpp/build.sh
fi

cat <<EOF

NestFlow đang chạy tại: http://127.0.0.1:${PORT}   (Ctrl+C để dừng)

  1. Chọn tab "Rập DXF của xưởng", bấm "Demo sọc + lỗi" (tự nạp rập và chạy ngay)
  2. Chọn mảnh, bấm "Khóa mảnh", rồi "Giác phần còn lại"
  3. Bấm "Nén chặt (SS-Opt)" để rút ngắn sơ đồ
  4. Bật "Điểm nối vải", xem nhãn Y-band
  5. Bấm "So 3 mục tiêu (Pareto)" và "Đối chứng với xưởng"
  6. Bấm "Xuất báo cáo SX", rồi "In / Lưu PDF"

EOF

exec .venv/bin/python -m web --host 127.0.0.1 --port "${PORT}"
