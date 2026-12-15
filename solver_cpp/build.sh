#!/usr/bin/env sh
# Build the solver: sh solver_cpp/build.sh [--ml]  ->  solver_cpp/bin/nest(.exe) [and bin/harness]
# Uses -static where supported (Windows/MinGW), automatically falls back to dynamic linking on macOS / Linux.
set -e
cd "$(dirname "$0")"
OUT_BIN="${OUT:-bin/nest}"
mkdir -p "$(dirname "$OUT_BIN")"
CXX_BIN="${CXX:-g++}"
BASE_FLAGS="-std=c++17 -O3 -fno-math-errno -fno-trapping-math -ffp-contract=off -Wall -Wextra"
if [ "${STATIC+x}" = "x" ]; then
  $CXX_BIN $BASE_FLAGS $STATIC -pthread -o "$OUT_BIN" src/*.cpp
elif [ "$(uname -s 2>/dev/null || echo unknown)" = "Darwin" ]; then
  $CXX_BIN $BASE_FLAGS -pthread -o "$OUT_BIN" src/*.cpp
else
  $CXX_BIN $BASE_FLAGS -static -pthread -o "$OUT_BIN" src/*.cpp 2>/dev/null \
    || $CXX_BIN $BASE_FLAGS -pthread -o "$OUT_BIN" src/*.cpp
fi
echo "built $OUT_BIN"
if [ "$1" = "--ml" ]; then  # training-data harness for ml/gen_data.py
  mkdir -p bin
  $CXX_BIN $BASE_FLAGS -Isrc -o bin/harness ml/harness.cpp src/geom.cpp src/shape.cpp src/layout.cpp src/search.cpp \
    src/features.cpp src/learned.cpp src/pairs.cpp src/tiling.cpp
  echo "built $(pwd)/bin/harness"
fi
