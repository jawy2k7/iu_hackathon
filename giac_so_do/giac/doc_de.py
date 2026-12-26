"""Đọc file đề Vòng Chung kết (JSON `W`, `order`, `pieces`, mục 3.1) và đề xuất ba giới hạn người dùng để trống.

Khác đường nhập DXF ở chỗ luật do đề ấn định, không phải do người dùng chọn:
- `W` cố định; số sản phẩm từng cỡ phải đúng bằng đơn nên không cắt dư, mỗi bước 1 lớp.
- Chi tiết được chạm nhau. Dùng khe `KHE_CHAM` thay cho 0 vì với khe 0 bộ kiểm không phân biệt được chạm và chồng;
  0,001 mm nhỏ hơn sai số 0,01 mm của đề nên coi như không tốn vải.
- Chỉ xoay 0° hoặc 180° theo ba chế độ ở mục 4.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Iterable, Mapping, Sequence

from .doc_rap import ChiTiet
from .hinh_hoc import dien_tich, tu_cat

THU_TU_CO = ("S", "M", "L", "XL")
KHE_CHAM = 0.001  # mm

# Tên chế độ của đề -> `che_do_canh_soi`. "tu_do" của CauHinh là xoay 0-360 độ, đề cấm, nên "Tự do" của đề là "hai_chieu"
HUONG = {"mot_chieu": "mot_chieu", "moi_bo": "cung_chieu_ao", "tu_do": "hai_chieu"}

# Theo PROGRESS.md (EDA chung kết): đo mốc trên bàn 10 m, từ 4 bộ trở lên sơ đồ gần như không khít thêm
DAI_BAN_DE_XUAT = 10_000.0  # mm
HIEU_SUAT_UOC = 0.86
HIEU_SUAT_THAP = 0.75  # dùng khi suy chiều dài bàn từ số bộ: thà dư bàn còn hơn không xếp vừa
LOP_TRAN = 100  # số lớp đề xuất nhiều nhất, bằng mặc định sẵn có của CauHinh; người dùng vẫn nhập cao hơn được
SO_CHI_TIET_TOI_DA = 5000  # số mục trong pieces; nhiều hơn thì máy chủ và trình duyệt đều đứng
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
    canh_bao: tuple[str, ...] = ()  # điểm đáng ngờ trong file; vẫn giác được nên không chặn

    def dien_tich_bo(self, co: str, khe: float = 0.0) -> float:
        """Diện tích một bộ của cỡ `co`, mm². Có `khe` thì cộng dải rộng nửa khe chạy quanh từng chi tiết."""
        return sum((dien_tich(c.hinh) + khe / 2 * sum(map(math.dist, c.hinh, (*c.hinh[1:], c.hinh[0])))) * c.so_luong
                   for c in self.rap[co])

    @property
    def tong_san_pham(self) -> int:
        return sum(self.don_hang.values())

    def dien_tich_bo_tb(self, khe: float = 0.0) -> float:
        """Diện tích trung bình một bộ, tính theo số lượng đặt của từng cỡ, mm²."""
        return sum(n * self.dien_tich_bo(co, khe) for co, n in self.don_hang.items()) / self.tong_san_pham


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


@lru_cache(maxsize=1024)  # trang đọc lại file mỗi lần đổi giới hạn
def _bien_tu_cat(hinh: tuple[tuple[float, float], ...]) -> bool:
    """`tu_cat` sau khi bỏ đỉnh trùng liền kề (gồm cả đỉnh cuối lặp lại đỉnh đầu).

    >>> _bien_tu_cat(((0, 0), (2, 0), (2, 2), (2, 2), (0, 0))), _bien_tu_cat(((0, 0), (2, 2), (2, 0), (0, 2)))
    (False, True)
    """
    return tu_cat([p for i, p in enumerate(hinh) if p != hinh[i - 1]])


def doc_de(d: Any) -> DeThi:
    """Dựng `DeThi` từ nội dung JSON; sai hoặc thiếu thì báo `LoiDe`.

    >>> o = [[0, 0], [60, 0], [60, 80], [0, 80]]
    >>> de = doc_de({"W": 1500, "order": {"M": 30, "S": 60, "L": 0},
    ...              "pieces": [{"id": "R1", "size": c, "quantity": 1, "vertices": o} for c in "SM"]})
    >>> de.don_hang, de.dien_tich_bo_tb(), de.thieu
    ({'S': 60, 'M': 30}, 4800.0, {})
    """
    if not isinstance(d, Mapping) or not {"W", "order", "pieces"} <= d.keys():
        raise LoiDe("File đề phải có đủ W, order và pieces")
    if not _so(d["W"]) or d["W"] <= 0:
        raise LoiDe(f"Khổ vải W phải là số dương, đang là {d['W']!r}")
    if not isinstance(d["order"], Mapping) or not isinstance(d["pieces"], list):
        raise LoiDe("order phải là bảng {cỡ: số lượng} và pieces phải là danh sách")
    W = float(d["W"])
    dat: dict[str, int] = {}
    for khoa, n in d["order"].items():
        co = str(khoa).strip()
        if co in dat:
            raise LoiDe(f"Cỡ {co} bị lặp trong order")
        dat[co] = _nguyen(n, f"Số lượng cỡ {co}", 0)
    thu_tu = {co: k for k, co in enumerate(THU_TU_CO)}
    dat = {co: dat[co] for co in sorted(dat, key=lambda c: (thu_tu.get(c, len(thu_tu)), c)) if dat[co]}
    if not dat:
        raise LoiDe("Đơn hàng chưa có cỡ nào có số lượng lớn hơn 0")

    if len(d["pieces"]) > SO_CHI_TIET_TOI_DA:
        raise LoiDe(f"File đề có {len(d['pieces'])} mục trong pieces, nhiều hơn mức {SO_CHI_TIET_TOI_DA} mà phần mềm nhận")
    rap: dict[str, list[ChiTiet]] = {co: [] for co in dat}
    da_co: set[tuple[str, str]] = set()
    so_luong: dict[str, dict[str, int]] = {}  # {chi tiết: {cỡ: số lượng}}, gồm cả cỡ không đặt để đối chiếu
    for i, p in enumerate(d["pieces"], 1):
        c = _chi_tiet(p, i)
        so_luong.setdefault(c.ten, {}).setdefault(c.size, c.so_luong)
        if c.size not in rap:
            continue  # cỡ không đặt hàng thì không phải cắt
        if (c.ten, c.size) in da_co:
            raise LoiDe(f"Chi tiết {c.ten} cỡ {c.size} bị lặp trong pieces")
        cao = max(y for _, y in c.hinh)
        if cao > W:
            raise LoiDe(f"Chi tiết {c.ten} cỡ {c.size} rộng {cao:g} mm, lớn hơn khổ vải {W:g} mm")
        da_co.add((c.ten, c.size))
        rap[c.size].append(c)
    for co, ds in rap.items():
        if not ds:
            raise LoiDe(f"Đơn đặt cỡ {co} nhưng không có rập cỡ này")

    thieu = {co: sorted(so_luong.keys() - {c.ten for c in ds}) for co, ds in rap.items()}
    canh_bao = [f"Chi tiết {ten} có số lượng khác nhau giữa các cỡ: " + ", ".join(f"{co} {n}" for co, n in theo_co.items())
                for ten, theo_co in so_luong.items() if len(set(theo_co.values())) > 1]
    canh_bao += [f"Chi tiết {c.ten} cỡ {co} có đường biên tự cắt" for co, ds in rap.items() for c in ds if _bien_tu_cat(c.hinh)]
    return DeThi(W, dat, rap, {co: t for co, t in thieu.items() if t}, tuple(canh_bao))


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
                     dai: float | None = None, khe: float = 0.0) -> dict[str, float | int]:
    """Ba giới hạn sẽ dùng: giá trị người dùng nhập giữ nguyên, ô để trống (None) thì tính theo đơn này.

    Trả về cả `ban_toi_da`: đủ rộng để không chặn kế hoạch, vì đề không giới hạn số bàn trải. `khe` càng rộng thì mỗi bộ
    càng chiếm nhiều vải, nên cùng một bàn đề xuất ít bộ hơn.

    >>> o = [[0, 0], [1000, 0], [1000, 1000], [0, 1000]]
    >>> de = doc_de({"W": 1500, "order": {"M": 120}, "pieces": [{"id": "A", "size": "M", "quantity": 1, "vertices": o}]})
    >>> de_xuat_gioi_han(de)
    {'lop_toi_da': 10, 'ao_toi_da': 12, 'dai_toi_da': 10000.0, 'ban_toi_da': 4}
    >>> de_xuat_gioi_han(de, lop=5, bo=4)
    {'lop_toi_da': 5, 'ao_toi_da': 4, 'dai_toi_da': 4600.0, 'ban_toi_da': 9}
    >>> de_xuat_gioi_han(de, lop=1, bo=50, dai=1500)["ban_toi_da"]  # bàn chỉ xếp được một bộ
    123
    >>> de_xuat_gioi_han(de, khe=100)["ao_toi_da"], de_xuat_gioi_han(de, bo=4, khe=100)["dai_toi_da"]
    (10, 5300.0)
    """
    dai_nhat, ten_dai = max((max(x for x, _ in c.hinh), f"{c.ten} cỡ {c.size}") for ds in de.rap.values() for c in ds)
    if dai is not None and dai < dai_nhat:
        raise LoiDe(f"Bàn cắt {dai:g} mm ngắn hơn chi tiết {ten_dai} ({dai_nhat:g} mm)")
    if dai is None:
        lon_nhat = max(de.dien_tich_bo(co, khe) for co in de.rap)
        # Suy từ số bộ thì cộng thêm một chi tiết dài nhất: sơ đồ ít bộ hở nhiều ở cuối, có đề một bộ chỉ đạt 62%
        can = DAI_BAN_DE_XUAT if bo is None else bo * lon_nhat / (de.W * HIEU_SUAT_THAP) + dai_nhat
        dai = float(math.ceil(max(can, 1.05 * dai_nhat) / 100) * 100)
    bo_vua = max(1, min(int(dai * de.W * HIEU_SUAT_UOC / de.dien_tich_bo_tb(khe)), BO_TRAN, de.tong_san_pham))
    if bo is None:
        bo = bo_vua
    lop, ban = lop_va_ban(de.don_hang, min(bo, bo_vua), lop)
    return {"lop_toi_da": lop, "ao_toi_da": bo, "dai_toi_da": float(dai), "ban_toi_da": ban}


def goi_y_ty_le(don_hang: Mapping[str, int], bo: int) -> dict[str, int]:
    """Số bộ từng cỡ trên một sơ đồ `bo` bộ, chia theo tỷ lệ đơn hàng (phần dư lớn nhất được thêm trước).

    >>> goi_y_ty_le({"S": 200, "M": 275, "L": 250, "XL": 200}, 8), goi_y_ty_le({"S": 900, "M": 10}, 3)
    ({'S': 2, 'M': 2, 'L': 2, 'XL': 2}, {'S': 3, 'M': 0})
    """
    tong = sum(don_hang.values())
    ra = {co: bo * n // tong for co, n in don_hang.items()}
    for co in sorted(don_hang, key=lambda c: -(bo * don_hang[c] % tong))[:bo - sum(ra.values())]:
        ra[co] += 1
    return ra


def ket_qua_nop(rap: Mapping[str, Sequence[ChiTiet]], huong: str,
                so_do: Iterable[tuple[int, int, Sequence[tuple[str, str, float, Sequence[Sequence[float]]]]]]) -> dict[str, Any]:
    """File kết quả ở mục 3.2 của đề. Mỗi sơ đồ là (tổng số lớp, số bàn trải, [(cỡ, tên chi tiết, góc, đỉnh)]).

    Bộ giác không ghi chi tiết nào thuộc bộ nào nên ở đây ghép lại: cùng cỡ thì chi tiết nào ghép với chi tiết nào
    cũng được, riêng chế độ "Mỗi bộ 1 chiều" phải cùng góc. Không ghép đủ bộ thì báo `LoiDe`.

    >>> o = ((0.0, 0.0), (60.0, 0.0), (60.0, 80.0))
    >>> kq = ket_qua_nop({"S": [ChiTiet("R1", "S", o, 1)]}, "moi_bo", [(7, 2, [("S", "R1", 0.0, o), ("S", "R1", 180.0, o)])])
    >>> kq["markers"], [p["set_id"] for p in kq["placements"]]
    ([{'marker_id': 1, 'spreads': [4, 3]}], [1, 2])
    """
    sl = {(c.size, c.ten): c.so_luong for ds in rap.values() for c in ds}
    markers, placements = [], []
    for ma, (lop, ban, chi_tiet) in enumerate(so_do, 1):
        q, du = divmod(lop, ban)
        markers.append({"marker_id": ma, "spreads": [q + (i < du) for i in range(ban)]})
        dem: Counter[tuple[tuple[str, float], str]] = Counter()
        so_bo: dict[tuple[tuple[str, float], int], int] = {}
        for co, ten, goc, dinh in chi_tiet:
            nhom = (co, goc if huong == "moi_bo" else 0.0)
            bo = (nhom, dem[nhom, ten] // sl[co, ten])
            dem[nhom, ten] += 1
            placements.append({"marker_id": ma, "set_id": so_bo.setdefault(bo, len(so_bo) + 1), "size": co, "piece_id": ten,
                               "vertices": [[round(float(x), 6), round(float(y), 6)] for x, y in dinh]})
        for nhom in {n for n, _ in dem}:
            if len({dem[nhom, c.ten] / c.so_luong for c in rap[nhom[0]]}) != 1:
                raise LoiDe(f"Sơ đồ {ma}: không ghép được đủ bộ cỡ {nhom[0]}"
                            + (" vì có bộ gồm chi tiết khác chiều nhau" if huong == "moi_bo" else ""))
    return {"markers": markers, "placements": placements}
