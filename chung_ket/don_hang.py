"""Đọc và kiểm file đề (mục 3.1): W, order, pieces."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

THU_TU_CO = ("S", "M", "L", "XL")
Dinh = list[tuple[float, float]]


class LoiDon(ValueError):
    """File đề sai; câu lỗi hiện thẳng cho người dùng."""


@dataclass(frozen=True)
class ChiTiet:
    """Một chi tiết rập của một cỡ, hình ở góc 0 độ."""

    id: str
    co: str
    so_luong: int
    dinh: Dinh = field(repr=False)

    @property
    def dien_tich(self) -> float:
        """Diện tích một miếng, mm²."""
        return dien_tich(self.dinh)


@dataclass(frozen=True)
class DonHang:
    """Một bộ dữ liệu: khổ vải, số sản phẩm từng cỡ, rập từng cỡ."""

    W: float
    dat: dict[str, int]
    rap: dict[str, dict[str, ChiTiet]] = field(repr=False)

    def dien_tich_bo(self, co: str) -> float:
        """Diện tích một bộ của một cỡ, mm²."""
        return sum(c.dien_tich * c.so_luong for c in self.rap[co].values())

    @property
    def tong_san_pham(self) -> int:
        return sum(self.dat.values())

    @property
    def tong_dien_tich(self) -> float:
        """Diện tích mọi chi tiết phải cắt của cả đơn, mm²."""
        return sum(n * self.dien_tich_bo(co) for co, n in self.dat.items())


def dien_tich(dinh: Dinh) -> float:
    """Diện tích đa giác. Ví dụ: hình chữ nhật 60 x 80 ra 4800."""
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(dinh, dinh[1:] + dinh[:1]))) / 2


def _nguyen(x: Any, ten: str, nho_nhat: int) -> int:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or x != int(x) or x < nho_nhat:
        raise LoiDon(f"{ten} phải là số nguyên từ {nho_nhat} trở lên, đang là {x!r}")
    return int(x)


def tu_dict(d: Any) -> DonHang:
    """Dựng đơn hàng từ nội dung JSON; báo lỗi rõ nếu thiếu hoặc sai."""
    if not isinstance(d, dict) or not {"W", "order", "pieces"} <= d.keys():
        raise LoiDon("File đề phải có đủ W, order và pieces")
    W = d["W"]
    if isinstance(W, bool) or not isinstance(W, (int, float)) or not W > 0:
        raise LoiDon("Khổ vải W phải là số dương")
    dat = {str(co): _nguyen(n, f"Số lượng cỡ {co}", 0) for co, n in d["order"].items()}
    dat = {co: n for co, n in sorted(dat.items(), key=lambda x: (THU_TU_CO.index(x[0]) if x[0] in THU_TU_CO else 99, x[0])) if n}
    if not dat:
        raise LoiDon("Đơn hàng chưa có cỡ nào có số lượng lớn hơn 0")
    rap: dict[str, dict[str, ChiTiet]] = {}
    for p in d["pieces"]:
        ten, co = str(p["id"]), str(p["size"])
        dinh = [(float(x), float(y)) for x, y in p["vertices"]]
        c = ChiTiet(ten, co, _nguyen(p["quantity"], f"quantity của {ten} cỡ {co}", 1), dinh)
        if len(dinh) < 3 or c.dien_tich <= 0:
            raise LoiDon(f"Chi tiết {ten} cỡ {co} không phải đa giác hợp lệ")
        if ten in rap.setdefault(co, {}):
            raise LoiDon(f"Chi tiết {ten} cỡ {co} bị lặp trong pieces")
        rap[co][ten] = c
    for co in dat:
        if co not in rap:
            raise LoiDon(f"Đơn đặt cỡ {co} nhưng không có rập cỡ này")
    return DonHang(float(W), dat, rap)


def doc(tep: str | Path) -> DonHang:
    """Đọc file đề .json."""
    try:
        return tu_dict(json.loads(Path(tep).read_text(encoding="utf-8")))
    except json.JSONDecodeError as e:
        raise LoiDon(f"File không phải JSON hợp lệ: {e}") from e


def thieu_chi_tiet(don: DonHang) -> dict[str, list[str]]:
    """Cỡ nào thiếu chi tiết mà cỡ khác có: báo cho người dùng ngay khi mở file."""
    moi = {ten for co in don.dat for ten in don.rap[co]}
    return {co: sorted(moi - don.rap[co].keys()) for co in don.dat if moi - don.rap[co].keys()}
