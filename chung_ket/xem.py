"""Tạo một trang HTML xem sơ đồ, đã nhúng sẵn dữ liệu, mở thẳng bằng trình duyệt không cần mạng.

Dùng: uv run python -m chung_ket.xem de.json ket_qua.json --out xem_don.html
"""

import argparse
import json
from pathlib import Path
from typing import Any

MAU = Path(__file__).with_name("xem.html")
CHO = '<script type="application/json" id="du-lieu"></script>'


def tao_trang(cac_don: list[dict[str, Any]]) -> str:
    """Nhúng danh sách {ten, de, kq, phut} vào trang mẫu. `<` được mã hóa để dữ liệu không phá trang."""
    trang = MAU.read_text(encoding="utf-8")
    if trang.count(CHO) != 1:
        raise ValueError("Trang mẫu thiếu chỗ nhúng dữ liệu")
    du_lieu = json.dumps(cac_don, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return trang.replace(CHO, CHO.replace("></", f">{du_lieu}</"))


def main(argv: list[str] | None = None) -> None:
    a = argparse.ArgumentParser(description="Tạo trang xem sơ đồ")
    a.add_argument("de", type=Path)
    a.add_argument("ket_qua", type=Path)
    a.add_argument("--out", type=Path, default=Path("xem_don.html"))
    t = a.parse_args(argv)
    don = {"ten": t.de.stem, "de": json.loads(t.de.read_text(encoding="utf-8")), "kq": json.loads(t.ket_qua.read_text(encoding="utf-8"))}
    t.out.write_text(tao_trang([don]), encoding="utf-8")
    print(f"Đã tạo {t.out}")


if __name__ == "__main__":
    main()
