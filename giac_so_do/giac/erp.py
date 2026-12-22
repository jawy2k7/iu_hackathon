"""Bước 12 (ERP): đọc đơn hàng JSON từ ERP và xuất báo giá / định mức chuẩn kèm kiểm định hình học.

Không thêm thư viện ngoài; kiểm định khe và hình học gọi trực tiếp `src/verifier.py`.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from .cau_hinh import CHE_DO_CANH_SOI, GOC_REPO, CauHinh
from .doc_rap import ChiTiet
from .giac import SoDo, bai_toan, dinh_dat, hinh_theo_ma
from .ke_hoach import UU_TIEN, KeHoach
from .kiem_tra import kiem_quy_tac_bo_sung, kiem_tra
from .quy_tac import NGHIENG_TRAN, goc_cho_phep
from .ty_le import TyLe

if str(GOC_REPO) not in sys.path:
    sys.path.insert(0, str(GOC_REPO))
from src.verifier import Shape, shape_distance, verify  # noqa: E402

SO_SIZE_TOI_DA = 12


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


def doc_don_erp(du_lieu: Mapping[str, Any]) -> tuple[CauHinh, str]:
    """Đọc và kiểm định chặt JSON đơn hàng từ hệ thống ERP -> `(CauHinh, uu_tien)`.

    Hỗ trợ 1–12 size trong `don_hang`, toàn bộ tham số bàn cắt/chi phí, 7 quy tắc vải Bước 9
    và 4 tùy chọn tăng tốc Bước 10. Cho phép bọc thêm trong khóa `cau_hinh` hoặc truyền phẳng.
    """
    if not isinstance(du_lieu, Mapping):
        raise ValueError("Dữ liệu ERP phải là đối tượng JSON (dict)")

    # Gộp khóa lồng `cau_hinh` (nếu có) với các trường mức trên cùng
    gop: dict[str, Any] = {}
    if "cau_hinh" in du_lieu and du_lieu["cau_hinh"] is not None:
        if not isinstance(du_lieu["cau_hinh"], Mapping):
            raise ValueError("Trường 'cau_hinh' phải là đối tượng JSON")
        gop.update(du_lieu["cau_hinh"])
    for k, v in du_lieu.items():
        if k != "cau_hinh":
            gop[k] = v

    mac_dinh = CauHinh()
    cap_nhat: dict[str, Any] = {}

    # 1. Đơn hàng (1..12 size)
    if "don_hang" in gop and gop["don_hang"] is not None:
        raw_don = gop["don_hang"]
        if not isinstance(raw_don, Mapping) or not raw_don:
            raise ValueError("Trường 'don_hang' phải là bảng {size: so_luong} không rỗng")
        if len(raw_don) > SO_SIZE_TOI_DA:
            raise ValueError(f"Đơn hàng có {len(raw_don)} size, vượt quá giới hạn {SO_SIZE_TOI_DA} size")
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

    cfg = dataclasses.replace(mac_dinh, **cap_nhat)

    # Kiểm tra ràng buộc chéo giữa các trường
    if cfg.lop_toi_da < cfg.buoc_lop:
        raise ValueError(f"lop_toi_da ({cfg.lop_toi_da}) phải >= buoc_lop ({cfg.buoc_lop})")
    goc_cho_phep(cfg)  # xác nhận nhất quán chế độ canh sợi & độ nghiêng

    return cfg, uu_tien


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

    cho_phep = goc_cho_phep(cfg)
    loi: list[str] = []
    bad_idx: set[int] = set()

    if sd.dai > cfg.dai_toi_da + 1e-6:
        loi.append(f"{sd.ty_le}: dài {sd.dai:.2f} mm vượt chiều dài tối đa {cfg.dai_toi_da:.1f} mm")

    for idx, vt in enumerate(sd.vi_tri):
        if min(abs((vt.goc - g + 180.0) % 360.0 - 180.0) for g in cho_phep) > 1e-4:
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

    loi_bo_sung, bad_bo_sung = kiem_quy_tac_bo_sung(rap, sd, cfg, ds_dinh)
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
