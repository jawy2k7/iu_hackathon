"""Bước 3: đọc rập DXF kiểu AAMA/ASTM. Mỗi chi tiết là một block: đường cắt layer 1, canh sợi layer 7.

So với tài liệu:
- nhận cả đường cắt vẽ bằng nhiều LINE/ARC/polyline hở (ghép lại bằng ezdxf.edgeminer);
- block có size không nằm trong đơn hàng thì bỏ qua, thay vì báo lỗi;
- đường cong đổi thành đa giác với sai số `dung_sai_cong` (mặc định 0,05 mm, tài liệu dùng 0,5 mm).
  File DXF xuất ra (xuat.py) dùng chính các đa giác này, nên khe đo trên đa giác cũng là khe khi cắt;
- đọc thêm dấu bấm (layer 4), đường bên trong (8), dấu dùi (13), đường may (14). Chúng đi theo đường cắt
  qua mọi phép xoay, phóng, dời, lật; không dùng khi giác.

Chuẩn sản xuất:
- dấu bấm chữ V/T (polyline hoặc chuỗi LINE trên layer 4) giữ nguyên hình trong `dau_bam_net`;
- rập vẽ nửa có đường gập (layer 11, hoặc LINE có chữ fold/mirror/gấp đôi) được mở đôi ngay khi đọc;
- mã vải (CHINH/LOT/KEO) đọc từ Fabric/Material/Category hoặc tên block;
- `doc_rap_kem_rul` nhảy size từ một size mẫu theo file .rul;
- `tu_sua_tu_cat=True` sửa đường cắt tự cắt nhau, chỉ phình ra ngoài.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

import ezdxf
from ezdxf import edgeminer, edgesmith
from ezdxf import path as dxfpath

from .hinh_hoc import (DaGiac, Diem, _cach_doan, _nam_trong, dien_tich, dien_tich_co_dau, doi, hop_bao, lam_sach,
                       lat_doc, noi_da_giac, phong, tu_cat, xoay)

LAYER_CAT, LAYER_CANH_SOI = "1", "7"
LAYER_DAU_BAM, LAYER_NOI_BO, LAYER_DAU_DUI, LAYER_DUONG_MAY = "4", "8", "13", "14"
LAYER_DIEM_NHAY, LAYER_FOLD = "2", "11"
LOAI_CANH = ("LINE", "ARC", "LWPOLYLINE", "POLYLINE", "SPLINE", "ELLIPSE")

DUNG_SAI_FOLD_MM = 0.5  # đường gập lệch cạnh biên tối đa bấy nhiêu thì vẫn coi là trùng
DINH_NET_TOI_DA = 5     # số đỉnh tối đa của một nét dấu bấm
MA_VAI_CHUAN = {
    "SELF": "CHINH", "SHELL": "CHINH", "MAIN": "CHINH", "BODY": "CHINH", "CHINH": "CHINH",
    "LINING": "LOT", "LOT": "LOT",
    "INTERLINING": "KEO", "FUSING": "KEO", "FUSE": "KEO", "KEO": "KEO",
}


@dataclass(frozen=True)
class ChiTiet:
    """Một loại chi tiết của một size. `hinh` đã xoay cho canh sợi nằm dọc trục x, góc hộp bao ở (0, 0).

    Các dấu và đường cùng hệ tọa độ với `hinh`. Đường (nội bộ, may) là dãy điểm; đường kín lặp lại điểm đầu.
    `dau_bam_net` là các dấu bấm có hình (V, T): mỗi dấu một nét 2–5 đỉnh.
    """
    ten: str
    size: str
    hinh: DaGiac
    so_luong: int  # số chi tiết này trong một áo
    dau_bam: tuple[Diem, ...] = ()
    duong_noi_bo: tuple[DaGiac, ...] = ()
    dau_dui: tuple[Diem, ...] = ()
    duong_may: tuple[DaGiac, ...] = ()
    dau_bam_net: tuple[DaGiac, ...] = ()
    ma_vai: str = "CHINH"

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
                   duong_may=tuple(f(d) for d in ct.duong_may),
                   dau_bam_net=tuple(f(d) for d in ct.dau_bam_net))


def _ve_goc(ct: ChiTiet) -> ChiTiet:
    """Dời cả chi tiết cho góc hộp bao của đường cắt về (0, 0)."""
    x0, y0, _, _ = hop_bao(ct.hinh)
    return bien_doi(ct, lambda p: doi(p, -x0, -y0))


# ---------------------------------------------------------------------------
# Sửa đường cắt tự cắt nhau (chỉ phình ra ngoài)
# ---------------------------------------------------------------------------

def _cac_canh(pts: Sequence[Diem]) -> list[tuple[Diem, Diem]]:
    return [(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]


def _bao_loi(pts: Iterable[Diem]) -> DaGiac:
    """Bao lồi ngược chiều kim đồng hồ (Andrew monotone chain).

    >>> _bao_loi([(0, 0), (2, 0), (1, 1), (2, 2), (0, 2)])
    ((0, 0), (2, 0), (2, 2), (0, 2))
    """
    ds = sorted(set(pts))
    if len(ds) < 3:
        return tuple(ds)

    def nua(day: Iterable[Diem]) -> list[Diem]:
        ra: list[Diem] = []
        for p in day:
            while len(ra) >= 2 and ((ra[-1][0] - ra[-2][0]) * (p[1] - ra[-2][1])
                                    - (ra[-1][1] - ra[-2][1]) * (p[0] - ra[-2][0])) <= 0:
                ra.pop()
            ra.append(p)
        return ra[:-1]

    return tuple(nua(ds) + nua(reversed(ds)))


def _giao_doan(a: Diem, b: Diem, c: Diem, d: Diem) -> Diem | None:
    """Giao điểm của hai đoạn không song song, None nếu không cắt."""
    rx, ry, sx, sy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    mau = rx * sy - ry * sx
    if abs(mau) < 1e-12:
        return None
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / mau
    u = ((c[0] - a[0]) * ry - (c[1] - a[1]) * rx) / mau
    if -1e-12 <= t <= 1 + 1e-12 and -1e-12 <= u <= 1 + 1e-12:
        return a[0] + t * rx, a[1] + t * ry
    return None


def _cham(c1: tuple[Diem, Diem], c2: tuple[Diem, Diem]) -> bool:
    """Hai đoạn cắt hoặc chạm nhau, kể cả khi nằm chồng lên nhau."""
    return (_giao_doan(*c1, *c2) is not None or any(_cach_doan(p, *c2) <= 1e-9 for p in c1)
            or any(_cach_doan(p, *c1) <= 1e-9 for p in c2))


def _bien_ngoai(canh: Sequence[tuple[Diem, Diem]], tol: float = 1e-7) -> list[Diem]:
    """Biên ngoài (ngược chiều kim đồng hồ) của một tập đoạn thẳng liên thông.

    Đoạn được chẻ tại mọi giao điểm, rồi đi men theo mặt ngoài. Điểm thắt nút được đi qua nhiều lần.
    """
    nut: list[Diem] = []

    def lay_nut(p: Diem) -> Diem:
        for q in nut:
            if abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol:
                return q
        nut.append(p)
        return p

    canh = [(lay_nut(a), lay_nut(b)) for a, b in canh]
    dinh_goc = list(nut)
    che: list[list[Diem]] = [[a, b] for a, b in canh]
    for i, (a, b) in enumerate(canh):
        che[i] += [p for p in dinh_goc if _cach_doan(p, a, b) <= tol]
        for j in range(i + 1, len(canh)):
            p = _giao_doan(a, b, *canh[j])
            if p is not None:
                q = lay_nut(p)
                che[i].append(q)
                che[j].append(q)
    ke: dict[Diem, set[Diem]] = {}
    for (a, _), ds in zip(canh, che):
        ds = sorted(set(ds), key=lambda p: math.dist(a, p))
        for p, q in zip(ds, ds[1:]):
            ke.setdefault(p, set()).add(q)
            ke.setdefault(q, set()).add(p)

    # Từ điểm trái nhất, luôn rẽ sang cạnh đầu tiên gặp khi quay ngược chiều kim đồng hồ từ hướng vừa tới
    dau = min(ke)
    truoc, nay, huong_ve = None, dau, math.pi
    ra = [dau]
    for _ in range(2 * sum(len(v) for v in ke.values()) + 5):
        def quay(q: Diem) -> float:
            g = (math.atan2(q[1] - nay[1], q[0] - nay[0]) - huong_ve) % (2 * math.pi)
            return g if q != truoc and g > 1e-12 else 2 * math.pi
        sau = min(ke[nay], key=quay)
        if len(ra) > 1 and nay == dau and sau == ra[1]:
            return ra[:-1]
        ra.append(sau)
        huong_ve = math.atan2(nay[1] - sau[1], nay[0] - sau[0])
        truoc, nay = nay, sau
    return ra


def _bac_cau(bien: Sequence[Diem], eps: float) -> DaGiac:
    """Tại điểm thắt nút (biên đi qua nhiều lần), nối tắt qua góc lõm để chỗ thắt có bề rộng."""
    n = len(bien)
    lan: dict[Diem, int] = {}
    for p in bien:
        lan[p] = lan.get(p, 0) + 1
    ra: list[Diem] = []
    for i, p in enumerate(bien):
        a, b = bien[i - 1], bien[(i + 1) % n]
        lom = (p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0]) < 0
        if lan[p] == 1 or not lom:
            ra.append(p)
            continue
        e = min(eps, math.dist(a, p) / 4, math.dist(b, p) / 4)
        for q in (a, b):
            k = e / math.dist(p, q)
            ra.append((p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k))
    return lam_sach(ra)


def _bao_het(hinh: Sequence[Diem], diem: Iterable[Diem], tol: float = 1e-6) -> bool:
    """Mọi điểm nằm trong hoặc trên biên đa giác."""
    return all(_nam_trong(p, hinh) or any(_cach_doan(p, a, b) <= tol for a, b in _cac_canh(hinh)) for p in diem)


def _bao_loi_vong_xoan(p: DaGiac) -> list[tuple[Diem, Diem]]:
    """Cạnh bao lồi cục bộ của từng vòng xoắn: đoạn biên ngắn hơn nằm giữa hai cạnh cắt nhau."""
    n, canh = len(p), _cac_canh(p)
    dai = [math.dist(a, b) for a, b in canh]
    ra: list[tuple[Diem, Diem]] = []
    for i in range(n):
        for j in range(i + 2, n):
            if (i == 0 and j == n - 1) or not _cham(canh[i], canh[j]):
                continue
            chi_so = range(i, j + 2) if sum(dai[i:j + 1]) <= sum(dai) / 2 else range(j, i + n + 2)
            bao = _bao_loi(p[k % n] for k in chi_so)
            if len(bao) >= 3:
                ra += _cac_canh(bao)
    return ra


def _bu_dien_tich(hinh: DaGiac, can: float) -> DaGiac | None:
    """Vòng xoắn cùng chiều bị tính diện tích hai lần, nên biên ngoài có thể nhỏ hơn số gốc một chút: nới đều
    cho đủ. Thiếu quá 5% thì trả None (dùng bao lồi thay vì nới dày)."""
    thieu = can - dien_tich(hinh)
    if thieu <= 0:
        return hinh
    if thieu > 0.05 * can:
        return None
    d = thieu / sum(math.dist(a, b) for a, b in _cac_canh(hinh))
    for _ in range(8):
        try:
            moi = noi_da_giac(hinh, d)
        except ValueError:
            return None
        if dien_tich(moi) >= can and not tu_cat(moi):
            return moi
        d *= 2
    return None


def lam_sach_tu_cat_phinh_ngoai(pts: Sequence[Diem]) -> DaGiac:
    """Đa giác đơn bao trọn một đường cắt tự cắt nhau; hình đã đơn thì giữ nguyên.

    Lấy biên ngoài của đường cắt, bắc cầu ở điểm thắt nút; chưa được thì thêm bao lồi cục bộ của vòng xoắn,
    cuối cùng mới dùng bao lồi cả hình. Kết quả luôn: không tự cắt; diện tích >= diện tích gốc; mọi đỉnh gốc
    nằm trong hoặc trên biên. Riêng đường vẽ chồng gần trọn hai lần có diện tích theo công thức dây giày lớn
    hơn cả bao lồi; khi đó diện tích gốc được hiểu là không vượt quá bao lồi.

    >>> kq = lam_sach_tu_cat_phinh_ngoai([(0, 0), (10, 10), (10, 0), (0, 10)])
    >>> tu_cat(kq), dien_tich(kq) >= 50
    (False, True)
    """
    p = lam_sach(pts)
    bao = _bao_loi(p)
    if len(bao) < 3 or dien_tich(bao) < 1e-9:
        raise ValueError("Đường cắt không bao được vùng nào (các đỉnh trùng hoặc thẳng hàng)")
    if not tu_cat(p):
        return p
    can = min(dien_tich(p), dien_tich(bao))
    for them in (False, True):
        bien = _bien_ngoai(_cac_canh(p) + (_bao_loi_vong_xoan(p) if them else []))
        for eps in (0.5, 0.05, 0.005):
            kq = _bac_cau(bien, eps)
            if len(kq) < 3 or tu_cat(kq) or not _bao_het(kq, p):
                continue
            du = _bu_dien_tich(kq, can)
            if du is not None:
                return du
    return bao


# ---------------------------------------------------------------------------
# Đọc dấu, đường, chữ trong block
# ---------------------------------------------------------------------------

def _dau(khoi, layer: str, bo_qua: frozenset[int] = frozenset()) -> tuple[Diem, ...]:
    """Các dấu trên một layer: POINT, tâm CIRCLE, hoặc điểm giữa LINE. `bo_qua`: id() các LINE đã dùng việc khác."""
    ra = []
    for e in khoi:
        if e.dxf.layer != layer or id(e) in bo_qua:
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


def _gon_net(d: Sequence[Diem], toi_da: int = DINH_NET_TOI_DA) -> DaGiac:
    """Bớt đỉnh trong (đỉnh tạo tam giác nhỏ nhất trước) cho tới khi nét còn `toi_da` đỉnh."""
    ra = list(d)
    while len(ra) > toi_da:
        k = min(range(1, len(ra) - 1), key=lambda i: dien_tich(ra[i - 1:i + 2]))
        del ra[k]
    return tuple(ra)


def _di_het_canh(goc: Diem, ke: Mapping[Diem, Sequence[Diem]]) -> tuple[list[Diem], set[Diem]]:
    """Một nét đi hết các cạnh nối với `goc`, quay lui khi gặp nhánh, và tập nút đã qua.

    Chữ T cho 5 đỉnh: chân, giữa, trái, giữa, phải.
    """
    duong, da_qua, tham, moi_nhat = [goc], set(), {goc}, 1

    def di(p: Diem) -> None:
        nonlocal moi_nhat
        for q in ke[p]:
            if frozenset((p, q)) in da_qua:
                continue
            da_qua.add(frozenset((p, q)))
            duong.append(q)
            moi_nhat = len(duong)
            if q not in tham:
                tham.add(q)
                di(q)
            duong.append(p)

    di(goc)
    return duong[:moi_nhat], tham


def _net_bam(khoi, dung_sai: float, noi: float = 0.01) -> tuple[tuple[DaGiac, ...], frozenset[int]]:
    """Dấu bấm có hình trên layer 4: polyline, hoặc từ hai LINE nối nhau trở lên (chữ V, chữ T).

    Trả thêm id() các LINE đã gộp thành nét, để không đọc lại thành dấu điểm.
    """
    net: list[DaGiac] = []
    doan = []
    for e in khoi:
        if e.dxf.layer != LAYER_DAU_BAM:
            continue
        if e.dxftype() in ("LWPOLYLINE", "POLYLINE"):
            d = [(p.x, p.y) for p in dxfpath.make_path(e).flattening(dung_sai)]
            if len(d) >= 2:
                net.append(_gon_net(d))
        elif e.dxftype() == "LINE":
            doan.append((e, (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)))

    # Đồ thị các LINE: đầu đoạn này chạm đầu hoặc thân đoạn kia (thân chữ T) là nối nhau
    nut: list[Diem] = []

    def lay_nut(p: Diem) -> Diem:
        q = next((q for q in nut if math.dist(p, q) <= noi), None)
        if q is None:
            nut.append(p)
        return p if q is None else q

    doan = [(e, lay_nut(a), lay_nut(b)) for e, a, b in doan]
    ke: dict[Diem, list[Diem]] = {p: [] for p in nut}
    for _, a, b in doan:
        tren = sorted((p for p in nut if _cach_doan(p, a, b) <= noi), key=lambda p: math.dist(a, p))
        for p, q in zip(tren, tren[1:]):
            ke[p].append(q)
            ke[q].append(p)

    da_di: set[Diem] = set()
    da_gop: set[int] = set()
    for goc in sorted(nut, key=lambda p: len(ke[p])):  # bắt đầu từ đầu mút
        if goc in da_di:
            continue
        duong, nhom = _di_het_canh(goc, ke)
        da_di |= nhom
        thanh_vien = [e for e, a, _ in doan if a in nhom]
        if len(thanh_vien) >= 2:
            da_gop |= {id(e) for e in thanh_vien}
            net.append(_gon_net(duong))
    return tuple(net), frozenset(da_gop)


def _duong(khoi, layer: str, dung_sai: float, bo_qua: frozenset[int] = frozenset()) -> tuple[DaGiac, ...]:
    """Các đường trên một layer, đường cong đổi thành dãy điểm."""
    ra = []
    for e in khoi:
        if e.dxf.layer == layer and id(e) not in bo_qua and e.dxftype() in LOAI_CANH + ("CIRCLE",):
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


def _chu(khoi) -> list[tuple[str, Diem, str]]:
    """Mọi TEXT/MTEXT của block: (nội dung, điểm đặt, layer)."""
    return ([(e.dxf.text, (e.dxf.insert.x, e.dxf.insert.y), e.dxf.layer) for e in khoi.query("TEXT")]
            + [(e.plain_text(), (e.dxf.insert.x, e.dxf.insert.y), e.dxf.layer) for e in khoi.query("MTEXT")])


def _thong_tin(khoi) -> dict[str, str]:
    """Các dòng 'Khóa: giá trị' trong TEXT/MTEXT của block, khóa viết thường."""
    chu = "\n".join(c for c, _, _ in _chu(khoi))
    return {k.strip().lower(): v.strip() for k, v in re.findall(r"([^:\n]+):([^\n]*)", chu)}


def _khong_dau(s: str) -> str:
    """Bỏ dấu tiếng Việt.

    >>> _khong_dau("Gấp đôi")
    'Gap doi'
    """
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if not unicodedata.combining(c))


def _ma_vai_chuan(chu: str) -> str | None:
    """Mã vải chuẩn nếu chuỗi có một từ khóa quen thuộc.

    >>> _ma_vai_chuan("Lining - polyester"), _ma_vai_chuan("DENIM")
    ('LOT', None)
    """
    return next((MA_VAI_CHUAN[t] for t in re.split(r"[^A-Z0-9]+", _khong_dau(chu).upper()) if t in MA_VAI_CHUAN), None)


def _tim_ma_vai(tt: Mapping[str, str], ten_block: str) -> str:
    """Mã vải: từ khóa trong Fabric/Material/Category, rồi tên vải ghi tay, rồi tên block, mặc định CHINH."""
    gon = {k: " ".join(tt.get(k, "").upper().split()) for k in ("fabric", "material", "category")}
    for v in gon.values():
        if ma := _ma_vai_chuan(v):
            return ma
    return gon["fabric"] or gon["material"] or _ma_vai_chuan(ten_block) or gon["category"] or "CHINH"


def tach_rap_theo_ma_vai(rap: Mapping[str, Sequence[ChiTiet]]) -> dict[str, dict[str, list[ChiTiet]]]:
    """Chia rập theo mã vải: {ma_vai: {size: [ChiTiet]}}. Size không có chi tiết của mã vải đó thì không có khóa.

    >>> h = ((0.0, 0.0), (9.0, 0.0), (9.0, 5.0))
    >>> tach = tach_rap_theo_ma_vai({"S": [ChiTiet("A", "S", h, 1), ChiTiet("B", "S", h, 1, ma_vai="LOT")]})
    >>> {ma: [c.ten for c in r["S"]] for ma, r in tach.items()}
    {'CHINH': ['A'], 'LOT': ['B']}
    """
    ra: dict[str, dict[str, list[ChiTiet]]] = {}
    for size, ds in rap.items():
        for ct in ds:
            ra.setdefault(ct.ma_vai, {}).setdefault(size, []).append(ct)
    return ra


# ---------------------------------------------------------------------------
# Mở đôi rập vẽ nửa theo đường gập (tiền xử lý CAD, không phải lật khi giác)
# ---------------------------------------------------------------------------

def _canh_trung(hinh: Sequence[Diem], fold: tuple[Diem, Diem], tol: float) -> tuple[int, int] | None:
    """Đoạn biên thẳng trùng đường gập: chỉ số đỉnh (đầu, cuối) theo chiều đa giác, None nếu không có.

    Đường gập được phép ngắn hơn hoặc dài hơn cạnh biên, nhưng phải nằm trên cùng một đường thẳng.
    """
    n, (a, b) = len(hinh), fold
    dai = math.dist(a, b)
    if n < 3 or dai <= tol:
        return None
    ux, uy = (b[0] - a[0]) / dai, (b[1] - a[1]) / dai
    doc = [(p[0] - a[0]) * ux + (p[1] - a[1]) * uy for p in hinh]
    gan = [abs((p[1] - a[1]) * ux - (p[0] - a[0]) * uy) <= tol for p in hinh]

    def thang(i: int, chieu: float) -> bool:
        """Cạnh thứ i nằm dọc đường gập và đi theo `chieu` (lệch hướng dưới khoảng 3°)."""
        j = (i + 1) % n
        return gan[i] and gan[j] and (doc[j] - doc[i]) * chieu > 0.9986 * math.dist(hinh[i], hinh[j])

    ung_vien = [i for i in range(n) if thang(i, 1) or thang(i, -1)]
    for i in sorted(ung_vien, key=lambda i: -math.dist(hinh[i], hinh[(i + 1) % n])):
        chieu = 1 if thang(i, 1) else -1
        dau, cuoi = i, (i + 1) % n
        while thang((dau - 1) % n, chieu) and (dau - 1) % n != cuoi:
            dau = (dau - 1) % n
        while thang(cuoi, chieu) and (cuoi + 1) % n != dau:
            cuoi = (cuoi + 1) % n
        p, q = hinh[dau], hinh[cuoi]
        if (max(_cach_doan(a, p, q), _cach_doan(b, p, q)) <= tol
                or max(_cach_doan(p, a, b), _cach_doan(q, a, b)) <= tol):
            return dau, cuoi
    return None


def _tim_fold(khoi, hinh: DaGiac, tol: float) -> tuple[tuple[Diem, Diem] | None, frozenset[int]]:
    """Đường gập của block và id() của thực thể vẽ nó (để không cắt nhầm đường gập như đường bên trong)."""
    doan = [(e, (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)) for e in khoi.query("LINE")]
    for e in khoi.query("LWPOLYLINE"):
        d = [(p.x, p.y) for p in dxfpath.make_path(e).flattening(tol)]
        if e.dxf.layer == LAYER_FOLD and len(d) >= 2 and all(_cach_doan(p, d[0], d[-1]) <= tol for p in d):
            doan.append((e, d[0], d[-1]))
    trung = {id(e) for e, a, b in doan if _canh_trung(hinh, (a, b), tol)}
    for e, a, b in doan:
        if e.dxf.layer == LAYER_FOLD and id(e) in trung:
            return (a, b), frozenset({id(e)})

    for chu, cho, _ in _chu(khoi):
        # Bỏ dòng thông tin kiểu "Piece Name: FOLD POCKET"
        dong = [d for d in _khong_dau(chu).lower().splitlines()
                if not re.match(r"\s*(piece name|size|quantity|category|fabric|material)\s*:", d)]
        if not re.search(r"fold|mirror|gap doi", "\n".join(dong)):
            continue
        # Chữ thuộc về LINE gần nhất; nếu đó là đường gập bên trong rập (không trùng biên) thì không mở đôi
        gan = sorted((x for x in doan if id(x[0]) in trung or x[0].dxf.layer not in (LAYER_CANH_SOI, LAYER_CAT)),
                     key=lambda x: (round(_cach_doan(cho, x[1], x[2]), 6), id(x[0]) not in trung,
                                    x[0].dxf.layer == LAYER_CAT))
        if gan and id(gan[0][0]) in trung:
            e, a, b = gan[0]
            return (a, b), frozenset({id(e)})
    return None, frozenset()


def _doi_xung(p: Diem, a: Diem, b: Diem) -> Diem:
    """Điểm đối xứng của p qua đường thẳng ab.

    >>> _doi_xung((3.0, 1.0), (0.0, 0.0), (0.0, 5.0))
    (-3.0, 1.0)
    """
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
    return 2 * (a[0] + t * dx) - p[0], 2 * (a[1] + t * dy) - p[1]


def _mo_vong(hinh: Sequence[Diem], dau: int, cuoi: int) -> DaGiac:
    """Mở đôi vòng kín qua cạnh dau->cuoi, bỏ hai đỉnh trục nếu chúng thành thẳng hàng."""
    n, a, b = len(hinh), hinh[dau], hinh[cuoi]
    nua = [hinh[(cuoi + k) % n] for k in range((dau - cuoi) % n + 1)]
    ra = nua + [_doi_xung(p, a, b) for p in reversed(nua[1:-1])]
    m = len(ra)
    return lam_sach([p for i, p in enumerate(ra) if i not in (0, len(nua) - 1)
                     or _cach_doan(p, ra[i - 1], ra[(i + 1) % m]) > 1e-9])


def _mo_duong(d: DaGiac, a: Diem, b: Diem, tol: float) -> list[DaGiac]:
    """Mở đôi một đường đi kèm: đường chạm trục thì nối liền với ảnh của nó, còn lại thành hai đường."""
    def tren_truc(p: Diem) -> bool:
        return math.dist(p, _doi_xung(p, a, b)) <= 2 * tol

    anh = tuple(_doi_xung(p, a, b) for p in d)
    if all(min(math.dist(p, q) for q in d) <= tol for p in anh):
        return [d]  # nằm trên trục, hoặc đã đối xứng qua trục
    if math.dist(d[0], d[-1]) <= 1e-9:
        canh = _canh_trung(d[:-1], (a, b), tol)
        if canh is None:
            return [d, anh]
        kin = _mo_vong(d[:-1], *canh)
        return [kin + kin[:1]]
    if tren_truc(d[-1]):
        noi = d + anh[-2::-1]
        return [noi[:-1] + noi[:1] if tren_truc(d[0]) else noi]
    if tren_truc(d[0]):
        return [anh[:0:-1] + d]
    return [d, anh]


def _mo_doi(ct: ChiTiet, fold: tuple[Diem, Diem], tol: float) -> ChiTiet:
    """Mở đối xứng nửa rập (đường cắt và mọi dấu, đường) qua cạnh gập. Kết quả ngược chiều kim đồng hồ."""
    canh = _canh_trung(ct.hinh, fold, tol)
    if canh is None:
        raise ValueError(f"Chi tiết {ct.ten}, size {ct.size}: đường gập không còn trùng cạnh biên")
    a, b = ct.hinh[canh[0]], ct.hinh[canh[1]]
    hinh = _mo_vong(ct.hinh, *canh)

    def mo_dau(ds: Sequence[Diem]) -> tuple[Diem, ...]:
        ra: list[Diem] = []
        for p in ds:
            q = _doi_xung(p, a, b)
            ra += [p] if math.dist(p, q) <= 2 * tol else [p, q]
        return tuple(ra)

    def mo_net(d: DaGiac) -> list[DaGiac]:
        ra = _mo_duong(d, a, b, tol)
        return ra if all(len(x) <= DINH_NET_TOI_DA for x in ra) else [d, tuple(_doi_xung(p, a, b) for p in d)]

    return replace(ct, hinh=hinh if dien_tich_co_dau(hinh) > 0 else hinh[::-1],
                   dau_bam=mo_dau(ct.dau_bam), dau_dui=mo_dau(ct.dau_dui),
                   duong_noi_bo=tuple(x for d in ct.duong_noi_bo for x in _mo_duong(d, a, b, tol)),
                   duong_may=tuple(x for d in ct.duong_may for x in _mo_duong(d, a, b, tol)),
                   dau_bam_net=tuple(x for d in ct.dau_bam_net for x in mo_net(d)))


# ---------------------------------------------------------------------------
# Đọc rập
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _RapTho:
    """Một block vừa đọc, còn ở tọa độ của file: chưa sửa, chưa mở đôi, chưa xoay theo canh sợi."""
    ct: ChiTiet
    so_lat: int
    goc: float  # góc xoay để canh sợi nằm dọc trục x
    fold: tuple[Diem, Diem] | None
    ten_block: str


def _doc_khoi(khoi, tt: Mapping[str, str], size: str, ti_le: float, dung_sai: float,
              tu_sua: bool, mo_doi_fold: bool) -> _RapTho:
    """Đọc một block thành rập thô. Báo ValueError khi thiếu đường cắt hoặc canh sợi."""
    vong = [v for v in _vong_cat(khoi, dung_sai) if len(v) >= 3]
    canh_soi = [e for e in khoi.query("LINE") if e.dxf.layer == LAYER_CANH_SOI]
    if not vong or not canh_soi:
        raise ValueError(f"Block {khoi.name}: thiếu đường cắt (layer 1) hoặc canh sợi (layer 7)")
    # Hình số 8 có diện tích gần 0, nên khi được phép sửa thì so bằng bao lồi
    hinh = max(vong, key=lambda v: dien_tich(_bao_loi(v)) if tu_sua and tu_cat(v) else dien_tich(v))
    d = canh_soi[0].dxf.end - canh_soi[0].dxf.start
    goc = -math.degrees(math.atan2(d.y, d.x))

    # "1,1" nghĩa là 1 chi tiết thường và 1 chi tiết lật gương
    so = [int(x) for x in re.findall(r"\d+", tt.get("quantity", "1"))] or [1]
    fold, la_fold = _tim_fold(khoi, hinh, DUNG_SAI_FOLD_MM / ti_le) if mo_doi_fold else (None, frozenset())
    net, da_gop = _net_bam(khoi, dung_sai)
    ct = ChiTiet(tt.get("piece name", khoi.name), size, hinh, so[0],
                 dau_bam=_dau(khoi, LAYER_DAU_BAM, da_gop | la_fold), dau_dui=_dau(khoi, LAYER_DAU_DUI, la_fold),
                 duong_noi_bo=_duong(khoi, LAYER_NOI_BO, dung_sai, la_fold),
                 duong_may=_duong(khoi, LAYER_DUONG_MAY, dung_sai, la_fold),
                 dau_bam_net=net, ma_vai=_tim_ma_vai(tt, khoi.name))
    return _RapTho(ct, so[1] if len(so) > 1 else 0, goc, fold, khoi.name)


def _hoan_thien(tho: _RapTho, ti_le: float, tu_sua: bool) -> list[ChiTiet]:
    """Rập thô -> chi tiết dùng được: sửa tự cắt, mở đôi, xoay theo canh sợi, đổi đơn vị, thêm bản lật nếu cần."""
    ct = tho.ct
    if tu_sua:
        ct = replace(ct, hinh=lam_sach_tu_cat_phinh_ngoai(ct.hinh))
    if tu_cat(ct.hinh):
        raise ValueError(f"Block {tho.ten_block}: đường cắt tự cắt nhau")
    if tho.fold:
        ct = _mo_doi(ct, tho.fold, DUNG_SAI_FOLD_MM / ti_le)
        if tu_cat(ct.hinh):
            raise ValueError(f"Block {tho.ten_block}: mở đôi qua đường gập thì đường cắt tự cắt nhau "
                             "(nửa rập vượt qua đường gập)")
    ct = _ve_goc(bien_doi(ct, lambda p: phong(xoay(p, tho.goc), ti_le)))
    ra = [ct]
    if tho.so_lat:
        ra.append(replace(_ve_goc(bien_doi(ct, lat_doc)), ten=ct.ten + "_LAT", so_luong=tho.so_lat))
    return [c for c in ra if c.so_luong > 0]


def _them(rap: dict[str, list[ChiTiet]], moi: Iterable[ChiTiet]) -> None:
    """Thêm chi tiết vào rập, báo lỗi khi trùng tên trong một size."""
    for ct in moi:
        if any(c.ten == ct.ten for c in rap[ct.size]):
            raise ValueError(f"Size {ct.size}: chi tiết {ct.ten} xuất hiện hai lần")
        rap[ct.size].append(ct)


def _kiem_du_size(rap: Mapping[str, Sequence[ChiTiet]]) -> None:
    thieu = [s for s, ds in rap.items() if not ds]
    if thieu:
        raise ValueError(f"Không có rập cho size {thieu}")


def doc_rap(ten_file: str, sizes: Sequence[str], ti_le: float = 1.0, dung_sai: float = 0.05, *,
            tu_sua_tu_cat: bool = False, mo_doi_fold: bool = True) -> dict[str, list[ChiTiet]]:
    """Đọc DXF thành {size: [ChiTiet]}. `ti_le` = 25.4 nếu file dùng đơn vị inch.

    `mo_doi_fold`: rập vẽ nửa có đường gập trùng cạnh biên thì mở đối xứng thành rập đủ.
    `tu_sua_tu_cat`: sửa đường cắt tự cắt nhau bằng cách phình ra ngoài, thay vì báo lỗi.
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
        _them(rap, _hoan_thien(_doc_khoi(khoi, tt, size, ti_le, dung_sai, tu_sua_tu_cat, mo_doi_fold),
                               ti_le, tu_sua_tu_cat))
    _kiem_du_size(rap)
    return rap


