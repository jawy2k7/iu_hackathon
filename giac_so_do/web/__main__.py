"""Khởi chạy giao diện Web tương tác: `uv run python -m web --port 8765` (từ thư mục `giac_so_do/`)."""
from __future__ import annotations

import argparse
import sys

from .app import chay_server


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Máy chủ Web tương tác chia đơn & giác sơ đồ (Bước 12)")
    ap.add_argument("--host", default="127.0.0.1", help="địa chỉ lắng nghe (mặc định 127.0.0.1)")
    ap.add_argument("--port", type=int, default=8765, help="cổng HTTP (mặc định 8765)")
    ap.add_argument("--quiet", action="store_true", help="tắt nhật ký từng request HTTP")
    args = ap.parse_args(argv)
    chay_server(host=args.host, port=args.port, quiet=args.quiet)
    return 0


if __name__ == "__main__":
    sys.exit(main())
