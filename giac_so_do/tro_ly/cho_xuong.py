"""Kết nối khách và xưởng: khách gửi yêu cầu, xưởng báo giá trọn gói, khách chọn thì xưởng đó mới thấy liên hệ và báo tiến độ.

Bản thử: dữ liệu nằm trong một tệp JSON ngoài repo (biến BAN_LE_KHO), chưa có tài khoản. Quyền xem dựa trên mã khóa ngẫu nhiên trao cho từng bên.
"""
from __future__ import annotations

import json
import os
import secrets
import tempfile
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Mapping

from . import bao_gia

KHO = Path(os.environ.get("BAN_LE_KHO") or Path(tempfile.gettempdir()) / "yeu_cau_ban_le.json")
TOI_DA, TRA_LOI_TOI_DA = 200, 20
GOM = ["vai", "phu_lieu", "giao_hang"]  # giá của xưởng đã gồm những gì, ngoài công may
TIEN_DO = ["Đã nhận đơn", "Đang cắt", "Đang may", "Đã giao"]
KENH = ["Gọi điện", "Nhắn tin", "Tới xưởng"]  # đơn xưởng nhập giùm thì khách tới bằng đường nào
KHONG_LAM = -1  # giá trị của "chon" khi khách không đặt xưởng nào
_khoa = threading.RLock()
_nen, _dang_xep = ThreadPoolExecutor(2), set()  # xếp nền cho các yêu cầu mới gửi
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


def _hang_dat(d: Mapping[str, Any]) -> dict[str, Any]:
    """Phần hàng đặt của một yêu cầu: mẫu, số cái, vải, hạn, lời dặn. Số mét để trống chờ máy chủ xếp nền, không lấy số trang gửi lên."""
    don = d.get("don") if isinstance(d.get("don"), dict) else {}
    de, v = bao_gia.de_theo_don(don), bao_gia.chon_vai(don)
    rap = next((r for r in bao_gia.rap_co_san() if r["ma"] == don.get("rap")), None)
    return {"ghi_chu": _chu(don, "ghi_chu", "ghi chú", 300, can=False), "ten_rap": rap["ten"] if rap else _chu(don, "ten_rap", "tên mẫu", 80), "loai": rap["loai"] if rap else "rieng",
            "vai": v["ma"], "ten_vai": v["ten"], "kho_vai_mm": v["kho_vai_mm"], "gia_vai": v["gia_vai"], "can_trong_ngay": bao_gia.so(don, "so_ngay"), "co_chieu": v["co_chieu"],
            "so_cai": sum(de["order"].values()), "met": None, "met_mua": None, "tien_vai": None, "vai_moi_cai": None, "de": de}


def _them(yc: dict[str, Any]) -> dict[str, Any]:
    """Cất một yêu cầu mới rồi xếp nền."""
    yc = {"ma": secrets.token_hex(3).upper(), "khoa": secrets.token_urlsafe(16), "luc": time.time(), **yc, "tra_loi": [], "chon": None, "tien_do": None}
    with _khoa:
        tat = _doc()
        if len(tat) >= TOI_DA:
            raise Loi("Hộp yêu cầu của bản thử đã đầy")
        tat[yc["ma"]] = yc
        _ghi(tat)
    xep_nen(yc)
    return yc


def gui(d: Mapping[str, Any], mau: bool = False) -> dict[str, str]:
    """Khách gửi yêu cầu. Trả lời ngay, xếp vải sau."""
    if d.get("dong_y") is not True:
        raise Loi("Bạn cần đồng ý cho xưởng được chọn xem liên hệ")
    yc = _them({"ten": _chu(d, "ten", "tên", 60), "lien_he": _chu(d, "lien_he", "số điện thoại hoặc email", 80), **_hang_dat(d), "mau": mau})
    return {"ma": yc["ma"], "khoa": yc["khoa"]}


# ---------- Đơn xưởng nhập giùm khách ----------
def _cua_nhap(tat: dict[str, dict[str, Any]], d: Mapping[str, Any]) -> dict[str, Any]:
    """Đơn do chính xưởng này nhập. Khách tới thẳng một xưởng, nên xưởng khác không xem hay sửa được."""
    yc = _lay(tat, d.get("ma"))
    if not _khoa_nhap_dung(yc, d):
        raise Loi("Bạn không có quyền với đơn này")
    return yc


