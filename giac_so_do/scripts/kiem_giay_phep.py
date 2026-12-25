"""Kiểm giấy phép mọi gói Python trong môi trường của dự án, kể cả gói kéo theo.

Chạy (trong thư mục giac_so_do/): uv run python scripts/kiem_giay_phep.py
Thoát mã 1 nếu có gói không đạt:
- giấy phép chính không nằm trong CHO_PHEP, hoặc không rõ;
- có thành phần đóng gói kèm (dòng "License: ..." trong file giấy phép) thuộc họ GPL/LGPL/AGPL
  mà không có ngoại lệ thư viện chạy của GCC.
Luật của đội (CLAUDE.md): ưu tiên MIT, BSD, Apache-2.0, tránh GPL/AGPL. Ở đây chặn luôn LGPL.
Kiểm thử nhanh: uv run python -m doctest scripts/kiem_giay_phep.py
"""
from __future__ import annotations

import re
import sys
from importlib.metadata import Distribution, distributions

# Tên giấy phép được phép, viết thường.
CHO_PHEP = {
    "mit", "mit license", "bsd", "bsd license", "bsd-2-clause", "bsd-3-clause", "3-clause bsd license",
    "0bsd", "apache-2.0", "apache 2.0", "apache software license", "psf-2.0",
    "python software foundation license", "zlib", "cc0-1.0", "isc", "unlicense",
}
HO_GPL = re.compile(r"\b[AL]?GPL|GNU (Lesser |Library |Affero )?General Public", re.I)
# Ngoại lệ thư viện chạy của GCC: không bắt chương trình dùng thư viện đó theo GPL.
NGOAI_LE = re.compile(r"WITH GCC-exception", re.I)


def giay_phep_chinh(d: Distribution) -> str:
    """Giấy phép chính của gói: License-Expression, rồi classifier, rồi dòng đầu trường License."""
    m = d.metadata
    if m.get("License-Expression"):
        return m["License-Expression"].strip()
    cls = [c.split("::")[-1].strip() for c in (m.get_all("Classifier") or []) if c.startswith("License ::")]
    if cls:
        return " AND ".join(cls)
    dong = (m.get("License") or "").strip().splitlines()
    return dong[0].strip() if dong else ""


def hop_le(bieu_thuc: str) -> bool:
    """Mỗi vế AND phải có ít nhất một lựa chọn (vế OR) nằm trong CHO_PHEP.

    >>> hop_le("BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0")
    True
    >>> hop_le("MIT OR GPL-2.0")
    True
    >>> hop_le("LGPL-2.1")
    False
    >>> hop_le("MIT AND GPL-3.0")
    False
    >>> hop_le("")
    False
    """
    if not bieu_thuc:
        return False
    for ve in re.split(r"\s+AND\s+", bieu_thuc):
        lua_chon = [p.strip(" ()").lower() for p in re.split(r"\s+OR\s+", ve)]
        if not any(p in CHO_PHEP for p in lua_chon):
            return False
    return True


def thanh_phan_kem(d: Distribution) -> list[tuple[str, str]]:
    """Các thành phần đóng gói kèm có dòng 'License:' thuộc họ GPL, dạng (tên, giấy phép)."""
    ra: list[tuple[str, str]] = []
    for f in d.files or []:
        ten_file = str(f).upper()
        if "LICEN" not in ten_file and "COPYING" not in ten_file:
            continue
        try:
            noi_dung = d.locate_file(f).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        ten = str(f)
        for dong in noi_dung.splitlines():
            if dong.startswith("Name:"):
                ten = dong[5:].strip()
            elif dong.startswith("License:") and HO_GPL.search(dong):
                ra.append((ten, dong[8:].strip()))
    return ra


def main() -> int:
    """In bảng Markdown, trả 1 nếu có gói không đạt."""
    bang = ["| Gói | Bản | Giấy phép chính | Kết quả | Thành phần kèm thuộc họ GPL |", "|---|---|---|---|---|"]
    khong_dat = []
    for d in sorted(distributions(), key=lambda d: d.metadata["Name"].lower()):
        gp = giay_phep_chinh(d)
        kem = thanh_phan_kem(d)
        dat = hop_le(gp) and all(NGOAI_LE.search(l) for _, l in kem)
        if not dat:
            khong_dat.append(d.metadata["Name"])
        ghi_chu = "; ".join(f"{t}: {l}" for t, l in kem)
        bang.append(f"| {d.metadata['Name']} | {d.version} | {gp or '(không rõ)'} | "
                    f"{'đạt' if dat else '**KHÔNG ĐẠT**'} | {ghi_chu} |")
    print("\n".join(bang))
    if khong_dat:
        print(f"\nKHÔNG ĐẠT: {', '.join(khong_dat)}", file=sys.stderr)
        return 1
    print(f"\nĐạt: {len(bang) - 2} gói.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
