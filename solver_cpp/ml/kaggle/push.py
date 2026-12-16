#!/usr/bin/env python3
"""Đưa pipeline huấn luyện lên Kaggle CPU (cần Kaggle CLI và ~/.kaggle/kaggle.json).

Dataset và kernel đều tạo ở chế độ riêng tư (private). Kernel chạy nền trên Kaggle, tắt máy vẫn chạy.

Ví dụ:
    python solver_cpp/ml/kaggle/push.py upload --train ../ITHackathon/train   # tạo/cập nhật 2 dataset riêng tư
    python solver_cpp/ml/kaggle/push.py run       # push kernel -> Kaggle bắt đầu chạy run_kaggle.py
    python solver_cpp/ml/kaggle/push.py status
    python solver_cpp/ml/kaggle/push.py fetch     # tải kết quả về solver_cpp/ml/kaggle_out/
    python solver_cpp/ml/kaggle/push.py run --kernel nesting-groups-ab   # kernel thứ hai, chạy song song
    python solver_cpp/ml/kaggle/push.py run --kernel nesting-full-0 --shard 0/4   # 1/4 số file benchmark
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOLVER = HERE.parent.parent              # solver_cpp/
REPO = SOLVER.parent
SRC_SLUG, TRAIN_SLUG, KERNEL_SLUG = "nesting-solver-src", "ithackathon-train", "nesting-lgbm-pipeline"
OLD_REV = "ce30937"                      # bản solver trước khi tăng tốc + ML, dùng làm mốc benchmark


def kaggle(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    """Gọi Kaggle CLI, trả về kết quả (UTF-8)."""
    p = subprocess.run(["kaggle", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        sys.exit(f"kaggle {' '.join(args)} failed:\n{p.stdout}{p.stderr}")
    return p


def username() -> str:
    """Tên tài khoản Kaggle lấy từ `kaggle config view` (không đọc khóa API)."""
    for line in kaggle("config", "view").stdout.splitlines():
        if "username:" in line:
            return line.split("username:")[1].strip()
    sys.exit("không đọc được username Kaggle")


def zip_code(dest: Path) -> None:
    """src.zip = solver_cpp (nguồn, ml, tools) + solver_cpp_old/src (bản OLD_REV từ git)."""
    keep = ["build.sh", "src", "ml", "tools"]
    skip_dirs = {"data", "kaggle_out", "__pycache__", "bin", "out", "models"}
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for top in keep:
            for p in [SOLVER / top] if (SOLVER / top).is_file() else (SOLVER / top).rglob("*"):
                rel = p.relative_to(SOLVER)
                dirs = rel.parts[:-1]
                if p.is_file() and p.suffix not in {".zip", ".ipynb"} and not skip_dirs.intersection(dirs) and not any(d.startswith("kaggle_out") for d in dirs):
                    zf.write(p, f"solver_cpp/{rel.as_posix()}")
        names = subprocess.run(["git", "-C", str(REPO), "ls-tree", "--name-only", OLD_REV, "solver_cpp/src/"],
                               capture_output=True, text=True, check=True).stdout.split()
        for n in names:
            blob = subprocess.run(["git", "-C", str(REPO), "show", f"{OLD_REV}:{n}"], capture_output=True, check=True)
            zf.writestr(f"solver_cpp_old/src/{Path(n).name}", blob.stdout)


def zip_train(train: Path, dest: Path) -> None:
    """train.zip = mọi set_*.json của tập train."""
    files = sorted(train.glob("set_*.json"))
    if not files:
        sys.exit(f"không có set_*.json trong {train}")
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            zf.write(f, f.name)


def upload_dataset(user: str, slug: str, title: str, files: list[Path]) -> None:
    """Tạo dataset riêng tư, hoặc thêm phiên bản mới nếu đã có."""
    with tempfile.TemporaryDirectory() as d:
        for f in files:
            shutil.copy(f, d)
        meta = {"title": title, "id": f"{user}/{slug}", "licenses": [{"name": "other"}]}
        Path(d, "dataset-metadata.json").write_text(json.dumps(meta), encoding="utf-8")
        exists = kaggle("datasets", "status", f"{user}/{slug}", check=False).returncode == 0
        if exists:
            print(kaggle("datasets", "version", "-p", d, "-m", time.strftime("update %Y-%m-%d %H:%M")).stdout)
        else:
            print(kaggle("datasets", "create", "-p", d).stdout)  # mặc định private


def wait_ready(user: str, slug: str, timeout: float = 900) -> None:
    """Chờ Kaggle xử lý xong dataset trước khi kernel gắn nó vào."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        st = kaggle("datasets", "status", f"{user}/{slug}", check=False).stdout.strip().lower()
        if "ready" in st:
            return
        print(f"{slug}: {st or 'pending'}")
        time.sleep(15)
    sys.exit(f"{slug} chưa sẵn sàng sau {timeout:.0f}s")


