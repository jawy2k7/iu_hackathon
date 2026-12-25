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
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from .cau_hinh import CHE_DO_CANH_SOI, CauHinh, CuonVai
from .doc_rap import ChiTiet, bien_doi
from .giac import (NGUONG_SONG_SONG_S, SoDo, ViTri, _quy_tac_goc, co_canh_soc, co_the_dung_nfp, dinh_dat,
                   giac as _giac_loi, goi_nest_nfp, hinh_theo_ma)
from .hinh_hoc import DaGiac, Diem, dien_tich as _dt_da_giac, doi, hop_bao, noi_da_giac, phong_xy, xoay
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
    >>> goc_cho_phep(CauHinh(che_do_canh_soi="mot_chieu", nghieng_toi_da=2.0))
    (0.0, 2.0, 358.0)

    `nghieng_toi_da` áp cho mọi chế độ trừ `bon_chieu` và `tu_do` (hai chế độ này bỏ qua nó). Với `tu_do`, bốn góc
    trả về chỉ là mốc đại diện: mọi góc trong [0, 360) đều hợp lệ, phải kiểm bằng `goc_duoc_phep`.
    """
    if cfg.che_do_canh_soi not in CHE_DO_CANH_SOI:
        raise ValueError(f"che_do_canh_soi '{cfg.che_do_canh_soi}' không thuộc {CHE_DO_CANH_SOI}")
    if cfg.che_do_canh_soi in ("bon_chieu", "tu_do"):
        return (0.0, 90.0, 180.0, 270.0)
    t = float(cfg.nghieng_toi_da)
    if not 0 <= t <= NGHIENG_TRAN:  # NaN cũng rơi vào đây
        raise ValueError(f"nghieng_toi_da = {t}, phải trong [0, {NGHIENG_TRAN}] độ")
    if cfg.che_do_canh_soi == "mot_chieu":
        return (0.0, t, 360.0 - t) if t else (0.0,)
    if t == 0:
        return (0.0, 180.0)
    return (0.0, t, 180.0 - t, 180.0, 180.0 + t, 360.0 - t)


def goc_cho_phep_chi_tiet(ten_chi_tiet: str, cfg: CauHinh) -> tuple[float, ...]:
    """Các góc được phép của một chi tiết: lấy ở `goc_chi_tiet` nếu có, không thì theo `che_do_canh_soi`.

    Góc riêng được đưa về [0, 360), bỏ trùng (1e-6 độ) và sắp tăng. Tên phải khớp hoàn toàn.
    >>> cfg = CauHinh(goc_chi_tiet={"CAP": (270, -270.0, 450)})
    >>> goc_cho_phep_chi_tiet("CAP", cfg), goc_cho_phep_chi_tiet("THAN", cfg)
    ((90.0, 270.0), (0.0, 180.0))
    """
    if ten_chi_tiet not in cfg.goc_chi_tiet:
        return goc_cho_phep(cfg)
    goc: list[float] = []
    for g in sorted(float(g) % 360.0 for g in cfg.goc_chi_tiet[ten_chi_tiet]):
        g = 0.0 if 360.0 - g <= 1e-6 else g
        if all(abs(g - h) > 1e-6 for h in goc):
            goc.append(g)
    return tuple(sorted(goc))


def ten_tu_ma(ma: str) -> str:
    """Tên chi tiết trong mã `ten|size`.

    >>> ten_tu_ma("THAN_TRUOC|M")
    'THAN_TRUOC'
    """
    return ma.rsplit("|", 1)[0]


def chieu_ao(goc: float) -> int:
    """0 nếu chi tiết quay về nửa [0, 180) độ, 1 nếu về nửa [180, 360): chiều tuyết của áo chứa nó.

    >>> [chieu_ao(g) for g in (0.0, 90.0, 180.0, 270.0, 359.99999999)]
    [0, 0, 1, 1, 0]
    """
    return int((goc + 1e-4) % 360.0 // 180.0)


def co_nest(cfg: CauHinh) -> list[str]:
    """Cờ canh sợi của nest ứng với `che_do_canh_soi`.

    >>> co_nest(CauHinh(che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0))
    ['--grain', '--tilt', '2.0']
    >>> co_nest(CauHinh(che_do_canh_soi="bon_chieu")), co_nest(CauHinh(che_do_canh_soi="tu_do"))
    ([], ['--free'])
    """
    return _quy_tac_goc(cfg)[0]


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


def _goc_hop_le(goc: float, cho_phep: Sequence[float] | None, tol: float = 1e-4) -> bool:
    """True nếu `goc` cách một mốc của `cho_phep` không quá `tol` độ; `cho_phep` = None: góc bất kỳ trong [0, 360)."""
    if cho_phep is None:
        return 0.0 <= goc < 360.0
    return min(abs((goc - g + 180.0) % 360.0 - 180.0) for g in cho_phep) <= tol


def goc_duoc_phep(goc: float, ten_chi_tiet: str, cfg: CauHinh) -> bool:
    """Chi tiết `ten_chi_tiet` có được đặt ở `goc` độ không, tính cả `goc_chi_tiet` và chế độ `tu_do`.

    >>> tu_do = CauHinh(che_do_canh_soi="tu_do", goc_chi_tiet={"CAP": (0, 180)})
    >>> goc_duoc_phep(37.5, "THAN", tu_do), goc_duoc_phep(37.5, "CAP", tu_do), goc_duoc_phep(37.5, "THAN", CauHinh())
    (True, False, False)
    """
    bat_ky = cfg.che_do_canh_soi == "tu_do" and ten_chi_tiet not in cfg.goc_chi_tiet
    return _goc_hop_le(goc, None if bat_ky else goc_cho_phep_chi_tiet(ten_chi_tiet, cfg))


def _goi(ham_giac: HamGiac, rap: Rap, ty_le: TyLe, cfg: CauHinh) -> SoDo:
    """Gọi `ham_giac` rồi chặn kết quả sai chiều vải hoặc sai góc riêng (theo dung sai 1e-4°)."""
    sd = ham_giac(rap, ty_le, cfg)
    sai = sorted({round(vt.goc, 6) for vt in sd.vi_tri if not goc_duoc_phep(vt.goc, ten_tu_ma(vt.ma), cfg)})
    if sai:
        rieng = " hoặc goc_chi_tiet" if cfg.goc_chi_tiet else ""
        raise ValueError(f"{ty_le}: hàm giác xoay {sai}°, chế độ {cfg.che_do_canh_soi}{rieng} không cho phép")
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


def phan_nhom_do_co(cuon_vai: Sequence[CuonVai], nguong_x: float = 0.005,
                    nguong_y: float = 0.005) -> list[dict[str, Any]]:
    """Gom cuộn vải có độ co gần nhau (complete-linkage) để dùng chung một bộ rập bù co.

    Mọi cặp cuộn trong nhóm lệch nhau <= nguong_x và <= nguong_y. Mỗi bước gộp hai nhóm gần nhất; cuộn được
    sắp trước nên kết quả không phụ thuộc thứ tự đầu vào. Độ co nhóm là trung bình có trọng số `dai_m`.
    >>> ds = [CuonVai("C2", 1500, 30, do_co_x=0.024), CuonVai("C1", 1500, 10, do_co_x=0.02),
    ...       CuonVai("C3", 1500, 20, do_co_x=0.04)]
    >>> [(n["ten_nhom"], n["do_co_x"], n["tong_dai_m"]) for n in phan_nhom_do_co(ds)]
    [('CO1', 0.023, 40.0), ('CO2', 0.04, 20.0)]
    """
    if not (nguong_x >= 0 and nguong_y >= 0):
        raise ValueError(f"ngưỡng gom độ co phải >= 0, đang là ({nguong_x}, {nguong_y})")

    def xa(rong: float, nguong: float) -> float:
        """Độ rộng nhóm chia cho ngưỡng; > 1 là vượt. Cộng 1e-9 vì 0,025 - 0,02 lớn hơn 0,005 một chút."""
        return 0.0 if rong <= 1e-9 else rong / (nguong + 1e-9)

    nhom: dict[tuple[float, float], list[CuonVai]] = {}
    for c in sorted(cuon_vai, key=lambda c: (c.do_co_x, c.do_co_y, c.ma_cuon, c.lo_mau, c.kho_vai, c.dai_m)):
        nhom.setdefault((c.do_co_x, c.do_co_y), []).append(c)
    # Mỗi cụm là (x nhỏ nhất, x lớn nhất, y nhỏ nhất, y lớn nhất, các cuộn)
    cum = [(x, x, y, y, ds) for (x, y), ds in nhom.items()]
    while True:
        gan = None
        for i, a in enumerate(cum):
            for j in range(i + 1, len(cum)):
                b = cum[j]
                d = max(xa(max(a[1], b[1]) - min(a[0], b[0]), nguong_x),
                        xa(max(a[3], b[3]) - min(a[2], b[2]), nguong_y))
                if d <= 1 and (gan is None or d < gan[0] - 1e-12):
                    gan = (d, i, j)
        if gan is None:
            break
        b, a = cum.pop(gan[2]), cum[gan[1]]
        cum[gan[1]] = (min(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), max(a[3], b[3]), a[4] + b[4])

    ra = []
    for *_, ds in cum:
        tong = math.fsum(c.dai_m for c in ds)
        nang = [c.dai_m / tong if tong > 0 else 1 / len(ds) for c in ds]
        # Làm tròn 1e-12 để nhóm toàn cuộn cùng độ co ra đúng độ co đó, không lệch bit cuối
        x, y = (round(math.fsum(w * v for w, v in zip(nang, gt)), 12)
                for gt in ([c.do_co_x for c in ds], [c.do_co_y for c in ds]))
        ra.append({"do_co_x": x, "do_co_y": y, "tong_dai_m": float(tong),
                   "cuon": sorted(ds, key=lambda c: (c.ma_cuon, c.do_co_x, c.do_co_y, c.dai_m))})
    ra.sort(key=lambda n: (n["do_co_x"], n["do_co_y"], n["cuon"][0].ma_cuon))
    return [{"ten_nhom": f"CO{i}", **n} for i, n in enumerate(ra, 1)]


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


def goc_khoi_ep_keo(ten: Iterable[str], cfg: CauHinh) -> tuple[float, ...]:
    """Góc được phép của khối ép keo = giao tập góc của các chi tiết trong khối (chi tiết con nằm ở 0° so với khối).

    >>> goc_khoi_ep_keo(["CO", "CAP"], CauHinh(goc_chi_tiet={"CAP": (90, 180)}))
    (180.0,)

    Với `tu_do`, chi tiết không có góc riêng không ràng buộc khối.
    """
    ten = sorted(set(ten))
    if cfg.che_do_canh_soi == "tu_do":
        ten = [t for t in ten if t in cfg.goc_chi_tiet]
        if not ten:
            return goc_cho_phep(cfg)
    dau, *con_lai = (goc_cho_phep_chi_tiet(t, cfg) for t in ten)
    giao = tuple(g for g in dau if all(_goc_hop_le(g, ds, 1e-6) for ds in con_lai))
    if not giao:
        chi_tiet = "; ".join(f"{t}: {goc_cho_phep_chi_tiet(t, cfg)}" for t in ten)
        raise ValueError(f"Khối ép keo không có góc chung cho mọi chi tiết ({chi_tiet})")
    return giao


def gom_khoi_ep_keo(rap: Rap, cfg: CauHinh) -> tuple[dict[str, list[ChiTiet]], KhoiEpKeo]:
    """Thay các chi tiết thuộc `nhom_ep_keo` bằng một khối chữ nhật cho mỗi áo (theo từng size).

    Trong khối, các chi tiết đều ở 0° và cách nhau >= bien_khe. Size có dưới 2 chi tiết trong nhóm thì
    giữ nguyên. Trả về (rập mới, thông tin để `bung_khoi_ep_keo` đặt lại từng chi tiết).
    Báo lỗi nếu các chi tiết trong một khối không có góc xoay chung (xem `goc_khoi_ep_keo`).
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
        goc_khoi_ep_keo((ct.ten for ct in con), cfg)  # báo lỗi sớm nếu khối không có góc chung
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


