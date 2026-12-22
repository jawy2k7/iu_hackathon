"""Đưa phép đo GĐ 2 lên Kaggle và tải kết quả về (Kaggle CLI qua uvx, đăng nhập sẵn ở ~/.kaggle/).

Dataset và kernel đều riêng tư; kernel không bật mạng. Không cần đẩy nhánh lên GitHub.
    uv run python kaggle/day_kaggle.py upload     # src.zip + de.zip -> dataset riêng tư giac-so-do-gd2
    uv run python kaggle/day_kaggle.py run        # push kernel chay_gd2.py, Kaggle chạy ngay
    uv run python kaggle/day_kaggle.py status
    uv run python kaggle/day_kaggle.py fetch      # tải về kaggle/gd2/ket_qua/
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
REPO = HERE.parents[1]
DATASET, KERNEL = "giac-so-do-gd2", "giac-so-do-gd2-do"


def kaggle(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    """Gọi Kaggle CLI qua uvx."""
    p = subprocess.run(["uvx", "kaggle", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        sys.exit(f"kaggle {' '.join(args)} lỗi:\n{p.stdout}{p.stderr}")
    return p


def ten_tai_khoan() -> str:
    """Tên tài khoản từ `kaggle config view` (không đọc khóa)."""
    for dong in kaggle("config", "view").stdout.splitlines():
        if "username:" in dong:
            return dong.split("username:")[1].strip()
    sys.exit("không đọc được username Kaggle")


def nen(dich: Path) -> None:
    """src.zip: nguồn nest + verifier.py; de.zip: đề do tao_de_gd2.py sinh."""
    with zipfile.ZipFile(dich / "src.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(REPO / "solver_cpp" / "build.sh", "solver_cpp/build.sh")
        for f in sorted((REPO / "solver_cpp" / "src").iterdir()):
            if f.is_file():
                zf.write(f, f"solver_cpp/src/{f.name}")
        zf.write(REPO / "src" / "verifier.py", "verifier.py")
    gd2 = HERE / "gd2"
    if not (gd2 / "danh_sach.csv").exists():
        sys.exit("Chưa có đề. Chạy: uv run python kaggle/tao_de_gd2.py")
    with zipfile.ZipFile(dich / "de.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(gd2 / "danh_sach.csv", "danh_sach.csv")
        for f in sorted((gd2 / "de").glob("*.json")):
            zf.write(f, f"de/{f.name}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("lenh", choices=["upload", "run", "status", "fetch"])
    a = ap.parse_args()
    user = ten_tai_khoan()
    if a.lenh == "upload":
        with tempfile.TemporaryDirectory() as d:
            nen(Path(d))
            meta = {"title": DATASET, "id": f"{user}/{DATASET}", "licenses": [{"name": "other"}]}
            Path(d, "dataset-metadata.json").write_text(json.dumps(meta), encoding="utf-8")
            if kaggle("datasets", "status", f"{user}/{DATASET}", check=False).returncode == 0:
                print(kaggle("datasets", "version", "-p", d, "-m", time.strftime("cap nhat %Y-%m-%d %H:%M")).stdout)
            else:
                print(kaggle("datasets", "create", "-p", d).stdout)  # mặc định riêng tư
    elif a.lenh == "run":
        for _ in range(60):
            st = kaggle("datasets", "status", f"{user}/{DATASET}", check=False).stdout.strip().lower()
            if "ready" in st:
                break
            print(f"dataset: {st or 'đang xử lý'}")
            time.sleep(15)
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(HERE / "chay_gd2.py", d)
            meta = {"id": f"{user}/{KERNEL}", "title": KERNEL, "code_file": "chay_gd2.py", "language": "python",
                    "kernel_type": "script", "is_private": "true", "enable_gpu": "false",
                    "enable_internet": "false", "dataset_sources": [f"{user}/{DATASET}"],
                    "competition_sources": [], "kernel_sources": []}
            Path(d, "kernel-metadata.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
            out = kaggle("kernels", "push", "-p", d).stdout
            print(out)
            if "successfully pushed" not in out.lower():  # CLI có thể thoát mã 0 cả khi bị từ chối
                sys.exit("push không thành công")
    elif a.lenh == "status":
        print(kaggle("kernels", "status", f"{user}/{KERNEL}").stdout)
    else:
        dich = HERE / "gd2" / "ket_qua"
        dich.mkdir(parents=True, exist_ok=True)
        print(kaggle("kernels", "output", f"{user}/{KERNEL}", "-p", str(dich)).stdout)
        print(f"kết quả ở {dich}")


if __name__ == "__main__":
    main()