# ---------------------------------------------------------------------------
# Nhảy size theo file .rul (AAMA/ASTM)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class BangNhaySize:
    """Nội dung file .rul: mỗi quy tắc có một cặp (dX, dY) so với size mẫu cho từng size."""
    sizes: tuple[str, ...]
    size_mau: str
    quy_tac: dict[str, tuple[Diem, ...]]


def doc_rul(file_rul: str) -> BangNhaySize:
    """Đọc file .rul: SIZE LIST, SAMPLE SIZE và các khối RULE. Báo ValueError khi thiếu hoặc sai số cặp."""
    sizes: tuple[str, ...] = ()
    mau = ""
    so: dict[str, list[float]] = {}
    hien_tai: list[float] | None = None
    for dong in Path(file_rul).read_text(encoding="utf-8-sig", errors="replace").splitlines():
        m = re.match(r"\s*([A-Za-z][A-Za-z /_-]*?)\s*:(.*)$", dong)
        chu = [t for t in re.split(r"[\s,;()]+", m[2] if m else dong) if t]
        if m:
            khoa, hien_tai = " ".join(m[1].upper().split()), None
            if khoa == "SIZE LIST":
                sizes = tuple(chu)
            elif khoa == "SAMPLE SIZE":
                mau = m[2].strip()
            elif khoa == "RULE":
                if chu and chu[0].upper() == "DELTA":
                    chu = chu[1:]
                if not chu:
                    raise ValueError("File .rul: có RULE không ghi mã")
                if chu[0] in so:
                    raise ValueError(f"File .rul: RULE {chu[0]} xuất hiện hai lần")
                hien_tai = so[chu[0]] = []
                chu = chu[1:]
        elif dong.strip().upper() == "END":
            hien_tai = None
        if hien_tai is not None:
            for t in chu:
                try:
                    hien_tai.append(float(t))
                except ValueError:
                    continue  # tên size ghi kèm đầu dòng
    if not sizes or not so:
        raise ValueError("File .rul: thiếu SIZE LIST hoặc không có RULE nào")
    if mau not in sizes:
        raise ValueError(f"File .rul: SAMPLE SIZE '{mau}' không nằm trong SIZE LIST {list(sizes)}")
    quy_tac = {}
    for ma, ds in so.items():
        if len(ds) != 2 * len(sizes) or not all(map(math.isfinite, ds)):
            raise ValueError(f"File .rul: RULE {ma} cần {len(sizes)} cặp dX dY, đọc được {len(ds)} số")
        quy_tac[ma] = tuple(zip(ds[::2], ds[1::2]))
        if quy_tac[ma][sizes.index(mau)] != (0.0, 0.0):
            raise ValueError(f"File .rul: RULE {ma} phải bằng 0 ở size mẫu {mau}")
    return BangNhaySize(sizes, mau, quy_tac)


