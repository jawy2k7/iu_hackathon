#!/usr/bin/env sh
# Build the solver: sh solver_cpp/build.sh [--ml]  ->  solver_cpp/bin/nest(.exe) [and bin/harness]
# Uses -static where supported (Windows/MinGW), automatically falls back to dynamic linking on macOS / Linux.
set -e
cd "$(dirname "$0")"
OUT_BIN="${OUT:-bin/nest}"
mkdir -p "$(dirname "$OUT_BIN")"
CXX_BIN="${CXX:-g++}"
BASE_FLAGS="-std=c++17 -O3 -fno-math-errno -fno-trapping-math -ffp-contract=off -Wall -Wextra"
PROXY_FLAGS="-std=c++17 -O3 -ffast-math -fno-finite-math-only -fno-math-errno -fno-trapping-math -Wall -Wextra"
# NATIVE=1: dùng AVX2/FMA (CPU từ 2013 trở lại đây), nhanh hơn khoảng 10%; chỉ chạy được trên máy có AVX2
if [ "$NATIVE" = "1" ]; then
  BASE_FLAGS="$BASE_FLAGS -mavx2 -mfma"
  PROXY_FLAGS="$PROXY_FLAGS -mavx2 -mfma"
fi
PROXY_OBJ="$(dirname "$OUT_BIN")/proxy.o"
$CXX_BIN $PROXY_FLAGS -Isrc -c src/proxy.cpp -o "$PROXY_OBJ"
SRCS="src/geom.cpp src/nfp.cpp src/hang.cpp src/shape.cpp src/layout.cpp src/search.cpp src/nen_xoay.cpp src/features.cpp src/learned.cpp src/pairs.cpp src/tiling.cpp src/output.cpp src/so_do.cpp src/chia.cpp src/win_qos.cpp src/main.cpp"
if [ "${STATIC+x}" = "x" ]; then
  $CXX_BIN $BASE_FLAGS $STATIC -pthread -o "$OUT_BIN" $SRCS "$PROXY_OBJ"
elif [ "$(uname -s 2>/dev/null || echo unknown)" = "Darwin" ]; then
  $CXX_BIN $BASE_FLAGS -flto -pthread -o "$OUT_BIN" $SRCS "$PROXY_OBJ" 2>/dev/null \
    || $CXX_BIN $BASE_FLAGS -pthread -o "$OUT_BIN" $SRCS "$PROXY_OBJ"
else
  $CXX_BIN $BASE_FLAGS -flto -static -pthread -o "$OUT_BIN" $SRCS "$PROXY_OBJ" 2>/dev/null \
    || $CXX_BIN $BASE_FLAGS -static -pthread -o "$OUT_BIN" $SRCS "$PROXY_OBJ" 2>/dev/null \
    || $CXX_BIN $BASE_FLAGS -flto -pthread -o "$OUT_BIN" $SRCS "$PROXY_OBJ" 2>/dev/null \
    || $CXX_BIN $BASE_FLAGS -pthread -o "$OUT_BIN" $SRCS "$PROXY_OBJ"
fi
rm -f "$PROXY_OBJ"
echo "built $OUT_BIN"
if [ "$1" = "--ml" ]; then  # training-data harness for ml/gen_data.py
  mkdir -p bin
  $CXX_BIN $PROXY_FLAGS -Isrc -c src/proxy.cpp -o bin/proxy_ml.o
  $CXX_BIN $BASE_FLAGS -Isrc -o bin/harness ml/harness.cpp src/geom.cpp src/nfp.cpp src/hang.cpp src/shape.cpp src/layout.cpp src/search.cpp \
    src/nen_xoay.cpp src/features.cpp src/learned.cpp src/pairs.cpp src/tiling.cpp bin/proxy_ml.o
  rm -f bin/proxy_ml.o
  echo "built $(pwd)/bin/harness"
fi
