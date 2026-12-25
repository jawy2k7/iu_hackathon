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
SRCS="src/geom.cpp src/nfp.cpp src/hang.cpp src/chen.cpp src/lan.cpp src/shape.cpp src/layout.cpp src/search.cpp src/nen_xoay.cpp src/nen_lp.cpp src/features.cpp src/learned.cpp src/pairs.cpp src/tiling.cpp src/output.cpp src/so_do.cpp src/ep_tam.cpp src/chia.cpp src/win_qos.cpp src/main.cpp"
T="$OUT_BIN.tam"  # file .o và bản đang nối; xong mới đổi tên thành $OUT_BIN nên không bao giờ để lại bản dở
rm -rf "$T"
mkdir -p "$T"
trap 'rm -rf "$T"' EXIT
dich() {  # $1: cờ thêm. Dịch song song từng file (thiếu file .o nào thì bước nối báo lỗi)
  rm -f "$T"/*.o
  $CXX_BIN $PROXY_FLAGS -Isrc -c src/proxy.cpp -o "$T/proxy.o" &
  for f in $SRCS; do
    $CXX_BIN $BASE_FLAGS $1 -Isrc -c "$f" -o "$T/$(basename "$f" .cpp).o" &
  done
  wait
}
noi() {  # $1: cờ thêm, $2: file ra
  $CXX_BIN $BASE_FLAGS $1 -pthread -o "$2" "$T"/*.o
}
if [ "$PGO" = "1" ]; then
  # PGO=1 (chỉ g++, mất khoảng 3 phút): chạy thử vài bài ở cả năm chế độ rồi biên dịch lại theo các đoạn mã chạy nhiều.
  # Cách làm của nhánh gop-tat-ca (đo cùng NATIVE=1, 8 luồng, 30 s, so-do moi_bo: +0,22 +- 0,07 điểm độ phủ, 48 đơn).
  case "$($CXX_BIN --version)" in *clang*) echo "PGO=1 cần g++" >&2; exit 1 ;; esac
  PROXY_GOC="$PROXY_FLAGS"
  PROXY_FLAGS="$PROXY_GOC -fprofile-generate"
  dich "-fprofile-generate"
  noi "-fprofile-generate -static" "$T/tap" 2>/dev/null || noi "-fprofile-generate" "$T/tap"
  for d in r01 r02 r03; do
    for h in moi_bo mot_chieu tu_do lan nhieu; do
      g=tu_do
      case "$h" in
        tu_do) c="--td-nfp 1" ;;
        # dựng theo làn, nén LP, dựng nhiều bản: như nest --ca-tam-lan --ca-tam-lp --ca-tam-nhieu. Mã không chạy ở đây bị g++ dịch cho gọn chứ không cho nhanh
        lan) c="--max-tilt 8 --max-dinh 96 --lan 4 --lan-bo 2 --nen-lp 1" ;;
        nhieu) c="--max-tilt 8 --max-dinh 96 --lan 3 --nen-lp 1 --nhieu 1" ;;
        *) c=""; g=$h ;;
      esac
      sed "s/\"moi_bo\"/\"$g\"/" "pgo/$d.json" > "$T/de.json"
      "$T/tap" so-do "$T/de.json" "$T/ra.json" --time 9 --threads 1 --quiet $c
    done
  done
  DUNG="-fprofile-use -fprofile-correction -Wno-missing-profile"
  PROXY_FLAGS="$PROXY_GOC $DUNG"
  dich "$DUNG"
  noi "$DUNG -static" "$T/nest" 2>/dev/null || noi "$DUNG" "$T/nest"
elif [ "${STATIC+x}" = "x" ]; then
  dich ""
  noi "$STATIC" "$T/nest"
else
  LTO="-flto"
  case "$($CXX_BIN --version)" in *clang*) ;; *) LTO="-flto=auto" ;; esac  # g++: bước nối cũng chạy song song
  if [ "$(uname -s 2>/dev/null || echo unknown)" = "Darwin" ]; then TINH=""; else TINH="-static"; fi
  dich "$LTO" 2>/dev/null
  noi "$LTO $TINH" "$T/nest" 2>/dev/null || noi "$LTO" "$T/nest" 2>/dev/null || {
    dich ""
    noi "$TINH" "$T/nest" 2>/dev/null || noi "" "$T/nest"
  }
fi
if [ -f "$T/nest.exe" ]; then mv -f "$T/nest.exe" "${OUT_BIN%.exe}.exe"; else mv -f "$T/nest" "$OUT_BIN"; fi
echo "built $OUT_BIN"
if [ "$1" = "--ml" ]; then  # training-data harness for ml/gen_data.py
  mkdir -p bin
  $CXX_BIN $PROXY_FLAGS -Isrc -c src/proxy.cpp -o bin/proxy_ml.o
  $CXX_BIN $BASE_FLAGS -Isrc -o bin/harness ml/harness.cpp src/geom.cpp src/nfp.cpp src/hang.cpp src/chen.cpp src/lan.cpp src/shape.cpp src/layout.cpp src/search.cpp \
    src/nen_xoay.cpp src/nen_lp.cpp src/features.cpp src/learned.cpp src/pairs.cpp src/tiling.cpp bin/proxy_ml.o
  rm -f bin/proxy_ml.o
  echo "built $(pwd)/bin/harness"
fi
