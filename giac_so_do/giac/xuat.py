"""Bước 8 (xuất): ghi DXF (gồm metadata AAMA layer 4/8/13/14), SVG, HPGL/PLT, ISO .cut và lưu vết phiên bản.

Tọa độ của đường cắt và mọi dấu/đường đi kèm luôn được tính lại từ hình gốc bằng phép biến đổi cứng
`(vt.goc, vt.tx, vt.ty)` để giữ chính xác float64.
"""
from __future__ import annotations

import hashlib
import html
import math
import subprocess
import tomllib
import unicodedata
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version as pkg_version
from pathlib import Path
from typing import Any, Mapping, Sequence

import ezdxf

from .cau_hinh import GOC_REPO, NEST, CauHinh
from .doc_rap import LAYER_DAU_BAM, LAYER_DAU_DUI, LAYER_DUONG_MAY, LAYER_NOI_BO, ChiTiet
from .giac import SoDo, dinh_dat
from .hinh_hoc import DaGiac, Diem, _cach_doan, _nam_trong, hop_bao, trong_tam

MAU = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]  # bảng màu phân loại đã kiểm định
HPGL_DON_VI_MOI_MM = 40.0  # chuẩn HPGL/PLT công nghiệp: 40 đơn vị = 1 mm (0,025 mm/đơn vị)
BAN_KINH_DAU_DUI_MM = 1.5  # bán kính lỗ dùi mặc định khi xuất DXF (đường kính 3 mm)

# Giả định để ước tính thời gian cắt; thay bằng số của máy thật khi có
TOC_DO_CAT_MM_S = 300.0         # dao đang cắt: 18 m/phút
TOC_DO_CHAY_KHONG_MM_S = 1000.0  # đầu cắt chạy không: 60 m/phút
GIAY_NHAC_DAO = 0.5             # mỗi lần hạ và nhấc dao, hoặc một lần bấm/dùi
LO_NGOAI_MM = 0.5               # nét bên trong được lòi khỏi đường cắt tối đa bấy nhiêu (khe giữa hai mảnh >= 1 mm)


def _chi_tiet_theo_ma(rap: Mapping[str, Sequence[ChiTiet]]) -> dict[str, ChiTiet]:
    """{mã chi tiết: ChiTiet}."""
    return {ct.ma: ct for ds in rap.values() for ct in ds}


def _them_duong_dxf(msp, pts: Sequence[Diem], layer: str) -> None:
    """Ghi một đường nội bộ / đường may lên layer DXF; tự khép kín nếu điểm cuối trùng điểm đầu."""
    if len(pts) < 2:
        return
    if len(pts) >= 4 and math.dist(pts[0], pts[-1]) <= 1e-6:
        msp.add_lwpolyline(pts[:-1], close=True, dxfattribs={"layer": layer})
    else:
        msp.add_lwpolyline(pts, close=False, dxfattribs={"layer": layer})


def _ascii_hpgl(text: str) -> str:
    """Chuyển nhãn sang 7-bit ASCII sạch (bỏ dấu tiếng Việt & ký tự điều khiển) cho máy vẽ HPGL/PLT."""
    s = text.replace("|", " ").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return "".join(ch for ch in s if 32 <= ord(ch) <= 126)


def _hpgl_xy(x: float, y: float) -> str:
    """Đổi tọa độ (mm) sang cặp số nguyên theo đơn vị HPGL (40 đơn vị / mm)."""
    return f"{round(x * HPGL_DON_VI_MOI_MM)},{round(y * HPGL_DON_VI_MOI_MM)}"


def _hpgl_duong(pts: Sequence[Diem], khep_kin: bool = False) -> str | None:
    """Một lệnh vẽ HPGL `PUx0,y0;PDx1,y1,...;PU;` từ dãy điểm mm."""
    if len(pts) < 2:
        return None
    dich = list(pts[1:]) + ([pts[0]] if khep_kin else [])
    chuoi_pd = ",".join(_hpgl_xy(x, y) for x, y in dich)
    return f"PU{_hpgl_xy(*pts[0])};PD{chuoi_pd};PU;"


