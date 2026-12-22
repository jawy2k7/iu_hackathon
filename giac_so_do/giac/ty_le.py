"""Bước 4: liệt kê các tỷ lệ size, bỏ những tỷ lệ chắc chắn dài quá `dai_toi_da`."""
from __future__ import annotations

import itertools
from typing import Mapping, Sequence

from .cau_hinh import CauHinh
from .doc_rap import ChiTiet
from .hinh_hoc import dien_tich as dt_da_giac

TyLe = tuple[int, ...]  # số áo mỗi size, cùng thứ tự với CauHinh.sizes


def dien_tich(rap: Mapping[str, Sequence[ChiTiet]], ty_le: TyLe, cfg: CauHinh) -> float:
    """Tổng diện tích chi tiết của một sơ đồ có tỷ lệ size `ty_le` (mm²)."""
    return sum(n * dt_da_giac(ct.hinh) * ct.so_luong
               for s, n in zip(cfg.sizes, ty_le) for ct in rap[s])


def liet_ke_ty_le(rap: Mapping[str, Sequence[ChiTiet]], hieu_suat: float, cfg: CauHinh) -> list[TyLe]:
    """Mọi tỷ lệ có 1..ao_toi_da áo mà chiều dài ước tính (theo `hieu_suat`) không vượt dai_toi_da."""
    ds = []
    for r in itertools.product(range(cfg.ao_toi_da + 1), repeat=len(cfg.sizes)):
        if 1 <= sum(r) <= cfg.ao_toi_da and dien_tich(rap, r, cfg) / (cfg.kho_vai * hieu_suat) <= cfg.dai_toi_da:
            ds.append(r)
    return ds
