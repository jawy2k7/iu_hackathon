#!/usr/bin/env sh
# Build the solver: sh solver_cpp/build.sh  ->  solver_cpp/bin/nest(.exe)
# -static is required with MSYS2/MinGW on Windows (dynamic linking fails there) and harmless elsewhere.
set -e
cd "$(dirname "$0")"
mkdir -p bin
${CXX:-g++} -std=c++17 -O2 -Wall -Wextra -pthread -static -o bin/nest src/*.cpp
echo "built $(pwd)/bin/nest"
