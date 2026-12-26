"""Đóng gói phần tái lập ShapeShifter để chép vào repo mới của Vòng Chung kết.

    python3 scripts/dong_goi_co_san.py <repo mới>/co_san

Luôn lấy tại commit `MOC`, bản cuối cùng đã lên GitHub trước ngày khai mạc (Điều 9.2 Thể lệ), không lấy bản mới hơn. Giữ nguyên
đường dẫn để code chạy được ngay, ghi `NGUON.md` + `SHA256SUMS` làm bằng chứng. Không cần thư viện ngoài.
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
import tarfile
from io import BytesIO
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
KHO = "https://github.com/jawy2k7/iu_hackathon"
NHANH = "claude/kho-cuon"
MOC, LUC_PUSH = "d39d7cd61c305ce974a7907602c0c42271d5624d", "18:07 ngày 25/12/2026"  # không đổi sang commit push sau ngày này

LAY = [
    # Giác sơ đồ + chia đơn (web cổng 8765)
    "giac_so_do/giac", "giac_so_do/web", "giac_so_do/tests", "giac_so_do/scripts", "giac_so_do/benchmarks",
    "giac_so_do/docs/KICH_BAN_DEMO_3PHUT.md", "giac_so_do/README.md", "giac_so_do/GIAY_PHEP.md",
    "giac_so_do/pyproject.toml", "giac_so_do/uv.lock", "giac_so_do/.python-version",
    # Lập kế hoạch cắt + kho cuộn (web cổng 8770)
    "ke_hoach", "src/__init__.py", "src/ghep_cpp.py", "src/so_do.py", "src/song_song.py", "src/timer.py",
    "src/verifier.py",
    # Hai lõi C++
    "solver_cpp/build.sh", "solver_cpp/src", "solver_cpp/pgo", "solver_cpp/tools", "solver_cpp_giac/src",
    # Rập mẫu và test
    "tests/denim", "tests/stress", "tests/test_ke_hoach.py", "tests/test_gop.py", "tests/test_dxf_plt.py",
    "tests/test_kho_cuon.py", "tests/test_so_do.py", "scripts/tao_don.py",
    # Hình số liệu, khai báo AI của phần có sẵn
    "results/fig/kho_cuon.png", "AI_USAGE.md",
]
BO_QUA = "__pycache__/\n*.pyc\n.venv/\nsolver_cpp/bin/\ngiac_so_do/ket_qua/\nke_hoach/runs/\n"


def git(*lenh: str) -> bytes:
    """Chạy git trong repo này, trả về stdout; lỗi thì dừng kèm thông báo của git."""
    kq = subprocess.run(["git", "-C", str(GOC), *lenh], capture_output=True)
    if kq.returncode:
        sys.exit(kq.stderr.decode())
    return kq.stdout


def dong_goi(dich: Path) -> int:
    """Chép các mục trong LAY tại commit `MOC` sang `dich` (phải trống), trả về số file."""
    if dich.exists() and any(dich.iterdir()):
        sys.exit(f"{dich} đang có file, hãy chọn thư mục trống")
    dich.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=BytesIO(git("archive", MOC, "--", *LAY))) as goi:
        goi.extractall(dich, filter="data")
    tep = sorted(p for p in dich.rglob("*") if p.is_file())
    (dich / "SHA256SUMS").write_text(
        "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(dich).as_posix()}\n" for p in tep),
        encoding="utf-8")
    (dich / ".gitignore").write_text(BO_QUA, encoding="utf-8")
    (dich / "NGUON.md").write_text(
        f"# Mã nguồn có sẵn của đội\n\n"
        f"Thư mục này là mã đội viết **trước** Vòng Chung kết, chép nguyên văn, khai báo theo Điều 9.2.\n\n"
        f"- Kho công khai: {KHO} (nhánh `{NHANH}`)\n- Commit: `{MOC}`, lên GitHub lúc {LUC_PUSH}\n"
        f"- Số file: {len(tep)}, mã băm từng file trong `SHA256SUMS`\n"
        f"- Kiểm tra: `shasum -a 256 -c SHA256SUMS`\n\n"
        f"Không sửa file trong thư mục này. Phần viết trong 24 giờ thi nằm ngoài thư mục.\n", encoding="utf-8")
    return len(tep)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dich", type=Path, help="thư mục đích, ví dụ ../repo-moi/co_san")
    a = ap.parse_args()
    print(f"Đã chép {dong_goi(a.dich)} file của commit {MOC[:7]} vào {a.dich}")
