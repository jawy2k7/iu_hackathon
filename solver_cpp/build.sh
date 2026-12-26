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
  # g++ trên Windows không căn ngăn xếp 32 byte (lỗi GCC 54412) nên lệnh chép có căn làm sập: đổi hết sang lệnh không cần căn
  case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*)
    BASE_FLAGS="$BASE_FLAGS -Wa,-muse-unaligned-vector-move"
    PROXY_FLAGS="$PROXY_FLAGS -Wa,-muse-unaligned-vector-move" ;;
  esac
fi
PROXY_OBJ="$(dirname "$OUT_BIN")/proxy.o"
$CXX_BIN $PROXY_FLAGS -Isrc -c src/proxy.cpp -o "$PROXY_OBJ"
SRCS="src/geom.cpp src/nfp.cpp src/hang.cpp src/shape.cpp src/layout.cpp src/search.cpp src/nen_xoay.cpp src/features.cpp src/learned.cpp src/pairs.cpp src/tiling.cpp src/output.cpp src/so_do.cpp src/chia.cpp src/win_qos.cpp src/main.cpp"
if [ "$PGO" = "1" ]; then
  # PGO=1 (chỉ g++, mất khoảng 2 phút): chạy thử vài bài ở cả ba chế độ rồi biên dịch lại theo các đoạn mã chạy nhiều.
  # Cách làm của nhánh gop-tat-ca (đo cùng NATIVE=1, 8 luồng, 30 s, so-do moi_bo: +0,22 +- 0,07 điểm độ phủ, 48 đơn).
  case "$($CXX_BIN --version)" in *clang*) echo "PGO=1 cần g++" >&2; exit 1 ;; esac
  T="$(dirname "$OUT_BIN")/pgo_tam"
  rm -rf "$T"
  mkdir -p "$T"
  pgo_build() {  # $1: cờ PGO, $2: file ra. Thiếu file .o nào thì bước nối báo lỗi
    rm -f "$T"/*.o
    objs="$T/proxy.o"
    $CXX_BIN $PROXY_FLAGS $1 -Isrc -c src/proxy.cpp -o "$T/proxy.o" &
    for f in $SRCS; do
      o="$T/$(basename "$f" .cpp).o"
      objs="$objs $o"
      $CXX_BIN $BASE_FLAGS $1 -Isrc -c "$f" -o "$o" &
    done
    wait
    $CXX_BIN $BASE_FLAGS $1 -static -pthread -o "$2" $objs 2>/dev/null || $CXX_BIN $BASE_FLAGS $1 -pthread -o "$2" $objs
  }
  pgo_build "-fprofile-generate" "$T/tap"
  for d in r01 r02 r03; do
    for h in moi_bo mot_chieu tu_do; do
      sed -e "s/\"moi_bo\"/\"$h\"/" -e "s/\"khe\": 1/\"khe\": 0/" "pgo/$d.json" > "$T/de.json"
      if [ "$h" = "tu_do" ]; then c="--quet 3 --phat-can 1 --pha-hoc 2"; else c=""; fi
      "$T/tap" so-do "$T/de.json" "$T/ra.json" --time 9 --threads 1 --quiet $c
    done
  done
  pgo_build "-fprofile-use -fprofile-correction -Wno-missing-profile -flto=auto" "$OUT_BIN" 2>/dev/null \
    || pgo_build "-fprofile-use -fprofile-correction -Wno-missing-profile" "$OUT_BIN"
  rm -rf "$T"
elif [ "${STATIC+x}" = "x" ]; then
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
if [ -z "${OUT:-}" ] && [ -d ../solver_cpp_giac/src ]; then
  GIAC_OUT="bin/nest_giac"
  mkdir -p bin
  GIAC_FLAGS="-std=c++17 -O3 -fno-math-errno -fno-trapping-math -ffp-contract=off -Wall -Wextra"
  if [ "${STATIC+x}" = "x" ]; then
    $CXX_BIN $GIAC_FLAGS $STATIC -pthread -o "$GIAC_OUT" ../solver_cpp_giac/src/*.cpp
  elif [ "$(uname -s 2>/dev/null || echo unknown)" = "Darwin" ]; then
    $CXX_BIN $GIAC_FLAGS -pthread -o "$GIAC_OUT" ../solver_cpp_giac/src/*.cpp
  else
    $CXX_BIN $GIAC_FLAGS -static -pthread -o "$GIAC_OUT" ../solver_cpp_giac/src/*.cpp 2>/dev/null \
      || $CXX_BIN $GIAC_FLAGS -pthread -o "$GIAC_OUT" ../solver_cpp_giac/src/*.cpp
  fi
  echo "built $(pwd)/$GIAC_OUT"
fi
if [ "$1" = "--ml" ]; then  # training-data harness for ml/gen_data.py
  mkdir -p bin
  if [ -z "${OUT:-}" ] && [ -f ../solver_cpp_giac/ml/harness.cpp ]; then
    GIAC_FLAGS="-std=c++17 -O3 -fno-math-errno -fno-trapping-math -ffp-contract=off -Wall -Wextra"
    GIAC_ML_SRCS="../solver_cpp_giac/ml/harness.cpp ../solver_cpp_giac/src/geom.cpp ../solver_cpp_giac/src/shape.cpp ../solver_cpp_giac/src/layout.cpp ../solver_cpp_giac/src/search.cpp ../solver_cpp_giac/src/features.cpp ../solver_cpp_giac/src/learned.cpp ../solver_cpp_giac/src/pairs.cpp ../solver_cpp_giac/src/tiling.cpp"
    if [ "${STATIC+x}" = "x" ]; then
      $CXX_BIN $GIAC_FLAGS $STATIC -I../solver_cpp_giac/src -pthread -o bin/harness $GIAC_ML_SRCS
    elif [ "$(uname -s 2>/dev/null || echo unknown)" = "Darwin" ]; then
      $CXX_BIN $GIAC_FLAGS -I../solver_cpp_giac/src -pthread -o bin/harness $GIAC_ML_SRCS
    else
      $CXX_BIN $GIAC_FLAGS -static -I../solver_cpp_giac/src -pthread -o bin/harness $GIAC_ML_SRCS 2>/dev/null \
        || $CXX_BIN $GIAC_FLAGS -I../solver_cpp_giac/src -pthread -o bin/harness $GIAC_ML_SRCS
    fi
  else
    $CXX_BIN $PROXY_FLAGS -Isrc -c src/proxy.cpp -o bin/proxy_ml.o
    $CXX_BIN $BASE_FLAGS -Isrc -o bin/harness ml/harness.cpp src/geom.cpp src/nfp.cpp src/hang.cpp src/shape.cpp src/layout.cpp src/search.cpp \
      src/nen_xoay.cpp src/features.cpp src/learned.cpp src/pairs.cpp src/tiling.cpp bin/proxy_ml.o
    rm -f bin/proxy_ml.o
  fi
  echo "built $(pwd)/bin/harness"
fi