def cach_chia_can_bang(rap: Rap, ty_le: TyLe, cfg: CauHinh) -> TyLe:
    """Chọn số áo mỗi size quay 180° để tổng diện tích hai nhóm 0° và 180° cân bằng nhất.

    Với mỗi size, tách đôi phần chẵn (`n // 2` quay 180°) để hai áo cùng size ghép đầu-đuôi; các áo lẻ
    còn lại xếp theo diện tích giảm dần rồi gán tham lam vào nhóm đang có tổng diện tích nhỏ hơn.

    >>> h = lambda w: ((0.0, 0.0), (w, 0.0), (w, 10.0), (0.0, 10.0))
    >>> r = {s: [ChiTiet("A", s, h(10.0 + i), 1)] for i, s in enumerate("SML")}
    >>> cach_chia_can_bang(r, (1, 2, 1), CauHinh(don_hang={"S": 10, "M": 10, "L": 10}))
    (1, 1, 0)
    """
    n_size = len(ty_le)
    if sum(ty_le) <= 1:
        return (0,) * n_size
    dt_ao = [sum(_dt_da_giac(ct.hinh) * ct.so_luong for ct in rap[s]) for s in cfg.sizes[:n_size]]
    quay = [n // 2 for n in ty_le]
    le = sorted((k for k, n in enumerate(ty_le) if n % 2 == 1), key=lambda k: (-dt_ao[k], k))
    dt_0 = dt_180 = 0.0
    for k in le:
        if dt_180 < dt_0:
            quay[k] += 1
            dt_180 += dt_ao[k]
        else:
            dt_0 += dt_ao[k]
    if not any(quay) and le:
        quay[le[-1]] += 1
    return tuple(quay)


def _tao_rap_hai_chieu(rap: Rap, cfg: CauHinh) -> tuple[dict[str, list[ChiTiet]], dict[str, str]]:
    """Tạo bộ rập mở rộng thêm các size tạm `s~180` xoay sẵn 180° và bảng ánh xạ mã về mã gốc.

    Chi tiết có góc riêng thì bản quay 180° mang tên riêng `ten~180`, vì góc của nó tính trong hệ đã xoay.
    """
    rap_2: dict[str, list[ChiTiet]] = {s: list(ds) for s, ds in rap.items()}
    ma_goc: dict[str, str] = {}
    for s in cfg.sizes:
        rap_2[s + DUOI_180] = [
            replace(ct, ten=ct.ten + DUOI_180 if ct.ten in cfg.goc_chi_tiet else ct.ten, size=s + DUOI_180,
                    hinh=xoay(ct.hinh, 180.0)) for ct in rap[s]]
        ma_goc.update({q.ma: ct.ma for q, ct in zip(rap_2[s + DUOI_180], rap[s])})
    return rap_2, ma_goc


def _goc_theo_chieu(cfg: CauHinh) -> tuple[dict[str, tuple[float, ...]], set[int]]:
    """Tách góc riêng theo chiều áo: (goc_chi_tiet cho rập hai chiều, các chiều áo dùng được 0 / 1).

    Áo chiều 0 chỉ lấy góc trong [0, 180), áo chiều 1 (quay 180°) lấy góc trong [180, 360) rồi trừ 180 vì
    hình đã xoay sẵn. Chi tiết không có góc cho một chiều thì không áo nào được đặt theo chiều đó.
    >>> _goc_theo_chieu(CauHinh(goc_chi_tiet={"CAP": (90, 270)}))
    ({'CAP': (90.0,), 'CAP~180': (90.0,)}, {0, 1})
    >>> _goc_theo_chieu(CauHinh(goc_chi_tiet={"CAP": (90,)}))
    ({'CAP': (90.0,)}, {0})
    """
    goc: dict[str, tuple[float, ...]] = {}
    chieu = {0, 1}
    for ten in cfg.goc_chi_tiet:
        for c in (0, 1):
            nua = tuple(g - 180.0 * c for g in goc_cho_phep_chi_tiet(ten, cfg) if chieu_ao(g) == c)
            if nua:
                goc[ten + DUOI_180 * c] = nua
            else:
                chieu.discard(c)
    if not chieu:
        raise ValueError(f"cung_chieu_ao: goc_chi_tiet {cfg.goc_chi_tiet} không cho áo nào quay cùng một chiều")
    return goc, chieu


def _nhom_soc_hai_chieu(cfg: CauHinh) -> tuple[tuple[str, ...], ...]:
    """`nhom_canh_soc` cho rập hai chiều: thêm tên `ten~180` của chi tiết có góc riêng vào đúng nhóm của nó.

    >>> _nhom_soc_hai_chieu(CauHinh(goc_chi_tiet={"CAP": (90, 270)}, nhom_canh_soc=(("CAP", "TT"),)))
    (('CAP', 'TT', 'CAP~180'),)
    """
    return tuple(tuple(nhom) + tuple(t + DUOI_180 for t in nhom if t in cfg.goc_chi_tiet)
                 for nhom in cfg.nhom_canh_soc)


def _loc_cach_chia(cach_chia: Sequence[TyLe], ty_le: TyLe, chieu: set[int]) -> list[TyLe]:
    """Bỏ các cách chia dùng chiều áo không được phép; luôn còn ít nhất một cách."""
    if chieu == {0, 1}:
        return list(cach_chia)
    return [(0,) * len(ty_le) if chieu == {0} else tuple(ty_le)]


def _hoan_nguyen_cung_chieu(ty_le: TyLe, sd: SoDo, ma_goc: Mapping[str, str]) -> SoDo:
    """Đưa mã chi tiết và góc xoay của các size tạm `~180` về lại mã gốc với góc `(goc + 180) % 360`."""
    vi_tri = tuple(
        replace(vt, ma=ma_goc[vt.ma], goc=(vt.goc + 180.0) % 360.0) if vt.ma in ma_goc else vt
        for vt in sd.vi_tri
    )
    return SoDo(ty_le, sd.dai, sd.hieu_suat, vi_tri)


def giac_cung_chieu_ao(rap: Rap, ty_le: TyLe, cfg: CauHinh, ham_giac: HamGiac) -> SoDo:
    """Mọi chi tiết của một áo cùng quay 0° hoặc cùng quay 180°.

    Áo quay 180° thành một size tạm có hình xoay sẵn, rồi giác một chiều. Khi dùng `giac_nest` thật, ưu tiên
    cách chia cân bằng diện tích `cach_chia_can_bang` và phân bổ luồng song song (khi `cfg.luong >= 4`) để
    mỗi phương án chạy trọn ngân sách thời gian mà không bị chia đôi thời gian tìm kiếm.
    Chi tiết có góc riêng trong `goc_chi_tiet` theo chiều của áo chứa nó (xem `_goc_theo_chieu`).
    """
    goc_rieng, chieu = _goc_theo_chieu(cfg)
    all_0 = (0,) * len(ty_le)
    xen_ke = [0] * len(ty_le)
    for k in _tung_ao(ty_le)[1::2]:
        xen_ke[k] += 1

    # Bảo toàn chính xác hành vi cũ khi kiểm thử bằng hàm giác giả
    if ham_giac is not giac_nest:
        cach_chia = _loc_cach_chia(list(dict.fromkeys([all_0, tuple(xen_ke)])), ty_le, chieu)
        rap_2, ma_goc = _tao_rap_hai_chieu(rap, cfg)
        cfg_2 = replace(_chia_gio(cfg, len(cach_chia)), che_do_canh_soi="mot_chieu", goc_chi_tiet=goc_rieng,
                        nhom_canh_soc=_nhom_soc_hai_chieu(cfg),
                        don_hang={**cfg.don_hang, **{s + DUOI_180: n for s, n in cfg.don_hang.items()}})
        kq = [_goi(ham_giac, rap_2, tuple(n - q for n, q in zip(ty_le, quay)) + quay, cfg_2) for quay in cach_chia]
        return _hoan_nguyen_cung_chieu(ty_le, min(kq, key=lambda k: k.dai), ma_goc)

    # Chạy thật với `giac_nest`: nếu bật động cơ NFP thì có thể giải trực tiếp `moi_bo` trong C++
    if cfg.dong_co != "wave6" and co_the_dung_nfp(cfg) and not cfg.goc_chi_tiet and sum(ty_le) > 1:
        if cfg.dong_co in ("nfp", "nfp_ep") or (cfg.dong_co == "tu_dong" and cfg.giay_moi_so_do < NGUONG_SONG_SONG_S):
            sd_nfp = goi_nest_nfp(rap, ty_le, cfg)
            if math.isfinite(sd_nfp.dai):
                return sd_nfp
        else:
            # song_song hoặc tu_dong >= NGUONG_SONG_SONG_S: đua song song NFP `moi_bo` vs chia áo Wave 6
            def _wave6_chia(cfg_w6: CauHinh) -> SoDo:
                can_bang = cach_chia_can_bang(rap, ty_le, cfg_w6)
                uv: list[TyLe] = []
                thay: set[TyLe] = set()
                for q in (can_bang, tuple(xen_ke), all_0):
                    dq = tuple(n - x for n, x in zip(ty_le, q))
                    if q not in thay and dq not in thay:
                        uv.append(q)
                        thay.add(q)
                        thay.add(dq)
                uv = _loc_cach_chia(uv, ty_le, chieu)
                chon = uv[:2] if len(uv) >= 2 else uv[:1]
                r2, mg = _tao_rap_hai_chieu(rap, cfg_w6)
                cn = replace(cfg_w6, dong_co="wave6", che_do_canh_soi="mot_chieu", goc_chi_tiet=goc_rieng,
                             nhom_canh_soc=_nhom_soc_hai_chieu(cfg_w6),
                             don_hang={**cfg_w6.don_hang, **{s + DUOI_180: n for s, n in cfg_w6.don_hang.items()}})
                if cfg_w6.luong >= 2 and len(chon) >= 2:
                    lp = max(1, cfg_w6.luong // 2)
                    dsl = [max(1, cfg_w6.luong - lp), lp]
                    with ThreadPoolExecutor(max_workers=2) as tho:
                        rs = list(tho.map(lambda p: _goi(ham_giac, r2, tuple(n - q for n, q in zip(ty_le, p[0])) + p[0],
                                                         replace(cn, luong=p[1])), zip(chon, dsl)))
                else:
                    rs = [_goi(ham_giac, r2, tuple(n - q for n, q in zip(ty_le, chon[0])) + chon[0], cn)]
                return _hoan_nguyen_cung_chieu(ty_le, min(rs, key=lambda k: k.dai), mg)

            if cfg.luong <= 1:
                g_nfp = max(1.0, cfg.giay_moi_so_do * 0.5)
                g_w6 = max(1.0, cfg.giay_moi_so_do - g_nfp)
                sd_nfp = goi_nest_nfp(rap, ty_le, replace(cfg, giay_moi_so_do=g_nfp))
                sd_w6 = _wave6_chia(replace(cfg, giay_moi_so_do=g_w6))
            else:
                l_nfp = max(1, cfg.luong // 2)
                l_w6 = max(1, cfg.luong - l_nfp)
                with ThreadPoolExecutor(max_workers=2) as tho:
                    f_nfp = tho.submit(goi_nest_nfp, rap, ty_le, replace(cfg, luong=l_nfp))
                    f_w6 = tho.submit(_wave6_chia, replace(cfg, luong=l_w6))
                    sd_nfp, sd_w6 = f_nfp.result(), f_w6.result()
            return min((sd_nfp, sd_w6), key=lambda s: s.dai)

    # Chạy thật với `giac_nest`
    if sum(ty_le) <= 1 and not cfg.goc_chi_tiet:
        sd = _goi(ham_giac, rap, ty_le, replace(cfg, che_do_canh_soi="mot_chieu"))
        return SoDo(ty_le, sd.dai, sd.hieu_suat, sd.vi_tri)

    can_bang = cach_chia_can_bang(rap, ty_le, cfg)
    ung_vien: list[TyLe] = []
    da_thay: set[TyLe] = set()
    for q in (can_bang, tuple(xen_ke), all_0):
        doi_q = tuple(n - x for n, x in zip(ty_le, q))
        if q not in da_thay and doi_q not in da_thay:
            ung_vien.append(q)
            da_thay.add(q)
            da_thay.add(doi_q)
    ung_vien = _loc_cach_chia(ung_vien, ty_le, chieu)

    # Chọn số phương án phù hợp ngân sách luồng/thời gian
    if cfg.luong >= 6 and cfg.giay_moi_so_do >= 4.0 and len(ung_vien) >= 3:
        chon_chia = ung_vien[:3]
    elif len(ung_vien) >= 3:
        # Ngân sách ngắn: giữ phương án cân bằng diện tích + phương án all_0 (chặn dưới không kém 1 chiều)
        chon_chia = [ung_vien[0], all_0]
    else:
        chon_chia = ung_vien[:2]

    rap_2, ma_goc = _tao_rap_hai_chieu(rap, cfg)
    cfg_nen = replace(cfg, che_do_canh_soi="mot_chieu", goc_chi_tiet=goc_rieng,
                      nhom_canh_soc=_nhom_soc_hai_chieu(cfg),
                      don_hang={**cfg.don_hang, **{s + DUOI_180: n for s, n in cfg.don_hang.items()}})

    def _tl_mo_rong(quay: TyLe) -> TyLe:
        return tuple(n - q for n, q in zip(ty_le, quay)) + quay

    if cfg.luong >= 4 and len(chon_chia) >= 2:
        # Chạy song song bất đối xứng: cả nhóm cùng chạy trọn `cfg.giay_moi_so_do` wall-clock
        if len(chon_chia) == 2:
            luong_phu = max(1, min(cfg.luong - 2, cfg.luong // 3))
            ds_luong = [max(2, cfg.luong - luong_phu), luong_phu]
        else:
            luong_phu = max(1, cfg.luong // 4)
            ds_luong = [max(2, cfg.luong - 2 * luong_phu), luong_phu, luong_phu]
        nhiem_vu = [(_tl_mo_rong(q), replace(cfg_nen, luong=l)) for q, l in zip(chon_chia, ds_luong)]
        with ThreadPoolExecutor(max_workers=len(nhiem_vu)) as tho:
            kq = list(tho.map(lambda nv: _goi(ham_giac, rap_2, nv[0], nv[1]), nhiem_vu))
    else:
        # Ít luồng: tránh chia đôi thời gian khi ngắn; chia bất đối xứng 75% / 25% khi đủ dài
        giay = cfg.giay_moi_so_do
        if giay <= 1.5 or len(chon_chia) == 1:
            kq = [_goi(ham_giac, rap_2, _tl_mo_rong(chon_chia[0]), cfg_nen)]
        else:
            giay_phu = max(0.5, giay * 0.25)
            giay_chinh = max(0.5, giay - giay_phu)
            ds_giay = [giay_chinh, giay_phu]
            kq = [_goi(ham_giac, rap_2, _tl_mo_rong(q), replace(cfg_nen, giay_moi_so_do=g))
                  for q, g in zip(chon_chia[:2], ds_giay)]

    return _hoan_nguyen_cung_chieu(ty_le, min(kq, key=lambda k: k.dai), ma_goc)


def vung_loi_cuc_bo(vung_loi: Iterable[Sequence[float]], x: float) -> tuple[tuple[float, ...], ...]:
    """Vùng lỗi vải nhìn từ đoạn bắt đầu tại `x`: bỏ vùng đã nằm hẳn bên trái, cắt phần thò sang trái.

    >>> vung_loi_cuc_bo([(0, 0, 50, 9), (80, 0, 120, 9), (300, 5, 310, 9)], 100)
    ((0.0, 0, 20, 9), (200, 5, 210, 9))
    """
    return tuple((max(0.0, x0 - x), y0, max(1e-3, x1 - x), y1) for x0, y0, x1, y1 in vung_loi if x1 > x - 1e-3)


def giac_theo_doan(rap: Rap, ty_le: TyLe, cfg: CauHinh, ham_giac: HamGiac) -> SoDo:
    """Chia sơ đồ thành các đoạn nối tiếp theo chiều dài, mỗi đoạn trọn vẹn tối đa `ao_moi_doan` áo.

    Chi tiết của một áo nằm gần nhau nên ít lệch màu. Hai đoạn cách nhau bien_khe + 0,5 mm; hai đoạn
    cùng tỷ lệ size dùng chung một kết quả giác. `dai` = inf nếu có đoạn không vừa hoặc tổng quá dài.

    Vùng lỗi nằm cố định trên cây vải nên các đoạn được giác lần lượt: mỗi đoạn nhận vùng lỗi theo gốc của
    chính nó, và chỉ dùng chung kết quả với đoạn cùng tỷ lệ size lẫn cùng vùng lỗi cục bộ.
    """
    if cfg.ao_moi_doan < 1:
        raise ValueError(f"ao_moi_doan = {cfg.ao_moi_doan}, phải >= 1")
    ao, m = _tung_ao(ty_le), cfg.ao_moi_doan
    doan = [tuple(ao[i:i + m].count(k) for k in range(len(ty_le))) for i in range(0, len(ao), m)]
    # Có vùng lỗi thì xấu nhất là đoạn nào cũng phải giác riêng, nên chia giờ theo tổng số đoạn
    cfg_doan = _chia_gio(cfg, len(doan) if cfg.vung_loi_vai else len(set(doan)))
    da_giac: dict[tuple, SoDo] = {}

    khe = cfg.bien_khe + KHE_DOAN
    x, vi_tri = -khe, []
    for r in doan:
        x += khe
        loi = vung_loi_cuc_bo(cfg.vung_loi_vai, x)
        if (r, loi) not in da_giac:
            da_giac[r, loi] = ham_giac(rap, r, replace(cfg_doan, vung_loi_vai=loi))
        sd = da_giac[r, loi]
        if not math.isfinite(sd.dai):
            return SoDo(ty_le, math.inf, 0.0, ())
        vi_tri += [replace(vt, tx=vt.tx + x) for vt in sd.vi_tri]
        x += sd.dai
    if x > cfg.dai_toi_da:
        return SoDo(ty_le, math.inf, 0.0, ())
    return SoDo(ty_le, x, dien_tich(rap, ty_le, cfg) / (x * cfg.kho_vai), tuple(vi_tri))


# --- Hàm điều phối ---

def _kiem_nhom_canh_soc(rap: Rap, cfg: CauHinh) -> None:
    """Báo sớm nhóm canh sọc sai tên, hoặc có chi tiết bị gom vào khối ép keo (khối không giữ được pha sọc)."""
    ten_soc = {t for nhom in cfg.nhom_canh_soc for t in nhom}
    la = ten_soc - {ct.ten for ds in rap.values() for ct in ds}
    if la:
        raise ValueError(f"nhom_canh_soc có tên không có trong rập: {sorted(la)}")
    trung = ten_soc & set(cfg.nhom_ep_keo)
    if co_canh_soc(cfg) and trung:
        raise ValueError(f"nhom_ep_keo và nhom_canh_soc cùng có {sorted(trung)}: khối ép keo không canh sọc được")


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

    la = set(cfg.goc_chi_tiet) - {ct.ten for ds in rap.values() for ct in ds}
    if la:
        raise ValueError(f"goc_chi_tiet có tên không có trong rập: {sorted(la)}")
    _kiem_nhom_canh_soc(rap, cfg)
    rap_cat = ap_dung_do_co(rap, cfg)
    rap_giac, khoi = gom_khoi_ep_keo(ap_dung_khe_rieng(rap_cat, cfg), cfg)
    if khoi and cfg.goc_chi_tiet:
        # Tên khối dùng chung cho mọi size nên lấy giao góc của chi tiết con ở mọi khối
        con = {ten_tu_ma(vt.ma) for ds in khoi.values() for vt in ds}
        cfg = replace(cfg, goc_chi_tiet={**cfg.goc_chi_tiet, TEN_KHOI: goc_khoi_ep_keo(con, cfg)})
    sd = giac_theo_doan(rap_giac, ty_le, cfg, giac_doan) if cfg.chong_lech_mau else giac_doan(rap_giac, ty_le, cfg)

    # Tính lại từ hình thật: hình nới và khối ép keo có thể thừa vải ở hai đầu sơ đồ
    dai, vi_tri = sd.dai, bung_khoi_ep_keo(sd, khoi).vi_tri
    if vi_tri:
        hinh = hinh_theo_ma(rap_cat)
        xs = [x for vt in vi_tri for x, _ in dinh_dat(hinh[vt.ma], vt)]
        if cfg.vung_loi_vai or (cfg.chu_ky_soc_x > 0 and cfg.nhom_canh_soc):
            # Vùng lỗi và lưới sọc gắn với tọa độ vải: dồn sơ đồ về x = 0 sẽ đè vùng lỗi hoặc lệch sọc
            dai = max(xs)
        else:
            x0 = min(xs)
            dai = max(xs) - x0
            vi_tri = tuple(replace(vt, tx=vt.tx - x0) for vt in vi_tri)
        if dai > cfg.dai_toi_da + 1e-6:
            return SoDo(ty_le, math.inf, 0.0, ())
    return SoDo(ty_le, dai, dien_tich(rap_cat, ty_le, cfg) / (dai * cfg.kho_vai), vi_tri)
