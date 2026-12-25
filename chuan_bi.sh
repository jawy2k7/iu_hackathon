#!/usr/bin/env sh
# Chạy MỘT lần trên máy sẽ chấm, trước khi giải đề đầu tiên: sh chuan_bi.sh
# Cài thư viện Python, biên dịch sẵn lõi C++ (nếu không, solve.py phải tự biên dịch trong 2 phút của đề đầu tiên),
# rồi giải thử một đề nhỏ để chắc mọi thứ chạy được.
set -e
cd "$(dirname "$0")"
uv sync
sh solver_cpp/build.sh
# Bản nhanh hơn cho CPU có AVX2 (khoảng 3 phút, cần g++). solve.py tự chọn bản này nếu máy chạy được.
if grep -q avx2 /proc/cpuinfo 2>/dev/null; then
  PGO=1 NATIVE=1 OUT=bin/nest_avx2 sh solver_cpp/build.sh || echo "Không dựng được bản AVX2, vẫn dùng bản thường." >&2
fi
T="$(mktemp -d)"
trap 'rm -rf "$T"' EXIT
uv run python solve.py tests/stress/r01_quan_jean.json "$T/ra.json" --time 15
uv run python -m src.verifier tests/stress/r01_quan_jean.json "$T/ra.json"
echo "Sẵn sàng."