def _dinh_ve(khoi, hinh: DaGiac) -> list[int]:
    """Chỉ số (trong `hinh`) của các đỉnh vẽ trong CAD, bỏ đỉnh phụ sinh ra khi đổi cung tròn thành đa giác."""
    vi_tri = {(round(x, 6), round(y, 6)): i for i, (x, y) in enumerate(hinh)}
    for e in khoi:
        if e.dxf.layer != LAYER_CAT or e.dxftype() not in ("LWPOLYLINE", "POLYLINE") or not e.is_closed:
            continue
        dinh = (e.get_points("xy") if e.dxftype() == "LWPOLYLINE"
                else [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices])
        chi_so = [vi_tri.get((round(x, 6), round(y, 6))) for x, y in dinh]
        if None not in chi_so:
            return list(dict.fromkeys(chi_so))
    return list(range(len(hinh)))


def _khop_quy_tac(khoi, hinh: DaGiac, bang: BangNhaySize,
                  tol: float) -> tuple[dict[int, str], list[tuple[Diem, str]]]:
    """Gán quy tắc cho đỉnh biên. Trả ({chỉ số đỉnh: mã RULE}, [(điểm bên trong, mã RULE)]).

    Ưu tiên chữ "# mã" (hoặc mã trên layer 2) đặt tại đỉnh; rồi POINT layer 2 theo thứ tự; cuối cùng là
    quy tắc thứ k cho đỉnh thứ k của đường cắt.
    """
    def dinh_gan(p: Diem) -> int | None:
        i = min(range(len(hinh)), key=lambda i: math.dist(p, hinh[i]))
        return i if math.dist(p, hinh[i]) <= tol else None

    dinh: dict[int, str] = {}
    ben_trong: list[tuple[Diem, str]] = []
    for chu, p, layer in _chu(khoi):
        co_thang = chu.strip().startswith("#")
        ma = chu.strip().lstrip("#").strip()
        if ma not in bang.quy_tac:
            if co_thang:
                raise ValueError(f"Block {khoi.name}: điểm nhảy size dùng RULE {ma} không có trong file .rul")
            continue
        if not co_thang and layer != LAYER_DIEM_NHAY:
            continue
        i = dinh_gan(p)
        if i is None:
            ben_trong.append((p, ma))
        else:
            dinh[i] = ma
    if dinh:
        return dinh, ben_trong

    thu_tu = list(bang.quy_tac)
    if all(m.isdecimal() for m in thu_tu):
        so = sorted(map(int, thu_tu))
        if so == list(range(so[0], so[0] + len(so))):
            thu_tu.sort(key=int)  # mã đánh số liên tục: chính là số thứ tự đỉnh
    diem = [dinh_gan((e.dxf.location.x, e.dxf.location.y)) for e in khoi.query("POINT")
            if e.dxf.layer == LAYER_DIEM_NHAY]
    if None in diem:
        raise ValueError(f"Block {khoi.name}: điểm nhảy size (layer 2) không trùng đỉnh nào của đường cắt")
    if len(diem) > len(thu_tu):
        raise ValueError(f"Block {khoi.name}: có {len(diem)} điểm nhảy size nhưng file .rul chỉ có {len(thu_tu)} RULE")
    return dict(zip(diem or _dinh_ve(khoi, hinh), thu_tu)), ben_trong


