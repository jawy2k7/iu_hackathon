# (make.sh chèn BENCH_TIME, BENCH_FILES, BENCH_SOLVER_ARGS lên đầu file này khi đóng gói)
"""Chạy trên kernel CPU của Kaggle: cài Python 3.13 + numba, benchmark toàn bộ file train.

Kết quả: /kaggle/working/result.tsv (cột: file, n, n_ub, tỉ lệ dùng vải, thời gian, trạng thái,
giống results/kaggle_v1_1000x105s.tsv), kèm result.csv và log.
Cờ riêng --luu-luot trong BENCH_SOLVER_ARGS (không chuyển cho solve.py): ghi log từng lượt thử của mọi file
(benchmark --trial-dir), nén thành trials.tar.gz trong output. Log làm solver chậm đi chút ít: chỉ dùng để thu dữ liệu.
"""

import os
import shutil
import subprocess
import sys
import tarfile

BENCH_TIME = globals().get("BENCH_TIME", 105)
BENCH_FILES = globals().get("BENCH_FILES", 1000)
BENCH_SOLVER_ARGS = globals().get("BENCH_SOLVER_ARGS", "")
INPUT = os.environ.get("KAGGLE_INPUT_DIR", "/kaggle/input")  # đổi được để thử trên máy khác
WORK = os.environ.get("KAGGLE_WORK_DIR", "/kaggle/working")


def sh(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    """Chạy lệnh, in lệnh ra log."""
    print("$", " ".join(cmd), flush=True)
    return subprocess.run(cmd, **kw)


def find_bundle() -> str:
    """Tìm thư mục chứa repo/ và train/: giải nén bundle.tar.gz nếu Kaggle chưa giải nén."""
    for dirpath, dirnames, filenames in os.walk(INPUT):
        if "bundle.tar.gz" in filenames:
            dst = os.path.join(WORK, "bundle")
            os.makedirs(dst, exist_ok=True)
            with tarfile.open(os.path.join(dirpath, "bundle.tar.gz")) as tf:
                tf.extractall(dst)
            return dst
        if "repo" in dirnames and "train" in dirnames:
            dst = os.path.join(WORK, "bundle")
            shutil.copytree(dirpath, dst, dirs_exist_ok=True)  # /kaggle/input chỉ đọc: chép sang chỗ ghi được
            return dst
    raise SystemExit(f"Không thấy bundle.tar.gz hay repo/ + train/ trong {INPUT}")


def python_313(repo: str) -> str:
    """Trả về đường dẫn python có numba. Ưu tiên uv + Python 3.13 (giống máy đội), lỗi thì dùng pip."""
    try:
        if shutil.which("uv") is None:
            sh([sys.executable, "-m", "pip", "install", "-q", "uv"], check=True)
        uv = shutil.which("uv") or os.path.join(os.path.dirname(sys.executable), "uv")
        sh([uv, "python", "install", "3.13"], check=True)
        sh([uv, "sync", "--frozen"], cwd=repo, check=True)
        py = os.path.join(repo, ".venv", "bin", "python")
        sh([py, "-c", "import numba, sys; print('numba', numba.__version__, sys.version)"], check=True)
        return py
    except (subprocess.CalledProcessError, OSError) as e:
        print(f"uv lỗi ({e}); dùng pip với Python sẵn có", flush=True)
        sh([sys.executable, "-m", "pip", "install", "-q", "numba>=0.60", "numpy"], check=True)
        return sys.executable


def main() -> int:
    base = find_bundle()
    repo, train = os.path.join(base, "repo"), os.path.join(base, "train")
    rev = open(os.path.join(base, "REVISION")).read().strip() if os.path.exists(os.path.join(base, "REVISION")) else "?"
    print(f"repo {repo} (commit {rev}), train {train}: {len(os.listdir(train))} file", flush=True)
    py = python_313(repo)
    jobs = os.cpu_count() or 1
    cmd = [py, os.path.join(repo, "scripts", "benchmark.py"), "--data", train, "--files", str(BENCH_FILES),
           "--time", str(BENCH_TIME), "--jobs", str(jobs),
           "--out", os.path.join(WORK, "result.csv"), "--tsv", os.path.join(WORK, "result.tsv")]
    words = BENCH_SOLVER_ARGS.split()
    luu = "--luu-luot" in words
    solver_args = " ".join(w for w in words if w != "--luu-luot")
    trials = os.path.join(WORK, "trials")
    if luu:
        cmd += ["--trial-dir", trials]
    if solver_args:
        # dạng "--solver-args=..." để argparse không hiểu nhầm giá trị bắt đầu bằng "--" (vd. "--ml-oof") là cờ
        cmd += [f"--solver-args={solver_args}"]
    with open(os.path.join(WORK, "bench.log"), "w") as log:
        p = sh(cmd, stdout=log, stderr=subprocess.STDOUT)
    shutil.rmtree(os.path.join(WORK, "bundle"), ignore_errors=True)  # chỉ giữ kết quả trong output
    shutil.rmtree(os.path.join(WORK, "outputs"), ignore_errors=True)
    if luu and os.path.isdir(trials):
        with tarfile.open(os.path.join(WORK, "trials.tar.gz"), "w:gz") as tf:
            tf.add(trials, arcname="trials")
        print(f"trials.tar.gz: {len(os.listdir(trials))} file log lượt thử", flush=True)
        shutil.rmtree(trials, ignore_errors=True)
    print(open(os.path.join(WORK, "bench.log")).read()[-2000:])
    return p.returncode


if __name__ == "__main__":
    sys.exit(main())