def push_kernel(user: str, slug: str, shard: str | None = None) -> None:
    """Push run_kaggle.py thành kernel riêng tư; Kaggle chạy nó ngay (Save & Run All).

    shard "k/n": kernel chỉ chạy file thứ i với i % n == k (ghi đè dòng SHARD trong bản copy).
    """
    with tempfile.TemporaryDirectory() as d:
        script = (HERE / "run_kaggle.py").read_text(encoding="utf-8")
        if shard:
            k, n = (int(x) for x in shard.split("/"))
            if not 0 <= k < n:
                sys.exit(f"--shard {shard}: cần 0 <= k < n")
            if "SHARD = (0, 1)" not in script:
                sys.exit("run_kaggle.py không có dòng SHARD = (0, 1) để ghi đè")
            script = script.replace("SHARD = (0, 1)", f"SHARD = ({k}, {n})", 1)
        Path(d, "run_kaggle.py").write_text(script, encoding="utf-8")
        meta = {
            "id": f"{user}/{slug}", "title": slug, "code_file": "run_kaggle.py",
            "language": "python", "kernel_type": "script", "is_private": "true",
            "enable_gpu": "false", "enable_internet": "false",
            "dataset_sources": [f"{user}/{SRC_SLUG}", f"{user}/{TRAIN_SLUG}"],
            "competition_sources": [], "kernel_sources": [],
        }
        Path(d, "kernel-metadata.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        out = kaggle("kernels", "push", "-p", d).stdout
        print(out)
        if "successfully pushed" not in out:  # CLI thoát mã 0 cả khi bị từ chối (vd. quá 5 phiên CPU)
            sys.exit(f"kaggle kernels push không thành công:\n{out}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["upload", "run", "status", "fetch"])
    ap.add_argument("--train", type=Path, help="thư mục ITHackathon/train (cho upload)")
    ap.add_argument("--code-only", action="store_true", help="upload: chỉ cập nhật dataset mã nguồn")
    ap.add_argument("--kernel", default=KERNEL_SLUG, help="tên kernel (mỗi tên là một thí nghiệm riêng)")
    ap.add_argument("--shard", help="run: k/n, chia file benchmark cho n kernel chạy song song")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # console Windows cp1258 không in được tiếng Việt
    user = username()
    kernel = f"{user}/{a.kernel}"
    if a.cmd == "upload":
        with tempfile.TemporaryDirectory() as d:
            zip_code(Path(d) / "src.zip")
            upload_dataset(user, SRC_SLUG, "nesting solver src", [Path(d) / "src.zip"])
            if not a.code_only:
                if a.train is None:
                    sys.exit("cần --train")
                zip_train(a.train, Path(d) / "train.zip")
                upload_dataset(user, TRAIN_SLUG, "ithackathon train", [Path(d) / "train.zip"])
    elif a.cmd == "run":
        wait_ready(user, SRC_SLUG)
        wait_ready(user, TRAIN_SLUG)
        push_kernel(user, a.kernel, a.shard)
        print(f"đang chạy: https://www.kaggle.com/code/{kernel}")
    elif a.cmd == "status":
        print(kaggle("kernels", "status", kernel).stdout)
    else:
        dest = SOLVER / "ml" / ("kaggle_out" if a.kernel == KERNEL_SLUG else f"kaggle_out_{a.kernel}")
        dest.mkdir(parents=True, exist_ok=True)
        print(kaggle("kernels", "output", kernel, "-p", str(dest)).stdout)
        print(f"kết quả ở {dest}")


if __name__ == "__main__":
    main()
