"""Kết nối khách và xưởng: khách gửi yêu cầu kèm báo giá nhanh, xưởng trả lời giá, khách chọn thì xưởng đó mới thấy liên hệ.

Bản thử: dữ liệu nằm trong một tệp JSON ngoài repo (biến BAN_LE_KHO), chưa có tài khoản. Quyền xem dựa trên mã khóa ngẫu nhiên trao cho từng bên.
"""
from __future__ import annotations

import json
import os
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Mapping

from . import bao_gia

KHO = Path(os.environ.get("BAN_LE_KHO") or Path(tempfile.gettempdir()) / "yeu_cau_ban_le.json")
TOI_DA, TRA_LOI_TOI_DA = 200, 20
_khoa = threading.RLock()
Loi = bao_gia.LoiYeuCau


def _doc() -> dict[str, dict[str, Any]]:
    return json.loads(KHO.read_text(encoding="utf-8")) if KHO.exists() else {}


def _ghi(d: dict[str, dict[str, Any]]) -> None:
    tam = KHO.with_suffix(".tam")
    tam.touch(mode=0o600)
    tam.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tam.replace(KHO)


def _chu(d: Mapping[str, Any], khoa: str, nhan: str, dai: int, can: bool = True) -> str:
    v = d.get(khoa)
    v = " ".join(v.split()) if isinstance(v, str) else ""
    if can and not v:
        raise Loi(f"Bạn chưa nhập {nhan}")
    if len(v) > dai:
        raise Loi(f"{nhan[:1].upper()}{nhan[1:]} dài quá {dai} ký tự")
    return v


def gui(d: Mapping[str, Any]) -> dict[str, str]:
    """Khách gửi yêu cầu. Số mét và tiền được tính lại ở máy chủ, không lấy số trang gửi lên."""
    if d.get("dong_y") is not True:
        raise Loi("Bạn cần đồng ý cho xưởng được chọn xem liên hệ")
    ten, lien_he = _chu(d, "ten", "tên", 60), _chu(d, "lien_he", "số điện thoại hoặc email", 80)
    don = d.get("don") if isinstance(d.get("don"), dict) else {}
    vai = bao_gia.tinh_vai(don)
    tien = bao_gia.tinh_tien({**don, "met": vai["met"], "so_cai": vai["so_cai"]})
    ma, khoa = secrets.token_hex(3).upper(), secrets.token_urlsafe(16)
    yc = {"ma": ma, "khoa": khoa, "luc": time.time(), "ten": ten, "lien_he": lien_he, "ghi_chu": _chu(d, "ghi_chu", "ghi chú", 300, can=False),
          "ten_rap": _chu(don, "ten_rap", "tên mẫu", 80), "ten_vai": _chu(don, "ten_vai", "loại vải", 60), "kho_vai_mm": bao_gia.so(don, "kho_vai_mm"), "gia_vai": bao_gia.so(don, "gia_vai"), "can_trong_ngay": bao_gia.so(don, "so_ngay"), "co_chieu": don.get("co_chieu") is True,
          "met": vai["met"], "met_mua": tien["met_mua"], "so_cai": vai["so_cai"], "gia_von": tien["gia_von"], "de": bao_gia.de_theo_don(don), "tra_loi": [], "chon": None}
    with _khoa:
        tat = _doc()
        if len(tat) >= TOI_DA:
            raise Loi("Hộp yêu cầu của bản thử đã đầy")
        tat[ma] = yc
        _ghi(tat)
    return {"ma": ma, "khoa": khoa}


def _lay(tat: dict[str, dict[str, Any]], ma: Any) -> dict[str, Any]:
    if not isinstance(ma, str) or ma not in tat:
        raise Loi("Không tìm thấy yêu cầu này, có thể khách đã xóa")
    return tat[ma]


def _cua_khach(tat: dict[str, dict[str, Any]], d: Mapping[str, Any]) -> dict[str, Any]:
    yc = _lay(tat, d.get("ma"))
    if not isinstance(d.get("khoa"), str) or not secrets.compare_digest(d["khoa"].encode(), yc["khoa"].encode()):
        raise Loi("Bạn không có quyền xem yêu cầu này")
    return yc


