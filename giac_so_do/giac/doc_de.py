"""Đọc file đề Vòng Chung kết (JSON `W`, `order`, `pieces`, mục 3.1) và đề xuất ba giới hạn người dùng để trống.

Khác đường nhập DXF ở chỗ luật do đề ấn định, không phải do người dùng chọn:
- `W` cố định; số sản phẩm từng cỡ phải đúng bằng đơn nên không cắt dư, mỗi bước 1 lớp.
- Chi tiết được chạm nhau. Dùng khe `KHE_CHAM` thay cho 0 vì với khe 0 bộ kiểm không phân biệt được chạm và chồng;
  0,001 mm nhỏ hơn sai số 0,01 mm của đề nên coi như không tốn vải.
- Chỉ xoay 0° hoặc 180° theo ba chế độ ở mục 4.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping

from .doc_rap import ChiTiet
from .hinh_hoc import dien_tich

THU_TU_CO = ("S", "M", "L", "XL")
KHE_CHAM = 0.001  # mm

# Tên chế độ của đề -> `che_do_canh_soi`. "tu_do" của CauHinh là xoay 0-360 độ, đề cấm, nên "Tự do" của đề là "hai_chieu"
HUONG = {"mot_chieu": "mot_chieu", "moi_bo": "cung_chieu_ao", "tu_do": "hai_chieu"}

# Theo PROGRESS.md (EDA chung kết): đo mốc trên bàn 10 m, từ 4 bộ trở lên sơ đồ gần như không khít thêm
DAI_BAN_DE_XUAT = 10_000.0  # mm
HIEU_SUAT_UOC = 0.86
HIEU_SUAT_THAP = 0.75  # dùng khi suy chiều dài bàn từ số bộ: thà dư bàn còn hơn không xếp vừa
LOP_TRAN = 100  # số lớp đề xuất nhiều nhất, bằng mặc định sẵn có của CauHinh; người dùng vẫn nhập cao hơn được
BO_TRAN = 50  # giới hạn `ao_toi_da` của bộ lập kế hoạch


class LoiDe(ValueError):
    """File đề sai hoặc giới hạn quá chặt; câu lỗi hiện thẳng cho người dùng."""


@dataclass(frozen=True)
class DeThi:
    """Một bộ dữ liệu của đề. `rap` chỉ gồm các cỡ có đặt hàng."""

    W: float
    don_hang: dict[str, int]
    rap: dict[str, list[ChiTiet]] = field(repr=False)
    thieu: dict[str, list[str]]  # {cỡ: chi tiết mà cỡ khác có nhưng cỡ này không có}

    def dien_tich_bo(self, co: str) -> float:
        """Diện tích một bộ của cỡ `co`, mm²."""
        return sum(dien_tich(c.hinh) * c.so_luong for c in self.rap[co])

    @property
    def tong_san_pham(self) -> int:
        return sum(self.don_hang.values())

    @property
    def dien_tich_bo_tb(self) -> float:
        """Diện tích trung bình một bộ, tính theo số lượng đặt của từng cỡ, mm²."""
        return sum(n * self.dien_tich_bo(co) for co, n in self.don_hang.items()) / self.tong_san_pham


def _so(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _nguyen(x: Any, ten: str, nho_nhat: int) -> int:
    if not _so(x) or x != int(x) or x < nho_nhat:
        raise LoiDe(f"{ten} phải là số nguyên từ {nho_nhat} trở lên, đang là {x!r}")
    return int(x)


def _chi_tiet(p: Any, thu_tu: int) -> ChiTiet:
    """Một mục của `pieces`. Giữ nguyên số đỉnh và thứ tự đỉnh, chỉ dời góc hộp bao về (0, 0)."""
    if not isinstance(p, Mapping) or not {"id", "size", "quantity", "vertices"} <= p.keys():
        raise LoiDe(f"Mục thứ {thu_tu} trong pieces phải có đủ id, size, quantity và vertices")
    ten, co = str(p["id"]).strip(), str(p["size"]).strip()
    if not ten or not co or "|" in ten or "|" in co:
        raise LoiDe(f"Mục thứ {thu_tu} trong pieces: id và size phải khác rỗng và không chứa ký tự '|'")
    nhan = f"{ten} cỡ {co}"
    dinh = p["vertices"]
    if not isinstance(dinh, list) or not all(isinstance(q, (list, tuple)) and len(q) == 2 and all(map(_so, q)) for q in dinh):
        raise LoiDe(f"Chi tiết {nhan}: vertices phải là danh sách [x, y]")
    if len(dinh) < 3 or dien_tich(dinh) <= 0:
        raise LoiDe(f"Chi tiết {nhan} không phải đa giác hợp lệ")
    x0, y0 = min(q[0] for q in dinh), min(q[1] for q in dinh)
    hinh = tuple((float(x - x0), float(y - y0)) for x, y in dinh)
    return ChiTiet(ten, co, hinh, _nguyen(p["quantity"], f"quantity của {nhan}", 1))


def doc_de(d: Any) -> DeThi:
    """Dựng `DeThi` từ nội dung JSON; sai hoặc thiếu thì báo `LoiDe`.

    >>> o = [[0, 0], [60, 0], [60, 80], [0, 80]]
    >>> de = doc_de({"W": 1500, "order": {"M": 30, "S": 60, "L": 0},
    ...              "pieces": [{"id": "R1", "size": c, "quantity": 1, "vertices": o} for c in "SM"]})
    >>> de.don_hang, de.dien_tich_bo_tb, de.thieu
    ({'S': 60, 'M': 30}, 4800.0, {})
    """
    if not isinstance(d, Mapping) or not {"W", "order", "pieces"} <= d.keys():
        raise LoiDe("File đề phải có đủ W, order và pieces")
    if not _so(d["W"]) or d["W"] <= 0:
        raise LoiDe(f"Khổ vải W phải là số dương, đang là {d['W']!r}")
    if not isinstance(d["order"], Mapping) or not isinstance(d["pieces"], list):
        raise LoiDe("order phải là bảng {cỡ: số lượng} và pieces phải là danh sách")
    W = float(d["W"])
    dat = {str(co).strip(): _nguyen(n, f"Số lượng cỡ {co}", 0) for co, n in d["order"].items()}
    thu_tu = {co: k for k, co in enumerate(THU_TU_CO)}
    dat = {co: dat[co] for co in sorted(dat, key=lambda c: (thu_tu.get(c, len(thu_tu)), c)) if dat[co]}
    if not dat:
        raise LoiDe("Đơn hàng chưa có cỡ nào có số lượng lớn hơn 0")

    rap: dict[str, list[ChiTiet]] = {co: [] for co in dat}
    for i, p in enumerate(d["pieces"], 1):
        c = _chi_tiet(p, i)
        if c.size not in rap:
            continue  # cỡ không đặt hàng thì không phải cắt
        if any(c.ten == x.ten for x in rap[c.size]):
            raise LoiDe(f"Chi tiết {c.ten} cỡ {c.size} bị lặp trong pieces")
        cao = max(y for _, y in c.hinh)
        if cao > W:
            raise LoiDe(f"Chi tiết {c.ten} cỡ {c.size} rộng {cao:g} mm, lớn hơn khổ vải {W:g} mm")
        rap[c.size].append(c)
    for co, ds in rap.items():
        if not ds:
            raise LoiDe(f"Đơn đặt cỡ {co} nhưng không có rập cỡ này")

    moi = {c.ten for ds in rap.values() for c in ds}
    thieu = {co: sorted(moi - {c.ten for c in ds}) for co, ds in rap.items()}
    return DeThi(W, dat, rap, {co: t for co, t in thieu.items() if t})


def lop_va_ban(don_hang: Mapping[str, int], bo: int, lop: int | None = None) -> tuple[int, int]:
    """Số lớp (tự tính khi None) và số bàn trải đủ chứa cả đơn khi mỗi sơ đồ có nhiều nhất `bo` bộ.

    >>> lop_va_ban({"S": 12, "M": 7}, 3), lop_va_ban({"S": 12, "M": 7}, 3, 1)
    ((7, 5), (1, 11))
    """
    tong = sum(don_hang.values())
    if lop is None:
        lop = min(LOP_TRAN, math.ceil(tong / bo))  # đủ để sơ đồ chính trải trong một bàn
    return lop, math.ceil(tong / (bo * lop)) + len(don_hang) + 2


def de_xuat_gioi_han(de: DeThi, lop: int | None = None, bo: int | None = None,
                     dai: float | None = None) -> dict[str, float | int]:
    """Ba giới hạn sẽ dùng: giá trị người dùng nhập giữ nguyên, ô để trống (None) thì tính theo đơn này.

    Trả về cả `ban_toi_da`: đủ rộng để không chặn kế hoạch, vì đề không giới hạn số bàn trải.

    >>> o = [[0, 0], [1000, 0], [1000, 1000], [0, 1000]]
    >>> de = doc_de({"W": 1500, "order": {"M": 120}, "pieces": [{"id": "A", "size": "M", "quantity": 1, "vertices": o}]})
    >>> de_xuat_gioi_han(de)
    {'lop_toi_da': 10, 'ao_toi_da': 12, 'dai_toi_da': 10000.0, 'ban_toi_da': 4}
    >>> de_xuat_gioi_han(de, lop=5, bo=4)
    {'lop_toi_da': 5, 'ao_toi_da': 4, 'dai_toi_da': 3600.0, 'ban_toi_da': 9}
    """
    dai_nhat, ten_dai = max((max(x for x, _ in c.hinh), f"{c.ten} cỡ {c.size}") for ds in de.rap.values() for c in ds)
    if dai is not None and dai < dai_nhat:
        raise LoiDe(f"Bàn cắt {dai:g} mm ngắn hơn chi tiết {ten_dai} ({dai_nhat:g} mm)")
    if dai is None:
        lon_nhat = max(map(de.dien_tich_bo, de.rap))
        can = DAI_BAN_DE_XUAT if bo is None else bo * lon_nhat / (de.W * HIEU_SUAT_THAP)
        dai = float(math.ceil(max(can, 1.05 * dai_nhat) / 100) * 100)
    if bo is None:
        bo = int(dai * de.W * HIEU_SUAT_UOC / de.dien_tich_bo_tb)
        bo = max(1, min(bo, BO_TRAN, de.tong_san_pham))
    lop, ban = lop_va_ban(de.don_hang, bo, lop)
    return {"lop_toi_da": lop, "ao_toi_da": bo, "dai_toi_da": float(dai), "ban_toi_da": ban}
