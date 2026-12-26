"""Bước 7: vòng lặp nối chọn kế hoạch (Bước 6) với giác thật (Bước 5), kèm các cách tăng tốc của Bước 10.

Tỷ lệ chưa giác dùng chiều dài ước tính. Mặc định là ước tính lạc quan: hiệu suất tốt nhất đã gặp + 1 điểm %.
Lưu ý:
- Ước tính này không chắc lạc quan với MỌI tỷ lệ, nên `xong = True` nghĩa là kế hoạch chỉ còn dùng
  sơ đồ đã giác, không phải đã chứng minh tối ưu.
- Vì mọi tỷ lệ chưa giác đều được cộng 1 điểm % so với sơ đồ tốt nhất, chúng thường trông rẻ hơn sơ đồ
  đã giác, nên vòng lặp hay chạy tới hết `so_lan_giac` (tài liệu: dừng sau 29 lượt).

Tùy chọn trong CauHinh (Bước 10):
- `dung_uoc_tinh_thong_minh`: dự đoán riêng cho từng tỷ lệ (`uoc_tinh.py`), vòng lặp dừng sớm hơn.
- `thu_muc_cache`: dùng lại sơ đồ đã giác ở lần chạy trước (`cache.py`).
- `song_song_so_do`: giác nhiều sơ đồ của cùng một vòng cùng lúc.
- `giay_nhanh`: vòng lặp giác nhanh, có kế hoạch cuối rồi mới giác kỹ các sơ đồ được chọn.
- `dung_column_generation`: đơn nhiều size thì sinh tỷ lệ dần (`chon_ke_hoach_lon`) thay vì liệt kê hết.
"""
from __future__ import annotations

import contextlib
import dataclasses
import math
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Iterator, Mapping, Sequence

from .cache import KhoCache, tao_khoa
from .cau_hinh import CauHinh, CuonVai, NhomDoCo
from .doc_rap import ChiTiet, tach_rap_theo_ma_vai
from .giac import SoDo
from .hinh_hoc import dien_tich as _dt_da_giac
from .ke_hoach import (
    UU_TIEN,
    KeHoach,
    chon_ke_hoach,
    chon_ke_hoach_da_kho,
    chon_ke_hoach_lon,
    kho_lam_tron,
    phan_bo_cuon_vai,
    ty_le_can_bang,
)
from .kiem_tra import kiem_so_do, kiem_tra, kiem_tra_da_cuon
from .quy_tac import ap_dung_do_co, giac_co_quy_tac, phan_nhom_do_co
from .ty_le import TyLe, dien_tich, liet_ke_ty_le
from .uoc_tinh import UocTinhHieuSuat

HamGiac = Callable[[Mapping[str, Sequence[ChiTiet]], TyLe, CauHinh], SoDo]

# Từ mức này trở lên thì sinh tỷ lệ dần thay vì liệt kê hết
NHIEU_SIZE = 6
NHIEU_TO_HOP = 2000


class KhongXepVua(ValueError):
    """Sơ đồ đầu tiên dài quá `dai_toi_da`: giảm `ao_toi_da` rồi chạy lại thì có thể được."""


def don_nhieu_size(cfg: CauHinh) -> bool:
    """True nếu đơn có quá nhiều tỷ lệ size để liệt kê hết.

    >>> don_nhieu_size(CauHinh()), don_nhieu_size(CauHinh(don_hang=dict.fromkeys("ABCDEFGH", 50)))
    (False, True)
    """
    so_size = len(cfg.sizes)
    return so_size >= NHIEU_SIZE or math.comb(so_size + cfg.ao_toi_da, cfg.ao_toi_da) - 1 > NHIEU_TO_HOP


