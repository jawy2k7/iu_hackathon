"""Bước 12 (ERP): đọc đơn hàng JSON từ ERP và xuất báo giá / định mức chuẩn kèm kiểm định hình học.

Gồm thêm báo giá nhanh dưới 60 giây (`chay_pre_costing`) và đối chứng với sơ đồ xưởng (`doi_chung_shadow_mode`).
Không thêm thư viện ngoài; kiểm định khe và hình học gọi trực tiếp `src/verifier.py`.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import sys
import tempfile
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import ezdxf
from ezdxf import disassemble, path as dxf_path

from . import quy_tac as quy_tac_mod
from .cau_hinh import CHE_DO_CANH_SOI, GOC_REPO, CauHinh
from .doc_rap import ChiTiet
from .giac import SoDo, bai_toan, dinh_dat, hinh_theo_ma
from .hinh_hoc import DaGiac, _nam_trong, dien_tich, hop_bao, lam_sach
from .ke_hoach import UU_TIEN, KeHoach
from .kiem_tra import kiem_quy_tac_bo_sung, kiem_tra
from .quy_tac import NGHIENG_TRAN, ap_dung_do_co, giac_co_quy_tac, goc_cho_phep, goc_duoc_phep, ten_tu_ma
from .ty_le import TyLe
from .vong_lap import toi_uu

if str(GOC_REPO) not in sys.path:
    sys.path.insert(0, str(GOC_REPO))
from src.verifier import Shape, shape_distance, verify  # noqa: E402

SO_SIZE_TOI_DA = 12

# Trường quy tắc của nhánh C2: chỉ gắn vào CauHinh khi dataclass đã có (sau merge)
TRUONG_QUY_TAC_MOI = ("goc_chi_tiet", "chu_ky_soc_x", "chu_ky_soc_y", "dung_sai_soc", "nhom_canh_soc", "vung_loi_vai")

NGAN_SACH_TRAN_S = 55.0            # báo giá nhanh phải trả lời dưới 60 giây, chừa 5 giây để kiểm định và ghi
SO_KHO_TOI_DA = 6                  # số khổ vải so sánh tối đa trong một lần báo giá
DO_NHAY_DIEM_PCT = (-1.0, 1.0, 2.0)  # các mức đổi hiệu suất trong bảng độ nhạy
LOP_DUONG_CAT = ("CAT", "CUT", "1")  # layer đường cắt thường gặp trong DXF sơ đồ đã giác
LOP_KHONG_CAT = frozenset({"KHO_VAI", "CHU", "4", "7", "8", "11", "13", "14"})
MM_MOI_DON_VI = {1: 25.4, 4: 1.0, 5: 10.0, 6: 1000.0}  # mã $INSUNITS -> mm


def _la_so_nguyen(v: Any) -> bool:
    """True nếu `v` là int thật (loại bỏ bool)."""
    return isinstance(v, int) and not isinstance(v, bool)


def _la_so_thuc(v: Any) -> bool:
    """True nếu `v` là số thực hữu hạn (loại bỏ bool, NaN, inf)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))


def _ep_int(ten: str, v: Any, min_val: int | None = None, max_val: int | None = None) -> int:
    if not _la_so_nguyen(v):
        raise ValueError(f"Trường '{ten}' phải là số nguyên, nhận {v!r}")
    if min_val is not None and v < min_val:
        raise ValueError(f"Trường '{ten}' = {v}, phải >= {min_val}")
    if max_val is not None and v > max_val:
        raise ValueError(f"Trường '{ten}' = {v}, phải <= {max_val}")
    return int(v)


def _ep_float(ten: str, v: Any, min_val: float | None = None, max_val: float | None = None,
              min_nghiem_ngat: bool = False, max_nghiem_ngat: bool = False) -> float:
    if not _la_so_thuc(v):
        raise ValueError(f"Trường '{ten}' phải là số thực hữu hạn, nhận {v!r}")
    x = float(v)
    if min_val is not None and (x <= min_val if min_nghiem_ngat else x < min_val):
        dau = ">" if min_nghiem_ngat else ">="
        raise ValueError(f"Trường '{ten}' = {x}, phải {dau} {min_val}")
    if max_val is not None and (x >= max_val if max_nghiem_ngat else x > max_val):
        dau = "<" if max_nghiem_ngat else "<="
        raise ValueError(f"Trường '{ten}' = {x}, phải {dau} {max_val}")
    return x


def _ep_bool(ten: str, v: Any) -> bool:
    if not isinstance(v, bool):
        raise ValueError(f"Trường '{ten}' phải là boolean (true/false), nhận {v!r}")
    return v


def _gop_cau_hinh(du_lieu: Any) -> dict[str, Any]:
    """Gộp khóa lồng `cau_hinh` (nếu có) với các trường mức trên cùng; mức trên cùng được ưu tiên."""
    if not isinstance(du_lieu, Mapping):
        raise ValueError("Dữ liệu ERP phải là đối tượng JSON (dict)")
    long = du_lieu.get("cau_hinh")
    if long is not None and not isinstance(long, Mapping):
        raise ValueError("Trường 'cau_hinh' phải là đối tượng JSON")
    return {**(long or {}), **{k: v for k, v in du_lieu.items() if k != "cau_hinh"}}


def _ten_chi_tiet(truong: str, v: Any) -> str:
    if not isinstance(v, str) or not v.strip():
        raise ValueError(f"Tên chi tiết trong '{truong}' phải là chuỗi khác rỗng, nhận {v!r}")
    return v.strip()


def _day(truong: str, v: Any) -> Sequence[Any]:
    if not isinstance(v, (list, tuple)):
        raise ValueError(f"Trường '{truong}' phải là danh sách, nhận {v!r}")
    return v


def doc_quy_tac_mo_rong(du_lieu: Mapping[str, Any]) -> dict[str, Any]:
    """Đọc và kiểm định các quy tắc vải mới (góc riêng, sọc/caro, vùng lỗi vải); trường nào không gửi thì bỏ qua.

    >>> doc_quy_tac_mo_rong({"goc_chi_tiet": {"TAY": [0, 180]}, "vung_loi_vai": [[10, 20, 30, 40]]})
    {'goc_chi_tiet': {'TAY': (0.0, 180.0)}, 'vung_loi_vai': ((10.0, 20.0, 30.0, 40.0),)}
    """
    gop = {k: v for k, v in _gop_cau_hinh(du_lieu).items() if k in TRUONG_QUY_TAC_MOI and v is not None}
    ra: dict[str, Any] = {}
    if "goc_chi_tiet" in gop:
        if not isinstance(gop["goc_chi_tiet"], Mapping):
            raise ValueError("Trường 'goc_chi_tiet' phải là bảng {ten_chi_tiet: [góc, ...]}")
        bang: dict[str, tuple[float, ...]] = {}
        for ten, ds in gop["goc_chi_tiet"].items():
            ten = _ten_chi_tiet("goc_chi_tiet", ten)
            ds = [ds] if _la_so_thuc(ds) else _day(f"goc_chi_tiet[{ten}]", ds)
            if not ds:
                raise ValueError(f"Trường 'goc_chi_tiet[{ten}]' phải có ít nhất một góc")
            bang[ten] = tuple(_ep_float(f"goc_chi_tiet[{ten}]", g) % 360.0 for g in ds)
        ra["goc_chi_tiet"] = bang
    for ten in ("chu_ky_soc_x", "chu_ky_soc_y", "dung_sai_soc"):
        if ten in gop:
            ra[ten] = _ep_float(ten, gop[ten], min_val=0.0)
    if "nhom_canh_soc" in gop:
        nhom = tuple(tuple(_ten_chi_tiet("nhom_canh_soc", t) for t in _day("nhom_canh_soc", n))
                     for n in _day("nhom_canh_soc", gop["nhom_canh_soc"]))
        if any(len(n) < 2 for n in nhom):
            raise ValueError("Mỗi nhóm trong 'nhom_canh_soc' phải có ít nhất 2 chi tiết")
        ra["nhom_canh_soc"] = nhom
    if "vung_loi_vai" in gop:
        vung = []
        for i, o in enumerate(_day("vung_loi_vai", gop["vung_loi_vai"]), 1):
            if len(_day(f"vung_loi_vai[{i}]", o)) != 4:
                raise ValueError(f"Vùng lỗi vải {i} phải có 4 số [x0, y0, x1, y1]")
            x0, y0, x1, y1 = (_ep_float(f"vung_loi_vai[{i}]", v) for v in o)
            if x1 <= x0 or y1 <= y0:
                raise ValueError(f"Vùng lỗi vải {i} cần x1 > x0 và y1 > y0, nhận {list(o)}")
            vung.append((x0, y0, x1, y1))
        ra["vung_loi_vai"] = tuple(vung)
    return ra


