"""Nối bộ lập kế hoạch cả đơn (`chung_ket/app`) vào trang Chạy của web. Không sửa file nào của web hay của bộ lập kế hoạch.

`noi()` gọi một lần lúc mở máy chủ, thay phần tính của lượt "lập kế hoạch cho cả đơn" từ file đề. Các lượt khác giữ nguyên cách
cũ: báo giá nhanh, chỉ xếp một sơ đồ, so 3 mục tiêu, rập DXF. Bộ này lỗi hay máy chưa dựng lõi thì cũng tự quay về cách cũ.
Đặt biến môi trường BO_KE_HOACH=cu để tắt.
"""
from __future__ import annotations

import dataclasses
import os
import sys
import threading
import traceback
from pathlib import Path
from typing import Any, Mapping, Sequence

from giac.doc_de import BO_TRAN, LOP_TRAN
from giac.giac import SoDo, ViTri
from giac.kiem_tra import kiem_so_do
from giac.ty_le import dien_tich
from web import app as web_app

from . import bao_gia

GOC = Path(__file__).resolve().parents[2]
CHE_DO = {"mot_chieu": "one_way", "cung_chieu_ao": "set_way", "hai_chieu": "free"}  # `che_do_canh_soi` của web -> chế độ của bộ lập kế hoạch
GIO = 0.8  # phần của (giây mỗi sơ đồ x số sơ đồ thử) mà bộ lập kế hoạch được dùng, để tổng thời gian chờ bằng cách cũ
GIAY_IT_NHAT = 8.0  # ít hơn thì bộ này chưa kịp thử sơ đồ dài, để cách cũ làm
SAI_SO = 0.005  # mm; bộ lập kế hoạch cho sơ đồ dài quá bàn cắt chừng này, web thì không
CHUA = 2e-4  # mm chừa thêm ở hai mép vải và giữa các chi tiết: tọa độ lõi trả về lệch vài phần trăm nghìn mm, bộ kiểm của web không cho lấn
_luong = threading.local()
_khoa = threading.Lock()
_dang_chay = 0


def _bo_lap() -> tuple[Any, Any, Any]:
    """Ba module của bộ lập kế hoạch. Đường dẫn để ở cuối để không che các gói `web`, `tests` của web."""
    if (d := str(GOC / "chung_ket")) not in sys.path:
        sys.path.append(d)
    from app import model, nest, plan
    if not nest.ENGINE.exists() or not nest.SO_DO.exists():
        raise FileNotFoundError("chưa dựng lõi, chạy: sh chung_ket/build.sh")
    return model, nest, plan


def san_sang() -> bool:
    """Máy này chạy được bộ lập kế hoạch không."""
    try:
        _bo_lap()
        return True
    except (ImportError, OSError) as e:
        print(f"Bộ lập kế hoạch cả đơn không dùng được ({e}), web tính theo cách cũ", flush=True)
        return False


def _ghim(goc: Mapping[str, Sequence[float]]) -> dict[str, int]:
    """Góc người dùng đặt riêng cho từng chi tiết; cho cả hai góc thì không phải ghim.

    >>> _ghim({"TUI": (180.0,), "THAN": (0.0, 180.0)})
    {'TUI': 180}
    """
    return {ten: int(ds[0]) for ten, ds in goc.items() if len(set(ds)) == 1}


def _so_do(rap: Mapping[str, Sequence[Any]], cfg: Any, r: tuple[int, ...], chi_tiet: Sequence[Any], marker: Any) -> SoDo:
    """Đổi một sơ đồ của bộ lập kế hoạch sang dạng của web. Hai bên cùng quy ước: xoay quanh (0, 0) rồi dời."""
    hai_dau = [(i.x + min(xs), i.x + max(xs)) for i in marker.items for xs in [[(-x if i.rot else x) for x, _ in chi_tiet[i.piece].hinh]]]
    dau, cuoi = min(a for a, _ in hai_dau), max(b for _, b in hai_dau)
    vi_tri = tuple(ViTri(chi_tiet[i.piece].ma, float(i.rot), i.x - dau, i.y) for i in marker.items)
    return SoDo(r, cuoi - dau, dien_tich(rap, r, cfg) / ((cuoi - dau) * cfg.kho_vai), vi_tri)


