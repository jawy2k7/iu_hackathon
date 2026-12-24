"""Đóng gói thành một thư mục chạy được ngay trên Windows, không cần cài Python hay trình biên dịch.

Chạy trên Windows, sau khi đã dựng solver_cpp/bin/nest.exe:
    python ke_hoach/goi_windows.py THU_MUC_RA PYTHON_GOC
PYTHON_GOC là thư mục một bản Python độc lập đã cài sẵn ezdxf và ortools (xem .github/workflows/goi-windows.yml).
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
TEN = "KeHoachCat"
MO = """@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
title Ke hoach cat vai
echo Dang mo cong cu. Giu cua so nay mo trong luc dung, dong lai la tat cong cu.
python\\python.exe -X utf8 -I -c "import sys; sys.path.insert(0, '.'); from ke_hoach.server import main; main()" --mo --du-lieu du_lieu %*
if errorlevel 1 pause
"""
DOC = """KẾ HOẠCH CẮT VẢI

1. Giải nén cả thư mục ra ổ đĩa (đừng chạy ngay trong file zip).
2. Bấm đúp MO_KE_HOACH_CAT.bat. Trình duyệt tự mở trang http://127.0.0.1:8770
3. Nếu Windows hiện khung xanh "Windows protected your PC", đó là vì file chưa có chữ ký số.
   Bấm "More info" rồi "Run anyway" nếu bạn tin nguồn gửi file này.
4. Dùng xong thì đóng cửa sổ đen. Các đơn đã tính nằm trong thư mục du_lieu.

Không cần internet. Dữ liệu rập và đơn hàng không rời khỏi máy.
Thư viện đi kèm: Python (PSF), OR-Tools (Apache-2.0), ezdxf (MIT), NumPy và pandas (BSD). Giấy phép nằm trong python\\Lib\\site-packages.
"""


def goi(ra: Path, python: Path) -> Path:
    """Gom Python, mã nguồn, lõi xếp và đơn mẫu vào `ra/KeHoachCat`."""
    nest = GOC / "solver_cpp" / "bin" / "nest.exe"
    if not nest.exists():
        raise SystemExit("Chưa có solver_cpp/bin/nest.exe")
    dich = ra / TEN
    if dich.exists():
        raise SystemExit(f"{dich} đã có, hãy chọn thư mục khác")
    bo = shutil.ignore_patterns("__pycache__", "*.pyc", "runs", "Scripts", "tcl", "include", "libs", "test", "idlelib", "tests")
    shutil.copytree(python, dich / "python", ignore=bo)
    shutil.copytree(GOC / "ke_hoach", dich / "ke_hoach", ignore=bo)
    shutil.copytree(GOC / "src", dich / "src", ignore=bo)
    (dich / "solver_cpp" / "bin").mkdir(parents=True)
    shutil.copy2(nest, dich / "solver_cpp" / "bin" / "nest.exe")
    nhanh = nest.with_name("nest_avx2.exe")  # bản nhanh hơn, chỉ dùng khi CPU có AVX2 (chay.ban_nhanh)
    if nhanh.exists():
        shutil.copy2(nhanh, dich / "solver_cpp" / "bin" / nhanh.name)
    from ke_hoach.don import MAU, THU_MUC_MAU
    mau = dich / THU_MUC_MAU.relative_to(GOC)
    mau.mkdir(parents=True)
    for m in MAU:
        shutil.copy2(THU_MUC_MAU / f"{m}.json", mau)
    (dich / "MO_KE_HOACH_CAT.bat").write_bytes(MO.replace("\n", "\r\n").encode("ascii"))
    (dich / "DOC_TRUOC.txt").write_bytes(b"\xef\xbb\xbf" + DOC.replace("\n", "\r\n").encode("utf-8"))
    return dich


if __name__ == "__main__":
    sys.path.insert(0, str(GOC))
    sys.stdout.reconfigure(encoding="utf-8")
    print(goi(Path(sys.argv[1]), Path(sys.argv[2])))