def tach_quy_tac_theo_cau_hinh(mo_rong: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """(trường CauHinh hiện có nên gắn được, trường chưa hỗ trợ nên chỉ giữ trong metadata)."""
    co = {f.name for f in dataclasses.fields(CauHinh)}
    return {k: v for k, v in mo_rong.items() if k in co}, {k: v for k, v in mo_rong.items() if k not in co}


def _dang_bat(ten: str, v: Any) -> bool:
    """Quy tắc có ràng buộc thật không (chu kỳ 0, danh sách rỗng, dung sai đứng riêng thì không)."""
    return ten != "dung_sai_soc" and bool(v)


def canh_bao_quy_tac_chua_ap_dung(du_lieu: Mapping[str, Any]) -> list[str]:
    """Tên các quy tắc đơn hàng yêu cầu nhưng lõi hiện tại CHƯA ràng buộc khi giác (chờ merge nhánh C2)."""
    _, cho = tach_quy_tac_theo_cau_hinh(doc_quy_tac_mo_rong(du_lieu))
    return [k for k, v in cho.items() if _dang_bat(k, v)]


def doc_don_erp(du_lieu: Mapping[str, Any], so_size_toi_da: int = SO_SIZE_TOI_DA) -> tuple[CauHinh, str]:
    """Đọc và kiểm định chặt JSON đơn hàng từ hệ thống ERP -> `(CauHinh, uu_tien)`.

    Hỗ trợ 1–12 size trong `don_hang`, toàn bộ tham số bàn cắt/chi phí, 7 quy tắc vải Bước 9
    và 4 tùy chọn tăng tốc Bước 10. Cho phép bọc thêm trong khóa `cau_hinh` hoặc truyền phẳng.
    Các quy tắc mới (`TRUONG_QUY_TAC_MOI`) luôn được kiểm định, và gắn vào CauHinh nếu trường đã tồn tại;
    phần chưa gắn được xem ở `canh_bao_quy_tac_chua_ap_dung`.
    """
    gop = _gop_cau_hinh(du_lieu)

    mac_dinh = CauHinh()
    cap_nhat: dict[str, Any] = {}

    # 1. Đơn hàng (1..12 size)
    if "don_hang" in gop and gop["don_hang"] is not None:
        raw_don = gop["don_hang"]
        if not isinstance(raw_don, Mapping) or not raw_don:
            raise ValueError("Trường 'don_hang' phải là bảng {size: so_luong} không rỗng")
        if len(raw_don) > so_size_toi_da:
            raise ValueError(f"Đơn hàng có {len(raw_don)} size, vượt quá giới hạn {so_size_toi_da} size")
        don_sach: dict[str, int] = {}
        for k, v in raw_don.items():
            if not isinstance(k, str) or not k.strip():
                raise ValueError(f"Tên size không hợp lệ: {k!r}")
            ten_size = k.strip()
            if "|" in ten_size:
                raise ValueError(f"Tên size '{ten_size}' không được chứa ký tự '|'")
            if ten_size in don_sach:
                raise ValueError(f"Tên size bị trùng sau khi chuẩn hóa: '{ten_size}'")
            don_sach[ten_size] = _ep_int(f"don_hang[{ten_size}]", v, min_val=1)
        cap_nhat["don_hang"] = don_sach

    # 2. Thông số bàn cắt, chi phí và solver cơ bản
    if "kho_vai" in gop and gop["kho_vai"] is not None:
        cap_nhat["kho_vai"] = _ep_float("kho_vai", gop["kho_vai"], min_val=0.0, min_nghiem_ngat=True)
    if "dai_toi_da" in gop and gop["dai_toi_da"] is not None:
        cap_nhat["dai_toi_da"] = _ep_float("dai_toi_da", gop["dai_toi_da"], min_val=0.0, min_nghiem_ngat=True)
    if "lop_toi_da" in gop and gop["lop_toi_da"] is not None:
        cap_nhat["lop_toi_da"] = _ep_int("lop_toi_da", gop["lop_toi_da"], min_val=1)
    if "buoc_lop" in gop and gop["buoc_lop"] is not None:
        cap_nhat["buoc_lop"] = _ep_int("buoc_lop", gop["buoc_lop"], min_val=1)
    if "ban_toi_da" in gop and gop["ban_toi_da"] is not None:
        cap_nhat["ban_toi_da"] = _ep_int("ban_toi_da", gop["ban_toi_da"], min_val=1)
    if "ao_toi_da" in gop and gop["ao_toi_da"] is not None:
        cap_nhat["ao_toi_da"] = _ep_int("ao_toi_da", gop["ao_toi_da"], min_val=1, max_val=50)
    if "cat_du" in gop and gop["cat_du"] is not None:
        cap_nhat["cat_du"] = _ep_float("cat_du", gop["cat_du"], min_val=0.0, max_val=1.0)
    if "dau_ban" in gop and gop["dau_ban"] is not None:
        cap_nhat["dau_ban"] = _ep_float("dau_ban", gop["dau_ban"], min_val=0.0)
    if "bien_khe" in gop and gop["bien_khe"] is not None:
        cap_nhat["bien_khe"] = _ep_float("bien_khe", gop["bien_khe"], min_val=1.0001, max_val=100.0)
    if "gia_vai" in gop and gop["gia_vai"] is not None:
        cap_nhat["gia_vai"] = _ep_int("gia_vai", gop["gia_vai"], min_val=0)
    if "chi_phi_ban" in gop and gop["chi_phi_ban"] is not None:
        cap_nhat["chi_phi_ban"] = _ep_int("chi_phi_ban", gop["chi_phi_ban"], min_val=0)
    if "giay_moi_so_do" in gop and gop["giay_moi_so_do"] is not None:
        cap_nhat["giay_moi_so_do"] = _ep_float("giay_moi_so_do", gop["giay_moi_so_do"],
                                               min_val=0.0, min_nghiem_ngat=True, max_val=120.0)
    if "so_lan_giac" in gop and gop["so_lan_giac"] is not None:
        cap_nhat["so_lan_giac"] = _ep_int("so_lan_giac", gop["so_lan_giac"], min_val=1, max_val=500)
    if "giay_chon" in gop and gop["giay_chon"] is not None:
        cap_nhat["giay_chon"] = _ep_float("giay_chon", gop["giay_chon"], min_val=0.0, min_nghiem_ngat=True, max_val=120.0)
    if "luong" in gop and gop["luong"] is not None:
        cap_nhat["luong"] = _ep_int("luong", gop["luong"], min_val=1, max_val=64)
    if "seed" in gop and gop["seed"] is not None:
        cap_nhat["seed"] = _ep_int("seed", gop["seed"])
    if "dung_sai_cong" in gop and gop["dung_sai_cong"] is not None:
        cap_nhat["dung_sai_cong"] = _ep_float("dung_sai_cong", gop["dung_sai_cong"],
                                              min_val=0.0, min_nghiem_ngat=True, max_val=10.0)

    # 3. Quy tắc vải Bước 9
    if "che_do_canh_soi" in gop and gop["che_do_canh_soi"] is not None:
        cd = gop["che_do_canh_soi"]
        if not isinstance(cd, str) or cd not in CHE_DO_CANH_SOI:
            raise ValueError(f"Trường 'che_do_canh_soi' phải thuộc {CHE_DO_CANH_SOI}, nhận {cd!r}")
        cap_nhat["che_do_canh_soi"] = cd
    if "nghieng_toi_da" in gop and gop["nghieng_toi_da"] is not None:
        cap_nhat["nghieng_toi_da"] = _ep_float("nghieng_toi_da", gop["nghieng_toi_da"],
                                               min_val=0.0, max_val=NGHIENG_TRAN)
    if "do_co_x" in gop and gop["do_co_x"] is not None:
        cap_nhat["do_co_x"] = _ep_float("do_co_x", gop["do_co_x"], min_val=0.0, max_val=0.5, max_nghiem_ngat=True)
    if "do_co_y" in gop and gop["do_co_y"] is not None:
        cap_nhat["do_co_y"] = _ep_float("do_co_y", gop["do_co_y"], min_val=0.0, max_val=0.5, max_nghiem_ngat=True)
    if "khe_rieng" in gop and gop["khe_rieng"] is not None:
        raw_kr = gop["khe_rieng"]
        if not isinstance(raw_kr, Mapping):
            raise ValueError("Trường 'khe_rieng' phải là bảng {ten_chi_tiet: mm}")
        kr: dict[str, float] = {}
        for k, v in raw_kr.items():
            if not isinstance(k, str) or not k.strip():
                raise ValueError(f"Tên chi tiết trong 'khe_rieng' không hợp lệ: {k!r}")
            kr[k.strip()] = _ep_float(f"khe_rieng[{k}]", v, min_val=0.0)
        cap_nhat["khe_rieng"] = kr
    if "nhom_ep_keo" in gop and gop["nhom_ep_keo"] is not None:
        raw_ek = gop["nhom_ep_keo"]
        if isinstance(raw_ek, str):
            ds_ek = tuple(x.strip() for x in raw_ek.split(",") if x.strip())
        elif isinstance(raw_ek, (list, tuple)):
            ds_ek_list: list[str] = []
            for item in raw_ek:
                if not isinstance(item, str) or not item.strip():
                    raise ValueError(f"Phần tử trong 'nhom_ep_keo' phải là chuỗi khác rỗng, nhận {item!r}")
                ds_ek_list.append(item.strip())
            ds_ek = tuple(ds_ek_list)
        else:
            raise ValueError("Trường 'nhom_ep_keo' phải là danh sách chuỗi")
        cap_nhat["nhom_ep_keo"] = ds_ek
    if "chong_lech_mau" in gop and gop["chong_lech_mau"] is not None:
        cap_nhat["chong_lech_mau"] = _ep_bool("chong_lech_mau", gop["chong_lech_mau"])
    if "ao_moi_doan" in gop and gop["ao_moi_doan"] is not None:
        cap_nhat["ao_moi_doan"] = _ep_int("ao_moi_doan", gop["ao_moi_doan"], min_val=1)

    # 4. Tùy chọn tăng tốc Bước 10
    if "thu_muc_cache" in gop:
        val_cache = gop["thu_muc_cache"]
        if val_cache is None or (isinstance(val_cache, str) and not val_cache.strip()):
            cap_nhat["thu_muc_cache"] = None
        elif isinstance(val_cache, str):
            cap_nhat["thu_muc_cache"] = val_cache.strip()
        else:
            raise ValueError("Trường 'thu_muc_cache' phải là chuỗi đường dẫn hoặc null")
    if "song_song_so_do" in gop and gop["song_song_so_do"] is not None:
        cap_nhat["song_song_so_do"] = _ep_int("song_song_so_do", gop["song_song_so_do"], min_val=1, max_val=32)
    if "giay_nhanh" in gop:
        val_gn = gop["giay_nhanh"]
        if val_gn is None or val_gn == "":
            cap_nhat["giay_nhanh"] = None
        else:
            cap_nhat["giay_nhanh"] = _ep_float("giay_nhanh", val_gn, min_val=0.0, min_nghiem_ngat=True, max_val=120.0)
    if "dung_uoc_tinh_thong_minh" in gop and gop["dung_uoc_tinh_thong_minh"] is not None:
        cap_nhat["dung_uoc_tinh_thong_minh"] = _ep_bool("dung_uoc_tinh_thong_minh", gop["dung_uoc_tinh_thong_minh"])
    if "dung_column_generation" in gop and gop["dung_column_generation"] is not None:
        cap_nhat["dung_column_generation"] = _ep_bool("dung_column_generation", gop["dung_column_generation"])

    # 5. Mục tiêu ưu tiên
    uu_tien = gop.get("uu_tien", "re_nhat")
    if uu_tien is None:
        uu_tien = "re_nhat"
    if not isinstance(uu_tien, str) or uu_tien not in UU_TIEN:
        raise ValueError(f"Trường 'uu_tien' phải thuộc {UU_TIEN}, nhận {uu_tien!r}")

    # 6. Quy tắc vải mới: chỉ gắn trường mà CauHinh đang có
    cap_nhat.update(tach_quy_tac_theo_cau_hinh(doc_quy_tac_mo_rong(gop))[0])

    cfg = dataclasses.replace(mac_dinh, **cap_nhat)

    # Kiểm tra ràng buộc chéo giữa các trường
    if cfg.lop_toi_da < cfg.buoc_lop:
        raise ValueError(f"lop_toi_da ({cfg.lop_toi_da}) phải >= buoc_lop ({cfg.buoc_lop})")
    goc_cho_phep(cfg)  # xác nhận nhất quán chế độ canh sợi & độ nghiêng

    return cfg, uu_tien


def _chuan_hoa_tap_goc(ds: Sequence[float]) -> tuple[float, ...]:
    """Chuẩn hóa danh sách góc về [0, 360), khử trùng với dung sai 1e-6 và sắp tăng."""
    kq: list[float] = []
    for g in sorted(float(x) % 360.0 for x in ds):
        if not kq or abs(g - kq[-1]) > 1e-6:
            kq.append(g)
    if len(kq) >= 2 and abs((kq[0] + 360.0) - kq[-1]) <= 1e-6:
        kq.pop()
    return tuple(kq)


def goc_theo_chi_tiet(
    ten_ct: str,
    cfg: CauHinh,
    goc_chi_tiet_ngoai: Mapping[str, Sequence[float]] | None = None,
) -> tuple[float, ...]:
    """Góc xoay (độ) cho phép đối với chi tiết `ten_ct`.

    Ưu tiên gọi `quy_tac.goc_cho_phep_chi_tiet(ten_ct, cfg)` nếu nhánh C2 đã merge.
    Khi chạy tiền-merge, cho phép kiểm thêm bảng `goc_chi_tiet_ngoai` hoặc `cfg.goc_chi_tiet`,
    cuối cùng fallback về `goc_cho_phep(cfg)`.
    """
    if goc_chi_tiet_ngoai and ten_ct in goc_chi_tiet_ngoai:
        ds = goc_chi_tiet_ngoai[ten_ct]
        if ds:
            return _chuan_hoa_tap_goc(ds)
    ham_c2 = getattr(quy_tac_mod, "goc_cho_phep_chi_tiet", None)
    if callable(ham_c2):
        return tuple(float(g) for g in ham_c2(ten_ct, cfg))
    bang_cfg = getattr(cfg, "goc_chi_tiet", None)
    if isinstance(bang_cfg, Mapping) and ten_ct in bang_cfg and bang_cfg[ten_ct]:
        return _chuan_hoa_tap_goc(bang_cfg[ten_ct])
    return goc_cho_phep(cfg)


def _do_khe_nho_nhat_chinh_xac(ds_dinh: Sequence[Sequence[tuple[float, float]]]) -> float | None:
    """Tính khoảng cách Euclid nhỏ nhất thực tế giữa mọi cặp đa giác (dùng `Shape` của `src/verifier.py`)."""
    if len(ds_dinh) < 2:
        return None
    shapes = [Shape(i, pts=[(float(x), float(y)) for x, y in pts]) for i, pts in enumerate(ds_dinh)]
    shapes.sort(key=lambda s: s.minx)
    best = math.inf
    for i, a in enumerate(shapes):
        for b in shapes[i + 1:]:
            if b.minx - a.maxx >= best:
                break
            if b.miny - a.maxy >= best or a.miny - b.maxy >= best:
                continue
            d = shape_distance(a, b, best)
            if d < best:
                best = d
                if best == 0.0:
                    return 0.0
    return float(best) if math.isfinite(best) else None


def _bo_nghieng_theo_ao(sd: SoDo, cfg: CauHinh) -> SoDo:
    """Với `cung_chieu_ao` có nghiêng: đưa góc 0° ± t, 180° ± t về đúng 0° hoặc 180° để đếm chiều từng áo.

    Chỉ dùng cho phép đếm chiều áo; góc thật và hình thật đã được kiểm riêng trước đó.
    """
    if cfg.che_do_canh_soi != "cung_chieu_ao" or not cfg.nghieng_toi_da > 0:
        return sd
    return dataclasses.replace(sd, vi_tri=tuple(
        vt if ten_tu_ma(vt.ma) in cfg.goc_chi_tiet
        else dataclasses.replace(vt, goc=180.0 if 90.0 <= vt.goc % 360.0 < 270.0 else 0.0) for vt in sd.vi_tri))


def kiem_so_do_chi_tiet(rap: Mapping[str, Sequence[ChiTiet]], sd: SoDo, cfg: CauHinh) -> dict[str, Any]:
    """Kiểm định hình học + góc canh sợi + biên chiều dài cho 1 sơ đồ bằng `src/verifier.py`.

    Trả về dict gồm `hop_le`, `loi`, `min_gap_mm`, `bad_placements`.
    """
    if not sd.vi_tri or not math.isfinite(sd.dai) or sd.dai <= 0.0:
        return {
            "hop_le": False,
            "loi": [f"{sd.ty_le}: sơ đồ rỗng hoặc không vừa {cfg.dai_toi_da} mm"],
            "min_gap_mm": None,
            "bad_placements": [],
        }

    loi: list[str] = []
    bad_idx: set[int] = set()

    if sd.dai > cfg.dai_toi_da + 1e-6:
        loi.append(f"{sd.ty_le}: dài {sd.dai:.2f} mm vượt chiều dài tối đa {cfg.dai_toi_da:.1f} mm")

    for idx, vt in enumerate(sd.vi_tri):
        ten = ten_tu_ma(vt.ma)
        if not goc_duoc_phep(vt.goc, ten, cfg):
            cho_phep = goc_theo_chi_tiet(ten, cfg)
            loi.append(f"{sd.ty_le}: {vt.ma} xoay {vt.goc:g}° (canh sợi {cfg.che_do_canh_soi} chỉ cho {cho_phep})")
            bad_idx.add(idx)

    hinh = hinh_theo_ma(rap)
    thieu_ma = sorted({vt.ma for vt in sd.vi_tri if vt.ma not in hinh})
    if thieu_ma:
        return {
            "hop_le": False,
            "loi": [f"{sd.ty_le}: mã chi tiết không có trong rập: {thieu_ma}"],
            "min_gap_mm": None,
            "bad_placements": [i for i, vt in enumerate(sd.vi_tri) if vt.ma not in hinh],
        }
    de = bai_toan(rap, sd.ty_le, cfg)
    de["L"] = float(sd.dai)
    ds_dinh = [dinh_dat(hinh[vt.ma], vt) for vt in sd.vi_tri]
    ra = {
        "placements": [
            {"set_id": 0, "piece_id": vt.ma, "vertices": [[float(x), float(y)] for x, y in pts]}
            for vt, pts in zip(sd.vi_tri, ds_dinh)
        ]
    }
    bc = verify(de, ra, gap=cfg.bien_khe)
    loi.extend(f"{sd.ty_le}: {e['message']}" for e in bc["errors"])
    bad_idx.update(bc["bad_placements"])

    loi_bo_sung, bad_bo_sung = kiem_quy_tac_bo_sung(rap, _bo_nghieng_theo_ao(sd, cfg), cfg, ds_dinh)
    loi.extend(loi_bo_sung)
    bad_idx.update(bad_bo_sung)

    min_gap = bc["min_gap"]
    if min_gap is None and len(ds_dinh) >= 2:
        min_gap = _do_khe_nho_nhat_chinh_xac(ds_dinh)
    elif min_gap is not None:
        min_gap = float(min_gap)

    return {
        "hop_le": len(loi) == 0,
        "loi": loi,
        "min_gap_mm": min_gap,
        "bad_placements": sorted(bad_idx),
    }


def _hash_cau_hinh(cfg: CauHinh, uu_tien: str) -> str:
    du_lieu = {"cau_hinh": dataclasses.asdict(cfg), "uu_tien": uu_tien}
    chuoi = json.dumps(du_lieu, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(chuoi.encode("utf-8")).hexdigest()


def _hash_rap(rap: Mapping[str, Sequence[ChiTiet]], sizes: Sequence[str]) -> str:
    tom_tat = []
    for s in sizes:
        ds = rap.get(s, ())
        tom_tat.append({
            "size": s,
            "chi_tiet": [
                {
                    "ten": ct.ten,
                    "so_luong": ct.so_luong,
                    "hinh": [[round(float(x), 6), round(float(y), 6)] for x, y in ct.hinh],
                }
                for ct in sorted(ds, key=lambda c: c.ten)
            ],
        })
    chuoi = json.dumps(tom_tat, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(chuoi.encode("utf-8")).hexdigest()


def xuat_bao_gia_erp(
    rap: Mapping[str, Sequence[ChiTiet]],
    ke_hoach: KeHoach,
    da_giac: Mapping[TyLe, SoDo],
    cfg: CauHinh,
    uu_tien: str = "re_nhat",
    meta: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Xuất JSON định mức & báo giá chuẩn cho hệ thống ERP / mua hàng.

    `rap` phải là bộ rập cùng hệ tọa độ với `da_giac` (tức đã qua `ap_dung_do_co` nếu cấu hình có độ co).
    Mọi sơ đồ được chọn trong `ke_hoach` đều được kiểm định thực tế qua `src/verifier.py`.
    """
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải thuộc {UU_TIEN}, nhận {uu_tien!r}")

    tong_ao_dat = sum(cfg.don_hang.values())
    tong_ao_cat = sum(sum(r) * lop for r, (lop, _) in ke_hoach.items())
    ty_le_cat_du_pct = round((tong_ao_cat - tong_ao_dat) / tong_ao_dat * 100.0, 4) if tong_ao_dat > 0 else 0.0

    # Chi tiết đặt / cắt theo từng size
    chi_tiet_size: dict[str, dict[str, int]] = {}
    for k, s in enumerate(cfg.sizes):
        dat = cfg.don_hang[s]
        cat = sum(r[k] * lop for r, (lop, _) in ke_hoach.items())
        chi_tiet_size[s] = {"dat": dat, "cat": cat, "du": cat - dat}

    # Kiểm tra toàn kế hoạch (số lượng, bàn, lớp, hình học từng sơ đồ)
    loi = kiem_tra(rap, ke_hoach, da_giac, cfg) if ke_hoach else ["Kế hoạch rỗng"]

    tong_vai_m = 0.0
    so_ban = 0
    tong_dai_lop = 0.0
    tong_dai_lop_hs = 0.0
    ds_so_do: list[dict[str, Any]] = []
    min_gaps: list[float] = []

    for r, (lop, ban) in ke_hoach.items():
        sd = da_giac.get(r)
        so_ban += int(ban)
        if sd is None or not math.isfinite(sd.dai):
            ds_so_do.append({
                "ty_le": dict(zip(cfg.sizes, r)),
                "ty_le_tuple": list(r),
                "lop": int(lop),
                "ban": int(ban),
                "dai_mm": None,
                "hieu_suat_pct": 0.0,
                "min_gap_mm": None,
                "so_chi_tiet": 0,
                "hop_le": False,
                "loi": [f"{r}: chưa có sơ đồ hợp lệ"],
            })
            continue

        kq_kiem = kiem_so_do_chi_tiet(rap, sd, cfg)
        if kq_kiem["min_gap_mm"] is not None:
            min_gaps.append(kq_kiem["min_gap_mm"])

        tong_vai_m += lop * (sd.dai + cfg.dau_ban) / 1000.0
        tong_dai_lop += lop * sd.dai
        tong_dai_lop_hs += lop * sd.dai * sd.hieu_suat

        ds_so_do.append({
            "ty_le": dict(zip(cfg.sizes, r)),
            "ty_le_tuple": list(r),
            "lop": int(lop),
            "ban": int(ban),
            "dai_mm": round(float(sd.dai), 4),
            "hieu_suat_pct": round(float(sd.hieu_suat) * 100.0, 2),
            "min_gap_mm": round(kq_kiem["min_gap_mm"], 6) if kq_kiem["min_gap_mm"] is not None else None,
            "so_chi_tiet": len(sd.vi_tri),
            "hop_le": kq_kiem["hop_le"],
            "loi": kq_kiem["loi"],
        })

    chi_phi_vai_dong = round(tong_vai_m * cfg.gia_vai, 2)
    chi_phi_ban_dong = float(so_ban * cfg.chi_phi_ban)
    tong_chi_phi_dong = round(chi_phi_vai_dong + chi_phi_ban_dong, 2)
    mau_ao = tong_ao_cat if tong_ao_cat > 0 else tong_ao_dat
    dinh_muc_moi_ao_m = round(tong_vai_m / mau_ao, 6) if mau_ao > 0 else 0.0
    chi_phi_moi_ao_dong = round(tong_chi_phi_dong / mau_ao, 2) if mau_ao > 0 else 0.0
    hieu_suat_tb_pct = round((tong_dai_lop_hs / tong_dai_lop) * 100.0, 2) if tong_dai_lop > 0 else 0.0
    min_gap_tong = round(min(min_gaps), 6) if min_gaps else None

    h_cfg = _hash_cau_hinh(cfg, uu_tien)
    h_rap = _hash_rap(rap, cfg.sizes)
    h_tong = hashlib.sha256(f"{h_cfg}:{h_rap}".encode("utf-8")).hexdigest()

    luu_vet: dict[str, Any] = {
        "hash_cau_hinh": h_cfg,
        "hash_rap": h_rap,
        "hash_tong": h_tong,
        "thoi_diem_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    if meta:
        luu_vet["meta"] = dict(meta)

    return {
        "uu_tien": uu_tien,
        "tong_ao_dat": int(tong_ao_dat),
        "tong_ao_cat": int(tong_ao_cat),
        "ty_le_cat_du_pct": ty_le_cat_du_pct,
        "chi_tiet_size": chi_tiet_size,
        "tong_vai_m": round(tong_vai_m, 4),
        "dinh_muc_moi_ao_m": dinh_muc_moi_ao_m,
        "so_ban": int(so_ban),
        "chi_phi_vai_dong": chi_phi_vai_dong,
        "chi_phi_ban_dong": chi_phi_ban_dong,
        "tong_chi_phi_dong": tong_chi_phi_dong,
        "chi_phi_moi_ao_dong": chi_phi_moi_ao_dong,
        "hieu_suat_tb_pct": hieu_suat_tb_pct,
        "hop_le": len(loi) == 0 and bool(ke_hoach),
        "so_loi": len(loi),
        "loi": loi,
        "min_gap_mm": min_gap_tong,
        "so_do": ds_so_do,
        "luu_vet": luu_vet,
    }


def _tinh_do_nhay_hieu_suat(
    erp: Mapping[str, Any],
    cfg: CauHinh,
    muc_bien_thien: Sequence[float] = DO_NHAY_DIEM_PCT,
) -> list[dict[str, Any]]:
    """Bảng độ nhạy vải & chi phí khi hiệu suất thay đổi (-1, +1, +2 điểm %)."""
    hs_goc = float(erp.get("hieu_suat_tb_pct", 0.0)) / 100.0
    tong_vai_goc = float(erp.get("tong_vai_m", 0.0))
    tong_cp_goc = float(erp.get("tong_chi_phi_dong", 0.0))
    cp_ban = float(erp.get("chi_phi_ban_dong", 0.0))
    mau_ao = int(erp.get("tong_ao_cat") or erp.get("tong_ao_dat") or 0)
    if hs_goc <= 1e-6 or tong_vai_goc <= 0.0:
        return []

    ds_sd = erp.get("so_do") or []
    tong_dai_net_m = sum(int(sd.get("lop", 0)) * float(sd.get("dai_mm") or 0.0) / 1000.0 for sd in ds_sd)
    tong_dau_ban_m = sum(int(sd.get("lop", 0)) * cfg.dau_ban / 1000.0 for sd in ds_sd)
    if tong_dai_net_m <= 0.0:
        tong_dai_net_m = tong_vai_goc
        tong_dau_ban_m = 0.0

    bang: list[dict[str, Any]] = []
    for delta_pp in muc_bien_thien:
        hs_moi = max(0.05, min(0.99, hs_goc + float(delta_pp) / 100.0))
        vai_moi = tong_dai_net_m * (hs_goc / hs_moi) + tong_dau_ban_m
        cp_vai_moi = vai_moi * cfg.gia_vai
        tong_cp_moi = cp_vai_moi + cp_ban
        dinh_muc_moi = vai_moi / mau_ao if mau_ao > 0 else 0.0
        cp_ao_moi = tong_cp_moi / mau_ao if mau_ao > 0 else 0.0
        bang.append({
            "chenh_hieu_suat_pp": float(delta_pp),
            "hieu_suat_pct": round(hs_moi * 100.0, 2),
            "tong_vai_m": round(vai_moi, 4),
            "dinh_muc_m_moi_ao": round(dinh_muc_moi, 6),
            "tong_chi_phi_dong": round(tong_cp_moi, 2),
            "chi_phi_moi_ao_dong": round(cp_ao_moi, 2),
            "chenh_vai_m": round(vai_moi - tong_vai_goc, 4),
            "chenh_chi_phi_dong": round(tong_cp_moi - tong_cp_goc, 2),
        })
    return bang


def _chay_mot_kho_pre_costing(
    rap_cat: Mapping[str, Sequence[ChiTiet]],
    cfg_goc_kho: CauHinh,
    cfg_chay_kho: CauHinh,
    uu_tien: str,
    ngan_sach_kho_s: float,
    *,
    da_kho: bool,
    ham_giac,
    in_ra,
) -> dict[str, Any]:
    """Chạy nhanh một khổ vải trong ngân sách gọn và kiểm định bằng `xuat_bao_gia_erp` (`verifier.py`)."""
    t0 = time.monotonic()
    gioi_han_lan = 8 if da_kho else 10
    so_lan = min(cfg_chay_kho.so_lan_giac, max(3, min(gioi_han_lan, int(ngan_sach_kho_s / 1.5))))
    song_song = cfg_chay_kho.song_song_so_do
    if song_song <= 1 and ham_giac is giac_co_quy_tac and cfg_chay_kho.luong >= 2:
        song_song = 2
    giay_p1_muc_tieu = max(0.35, min(1.2, (ngan_sach_kho_s * 0.50 * song_song) / max(so_lan, 2)))
    giay_nhanh = min(
        cfg_chay_kho.giay_nhanh if cfg_chay_kho.giay_nhanh is not None else cfg_chay_kho.giay_moi_so_do,
        giay_p1_muc_tieu,
    )
    so_ban_du_kien = max(1, min(cfg_chay_kho.ban_toi_da, 3))
    giay_p2_muc_tieu = max(giay_nhanh, min(2.5, (ngan_sach_kho_s * 0.30 * song_song) / so_ban_du_kien))
    giay_ky = min(cfg_chay_kho.giay_moi_so_do, giay_p2_muc_tieu)
    giay_chon = min(cfg_chay_kho.giay_chon, max(1.0, min(3.5, ngan_sach_kho_s * 0.18)))

    cfg_nhanh = dataclasses.replace(
        cfg_chay_kho,
        so_lan_giac=so_lan,
        giay_nhanh=giay_nhanh,
        giay_moi_so_do=giay_ky,
        giay_chon=giay_chon,
        song_song_so_do=song_song,
        dung_uoc_tinh_thong_minh=True,
    )

    loi_ngoai: list[str] = []
    ke_hoach: KeHoach | None = None
    da_giac: dict[TyLe, SoDo] = {}
    try:
        ke_hoach, da_giac, _ = toi_uu(rap_cat, cfg_nhanh, uu_tien, ham_giac=ham_giac, in_ra=in_ra)
    except (ValueError, RuntimeError, TimeoutError) as exc:
        loi_ngoai.append(f"Khổ {cfg_goc_kho.kho_vai:g} mm: {exc}")

    thoi_gian = time.monotonic() - t0
    if not ke_hoach:
        if not loi_ngoai:
            loi_ngoai.append(f"Khổ {cfg_goc_kho.kho_vai:g} mm: không tìm được kế hoạch cắt hợp lệ")
        return {
            "kho_vai_mm": round(float(cfg_goc_kho.kho_vai), 2),
            "hop_le": False,
            "loi": loi_ngoai,
            "thoi_gian_giay": round(thoi_gian, 3),
            "tong_ao_dat": sum(cfg_goc_kho.don_hang.values()),
            "tong_ao_cat": 0,
            "tong_vai_m": 0.0,
            "dinh_muc_m_moi_ao": 0.0,
            "hieu_suat_tb_pct": 0.0,
            "so_ban": 0,
            "chi_phi_vai_dong": 0.0,
            "chi_phi_ban_dong": 0.0,
            "tong_chi_phi_dong": 0.0,
            "chi_phi_moi_ao_dong": 0.0,
            "min_gap_mm": None,
            "so_do": [],
            "erp": None,
        }

    erp = xuat_bao_gia_erp(
        rap_cat,
        ke_hoach,
        da_giac,
        cfg_goc_kho,
        uu_tien=uu_tien,
        meta={"che_do": "pre_costing", "kho_vai_mm": float(cfg_goc_kho.kho_vai)},
    )
    thoi_gian = time.monotonic() - t0
    return {
        "kho_vai_mm": round(float(cfg_goc_kho.kho_vai), 2),
        "hop_le": bool(erp["hop_le"]),
        "loi": list(erp["loi"]),
        "thoi_gian_giay": round(thoi_gian, 3),
        "tong_ao_dat": int(erp["tong_ao_dat"]),
        "tong_ao_cat": int(erp["tong_ao_cat"]),
        "tong_vai_m": float(erp["tong_vai_m"]),
        "dinh_muc_m_moi_ao": float(erp["dinh_muc_moi_ao_m"]),
        "hieu_suat_tb_pct": float(erp["hieu_suat_tb_pct"]),
        "so_ban": int(erp["so_ban"]),
        "chi_phi_vai_dong": float(erp["chi_phi_vai_dong"]),
        "chi_phi_ban_dong": float(erp["chi_phi_ban_dong"]),
        "tong_chi_phi_dong": float(erp["tong_chi_phi_dong"]),
        "chi_phi_moi_ao_dong": float(erp["chi_phi_moi_ao_dong"]),
        "min_gap_mm": erp["min_gap_mm"],
        "so_do": erp["so_do"],
        "erp": erp,
    }


def chay_pre_costing(
    rap: Mapping[str, Sequence[ChiTiet]],
    cfg: CauHinh,
    uu_tien: str = "re_nhat",
    *,
    ngan_sach_giay: float = 45.0,
    kho_vai_so_sanh: Sequence[float] | None = None,
    ham_giac=giac_co_quy_tac,
    in_ra=None,
) -> dict[str, Any]:
    """Báo giá định mức nhanh dưới 60 giây, kèm kiểm định `verifier.py`, độ nhạy giá và so sánh nhiều khổ vải."""
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải thuộc {UU_TIEN}, nhận {uu_tien!r}")
    tran_giay = min(_ep_float("ngan_sach_giay", ngan_sach_giay, min_val=0.0, min_nghiem_ngat=True), NGAN_SACH_TRAN_S)
    ghi_log = in_ra if callable(in_ra) else (lambda _s: None)

    # Chuẩn hóa danh sách khổ vải cần so sánh (khổ gốc luôn nằm trong tập chạy để làm mốc)
    kho_goc = float(cfg.kho_vai)
    ds_kho_yeu_cau: list[float] = []
    if kho_vai_so_sanh is not None:
        for i, w in enumerate(kho_vai_so_sanh, 1):
            wf = _ep_float(f"kho_vai_so_sanh[{i}]", w, min_val=0.0, min_nghiem_ngat=True)
            if not any(abs(wf - x) <= 1e-6 for x in ds_kho_yeu_cau):
                ds_kho_yeu_cau.append(wf)
        if len(ds_kho_yeu_cau) > SO_KHO_TOI_DA:
            raise ValueError(f"Chỉ so sánh tối đa {SO_KHO_TOI_DA} khổ vải, nhận {len(ds_kho_yeu_cau)}")

    ds_kho_chay: list[float] = [kho_goc]
    for w in ds_kho_yeu_cau:
        if not any(abs(w - x) <= 1e-6 for x in ds_kho_chay):
            ds_kho_chay.append(w)
    if len(ds_kho_chay) > SO_KHO_TOI_DA:
        raise ValueError(f"Tổng số khổ vải (gồm khổ gốc) vượt giới hạn {SO_KHO_TOI_DA}")

    # Áp bù độ co một lần ở đầu để dùng chung cho mọi khổ vải
    if cfg.do_co_x or cfg.do_co_y:
        rap_cat = ap_dung_do_co(rap, cfg)
        cfg_chay_goc = dataclasses.replace(cfg, do_co_x=0.0, do_co_y=0.0)
    else:
        rap_cat = rap
        cfg_chay_goc = cfg

    t_bat_dau = time.monotonic()
    han_chot = t_bat_dau + tran_giay
    da_kho = len(ds_kho_chay) > 1
    ket_qua_theo_kho: dict[float, dict[str, Any]] = {}

    for idx, w in enumerate(ds_kho_chay):
        con_kho = len(ds_kho_chay) - idx
        con_giay = max(1.5, han_chot - time.monotonic())
        ngan_sach_kho = max(1.5, (con_giay - 0.5) / con_kho)
        cfg_goc_w = cfg if abs(w - kho_goc) <= 1e-6 else dataclasses.replace(cfg, kho_vai=w)
        cfg_chay_w = cfg_chay_goc if abs(w - kho_goc) <= 1e-6 else dataclasses.replace(cfg_chay_goc, kho_vai=w)
        ket_qua_theo_kho[w] = _chay_mot_kho_pre_costing(
            rap_cat,
            cfg_goc_w,
            cfg_chay_w,
            uu_tien,
            ngan_sach_kho,
            da_kho=da_kho,
            ham_giac=ham_giac,
            in_ra=ghi_log,
        )

    kq_goc = ket_qua_theo_kho[kho_goc]
    do_nhay = _tinh_do_nhay_hieu_suat(kq_goc["erp"], cfg) if kq_goc["erp"] is not None else []

    so_sanh: list[dict[str, Any]] = []
    kho_khuyen_nghi: float | None = kq_goc["kho_vai_mm"] if kq_goc["hop_le"] else None
    tiet_kiem_kho = 0.0

    if ds_kho_yeu_cau:
        # Giữ đúng thứ tự người dùng truyền; nếu khổ gốc chưa có trong danh sách thì thêm ở đầu làm mốc
        thu_tu_hien_thi = list(ds_kho_yeu_cau)
        if not any(abs(kho_goc - x) <= 1e-6 for x in thu_tu_hien_thi):
            thu_tu_hien_thi.insert(0, kho_goc)

        def tim_kq(w: float) -> dict[str, Any]:
            for kw, val in ket_qua_theo_kho.items():
                if abs(kw - w) <= 1e-6:
                    return val
            return kq_goc

        hop_le_list: list[dict[str, Any]] = []
        for w in thu_tu_hien_thi:
            item = tim_kq(w)
            chenh_cp = (
                round(item["tong_chi_phi_dong"] - kq_goc["tong_chi_phi_dong"], 2)
                if item["hop_le"] and kq_goc["hop_le"]
                else None
            )
            so_sanh.append({
                "kho_vai_mm": item["kho_vai_mm"],
                "hop_le": item["hop_le"],
                "loi": item["loi"],
                "tong_vai_m": item["tong_vai_m"],
                "dinh_muc_m_moi_ao": item["dinh_muc_m_moi_ao"],
                "hieu_suat_tb_pct": item["hieu_suat_tb_pct"],
                "so_ban": item["so_ban"],
                "tong_chi_phi_dong": item["tong_chi_phi_dong"],
                "chi_phi_moi_ao_dong": item["chi_phi_moi_ao_dong"],
                "chenh_chi_phi_so_voi_goc_dong": chenh_cp,
                "thoi_gian_giay": item["thoi_gian_giay"],
            })
            if item["hop_le"]:
                hop_le_list.append(item)

        if hop_le_list:
            if uu_tien == "it_vai":
                tot_nhat = min(hop_le_list, key=lambda x: (x["tong_vai_m"], x["tong_chi_phi_dong"]))
            elif uu_tien == "it_ban":
                tot_nhat = min(hop_le_list, key=lambda x: (x["so_ban"], x["tong_chi_phi_dong"]))
            else:
                tot_nhat = min(hop_le_list, key=lambda x: (x["tong_chi_phi_dong"], x["tong_vai_m"]))
            kho_khuyen_nghi = tot_nhat["kho_vai_mm"]
            if kq_goc["hop_le"]:
                tiet_kiem_kho = round(kq_goc["tong_chi_phi_dong"] - tot_nhat["tong_chi_phi_dong"], 2)

    tong_thoi_gian = time.monotonic() - t_bat_dau
    return {
        "uu_tien": uu_tien,
        "hop_le": kq_goc["hop_le"],
        "loi": kq_goc["loi"],
        "thoi_gian_giay": round(tong_thoi_gian, 3),
        "kho_vai_mm": kq_goc["kho_vai_mm"],
        "tong_ao_dat": kq_goc["tong_ao_dat"],
        "tong_ao_cat": kq_goc["tong_ao_cat"],
        "tong_vai_m": kq_goc["tong_vai_m"],
        "dinh_muc_m_moi_ao": kq_goc["dinh_muc_m_moi_ao"],
        "hieu_suat_tb_pct": kq_goc["hieu_suat_tb_pct"],
        "so_ban": kq_goc["so_ban"],
        "chi_phi_vai_dong": kq_goc["chi_phi_vai_dong"],
        "chi_phi_ban_dong": kq_goc["chi_phi_ban_dong"],
        "tong_chi_phi_dong": kq_goc["tong_chi_phi_dong"],
        "chi_phi_moi_ao_dong": kq_goc["chi_phi_moi_ao_dong"],
        "min_gap_mm": kq_goc["min_gap_mm"],
        "do_nhay_hieu_suat": do_nhay,
        "so_sanh_kho_vai": so_sanh,
        "kho_khuyen_nghi_mm": kho_khuyen_nghi,
        "tiet_kiem_so_voi_kho_goc_dong": tiet_kiem_kho,
        "so_do": kq_goc["so_do"],
        "erp": kq_goc["erp"],
    }


NHAN_MUC_TIEU = {"it_vai": "Ít vải nhất", "re_nhat": "Rẻ nhất (vải + bàn)", "it_ban": "Ít bàn cắt nhất"}


def chay_pareto_ba_muc_tieu(
    rap: Mapping[str, Sequence[ChiTiet]],
    cfg: CauHinh,
    *,
    giay_moi_muc_tieu: float | None = None,
    ham_toi_uu: Callable[..., tuple[Any, CauHinh]] | None = None,
) -> dict[str, Any]:
    """So sánh ba mục tiêu cắt; các lượt dùng chung cache SQLite (tạm, trừ khi `cfg.thu_muc_cache` đã đặt).

    `giay_moi_muc_tieu` là ngân sách giây cho mỗi mục tiêu; None thì giữ nguyên thời gian giác của `cfg`.
    Mỗi hàng là kế hoạch hợp lệ tốt nhất theo mục tiêu đó trong cả ba lượt, nên ba hàng không mâu thuẫn nhau.
    Mục tiêu không có kế hoạch: số liệu bằng 0, `hop_le` = False. Chênh lệch bằng 0 nếu thiếu một trong hai vế.
    `ham_toi_uu(rap, cfg, muc_tieu)` thay cho `toi_uu` khi không đặt ngân sách giây; trả về (kết quả của `toi_uu`, cấu hình đã dùng).
    """
    if giay_moi_muc_tieu is not None:
        giay_moi_muc_tieu = _ep_float("giay_moi_muc_tieu", giay_moi_muc_tieu, min_val=0.0, min_nghiem_ngat=True)
    t0 = time.monotonic()
    rap_cat = ap_dung_do_co(rap, cfg) if cfg.do_co_x or cfg.do_co_y else rap
    ket_qua: dict[str, dict[str, Any]] = {}

    with tempfile.TemporaryDirectory(prefix="pareto_") as tam:
        cfg_chay = dataclasses.replace(cfg, do_co_x=0.0, do_co_y=0.0, thu_muc_cache=cfg.thu_muc_cache or tam)
        for muc_tieu in NHAN_MUC_TIEU:
            bao_gia: dict[str, Any] | None = None
            loi: list[str] = []
            if giay_moi_muc_tieu is not None:
                kq = _chay_mot_kho_pre_costing(rap_cat, cfg, cfg_chay, muc_tieu, giay_moi_muc_tieu, da_kho=False,
                                               ham_giac=giac_co_quy_tac, in_ra=lambda _s: None)
                bao_gia, loi = kq["erp"], kq["loi"]
            else:
                try:
                    cfg_bao = cfg
                    if ham_toi_uu is None:
                        ke_hoach, da_giac, _ = toi_uu(rap_cat, cfg_chay, muc_tieu, ham_giac=giac_co_quy_tac,
                                                      in_ra=lambda _s: None)
                    else:
                        (ke_hoach, da_giac, _), cfg_moi = ham_toi_uu(rap_cat, cfg_chay, muc_tieu)
                        cfg_bao = dataclasses.replace(cfg_moi, do_co_x=cfg.do_co_x, do_co_y=cfg.do_co_y,
                                                      thu_muc_cache=cfg.thu_muc_cache)
                    if ke_hoach:
                        bao_gia = xuat_bao_gia_erp(rap_cat, ke_hoach, da_giac, cfg_bao, uu_tien=muc_tieu)
                        loi = bao_gia["loi"]
                    else:
                        loi = ["không tìm được kế hoạch cắt hợp lệ"]
                except (ValueError, RuntimeError, TimeoutError) as exc:
                    loi = [str(exc)]
            if loi:  # hợp đồng dữ liệu không có trường lỗi, nên báo lý do qua warnings
                warnings.warn(f"Pareto '{muc_tieu}': {'; '.join(loi[:3])}", RuntimeWarning, stacklevel=2)
            if bao_gia is not None:
                ket_qua[muc_tieu] = bao_gia

    thu_tu = {
        "it_vai": lambda k: (k["tong_vai_m"], k["tong_chi_phi_dong"]),
        "re_nhat": lambda k: (k["tong_chi_phi_dong"], k["tong_vai_m"]),
        "it_ban": lambda k: (k["so_ban"], k["tong_vai_m"]),
    }
    hop_le = [k for k in ket_qua.values() if k["hop_le"]]
    chon = {m: min(hop_le, key=thu_tu[m]) if hop_le else ket_qua.get(m) for m in NHAN_MUC_TIEU}
    moc = chon["re_nhat"]

    def hang(muc_tieu: str) -> dict[str, Any]:
        k = chon[muc_tieu]
        du = k is not None and moc is not None

        def so(truong: str) -> float:
            return float(k[truong]) if k else 0.0

        return {
            "uu_tien": muc_tieu,
            "nhan": NHAN_MUC_TIEU[muc_tieu],
            "hop_le": bool(k and k["hop_le"]),
            "tong_vai_m": so("tong_vai_m"),
            "dinh_muc_moi_ao_m": so("dinh_muc_moi_ao_m"),
            "so_ban": int(so("so_ban")),
            "hieu_suat_tb_pct": so("hieu_suat_tb_pct"),
            "tong_chi_phi_dong": so("tong_chi_phi_dong"),
            "chi_phi_moi_ao_dong": so("chi_phi_moi_ao_dong"),
            "chenh_vai_m": round(so("tong_vai_m") - moc["tong_vai_m"], 4) if du else 0.0,
            "chenh_chi_phi_dong": round(so("tong_chi_phi_dong") - moc["tong_chi_phi_dong"], 2) if du else 0.0,
        }

    phuong_an = [hang(m) for m in NHAN_MUC_TIEU]
    return {"thoi_gian_giay": round(time.monotonic() - t0, 3), "phuong_an": phuong_an}


def _phan_tich_dxf_xuong(
    file_dxf_xuong: str | Path,
    kho_vai_mac_dinh: float | None = None,
) -> dict[str, Any]:
    """Đọc file DXF sơ đồ xưởng đã giác -> đo `dai_xuong_mm`, `kho_vai_mm`, tổng diện tích cắt và hiệu suất."""
    duong_dan = Path(file_dxf_xuong)
    if not duong_dan.is_file():
        raise ValueError(f"Không tìm thấy file DXF sơ đồ xưởng: {duong_dan}")
    doc = ezdxf.readfile(str(duong_dan))
    he_so = MM_MOI_DON_VI.get(int(doc.header.get("$INSUNITS", 4)), 1.0)

    def trich_da_giac(e) -> DaGiac | None:
        loai = e.dxftype()
        if loai not in ("LWPOLYLINE", "POLYLINE", "CIRCLE", "SPLINE", "ELLIPSE"):
            return None
        try:
            pts = [(float(p.x) * he_so, float(p.y) * he_so) for p in dxf_path.make_path(e).flattening(0.2)]
        except Exception:
            return None
        khep_kin = (
            loai == "CIRCLE"
            or bool(getattr(e, "is_closed", False))
            or (len(pts) >= 4 and math.dist(pts[0], pts[-1]) <= 1.0)
        )
        if not khep_kin or len(pts) < 3:
            return None
        poly = lam_sach(pts)
        if len(poly) < 3 or dien_tich(poly) <= 1e-3:
            return None
        return poly

    try:
        thuc_the = list(disassemble.recursive_decompose(doc.modelspace()))
    except Exception:
        thuc_the = list(doc.modelspace())

    kho_vai_dxf: float | None = None
    lop_cat_uu_tien: list[tuple[DaGiac, float, tuple[float, float, float, float]]] = []
    lop_cat_du_phong: list[tuple[DaGiac, float, tuple[float, float, float, float]]] = []

    for e in thuc_the:
        layer = str(getattr(e.dxf, "layer", "0")).strip().upper()
        poly = trich_da_giac(e)
        if poly is None:
            continue
        bb = hop_bao(poly)
        if layer == "KHO_VAI":
            cao = bb[3] - bb[1]
            if cao > 1e-3:
                kho_vai_dxf = max(kho_vai_dxf or 0.0, cao)
            continue
        dt = dien_tich(poly)
        if layer in LOP_DUONG_CAT:
            lop_cat_uu_tien.append((poly, dt, bb))
        elif layer not in LOP_KHONG_CAT:
            lop_cat_du_phong.append((poly, dt, bb))

    dung_du_phong = not lop_cat_uu_tien
    ds_cat = lop_cat_uu_tien if lop_cat_uu_tien else lop_cat_du_phong

    # Nếu chỉ có layer chung (vd "0") và khung khổ vải vẽ chung layer đó, tách khung bao trọn các mảnh ra ngoài
    if dung_du_phong and len(ds_cat) >= 2:
        idx_max = max(range(len(ds_cat)), key=lambda i: ds_cat[i][1])
        poly_max, dt_max, bb_max = ds_cat[idx_max]
        con_lai = [x for i, x in enumerate(ds_cat) if i != idx_max]
        if (
            len(poly_max) == 4
            and abs(dt_max - (bb_max[2] - bb_max[0]) * (bb_max[3] - bb_max[1])) <= max(1.0, 1e-3 * dt_max)
            and all(
                bb_max[0] - 1e-3 <= bb[0] and bb[2] <= bb_max[2] + 1e-3
                and bb_max[1] - 1e-3 <= bb[1] and bb[3] <= bb_max[3] + 1e-3
                for _, _, bb in con_lai
            )
            and all(_nam_trong(((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2), poly_max) for _, _, bb in con_lai)
        ):
            kho_vai_dxf = bb_max[3] - bb_max[1]
            ds_cat = con_lai

    if not ds_cat:
        raise ValueError("Không tìm thấy đa giác đường cắt hợp lệ trong file DXF sơ đồ xưởng")

    min_x = min(bb[0] for _, _, bb in ds_cat)
    max_x = max(bb[2] for _, _, bb in ds_cat)
    min_y = min(bb[1] for _, _, bb in ds_cat)
    max_y = max(bb[3] for _, _, bb in ds_cat)
    dai_xuong_mm = max_x - min_x
    if dai_xuong_mm <= 1e-6:
        raise ValueError("Chiều dài sơ đồ trong file DXF xưởng bằng 0")

    kho_dung = kho_vai_dxf or kho_vai_mac_dinh or (max_y - min_y)
    if kho_dung is None or kho_dung <= 1e-6:
        raise ValueError("Không xác định được khổ vải từ file DXF xưởng")

    tong_dt = sum(dt for _, dt, _ in ds_cat)
    hs_pct = (tong_dt / (dai_xuong_mm * kho_dung)) * 100.0
    return {
        "dai_xuong_mm": round(float(dai_xuong_mm), 4),
        "kho_vai_mm": round(float(kho_dung), 2),
        "so_chi_tiet": len(ds_cat),
        "dien_tich_cat_mm2": round(float(tong_dt), 2),
        "hieu_suat_xuong_pct": round(float(hs_pct), 2),
    }


def doi_chung_shadow_mode(
    erp_ai: Mapping[str, Any],
    *,
    dai_xuong_mm: float | None = None,
    hieu_suat_xuong_pct: float | None = None,
    tong_vai_xuong_m: float | None = None,
    file_dxf_xuong: str | Path | None = None,
    cfg: CauHinh | None = None,
    san_luong_nam: int = 100000,
) -> dict[str, Any]:
    """Đối chứng kết quả giác AI với sơ đồ thực tế của xưởng (nhập trực tiếp hoặc đọc file DXF xưởng)."""
    if not isinstance(erp_ai, Mapping) or "tong_vai_m" not in erp_ai:
        raise ValueError("Tham số 'erp_ai' phải là dict kết quả ERP/Pre-Costing có trường 'tong_vai_m'")

    vai_ai_m = _ep_float("erp_ai.tong_vai_m", erp_ai["tong_vai_m"], min_val=0.0, min_nghiem_ngat=True)
    hs_ai_pct = _ep_float("erp_ai.hieu_suat_tb_pct", erp_ai.get("hieu_suat_tb_pct", 0.0), min_val=0.0, max_val=100.0)
    san_luong_nam = _ep_int("san_luong_nam", san_luong_nam, min_val=0)
    tong_ao = int(erp_ai.get("tong_ao_cat") or erp_ai.get("tong_ao_dat") or 0)

    mac_dinh = CauHinh()
    if cfg is not None:
        gia_vai = float(cfg.gia_vai)
        dau_ban_mm = float(cfg.dau_ban)
        kho_mac_dinh = float(cfg.kho_vai)
    else:
        cp_vai_ai = erp_ai.get("chi_phi_vai_dong")
        gia_vai = (
            float(cp_vai_ai) / vai_ai_m
            if _la_so_thuc(cp_vai_ai) and float(cp_vai_ai) >= 0.0 and vai_ai_m > 0.0
            else float(mac_dinh.gia_vai)
        )
        dau_ban_mm = float(mac_dinh.dau_ban)
        kho_mac_dinh = float(erp_ai.get("kho_vai_mm") or mac_dinh.kho_vai)

    ds_sd = erp_ai.get("so_do") if isinstance(erp_ai.get("so_do"), Sequence) else ()
    tong_lop = sum(int(sd.get("lop", 0)) for sd in ds_sd if isinstance(sd, Mapping))
    tong_dai_lop_ai_mm = sum(
        int(sd.get("lop", 0)) * float(sd.get("dai_mm") or 0.0)
        for sd in ds_sd
        if isinstance(sd, Mapping)
    )
    tong_dau_ban_m = tong_lop * dau_ban_mm / 1000.0 if tong_lop > 0 else 0.0

    thong_tin_dxf: dict[str, Any] | None = None
    nguon_xuong = ""
    if file_dxf_xuong is not None:
        thong_tin_dxf = _phan_tich_dxf_xuong(file_dxf_xuong, kho_vai_mac_dinh=kho_mac_dinh)
        if dai_xuong_mm is None:
            dai_xuong_mm = thong_tin_dxf["dai_xuong_mm"]
        if hieu_suat_xuong_pct is None:
            hieu_suat_xuong_pct = thong_tin_dxf["hieu_suat_xuong_pct"]
        nguon_xuong = "dxf"

    hs_xuong: float | None = (
        _ep_float("hieu_suat_xuong_pct", hieu_suat_xuong_pct, min_val=0.0, min_nghiem_ngat=True, max_val=100.0)
        if hieu_suat_xuong_pct is not None
        else None
    )
    dai_xuong: float | None = (
        _ep_float("dai_xuong_mm", dai_xuong_mm, min_val=0.0, min_nghiem_ngat=True)
        if dai_xuong_mm is not None
        else None
    )

    if tong_vai_xuong_m is not None:
        vai_xuong_m = _ep_float("tong_vai_xuong_m", tong_vai_xuong_m, min_val=0.0, min_nghiem_ngat=True)
        nguon_xuong = nguon_xuong or "tong_vai_m"
        if hs_xuong is None and hs_ai_pct > 0.0:
            dai_ai_net_m = (tong_dai_lop_ai_mm / 1000.0) if tong_dai_lop_ai_mm > 0.0 else vai_ai_m
            dai_xuong_net_m = (vai_xuong_m - tong_dau_ban_m) if vai_xuong_m > tong_dau_ban_m else vai_xuong_m
            if dai_xuong_net_m > 1e-9:
                hs_xuong = min(100.0, hs_ai_pct * (dai_ai_net_m / dai_xuong_net_m))
    elif dai_xuong is not None:
        nguon_xuong = nguon_xuong or "dai_mm"
        if tong_lop > 0:
            vai_xuong_m = tong_lop * (dai_xuong + dau_ban_mm) / 1000.0
        elif hs_xuong is not None and hs_ai_pct > 0.0:
            vai_xuong_m = vai_ai_m * (hs_ai_pct / hs_xuong)
        else:
            vai_xuong_m = (dai_xuong + dau_ban_mm) / 1000.0
        if hs_xuong is None and hs_ai_pct > 0.0:
            dai_tb_ai_mm = (tong_dai_lop_ai_mm / tong_lop) if tong_lop > 0 else (vai_ai_m * 1000.0)
            if dai_tb_ai_mm > 0.0:
                hs_xuong = min(100.0, hs_ai_pct * (dai_tb_ai_mm / dai_xuong))
    elif hs_xuong is not None:
        nguon_xuong = nguon_xuong or "hieu_suat_pct"
        if hs_ai_pct <= 0.0:
            raise ValueError("Cần `erp_ai['hieu_suat_tb_pct'] > 0` để suy ra tổng vải xưởng từ hiệu suất xưởng")
        dai_ai_net_m = (tong_dai_lop_ai_mm / 1000.0) if tong_dai_lop_ai_mm > 0.0 else vai_ai_m
        vai_xuong_m = dai_ai_net_m * (hs_ai_pct / hs_xuong) + tong_dau_ban_m
    else:
        raise ValueError(
            "Cần cung cấp ít nhất một nguồn đối chứng xưởng: "
            "tong_vai_xuong_m, dai_xuong_mm, hieu_suat_xuong_pct hoặc file_dxf_xuong"
        )

    tiet_kiem_vai_m = vai_xuong_m - vai_ai_m
    tiet_kiem_pct = (tiet_kiem_vai_m / vai_xuong_m * 100.0) if vai_xuong_m > 0.0 else 0.0
    chenh_hs_pp = (hs_ai_pct - hs_xuong) if hs_xuong is not None else None
    tiet_kiem_dong = tiet_kiem_vai_m * gia_vai
    tiet_kiem_nam = (
        tiet_kiem_dong * (san_luong_nam / tong_ao)
        if tong_ao > 0 and san_luong_nam > 0
        else 0.0
    )

    if tiet_kiem_vai_m > 1e-6:
        ket_luan = (
            f"AI tiết kiệm {tiet_kiem_vai_m:.2f} m ({tiet_kiem_pct:.2f}%), "
            f"tương đương {tiet_kiem_dong:,.0f} đ cho đơn này"
            + (f" (ước tính {tiet_kiem_nam:,.0f} đ/năm với {san_luong_nam:,} sp)." if tong_ao > 0 and san_luong_nam > 0 else ".")
        )
    elif tiet_kiem_vai_m < -1e-6:
        ket_luan = (
            f"Sơ đồ xưởng ngắn hơn AI {abs(tiet_kiem_vai_m):.2f} m ({abs(tiet_kiem_pct):.2f}%); "
            "nên tăng thời gian giác hoặc rà soát lại quy tắc canh sợi."
        )
    else:
        ket_luan = "Kết quả AI tương đương sơ đồ xưởng (chênh lệch không đáng kể)."

    return {
        "vai_ai_m": round(vai_ai_m, 4),
        "vai_xuong_m": round(vai_xuong_m, 4),
        "hieu_suat_ai_pct": round(hs_ai_pct, 2),
        "hieu_suat_xuong_pct": round(hs_xuong, 2) if hs_xuong is not None else None,
        "chenh_hieu_suat_pp": round(chenh_hs_pp, 2) if chenh_hs_pp is not None else None,
        "tiet_kiem_vai_m": round(tiet_kiem_vai_m, 4),
        "tiet_kiem_pct": round(tiet_kiem_pct, 2),
        "tiet_kiem_dong": round(tiet_kiem_dong, 2),
        "tiet_kiem_nam_uoc_tinh_dong": round(tiet_kiem_nam, 2),
        "san_luong_nam": san_luong_nam,
        "gia_vai_dong_m": round(gia_vai, 2),
        "nguon_xuong": nguon_xuong,
        "thong_tin_dxf_xuong": thong_tin_dxf,
        "ket_luan": ket_luan,
    }