def _khoa_nhap_dung(yc: Mapping[str, Any], d: Mapping[str, Any]) -> bool:
    return bool(yc.get("khoa_nhap")) and isinstance(d.get("khoa_nhap"), str) and secrets.compare_digest(d["khoa_nhap"].encode(), yc["khoa_nhap"].encode())


def nhap_don(d: Mapping[str, Any]) -> dict[str, str]:
    """Xưởng nhập đơn cho khách gọi điện, nhắn tin hay tới tận nơi; gửi kèm `ma` và `khoa_nhap` thì là sửa đơn cũ. Đổi hàng thì khách phải đồng ý lại.

    Trả về khóa cho xưởng, và `khoa` để làm link cho khách xem báo giá.
    """
    if d.get("kenh") not in KENH:
        raise Loi("Bạn chọn giúp khách tới bằng đường nào")
    don = d.get("don") if isinstance(d.get("don"), dict) else {}
    moi = {"ten": _chu(d, "ten", "tên khách", 60), "lien_he": _chu(d, "lien_he", "liên hệ", 80, can=False), "kenh": d["kenh"], **_hang_dat(d),
           "don": {k: don.get(k) for k in ("rap", "so_luong", "vai", "co_chieu", "so_ngay", "ghi_chu")}}  # giữ lại để mở ra sửa
    if d.get("ma") is None:
        yc = _them({**moi, "mau": False, "khoa_nhap": secrets.token_urlsafe(16)})
    else:
        with _khoa:
            tat = _doc()
            yc = _cua_nhap(tat, d)
            if yc["tien_do"] not in (None, TIEN_DO[0]):
                raise Loi("Đơn đã cắt rồi nên không sửa được nữa")
            hang = lambda y: (y["don"]["rap"], y["de"]["order"], y["vai"], y["kho_vai_mm"], y["co_chieu"])
            if hang(yc) != hang(moi):  # đổi hàng thì khách phải đồng ý lại
                moi |= {"chon": None, "tien_do": None}
            elif yc["met"] is not None:  # chỉ sửa tên, hạn, lời dặn: khỏi xếp lại
                moi |= {"met": yc["met"], **bao_gia.tien_vai(yc["met"], moi["so_cai"], moi["gia_vai"])}
            yc |= {**moi, "lan": yc.get("lan", 0) + 1}
            _ghi(tat)
        if yc["met"] is None:
            xep_nen(yc)
    return {k: yc[k] for k in ("ma", "khoa", "khoa_nhap")}


def don_nhap(d: Mapping[str, Any]) -> dict[str, Any]:
    """Các đơn xưởng đã nhập, theo danh sách mã và khóa mà trình duyệt của xưởng giữ. Đơn không còn hoặc sai khóa thì bỏ qua."""
    ds = d.get("don")
    if not isinstance(ds, list) or len(ds) > TOI_DA or not all(isinstance(x, dict) for x in ds):
        raise Loi("Yêu cầu không hợp lệ")
    with _khoa:
        tat = _doc()
    co = [tat[x["ma"]] for x in ds if isinstance(x.get("ma"), str) and x["ma"] in tat and _khoa_nhap_dung(tat[x["ma"]], x)]
    return {"yeu_cau": [{**_cho_xuong(y), **{k: y[k] for k in ("ten", "lien_he", "kenh", "don", "khoa")}} for y in co]}


def khach_quyet(d: Mapping[str, Any]) -> dict[str, bool]:
    """Khách trả lời qua điện thoại hay tin nhắn, xưởng ghi lại: đồng ý giá đã báo, hoặc không làm."""
    if not isinstance(d.get("dong_y"), bool):
        raise Loi("Yêu cầu không hợp lệ")
    with _khoa:
        tat = _doc()
        yc = _cua_nhap(tat, d)
        if not yc["tra_loi"]:
            raise Loi("Bạn báo giá trước rồi mới ghi khách đồng ý hay không")
        if yc["tien_do"] not in (None, TIEN_DO[0]):
            raise Loi("Đơn đã cắt rồi nên không đổi được nữa")
        yc["chon"], yc["tien_do"] = (0, TIEN_DO[0]) if d["dong_y"] else (KHONG_LAM, None)
        _ghi(tat)
    return {"dong_y": d["dong_y"]}


