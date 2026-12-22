"""Bước 3: đọc rập DXF kiểu AAMA/ASTM. Mỗi chi tiết là một block: đường cắt layer 1, canh sợi layer 7.

So với tài liệu:
- nhận cả đường cắt vẽ bằng nhiều LINE/ARC/polyline hở (ghép lại bằng ezdxf.edgeminer);
- block có size không nằm trong đơn hàng thì bỏ qua, thay vì báo lỗi;
- đường cong đổi thành đa giác với sai số `dung_sai_cong` (mặc định 0,05 mm, tài liệu dùng 0,5 mm).
  File DXF xuất ra (xuat.py) dùng chính các đa giác này, nên khe đo trên đa giác cũng là khe khi cắt;
- đọc thêm dấu bấm (layer 4), đường bên trong (8), dấu dùi (13), đường may (14). Chúng đi theo đường cắt
  qua mọi phép xoay, phóng, dời, lật; không dùng khi giác.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from typing import Callable, Sequence

import ezdxf
from ezdxf import edgeminer, edgesmith
from ezdxf import path as dxfpath

from .hinh_hoc import DaGiac, Diem, dien_tich, doi, hop_bao, lam_sach, lat_doc, phong, tu_cat, xoay

LAYER_CAT, LAYER_CANH_SOI = "1", "7"
LAYER_DAU_BAM, LAYER_NOI_BO, LAYER_DAU_DUI, LAYER_DUONG_MAY = "4", "8", "13", "14"
LOAI_CANH = ("LINE", "ARC", "LWPOLYLINE", "POLYLINE", "SPLINE", "ELLIPSE")


@dataclass(frozen=True)
class ChiTiet:
    """Một loại chi tiết của một size. `hinh` đã xoay cho canh sợi nằm dọc trục x, góc hộp bao ở (0, 0).

    Bốn trường cuối cùng hệ tọa độ với `hinh`. Đường (nội bộ, may) là dãy điểm; đường kín lặp lại điểm đầu.
    """
    ten: str
    size: str
    hinh: DaGiac
    so_luong: int  # số chi tiết này trong một áo
    dau_bam: tuple[Diem, ...] = ()
    duong_noi_bo: tuple[DaGiac, ...] = ()
    dau_dui: tuple[Diem, ...] = ()
    duong_may: tuple[DaGiac, ...] = ()

    @property
    def ma(self) -> str:
        """Mã duy nhất trong một sơ đồ, dùng làm piece id cho nest."""
        return f"{self.ten}|{self.size}"


def bien_doi(ct: ChiTiet, f: Callable[[Sequence[Diem]], DaGiac]) -> ChiTiet:
    """Áp cùng một phép biến đổi điểm cho đường cắt và mọi dấu, đường đi kèm.

    >>> bien_doi(ChiTiet("A", "S", ((0, 0), (2, 0), (2, 1)), 1, dau_bam=((1, 0),)), lat_doc).dau_bam
    ((1, 0),)
    """
    return replace(ct, hinh=f(ct.hinh), dau_bam=f(ct.dau_bam), dau_dui=f(ct.dau_dui),
                   duong_noi_bo=tuple(f(d) for d in ct.duong_noi_bo),
                   duong_may=tuple(f(d) for d in ct.duong_may))


def _ve_goc(ct: ChiTiet) -> ChiTiet:
    """Dời cả chi tiết cho góc hộp bao của đường cắt về (0, 0)."""
    x0, y0, _, _ = hop_bao(ct.hinh)
    return bien_doi(ct, lambda p: doi(p, -x0, -y0))


def _dau(khoi, layer: str) -> tuple[Diem, ...]:
    """Các dấu trên một layer: POINT, tâm CIRCLE, hoặc điểm giữa LINE."""
    ra = []
    for e in khoi:
        if e.dxf.layer != layer:
            continue
        if e.dxftype() == "POINT":
            p = e.dxf.location
        elif e.dxftype() == "CIRCLE":
            p = e.ocs().to_wcs(e.dxf.center)
        elif e.dxftype() == "LINE":
            p = (e.dxf.start + e.dxf.end) / 2
        else:
            continue
        ra.append((p.x, p.y))
    return tuple(ra)


def _duong(khoi, layer: str, dung_sai: float) -> tuple[DaGiac, ...]:
    """Các đường trên một layer, đường cong đổi thành dãy điểm."""
    ra = []
    for e in khoi:
        if e.dxf.layer == layer and e.dxftype() in LOAI_CANH + ("CIRCLE",):
            d = tuple((p.x, p.y) for p in dxfpath.make_path(e).flattening(dung_sai))
            if len(d) >= 2:
                ra.append(d)
    return tuple(ra)


def _vong_cat(khoi, dung_sai: float) -> list[DaGiac]:
    """Mọi vòng kín trên layer đường cắt của block, đã đổi thành đa giác."""
    duong: list = []
    canh_ho = []
    for e in khoi:
        if e.dxf.layer != LAYER_CAT or e.dxftype() not in LOAI_CANH:
            continue
        if e.dxftype() in ("LWPOLYLINE", "POLYLINE") and e.is_closed:
            duong.append(dxfpath.make_path(e))
        else:
            canh_ho.append(e)
    if canh_ho:
        kho = edgeminer.Deposit(list(edgesmith.edges_from_entities_2d(canh_ho, gap_tol=1e-3)), gap_tol=1e-3)
        duong += [edgesmith.path2d_from_chain(c) for c in edgeminer.find_all_loops(kho, timeout=10)]
    return [lam_sach([(p.x, p.y) for p in d.flattening(dung_sai)]) for d in duong]


def _thong_tin(khoi) -> dict[str, str]:
    """Các dòng 'Khóa: giá trị' trong TEXT/MTEXT của block, khóa viết thường."""
    chu = [e.dxf.text for e in khoi.query("TEXT")] + [e.plain_text() for e in khoi.query("MTEXT")]
    return {k.strip().lower(): v.strip() for k, v in re.findall(r"([^:\n]+):([^\n]*)", "\n".join(chu))}


def doc_rap(ten_file: str, sizes: Sequence[str], ti_le: float = 1.0,
            dung_sai: float = 0.05) -> dict[str, list[ChiTiet]]:
    """Đọc DXF thành {size: [ChiTiet]}. `ti_le` = 25.4 nếu file dùng đơn vị inch.

    Báo ValueError khi block thiếu đường cắt hoặc canh sợi, đường cắt tự cắt nhau,
    trùng tên chi tiết trong một size, hoặc một size của đơn hàng không có rập.
    """
    rap: dict[str, list[ChiTiet]] = {s: [] for s in sizes}
    for khoi in ezdxf.readfile(ten_file).blocks:
        if khoi.name.startswith("*"):
            continue
        tt = _thong_tin(khoi)
        size = tt.get("size")
        if size not in rap:
            continue  # block không thuộc rập, hoặc size không có trong đơn hàng
        vong = [v for v in _vong_cat(khoi, dung_sai) if len(v) >= 3]
        canh_soi = [e for e in khoi.query("LINE") if e.dxf.layer == LAYER_CANH_SOI]
        if not vong or not canh_soi:
            raise ValueError(f"Block {khoi.name}: thiếu đường cắt (layer 1) hoặc canh sợi (layer 7)")
        hinh = max(vong, key=dien_tich)
        if tu_cat(hinh):
            raise ValueError(f"Block {khoi.name}: đường cắt tự cắt nhau")
        d = canh_soi[0].dxf.end - canh_soi[0].dxf.start
        goc = -math.degrees(math.atan2(d.y, d.x))

        # "1,1" nghĩa là 1 chi tiết thường và 1 chi tiết lật gương
        so = [int(x) for x in re.findall(r"\d+", tt.get("quantity", "1"))] or [1]
        tho = ChiTiet(tt.get("piece name", khoi.name), size, hinh, so[0],
                      dau_bam=_dau(khoi, LAYER_DAU_BAM), dau_dui=_dau(khoi, LAYER_DAU_DUI),
                      duong_noi_bo=_duong(khoi, LAYER_NOI_BO, dung_sai),
                      duong_may=_duong(khoi, LAYER_DUONG_MAY, dung_sai))
        ct = _ve_goc(bien_doi(tho, lambda p: phong(xoay(p, goc), ti_le)))
        moi = [ct]
        if len(so) > 1 and so[1]:
            moi.append(replace(_ve_goc(bien_doi(ct, lat_doc)), ten=ct.ten + "_LAT", so_luong=so[1]))
        for ct in moi:
            if ct.so_luong <= 0:
                continue
            if any(c.ten == ct.ten for c in rap[size]):
                raise ValueError(f"Size {size}: chi tiết {ct.ten} xuất hiện hai lần")
            rap[size].append(ct)
    thieu = [s for s in sizes if not rap[s]]
    if thieu:
        raise ValueError(f"Không có rập cho size {thieu}")
    return rap