def _dich_dinh(hinh: DaGiac, biet: Mapping[int, Diem]) -> list[Diem]:
    """Độ dời của mọi đỉnh: đỉnh giữa hai điểm nhảy size thì nội suy theo chiều dài biên.

    >>> _dich_dinh(((0, 0), (5, 0), (10, 0), (10, 10)), {0: (0.0, 0.0), 2: (4.0, 0.0), 3: (4.0, 2.0)})
    [(0.0, 0.0), (2.0, 0.0), (4.0, 0.0), (4.0, 2.0)]
    """
    n, moc = len(hinh), sorted(biet)
    ra: list[Diem] = [(0.0, 0.0)] * n
    for i, j in zip(moc, moc[1:] + moc[:1]):
        chuoi = [(i + k) % n for k in range(((j - i) % n or n) + 1)]
        dai = [0.0]
        for p, q in zip(chuoi, chuoi[1:]):
            dai.append(dai[-1] + math.dist(hinh[p], hinh[q]))
        (x0, y0), (x1, y1) = biet[i], biet[j]
        for k, s in zip(chuoi[1:-1], dai[1:-1]):
            t = s / dai[-1]
            ra[k] = (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
        ra[i] = biet[i]
    return ra


def _dich_diem(p: Diem, hinh: DaGiac, dich: Sequence[Diem], tol: float = 1e-6) -> Diem:
    """Độ dời của một điểm bất kỳ theo độ dời các đỉnh.

    Trên biên (hoặc ngoài rập): nội suy tuyến tính trên cạnh gần nhất. Bên trong: tọa độ trung bình
    (mean value coordinates), liền mạch với biên và đúng tuyệt đối khi nhảy size là phép phóng đều.
    """
    n = len(hinh)
    i = min(range(n), key=lambda i: _cach_doan(p, hinh[i], hinh[(i + 1) % n]))
    a, b = hinh[i], hinh[(i + 1) % n]
    def tren_canh() -> Diem:
        dai2 = math.dist(a, b) ** 2
        t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / dai2 if dai2 > 1e-24 else 0.0
        t = min(1.0, max(0.0, t))
        (x0, y0), (x1, y1) = dich[i], dich[(i + 1) % n]
        return x0 + (x1 - x0) * t, y0 + (y1 - y0) * t

    if _cach_doan(p, a, b) <= tol or not _nam_trong(p, hinh):
        return tren_canh()
    v = [(x - p[0], y - p[1]) for x, y in hinh]
    r = [math.hypot(*q) for q in v]
    tan = []  # tan(nửa góc nhìn từ p tới từng cạnh)
    for k in range(n):
        m = (k + 1) % n
        cheo = v[k][0] * v[m][1] - v[m][0] * v[k][1]
        tan.append((r[k] * r[m] - v[k][0] * v[m][0] - v[k][1] * v[m][1]) / cheo if abs(cheo) > 1e-12 else 0.0)
    w = [(tan[k - 1] + tan[k]) / r[k] for k in range(n)]
    tong = sum(w)
    if abs(tong) < 1e-12:
        return tren_canh()
    return sum(k * d[0] for k, d in zip(w, dich)) / tong, sum(k * d[1] for k, d in zip(w, dich)) / tong


def _nhay_size(tho: _RapTho, size: str, dich: Sequence[Diem], rieng: Sequence[tuple[Diem, Diem]],
               tol: float) -> _RapTho:
    """Dời rập thô theo quy tắc nhảy size. Nét dấu bấm dời nguyên khối để không méo chữ V/T."""
    ct = tho.ct

    def dich_tai(p: Diem) -> Diem:
        for q, d in rieng:
            if math.dist(p, q) <= tol:
                return d
        return _dich_diem(p, ct.hinh, dich)

    def f(ds: Sequence[Diem]) -> DaGiac:
        return tuple((p[0] + d[0], p[1] + d[1]) for p, d in zip(ds, map(dich_tai, ds)))

    def nguyen_khoi(d: DaGiac) -> DaGiac:
        chan = min(d, key=lambda p: min(_cach_doan(p, a, b) for a, b in _cac_canh(ct.hinh)))
        return doi(d, *dich_tai(chan))

    moi = replace(ct, size=size, hinh=tuple((p[0] + d[0], p[1] + d[1]) for p, d in zip(ct.hinh, dich)),
                  dau_bam=f(ct.dau_bam), dau_dui=f(ct.dau_dui),
                  duong_noi_bo=tuple(map(f, ct.duong_noi_bo)), duong_may=tuple(map(f, ct.duong_may)),
                  dau_bam_net=tuple(map(nguyen_khoi, ct.dau_bam_net)))
    fold = f(tho.fold) if tho.fold else None
    return replace(tho, ct=moi, fold=(fold[0], fold[1]) if fold else None)


def doc_rap_kem_rul(file_dxf: str, file_rul: str, sizes: Sequence[str], ti_le: float = 1.0, dung_sai: float = 0.05, *,
                    tu_sua_tu_cat: bool = False, mo_doi_fold: bool = True) -> dict[str, list[ChiTiet]]:
    """Đọc rập một size mẫu (DXF) rồi sinh mọi size cần dùng theo file .rul.

    Độ dời (dX, dY) cùng đơn vị và cùng hệ trục với file DXF, nên cũng được nhân `ti_le`. Nhảy size làm trước
    khi mở đôi, vì điểm nhảy size nằm trên nửa rập đã vẽ. Block ghi size khác size mẫu thì bỏ qua.
    """
    bang = doc_rul(file_rul)
    la = [s for s in sizes if s not in bang.sizes]
    if la:
        raise ValueError(f"File .rul không có size {la}, chỉ có {list(bang.sizes)}")
    tol = DUNG_SAI_FOLD_MM / ti_le
    rap: dict[str, list[ChiTiet]] = {s: [] for s in sizes}
    for khoi in ezdxf.readfile(file_dxf).blocks:
        if khoi.name.startswith("*"):
            continue
        tt = _thong_tin(khoi)
        # Block chỉ ghi Piece Name, không ghi Size, thì coi là size mẫu
        if tt.get("size", bang.size_mau if "piece name" in tt else None) != bang.size_mau:
            continue
        tho = _doc_khoi(khoi, tt, bang.size_mau, ti_le, dung_sai, tu_sua_tu_cat, mo_doi_fold)
        dinh, ben_trong = _khop_quy_tac(khoi, tho.ct.hinh, bang, tol)
        for size in rap:
            k = bang.sizes.index(size)
            dich = _dich_dinh(tho.ct.hinh, {i: bang.quy_tac[ma][k] for i, ma in dinh.items()})
            rieng = [(p, bang.quy_tac[ma][k]) for p, ma in ben_trong]
            _them(rap, _hoan_thien(_nhay_size(tho, size, dich, rieng, tol), ti_le, tu_sua_tu_cat))
    _kiem_du_size(rap)
    return rap
