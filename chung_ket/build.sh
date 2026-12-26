#!/usr/bin/env sh
# Biên dịch hai lõi giác: lõi so-do của đội (bản PGO, khoảng 2 phút) và lõi nester.
# Máy không có AVX2: NATIVE=0 PGO=0 sh build.sh
set -e
cd "$(dirname "$0")"
NATIVE="${NATIVE:-1}" PGO="${PGO:-1}" OUT=bin/nest_pgo STATIC= sh ../solver_cpp/build.sh
${CXX:-g++} -O3 -mavx2 -mfma -std=c++17 -o engine/nester engine/nester.cpp
echo "xong"
