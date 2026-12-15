# (make.sh chèn BENCH_TIME, BENCH_FILES, BENCH_SOLVER_ARGS lên đầu file này khi đóng gói)
"""Chạy trên kernel CPU của Kaggle: cài Python 3.13 + numba, benchmark toàn bộ file train.

Kết quả: /kaggle/working/result.tsv (cột: file, n, n_ub, tỉ lệ dùng vải, thời gian, trạng thái,
giống results/kaggle_v1_1000x105s.tsv), kèm result.csv và log.
Cờ riêng --luu-luot trong BENCH_SOLVER_ARGS (không chuyển cho solve.py): ghi log từng lượt thử của mọi file
(benchmark --trial-dir), nén thành trials.tar.gz trong output. Log làm solver chậm đi chút ít: chỉ dùng để thu dữ liệu.

Chạy ghép cặp (14/12, vì máy Kaggle có thể nhanh gấp 2,2 lần giữa hai kernel): hai cờ riêng khác của run.py
  --nua=0 | --nua=1   chỉ chạy nửa dataset: các file ở vị trí chẵn / lẻ trong danh sách đã sắp xếp (500 / 1000 file);
  --cap-b <cờ thêm>   chạy song song trên CÙNG máy hai cấu hình, mỗi bên một nửa số CPU:
                      A = các cờ đứng trước --cap-b  -> result.csv, result.tsv, bench.log, trials/
                      B = cờ của A + các cờ sau --cap-b -> result_b.csv, result_b.tsv, bench_b.log, trials_b/
Hai cấu hình chạy cùng thứ tự file nên luôn chịu cùng tải máy; so A với B theo từng file là so công bằng.

Đo nhiều tiến trình mỗi đề (15/12, solve.py --luong):
  --manh=k/m          chỉ chạy phần thứ k trong m phần (file ở vị trí k, k+m, ... của danh sách đã sắp; --nua=k = --manh=k/2)
  --jobs=N            mỗi cấu hình chạy N file cùng lúc (mặc định: số CPU chia số cấu hình)
  Ví dụ A = 1 tiến trình, B = 3 tiến trình, cùng máy 4 CPU: "<cờ A> --jobs=1 --manh=0/5 --cap-b --luong 3".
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


def split_args(s: str) -> "tuple[str, str | None, bool, tuple[int, int] | None, int | None]":
    """Tách cờ riêng của run.py khỏi tham số solve.py:
    (cờ cấu hình A, cờ cấu hình B hoặc None, --luu-luot, phần (k, m) hoặc None, --jobs hoặc None).

    >>> split_args("--no-gls --luu-luot --nua=1 --cap-b --gls-chuyen ai")
    ('--no-gls', '--no-gls --gls-chuyen ai', True, (1, 2), None)
    >>> split_args("--portfolio-set =xk_mbr --ml-oof")
    ('--portfolio-set =xk_mbr --ml-oof', None, False, None, None)
    >>> split_args("--no-gls --jobs=1 --manh=3/5 --cap-b --luong 3")
    ('--no-gls', '--no-gls --luong 3', False, (3, 5), 1)
    """
    words, luu, manh, jobs = [], False, None, None
    for w in s.split():
        if w == "--luu-luot":
            luu = True
        elif w.startswith("--nua="):
            manh = (int(w.split("=", 1)[1]), 2)
        elif w.startswith("--manh="):
            k, m = w.split("=", 1)[1].split("/")
            manh = (int(k), int(m))
        elif w.startswith("--jobs="):
            jobs = int(w.split("=", 1)[1])
        else:
            words.append(w)
    if manh is not None and not 0 <= manh[0] < manh[1]:
        raise SystemExit(f"phần {manh[0]}/{manh[1]} không hợp lệ")
    if "--cap-b" in words:
        i = words.index("--cap-b")
        return " ".join(words[:i]), " ".join(words[:i] + words[i + 1:]), luu, manh, jobs
    return " ".join(words), None, luu, manh, jobs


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
    build_sh = os.path.join(repo, "solver_cpp", "build.sh")
    if os.path.isfile(build_sh):
        sh(["sh", build_sh], cwd=repo, check=False)
    args_a, args_b, luu, manh, jobs = split_args(BENCH_SOLVER_ARGS)
    runs = [("", args_a)] + ([("_b", args_b)] if args_b is not None else [])
    if jobs is None:
        jobs = max(1, (os.cpu_count() or 1) // len(runs))  # ghép cặp: mỗi cấu hình một nửa số CPU
    print(f"{os.cpu_count()} CPU, mỗi cấu hình {jobs} file cùng lúc", flush=True)
    lst = None
    if manh is not None:
        k, m = manh
        names = sorted(f for f in os.listdir(train) if f.endswith(".json") and f != "manifest.json")[k::m]
        lst = os.path.join(WORK, "files.txt")
        with open(lst, "w", encoding="utf-8") as f:
            f.write("\n".join(names) + "\n")
        print(f"phần {k}/{m}: {len(names)} file ({names[0]} ... {names[-1]})", flush=True)
    procs = []
    for suf, solver_args in runs:
        cmd = [py, os.path.join(repo, "scripts", "benchmark.py"), "--data", train, "--files", str(BENCH_FILES),
               "--time", str(BENCH_TIME), "--jobs", str(jobs),
               "--out", os.path.join(WORK, f"result{suf}.csv"), "--tsv", os.path.join(WORK, f"result{suf}.tsv")]
        if lst:
            cmd += ["--list", lst]
        if luu:
            cmd += ["--trial-dir", os.path.join(WORK, f"trials{suf}")]
        if solver_args:
            # dạng "--solver-args=..." để argparse không hiểu nhầm giá trị bắt đầu bằng "--" (vd. "--ml-oof") là cờ
            cmd += [f"--solver-args={solver_args}"]
        log = open(os.path.join(WORK, f"bench{suf}.log"), "w")
        print("$", " ".join(cmd), flush=True)
        procs.append((subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT), log))
    rc = 0
    for p, log in procs:  # chờ đủ mọi cấu hình rồi mới dọn
        rc = max(rc, p.wait())
        log.close()
    shutil.rmtree(os.path.join(WORK, "bundle"), ignore_errors=True)  # chỉ giữ kết quả trong output
    shutil.rmtree(os.path.join(WORK, "outputs"), ignore_errors=True)
    dirs = [d for d in (f"trials{suf}" for suf, _ in runs) if luu and os.path.isdir(os.path.join(WORK, d))]
    if dirs:
        with tarfile.open(os.path.join(WORK, "trials.tar.gz"), "w:gz") as tf:
            for d in dirs:
                tf.add(os.path.join(WORK, d), arcname=d)
        print("trials.tar.gz: " + ", ".join(f"{d} {len(os.listdir(os.path.join(WORK, d)))} file" for d in dirs), flush=True)
        for d in dirs:
            shutil.rmtree(os.path.join(WORK, d), ignore_errors=True)
    for suf, _ in runs:
        print(f"--- bench{suf}.log", open(os.path.join(WORK, f"bench{suf}.log")).read()[-2000:])
    return rc


if __name__ == "__main__":
    sys.exit(main())
