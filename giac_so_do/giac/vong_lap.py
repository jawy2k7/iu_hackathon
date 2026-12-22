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
from typing import Callable, Iterator, Mapping, Sequence

from .cache import KhoCache, tao_khoa
from .cau_hinh import CauHinh
from .doc_rap import ChiTiet
from .giac import SoDo
from .ke_hoach import KeHoach, chon_ke_hoach, chon_ke_hoach_lon, ty_le_can_bang
from .kiem_tra import kiem_so_do
from .quy_tac import ap_dung_do_co, giac_co_quy_tac
from .ty_le import TyLe, dien_tich, liet_ke_ty_le
from .uoc_tinh import UocTinhHieuSuat

HamGiac = Callable[[Mapping[str, Sequence[ChiTiet]], TyLe, CauHinh], SoDo]

# Từ mức này trở lên thì sinh tỷ lệ dần thay vì liệt kê hết
NHIEU_SIZE = 6
NHIEU_TO_HOP = 2000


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

    def chon(hs: float) -> KeHoach | None:
        """Kế hoạch tốt nhất khi tỷ lệ chưa giác dùng chiều dài ước tính (`hs`: hiệu suất cho cách cũ)."""
        if nhieu_size:
            if cfg.dung_uoc_tinh_thong_minh:
                mo_hinh = uoc_tinh.mo_hinh(rap, da_giac, cfg)
                uoc = lambda r: float(mo_hinh([r])[0])  # noqa: E731
            else:
                uoc = lambda r: dien_tich(rap, r, cfg) / (cfg.kho_vai * hs)  # noqa: E731
            return chon_ke_hoach_lon(rap, {r: sd.dai for r, sd in da_giac.items()}, uoc, cfg, uu_tien)[0]
        if cfg.dung_uoc_tinh_thong_minh:
            dai = uoc_tinh.du_doan_chieu_dai(rap, ung_vien, da_giac, cfg)
        else:
            dai = {r: dien_tich(rap, r, cfg) / (cfg.kho_vai * hs) for r in liet_ke_ty_le(rap, hs, cfg)}
        # Sơ đồ đã giác đứng sau, giữ đúng bài toán đưa vào CP-SAT như trước khi có các tùy chọn Bước 10
        chua = {r: d for r, d in dai.items() if r not in da_giac and d <= cfg.dai_toi_da}
        that = {r: sd.dai for r, sd in da_giac.items() if sd.dai <= cfg.dai_toi_da}
        return chon_ke_hoach({**chua, **that}, cfg, uu_tien)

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
        raise ValueError("Một áo cũng không xếp vừa. Kiểm tra đơn vị và chiều dài tối đa")
    giac_that([dau])

    while True:
        hs = min(0.98, max(sd.hieu_suat for sd in da_giac.values()) + 0.01)
        if hs <= 0.01:
            raise ValueError("Sơ đồ đầu tiên không xếp vừa dai_toi_da; hãy giảm ao_toi_da")
        ke_hoach = chon(hs)
        if ke_hoach is None:
            return None, da_giac, False
        moi = [r for r in ke_hoach if r not in da_giac]
        if not moi:
            return ke_hoach, da_giac, True
        if len(da_giac) + len(moi) > cfg.so_lan_giac:
            # Hết lượt: lấy kế hoạch tốt nhất trong các sơ đồ đã giác thật
            that = {r: sd.dai for r, sd in da_giac.items() if sd.dai <= cfg.dai_toi_da}
            return (chon_ke_hoach(that, cfg, uu_tien) if that else None), da_giac, False
        giac_that(moi)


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