def xoa_nhap(d: Mapping[str, Any]) -> dict[str, bool]:
    """Xưởng xóa hẳn một đơn mình nhập, gồm cả tên và liên hệ của khách."""
    with _khoa:
        tat = _doc()
        del tat[_cua_nhap(tat, d)["ma"]]
        _ghi(tat)
    return {"da_xoa": True}


# ---------- Đơn mẫu ----------


DON_MAU = (("quan", "kaki", 120, 21, "Thêu logo nhỏ ở túi sau"), ("ao_khoac", "ni", 60, None, "Cần thêm túi trong"), ("tui", "du", 100, 7, "Gấp, giao trong tuần"))  # loại mẫu, vải, số cái, cần trong mấy ngày, lời dặn


def don_mau(_d: Mapping[str, Any] | None = None) -> dict[str, int]:
    """Thêm vài đơn mẫu để xưởng tập báo giá khi chưa có khách. Đã có đơn mẫu thì không thêm nữa."""
    with _khoa:
        if any(y.get("mau") for y in _doc().values()):
            return {"them": 0}
        vai, n = bao_gia.loai_vai(), 0
        for loai, ma_vai, tong, ngay, dan in DON_MAU:
            rap = next((r for r in bao_gia.rap_co_san() if r["loai"] == loai), None)
            if rap is None:
                continue
            v, co = min(vai, key=lambda v: (v["ma"] != ma_vai, loai not in v["hop_voi"])), rap["co"]  # xưởng tắt loại đó thì lấy loại khác hợp mẫu
            sl = {c: tong // len(co) + (i < tong % len(co)) for i, c in enumerate(co)}
            n += 1
            gui({"ten": f"Khách mẫu {n}", "lien_he": "số giả để thử, không gọi được", "dong_y": True, "don": {"rap": rap["ma"], "so_luong": sl, "vai": v["ma"], "so_ngay": ngay, "ghi_chu": dan}}, mau=True)
    return {"them": n}


def xoa_mau(_d: Mapping[str, Any] | None = None) -> dict[str, bool]:
    """Xóa mọi đơn mẫu, không đụng đơn của khách."""
    with _khoa:
        _ghi({m: y for m, y in _doc().items() if not y.get("mau")})
    return {"da_xoa": True}


def khach_mau(d: Mapping[str, Any]) -> dict[str, Any]:
    """Xưởng đóng vai khách trên đơn mẫu để xem bước sau: khách chọn mình, hoặc chọn một xưởng khác. Đơn thật thì từ chối."""
    with _khoa:
        tat = _doc()
        yc = _lay(tat, d.get("ma"))
        i = _cua_xuong(yc, d.get("khoa_xuong"))
        if not yc.get("mau") or i is None or yc["chon"] is not None:
            raise Loi("Chỉ thử được trên đơn mẫu bạn đã báo giá")
        if d.get("chon_ban") is not True:
            yc["tra_loi"].append({**yc["tra_loi"][i], "khoa": secrets.token_urlsafe(16), "ten_xuong": "Xưởng khác (mẫu)"})
            i = len(yc["tra_loi"]) - 1
        yc["chon"], yc["tien_do"] = i, TIEN_DO[0]
        _ghi(tat)
    return lien_he(d)


def xep_nen(yc: Mapping[str, Any]) -> None:
    """Xếp thật một yêu cầu ở luồng nền rồi ghi số mét vào kho. Yêu cầu đang xếp thì thôi."""
    ma = yc["ma"]
    with _khoa:
        if ma in _dang_xep:
            return
        _dang_xep.add(ma)

    def lam() -> None:
        try:
            kq = bao_gia.xep(yc["de"], yc["co_chieu"])
            with _khoa:
                tat = _doc()
                if ma in tat and tat[ma].get("lan") == yc.get("lan"):  # trong lúc xếp đơn có thể đã bị xóa, hoặc sửa: khi đó bỏ số cũ, lần mở danh sách sau xếp lại
                    tat[ma] |= {"met": kq["met"], **bao_gia.tien_vai(kq["met"], kq["so_cai"], yc["gia_vai"])}
                    _ghi(tat)
        except Exception as e:  # lần mở danh sách sau sẽ thử lại
            sys.stderr.write(f"xếp nền {ma} lỗi: {e!r}\n")
        finally:
            with _khoa:
                _dang_xep.discard(ma)
    _nen.submit(lam)


def _lay(tat: dict[str, dict[str, Any]], ma: Any) -> dict[str, Any]:
    if not isinstance(ma, str) or ma not in tat:
        raise Loi("Không tìm thấy yêu cầu này, có thể khách đã xóa")
    return tat[ma]


def _cua_khach(tat: dict[str, dict[str, Any]], d: Mapping[str, Any]) -> dict[str, Any]:
    yc = _lay(tat, d.get("ma"))
    if not isinstance(d.get("khoa"), str) or not secrets.compare_digest(d["khoa"].encode(), yc["khoa"].encode()):
        raise Loi("Bạn không có quyền xem yêu cầu này")
    return yc


def _cho_xuong(y: Mapping[str, Any]) -> dict[str, Any]:
    """Một yêu cầu như xưởng thấy: không có tên, liên hệ hay khóa. Chưa có số mét thì xếp lại."""
    if y["met"] is None and y["chon"] != KHONG_LAM and (y["chon"] is None or y.get("khoa_nhap")):
        xep_nen(y)
    an = {"khoa", "khoa_nhap", "ten", "lien_he", "de", "don", "tra_loi", "chon", "tien_do"}
    return {**{k: v for k, v in y.items() if k not in an}, "so_luong": y["de"]["order"], "hinh": bao_gia.hinh_rap(y["de"]), "so_tra_loi": len(y["tra_loi"]), "da_chon": y["chon"] is not None}


def danh_sach() -> list[dict[str, Any]]:
    """Danh sách cho mọi xưởng xem. Đơn một xưởng tự nhập là khách riêng của họ nên không nằm ở đây."""
    with _khoa:
        tat = _doc()
    return [_cho_xuong(y) for y in sorted(tat.values(), key=lambda y: -y["luc"]) if not y.get("khoa_nhap")]


def _cua_xuong(yc: Mapping[str, Any], khoa: Any) -> int | None:
    """Vị trí báo giá của xưởng giữ `khoa`."""
    return next((i for i, t in enumerate(yc["tra_loi"]) if isinstance(khoa, str) and secrets.compare_digest(khoa.encode(), t["khoa"].encode())), None)


def tra_loi(d: Mapping[str, Any]) -> dict[str, str]:
    """Xưởng báo giá cho một yêu cầu, hoặc sửa báo giá cũ nếu gửi kèm `khoa_xuong`. Trả về khóa để xưởng xem mình có được chọn không."""
    gia, ngay, gom = d.get("gia_moi_cai"), d.get("so_ngay"), d.get("gom", [])
    if isinstance(gia, bool) or not isinstance(gia, (int, float)) or not 1000 <= gia <= 50_000_000:
        raise Loi("Giá mỗi cái phải từ 1.000 đ")
    if isinstance(ngay, bool) or not isinstance(ngay, int) or not 1 <= ngay <= 365:
        raise Loi("Số ngày phải từ 1 đến 365")
    if not isinstance(gom, list) or not all(g in GOM for g in gom):
        raise Loi("Yêu cầu không hợp lệ")
    moi = {"khoa": secrets.token_urlsafe(16), "ten_xuong": _chu(d, "ten_xuong", "tên xưởng", 60), "gia_moi_cai": round(gia), "so_ngay": ngay, "gom": [g for g in GOM if g in gom],
           "loi_nhan": _chu(d, "loi_nhan", "lời nhắn", 300, can=False), "luc": time.time()}
    with _khoa:
        tat = _doc()
        yc = _lay(tat, d.get("ma"))
        if yc.get("khoa_nhap") and not _khoa_nhap_dung(yc, d):
            raise Loi("Bạn không có quyền với đơn này")
        if yc["chon"] == KHONG_LAM:  # khách chê giá, xưởng báo lại
            yc["chon"] = None
        if yc["chon"] is not None:
            raise Loi("Khách đã chọn xưởng cho yêu cầu này")
        if (i := 0 if yc.get("khoa_nhap") and yc["tra_loi"] else _cua_xuong(yc, d.get("khoa_xuong"))) is not None:
            moi["khoa"] = yc["tra_loi"][i]["khoa"]
            yc["tra_loi"][i] = moi
        elif len(yc["tra_loi"]) >= TRA_LOI_TOI_DA:
            raise Loi("Yêu cầu này đã đủ báo giá")
        else:
            yc["tra_loi"].append(moi)
        _ghi(tat)
    return {"khoa_xuong": moi["khoa"]}


def cua_toi(d: Mapping[str, Any]) -> dict[str, Any]:
    """Khách xem các báo giá đã nhận, rẻ nhất trước."""
    with _khoa:
        yc = _cua_khach(_doc(), d)
    ds = [{"stt": i, **{k: v for k, v in t.items() if k != "khoa"}, "duoc_chon": yc["chon"] == i} for i, t in enumerate(yc["tra_loi"])]
    return {**{k: yc[k] for k in ("ma", "ten_rap", "ten_vai", "so_cai", "can_trong_ngay", "tien_do")}, "tra_loi": sorted(ds, key=lambda t: t["gia_moi_cai"]), "da_chon": yc["chon"] not in (None, KHONG_LAM), "xuong_nhap": bool(yc.get("khoa_nhap"))}


def chon(d: Mapping[str, Any]) -> dict[str, Any]:
    """Khách chọn một xưởng; từ lúc này xưởng đó xem được liên hệ."""
    with _khoa:
        tat = _doc()
        yc, i = _cua_khach(tat, d), d.get("stt")
        if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(yc["tra_loi"]):
            raise Loi("Không tìm thấy báo giá này")
        if yc["chon"] not in (None, KHONG_LAM):
            raise Loi("Bạn đã chọn xưởng cho yêu cầu này rồi")
        yc["chon"], yc["tien_do"] = i, TIEN_DO[0]
        _ghi(tat)
    return cua_toi(d)


def xoa(d: Mapping[str, Any]) -> dict[str, bool]:
    """Khách xóa hẳn yêu cầu cùng tên và liên hệ. Đơn do xưởng nhập là sổ của xưởng nên xưởng xóa."""
    with _khoa:
        tat = _doc()
        yc = _cua_khach(tat, d)
        if yc.get("khoa_nhap"):
            raise Loi("Đơn này do xưởng nhập, bạn nhờ xưởng xóa giúp")
        del tat[yc["ma"]]
        _ghi(tat)
    return {"da_xoa": True}


def lien_he(d: Mapping[str, Any]) -> dict[str, Any]:
    """Xưởng hỏi kết quả báo giá của mình. Chỉ xưởng được chọn mới nhận tên và liên hệ của khách."""
    with _khoa:
        yc = _lay(_doc(), d.get("ma"))
    i = _cua_xuong(yc, d.get("khoa_xuong"))
    if i is None:
        raise Loi("Xưởng chưa báo giá cho yêu cầu này")
    bao = {k: v for k, v in yc["tra_loi"][i].items() if k != "khoa"}
    if yc["chon"] is None:
        return {"trang_thai": "cho", "bao": bao}
    return {"trang_thai": "duoc_chon", "bao": bao, "ten": yc["ten"], "lien_he": yc["lien_he"], "tien_do": yc["tien_do"], "cac_buoc": TIEN_DO} if yc["chon"] == i else {"trang_thai": "khong_chon", "bao": bao}


def bao_tien_do(d: Mapping[str, Any]) -> dict[str, Any]:
    """Xưởng được chọn báo đơn đang tới bước nào, khách thấy ở trang của mình."""
    if d.get("tien_do") not in TIEN_DO:
        raise Loi("Yêu cầu không hợp lệ")
    with _khoa:
        tat = _doc()
        yc = _lay(tat, d.get("ma"))
        if yc["chon"] is None or _cua_xuong(yc, d.get("khoa_xuong")) != yc["chon"]:
            raise Loi("Chỉ xưởng được khách chọn mới báo tiến độ được")
        yc["tien_do"] = d["tien_do"]
        _ghi(tat)
    return lien_he(d)


def file_de(ma: str) -> dict[str, Any]:
    """File đề của một yêu cầu, để xưởng mở bằng công cụ xếp chính."""
    with _khoa:
        return _lay(_doc(), ma)["de"]