def danh_sach() -> list[dict[str, Any]]:
    """Danh sách cho mọi xưởng xem: không có tên, liên hệ hay khóa của khách."""
    with _khoa:
        tat = _doc()
    an = {"khoa", "ten", "lien_he", "de", "tra_loi", "chon"}
    return [{**{k: v for k, v in y.items() if k not in an}, "so_luong": y["de"]["order"], "hinh": bao_gia.hinh_rap(y["de"]), "so_tra_loi": len(y["tra_loi"]), "da_chon": y["chon"] is not None}
            for y in sorted(tat.values(), key=lambda y: -y["luc"])]


def tra_loi(d: Mapping[str, Any]) -> dict[str, str]:
    """Xưởng báo giá cho một yêu cầu. Trả về khóa để xưởng xem mình có được chọn không."""
    gia, ngay = d.get("gia_moi_cai"), d.get("so_ngay")
    if isinstance(gia, bool) or not isinstance(gia, (int, float)) or not 1000 <= gia <= 50_000_000:
        raise Loi("Giá mỗi cái phải từ 1.000 đ")
    if isinstance(ngay, bool) or not isinstance(ngay, int) or not 1 <= ngay <= 365:
        raise Loi("Số ngày phải từ 1 đến 365")
    moi = {"khoa": secrets.token_urlsafe(16), "ten_xuong": _chu(d, "ten_xuong", "tên xưởng", 60), "gia_moi_cai": round(gia), "so_ngay": ngay, "loi_nhan": _chu(d, "loi_nhan", "lời nhắn", 300, can=False), "luc": time.time()}
    with _khoa:
        tat = _doc()
        yc = _lay(tat, d.get("ma"))
        if yc["chon"] is not None:
            raise Loi("Khách đã chọn xưởng cho yêu cầu này")
        if len(yc["tra_loi"]) >= TRA_LOI_TOI_DA:
            raise Loi("Yêu cầu này đã đủ báo giá")
        yc["tra_loi"].append(moi)
        _ghi(tat)
    return {"khoa_xuong": moi["khoa"]}


def cua_toi(d: Mapping[str, Any]) -> dict[str, Any]:
    """Khách xem các báo giá đã nhận, rẻ nhất trước."""
    with _khoa:
        yc = _cua_khach(_doc(), d)
    ds = [{"stt": i, **{k: v for k, v in t.items() if k != "khoa"}, "duoc_chon": yc["chon"] == i} for i, t in enumerate(yc["tra_loi"])]
    return {"ma": yc["ma"], "ten_rap": yc["ten_rap"], "so_cai": yc["so_cai"], "tra_loi": sorted(ds, key=lambda t: t["gia_moi_cai"]), "da_chon": yc["chon"] is not None}


def chon(d: Mapping[str, Any]) -> dict[str, Any]:
    """Khách chọn một xưởng; từ lúc này xưởng đó xem được liên hệ."""
    with _khoa:
        tat = _doc()
        yc, i = _cua_khach(tat, d), d.get("stt")
        if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(yc["tra_loi"]):
            raise Loi("Không tìm thấy báo giá này")
        yc["chon"] = i
        _ghi(tat)
    return cua_toi(d)


def xoa(d: Mapping[str, Any]) -> dict[str, bool]:
    """Khách xóa hẳn yêu cầu cùng tên và liên hệ."""
    with _khoa:
        tat = _doc()
        del tat[_cua_khach(tat, d)["ma"]]
        _ghi(tat)
    return {"da_xoa": True}


def lien_he(d: Mapping[str, Any]) -> dict[str, Any]:
    """Xưởng hỏi kết quả báo giá của mình. Chỉ xưởng được chọn mới nhận tên và liên hệ của khách."""
    with _khoa:
        yc = _lay(_doc(), d.get("ma"))
    k = d.get("khoa_xuong")
    i = next((i for i, t in enumerate(yc["tra_loi"]) if isinstance(k, str) and secrets.compare_digest(k.encode(), t["khoa"].encode())), None)
    if i is None:
        raise Loi("Xưởng chưa báo giá cho yêu cầu này")
    if yc["chon"] is None:
        return {"trang_thai": "cho"}
    return {"trang_thai": "duoc_chon", "ten": yc["ten"], "lien_he": yc["lien_he"]} if yc["chon"] == i else {"trang_thai": "khong_chon"}


def file_de(ma: str) -> dict[str, Any]:
    """File đề của một yêu cầu, để xưởng mở bằng công cụ xếp chính."""
    with _khoa:
        return _lay(_doc(), ma)["de"]