def _giac_nhieu(rap: Mapping[str, Sequence[ChiTiet]], ds: Sequence[TyLe], cfg: CauHinh, ham_giac: HamGiac,
                kho: KhoCache | None, hop_le: Callable[[SoDo], bool] | None = None,
                ) -> Iterator[tuple[TyLe, SoDo]]:
    """Giác các tỷ lệ `ds`: lấy từ cache trước, phần còn lại giác song song tối đa `song_song_so_do` sơ đồ."""
    khoa = {r: tao_khoa(rap, r, cfg) for r in ds} if kho else {}
    can = []
    for r in ds:
        if kho and (sd := kho.lay(khoa[r])):
            yield r, sd
        else:
            can.append(r)
    if not can:
        return
    so_tho = max(1, min(cfg.song_song_so_do, len(can)))
    cfg_tho = dataclasses.replace(cfg, luong=max(1, cfg.luong // so_tho))  # chia đều CPU cho các lượt giác

    def lam(r: TyLe) -> SoDo:
        sd = ham_giac(rap, r, cfg_tho)
        # Chỉ lưu cache khi hữu hạn và vượt qua kiểm tra hợp lệ (nếu có)
        if kho and math.isfinite(sd.dai) and (hop_le is None or hop_le(sd)):
            kho.luu(khoa[r], sd)
        return sd

    if so_tho == 1:
        yield from ((r, lam(r)) for r in can)
    else:
        with ThreadPoolExecutor(max_workers=so_tho) as tho:  # luồng là đủ: việc nặng nằm trong tiến trình nest
            yield from zip(can, tho.map(lam, can))


def _vong_lap(rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh, uu_tien: str, ham_giac: HamGiac,
              in_ra: Callable[[str], None], kho: KhoCache | None,
              ) -> tuple[KeHoach | None, dict[TyLe, SoDo], bool]:
    """Vòng lặp chọn kế hoạch → giác các tỷ lệ mới → chọn lại. Trả về như `toi_uu`."""
    da_giac: dict[TyLe, SoDo] = {}
    nhieu_size = cfg.dung_column_generation and don_nhieu_size(cfg)
    uoc_tinh = UocTinhHieuSuat()

    def giac_that(ds: Sequence[TyLe]) -> None:
        for r, sd in _giac_nhieu(rap, ds, cfg, ham_giac, kho):
            da_giac[r] = sd
            in_ra(f"  giác {r}: {sd.dai / 1000:.3f} m, {sd.hieu_suat:.1%}")

    def chon(hs: float, so_moi_toi_da: int | None = None, cfg_chon: CauHinh | None = None) -> KeHoach | None:
        """Kế hoạch tốt nhất khi tỷ lệ chưa giác dùng chiều dài ước tính (`hs`: hiệu suất cho cách cũ)."""
        c = cfg_chon or cfg
        if nhieu_size:
            if c.dung_uoc_tinh_thong_minh:
                mo_hinh = uoc_tinh.mo_hinh(rap, da_giac, c)
                uoc = lambda r: float(mo_hinh([r])[0])  # noqa: E731
            else:
                uoc = lambda r: dien_tich(rap, r, c) / (c.kho_vai * hs)  # noqa: E731
            dai_thuc = {r: sd.dai for r, sd in da_giac.items()}
            return chon_ke_hoach_lon(rap, dai_thuc, uoc, c, uu_tien, so_moi_toi_da=so_moi_toi_da)[0]
        if c.dung_uoc_tinh_thong_minh:
            dai = uoc_tinh.du_doan_chieu_dai(rap, ung_vien, da_giac, c)
        else:
            dai = {r: dien_tich(rap, r, c) / (c.kho_vai * hs) for r in liet_ke_ty_le(rap, hs, c)}
        # Sơ đồ đã giác đứng sau, giữ đúng bài toán đưa vào CP-SAT như trước khi có các tùy chọn Bước 10
        chua = {r: d for r, d in dai.items() if r not in da_giac and d <= c.dai_toi_da}
        that = {r: sd.dai for r, sd in da_giac.items() if sd.dai <= c.dai_toi_da}
        return chon_ke_hoach({**chua, **that}, c, uu_tien)

    # Giác thử một sơ đồ để biết hiệu suất cỡ nào, làm mốc ước tính
    if nhieu_size:
        if not any(ty_le_can_bang(1, cfg)):
            return None, da_giac, False  # mọi size đều đặt ít hơn một bước lớp: bàn nào cũng cắt dư
        dai_nhat = cfg.dai_toi_da * cfg.kho_vai * 0.80
        dau = next((r for n in range(cfg.ao_toi_da, 0, -1)
                    if dien_tich(rap, r := ty_le_can_bang(n, cfg), cfg) <= dai_nhat), None)
    else:
        dau = max(liet_ke_ty_le(rap, 0.80, cfg), key=lambda r: (sum(r), min(r), -max(r)), default=None)
        ung_vien = liet_ke_ty_le(rap, 0.98, cfg) if cfg.dung_uoc_tinh_thong_minh else []
    if dau is None:
        raise KhongXepVua("Một áo cũng không xếp vừa. Kiểm tra đơn vị và chiều dài tối đa")
    giac_that([dau])

    da_thu_het_ngan_sach = False
    while True:
        hs = min(0.98, max(sd.hieu_suat for sd in da_giac.values()) + 0.01)
        if hs <= 0.01:
            raise KhongXepVua("Sơ đồ đầu tiên không xếp vừa dai_toi_da; hãy giảm ao_toi_da")
        con_lai = cfg.so_lan_giac - len(da_giac)
        if nhieu_size and con_lai <= 0:
            break
        if nhieu_size:
            # Vòng đầu (khi bộ ước tính chưa đủ mẫu): ưu tiên kế hoạch gọn để giữ ngân sách cho các vòng tinh chỉnh
            gioi_han_vong = con_lai
            if len(da_giac) < uoc_tinh.MAU_TOI_THIEU and con_lai > 5:
                gioi_han_vong = min(con_lai, max(5, (len(cfg.sizes) + 1) // 2 + 1))
            ke_hoach = chon(hs, so_moi_toi_da=max(1, gioi_han_vong))
            if ke_hoach is None and gioi_han_vong < con_lai:
                ke_hoach = chon(hs, so_moi_toi_da=con_lai)
            if ke_hoach is None:
                da_thu_het_ngan_sach = True
        else:
            ke_hoach = chon(hs)
        if ke_hoach is None:
            break
        moi = [r for r in ke_hoach if r not in da_giac]
        if not moi:
            return ke_hoach, da_giac, True
        if len(da_giac) + len(moi) > cfg.so_lan_giac:
            if con_lai > 0:
                # Chưa hết lượt: giác tiếp các sơ đồ trọng số lớn nhất trong kế hoạch thay vì bỏ cuộc ngay
                uu_tien_moi = sorted(moi, key=lambda r: (ke_hoach[r][1], ke_hoach[r][0]), reverse=True)
                giac_that(uu_tien_moi[:con_lai])
            break
        giac_that(moi)

    # Pha kết thúc: chọn kế hoạch tốt nhất trong các sơ đồ đã giác thật
    that = {r: sd.dai for r, sd in da_giac.items() if sd.dai <= cfg.dai_toi_da}
    kh_cuoi = chon_ke_hoach(that, cfg, uu_tien) if that else None
    con_lai = cfg.so_lan_giac - len(da_giac)
    if kh_cuoi is None and nhieu_size and con_lai > 0 and not da_thu_het_ngan_sach:
        # Giải cứu: còn lượt giác nhưng tập đã giác chưa ghép đủ đơn -> tìm kế hoạch tái dùng `that` + <= con_lai mới
        hs = min(0.98, max(sd.hieu_suat for sd in da_giac.values()) + 0.01)
        cfg_cuu = dataclasses.replace(cfg, giay_chon=min(cfg.giay_chon, 2.5))
        try:
            kh_cuu = chon(hs, so_moi_toi_da=con_lai, cfg_chon=cfg_cuu)
        except TimeoutError:
            kh_cuu = None
        if kh_cuu is not None:
            moi_cuu = [r for r in kh_cuu if r not in da_giac]
            if moi_cuu:
                uu_cuu = sorted(moi_cuu, key=lambda r: (kh_cuu[r][1], kh_cuu[r][0]), reverse=True)
                giac_that(uu_cuu[:con_lai])
            that = {r: sd.dai for r, sd in da_giac.items() if sd.dai <= cfg.dai_toi_da}
            kh_cuoi = chon_ke_hoach(that, cfg, uu_tien) if that else None
    return kh_cuoi, da_giac, False


def toi_uu(rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh, uu_tien: str = "re_nhat",
           ham_giac: HamGiac = giac_co_quy_tac, in_ra: Callable[[str], None] = print,
           ) -> tuple[KeHoach | None, dict[TyLe, SoDo], bool]:
    """Trả về (kế hoạch, {tỷ lệ: sơ đồ đã giác}, xong).

    xong = True: vòng lặp dừng tự nhiên. False: hết lượt giác (so_lan_giac) hoặc không có kế hoạch.
    Nếu `do_co_x` hoặc `do_co_y` khác 0, hàm tự áp bù độ co một lần lên rập trước khi chạy vòng lặp
    để ước tính, chia đơn, kiểm tra và cache nhất quán. `ham_giac` thay được bằng hàm giả để thử nhanh.
    """
    if cfg.do_co_x or cfg.do_co_y:
        rap = ap_dung_do_co(rap, cfg)
        cfg = dataclasses.replace(cfg, do_co_x=0.0, do_co_y=0.0)
    with KhoCache(cfg.thu_muc_cache) if cfg.thu_muc_cache else contextlib.nullcontext() as kho:
        cfg_vong = cfg if cfg.giay_nhanh is None else dataclasses.replace(cfg, giay_moi_so_do=cfg.giay_nhanh)
        ke_hoach, da_giac, xong = _vong_lap(rap, cfg_vong, uu_tien, ham_giac, in_ra, kho)
        if ke_hoach and cfg.giay_nhanh is not None:
            # Pha 2: giác kỹ các sơ đồ được chọn, chỉ lưu cache và thay khi hợp lệ + ngắn hơn
            kiem_ok = lambda sd: not (sd.vi_tri and kiem_so_do(rap, sd, cfg))  # noqa: E731
            for r, sd in _giac_nhieu(rap, list(ke_hoach), cfg, ham_giac, kho, hop_le=kiem_ok):
                cu = da_giac[r]
                if sd.dai < cu.dai and kiem_ok(sd):
                    da_giac[r] = sd
                in_ra(f"  tinh chỉnh {r}: {cu.dai / 1000:.3f} m -> {da_giac[r].dai / 1000:.3f} m")
        if kho:
            tk = kho.thong_ke()
            in_ra(f"  cache: dùng lại {tk['hit']} sơ đồ, giác mới {tk['miss']}")
    return ke_hoach, da_giac, xong


# --- PPJ Wave 1: phân nhóm độ co Denim & chia đơn đa khổ cuộn vải ---

KhoaHinhHoc = tuple[float, float, float]  # (kho_vai, do_co_x, do_co_y)


def _chia_nguyen_co_trong_so(tong: int, trong_so: Sequence[float]) -> list[int]:
    """Chia nguyên `tong >= 0` theo `trong_so` chuẩn hóa (phương pháp phần dư lớn nhất, tất định).

    >>> _chia_nguyen_co_trong_so(5, [0.35, 0.65])
    [2, 3]
    """
    if tong <= 0:
        return [0] * len(trong_so)
    thuc = [tong * w for w in trong_so]
    nguyen = [math.floor(x) for x in thuc]
    du = tong - sum(nguyen)
    if du > 0:
        thu_tu = sorted(range(len(trong_so)), key=lambda i: (-(thuc[i] - nguyen[i]), -trong_so[i], i))
        for i in thu_tu[:du]:
            nguyen[i] += 1
    return nguyen


def _chuan_hoa_don_nhom_do_co(nhom_do_co: Sequence[NhomDoCo], cfg: CauHinh) -> list[dict[str, int]]:
    """Tạo `don_hang` đầy đủ mọi size của `cfg.sizes` cho từng nhóm trong `nhom_do_co`.

    Nhóm chưa khai báo `don_hang` được chia phần còn lại của `cfg.don_hang` theo `ty_trong` chuẩn hóa;
    ưu tiên chia chẵn theo `cfg.buoc_lop` khi vẫn nằm trong `[dat, floor(dat * (1 + cfg.cat_du))]`.
    """
    if not nhom_do_co:
        raise ValueError("nhom_do_co không được rỗng")
    ten_da_thay: set[str] = set()
    for nh in nhom_do_co:
        if not nh.ten_nhom:
            raise ValueError("ten_nhom không được rỗng")
        if nh.ten_nhom in ten_da_thay:
            raise ValueError(f"Trùng tên nhóm độ co: '{nh.ten_nhom}'")
        ten_da_thay.add(nh.ten_nhom)
        if nh.don_hang is not None:
            la = set(nh.don_hang) - set(cfg.don_hang)
            if la:
                raise ValueError(f"Nhóm {nh.ten_nhom}: có size không thuộc đơn hàng: {sorted(la)}")
            for s, sl in nh.don_hang.items():
                if sl < 0:
                    raise ValueError(f"Nhóm {nh.ten_nhom}: size {s} có số lượng âm ({sl})")

    ds_don: list[dict[str, int]] = [
        {s: int(nh.don_hang.get(s, 0)) for s in cfg.sizes} if nh.don_hang is not None else {s: 0 for s in cfg.sizes}
        for nh in nhom_do_co
    ]
    thieu_dh = [i for i, nh in enumerate(nhom_do_co) if nh.don_hang is None]
    if not thieu_dh:
        return ds_don

    # Chuẩn hóa trọng số cho các nhóm cần tự chia đơn
    co_w = [i for i in thieu_dh if nhom_do_co[i].ty_trong is not None]
    khong_w = [i for i in thieu_dh if nhom_do_co[i].ty_trong is None]
    if not co_w:
        trong_so_tho = [1.0] * len(thieu_dh)
    elif not khong_w:
        trong_so_tho = [float(nhom_do_co[i].ty_trong) for i in thieu_dh]
    else:
        tong_co = math.fsum(float(nhom_do_co[i].ty_trong) for i in co_w)
        if tong_co >= 1.0 - 1e-12:
            raise ValueError("Phải khai báo ty_trong cho mọi nhóm chưa có don_hang khi tổng ty_trong đã >= 1")
        mac_dinh = (1.0 - tong_co) / len(khong_w)
        trong_so_tho = [
            float(nhom_do_co[i].ty_trong) if nhom_do_co[i].ty_trong is not None else mac_dinh
            for i in thieu_dh
        ]
    tong_w = math.fsum(trong_so_tho)
    if tong_w <= 0:
        raise ValueError("Tổng ty_trong của các nhóm cần chia đơn phải > 0")
    trong_so = [w / tong_w for w in trong_so_tho]

    b = cfg.buoc_lop
    for s in cfg.sizes:
        dat = cfg.don_hang[s]
        tran = math.floor(dat * (1 + cfg.cat_du))
        da_gan = sum(ds_don[i][s] for i, nh in enumerate(nhom_do_co) if nh.don_hang is not None)
        if da_gan > tran:
            raise ValueError(f"Size {s}: tổng đơn khai báo ({da_gan}) vượt mức cắt dư tối đa ({tran})")
        con = max(0, dat - da_gan)
        tran_con = tran - da_gan
        if con == 0:
            phan = [0] * len(thieu_dh)
        elif b > 1 and math.ceil(con / b) <= tran_con // b:
            q = math.ceil(con / b)
            phan = [dv * b for dv in _chia_nguyen_co_trong_so(q, trong_so)]
        else:
            phan = _chia_nguyen_co_trong_so(con, trong_so)
        for idx, sl in zip(thieu_dh, phan):
            ds_don[idx][s] = sl
    return ds_don


def chia_don_theo_nhom_do_co(
    rap: Mapping[str, Sequence[ChiTiet]],
    nhom_do_co: Sequence[NhomDoCo],
    cfg: CauHinh,
    uu_tien: str = "re_nhat",
    ham_giac: HamGiac = giac_co_quy_tac,
    in_ra: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Chia đơn hàng và tối ưu giác sơ đồ độc lập cho từng nhóm độ co (Denim Shrinkage Grouping).

    `rap` là rập chưa bù độ co. Nếu có nhóm chưa khai báo `don_hang`, tự phân bổ phần còn lại của
    `cfg.don_hang` theo `ty_trong` (ưu tiên bội số `buoc_lop` trong giới hạn `cat_du`).
    """
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải là một trong {UU_TIEN}")
    ds_don = _chuan_hoa_don_nhom_do_co(nhom_do_co, cfg)

    ds_kq: list[dict[str, Any]] = []
    loi_tong: list[str] = []
    cat_tong = [0] * len(cfg.sizes)

    for nh, dh_nhom in zip(nhom_do_co, ds_don):
        ao_dat = sum(dh_nhom.values())
        cfg_nhom = dataclasses.replace(cfg, do_co_x=nh.do_co_x, do_co_y=nh.do_co_y, don_hang=dict(dh_nhom))
        rap_bu = ap_dung_do_co(rap, cfg_nhom) if (nh.do_co_x or nh.do_co_y) else rap
        cfg_kiem = dataclasses.replace(cfg_nhom, do_co_x=0.0, do_co_y=0.0)

        if ao_dat == 0:
            kh_nhom: KeHoach = {}
            dg_nhom: dict[TyLe, SoDo] = {}
            xong_nhom = True
            loi_nhom: list[str] = []
        else:
            in_ra(f"[Độ co {nh.ten_nhom}] ({nh.do_co_x:.2%}, {nh.do_co_y:.2%}), {ao_dat} áo")
            kh_tim, dg_nhom, xong_nhom = toi_uu(rap, cfg_nhom, uu_tien=uu_tien, ham_giac=ham_giac, in_ra=in_ra)
            if kh_tim is None:
                kh_nhom = {}
                loi_nhom = [f"Nhóm {nh.ten_nhom}: không tìm được kế hoạch cắt"]
            else:
                kh_nhom = kh_tim
                loi_nhom = [f"Nhóm {nh.ten_nhom}: {e}" for e in kiem_tra(rap_bu, kh_nhom, dg_nhom, cfg_kiem)]

        for r, (lop, _) in kh_nhom.items():
            for k, n in enumerate(r):
                cat_tong[k] += n * lop
        ao_cat = sum(sum(r) * lop for r, (lop, _) in kh_nhom.items())
        vai_m = sum(lop * (dg_nhom[r].dai + cfg.dau_ban) / 1000.0 for r, (lop, _) in kh_nhom.items() if r in dg_nhom)
        so_ban = sum(ban for _, ban in kh_nhom.values())
        chi_phi = vai_m * cfg.gia_vai + so_ban * cfg.chi_phi_ban
        loi_tong.extend(loi_nhom)
        ds_kq.append({
            "ten_nhom": nh.ten_nhom,
            "do_co_x": nh.do_co_x,
            "do_co_y": nh.do_co_y,
            "don_hang": dict(dh_nhom),
            "ao_dat": ao_dat,
            "ao_cat": ao_cat,
            "vai_m": vai_m,
            "so_ban": so_ban,
            "chi_phi_dong": chi_phi,
            "ke_hoach": kh_nhom,
            "da_giac": dg_nhom,
            "xong": xong_nhom,
            "hop_le": not loi_nhom,
            "loi": loi_nhom,
        })

    for s, da_cat in zip(cfg.sizes, cat_tong):
        dat, tran = cfg.don_hang[s], math.floor(cfg.don_hang[s] * (1 + cfg.cat_du))
        if not dat <= da_cat <= tran:
            loi_tong.append(f"Tổng PO size {s}: cắt {da_cat} áo, đơn cần {dat} (tối đa {tran})")

    return {
        "hop_le": not loi_tong,
        "loi": loi_tong,
        "nhom": ds_kq,
        "tong_ao_dat": sum(cfg.don_hang.values()),
        "tong_ao_cat": sum(x["ao_cat"] for x in ds_kq),
        "tong_vai_m": sum(x["vai_m"] for x in ds_kq),
        "tong_so_ban": sum(x["so_ban"] for x in ds_kq),
        "tong_chi_phi_dong": sum(x["chi_phi_dong"] for x in ds_kq),
    }


def _ten_trong_quy_tac(cfg: CauHinh) -> set[str]:
    """Mọi tên chi tiết được nhắc trong các quy tắc theo tên."""
    return {*cfg.goc_chi_tiet, *cfg.khe_rieng, *cfg.nhom_ep_keo, *(t for nhom in cfg.nhom_canh_soc for t in nhom)}


def _loc_quy_tac_theo_ten(cfg: CauHinh, ten: set[str]) -> CauHinh:
    """Chỉ giữ các quy tắc theo tên áp cho chi tiết trong `ten` (chi tiết có mặt ở mã vải đang giác).

    >>> _loc_quy_tac_theo_ten(CauHinh(nhom_ep_keo=("CO", "TT"), nhom_canh_soc=(("TT", "TS"),)), {"TT"}).nhom_ep_keo
    ('TT',)
    """
    nhom_soc = (tuple(t for t in nhom if t in ten) for nhom in cfg.nhom_canh_soc)
    return dataclasses.replace(
        cfg,
        goc_chi_tiet={t: g for t, g in cfg.goc_chi_tiet.items() if t in ten},
        khe_rieng={t: k for t, k in cfg.khe_rieng.items() if t in ten},
        nhom_ep_keo=tuple(t for t in cfg.nhom_ep_keo if t in ten),
        nhom_canh_soc=tuple(nhom for nhom in nhom_soc if nhom),
    )


def _toi_uu_mot_ma_vai(ma_vai: str, rap_vai: Mapping[str, Sequence[ChiTiet]], cfg_vai: CauHinh, uu_tien: str,
                       ham_giac: HamGiac, in_ra: Callable[[str], None]) -> dict[str, Any]:
    """Tối ưu rồi kiểm định (verifier) đơn hàng của một mã vải; `cfg_vai.don_hang` là số áo phải cắt."""
    kh: KeHoach = {}
    da_giac: dict[TyLe, SoDo] = {}
    xong, loi = True, []
    if any(cfg_vai.don_hang.values()):
        in_ra(f"[Vải {ma_vai}] khổ {cfg_vai.kho_vai:g} mm, {sum(cfg_vai.don_hang.values())} áo")
        kh_tim, da_giac, xong = toi_uu(rap_vai, cfg_vai, uu_tien=uu_tien, ham_giac=ham_giac, in_ra=in_ra)
        if kh_tim is None:
            loi = [f"Vải {ma_vai}: không tìm được kế hoạch cắt (thử tăng cat_du, ban_toi_da hoặc giảm buoc_lop)"]
        else:
            kh = kh_tim
            cfg_kiem = dataclasses.replace(cfg_vai, do_co_x=0.0, do_co_y=0.0)
            loi = [f"Vải {ma_vai}: {e}" for e in kiem_tra(ap_dung_do_co(rap_vai, cfg_vai), kh, da_giac, cfg_kiem)]
    vai_m = sum(lop * (da_giac[r].dai + cfg_vai.dau_ban) / 1000.0 for r, (lop, _) in kh.items())
    so_ban = sum(ban for _, ban in kh.values())
    return {
        "ke_hoach": kh, "da_giac": da_giac, "xong": xong, "hop_le": not loi, "loi": loi,
        "ao_cat": {s: sum(r[k] * lop for r, (lop, _) in kh.items()) for k, s in enumerate(cfg_vai.sizes)},
        "vai_m": vai_m, "so_ban": so_ban, "chi_phi_dong": vai_m * cfg_vai.gia_vai + so_ban * cfg_vai.chi_phi_ban,
        "cau_hinh": cfg_vai,
    }


def toi_uu_da_ma_vai(
    rap: Mapping[str, Sequence[ChiTiet]],
    cfg: CauHinh,
    cau_hinh_theo_vai: Mapping[str, Mapping[str, Any]] | None = None,
    uu_tien: str = "re_nhat",
    *,
    ma_vai_chinh: str = "CHINH",
    ham_giac: HamGiac = giac_co_quy_tac,
    in_ra: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Lập kế hoạch cho mọi mã vải của một mã hàng: vải chính trước, vải phụ (lót, keo...) theo số áo thực cắt.

    `cau_hinh_theo_vai` = {mã vải: {trường CauHinh: giá trị}}, ví dụ {"LOT": {"kho_vai": 1500, "gia_vai": 25000}}.
    Vải phụ thừa hưởng `cfg`, trừ `vung_loi_vai` (vị trí lỗi là của riêng cây vải chính) và các quy tắc theo tên
    của chi tiết không có trong mã vải đó. Rập không có `ma_vai_chinh` thì lấy mã có tổng diện tích lớn nhất.
    """
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải là một trong {UU_TIEN}")
    rap_vai = tach_rap_theo_ma_vai(rap)
    if not rap_vai:
        raise ValueError("Rập không có chi tiết nào")
    ghi_de = {ma: dict(gt) for ma, gt in (cau_hinh_theo_vai or {}).items()}
    if la := set(ghi_de) - set(rap_vai):
        raise ValueError(f"cau_hinh_theo_vai có mã vải không có trong rập: {sorted(la)} (rập có {sorted(rap_vai)})")
    hop_le = {f.name for f in dataclasses.fields(CauHinh)} - {"don_hang"}  # don_hang do vải chính quyết định
    for ma, gt in ghi_de.items():
        if la := set(gt) - hop_le:
            raise ValueError(f"cau_hinh_theo_vai['{ma}'] có trường không hỗ trợ: {sorted(la)}")
    if la := _ten_trong_quy_tac(cfg) - {ct.ten for ds in rap.values() for ct in ds}:
        raise ValueError(f"Quy tắc theo tên nhắc tới chi tiết không có trong rập: {sorted(la)}")

    if ma_vai_chinh not in rap_vai:
        def tong_dien_tich(ma: str) -> float:
            return sum(_dt_da_giac(ct.hinh) * ct.so_luong * cfg.don_hang.get(s, 0)
                       for s, ds in rap_vai[ma].items() for ct in ds)
        ma_vai_chinh = max(sorted(rap_vai), key=tong_dien_tich)

    def cau_hinh_vai(ma: str, don: Mapping[str, int]) -> CauHinh:
        nen = cfg if ma == ma_vai_chinh else dataclasses.replace(cfg, vung_loi_vai=())
        nen = _loc_quy_tac_theo_ten(nen, {ct.ten for ds in rap_vai[ma].values() for ct in ds})
        don_vai = {s: don[s] for s in cfg.sizes if rap_vai[ma].get(s) and don[s] > 0}
        return dataclasses.replace(nen, **{**ghi_de.get(ma, {}), "don_hang": don_vai})

    chinh = _toi_uu_mot_ma_vai(ma_vai_chinh, rap_vai[ma_vai_chinh], cau_hinh_vai(ma_vai_chinh, cfg.don_hang),
                               uu_tien, ham_giac, in_ra)
    don_thuc_cat = {s: chinh["ao_cat"].get(s, 0) for s in cfg.sizes}
    theo_ma_vai = {ma_vai_chinh: chinh}
    loi = list(chinh["loi"])
    loi += [f"Vải {ma_vai_chinh}: size {s} đặt {n} áo nhưng không có chi tiết nào ở mã vải này"
            for s, n in cfg.don_hang.items() if n > 0 and not rap_vai[ma_vai_chinh].get(s)]
    for ma in sorted(set(rap_vai) - {ma_vai_chinh}) if chinh["ke_hoach"] else ():
        kq = _toi_uu_mot_ma_vai(ma, rap_vai[ma], cau_hinh_vai(ma, don_thuc_cat), uu_tien, ham_giac, in_ra)
        if kq["ke_hoach"]:
            kq["loi"] += [f"Vải {ma}: size {s} cắt {n} áo, ít hơn {don_thuc_cat[s]} áo vải chính đã cắt"
                          for s, n in kq["ao_cat"].items() if n < don_thuc_cat[s]]
            kq["hop_le"] = not kq["loi"]
        theo_ma_vai[ma] = kq
        loi += kq["loi"]

    return {
        "hop_le": not loi, "loi": loi, "ma_vai_chinh": ma_vai_chinh,
        "don_hang_goc": dict(cfg.don_hang), "don_thuc_cat": don_thuc_cat, "theo_ma_vai": theo_ma_vai,
        "tong_vai_m": sum(k["vai_m"] for k in theo_ma_vai.values()),
        "tong_so_ban": sum(k["so_ban"] for k in theo_ma_vai.values()),
        "tong_chi_phi_dong": sum(k["chi_phi_dong"] for k in theo_ma_vai.values()),
    }


def _giac_nhieu_geo(
    nhiem_vu: Sequence[tuple[KhoaHinhHoc, TyLe]],
    rap_theo_geo: Mapping[KhoaHinhHoc, Mapping[str, Sequence[ChiTiet]]],
    cfg_theo_geo: Mapping[KhoaHinhHoc, CauHinh],
    cfg_goc: CauHinh,
    ham_giac: HamGiac,
    kho: KhoCache | None,
    hop_le: Callable[[KhoaHinhHoc, SoDo], bool] | None = None,
) -> list[tuple[KhoaHinhHoc, TyLe, SoDo]]:
    """Giác danh sách `(geo_key, ty_le)`: ưu tiên lấy cache SQLite, phần còn lại chạy song song nếu bật."""
    if not nhiem_vu:
        return []
    ket_qua: dict[tuple[KhoaHinhHoc, TyLe], SoDo] = {}
    khoa_map: dict[tuple[KhoaHinhHoc, TyLe], str] = {}
    can: list[tuple[KhoaHinhHoc, TyLe]] = []
    for cap in nhiem_vu:
        geo, r = cap
        if kho:
            k = khoa_map[cap] = tao_khoa(rap_theo_geo[geo], r, cfg_theo_geo[geo])
            sd = kho.lay(k)
            if sd is not None:
                ket_qua[cap] = sd
                continue
        can.append(cap)

    if can:
        so_tho = max(1, min(cfg_goc.song_song_so_do, len(can)))
        luong_tho = max(1, cfg_goc.luong // so_tho)

        def lam(cap: tuple[KhoaHinhHoc, TyLe]) -> SoDo:
            geo, r = cap
            cfg_chay = dataclasses.replace(cfg_theo_geo[geo], luong=luong_tho)
            sd = ham_giac(rap_theo_geo[geo], r, cfg_chay)
            if kho and math.isfinite(sd.dai) and (hop_le is None or hop_le(geo, sd)):
                kho.luu(khoa_map[cap], sd)
            return sd

        if so_tho == 1:
            for cap in can:
                ket_qua[cap] = lam(cap)
        else:
            with ThreadPoolExecutor(max_workers=so_tho) as tho:
                for cap, sd in zip(can, tho.map(lam, can)):
                    ket_qua[cap] = sd

    return [(geo, r, ket_qua[(geo, r)]) for geo, r in nhiem_vu]


def _gom_nhom_cuon(cuon_vai: Sequence[CuonVai], cfg: CauHinh, nguong_gom_co: float) -> list[dict[str, Any]]:
    """Gom `cuon_vai` theo `(lo_mau, kho_lam_tron)` rồi áp `phan_nhom_do_co` trong từng cụm, tất định."""
    if not cuon_vai:
        raise ValueError("cuon_vai không được rỗng")
    if nguong_gom_co < 0:
        raise ValueError(f"nguong_gom_co phải >= 0, đang là {nguong_gom_co}")
    ma_da_thay: set[str] = set()
    for c in cuon_vai:
        if c.ma_cuon in ma_da_thay:
            raise ValueError(f"Danh sách cuộn vải có mã trùng nhau: '{c.ma_cuon}'")
        ma_da_thay.add(c.ma_cuon)

    theo_lo_kho: dict[tuple[str, float], list[CuonVai]] = {}
    for c in cuon_vai:
        theo_lo_kho.setdefault((c.lo_mau, kho_lam_tron(c.kho_vai)), []).append(c)

    ds_nhom: list[dict[str, Any]] = []
    for lo_mau, kho in sorted(theo_lo_kho):
        for cum in phan_nhom_do_co(theo_lo_kho[(lo_mau, kho)], nguong_gom_co, nguong_gom_co):
            ds_cuon: list[CuonVai] = cum["cuon"]
            tong_m = float(cum["tong_dai_m"])
            if tong_m > 0:
                gia_tb = math.fsum(
                    c.dai_m * (cfg.gia_vai if c.gia_vai is None else c.gia_vai) for c in ds_cuon
                ) / tong_m
            else:
                gia_tb = float(cfg.gia_vai)
            kho_nhan = int(kho) if abs(kho - round(kho)) <= 1e-6 else kho
            nhom_id = f"{lo_mau}|W{kho_nhan}|{cum['ten_nhom']}"
            ds_nhom.append({
                "nhom_id": nhom_id,
                "lo_mau": lo_mau,
                "kho_vai": float(kho),
                "do_co_x": float(cum["do_co_x"]),
                "do_co_y": float(cum["do_co_y"]),
                "geo_key": (float(kho), float(cum["do_co_x"]), float(cum["do_co_y"])),
                "cuon": ds_cuon,
                "ton_kho_m": tong_m,
                "gia_vai": gia_tb,
            })
    return ds_nhom


def _sinh_cot_nhom_lon(
    rap_geo: Mapping[str, Sequence[ChiTiet]],
    da_giac_k: Mapping[TyLe, SoDo],
    uoc_fn: Callable[[TyLe], float],
    cfg_geo: CauHinh,
    uu_tien: str,
) -> list[TyLe]:
    """Sinh tập cột gọn cho một cấu hình hình học khi không gian tổ hợp quá lớn để liệt kê hết."""
    from .ke_hoach import _sinh_cot, _tran_ao

    cot_cu = {r: sd.dai for r, sd in da_giac_k.items() if math.isfinite(sd.dai) and sd.dai <= cfg_geo.dai_toi_da}
    dai: dict[TyLe, float] = dict(cot_cu)
    cam = {r for r, sd in da_giac_k.items() if not math.isfinite(sd.dai) or sd.dai > cfg_geo.dai_toi_da}

    def uoc(r: TyLe) -> float:
        return math.inf if r in cam else float(uoc_fn(r))

    def them(r: TyLe) -> bool:
        if r not in dai and r not in cam:
            d = uoc(r)
            if math.isfinite(d) and d <= cfg_geo.dai_toi_da:
                dai[r] = d
            else:
                cam.add(r)
        return r in dai

    so_size = len(cfg_geo.sizes)
    don_vi = [tuple(int(i == k) for i in range(so_size)) for k in range(so_size)]
    for e, tran in zip(don_vi, _tran_ao(cfg_geo)):
        for n in range(1, tran + 1):
            them(tuple(n * v for v in e))
    can_bang = [r for n in range(cfg_geo.ao_toi_da, 0, -1) if any(r := ty_le_can_bang(n, cfg_geo)) and them(r)]
    if not dai:
        return []

    moc = can_bang[0] if can_bang else next(iter(dai))
    dt_e = [dien_tich(rap_geo, e, cfg_geo) for e in don_vi]
    mm_moi_dt = dai[moc] / max(1e-9, dien_tich(rap_geo, moc, cfg_geo))
    mm_moi_dt_min = min(
        [d / max(1e-9, dien_tich(rap_geo, r, cfg_geo)) for r, d in dai.items()]
        + [1.0 / (cfg_geo.kho_vai * 0.98)]
    )
    dai_ao = [mm_moi_dt * dt for dt in dt_e]
    dai_ao_loc = [mm_moi_dt_min * dt for dt in dt_e]
    _sinh_cot(dai, uoc, dai_ao, dai_ao_loc, cfg_geo, uu_tien)
    return list(dai)


def _chon_so_do_moc(
    rap_geo: Mapping[str, Sequence[ChiTiet]],
    cfg_geo: CauHinh,
    liet_ke_het: bool,
) -> list[TyLe]:
    """Danh sách ứng viên sơ đồ mốc ưu tiên (thử từ nhiều áo xuống ít áo nếu bị quá dài)."""
    ung_vien: list[TyLe] = []
    if liet_ke_het:
        ds = liet_ke_ty_le(rap_geo, 0.80, cfg_geo)
        if ds:
            ung_vien.append(max(ds, key=lambda r: (sum(r), min(r), -max(r))))
            ung_vien.append(min(ds, key=lambda r: (sum(r), dien_tich(rap_geo, r, cfg_geo))))
    else:
        dai_nhat = cfg_geo.dai_toi_da * cfg_geo.kho_vai * 0.80
        for n in range(cfg_geo.ao_toi_da, 0, -1):
            r = ty_le_can_bang(n, cfg_geo)
            if any(r) and dien_tich(rap_geo, r, cfg_geo) <= dai_nhat:
                ung_vien.append(r)
                break
        r1 = ty_le_can_bang(1, cfg_geo)
        if any(r1):
            ung_vien.append(r1)
    # Phương án dự phòng 1 áo nhỏ nhất nếu vẫn chưa có ứng viên
    so_size = len(cfg_geo.sizes)
    if so_size > 0:
        don_vi = [tuple(int(i == k) for i in range(so_size)) for k in range(so_size)]
        ung_vien.append(min(don_vi, key=lambda r: dien_tich(rap_geo, r, cfg_geo)))
    return list(dict.fromkeys(ung_vien))


def toi_uu_da_cuon(
    rap: Mapping[str, Sequence[ChiTiet]],
    cuon_vai: Sequence[CuonVai],
    cfg: CauHinh,
    uu_tien: str = "re_nhat",
    *,
    nguong_gom_co: float = 0.005,
    ham_giac: HamGiac = giac_co_quy_tac,
    in_ra: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Chia đơn hàng tối ưu trên nhiều khổ vải, nhiều lô màu và nhiều nhóm độ co theo tồn kho cuộn thật.

    - Gom cuộn vải theo `(lo_mau, kho_lam_tron)` rồi phân cụm độ co bằng `phan_nhom_do_co`.
    - Chia sẻ kết quả giác thật giữa các nhóm khác `lo_mau` có cùng `(kho_vai, do_co_x, do_co_y)`.
    - Phối hợp `chon_ke_hoach_da_kho` ↔ giác thật → `phan_bo_cuon_vai` → kiểm định `kiem_tra_da_cuon`.
    """
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải là một trong {UU_TIEN}")
    ds_nhom = _gom_nhom_cuon(cuon_vai, cfg, nguong_gom_co)
    nhom_theo_id = {nh["nhom_id"]: nh for nh in ds_nhom}
    ton_kho_theo_nhom = {nh["nhom_id"]: nh["ton_kho_m"] for nh in ds_nhom}
    gia_theo_nhom = {nh["nhom_id"]: nh["gia_vai"] for nh in ds_nhom}
    cuon_m_tat_ca = {nh["nhom_id"]: [c.dai_m for c in nh["cuon"]] for nh in ds_nhom}

    # Chuẩn bị rập bù độ co & cấu hình cho từng khóa hình học duy nhất (kho_vai, do_co_x, do_co_y)
    ds_geo = list(dict.fromkeys(nh["geo_key"] for nh in ds_nhom))
    rap_theo_geo: dict[KhoaHinhHoc, Mapping[str, Sequence[ChiTiet]]] = {}
    cfg_theo_geo: dict[KhoaHinhHoc, CauHinh] = {}
    for geo in ds_geo:
        kho_v, co_x, co_y = geo
        cfg_co = dataclasses.replace(cfg, kho_vai=kho_v, do_co_x=co_x, do_co_y=co_y)
        rap_theo_geo[geo] = ap_dung_do_co(rap, cfg_co) if (co_x or co_y) else rap
        cfg_theo_geo[geo] = dataclasses.replace(cfg_co, do_co_x=0.0, do_co_y=0.0)

    tong_to_hop = math.comb(len(cfg.sizes) + cfg.ao_toi_da, cfg.ao_toi_da) - 1
    liet_ke_het = (not cfg.dung_column_generation) or (tong_to_hop <= NHIEU_TO_HOP)
    ung_vien_geo: dict[KhoaHinhHoc, list[TyLe]] = {
        geo: liet_ke_ty_le(rap_theo_geo[geo], 0.98, cfg_theo_geo[geo]) for geo in ds_geo
    } if liet_ke_het else {}

    da_giac_geo: dict[KhoaHinhHoc, dict[TyLe, SoDo]] = {geo: {} for geo in ds_geo}
    uoc_tinh = UocTinhHieuSuat()
    cfg_vong_theo_geo = {
        geo: (c if cfg.giay_nhanh is None else dataclasses.replace(c, giay_moi_so_do=cfg.giay_nhanh))
        for geo, c in cfg_theo_geo.items()
    }
    ton_kho_theo_geo = {
        geo: sum(nh["ton_kho_m"] for nh in ds_nhom if nh["geo_key"] == geo) for geo in ds_geo
    }

    def tong_da_giac() -> int:
        return sum(len(d) for d in da_giac_geo.values())

    def uoc_chieu_dai_geo(geo: KhoaHinhHoc, hs_mac_dinh: float) -> dict[TyLe, float]:
        rap_g = rap_theo_geo[geo]
        cfg_g = cfg_theo_geo[geo]
        dg_g = da_giac_geo[geo]
        hs_rieng = max((sd.hieu_suat for sd in dg_g.values() if math.isfinite(sd.dai)), default=0.0)
        hs = min(0.98, (hs_rieng if hs_rieng > 0 else hs_mac_dinh) + 0.01)
        mau_khac = [
            (g2[0], da_giac_geo[g2]) for g2 in ds_geo
            if g2 != geo and g2[1:] == geo[1:] and any(math.isfinite(sd.dai) for sd in da_giac_geo[g2].values())
        ]
        if liet_ke_het:
            ds_uv = ung_vien_geo[geo]
            if not ds_uv:
                return {}
            if cfg.dung_uoc_tinh_thong_minh:
                dai_map = uoc_tinh.du_doan_chieu_dai(rap_g, ds_uv, dg_g, cfg_g, mau_kho_khac=mau_khac)
            else:
                dai_map = {
                    r: (dg_g[r].dai if r in dg_g else dien_tich(rap_g, r, cfg_g) / (cfg_g.kho_vai * hs))
                    for r in ds_uv
                }
            return {r: d for r, d in dai_map.items() if math.isfinite(d) and d <= cfg_g.dai_toi_da}

        # Không gian tổ hợp lớn: sinh cột bằng chon_ke_hoach_lon trên từng khóa hình học
        if cfg.dung_uoc_tinh_thong_minh:
            mo_hinh = uoc_tinh.mo_hinh(rap_g, dg_g, cfg_g, mau_kho_khac=mau_khac)
            uoc_fn: Callable[[TyLe], float] = lambda r: float(mo_hinh([r])[0])  # noqa: E731
        else:
            uoc_fn = lambda r: dien_tich(rap_g, r, cfg_g) / (cfg_g.kho_vai * hs)  # noqa: E731
        cot = _sinh_cot_nhom_lon(rap_g, dg_g, uoc_fn, cfg_g, uu_tien)
        ra: dict[TyLe, float] = {}
        for r in cot:
            d = dg_g[r].dai if r in dg_g else uoc_fn(r)
            if math.isfinite(d) and d <= cfg_g.dai_toi_da:
                ra[r] = float(d)
        return ra

    kh_cuoi: dict[str, KeHoach] | None = None
    nhom_siet_cuon: set[str] = set()

    with KhoCache(cfg.thu_muc_cache) if cfg.thu_muc_cache else contextlib.nullcontext() as kho:
        def giac_batch(nhiem_vu: Sequence[tuple[KhoaHinhHoc, TyLe]]) -> None:
            for geo, r, sd in _giac_nhieu_geo(nhiem_vu, rap_theo_geo, cfg_vong_theo_geo, cfg, ham_giac, kho):
                da_giac_geo[geo][r] = sd
                in_ra(f"  [W{geo[0]:g} co={geo[1]:.2%}/{geo[2]:.2%}] giác {r}: "
                      f"{sd.dai / 1000:.3f} m, {sd.hieu_suat:.1%}")

        # 1. Khởi động: giác 1 sơ đồ mốc cho mỗi khóa hình học (ưu tiên tồn kho lớn trước)
        geo_uu_tien = sorted(ds_geo, key=lambda g: (-ton_kho_theo_geo[g], g))
        moc_theo_geo = {geo: _chon_so_do_moc(rap_theo_geo[geo], cfg_theo_geo[geo], liet_ke_het) for geo in geo_uu_tien}
        con_ngan_sach = max(0, cfg.so_lan_giac)
        lo_dau: list[tuple[KhoaHinhHoc, TyLe]] = []
        for geo in geo_uu_tien:
            if len(lo_dau) >= con_ngan_sach:
                break
            if moc_theo_geo[geo]:
                lo_dau.append((geo, moc_theo_geo[geo][0]))
        giac_batch(lo_dau)

        # Nếu sơ đồ mốc đầu tiên của một khóa bị quá dài, thử sơ đồ mốc ngắn hơn
        lo_du_phong: list[tuple[KhoaHinhHoc, TyLe]] = []
        for geo in geo_uu_tien:
            if tong_da_giac() + len(lo_du_phong) >= cfg.so_lan_giac:
                break
            if not any(math.isfinite(sd.dai) for sd in da_giac_geo[geo].values()):
                for r in moc_theo_geo[geo][1:]:
                    if r not in da_giac_geo[geo]:
                        lo_du_phong.append((geo, r))
                        break
        if lo_du_phong:
            giac_batch(lo_du_phong)

        # 2. Vòng lặp cột đa khổ ↔ giác thật ↔ kiểm phân bổ cuộn
        while any(math.isfinite(sd.dai) for d in da_giac_geo.values() for sd in d.values()):
            hs_chung = max(
                (sd.hieu_suat for d in da_giac_geo.values() for sd in d.values() if math.isfinite(sd.dai)),
                default=0.75,
            )
            dai_geo = {geo: uoc_chieu_dai_geo(geo, hs_chung) for geo in ds_geo}
            dai_theo_nhom = {nh["nhom_id"]: dai_geo[nh["geo_key"]] for nh in ds_nhom}
            tong_bien_cuon = sum(len(dai_theo_nhom[nh["nhom_id"]]) * len(nh["cuon"]) for nh in ds_nhom)
            if tong_bien_cuon <= 2500:
                cuon_rb: Mapping[str, Sequence[float]] | None = cuon_m_tat_ca
            elif nhom_siet_cuon:
                cuon_rb = {nid: cuon_m_tat_ca[nid] for nid in nhom_siet_cuon}
            else:
                cuon_rb = None

            ke_hoach = chon_ke_hoach_da_kho(
                dai_theo_nhom, ton_kho_theo_nhom, cfg, uu_tien, gia_theo_nhom, cuon_m_theo_nhom=cuon_rb,
            )
            if ke_hoach is None:
                break

            # Gom tất cả cặp (geo_key, ty_le) mới theo độ ưu tiên (khử trùng giữa các lô màu cùng geo_key)
            trong_so_moi: dict[tuple[KhoaHinhHoc, TyLe], tuple[int, int]] = {}
            for nh_id, kh_nh in ke_hoach.items():
                geo = nhom_theo_id[nh_id]["geo_key"]
                for r, (lop, ban) in kh_nh.items():
                    if r not in da_giac_geo[geo]:
                        b0, l0 = trong_so_moi.get((geo, r), (0, 0))
                        trong_so_moi[(geo, r)] = (b0 + ban, l0 + lop)

            if not trong_so_moi:
                # Mọi sơ đồ chọn đều đã giác thật -> kiểm tra xếp vừa từng cuộn thực tế
                thieu_cuon = [
                    nh_id for nh_id, kh_nh in ke_hoach.items()
                    if kh_nh and not phan_bo_cuon_vai(
                        kh_nh, da_giac_geo[nhom_theo_id[nh_id]["geo_key"]], nhom_theo_id[nh_id]["cuon"], cfg
                    )["du_ton_kho"]
                ]
                if not thieu_cuon:
                    kh_cuoi = ke_hoach
                    break
                moi_siet = set(thieu_cuon) - nhom_siet_cuon
                if not moi_siet or cuon_rb is cuon_m_tat_ca:
                    kh_cuoi = ke_hoach
                    break
                nhom_siet_cuon.update(moi_siet)
                continue

            con_lai = cfg.so_lan_giac - tong_da_giac()
            if con_lai <= 0:
                break
            uu_tien_moi = sorted(trong_so_moi, key=lambda k: (trong_so_moi[k], k), reverse=True)
            giac_batch(uu_tien_moi[:con_lai])
            if len(uu_tien_moi) > con_lai:
                break

        # 3. Pha kết thúc: chọn kế hoạch tốt nhất trên tập đã giác thật với ràng buộc đầy đủ từng cuộn
        if kh_cuoi is None:
            dai_that_geo = {
                geo: {r: sd.dai for r, sd in dg.items() if math.isfinite(sd.dai) and sd.dai <= cfg_theo_geo[geo].dai_toi_da}
                for geo, dg in da_giac_geo.items()
            }
            dai_that_nhom = {nh["nhom_id"]: dai_that_geo[nh["geo_key"]] for nh in ds_nhom}
            if any(dai_that_nhom.values()):
                kh_cuoi = chon_ke_hoach_da_kho(
                    dai_that_nhom, ton_kho_theo_nhom, cfg, uu_tien, gia_theo_nhom, cuon_m_theo_nhom=cuon_m_tat_ca,
                )

        # 4. Pha 2 (nếu bật giay_nhanh): giác kỹ các sơ đồ duy nhất được dùng trong kế hoạch cuối
        if kh_cuoi and cfg.giay_nhanh is not None:
            can_tinh_chinh = list(dict.fromkeys(
                (nhom_theo_id[nh_id]["geo_key"], r)
                for nh_id, kh_nh in kh_cuoi.items() for r in kh_nh
            ))
            kiem_ok = lambda geo, sd: not (sd.vi_tri and kiem_so_do(rap_theo_geo[geo], sd, cfg_theo_geo[geo]))  # noqa: E731
            for geo, r, sd in _giac_nhieu_geo(can_tinh_chinh, rap_theo_geo, cfg_theo_geo, cfg, ham_giac, kho, hop_le=kiem_ok):
                cu = da_giac_geo[geo][r]
                if sd.dai < cu.dai and kiem_ok(geo, sd):
                    da_giac_geo[geo][r] = sd
                in_ra(f"  [W{geo[0]:g}] tinh chỉnh {r}: {cu.dai / 1000:.3f} m -> {da_giac_geo[geo][r].dai / 1000:.3f} m")

        if kho:
            tk = kho.thong_ke()
            in_ra(f"  cache đa cuộn: dùng lại {tk['hit']} sơ đồ, giác mới {tk['miss']}")

    # 5. Phân bổ cuộn vải từng nhóm & tính tổng hợp
    ds_nhom_kq: list[dict[str, Any]] = []
    tong_ao_cat = 0
    for nh in ds_nhom:
        nh_id = nh["nhom_id"]
        geo = nh["geo_key"]
        kh_nh: KeHoach = dict(kh_cuoi.get(nh_id, {})) if kh_cuoi else {}
        dg_nh = dict(da_giac_geo[geo])
        pb = phan_bo_cuon_vai(kh_nh, dg_nh, nh["cuon"], cfg)
        so_ban = sum(ban for _, ban in kh_nh.values())
        cuon_map = {c.ma_cuon: c for c in nh["cuon"]}
        tien_vai = math.fsum(
            c["dai_m"] * (cfg.gia_vai if cuon_map[c["ma_cuon"]].gia_vai is None else cuon_map[c["ma_cuon"]].gia_vai)
            for ban in pb["phan_bo_ban"]
            for c in ban["cuon_su_dung"]
        )
        chi_phi_dong = float(tien_vai + so_ban * cfg.chi_phi_ban)
        tong_ao_cat += sum(sum(r) * lop for r, (lop, _) in kh_nh.items())
        ds_nhom_kq.append({
            "nhom_id": nh_id,
            "lo_mau": nh["lo_mau"],
            "kho_vai": nh["kho_vai"],
            "do_co_x": nh["do_co_x"],
            "do_co_y": nh["do_co_y"],
            "ton_kho_m": nh["ton_kho_m"],
            "vai_dung_m": float(pb["vai_dung_m"]),
            "dau_cay_du_m": float(pb["dau_cay_du_m"]),
            "so_ban": so_ban,
            "chi_phi_dong": chi_phi_dong,
            "ke_hoach": kh_nh,
            "da_giac": dg_nh,
            "phan_bo_cuon": pb,
        })

    ket_qua: dict[str, Any] = {
        "hop_le": False,
        "loi": [],
        "nhom": ds_nhom_kq,
        "tong_ao_dat": sum(cfg.don_hang.values()),
        "tong_ao_cat": tong_ao_cat,
        "tong_vai_m": math.fsum(x["vai_dung_m"] for x in ds_nhom_kq),
        "tong_dau_cay_du_m": math.fsum(x["dau_cay_du_m"] for x in ds_nhom_kq),
        "tong_so_ban": sum(x["so_ban"] for x in ds_nhom_kq),
        "tong_chi_phi_dong": math.fsum(x["chi_phi_dong"] for x in ds_nhom_kq),
    }
    loi = kiem_tra_da_cuon(rap, ket_qua, cuon_vai, cfg, nguong_gom_co=nguong_gom_co)
    if kh_cuoi is None and not loi:
        loi.append("Không tìm được kế hoạch đa cuộn thỏa ràng buộc")
    ket_qua["loi"] = loi
    ket_qua["hop_le"] = not loi
    return ket_qua