# ---------------------------------------------------------------------------
# Thứ tự cắt CNC
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _Chang:
    """Việc cắt một mảnh: làm hết `phu` (cắt trong, bấm, dùi), rồi cắt `bien` từ đỉnh `vao` về lại chính nó."""
    chi_so: int  # vị trí trong sd.vi_tri
    ma: str
    cua_so: int
    bien: DaGiac
    phu: tuple[tuple[str, DaGiac], ...]  # ("NOI_BO" | "NET_BAM" | "BAM" | "DUI", các điểm)
    vao: int = 0

    @property
    def dau(self) -> Diem:
        return self.phu[0][1][0] if self.phu else self.bien[self.vao]

    @property
    def cuoi(self) -> Diem:
        return self.bien[self.vao]

    @property
    def chay_khong(self) -> float:
        """Quãng chạy không bên trong mảnh, từ `dau` tới đỉnh vào dao của biên."""
        d, nay = 0.0, self.dau
        for _, pts in self.phu:
            d += math.dist(nay, pts[0])
            nay = pts[-1]
        return d + math.dist(nay, self.cuoi)


def _trong_bien(d: Sequence[Diem], hinh: DaGiac) -> bool:
    """Nét không lòi khỏi đường cắt quá LO_NGOAI_MM (xét đỉnh và điểm giữa từng đoạn)."""
    giua = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(d, d[1:])]
    return all(_nam_trong(p, hinh) or min(_cach_doan(p, hinh[i - 1], hinh[i]) for i in range(len(hinh))) <= LO_NGOAI_MM
               for p in [*d, *giua])


def _viec_phu(ct: ChiTiet) -> tuple[list[tuple[str, DaGiac]], int]:
    """Các nét phải làm trước đường biên của một chi tiết, và số đường nội bộ bị bỏ vì lòi ra ngoài rập.

    Nét lòi ra ngoài sẽ cắt vào mảnh bên cạnh: đường nội bộ thì bỏ, dấu bấm có hình thì đổi thành một lần bấm
    ở điểm gần biên nhất.
    """
    ra = [("NOI_BO", d) for d in ct.duong_noi_bo if _trong_bien(d, ct.hinh)]
    bo = len(ct.duong_noi_bo) - len(ra)
    for d in ct.dau_bam_net:
        if _trong_bien(d, ct.hinh):
            ra.append(("NET_BAM", d))
        else:
            chan = min(d, key=lambda p: min(_cach_doan(p, ct.hinh[i - 1], ct.hinh[i]) for i in range(len(ct.hinh))))
            ra.append(("BAM", (chan,)))
    ra += [("BAM", (p,)) for p in ct.dau_bam] + [("DUI", (p,)) for p in ct.dau_dui]
    return ra, bo