def _chia_luong(luong: int, dang_chay: int, nhan: int) -> int:
    """Số luồng cho một đơn khi có `dang_chay` đơn cùng tính trên máy `nhan` nhân.

    >>> _chia_luong(8, 1, 32), _chia_luong(8, 4, 16), _chia_luong(8, 9, 4)
    (8, 4, 2)
    """
    return max(2, min(luong, nhan // dang_chay))


def lap(rap: Mapping[str, Sequence[Any]], cfg: Any, gioi_han: Mapping[str, Mapping[str, Any]], giay: float) -> tuple[tuple[Any, dict, bool], Any]:
    """Lập kế hoạch cả đơn trong `giay` giây. Trả về ((kế hoạch, các sơ đồ đã giác, đã xong), cấu hình đã dùng) như `web_app._toi_uu_de`.

    Giới hạn người dùng nhập thì giữ đúng. Ô để trống: số bộ thì để bộ này tự chọn, số lớp lấy đủ để kế hoạch ít bàn trải nhất.
    """
    global _dang_chay
    model, nest, plan = _bo_lap()
    chi_tiet = [c for co in cfg.sizes for c in rap[co]]
    de = model.Problem(cfg.kho_vai, {co: cfg.don_hang[co] for co in cfg.sizes}, [model.Piece(c.ten, c.size, c.so_luong, c.hinh) for c in chi_tiet])
    tu = {k: o["de_xuat"] for k, o in gioi_han.items()}
    bo = min(BO_TRAN, de.total) if tu["ao_toi_da"] else cfg.ao_toi_da
    lop = LOP_TRAN if tu["lop_toi_da"] else cfg.lop_toi_da
    with _khoa:
        _dang_chay += 1
        luong = _chia_luong(cfg.luong, _dang_chay, os.cpu_count() or 2)
    chat = max(y for c in chi_tiet for _, y in c.hinh) > cfg.kho_vai - 2 * CHUA  # chi tiết rộng đúng bằng khổ vải thì không chừa mép được
    try:
        p = plan.Planner(de, nest.Settings(mode=CHE_DO[cfg.che_do_canh_soi], margin=0.0 if chat else CHUA, gap=cfg.bien_khe + CHUA, pins=_ghim(cfg.goc_chi_tiet)),
                         plan.Limits(lop, bo, cfg.dai_toi_da - SAI_SO), giay, workers=luong, seed=cfg.seed)
        chon, *khac = [{tuple(row.marker.ratio.get(co, 0) for co in cfg.sizes): row.plies for row in x.rows} for x in p.run()]
        co = p.usable_markers()
    finally:
        with _khoa:
            _dang_chay -= 1
    da_giac = {r: _so_do(rap, cfg, r, chi_tiet, m) for r, m in co.items() if sum(r) <= bo}
    while hong := [r for r in chon if kiem_so_do(rap, da_giac[r], cfg)]:  # sơ đồ không qua bộ kiểm của web thì bỏ, chọn lại
        for r in hong:
            del da_giac[r]
        chon = p.master.choose({r: s.dai for r, s in da_giac.items()}, seconds=3) if da_giac else None
        if not chon:
            raise RuntimeError("không ghép được kế hoạch từ các sơ đồ qua bộ kiểm")
    khac = [x for x in khac if x != chon and all(r in da_giac and not kiem_so_do(rap, da_giac[r], cfg) for r in x)]
    if tu["lop_toi_da"]:
        lop = min(LOP_TRAN, max(n for x in (chon, *khac) for n in x.values()))
    ke_hoach, *khac = [{r: (n, -(-n // lop)) for r, n in x.items()} for x in (chon, *khac)]
    _luong.khac = ke_hoach, khac
    cfg = dataclasses.replace(cfg, lop_toi_da=lop, ao_toi_da=max(sum(r) for r in da_giac) if tu["ao_toi_da"] else bo,
                              ban_toi_da=max(cfg.ban_toi_da, sum(b for _, b in ke_hoach.values())))
    return (ke_hoach, da_giac, True), cfg


def chon_phuong_an(ds: Sequence[Any], dai: Mapping[tuple[int, ...], float], so: int) -> list[Any]:
    """Tối đa `so` phương án, bỏ bớt cái người xem không phân biệt được (cùng số sơ đồ, cùng số bàn, số mét chênh dưới 0,1%).

    Không đủ 3 thì vẫn giữ cái giống. Ít vải đứng đầu; trong mỗi phương án, sơ đồ ăn nhiều vải nhất đứng đầu.
    >>> dai = {(1,): 1000.0, (2,): 2000.0, (3,): 2900.0}
    >>> chon_phuong_an([{(3,): (4, 1)}, {(2,): (6, 1)}, {(1,): (12, 1)}, {(1,): (12, 2)}], dai, 3)
    [{(3,): (4, 1)}, {(2,): (6, 1)}, {(1,): (12, 2)}]
    """
    vai = lambda kh: sum(lop * dai[r] for r, (lop, _) in kh.items())  # noqa: E731
    ban = lambda kh: sum(b for _, b in kh.values())  # noqa: E731
    rieng, trung = [], []
    for kh in ds:
        if kh in rieng or kh in trung:
            continue
        giong = any(len(x) == len(kh) and ban(x) == ban(kh) and abs(vai(x) - vai(kh)) < 1e-3 * vai(kh) for x in rieng)
        (trung if giong else rieng).append(kh)
    rieng = rieng[:so] + trung[:max(0, 3 - len(rieng))]
    return [dict(sorted(kh.items(), key=lambda m: -m[1][0] * dai[m[0]])) for kh in sorted(rieng, key=lambda kh: (round(vai(kh) / 10), ban(kh)))]


def noi() -> bool:
    """Gắn bộ lập kế hoạch vào web; trả về True nếu gắn được. Web từ sáng 27/12 đã tự nối bộ này (`giac/loi_chung_ket.py`) thì không gắn thêm."""
    chay_cu, tinh_cu, ghep_cu = (getattr(web_app, x, None) for x in ("_xu_ly_chay_ke_hoach", "_toi_uu_de", "_cac_phuong_an"))
    if os.environ.get("BO_KE_HOACH") == "cu" or tinh_cu is None or ghep_cu is None or not san_sang():
        return False

    def chay(goi: Mapping[str, Any]) -> Any:
        _luong.ca_don = True  # so 3 mục tiêu cũng gọi `_toi_uu_de`, lượt đó giữ cách cũ
        try:
            return chay_cu(goi)
        finally:
            _luong.ca_don, _luong.khac = False, None

    def tinh(rap: Any, cfg: Any, uu_tien: str, gioi_han: Any, ty_le: Any = None) -> Any:
        giay = GIO * cfg.giay_moi_so_do * cfg.so_lan_giac
        if getattr(_luong, "ca_don", False) and not getattr(bao_gia._luong, "bao_gia", False) and not ty_le and giay >= GIAY_IT_NHAT and cfg.che_do_canh_soi in CHE_DO:
            try:
                return lap(rap, cfg, gioi_han, giay)
            except Exception:  # người dùng vẫn phải có kết quả
                traceback.print_exc()
        return tinh_cu(rap, cfg, uu_tien, gioi_han, ty_le)

    def ghep(rap: Any, cfg: Any, ke_hoach: Any, da_giac: Any) -> list[Any]:
        """Phương án của bộ lập kế hoạch (ít bàn nhất, ít sơ đồ nhất) trước, còn chỗ thì thêm phương án web tự ghép."""
        ds = ghep_cu(rap, cfg, ke_hoach, da_giac)
        chinh, khac = getattr(_luong, "khac", None) or (None, [])
        return chon_phuong_an([ke_hoach, *khac, *ds], {r: s.dai for r, s in da_giac.items()}, web_app.SO_PHUONG_AN) if chinh is ke_hoach else ds

    web_app._xu_ly_chay_ke_hoach, web_app._toi_uu_de, web_app._cac_phuong_an = chay, tinh, ghep
    return True
