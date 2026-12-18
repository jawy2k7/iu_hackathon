#!/usr/bin/env python3
"""Điểm vào thống nhất cho solver IT Hackathon 2026 (tự động build C++17 & gọi solver_cpp/bin/nest).

Cách dùng cơ bản (đúng chuẩn đề thi):
    python solve.py input.json output.json

Tùy chỉnh tham số & kiểm định tự động:
    python solve.py input.json output.json --time 100 --threads 4 --max-tilt 8 --verify
    python solve.py input.json output.json --time 30 --no-spoon --verify --svg out.svg
    python solve.py --build-only [--ml] [--rebuild]
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOLVER_DIR = ROOT / "solver_cpp"
SRC_DIR = SOLVER_DIR / "src"
BIN_DIR = SOLVER_DIR / "bin"
EXT = ".exe" if os.name == "nt" else ""
NEST_BIN = BIN_DIR / f"nest{EXT}"
HARNESS_BIN = BIN_DIR / f"harness{EXT}"

BASE_FLAGS = [
    "-std=c++17", "-O3",
    "-fno-math-errno", "-fno-trapping-math", "-ffp-contract=off",
    "-Wall", "-Wextra",
]


def _sources_newer(binary: Path, paths: list[Path]) -> bool:
    if not binary.exists():
        return True
    bin_mtime = binary.stat().st_mtime
    return any(p.stat().st_mtime > bin_mtime for p in paths)


def _compile(cmd_base: list[str], try_static: bool) -> None:
    if try_static:
        p = subprocess.run(cmd_base + ["-static"], capture_output=True, text=True)
        if p.returncode == 0:
            return
        if os.name == "nt":
            sys.stderr.write(p.stdout + p.stderr)
            raise SystemExit(f"Biên dịch thất bại (exit {p.returncode})")
    p = subprocess.run(cmd_base, capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write(p.stdout + p.stderr)
        raise SystemExit(f"Biên dịch thất bại (exit {p.returncode})")


def ensure_built(build_ml: bool = False, rebuild: bool = False, quiet: bool = False) -> Path:
    """Biên dịch solver_cpp/bin/nest(.exe) (và harness nếu build_ml=True) bằng g++/clang++."""
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    cxx = os.environ.get("CXX") or shutil.which("g++") or shutil.which("clang++")
    cpp_files = sorted(SRC_DIR.glob("*.cpp"))
    dep_files = cpp_files + sorted(SRC_DIR.glob("*.hpp")) + sorted(SRC_DIR.glob("*.inc"))

    need_nest = rebuild or _sources_newer(NEST_BIN, dep_files)
    if need_nest:
        if not cxx:
            raise SystemExit("Không tìm thấy trình biên dịch C++17 (g++ hoặc clang++). Hãy cài g++ >= 9 và thử lại.")
        if not quiet:
            print(f"[build] Đang biên dịch {NEST_BIN.relative_to(ROOT)} bằng {Path(cxx).name}...", file=sys.stderr)
        cmd = [cxx, *BASE_FLAGS, "-pthread", "-o", str(NEST_BIN), *(str(p) for p in cpp_files)]
        _compile(cmd, try_static=(os.name == "nt" or os.environ.get("STATIC", "1") != ""))

    if build_ml:
        ml_cpp = SOLVER_DIR / "ml" / "harness.cpp"
        harness_deps = dep_files + [ml_cpp]
        if rebuild or _sources_newer(HARNESS_BIN, harness_deps):
            if not cxx:
                raise SystemExit("Không tìm thấy g++/clang++ để biên dịch harness.")
            if not quiet:
                print(f"[build] Đang biên dịch {HARNESS_BIN.relative_to(ROOT)}...", file=sys.stderr)
            harness_srcs = [
                ml_cpp,
                *(SRC_DIR / name for name in [
                    "geom.cpp", "shape.cpp", "layout.cpp", "search.cpp",
                    "features.cpp", "learned.cpp", "pairs.cpp", "tiling.cpp",
                ]),
            ]
            cmd = [cxx, *BASE_FLAGS, f"-I{SRC_DIR}", "-o", str(HARNESS_BIN), *(str(p) for p in harness_srcs)]
            _compile(cmd, try_static=(os.name == "nt" or os.environ.get("STATIC", "1") != ""))

    return NEST_BIN


def run_verifiers(inp: Path, out: Path, max_tilt: float) -> bool:
    """Kiểm định đầu ra bằng cả 2 bộ kiểm tra độc lập (tools/checker.py và src/verifier.py)."""
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    chk_cmd = [sys.executable, str(SOLVER_DIR / "tools" / "checker.py"), str(inp), str(out)]
    if 0 <= max_tilt < 45 and "diagonal_only" not in inp.name:
        chk_cmd += ["--max-tilt", str(max_tilt)]
    c = subprocess.run(chk_cmd, capture_output=True, text=True, env=env)
    print(f"[checker.py]   {c.stdout.strip() or c.stderr.strip()}", file=sys.stderr)

    v = subprocess.run(
        [sys.executable, "-m", "src.verifier", str(inp), str(out)],
        cwd=str(ROOT), capture_output=True, text=True, env=env,
    )
    first_line = (v.stdout.strip() or v.stderr.strip()).splitlines()[:3]
    print(f"[src.verifier] {' | '.join(first_line)}", file=sys.stderr)
    return c.returncode == 0 and v.returncode == 0


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    extra: list[str] = []
    if "--" in raw:
        idx = raw.index("--")
        raw, extra = raw[:idx], raw[idx + 1:]

    ap = argparse.ArgumentParser(
        description="Solver xếp rập 2D IT Hackathon 2026 (C++17 + <=8deg + SPOON v2).",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    ap.add_argument("input", nargs="?", help="File JSON đề bài (vd: set_000450.json)")
    ap.add_argument("output", nargs="?", help="File JSON kết quả (hoặc '-' để in ra stdout)")
    ap.add_argument("--time", type=float, default=100.0, help="Ngân sách wall-clock (giây, tối đa đề 120s)")
    ap.add_argument("--threads", type=int, default=0, help="Số luồng CPU (0 = tự động min(CPU, 8))")
    ap.add_argument("--max-tilt", type=float, default=8.0, help="Góc lệch tối đa quanh 0/90/180/270° (<0 hoặc >=45: tự do)")
    ap.add_argument("--seed", type=int, default=1, help="Seed ngẫu nhiên (tái lập kết quả)")
    ap.add_argument("--tile-frac", type=float, default=None, help="Tỷ lệ thời gian cho pha ghép khối (mặc định 0.97)")
    ap.add_argument("--tile-mm", type=float, default=None, help="Chiều dài khối mục tiêu mm (mặc định 800)")
    ap.add_argument("--paired-share", type=float, default=None, help="Tỷ lệ luồng Stage A dùng nhóm ghép (mặc định 0.5; 0.75 khi có spoon)")
    ap.add_argument("--config", choices=["base", "fine", "coarse", "local", "patient"], default=None, help="Ép cấu hình tìm kiếm")
    ap.add_argument("--no-spoon", action="store_true", help="Tắt xếp thìa (spoon-stacking) cho dải cong")
    ap.add_argument("--no-pairs", action="store_true", help="Tắt ghép đôi / ghép nhóm")
    ap.add_argument("--no-periodic", action="store_true", help="Tắt khối tuần hoàn")
    ap.add_argument("--no-ml", action="store_true", help="Tắt mô hình LightGBM (prior xoay + chọn cấu hình)")
    ap.add_argument("--free", action="store_true", help="Cho phép xoay liên tục (vẫn tuân thủ --max-tilt)")
    ap.add_argument("--stats", action="store_true", help="In thống kê chi tiết từng mảnh và worker")
    ap.add_argument("--quiet", action="store_true", help="Tắt log tiến trình trên stderr")
    ap.add_argument("--verify", action="store_true", help="Chạy kiểm định tự động bằng checker.py + src.verifier sau khi xếp")
    ap.add_argument("--svg", type=str, default=None, help="Xuất thêm hình sơ đồ cắt SVG tại đường dẫn này")
    ap.add_argument("--build-only", action="store_true", help="Chỉ biên dịch binary C++ rồi thoát")
    ap.add_argument("--ml", action="store_true", help="Biên dịch thêm bin/harness (dùng với --build-only)")
    ap.add_argument("--rebuild", action="store_true", help="Ép biên dịch lại từ đầu")
    args = ap.parse_args(raw)

    nest_bin = ensure_built(build_ml=args.ml, rebuild=args.rebuild, quiet=args.quiet)
    if args.build_only:
        print(f"OK: {nest_bin}")
        if args.ml:
            print(f"OK: {HARNESS_BIN}")
        return 0

    if not args.input or not args.output:
        ap.error("Cần truyền đủ <input.json> <output.json> (hoặc dùng --build-only).")

    inp = Path(args.input)
    if not inp.exists():
        raise SystemExit(f"Không tìm thấy file đầu vào: {inp}")
    if args.output != "-":
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        str(nest_bin), str(inp), args.output,
        "--time", str(args.time),
        "--seed", str(args.seed),
        "--max-tilt", str(args.max_tilt),
    ]
    if args.threads > 0:
        cmd += ["--threads", str(args.threads)]
    if args.tile_frac is not None:
        cmd += ["--tile-frac", str(args.tile_frac)]
    if args.tile_mm is not None:
        cmd += ["--tile-mm", str(args.tile_mm)]
    if args.paired_share is not None:
        cmd += ["--paired-share", str(args.paired_share)]
    if args.config:
        cmd += ["--config", args.config]
    if args.no_spoon:
        cmd.append("--no-spoon")
    if args.no_pairs:
        cmd.append("--no-pairs")
    if args.no_periodic:
        cmd.append("--no-periodic")
    if args.no_ml:
        cmd.append("--no-ml")
    if args.free:
        cmd.append("--free")
    if args.stats:
        cmd.append("--stats")
    if args.quiet:
        cmd.append("--quiet")
    cmd += extra

    proc = subprocess.run(cmd)
    if proc.returncode != 0:
        return proc.returncode

    if args.output != "-":
        out_path = Path(args.output)
        if args.svg:
            subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "draw_svg.py"), str(inp), str(out_path), "-o", args.svg],
                check=False,
            )
        if args.verify:
            if not run_verifiers(inp, out_path, args.max_tilt):
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