def _cac_chang(sd: SoDo, rap: Mapping[str, Sequence[ChiTiet]], rong: float, kem_phu: bool) -> tuple[list[_Chang], int]:
    """Các mảnh theo thứ tự gốc của sơ đồ trong từng cửa sổ băng tải (mảnh thuộc cửa sổ chứa tâm hộp bao)."""
    if not (math.isfinite(rong) and rong > 0):
        raise ValueError("Chiều rộng cửa sổ băng tải phải là số dương")
    ct_ma = _chi_tiet_theo_ma(rap)
    viec = {ma: _viec_phu(ct_ma[ma]) if kem_phu else ([], 0) for ma in {vt.ma for vt in sd.vi_tri}}
    ra = []
    for i, vt in enumerate(sd.vi_tri):
        bien = dinh_dat(ct_ma[vt.ma].hinh, vt)
        x0, _, x1, _ = hop_bao(bien)
        ra.append(_Chang(i, vt.ma, int((x0 + x1) / 2 // rong), bien,
                         tuple((loai, dinh_dat(d, vt)) for loai, d in viec[vt.ma][0])))
    return sorted(ra, key=lambda c: c.cua_so), sum(viec[vt.ma][1] for vt in sd.vi_tri)


def _chay_khong(ds: Sequence[_Chang], nay: Diem) -> float:
    """Tổng quãng đầu cắt di chuyển khi dao đã nhấc, bắt đầu từ điểm `nay`."""
    tong = 0.0
    for c in ds:
        tong += math.dist(nay, c.dau) + c.chay_khong
        nay = c.cuoi
    return tong


def _vao_tu(c: _Chang, nay: Diem, sau: Diem | None = None) -> _Chang:
    """Xếp việc phụ theo điểm gần nhất tính từ `nay`, rồi chọn đỉnh vào dao gần nhất trên đường tới `sau`."""
    con, phu = list(c.phu), []
    while con:
        # Nét hở cắt được từ cả hai đầu
        k, lat = min(((k, lat) for k in range(len(con)) for lat in (False, True)),
                     key=lambda x: math.dist(nay, con[x[0]][1][-1 if x[1] else 0]))
        loai, d = con.pop(k)
        phu.append((loai, d[::-1] if lat else d))
        nay = phu[-1][1][-1]
    vao = min(range(len(c.bien)),
              key=lambda k: math.dist(nay, c.bien[k]) + (math.dist(c.bien[k], sau) if sau else 0.0))
    return replace(c, phu=tuple(phu), vao=vao)


def _hai_opt(ds: Sequence[_Chang], nay: Diem) -> list[_Chang]:
    """2-opt trên đường đi hở: đảo một đoạn liên tiếp khi làm vậy rút ngắn quãng nối giữa các mảnh."""
    ds = list(ds)
    n = len(ds)
    cai_thien = True
    while cai_thien:
        cai_thien = False
        for i in range(n - 1):
            truoc = ds[i - 1].cuoi if i else nay
            xuoi = nguoc = 0.0
            for j in range(i + 1, n):
                xuoi += math.dist(ds[j - 1].cuoi, ds[j].dau)
                nguoc += math.dist(ds[j].cuoi, ds[j - 1].dau)
                cu = math.dist(truoc, ds[i].dau) + xuoi
                moi = math.dist(truoc, ds[j].dau) + nguoc
                if j + 1 < n:
                    cu += math.dist(ds[j].cuoi, ds[j + 1].dau)
                    moi += math.dist(ds[i].cuoi, ds[j + 1].dau)
                if moi < cu - 1e-6:
                    ds[i:j + 1] = ds[i:j + 1][::-1]
                    cai_thien = True
                    break
    return ds


def _toi_uu_cua_so(ds: Sequence[_Chang], nay: Diem) -> list[_Chang]:
    """Đường đi ngắn cho các mảnh trong một cửa sổ: Nearest-Neighbor, rồi luân phiên 2-opt và chọn lại đỉnh vào."""
    con, tot, vi_tri = list(ds), [], nay
    while con:
        k = min(range(len(con)), key=lambda k: min(
            math.dist(vi_tri, p) for p in ([d[0] for _, d in con[k].phu] or con[k].bien)))
        tot.append(_vao_tu(con.pop(k), vi_tri))
        vi_tri = tot[-1].cuoi
    dai = _chay_khong(tot, nay)
    for _ in range(20):
        moi = _hai_opt(tot, nay)
        vi_tri = nay
        for i, c in enumerate(moi):
            moi[i] = _vao_tu(c, vi_tri, moi[i + 1].dau if i + 1 < len(moi) else None)
            vi_tri = moi[i].cuoi
        if (d := _chay_khong(moi, nay)) >= dai - 1e-6:
            break
        tot, dai = moi, d
    return tot


def _thong_ke_cnc(ds: Sequence[_Chang], truoc: float, sau: float, so_bo: int) -> dict:
    """Số liệu của một lộ trình cắt; thời gian tính theo các tốc độ giả định ở đầu file."""
    net = [pts for c in ds for _, pts in c.phu if len(pts) > 1]
    bien = [[*c.bien, c.bien[0]] for c in ds]
    cat = sum(math.dist(p, q) for d in net + bien for p, q in zip(d, d[1:]))
    so_bam_dui = sum(len(pts) == 1 for c in ds for _, pts in c.phu)
    nhac = len(net) + len(bien)
    return {
        "air_travel_truoc_mm": truoc,
        "air_travel_sau_mm": sau,
        "giam_air_travel_pct": 100 * (truoc - sau) / truoc if truoc > 0 else 0.0,
        "quang_duong_cat_mm": cat,
        "so_lan_nhac_dao": nhac,
        "so_diem_bam_dui": so_bam_dui,
        "so_duong_noi_bo_bo_qua": so_bo,
        "so_cua_so": len({c.cua_so for c in ds}),
        "uoc_tinh_thoi_gian_cat_s": (cat / TOC_DO_CAT_MM_S + sau / TOC_DO_CHAY_KHONG_MM_S
                                     + GIAY_NHAC_DAO * (nhac + so_bam_dui)),
    }


def _lo_trinh(sd: SoDo, rap: Mapping[str, Sequence[ChiTiet]], rong: float, kem_phu: bool,
              toi_uu: bool) -> tuple[list[_Chang], dict]:
    goc, so_bo = _cac_chang(sd, rap, rong, kem_phu)
    truoc = _chay_khong(goc, (0.0, 0.0))
    kq = goc
    if toi_uu:
        kq, nay = [], (0.0, 0.0)
        for k in sorted({c.cua_so for c in goc}):
            kq += _toi_uu_cua_so([c for c in goc if c.cua_so == k], nay)
            nay = kq[-1].cuoi
        if _chay_khong(kq, (0.0, 0.0)) > truoc:
            kq = goc
    return kq, _thong_ke_cnc(kq, truoc, _chay_khong(kq, (0.0, 0.0)), so_bo)


def toi_uu_thu_tu_cat_cnc(sd: SoDo, rap: Mapping[str, Sequence[ChiTiet]], chieu_rong_cua_so_mm: float = 1800.0,
                          *, kem_phu: bool = True) -> tuple[list[dict], dict]:
    """Xếp thứ tự cắt và đỉnh vào dao để đầu cắt ít chạy không. Trả (các bước cắt, thống kê).

    Đầu cắt xuất phát ở (0, 0). Sơ đồ chia theo cửa sổ băng tải dọc trục x, cắt xong cửa sổ này mới sang cửa sổ
    kế. `air_travel_truoc_mm` là cắt theo thứ tự gốc của sơ đồ trong cùng các cửa sổ đó, vào dao ở đỉnh đầu
    tiên. `kem_phu`: tính cả đường nội bộ, dấu bấm, dấu dùi (làm trước biên của từng mảnh).

    Mỗi bước: `thu_tu`, `chi_so` (trong sd.vi_tri), `ma`, `cua_so`, `dinh_vao`, `bien` (đỉnh bắt đầu từ chỗ vào
    dao, chưa lặp điểm đầu), `phu` ([(loại, các điểm)]).
    """
    ds, thong_ke = _lo_trinh(sd, rap, chieu_rong_cua_so_mm, kem_phu, True)
    return _cac_buoc(ds), thong_ke


def _cac_buoc(ds: Sequence[_Chang]) -> list[dict]:
    return [{"thu_tu": i, "chi_so": c.chi_so, "ma": c.ma, "cua_so": c.cua_so, "dinh_vao": c.vao,
             "bien": c.bien[c.vao:] + c.bien[:c.vao], "phu": list(c.phu)} for i, c in enumerate(ds, 1)]


def _duong_bay(ds: Sequence[_Chang]) -> list[tuple[Diem, Diem]]:
    """Các đoạn đầu cắt chạy không (dao đã nhấc) từ (0, 0), theo đúng cách `_chay_khong` cộng độ dài."""
    ra, nay = [], (0.0, 0.0)
    for c in ds:
        for dau, cuoi in [*((d[0], d[-1]) for _, d in c.phu), (c.cuoi, c.cuoi)]:
            if dau != nay:
                ra.append((nay, dau))
            nay = cuoi
    return ra


def so_sanh_lo_trinh_cnc(sd: SoDo, rap: Mapping[str, Sequence[ChiTiet]], chieu_rong_cua_so_mm: float = 1800.0) -> dict:
    """Lộ trình cắt trước và sau tối ưu để vẽ lên màn hình, cùng cách tính với `xuat_iso_cut`.

    Trả `thong_ke`, `truoc_duong_bay`/`sau_duong_bay` (các đoạn ((x0, y0), (x1, y1)) dao đã nhấc) và
    `truoc_thu_tu`/`sau_thu_tu` (mỗi mảnh: `thu_tu`, `chi_so`, `ma`, `cua_so`, `diem_vao`).
    """
    ra = {}
    for ten, toi_uu in (("truoc", False), ("sau", True)):
        ds, thong_ke = _lo_trinh(sd, rap, chieu_rong_cua_so_mm, True, toi_uu)
        ra[f"{ten}_duong_bay"] = _duong_bay(ds)
        ra[f"{ten}_thu_tu"] = [{"thu_tu": i, "chi_so": c.chi_so, "ma": c.ma, "cua_so": c.cua_so, "diem_vao": c.cuoi}
                               for i, c in enumerate(ds, 1)]
    return {"thong_ke": thong_ke, **ra}


def _iso_xy(p: Diem) -> str:
    """Tọa độ ISO theo mm, 4 chữ số thập phân: khe 1,0005 mm vẫn >= 1 mm sau khi làm tròn.

    >>> _iso_xy((12.5, -0.00001))
    'X12.5Y0*'
    """
    x, y = (f"{v:.4f}".rstrip("0").rstrip(".") for v in p)
    return f"X{'0' if x == '-0' else x}Y{'0' if y == '-0' else y}*"


def xuat_iso_cut(sd: SoDo, rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh, duong_dan_cut: str | Path,
                 toi_uu_cnc: bool = True) -> tuple[Path, dict]:
    """Ghi file cắt ISO (`.cut` kiểu Gerber/Lectra), tọa độ mm. Trả (đường dẫn, thống kê CNC).

    `H1*` mở đầu, `G71*` khai báo đơn vị mm, `N<k>*` bắt đầu mảnh thứ k, `M15*` hạ dao, `M14*` nhấc dao,
    `M43*` bấm, `M44*` dùi, `M0*` kết thúc. Mỗi mảnh làm hết đường nội bộ, dấu bấm, dấu dùi rồi mới cắt biên,
    vì cắt biên xong mảnh có thể xê dịch. Dấu bấm chữ V/T được cắt bằng dao theo đúng hình. Đường may không cắt.
    """
    ds, thong_ke = _lo_trinh(sd, rap, 1800.0, True, toi_uu_cnc)
    for c in ds:
        x0, y0, x1, y1 = hop_bao(c.bien)
        if x0 < -1e-6 or y0 < -1e-6 or x1 > sd.dai + 1e-6 or y1 > cfg.kho_vai + 1e-6:
            raise ValueError(f"Mảnh {c.ma} nằm ngoài khổ vải, không xuất file cắt")

    def net(pts: Sequence[Diem]) -> list[str]:
        return [_iso_xy(pts[0]), "M15*", *map(_iso_xy, pts[1:]), "M14*"]

    lenh = ["H1*", "G71*"]
    for b in _cac_buoc(ds):
        lenh.append(f"N{b['thu_tu']}*")
        for loai, pts in b["phu"]:
            lenh += net(pts) if len(pts) > 1 else [_iso_xy(pts[0]), "M44*" if loai == "DUI" else "M43*"]
        lenh += net([*b["bien"], b["bien"][0]])
    lenh.append("M0*")
    ra = Path(duong_dan_cut)
    ra.parent.mkdir(parents=True, exist_ok=True)
    ra.write_text("\n".join(lenh) + "\n", encoding="ascii")
    return ra, thong_ke


def xuat_plt(sd: SoDo, rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh,
             duong_dan_plt: str | Path, toi_uu_cnc: bool = True) -> Path:
    """Xuất sơ đồ ra định dạng HPGL/PLT chuẩn máy in/máy cắt công nghiệp (40 đơn vị = 1 mm).

    - Bút 1 (`SP1`): khung khổ vải `[0, sd.dai] × [0, cfg.kho_vai]` và từng đường cắt khép kín.
    - Bút 2 (`SP2`): đường nội bộ (layer 8), đường may (layer 14), dấu bấm (layer 4, cả nét V/T),
      dấu dùi (layer 13) và nhãn chi tiết (`LB...\\x03;`).
    - Kết thúc bằng `SP0;PG;`.
    - `toi_uu_cnc`: vẽ các mảnh theo thứ tự và đỉnh vào ít chạy không nhất, thay vì thứ tự gốc.
    """
    ct_ma = _chi_tiet_theo_ma(rap)
    kho = cfg.kho_vai
    lenh: list[str] = ["IN;SP1;"]

    # Khung khổ vải trên bút 1
    khung = _hpgl_duong([(0.0, 0.0), (sd.dai, 0.0), (sd.dai, kho), (0.0, kho)], khep_kin=True)
    if khung:
        lenh.append(khung)

    # Đường cắt từng chi tiết trên bút 1
    da_dat: list[tuple[ChiTiet, DaGiac, Any]] = []
    if toi_uu_cnc:  # bút 1 chỉ vẽ biên, nên tối ưu riêng cho biên
        thu_tu = [(b["chi_so"], b["bien"]) for b in toi_uu_thu_tu_cat_cnc(sd, rap, kem_phu=False)[0]]
    else:
        thu_tu = [(i, dinh_dat(ct_ma[vt.ma].hinh, vt)) for i, vt in enumerate(sd.vi_tri)]
    for i, diem in thu_tu:
        vt = sd.vi_tri[i]
        da_dat.append((ct_ma[vt.ma], diem, vt))
        ve = _hpgl_duong(diem, khep_kin=True)
        if ve:
            lenh.append(ve)

    # Bút 2: đường phụ, dấu bấm, dấu dùi, nhãn
    lenh.append("SP2;")
    for ct, diem, vt in da_dat:
        for duong in ct.duong_noi_bo:
            ve = _hpgl_duong(dinh_dat(duong, vt), khep_kin=False)
            if ve:
                lenh.append(ve)
        for duong in ct.duong_may:
            ve = _hpgl_duong(dinh_dat(duong, vt), khep_kin=False)
            if ve:
                lenh.append(ve)
        for x, y in dinh_dat(ct.dau_bam, vt):
            r = 3.0  # dấu cộng ±3 mm cho dấu bấm
            lenh.append(f"PU{_hpgl_xy(x - r, y)};PD{_hpgl_xy(x + r, y)};PU;")
            lenh.append(f"PU{_hpgl_xy(x, y - r)};PD{_hpgl_xy(x, y + r)};PU;")
        for duong in ct.dau_bam_net:
            ve = _hpgl_duong(dinh_dat(duong, vt), khep_kin=False)
            if ve:
                lenh.append(ve)
        for x, y in dinh_dat(ct.dau_dui, vt):
            r = 2.0  # hình thoi bán kính 2 mm cho dấu dùi
            thoi = _hpgl_duong([(x + r, y), (x, y + r), (x - r, y), (x, y - r)], khep_kin=True)
            if thoi:
                lenh.append(thoi)
        tx, ty = trong_tam(diem)
        nhan = _ascii_hpgl(vt.ma)
        lenh.append(f"PU{_hpgl_xy(tx, ty)};LB{nhan}\x03;")

    lenh.append("SP0;PG;")
    ra = Path(duong_dan_plt)
    ra.parent.mkdir(parents=True, exist_ok=True)
    ra.write_text("\n".join(lenh) + "\n", encoding="ascii")
    return ra


def _sha256_file(duong_dan: str | Path | None) -> str | None:
    """Mã băm SHA-256 của file (hex), hoặc None nếu file không tồn tại."""
    if duong_dan is None:
        return None
    p = Path(duong_dan)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for khoi in iter(lambda: f.read(65536), b""):
            h.update(khoi)
    return h.hexdigest()


def _git_head() -> str | None:
    """Commit SHA hiện tại của repo (nếu có git), hoặc None."""
    try:
        kq = subprocess.run(["git", "-C", str(GOC_REPO), "rev-parse", "HEAD"],
                            capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return kq.stdout.strip() or None if kq.returncode == 0 else None


def _phien_ban() -> str:
    """Phiên bản `giac_so_do` đọc từ pyproject.toml hoặc metadata gói."""
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if pyproject.is_file():
        try:
            du_lieu = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            ver = du_lieu.get("project", {}).get("version")
            if isinstance(ver, str) and ver:
                return ver
        except (OSError, tomllib.TOMLDecodeError):
            pass
    try:
        return pkg_version("giac-so-do")
    except PackageNotFoundError:
        return "0.1.0"


def luu_vet_ke_hoach(file_rap: str | Path | None, cfg: CauHinh) -> dict[str, Any]:
    """Tạo bản ghi lưu vết phiên bản cho `ke_hoach.json` (SHA-256 rập/nest, git HEAD, UTC, quy tắc bật)."""
    quy_tac = {
        "che_do_canh_soi": cfg.che_do_canh_soi,
        "nghieng_toi_da": cfg.nghieng_toi_da,
        "do_co_x": cfg.do_co_x,
        "do_co_y": cfg.do_co_y,
        "khe_rieng": dict(cfg.khe_rieng),
        "nhom_ep_keo": list(cfg.nhom_ep_keo),
        "chong_lech_mau": cfg.chong_lech_mau,
        "ao_moi_doan": cfg.ao_moi_doan,
        "bien_khe": cfg.bien_khe,
        "cat_du": cfg.cat_du,
        "dung_uoc_tinh_thong_minh": cfg.dung_uoc_tinh_thong_minh,
        "giay_nhanh": cfg.giay_nhanh,
        "song_song_so_do": cfg.song_song_so_do,
        "dung_cache": bool(cfg.thu_muc_cache),
        "dung_column_generation": cfg.dung_column_generation,
        # Quy tắc thêm sau; cấu hình chưa có thì ghi giá trị mặc định
        "goc_chi_tiet": {k: list(v) for k, v in getattr(cfg, "goc_chi_tiet", {}).items()},
        "chu_ky_soc_x": getattr(cfg, "chu_ky_soc_x", 0.0),
        "chu_ky_soc_y": getattr(cfg, "chu_ky_soc_y", 0.0),
        "dung_sai_soc": getattr(cfg, "dung_sai_soc", 1.0),
        "nhom_canh_soc": [list(n) for n in getattr(cfg, "nhom_canh_soc", ())],
        "vung_loi_vai": [list(v) for v in getattr(cfg, "vung_loi_vai", ())],
    }
    bat: list[str] = []
    co_nghieng = cfg.nghieng_toi_da > 0 and cfg.che_do_canh_soi not in ("bon_chieu", "tu_do")
    if cfg.che_do_canh_soi != "hai_chieu" or co_nghieng:
        chi_tiet = f"±{cfg.nghieng_toi_da:g}°" if co_nghieng else ""
        bat.append(f"canh_soi:{cfg.che_do_canh_soi}{chi_tiet}")
    if cfg.do_co_x or cfg.do_co_y:
        bat.append(f"do_co:{cfg.do_co_x * 100:.2g}%/{cfg.do_co_y * 100:.2g}%")
    if cfg.khe_rieng:
        bat.append(f"khe_rieng:{len(cfg.khe_rieng)}")
    if cfg.nhom_ep_keo:
        bat.append(f"ep_keo:{','.join(cfg.nhom_ep_keo)}")
    if cfg.chong_lech_mau:
        bat.append(f"chong_lech_mau:{cfg.ao_moi_doan}ao")
    if quy_tac["goc_chi_tiet"]:
        bat.append(f"goc_chi_tiet:{len(quy_tac['goc_chi_tiet'])}")
    if quy_tac["chu_ky_soc_x"] or quy_tac["chu_ky_soc_y"]:
        bat.append(f"canh_soc:{quy_tac['chu_ky_soc_x']:g}x{quy_tac['chu_ky_soc_y']:g}mm")
    if quy_tac["vung_loi_vai"]:
        bat.append(f"vung_loi_vai:{len(quy_tac['vung_loi_vai'])}")
    if cfg.dung_uoc_tinh_thong_minh:
        bat.append("uoc_tinh_thong_minh")
    if cfg.giay_nhanh is not None:
        bat.append(f"hai_pha:{cfg.giay_nhanh:g}s")
    if cfg.song_song_so_do > 1:
        bat.append(f"song_song:{cfg.song_song_so_do}")
    if cfg.thu_muc_cache:
        bat.append("cache")

    return {
        "phien_ban": _phien_ban(),
        "thoi_gian_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_head": _git_head(),
        "file_rap": str(file_rap) if file_rap is not None else None,
        "sha256_rap": _sha256_file(file_rap),
        "nest_binary": str(NEST),
        "sha256_nest": _sha256_file(NEST),
        "quy_tac": quy_tac,
        "quy_tac_bat": bat,
    }


def xuat(sd: SoDo, rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh,
         ten: str | Path, ghi_plt: bool = True) -> None:
    """Ghi `<ten>.dxf` (KHO_VAI, VUNG_LOI, CAT, CHU + AAMA layer 4/8/13/14), `<ten>.svg` và `<ten>.plt`.

    Thứ tự `LWPOLYLINE` trên layer `CAT` rồi ngay sau là `TEXT` trên layer `CHU` được giữ nguyên
    để tương thích 100% với `scripts/ve_ke_hoach.py`.
    """
    ct_ma = _chi_tiet_theo_ma(rap)
    mau = {s: MAU[i % len(MAU)] for i, s in enumerate(cfg.sizes)}
    kho = cfg.kho_vai
    doc = ezdxf.new("R2000", units=4)  # 4 = mm
    for lop, mau_cad in (("KHO_VAI", 8), ("CAT", 7), ("CHU", 2), *([("VUNG_LOI", 1)] if cfg.vung_loi_vai else []),
                         (LAYER_DAU_BAM, 1), (LAYER_NOI_BO, 5), (LAYER_DAU_DUI, 6), (LAYER_DUONG_MAY, 3)):
        if lop not in doc.layers:
            doc.layers.add(lop, color=mau_cad)
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (sd.dai, 0), (sd.dai, kho), (0, kho)], close=True, dxfattribs={"layer": "KHO_VAI"})

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-10 -10 {sd.dai + 20:.0f} {kho + 20:.0f}">',
           f'<rect width="{sd.dai:.1f}" height="{kho}" fill="#fff" stroke="#333" stroke-width="4"/>']
    # Vẽ vùng lỗi trước mọi chi tiết để không chen vào giữa cặp CAT -> CHU
    if cfg.vung_loi_vai:
        svg.append('<defs><pattern id="gach_vung_loi" width="24" height="24" patternUnits="userSpaceOnUse" '
                   'patternTransform="rotate(45)"><rect width="24" height="24" fill="#fdecea"/>'
                   '<line x1="0" y1="0" x2="0" y2="24" stroke="#d63031" stroke-width="10"/></pattern></defs>')
    for x0, y0, x1, y1 in cfg.vung_loi_vai:
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": "VUNG_LOI"})
        svg.append(f'<rect x="{x0:.2f}" y="{kho - y1:.2f}" width="{x1 - x0:.2f}" height="{y1 - y0:.2f}" '
                   f'fill="url(#gach_vung_loi)" stroke="#d63031" stroke-width="3" data-layer="VUNG_LOI"/>')
    for vt in sd.vi_tri:
        ct = ct_ma[vt.ma]
        diem = dinh_dat(ct.hinh, vt)
        size = vt.ma.split("|")[1] if "|" in vt.ma else ""
        tx, ty = trong_tam(diem)
        # Giữ đúng cặp CAT -> CHU liên tiếp cho scripts/ve_ke_hoach.py
        msp.add_lwpolyline(diem, close=True, dxfattribs={"layer": "CAT"})
        msp.add_text(vt.ma.replace("|", " "), dxfattribs={"layer": "CHU", "height": 15, "insert": (tx, ty)})

        diem_svg = " ".join(f"{x:.2f},{kho - y:.2f}" for x, y in diem)  # SVG có trục y hướng xuống
        svg.append(f'<polygon points="{diem_svg}" fill="{mau.get(size, MAU[0])}" stroke="#333" stroke-width="3"/>')

        # Xuất metadata AAMA đã biến đổi cứng (vt.goc, vt.tx, vt.ty)
        for duong in ct.duong_may:
            pts = dinh_dat(duong, vt)
            _them_duong_dxf(msp, pts, LAYER_DUONG_MAY)
            if len(pts) >= 2:
                p_svg = " ".join(f"{x:.2f},{kho - y:.2f}" for x, y in pts)
                svg.append(f'<polyline points="{p_svg}" fill="none" stroke="#1f2937" stroke-width="1.8" '
                           f'stroke-dasharray="10,6" data-layer="{LAYER_DUONG_MAY}"/>')
        for duong in ct.duong_noi_bo:
            pts = dinh_dat(duong, vt)
            _them_duong_dxf(msp, pts, LAYER_NOI_BO)
            if len(pts) >= 2:
                p_svg = " ".join(f"{x:.2f},{kho - y:.2f}" for x, y in pts)
                svg.append(f'<polyline points="{p_svg}" fill="none" stroke="#0f172a" stroke-width="1.8" '
                           f'stroke-dasharray="5,4" data-layer="{LAYER_NOI_BO}"/>')
        for x, y in dinh_dat(ct.dau_bam, vt):
            msp.add_point((x, y), dxfattribs={"layer": LAYER_DAU_BAM})
            svg.append(f'<circle cx="{x:.2f}" cy="{kho - y:.2f}" r="4.5" fill="#d63031" '
                       f'stroke="#fff" stroke-width="1.2" data-layer="{LAYER_DAU_BAM}"/>')
        for duong in ct.dau_bam_net:
            pts = dinh_dat(duong, vt)
            _them_duong_dxf(msp, pts, LAYER_DAU_BAM)
            p_svg = " ".join(f"{x:.2f},{kho - y:.2f}" for x, y in pts)
            svg.append(f'<polyline points="{p_svg}" fill="none" stroke="#d63031" stroke-width="1.8" '
                       f'data-layer="{LAYER_DAU_BAM}"/>')
        for x, y in dinh_dat(ct.dau_dui, vt):
            msp.add_circle((x, y), radius=BAN_KINH_DAU_DUI_MM, dxfattribs={"layer": LAYER_DAU_DUI})
            svg.append(f'<circle cx="{x:.2f}" cy="{kho - y:.2f}" r="5" fill="none" '
                       f'stroke="#111" stroke-width="1.8" data-layer="{LAYER_DAU_DUI}"/>'
                       f'<circle cx="{x:.2f}" cy="{kho - y:.2f}" r="1.5" fill="#111" '
                       f'data-layer="{LAYER_DAU_DUI}"/>')

        svg.append(f'<text x="{tx:.0f}" y="{kho - ty:.0f}" font-size="60" '
                   f'text-anchor="middle">{html.escape(size)}</text>')

    Path(f"{ten}.dxf").parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(f"{ten}.dxf")
    Path(f"{ten}.svg").write_text("\n".join(svg) + "</svg>", encoding="utf-8")
    if ghi_plt:
        xuat_plt(sd, rap, cfg, f"{ten}.plt")
