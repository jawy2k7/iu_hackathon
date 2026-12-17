#!/usr/bin/env sh
# Build the solver: sh solver_cpp/build.sh [--ml]  ->  solver_cpp/bin/nest(.exe) [and bin/harness]
# -static is required with MSYS2/MinGW on Windows (dynamic linking fails there); STATIC= sh build.sh drops it
# on Linux images without static libraries.
set -e
cd "$(dirname "$0")"
mkdir -p bin
if [ "${STATIC+x}" != "x" ]; then
  case "$(uname -s)" in
    Darwin) STATIC="" ;;
    *) STATIC="-static" ;;
  esac
fi
FLAGS="-std=c++17 -O3 -fno-math-errno -fno-trapping-math -ffp-contract=off -Wall -Wextra ${STATIC}"
${CXX:-g++} $FLAGS -pthread -o bin/nest src/*.cpp
echo "built $(pwd)/bin/nest"
if [ "$1" = "--ml" ]; then  # training-data harness for ml/gen_data.py
  ${CXX:-g++} $FLAGS -Isrc -o bin/harness ml/harness.cpp src/geom.cpp src/shape.cpp src/layout.cpp src/search.cpp \
    src/features.cpp src/learned.cpp src/pairs.cpp src/tiling.cpp
  echo "built $(pwd)/bin/harness"
fi
