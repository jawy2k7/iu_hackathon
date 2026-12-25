"""Đưa phép đo kho cuộn lên Kaggle (dataset và kernel riêng tư, không bật mạng). Thiếu OR-Tools trong kernel thì kernel dừng ngay.

    python benchmarks/kho_cuon/day_kaggle.py upload | run | status | fetch
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(GOC / "giac_so_do" / "kaggle")]
from day_kaggle import kaggle, ten_tai_khoan  # noqa: E402

DATASET, KERNEL, SO_PHAN, GIAY = "ke-hoach-kho-cuon", "ke-hoach-kho-cuon-p", 4, 120
GOI = ("ortools==9.15.6755", "protobuf==6.33.6", "absl-py==2.5.1", "immutabledict==4.3.1")  # đúng bộ đang dùng trên máy phát triển
RA = GOC / "benchmarks" / "kho_cuon" / "ket_qua"
MA_KERNEL = '''"""Kernel Kaggle: dựng lõi rồi chạy benchmarks/kho_cuon/do_kho.py trên một phần các đơn."""
import glob, os, subprocess, sys, zipfile
L = "/tmp/kho_cuon"
os.makedirs(L, exist_ok=True)
z = glob.glob("/kaggle/input/**/goi.zip", recursive=True)
if z:
    zipfile.ZipFile(z[0]).extractall(L)
else:
    g = glob.glob("/kaggle/input/**/ke_hoach/chay.py", recursive=True)[0]
    subprocess.run(["cp", "-r", os.path.dirname(os.path.dirname(g)) + "/.", L], check=True)
w = glob.glob("/kaggle/input/**/*.whl", recursive=True) + glob.glob(L + "/whl/*.whl")
cp = "cp%d%d-" % sys.version_info[:2]
w = {os.path.basename(x): x for x in w if "-cp" not in x or cp in x}.values()  # chỉ bản hợp với Python của kernel, mỗi gói một file
subprocess.run([sys.executable, "-m", "pip", "install", "--no-index", "--no-deps", "-q", *sorted(w)], check=True)
import ortools
print("ortools", ortools.__version__, "nhân", os.cpu_count(), flush=True)
subprocess.run(["sh", "solver_cpp/build.sh"], cwd=L, check=True)
sys.exit(subprocess.run([sys.executable, "benchmarks/kho_cuon/do_kho.py", "/kaggle/working/kho_p@PHAN@.jsonl", "--phan", "@PHAN@/@SO@", "--giay", "@GIAY@"],
                        cwd=L).returncode)
'''


def dong_goi(tm: Path) -> None:
    """goi.zip: mã nguồn cần cho phép đo, 11 rập thử, và gói cài OR-Tools cho Python 3.12 và 3.13 trên Linux."""
    whl = tm / "whl"
    for py in ("3.12", "3.13"):
        subprocess.run(["uv", "tool", "run", "pip", "download", "-q", "--only-binary=:all:", "--platform", "manylinux_2_27_x86_64", "--platform",
                        "manylinux_2_28_x86_64", "--python-version", py, "--no-deps", "-d", str(whl), *GOI], check=True)
    with zipfile.ZipFile(tm / "goi.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for mau in ("ke_hoach/*.py", "src/*.py", "solver_cpp/build.sh", "solver_cpp/src/*", "tests/denim/*.json", "tests/stress/r0*.json",
                    "benchmarks/kho_cuon/do_kho.py"):
            for f in sorted(GOC.glob(mau)):
                z.write(f, str(f.relative_to(GOC)))
        for f in sorted(whl.glob("*.whl")):
            z.write(f, f"whl/{f.name}")
    for f in whl.glob("*.whl"):
        f.unlink()
    whl.rmdir()


def main() -> None:
    lenh, user = sys.argv[1], ten_tai_khoan()
    if lenh == "upload":
        with tempfile.TemporaryDirectory() as d:
            dong_goi(Path(d))
            print(sorted((f.name, f.stat().st_size // 1024) for f in Path(d).iterdir()))
            Path(d, "dataset-metadata.json").write_text(json.dumps({"title": DATASET, "id": f"{user}/{DATASET}", "licenses": [{"name": "other"}]}), encoding="utf-8")
            co = kaggle("datasets", "status", f"{user}/{DATASET}", check=False).returncode == 0
            print(kaggle("datasets", *(("version", "-p", d, "-m", time.strftime("%Y-%m-%d %H:%M")) if co else ("create", "-p", d))).stdout)
        return
    for i in range(SO_PHAN):
        ten = f"{user}/{KERNEL}{i}"
        if lenh == "run":
            with tempfile.TemporaryDirectory() as d:
                Path(d, "chay.py").write_text(MA_KERNEL.replace("@PHAN@", str(i)).replace("@SO@", str(SO_PHAN)).replace("@GIAY@", str(GIAY)), encoding="utf-8")
                Path(d, "kernel-metadata.json").write_text(json.dumps({
                    "id": ten, "title": f"{KERNEL}{i}", "code_file": "chay.py", "language": "python", "kernel_type": "script", "is_private": "true",
                    "enable_gpu": "false", "enable_internet": "false", "dataset_sources": [f"{user}/{DATASET}"], "competition_sources": [],
                    "kernel_sources": []}), encoding="utf-8")
                print(kaggle("kernels", "push", "-p", d).stdout.strip())
        elif lenh == "status":
            print(kaggle("kernels", "status", ten, check=False).stdout.strip())
        else:
            RA.mkdir(parents=True, exist_ok=True)
            print(kaggle("kernels", "output", ten, "-p", str(RA), check=False).stdout.strip()[-200:])


if __name__ == "__main__":
    main()
