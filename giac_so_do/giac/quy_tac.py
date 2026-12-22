"""Bước 9: bảy quy tắc vải (mức Dễ và Vừa) đặt lên trên bước giác. Gọi `giac_co_quy_tac` để dùng tất cả.

Thứ tự: bù độ co -> nới khe riêng -> gom khối ép keo -> chia đoạn chống lệch màu -> giác theo chiều vải
-> bung khối -> tính lại chiều dài từ hình thật.

Vị trí trả về luôn áp cho hình của `ap_dung_do_co(rap, cfg)`: hình đã bù co, chưa nới khe, chưa gom khối.
Khi `do_co_x` hoặc `do_co_y` khác 0, bước kiểm tra và bước xuất file phải nhận đúng bộ rập đó.
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Callable, Mapping, Sequence

from .cau_hinh import CHE_DO_CANH_SOI, CauHinh
from .doc_rap import ChiTiet, bien_doi
from .giac import SoDo, ViTri, dinh_dat, giac as _giac_loi, hinh_theo_ma
from .hinh_hoc import DaGiac, Diem, doi, hop_bao, noi_da_giac, phong_xy, xoay
from .ty_le import TyLe, dien_tich

Rap = Mapping[str, Sequence[ChiTiet]]
HamGiac = Callable[[Rap, TyLe, CauHinh], SoDo]
KhoiEpKeo = dict[str, tuple[ViTri, ...]]  # mã khối -> vị trí từng chi tiết con trong khối

NGHIENG_TRAN = 15.0           # độ, bằng giới hạn của `nest --tilt`
KHE_DOAN = 0.5                # mm cộng thêm vào bien_khe giữa hai đoạn
KHE_DU = 1e-6                 # mm, để sai số làm tròn không làm khe tụt dưới bien_khe
TEN_KHOI = "#KHOI_EP_KEO"
DUOI_180 = "~180"             # đuôi tên size tạm của các áo quay 180°


# --- Quy tắc 1 và 2: vải một chiều, nghiêng canh sợi nhẹ ---

def goc_cho_phep(cfg: CauHinh) -> tuple[float, ...]:
    """Các góc (độ) một chi tiết được phép xoay theo `che_do_canh_soi`.

    >>> goc_cho_phep(CauHinh(che_do_canh_soi="mot_chieu"))
    (0.0,)
    >>> goc_cho_phep(CauHinh(che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0))
    (0.0, 2.0, 178.0, 180.0, 182.0, 358.0)
    """
    if cfg.che_do_canh_soi not in CHE_DO_CANH_SOI:
        raise ValueError(f"che_do_canh_soi '{cfg.che_do_canh_soi}' không thuộc {CHE_DO_CANH_SOI}")
    if cfg.che_do_canh_soi == "mot_chieu":
        return (0.0,)
    if cfg.che_do_canh_soi != "nghieng_nhe" or cfg.nghieng_toi_da == 0:
        return (0.0, 180.0)
    t = float(cfg.nghieng_toi_da)
    if not 0 < t <= NGHIENG_TRAN:
        raise ValueError(f"nghieng_toi_da = {t}, phải trong [0, {NGHIENG_TRAN}] độ")
    return (0.0, t, 180.0 - t, 180.0, 180.0 + t, 360.0 - t)


def co_nest(cfg: CauHinh) -> list[str]:
    """Cờ canh sợi của nest ứng với `che_do_canh_soi`.

    >>> co_nest(CauHinh(che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0))
    ['--grain', '--tilt', '2.0']
    """
    goc = goc_cho_phep(cfg)
    if cfg.che_do_canh_soi == "cung_chieu_ao":
        raise ValueError("nest không biết chi tiết nào thuộc áo nào: dùng giac_cung_chieu_ao")
    if len(goc) == 1:
        return ["--one-way"]
    return ["--grain"] if len(goc) == 2 else ["--grain", "--tilt", repr(goc[1])]


def suy_vi_tri(ma: str, hinh: DaGiac, dinh: Sequence[Sequence[float]], goc_cho: Sequence[float],
               tol: float = 1e-6) -> ViTri:
    """Như `giac.tu_dinh` nhưng nhận mọi góc trong `goc_cho`: chọn góc khớp đỉnh nest trả về nhất.

    >>> suy_vi_tri("A", ((0, 0), (2, 0), (2, 1)), [(5, 5), (3, 5), (3, 4)], (0.0, 180.0))
    ViTri(ma='A', goc=180.0, tx=5.0, ty=5.0)
    """
    if len(dinh) != len(hinh):
        raise ValueError(f"{ma}: nest trả {len(dinh)} đỉnh, hình gốc có {len(hinh)}")
    thu = []
    for goc in goc_cho:
        q = xoay(hinh, goc)
        tx = sum(b[0] - a[0] for a, b in zip(q, dinh)) / len(q)
        ty = sum(b[1] - a[1] for a, b in zip(q, dinh)) / len(q)
        thu.append((max(math.dist(a, b) for a, b in zip(doi(q, tx, ty), dinh)), ViTri(ma, goc, tx, ty)))
    lech, vt = min(thu, key=lambda t: t[0])
    if lech > tol:
        raise ValueError(f"{ma}: đỉnh nest lệch {lech:.2e} mm, không khớp góc nào trong {tuple(goc_cho)}")
    return vt


def giac_nest(rap: Rap, ty_le: TyLe, cfg: CauHinh, giay: float | None = None) -> SoDo:
    """Ủy thác thống nhất về `giac.giac` (có bắt TimeoutExpired, mã thoát 3 và kiểm góc chuẩn)."""
    return _giac_loi(rap, ty_le, cfg, giay=giay)


def _goc_hop_le(goc: float, cho_phep: Sequence[float], tol: float = 1e-4) -> bool:
    """True nếu `goc` nằm trong dung sai `tol` độ quanh một mốc của `cho_phep`."""
    return min(abs((goc - g + 180.0) % 360.0 - 180.0) for g in cho_phep) <= tol


def _goi(ham_giac: HamGiac, rap: Rap, ty_le: TyLe, cfg: CauHinh) -> SoDo:
    """Gọi `ham_giac` rồi chặn kết quả sai chiều vải (theo dung sai 1e-4°)."""
    sd = ham_giac(rap, ty_le, cfg)
    cho = goc_cho_phep(cfg)
    sai = sorted({round(vt.goc, 6) for vt in sd.vi_tri if not _goc_hop_le(vt.goc, cho)})
    if sai:
        raise ValueError(f"{ty_le}: hàm giác xoay {sai}°, chế độ {cfg.che_do_canh_soi} không cho phép")
    return sd


# --- Quy tắc 3: độ co ---

def ap_dung_do_co(rap: Rap, cfg: CauHinh) -> dict[str, list[ChiTiet]]:
    """Phóng rập để sau khi vải co (x: chiều dài, y: khổ), chi tiết về đúng cỡ gốc.

    Chỉ áp một lần. Nếu đã đưa rập bù co vào vòng lặp thì đặt do_co_x = do_co_y = 0 trong cfg.
    """
    for ten, co in (("do_co_x", cfg.do_co_x), ("do_co_y", cfg.do_co_y)):
        if not 0 <= co < 0.5:
            raise ValueError(f"{ten} = {co}, phải trong [0; 0,5)")
    kx, ky = 1 / (1 - cfg.do_co_x), 1 / (1 - cfg.do_co_y)
    return {s: [bien_doi(ct, lambda p: phong_xy(p, kx, ky)) for ct in ds] for s, ds in rap.items()}


# --- Quy tắc 4: khe riêng từng chi tiết ---

def ap_dung_khe_rieng(rap: Rap, cfg: CauHinh) -> dict[str, list[ChiTiet]]:
    """Nới đường cắt của chi tiết có trong `khe_rieng` ra ngoài extra / 2 mm trước khi giác.

    Hình nới giữ nguyên mã và hệ tọa độ, nên ViTri tìm được áp thẳng cho hình gốc. Khe thật khi đó
    >= bien_khe + extra / 2 với chi tiết thường, >= bien_khe + extra giữa hai chi tiết cùng nới.
    Tên phải khớp hoàn toàn: "TAY" không gồm "TAY_LAT".
    """
    la = set(cfg.khe_rieng) - {ct.ten for ds in rap.values() for ct in ds}
    if la:
        raise ValueError(f"khe_rieng có tên không có trong rập: {sorted(la)}")
    for ten, mm in cfg.khe_rieng.items():
        if not 0 <= mm < math.inf:
            raise ValueError(f"khe_rieng['{ten}'] = {mm}, phải >= 0")

    def noi(ct: ChiTiet) -> ChiTiet:
        them = cfg.khe_rieng.get(ct.ten, 0.0)
        return replace(ct, hinh=noi_da_giac(ct.hinh, them / 2)) if them else ct
    return {s: [noi(ct) for ct in ds] for s, ds in rap.items()}


# --- Quy tắc 6: ép keo theo khối ---

def _xep_hang(co: Sequence[tuple[float, float]], dai_max: float, cao_max: float,
              khe: float) -> tuple[list[Diem], float, float] | None:
    """Xếp các hộp (dài, cao) thành từng hàng dọc trục x, thử mọi chiều dài hàng, lấy khối nhỏ nhất.

    Trả về (góc dưới trái từng hộp, dài khối, cao khối), hoặc None nếu không vừa dai_max × cao_max.
    >>> _xep_hang([(10, 4), (10, 4), (21, 2)], 100, 100, 1)
    ([(0.0, 0.0), (11.0, 0.0), (0.0, 5.0)], 21.0, 7.0)
    """
    thu_tu = sorted(range(len(co)), key=lambda i: (-co[i][1], -co[i][0]))
    gioi_han = {sum(co[i][0] for i in thu_tu[a:b]) + khe * (b - a - 1)
                for a in range(len(co)) for b in range(a + 1, len(co) + 1)}
    tot = None
    for gh in sorted(gioi_han):
        if not max(d for d, _ in co) <= gh <= dai_max:
            continue
        goc: list[Diem] = [(0.0, 0.0)] * len(co)
        x = y = cao_hang = dai = 0.0
        for i in thu_tu:
            d, c = co[i]
            if x > 0 and x + d > gh + 1e-9:
                x, y, cao_hang = 0.0, y + cao_hang + khe, 0.0
            goc[i] = (x, y)
            dai, cao_hang = max(dai, x + d), max(cao_hang, c)
            x += d + khe
        cao = y + cao_hang
        if dai <= dai_max and cao <= cao_max and (tot is None or dai * cao < tot[1] * tot[2]):
            tot = (goc, float(dai), float(cao))
    return tot


def gom_khoi_ep_keo(rap: Rap, cfg: CauHinh) -> tuple[dict[str, list[ChiTiet]], KhoiEpKeo]:
    """Thay các chi tiết thuộc `nhom_ep_keo` bằng một khối chữ nhật cho mỗi áo (theo từng size).

    Trong khối, các chi tiết đều ở 0° và cách nhau >= bien_khe. Size có dưới 2 chi tiết trong nhóm thì
    giữ nguyên. Trả về (rập mới, thông tin để `bung_khoi_ep_keo` đặt lại từng chi tiết).
    """
    la = set(cfg.nhom_ep_keo) - {ct.ten for ds in rap.values() for ct in ds}
    if la:
        raise ValueError(f"nhom_ep_keo có tên không có trong rập: {sorted(la)}")
    moi: dict[str, list[ChiTiet]] = {}
    thong_tin: KhoiEpKeo = {}
    for s, ds in rap.items():
        con = [ct for ct in ds if ct.ten in cfg.nhom_ep_keo for _ in range(ct.so_luong)]
        if len(con) < 2:
            moi[s] = list(ds)
            continue
        hop = [hop_bao(ct.hinh) for ct in con]
        kq = _xep_hang([(x1 - x0, y1 - y0) for x0, y0, x1, y1 in hop], cfg.dai_toi_da, cfg.kho_vai,
                       cfg.bien_khe + KHE_DU)
        if kq is None:
            raise ValueError(f"Size {s}: khối ép keo không vừa {cfg.dai_toi_da} × {cfg.kho_vai} mm")
        goc, dai, cao = kq
        khoi = ChiTiet(TEN_KHOI, s, ((0.0, 0.0), (dai, 0.0), (dai, cao), (0.0, cao)), 1)
        thong_tin[khoi.ma] = tuple(ViTri(ct.ma, 0.0, x - h[0], y - h[1]) for ct, h, (x, y) in zip(con, hop, goc))
        moi[s] = [ct for ct in ds if ct.ten not in cfg.nhom_ep_keo] + [khoi]
    return moi, thong_tin


def bung_khoi_ep_keo(sd: SoDo, thong_tin_khoi: KhoiEpKeo) -> SoDo:
    """Thay mỗi khối trong sơ đồ bằng các chi tiết con ở đúng vị trí. `dai`, `hieu_suat` giữ nguyên.

    >>> khoi = {"K": (ViTri("A", 0.0, 10.0, 0.0),)}
    >>> bung_khoi_ep_keo(SoDo((1,), 50.0, 0.5, (ViTri("K", 180.0, 50.0, 20.0),)), khoi).vi_tri
    (ViTri(ma='A', goc=180.0, tx=40.0, ty=20.0),)
    """
    ra: list[ViTri] = []
    for vt in sd.vi_tri:
        if vt.ma not in thong_tin_khoi:
            ra.append(vt)
            continue
        for con in thong_tin_khoi[vt.ma]:
            ((tx, ty),) = doi(xoay([(con.tx, con.ty)], vt.goc), vt.tx, vt.ty)
            ra.append(ViTri(con.ma, (vt.goc + con.goc) % 360.0, tx, ty))
    return replace(sd, vi_tri=tuple(ra))


# --- Quy tắc 5 và 7: mỗi áo cùng một chiều, chống lệch màu theo đoạn ---

def _tung_ao(ty_le: TyLe) -> list[int]:
    """Chỉ số size của từng áo: (2, 0, 1) -> [0, 0, 2]."""
    return [k for k, n in enumerate(ty_le) for _ in range(n)]


def _chia_gio(cfg: CauHinh, so_lan: int) -> CauHinh:
    """Chia `giay_moi_so_do` cho `so_lan` lần giác, mỗi lần ít nhất 1 giây (hoặc trọn thời gian nếu < 1)."""
    giay = cfg.giay_moi_so_do
    return replace(cfg, giay_moi_so_do=max(min(giay, 1.0), giay / so_lan))


def giac_cung_chieu_ao(rap: Rap, ty_le: TyLe, cfg: CauHinh, ham_giac: HamGiac) -> SoDo:
    """Mọi chi tiết của một áo cùng quay 0° hoặc cùng quay 180°.

    Áo quay 180° thành một size tạm có hình xoay sẵn, rồi giác một chiều. Thử hai cách chia (tất cả 0°,
    xen kẽ từng áo) và lấy sơ đồ ngắn hơn.
    """
    xen_ke = [0] * len(ty_le)
    for k in _tung_ao(ty_le)[1::2]:
        xen_ke[k] += 1
    cach_chia = list(dict.fromkeys([(0,) * len(ty_le), tuple(xen_ke)]))

    rap_2, ma_goc = {s: list(ds) for s, ds in rap.items()}, {}
    for s in cfg.sizes:
        rap_2[s + DUOI_180] = [replace(ct, size=s + DUOI_180, hinh=xoay(ct.hinh, 180.0)) for ct in rap[s]]
        ma_goc.update({q.ma: ct.ma for q, ct in zip(rap_2[s + DUOI_180], rap[s])})
    cfg_2 = replace(_chia_gio(cfg, len(cach_chia)), che_do_canh_soi="mot_chieu",
                    don_hang={**cfg.don_hang, **{s + DUOI_180: n for s, n in cfg.don_hang.items()}})

    kq = [_goi(ham_giac, rap_2, tuple(n - q for n, q in zip(ty_le, quay)) + quay, cfg_2) for quay in cach_chia]
    sd = min(kq, key=lambda k: k.dai)
    vi_tri = tuple(replace(vt, ma=ma_goc[vt.ma], goc=(vt.goc + 180.0) % 360.0) if vt.ma in ma_goc else vt
                   for vt in sd.vi_tri)
    return SoDo(ty_le, sd.dai, sd.hieu_suat, vi_tri)


def giac_theo_doan(rap: Rap, ty_le: TyLe, cfg: CauHinh, ham_giac: HamGiac) -> SoDo:
    """Chia sơ đồ thành các đoạn nối tiếp theo chiều dài, mỗi đoạn trọn vẹn tối đa `ao_moi_doan` áo.

    Chi tiết của một áo nằm gần nhau nên ít lệch màu. Hai đoạn cách nhau bien_khe + 0,5 mm; hai đoạn
    cùng tỷ lệ size dùng chung một kết quả giác. `dai` = inf nếu có đoạn không vừa hoặc tổng quá dài.
    """
    if cfg.ao_moi_doan < 1:
        raise ValueError(f"ao_moi_doan = {cfg.ao_moi_doan}, phải >= 1")
    ao, m = _tung_ao(ty_le), cfg.ao_moi_doan
    doan = [tuple(ao[i:i + m].count(k) for k in range(len(ty_le))) for i in range(0, len(ao), m)]
    cfg_doan = _chia_gio(cfg, len(set(doan)))
    da_giac = {r: ham_giac(rap, r, cfg_doan) for r in dict.fromkeys(doan)}

    khe = cfg.bien_khe + KHE_DOAN
    x, vi_tri = -khe, []
    for r in doan:
        x += khe
        vi_tri += [replace(vt, tx=vt.tx + x) for vt in da_giac[r].vi_tri]
        x += da_giac[r].dai
    if x > cfg.dai_toi_da:
        return SoDo(ty_le, math.inf, 0.0, ())
    return SoDo(ty_le, x, dien_tich(rap, ty_le, cfg) / (x * cfg.kho_vai), tuple(vi_tri))


# --- Hàm điều phối ---

def giac_co_quy_tac(rap: Rap, ty_le: TyLe, cfg: CauHinh, ham_giac: HamGiac | None = None) -> SoDo:
    """Giác `ty_le` với mọi quy tắc bật trong cfg. Dùng được làm `ham_giac` của vòng lặp Bước 7.

    `ham_giac` (mặc định `giac_nest`) là hàm giác lõi, phải theo `cfg.che_do_canh_soi`.
    `vi_tri` áp cho `ap_dung_do_co(rap, cfg)` (xem đầu file).
    """
    loi = ham_giac or giac_nest

    def giac_doan(r: Rap, tl: TyLe, c: CauHinh) -> SoDo:
        if c.che_do_canh_soi == "cung_chieu_ao":
            return giac_cung_chieu_ao(r, tl, c, loi)
        return _goi(loi, r, tl, c)

    rap_cat = ap_dung_do_co(rap, cfg)
    rap_giac, khoi = gom_khoi_ep_keo(ap_dung_khe_rieng(rap_cat, cfg), cfg)
    sd = giac_theo_doan(rap_giac, ty_le, cfg, giac_doan) if cfg.chong_lech_mau else giac_doan(rap_giac, ty_le, cfg)

    # Tính lại từ hình thật: hình nới và khối ép keo có thể thừa vải ở hai đầu sơ đồ
    dai, vi_tri = sd.dai, bung_khoi_ep_keo(sd, khoi).vi_tri
    if vi_tri:
        hinh = hinh_theo_ma(rap_cat)
        xs = [x for vt in vi_tri for x, _ in dinh_dat(hinh[vt.ma], vt)]
        x0 = min(xs)
        dai = max(xs) - x0
        vi_tri = tuple(replace(vt, tx=vt.tx - x0) for vt in vi_tri)
        if dai > cfg.dai_toi_da + 1e-6:
            return SoDo(ty_le, math.inf, 0.0, ())
    return SoDo(ty_le, dai, dien_tich(rap_cat, ty_le, cfg) / (dai * cfg.kho_vai), vi_tri)
