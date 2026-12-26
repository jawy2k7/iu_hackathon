"""Bước 12: Máy chủ Web tương tác (ThreadingHTTPServer thuần stdlib) + API sửa tay/kiểm khe/xuất file/ERP.

Khởi chạy:
    uv run python -m web --port 8765

Dùng trong test tự động:
    server = tao_server(host="127.0.0.1", port=0)
"""
from __future__ import annotations

import base64
import dataclasses
import html
import importlib
import json
import math
import re
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import uuid
from collections import Counter, OrderedDict
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import ezdxf

from giac import cau_hinh as cau_hinh_mod
from giac import vong_lap as vong_lap_mod
from giac import xuat as xuat_mod
from giac.cau_hinh import CauHinh
from giac.doc_de import HUONG, KHE_CHAM, DeThi, LoiDe, de_xuat_gioi_han, doc_de, goi_y_ty_le, ket_qua_nop, lop_va_ban
from giac.doc_rap import ChiTiet, doc_rap, doc_rap_kem_rul, tach_rap_theo_ma_vai
from giac.erp import (
    canh_bao_quy_tac_chua_ap_dung,
    chay_pre_costing,
    doc_don_erp,
    doc_quy_tac_mo_rong,
    doi_chung_shadow_mode,
    goc_theo_chi_tiet,
    kiem_so_do_chi_tiet,
    xuat_bao_gia_erp,
)
from giac.giac import SoDo, ViTri, dinh_dat, hinh_theo_ma
from giac.hinh_hoc import dien_tich as dien_tich_hinh, doi, trong_tam, xoay
from giac.ke_hoach import KeHoach, cac_ke_hoach, chon_ke_hoach
from giac.kiem_tra import kiem_so_do, kiem_tra
from giac.quy_tac import ap_dung_do_co, giac_co_quy_tac, goc_cho_phep
from giac.rap_mau import tao_rap_mau, tao_rap_mau_san_xuat
from giac.ty_le import TyLe, dien_tich
from giac.vong_lap import KhongXepVua, toi_uu

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = (WEB_DIR / "static").resolve()
PROJECT_DIR = WEB_DIR.parent  # giac_so_do/
DE_CO_SAN_DIR = PROJECT_DIR / "du_lieu_de"  # các file đề .json để web mở sẵn; không có thư mục này thì chỉ chọn file tay
GD3_DXF_DIR = (PROJECT_DIR / "ket_qua" / "gd3" / "dxf").resolve()
CACHE_WEB_DIR = (PROJECT_DIR / "ket_qua" / "cache_web").resolve()

MAX_BODY_BYTES = 32 * 1024 * 1024  # 32 MB
MAX_SESSIONS = 64
SO_PHUONG_AN = 4  # đề đòi ít nhất 3 phương án
BAN_DE_TOI_DA = 10_000  # nhiều bàn hơn thì chỉ có thể do nhập nhầm, và bảng kế hoạch không hiện nổi
CO_DE_TOI_DA = 30  # số cỡ nhiều nhất của file đề
GIAY_SUA_SO_DO = (0.2, 60.0)  # giới hạn `giay` của pin-renest / optimize-marker
KHE_DE_TOI_DA = 20.0  # mm, bằng mức lớn nhất lõi `nest so-do` nhận
GIAY_PARETO = (0.2, 15.0)  # giới hạn `giay_moi_muc_tieu` của pareto

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml; charset=utf-8",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}


class LoiYeuCau(Exception):
    """Lỗi có mã HTTP rõ ràng (400 / 403 / 404 / 422) để trả JSON sạch cho client."""

    def __init__(self, thong_bao: str, status: int = HTTPStatus.BAD_REQUEST) -> None:
        super().__init__(thong_bao)
        self.thong_bao = thong_bao
        self.status = int(status)


@dataclass
class PhienLamViec:
    """Trạng thái một phiên chia đơn & giác sơ đồ lưu trong bộ nhớ (LRU)."""

    session_id: str
    ten_rap: str
    rap_cat: dict[str, list[ChiTiet]]
    cfg_goc: CauHinh
    cfg_chay: CauHinh
    uu_tien: str
    ke_hoach: KeHoach
    da_giac: dict[TyLe, SoDo]
    ds_ty_le: list[TyLe]
    so_do_goc: dict[TyLe, SoDo]
    quy_tac_mo_rong: dict[str, Any] = dataclasses.field(default_factory=dict)
    ma_vai_co_san: list[str] = dataclasses.field(default_factory=list)
    thong_tin_de: dict[str, Any] | None = None  # chỉ có khi nhập bằng file đề chung kết
    cac_phuong_an: list[KeHoach] = dataclasses.field(default_factory=list)  # của file đề, hiệu suất cao nhất đứng đầu
    lock: threading.Lock = dataclasses.field(default_factory=threading.Lock, repr=False, compare=False)


class KhoPhien:
    """Bộ nhớ LRU an toàn đa luồng lưu các phiên đang thao tác trên giao diện Web."""

    def __init__(self, gioi_han: int = MAX_SESSIONS) -> None:
        self._gioi_han = max(1, gioi_han)
        self._lock = threading.Lock()
        self._du_lieu: OrderedDict[str, PhienLamViec] = OrderedDict()

    def luu(self, phien: PhienLamViec) -> None:
        with self._lock:
            self._du_lieu[phien.session_id] = phien
            self._du_lieu.move_to_end(phien.session_id)
            while len(self._du_lieu) > self._gioi_han:
                self._du_lieu.popitem(last=False)

    def lay(self, session_id: str) -> PhienLamViec | None:
        with self._lock:
            phien = self._du_lieu.get(session_id)
            if phien is not None:
                self._du_lieu.move_to_end(session_id)
            return phien


def _quet_sizes_dxf(path: Path) -> list[str]:
    """Đọc nhanh danh sách nhãn Size có trong file DXF AAMA để gợi ý trên UI."""
    try:
        doc = ezdxf.readfile(str(path))
    except Exception:
        return []
    sizes: list[str] = []
    for khoi in doc.blocks:
        if khoi.name.startswith("*"):
            continue
        for e in khoi.query("TEXT"):
            txt = e.dxf.text.strip()
            if txt.lower().startswith("size:"):
                s = txt.split(":", 1)[1].strip()
                if s and s not in sizes:
                    sizes.append(s)
        for e in khoi.query("MTEXT"):
            for line in e.plain_text().splitlines():
                line = line.strip()
                if line.lower().startswith("size:"):
                    s = line.split(":", 1)[1].strip()
                    if s and s not in sizes:
                        sizes.append(s)
    return sizes


def liet_ke_presets() -> list[dict[str, Any]]:
    """Liệt kê rập áo thun mẫu và quét động các file `.dxf` trong `ket_qua/gd3/dxf/` nếu tồn tại."""
    presets: list[dict[str, Any]] = [
        {
            "id": "rap_mau",
            "ten": "Rập áo thun mẫu (T-shirt chuẩn AAMA)",
            "mo_ta": "Thân trước, thân sau, tay trái/phải, viền cổ — hỗ trợ linh hoạt 1–12 size",
            "loai": "builtin",
            "sizes_goi_y": ["S", "M", "L", "XL"],
        },
        {
            "id": "rap_mau_sx",
            "ten": "Rập sản xuất mẫu (đa mã vải CHINH / LOT / KEO)",
            "mo_ta": "Thân vẽ nửa + đường gập, dấu bấm chữ V, dấu dùi, đường may/nội bộ; vải chính, lót và keo",
            "loai": "builtin",
            "sizes_goi_y": ["S", "M", "L", "XL"],
        },
    ]
    if GD3_DXF_DIR.is_dir():
        for p in sorted(GD3_DXF_DIR.glob("*.dxf")):
            if not p.is_file():
                continue
            presets.append({
                "id": f"gd3/{p.name}",
                "ten": f"DXF xưởng — {p.stem}",
                "mo_ta": f"File ket_qua/gd3/dxf/{p.name}",
                "loai": "gd3",
                "sizes_goi_y": _quet_sizes_dxf(p),
            })
    return presets


def _doc_rap_tu_yeu_cau(payload: Mapping[str, Any], cfg: CauHinh) -> tuple[dict[str, list[ChiTiet]], str]:
    """Đọc bộ rập từ `dxf_text`, `dxf_base64`, hoặc `preset` (`rap_mau` / `gd3/<file>.dxf`).

    Hỗ trợ thêm `rul_text` / `rul_base64` (nhảy size .rul), `ma_vai` (lọc mã vải),
    `tu_sua_tu_cat` (tự sửa tự cắt phình ra ngoài) và `mo_doi_fold`.
    """
    raw_ti_le = payload.get("ti_le", 1.0)
    if raw_ti_le is None:
        ti_le = 1.0
    elif isinstance(raw_ti_le, (int, float)) and not isinstance(raw_ti_le, bool) and math.isfinite(float(raw_ti_le)) and float(raw_ti_le) > 0:
        ti_le = float(raw_ti_le)
    else:
        raise LoiYeuCau(f"Hệ số đơn vị 'ti_le' không hợp lệ: {raw_ti_le!r}")

    tu_sua = payload.get("tu_sua_tu_cat", False)
    if not isinstance(tu_sua, bool):
        raise LoiYeuCau("Trường 'tu_sua_tu_cat' phải là boolean (true/false)")
    mo_doi = payload.get("mo_doi_fold", True)
    if not isinstance(mo_doi, bool):
        raise LoiYeuCau("Trường 'mo_doi_fold' phải là boolean (true/false)")

    dxf_text = payload.get("dxf_text")
    dxf_b64 = payload.get("dxf_base64")
    rul_text = payload.get("rul_text")
    rul_b64 = payload.get("rul_base64")
    preset = payload.get("preset")
    raw_ma_vai = payload.get("ma_vai")
    ma_vai_loc = ""
    if raw_ma_vai is not None:
        if not isinstance(raw_ma_vai, str):
            raise LoiYeuCau("Trường 'ma_vai' phải là chuỗi")
        ma_vai_loc = raw_ma_vai.strip().upper()
        if ma_vai_loc in ("", "ALL", "TAT_CA"):
            ma_vai_loc = ""

    def _doc_file(ten_dxf: str, file_rul: str | None, he_so: float) -> dict[str, list[ChiTiet]]:
        if file_rul is not None:
            rap_doc = doc_rap_kem_rul(
                ten_dxf,
                file_rul,
                cfg.sizes,
                ti_le=he_so,
                dung_sai=cfg.dung_sai_cong,
                tu_sua_tu_cat=tu_sua,
                mo_doi_fold=mo_doi,
            )
        else:
            rap_doc = doc_rap(
                ten_dxf,
                cfg.sizes,
                ti_le=he_so,
                dung_sai=cfg.dung_sai_cong,
                tu_sua_tu_cat=tu_sua,
                mo_doi_fold=mo_doi,
            )
        if ma_vai_loc:
            theo_vai = tach_rap_theo_ma_vai(rap_doc)
            if ma_vai_loc not in theo_vai:
                raise LoiYeuCau(
                    f"Không tìm thấy mã vải '{ma_vai_loc}' trong rập (có sẵn: {sorted(theo_vai)})",
                    HTTPStatus.BAD_REQUEST,
                )
            rap_loc = theo_vai[ma_vai_loc]
            thieu_size = [s for s in cfg.sizes if not rap_loc.get(s)]
            if thieu_size:
                raise LoiYeuCau(
                    f"Mã vải '{ma_vai_loc}' thiếu chi tiết cho các size: {thieu_size}",
                    HTTPStatus.BAD_REQUEST,
                )
            return rap_loc
        return rap_doc

    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            file_rul: str | None = None
            if isinstance(rul_text, str) and rul_text.strip():
                p_rul = tmp_dir / "grading.rul"
                p_rul.write_text(rul_text, encoding="utf-8")
                file_rul = str(p_rul)
            elif isinstance(rul_b64, str) and rul_b64.strip():
                try:
                    raw_r = base64.b64decode(rul_b64.strip(), validate=True)
                except Exception as exc:
                    raise LoiYeuCau(f"Nội dung 'rul_base64' không hợp lệ: {exc}") from exc
                p_rul = tmp_dir / "grading_b64.rul"
                p_rul.write_bytes(raw_r)
                file_rul = str(p_rul)

            if isinstance(dxf_text, str) and dxf_text.strip():
                ten_file = str(tmp_dir / "upload.dxf")
                Path(ten_file).write_text(dxf_text, encoding="utf-8")
                ten_rap = str(payload.get("ten_file") or "DXF tải lên")
                return _doc_file(ten_file, file_rul, ti_le), ten_rap

            if isinstance(dxf_b64, str) and dxf_b64.strip():
                try:
                    raw = base64.b64decode(dxf_b64.strip(), validate=True)
                except Exception as exc:
                    raise LoiYeuCau(f"Nội dung 'dxf_base64' không hợp lệ: {exc}") from exc
                ten_file = str(tmp_dir / "upload_b64.dxf")
                Path(ten_file).write_bytes(raw)
                ten_rap = str(payload.get("ten_file") or "DXF tải lên (base64)")
                return _doc_file(ten_file, file_rul, ti_le), ten_rap

            preset_id = (preset or "rap_mau").strip() if isinstance(preset, str) else "rap_mau"
            if preset_id == "rap_mau":
                ten_file = str(tmp_dir / "rap_mau.dxf")
                tao_rap_mau(ten_file, cfg.sizes)
                return _doc_file(ten_file, file_rul, 1.0), "rap_mau"
            if preset_id == "rap_mau_sx":
                ten_file = str(tmp_dir / "rap_mau_sx.dxf")
                tao_rap_mau_san_xuat(ten_file, cfg.sizes)
                return _doc_file(ten_file, file_rul, 1.0), "rap_mau_sx"

            if preset_id.startswith("gd3/"):
                ten_tep = preset_id[4:]
                if not ten_tep or "/" in ten_tep or "\\" in ten_tep or ".." in ten_tep:
                    raise LoiYeuCau(f"Tên preset không hợp lệ: {preset_id!r}", HTTPStatus.BAD_REQUEST)
                path = (GD3_DXF_DIR / ten_tep).resolve()
                if not path.is_relative_to(GD3_DXF_DIR) or path.suffix.lower() != ".dxf" or not path.is_file():
                    raise LoiYeuCau(f"Không tìm thấy preset '{preset_id}'", HTTPStatus.NOT_FOUND)
                return _doc_file(str(path), file_rul, ti_le), preset_id

            raise LoiYeuCau(f"Preset không hỗ trợ: {preset_id!r}", HTTPStatus.NOT_FOUND)
    except LoiYeuCau:
        raise
    except (ValueError, ezdxf.DXFError, OSError) as exc:
        raise LoiYeuCau(f"Lỗi đọc rập DXF: {exc}", HTTPStatus.BAD_REQUEST) from exc


def _hien_thi_quy_tac_mo_rong(cfg: CauHinh, mo_rong: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Lấy quy tắc mở rộng để vẽ UI/trả API (ưu tiên field trên CauHinh sau merge, fallback `mo_rong`)."""
    mr = mo_rong or {}
    goc_ct_raw = getattr(cfg, "goc_chi_tiet", None) or mr.get("goc_chi_tiet") or {}
    vung_raw = getattr(cfg, "vung_loi_vai", None) or mr.get("vung_loi_vai") or ()
    nhom_raw = getattr(cfg, "nhom_canh_soc", None) or mr.get("nhom_canh_soc") or ()
    return {
        "goc_chi_tiet": {str(k): [float(g) for g in v] for k, v in goc_ct_raw.items()},
        "chu_ky_soc_x": float(getattr(cfg, "chu_ky_soc_x", mr.get("chu_ky_soc_x", 0.0)) or 0.0),
        "chu_ky_soc_y": float(getattr(cfg, "chu_ky_soc_y", mr.get("chu_ky_soc_y", 0.0)) or 0.0),
        "dung_sai_soc": float(getattr(cfg, "dung_sai_soc", mr.get("dung_sai_soc", 1.0)) if getattr(cfg, "dung_sai_soc", None) is not None else mr.get("dung_sai_soc", 1.0)),
        "nhom_canh_soc": [list(n) for n in nhom_raw],
        "vung_loi_vai": [[float(x) for x in v] for v in vung_raw],
    }


GIOI_HAN_DE = {"lop_toi_da": "Số lớp tối đa", "ao_toi_da": "Số bộ tối đa", "dai_toi_da": "Chiều dài bàn cắt"}


def _doc_gioi_han_de(payload: Mapping[str, Any]) -> dict[str, float | int | None]:
    """Ba giới hạn ở mục 3.1 của đề; để trống (thiếu, null hoặc "") là nhờ phần mềm đề xuất."""
    ra: dict[str, float | int | None] = {}
    for khoa, ten in GIOI_HAN_DE.items():
        v = payload.get(khoa)
        if v is None or v == "":
            ra[khoa] = None
            continue
        nguyen = khoa != "dai_toi_da"
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) or v <= 0 or (nguyen and v != int(v)):
            raise LoiYeuCau(f"{ten} phải là số {'nguyên ' if nguyen else ''}dương hoặc để trống, nhận {v!r}")
        ra[khoa] = int(v) if nguyen else float(v)
    return ra


def _doc_khe_de(raw: Any) -> float:
    """Khe tối thiểu (mm) giữa hai chi tiết. Đề cho chạm nhau nên mặc định 0, khi đó dùng `KHE_CHAM` (xem `doc_de`)."""
    if raw is None or raw == "":
        raw = 0
    if not isinstance(raw, (int, float)) or isinstance(raw, bool) or not 0 <= raw <= KHE_DE_TOI_DA:
        raise LoiYeuCau(f"Khe giữa các chi tiết phải từ 0 đến {KHE_DE_TOI_DA:g} mm, nhận {raw!r}")
    return max(float(raw), KHE_CHAM)


def _doc_goc_de(raw: Any, huong: str, de: DeThi) -> dict[str, list[float]]:
    """Góc 0° hoặc 180° người dùng đặt riêng cho từng chi tiết; đề chỉ cho phép ở chế độ Tự do."""
    if not raw:
        return {}
    if huong != "tu_do":
        raise LoiYeuCau("Chỉ chế độ Tự do mới đặt được góc riêng cho từng chi tiết")
    if not isinstance(raw, Mapping):
        raise LoiYeuCau("Trường 'goc_chi_tiet' phải là bảng {tên chi tiết: 0 hoặc 180}")
    co = {c.ten for ds in de.rap.values() for c in ds}
    ra: dict[str, list[float]] = {}
    for ten, goc in raw.items():
        ds = goc if isinstance(goc, list) else [goc]
        if ten not in co:
            raise LoiYeuCau(f"Không có chi tiết '{ten}' trong file đề")
        if not ds or any(isinstance(g, bool) or g not in (0, 180) for g in ds):
            raise LoiYeuCau(f"Chi tiết '{ten}': đề chỉ cho góc 0° hoặc 180°, nhận {goc!r}")
        ra[ten] = [float(g) for g in ds]
    return ra


def _doc_ty_le_de(raw: Any, de: DeThi, bo_nhap: int | None) -> dict[str, int]:
    """Số bộ từng cỡ người dùng chọn cho một sơ đồ (mục 1.3 của đề); chỉ giữ các cỡ có ít nhất một bộ."""
    if not isinstance(raw, Mapping):
        raise LoiYeuCau("Trường 'ty_le' phải là bảng {cỡ: số bộ}")
    for co, n in raw.items():
        if co not in de.rap:
            raise LoiYeuCau(f"File đề không có rập cho cỡ '{co}'")
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            raise LoiYeuCau(f"Số bộ cỡ {co} phải là số nguyên từ 0 trở lên, nhận {n!r}")
    ra = {co: raw[co] for co in de.don_hang if raw.get(co)}
    tran = min(50, bo_nhap or 50)
    if not 0 < sum(ra.values()) <= tran:
        raise LoiYeuCau(f"Tổng số bộ trên sơ đồ phải từ 1 đến {tran}, đang là {sum(ra.values())}")
    return ra


def _yeu_cau_tu_de(payload: Mapping[str, Any]) -> tuple[dict[str, Any], DeThi, dict[str, Any]]:
    """Đổi yêu cầu có file đề thành yêu cầu cùng dạng với đường nhập DXF.

    Trả về (yêu cầu mới, đề đã đọc, giới hạn đã dùng). Khổ vải, đơn hàng và các luật của đề luôn lấy từ file đề,
    kể cả khi trình duyệt gửi giá trị khác. Có `ty_le` thì chỉ giác một sơ đồ gồm đúng số bộ đó, trải một lớp.
    """
    ty_le = None
    bien_khe = _doc_khe_de(payload.get("khe"))
    khe = bien_khe if bien_khe > KHE_CHAM else 0.0
    try:
        de = doc_de(payload["de"])
        nhap = _doc_gioi_han_de(payload)
        if payload.get("ty_le") is None:
            gioi_han = de_xuat_gioi_han(de, nhap["lop_toi_da"], nhap["ao_toi_da"], nhap["dai_toi_da"], khe)
        else:
            ty_le = _doc_ty_le_de(payload["ty_le"], de, nhap["ao_toi_da"])
            de = dataclasses.replace(de, don_hang=ty_le, rap={co: de.rap[co] for co in ty_le})
            gioi_han = {**de_xuat_gioi_han(de, 1, sum(ty_le.values()), nhap["dai_toi_da"], khe), "ban_toi_da": 1}
    except LoiDe as exc:
        raise LoiYeuCau(str(exc)) from exc
    if len(de.don_hang) > CO_DE_TOI_DA:
        raise LoiYeuCau(f"File đề có {len(de.don_hang)} cỡ cần cắt, phần mềm nhận nhiều nhất {CO_DE_TOI_DA} cỡ")
    if gioi_han["ban_toi_da"] > BAN_DE_TOI_DA:
        raise LoiYeuCau(f"Với số lớp và số bộ này, đơn cần khoảng {gioi_han['ban_toi_da']} bàn trải. "
                        "Hãy xem lại số bộ cần cắt, hoặc tăng số lớp và số bộ tối đa")
    if gioi_han["ao_toi_da"] > 50:
        raise LoiYeuCau("Số bộ tối đa trên một sơ đồ không được quá 50")
    huong = payload.get("huong", "moi_bo")
    if huong not in HUONG:
        raise LoiYeuCau(f"Chiều hướng giác phải thuộc {tuple(HUONG)}, nhận {huong!r}")
    giu = {k: payload[k] for k in ("giay_moi_so_do", "so_lan_giac", "song_song_so_do", "giay_nhanh", "luong", "seed",
                                   "dung_uoc_tinh_thong_minh", "dung_column_generation", "ma_don", "khach_hang")
           if k in payload}
    if isinstance(giu.get("so_lan_giac"), int):
        # Cắt đúng số lượng cần ít nhất một sơ đồ cho mỗi cỡ, cộng vài lượt để ghép cỡ
        giu["so_lan_giac"] = max(giu["so_lan_giac"], len(de.don_hang) + 2)
    moi = {
        **giu, **gioi_han,
        "don_hang": de.don_hang, "kho_vai": de.W, "che_do_canh_soi": HUONG[huong],
        "goc_chi_tiet": _doc_goc_de(payload.get("goc_chi_tiet"), huong, de),
        "buoc_lop": 1, "cat_du": 0.0, "dau_ban": 0.0, "uu_tien": "it_vai",
    }
    thong_tin = {
        "huong": huong,
        "bien_khe": bien_khe,
        "gioi_han": {k: {"gia_tri": gioi_han[k], "de_xuat": nhap[k] is None} for k in GIOI_HAN_DE},
        "thieu_chi_tiet": de.thieu,
        "canh_bao": de.canh_bao,
        "ty_le": ty_le,
    }
    return moi, de, thong_tin


def _doc_dau_vao(
    payload: Mapping[str, Any],
) -> tuple[Mapping[str, Any], CauHinh, str, dict[str, list[ChiTiet]], str, dict[str, Any] | None]:
    """Đọc đầu vào của một lần tính, từ file đề chung kết (`de`) hoặc từ rập DXF như trước.

    Trả về (yêu cầu đã chuẩn hóa, cấu hình, mục tiêu, bộ rập, tên rập, thông tin đề hoặc None).
    """
    de, thong_tin = None, None
    if payload.get("de") is not None:
        ten_file = payload.get("ten_file")
        payload, de, thong_tin = _yeu_cau_tu_de(payload)
    try:
        cfg, uu_tien = doc_don_erp(payload) if de is None else doc_don_erp(payload, CO_DE_TOI_DA)
    except ValueError as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc
    cache_an_toan = _chuan_hoa_cache_web(cfg.thu_muc_cache)
    if cache_an_toan != cfg.thu_muc_cache:
        cfg = dataclasses.replace(cfg, thu_muc_cache=cache_an_toan)
    if de is not None:
        # Gán sau `doc_don_erp` vì API chung bắt khe từ 1,0001 mm (luật vòng loại)
        ten_rap = ten_file.strip() if isinstance(ten_file, str) and ten_file.strip() else "de_chung_ket"
        return payload, dataclasses.replace(cfg, bien_khe=thong_tin["bien_khe"]), uu_tien, de.rap, ten_rap, thong_tin
    rap, ten_rap = _doc_rap_tu_yeu_cau(payload, cfg)
    return payload, cfg, uu_tien, rap, ten_rap, None


def _giac_vua_ban(rap: Mapping[str, Sequence[ChiTiet]], r: TyLe, cfg: CauHinh, tu_dai: bool) -> tuple[SoDo | None, CauHinh]:
    """Giác tỷ lệ `r` trong bàn cắt, không vừa thì trả None. Chiều dài bàn do phần mềm tự đề xuất (`tu_dai`) thì được
    tăng gấp đôi tới khi vừa; xếp mọi chi tiết nối đuôi nhau, cách nhau một khe, luôn vừa nên đó là mức dừng.
    Trả về cả cấu hình đã dùng."""
    tran = sum(n * c.so_luong * (max(x for x, _ in c.hinh) + cfg.bien_khe) for n, co in zip(r, cfg.sizes) for c in rap[co])
    while True:
        sd = giac_co_quy_tac(rap, r, cfg)
        if sd.vi_tri and sd.dai <= cfg.dai_toi_da:
            return sd, cfg
        if not tu_dai or cfg.dai_toi_da > tran:
            return None, cfg
        cfg = dataclasses.replace(cfg, dai_toi_da=2 * cfg.dai_toi_da)


def _toi_uu_de(
    rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh, uu_tien: str, gioi_han: Mapping[str, dict[str, Any]],
    ty_le: Mapping[str, int] | None = None,
) -> tuple[Any, CauHinh]:
    """`toi_uu` cho file đề: sơ đồ không vừa bàn thì tự bớt số bộ, vì một đơn lỗi bị xếp dưới mọi đơn kém khít.

    Bớt số bộ không bao giờ phạm giới hạn: số bộ người dùng nhập là số nhiều nhất. Mỗi lần bớt phải tính lại số lớp
    (chỉ khi tự đề xuất) và số bàn, nếu không sức chứa tụt dưới đơn hàng. Có `ty_le` thì số bộ do người dùng chọn:
    giác đúng một sơ đồ đó, không bớt. Vẫn không ra kế hoạch thì cho mỗi cỡ thêm một sơ đồ một bộ và nới số bàn: xếp
    vừa bàn là chắc chắn cắt đủ đơn. Không nới sẵn từ đầu để đơn bình thường vẫn chọn kế hoạch như cũ.
    Trả về cả cấu hình đã dùng.
    """
    tu_dai = gioi_han["dai_toi_da"]["de_xuat"]
    if ty_le:
        r = tuple(ty_le[co] for co in cfg.sizes)
        sd, cfg = _giac_vua_ban(rap, r, cfg, tu_dai)
        if sd is None:
            raise LoiYeuCau(f"{sum(r)} bộ này không xếp vừa bàn cắt {cfg.dai_toi_da:g} mm. Hãy bớt số bộ, tăng chiều dài "
                            "bàn cắt hoặc số giây mỗi sơ đồ")
        return ({r: (1, 1)}, {r: sd}, True), cfg
    lop_nhap = None if gioi_han["lop_toi_da"]["de_xuat"] else cfg.lop_toi_da
    da_giac: dict[TyLe, SoDo] = {}
    while True:
        try:
            ke_hoach, da_giac, xong = toi_uu(rap, cfg, uu_tien, in_ra=lambda _s: None)
            if ke_hoach:
                return (ke_hoach, da_giac, xong), cfg
            break
        except KhongXepVua:
            if cfg.ao_toi_da == 1:
                break
            bo = int(cfg.ao_toi_da * 0.8)
            lop, ban = lop_va_ban(cfg.don_hang, bo, lop_nhap)
            cfg = dataclasses.replace(cfg, ao_toi_da=bo, lop_toi_da=lop, ban_toi_da=ban)
        except TimeoutError:  # bộ chọn kế hoạch hết giờ, thường do máy đang tải nặng
            break

    for co in cfg.sizes:
        r = tuple(int(co == x) for x in cfg.sizes)
        sd = da_giac.get(r)
        if sd is None or not sd.vi_tri or sd.dai > cfg.dai_toi_da:
            sd, cfg = _giac_vua_ban(rap, r, cfg, tu_dai)
        if sd is None:
            raise LoiYeuCau(f"Một bộ cỡ {co} không xếp vừa bàn cắt {cfg.dai_toi_da:g} mm. Hãy tăng chiều dài bàn cắt "
                            "hoặc số giây mỗi sơ đồ")
        da_giac[r] = sd
    cfg = dataclasses.replace(cfg, ban_toi_da=max(cfg.ban_toi_da, sum(-(-n // cfg.lop_toi_da) for n in cfg.don_hang.values())))
    dai = {r: sd.dai for r, sd in da_giac.items() if sd.vi_tri and sd.dai <= cfg.dai_toi_da}
    return (chon_ke_hoach(dai, cfg, uu_tien), da_giac, False), cfg


def _cac_phuong_an(rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh, ke_hoach: KeHoach,
                   da_giac: dict[TyLe, SoDo]) -> list[KeHoach]:
    """`ke_hoach` và các phương án khác ghép từ những sơ đồ đã giác, hiệu suất cao nhất đứng đầu; phương án nào cũng đã
    qua bộ kiểm. Đơn quá ít sơ đồ để ghép đủ 3 phương án thì giác thêm sơ đồ một bộ của từng cỡ, thêm vào `da_giac`."""
    def ghep() -> list[KeHoach]:
        dai = {r: sd.dai for r, sd in da_giac.items() if sd.vi_tri and sd.dai <= cfg.dai_toi_da and not kiem_so_do(rap, sd, cfg)}
        # Kế hoạch chính có lỗi thì vẫn trả về để trang báo lỗi, chỉ không ghép thêm từ nó
        return cac_ke_hoach(dai, cfg, ke_hoach, SO_PHUONG_AN) if all(r in dai for r in ke_hoach) else [ke_hoach]

    ds = ghep()
    if len(ds) < 3:
        cfg_nhanh = dataclasses.replace(cfg, giay_moi_so_do=min(cfg.giay_moi_so_do, 2.0))
        moi = [r for co in cfg.sizes if (r := tuple(int(co == x) for x in cfg.sizes)) not in da_giac]
        for r in moi:
            da_giac[r] = giac_co_quy_tac(rap, r, cfg_nhanh)
        if moi:
            ds = ghep()
    # Sơ đồ ngốn nhiều vải nhất đứng đầu, để mở kết quả ra là thấy ngay sơ đồ chính
    return [dict(sorted(kh.items(), key=lambda m: -m[1][0] * da_giac[m[0]].dai)) for kh in ds]


def _du_ban(cfg: CauHinh, ke_hoach: KeHoach) -> CauHinh:
    """Đề không giới hạn số bàn, nên phương án cần bao nhiêu bàn thì cho bấy nhiêu."""
    return dataclasses.replace(cfg, ban_toi_da=max(cfg.ban_toi_da, sum(ban for _, ban in ke_hoach.values())))


def _tom_tat_phuong_an(phien: PhienLamViec) -> list[dict[str, Any]]:
    """Số liệu để so các phương án của phiên, theo sơ đồ phần mềm đã giác (chưa tính chỉnh tay)."""
    kq = []
    for kh in phien.cac_phuong_an:
        vai = sum(lop * phien.da_giac[r].dai for r, (lop, _) in kh.items())
        chi_tiet = sum(lop * dien_tich(phien.rap_cat, r, phien.cfg_chay) for r, (lop, _) in kh.items())
        kq.append({"so_so_do": len(kh), "so_ban": sum(ban for _, ban in kh.values()), "tong_vai_m": round(vai / 1000, 4),
                   "hieu_suat_pct": round(100 * chi_tiet / (vai * phien.cfg_chay.kho_vai), 4)})
    return kq


def _xu_ly_phuong_an(payload: Mapping[str, Any], kho_phien: KhoPhien) -> dict[str, Any]:
    """Xử lý `POST /api/phuong-an`: mở phương án thứ `so` của một phiên thành phiên riêng, để chỉnh tay phương án này
    không đụng tới phương án kia."""
    goc = kho_phien.lay(str(payload.get("session_id") or ""))
    if goc is None:
        raise LoiYeuCau("Không tìm thấy phiên làm việc (có thể đã hết hạn). Hãy bấm Chạy chia đơn lại.", HTTPStatus.NOT_FOUND)
    so = payload.get("so")
    if not isinstance(so, int) or isinstance(so, bool) or not 0 <= so < len(goc.cac_phuong_an):
        raise LoiYeuCau(f"Phiên này không có phương án số {so!r}", HTTPStatus.NOT_FOUND)
    kh = goc.cac_phuong_an[so]
    with goc.lock:
        da_giac = {**goc.da_giac, **goc.so_do_goc}  # lấy bố cục gốc, không lấy bản người dùng đang sửa ở phương án kia
    cfg = _du_ban(goc.cfg_chay, kh)
    phien = dataclasses.replace(
        goc, session_id=uuid.uuid4().hex, cfg_goc=cfg, cfg_chay=cfg, ke_hoach=kh, da_giac=da_giac, ds_ty_le=list(kh),
        so_do_goc={r: da_giac[r] for r in kh}, lock=threading.Lock())
    erp = xuat_bao_gia_erp(phien.rap_cat, kh, da_giac, cfg, uu_tien=phien.uu_tien,
                           meta={"ten_rap": phien.ten_rap, "session_id": phien.session_id})
    kho_phien.luu(phien)
    return {"session_id": phien.session_id, "erp": erp, "so_do": _dong_goi_phien(phien)}


def _liet_ke_de() -> list[str]:
    """Tên các file đề `.json` nằm ngay trong `DE_CO_SAN_DIR`, số xếp theo giá trị."""
    if not DE_CO_SAN_DIR.is_dir():
        return []
    ten = [f.name for f in DE_CO_SAN_DIR.glob("*.json") if f.is_file()]
    return sorted(ten, key=lambda t: [(0, int(p), "") if p.isdecimal() else (1, 0, p.lower()) for p in re.split(r"(\d+)", t) if p])


def _xu_ly_doc_de(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Xử lý `POST /api/de`: đọc file đề, báo bộ thiếu chi tiết và giới hạn đề xuất, chưa giác."""
    if payload.get("de") is None:
        raise LoiYeuCau("Thiếu nội dung file đề ('de')")
    moi, de, thong_tin = _yeu_cau_tu_de(payload)
    ten = sorted({c.ten for ds in de.rap.values() for c in ds})
    return {
        **thong_tin,
        "W": de.W,
        "don_hang": de.don_hang,
        "tong_san_pham": de.tong_san_pham,
        "so_manh_mot_bo": {co: sum(c.so_luong for c in ds) for co, ds in de.rap.items()},
        "m2_mot_bo": {co: round(de.dien_tich_bo(co) / 1e6, 4) for co in de.rap},
        "met_vai_toi_thieu": round(de.dien_tich_bo_tb() * de.tong_san_pham / de.W / 1000, 2),
        "ten_chi_tiet": ten,
        "ty_le_goi_y": goi_y_ty_le(de.don_hang, min(moi["ao_toi_da"], de.tong_san_pham)),
    }


def _xu_ly_hinh_dau_vao(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Xử lý `POST /api/hinh-dau-vao`: hình các chi tiết đúng như máy chủ đọc được từ file đề hoặc DXF, chưa giác."""
    _, cfg, _, rap, ten_rap, _ = _doc_dau_vao(payload)

    def tron(pts: Sequence[Sequence[float]]) -> list[list[float]]:
        return [[round(float(x), 3), round(float(y), 3)] for x, y in pts]

    return {"ten_rap": ten_rap, "kho_vai": cfg.kho_vai, "co": [{
        "ten": co,
        "dat": cfg.don_hang[co],
        "chi_tiet": [{
            "ten": c.ten,
            "so_luong": c.so_luong,
            "m2": round(dien_tich_hinh(c.hinh) / 1e6, 6),
            "dinh": tron(c.hinh),
            "net": [tron(d) for d in (*c.duong_noi_bo, *c.duong_may, *c.dau_bam_net)],
            "dau": tron((*c.dau_bam, *c.dau_dui)),
        } for c in rap[co]],
    } for co in cfg.sizes]}


def _xu_ly_xuat_de(payload: Mapping[str, Any], kho_phien: KhoPhien) -> tuple[bytes, str]:
    """`POST /api/export-de`: file kết quả JSON theo mục 3.2 của đề, trả về (nội dung, tên file).

    `vi_tri` là vị trí các chi tiết của từng sơ đồ đang hiện trên trang, gồm cả phần sửa tay. Kế hoạch được kiểm lại
    toàn bộ; còn một lỗi cũng không xuất, vì bộ dữ liệu có lỗi bị xếp dưới mọi kết quả kém khít.
    """
    phien = kho_phien.lay(str(payload.get("session_id") or ""))
    if phien is None:
        raise LoiYeuCau("Phiên làm việc không tồn tại hoặc đã hết hạn", HTTPStatus.NOT_FOUND)
    tt = phien.thong_tin_de
    if tt is None or tt["ty_le"]:
        raise LoiYeuCau("Chỉ xuất được file kết quả khi đã lập kế hoạch cho cả đơn của file đề")
    ds = payload.get("vi_tri")
    if not isinstance(ds, list) or len(ds) != len(phien.ds_ty_le):
        raise LoiYeuCau(f"Trường 'vi_tri' phải gồm đủ {len(phien.ds_ty_le)} sơ đồ của phiên")
    da_giac, so_do = {}, []
    for ty_le, vt in zip(phien.ds_ty_le, ds):
        sd, dinh = _dung_so_do_tu_vi_tri(ty_le, vt, phien.rap_cat, phien.cfg_chay)
        if Counter(v.ma for v in sd.vi_tri) != Counter(v.ma for v in phien.so_do_goc[ty_le].vi_tri):
            raise LoiYeuCau("'vi_tri' phải có đủ và đúng các mảnh của sơ đồ trong phiên")
        da_giac[ty_le] = sd
        ct = [(*reversed(v.ma.split("|", 1)), v.goc, d) for v, d in zip(sd.vi_tri, dinh)]
        so_do.append((*phien.ke_hoach[ty_le], ct))
    if loi := kiem_tra(phien.rap_cat, phien.ke_hoach, da_giac, phien.cfg_chay):
        chu = "; ".join(loi[:3])
        for i, ty_le in enumerate(phien.ds_ty_le, 1):
            chu = chu.replace(f"{ty_le}: ", f"Sơ đồ {i}: ")
        raise LoiYeuCau(f"Chưa xuất vì kết quả còn {len(loi)} lỗi. {chu}", HTTPStatus.UNPROCESSABLE_ENTITY)
    try:
        kq = ket_qua_nop(phien.rap_cat, tt["huong"], so_do)
    except LoiDe as exc:
        raise LoiYeuCau(f"Chưa xuất: {exc}", HTTPStatus.UNPROCESSABLE_ENTITY) from exc
    goc = re.sub(r"[^\w-]+", "_", re.sub(r"\.json$", "", phien.ten_rap, flags=re.IGNORECASE)).strip("_") or "de"
    return json.dumps(kq, ensure_ascii=False).encode(), f"ket_qua_{goc}.json"


def _ham_tuy_chon(ten_module: str, ten_ham: str) -> Callable[..., Any] | None:
    """Lấy hàm từ module có thể chưa được tích hợp; thiếu module hoặc thiếu hàm thì trả `None`."""
    try:
        mod = importlib.import_module(ten_module)
    except ModuleNotFoundError as exc:
        if exc.name != ten_module:  # module có thật nhưng thiếu thư viện con: phải báo lỗi, không giấu
            raise
        return None
    return getattr(mod, ten_ham, None)


def _ham_bat_buoc(ten_module: str, ten_ham: str) -> Callable[..., Any]:
    """Như `_ham_tuy_chon` nhưng báo 501 khi bản cài chưa có chức năng."""
    ham = _ham_tuy_chon(ten_module, ten_ham)
    if ham is None:
        raise LoiYeuCau(f"Bản cài này chưa có chức năng '{ten_module}.{ten_ham}'", HTTPStatus.NOT_IMPLEMENTED)
    return ham


def _goi_bo_giac(ham: Callable[..., Any], *args: Any, **kw: Any) -> Any:
    """Gọi bộ giác, đổi lỗi dữ liệu thành 400 và lỗi bộ giải thành 422."""
    try:
        return ham(*args, **kw)
    except (ValueError, TimeoutError) as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc
    except RuntimeError as exc:
        raise LoiYeuCau(f"Lỗi bộ giác nest: {exc}", HTTPStatus.UNPROCESSABLE_ENTITY) from exc


def _doc_giay(payload: Mapping[str, Any], ten: str, thap: float, cao: float) -> float | None:
    """Đọc ngân sách thời gian tùy chọn (giây) trong đoạn `[thap, cao]`; không gửi thì trả `None`."""
    v = payload.get(ten)
    if v is None:
        return None
    if not isinstance(v, (int, float)) or isinstance(v, bool) or not thap <= v <= cao:
        raise LoiYeuCau(f"Trường '{ten}' phải là số trong [{thap:g}, {cao:g}] giây, nhận {v!r}")
    return float(v)


def _doc_chi_so_khoa(raw: Any, so_manh: int) -> list[int]:
    """Kiểm tra danh sách chỉ số mảnh khóa, trả về danh sách tăng dần không trùng."""
    if not isinstance(raw, list):
        raise LoiYeuCau("Trường 'chi_so_khoa' phải là danh sách số nguyên")
    for i in raw:
        if not isinstance(i, int) or isinstance(i, bool):
            raise LoiYeuCau(f"'chi_so_khoa' chỉ nhận số nguyên, nhận {i!r}")
        if not 0 <= i < so_manh:
            raise LoiYeuCau(f"'chi_so_khoa' = {i} ngoài phạm vi [0, {so_manh - 1}]")
    return sorted(set(raw))


def _tim_manh_khoa(cu: Sequence[ViTri], moi: Sequence[ViTri], khoa: Sequence[int]) -> list[int]:
    """Chỉ số mới của các mảnh khóa (bộ giác có thể đổi thứ tự); mảnh khóa bị dời thì báo 422."""
    con_lai = set(range(len(moi)))
    ra: list[int] = []
    for i in khoa:
        a = cu[i]
        trung = [
            k for k in con_lai
            if moi[k].ma == a.ma
            and math.hypot(moi[k].tx - a.tx, moi[k].ty - a.ty) <= 1e-3
            and abs((moi[k].goc - a.goc + 180.0) % 360.0 - 180.0) <= 1e-6
        ]
        if not trung:
            raise LoiYeuCau(
                f"Bộ giác đã làm dời mảnh khóa số {i} ({a.ma}); giữ nguyên sơ đồ cũ",
                HTTPStatus.UNPROCESSABLE_ENTITY,
            )
        j = i if i in trung else trung[0]
        con_lai.discard(j)
        ra.append(j)
    return sorted(ra)


def _phan_tich_so_do(sd: SoDo, hinh: Mapping[str, Any], kho_vai: float) -> dict[str, Any]:
    """Gợi ý điểm nối vải và độ lệch màu theo khổ. Phần nào chưa tính được thì là `None`."""
    kq: dict[str, Any] = {"noi_vai": None, "lech_mau_y": None}
    if not sd.vi_tri or not math.isfinite(sd.dai) or sd.dai <= 0.0:
        return kq
    try:
        noi_vai = _ham_tuy_chon("giac.phan_tich", "tinh_vung_noi_vai")
        if noi_vai is not None:
            kq["noi_vai"] = noi_vai([(vt.ma, dinh_dat(hinh[vt.ma], vt)) for vt in sd.vi_tri], sd.dai, kho_vai)
        lech_mau = _ham_tuy_chon("giac.phan_tich", "kiem_lech_mau_ngang_kho")
        if lech_mau is not None:
            kq["lech_mau_y"] = lech_mau(sd.vi_tri, hinh, kho_vai)
    except Exception as exc:  # phân tích chỉ để tham khảo, không được làm mất sơ đồ hợp lệ
        kq["loi"] = f"Không phân tích được sơ đồ: {exc}"
    return kq


def _dong_goi_so_do(
    idx: int,
    ty_le: TyLe,
    lop: int,
    ban: int,
    sd: SoDo,
    rap_cat: Mapping[str, Sequence[ChiTiet]],
    cfg_chay: CauHinh,
    quy_tac_mo_rong: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Chuyển 1 sơ đồ sang JSON cho trình duyệt vẽ & kéo thả."""
    hinh = hinh_theo_ma(rap_cat)
    kq_kiem = kiem_so_do_chi_tiet(rap_cat, sd, cfg_chay)
    mr = _hien_thi_quy_tac_mo_rong(cfg_chay, quy_tac_mo_rong)
    sl_map = {(co, c.ten): int(c.so_luong) for co, ds in rap_cat.items() for c in ds}
    ds_ct = []
    for i, vt in enumerate(sd.vi_tri):
        ten, size = vt.ma.split("|", 1) if "|" in vt.ma else (vt.ma, "")
        hinh_goc = hinh[vt.ma]
        verts = dinh_dat(hinh_goc, vt)
        ds_ct.append({
            "idx": i,
            "ma": vt.ma,
            "ten": ten,
            "size": size,
            "goc": float(vt.goc),
            "tx": float(vt.tx),
            "ty": float(vt.ty),
            "goc_cho_phep": list(goc_theo_chi_tiet(ten, cfg_chay, mr["goc_chi_tiet"] or None)),
            "xoay_tu_do": (cfg_chay.che_do_canh_soi == "tu_do") and (ten not in mr["goc_chi_tiet"]),
            "so_luong_moi_bo": sl_map.get((size, ten), 1),
            "hinh_goc": [[round(float(x), 6), round(float(y), 6)] for x, y in hinh_goc],
            "vertices": [[round(float(x), 6), round(float(y), 6)] for x, y in verts],
        })

    return {
        "index": idx,
        "ty_le": dict(zip(cfg_chay.sizes, ty_le)),
        "ty_le_tuple": list(ty_le),
        "lop": int(lop),
        "ban": int(ban),
        "dai_mm": round(float(sd.dai), 6) if math.isfinite(sd.dai) else None,
        "hieu_suat": round(float(sd.hieu_suat), 6),
        "hieu_suat_pct": round(float(sd.hieu_suat) * 100.0, 2),
        "kho_vai": float(cfg_chay.kho_vai),
        "dai_toi_da": float(cfg_chay.dai_toi_da),
        "bien_khe": float(cfg_chay.bien_khe),
        "che_do_canh_soi": cfg_chay.che_do_canh_soi,
        "goc_cho_phep": list(goc_cho_phep(cfg_chay)),
        "goc_chi_tiet": mr["goc_chi_tiet"],
        "chu_ky_soc_x": mr["chu_ky_soc_x"],
        "chu_ky_soc_y": mr["chu_ky_soc_y"],
        "dung_sai_soc": mr["dung_sai_soc"],
        "nhom_canh_soc": mr["nhom_canh_soc"],
        "vung_loi_vai": mr["vung_loi_vai"],
        "min_gap_mm": round(kq_kiem["min_gap_mm"], 6) if kq_kiem["min_gap_mm"] is not None else None,
        "hop_le": kq_kiem["hop_le"],
        "loi": kq_kiem["loi"],
        "bad_placements": kq_kiem["bad_placements"],
        "chi_tiet": ds_ct,
        "phan_tich": _phan_tich_so_do(sd, hinh, float(cfg_chay.kho_vai)),
    }


def _dong_goi_phien(phien: PhienLamViec) -> list[dict[str, Any]]:
    """Mọi sơ đồ của phiên, đúng thứ tự trong kế hoạch."""
    return [_dong_goi_so_do(i, r, *phien.ke_hoach[r], phien.da_giac[r], phien.rap_cat, phien.cfg_chay, phien.quy_tac_mo_rong)
            for i, r in enumerate(phien.ds_ty_le)]


def _tim_ty_le_phien(phien: PhienLamViec, payload: Mapping[str, Any]) -> tuple[int, TyLe]:
    """Giải mã `so_do_index` hoặc `ty_le` từ request thành `(index, ty_le)` trong phiên."""
    if "so_do_index" in payload and payload["so_do_index"] is not None:
        raw_idx = payload["so_do_index"]
        if not isinstance(raw_idx, int) or isinstance(raw_idx, bool):
            raise LoiYeuCau("Trường 'so_do_index' phải là số nguyên")
        if not 0 <= raw_idx < len(phien.ds_ty_le):
            raise LoiYeuCau(f"so_do_index = {raw_idx} ngoài phạm vi [0, {len(phien.ds_ty_le) - 1}]", HTTPStatus.NOT_FOUND)
        return raw_idx, phien.ds_ty_le[raw_idx]

    if "ty_le" in payload and payload["ty_le"] is not None:
        raw_tl = payload["ty_le"]
        if isinstance(raw_tl, Mapping):
            try:
                tl = tuple(int(raw_tl.get(s, 0)) for s in phien.cfg_chay.sizes)
            except (TypeError, ValueError) as exc:
                raise LoiYeuCau(f"Định dạng 'ty_le' không hợp lệ: {exc}") from exc
        elif isinstance(raw_tl, (list, tuple)):
            try:
                tl = tuple(int(x) for x in raw_tl)
            except (TypeError, ValueError) as exc:
                raise LoiYeuCau(f"Định dạng 'ty_le' không hợp lệ: {exc}") from exc
        else:
            raise LoiYeuCau("Trường 'ty_le' phải là mảng số nguyên hoặc bảng {size: so_ao}")
        if tl not in phien.ds_ty_le:
            raise LoiYeuCau(f"Không tìm thấy sơ đồ với tỷ lệ {tl} trong phiên", HTTPStatus.NOT_FOUND)
        return phien.ds_ty_le.index(tl), tl

    if phien.ds_ty_le:
        return 0, phien.ds_ty_le[0]
    raise LoiYeuCau("Phiên không có sơ đồ nào", HTTPStatus.NOT_FOUND)


def _dung_so_do_tu_vi_tri(
    ty_le: TyLe,
    raw_vi_tri: Any,
    rap_cat: Mapping[str, Sequence[ChiTiet]],
    cfg_chay: CauHinh,
) -> tuple[SoDo, list[list[list[float]]]]:
    """Dựng lại `SoDo` từ danh sách `vi_tri: [{ma, goc, tx, ty}]` bằng tọa độ hình gốc float64."""
    if not isinstance(raw_vi_tri, list) or not raw_vi_tri:
        raise LoiYeuCau("Trường 'vi_tri' phải là danh sách không rỗng gồm {ma, goc, tx, ty}")
    hinh = hinh_theo_ma(rap_cat)
    vi_tri: list[ViTri] = []
    all_verts: list[list[list[float]]] = []
    max_x = -math.inf

    for i, item in enumerate(raw_vi_tri):
        if not isinstance(item, Mapping):
            raise LoiYeuCau(f"vi_tri[{i}] phải là đối tượng JSON")
        ma = item.get("ma")
        if not isinstance(ma, str) or ma not in hinh:
            raise LoiYeuCau(f"vi_tri[{i}]: mã chi tiết {ma!r} không thuộc bộ rập phiên hiện tại")
        goc = item.get("goc")
        tx = item.get("tx")
        ty = item.get("ty")
        for ten_tr, val in (("goc", goc), ("tx", tx), ("ty", ty)):
            if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(float(val)):
                raise LoiYeuCau(f"vi_tri[{i}].{ten_tr} phải là số thực hữu hạn, nhận {val!r}")
        vt = ViTri(ma=ma, goc=float(goc) % 360.0, tx=float(tx), ty=float(ty))
        vi_tri.append(vt)
        pts = dinh_dat(hinh[ma], vt)
        all_verts.append([[float(x), float(y)] for x, y in pts])
        for x, _ in pts:
            if x > max_x:
                max_x = x

    dai_mm = float(max_x) if math.isfinite(max_x) and max_x > 0.0 else 0.0
    dt = dien_tich(rap_cat, ty_le, cfg_chay)
    hieu_suat = dt / (dai_mm * cfg_chay.kho_vai) if dai_mm > 0.0 else 0.0
    return SoDo(ty_le=ty_le, dai=dai_mm, hieu_suat=hieu_suat, vi_tri=tuple(vi_tri)), all_verts


def _chuan_hoa_cache_web(raw_cache: str | None) -> str | None:
    """Giới hạn `thu_muc_cache` của Web API nằm chặt trong `ket_qua/cache_web/` để chống ghi tệp tùy ý."""
    if raw_cache is None:
        return None
    s = raw_cache.strip()
    if not s:
        return None
    if s.startswith("/") or "\\" in s or "\x00" in s or ".." in Path(s).parts:
        raise LoiYeuCau(
            "Trường 'thu_muc_cache' qua Web API chỉ chấp nhận tên thư mục tương đối an toàn (không chứa '/' đầu, '\\', '..').",
            HTTPStatus.BAD_REQUEST,
        )
    target = (CACHE_WEB_DIR / s).resolve()
    if not target.is_relative_to(CACHE_WEB_DIR):
        raise LoiYeuCau("Đường dẫn 'thu_muc_cache' vượt ngoài thư mục cache cho phép.", HTTPStatus.BAD_REQUEST)
    return str(target)


def _xuat_tep(
    phien: PhienLamViec,
    idx: int,
    ty_le: TyLe,
    sd: SoDo,
    dinh_dang: str,
    *,
    toi_uu_cnc: bool = True,
) -> tuple[bytes, str, str, dict[str, str]]:
    """Trả về `(bytes_noi_dung, content_type, filename, extra_headers)` cho 5 định dạng `dxf|svg|plt|cut|json`."""
    fmt = dinh_dang.strip().lower()
    if fmt not in ("dxf", "svg", "plt", "cut", "json"):
        raise LoiYeuCau(f"Định dạng xuất '{dinh_dang}' không hỗ trợ (chỉ nhận: dxf, svg, plt, cut, json)")

    ten_goc = f"so_do_{idx + 1}"
    if fmt in ("dxf", "svg"):
        with tempfile.TemporaryDirectory() as tmp:
            goc = Path(tmp) / ten_goc
            xuat_mod.xuat(sd, phien.rap_cat, phien.cfg_chay, goc, ghi_plt=False)
            if fmt == "dxf":
                return (
                    (Path(tmp) / f"{ten_goc}.dxf").read_bytes(),
                    "application/dxf",
                    f"{ten_goc}.dxf",
                    {},
                )
            return (
                (Path(tmp) / f"{ten_goc}.svg").read_bytes(),
                "image/svg+xml; charset=utf-8",
                f"{ten_goc}.svg",
                {},
            )

    if fmt == "plt":
        with tempfile.TemporaryDirectory() as tmp:
            out_plt = Path(tmp) / f"{ten_goc}.plt"
            xuat_mod.xuat_plt(sd, phien.rap_cat, phien.cfg_chay, out_plt, toi_uu_cnc=toi_uu_cnc)
            return out_plt.read_bytes(), "application/vnd.hp-hpgl; charset=ascii", f"{ten_goc}.plt", {}

    if fmt == "cut":
        with tempfile.TemporaryDirectory() as tmp:
            out_cut = Path(tmp) / f"{ten_goc}.cut"
            try:
                _, tk_cnc = xuat_mod.xuat_iso_cut(sd, phien.rap_cat, phien.cfg_chay, out_cut, toi_uu_cnc=toi_uu_cnc)
            except ValueError as exc:
                raise LoiYeuCau(str(exc), HTTPStatus.UNPROCESSABLE_ENTITY) from exc
            extra = {
                "X-CNC-Air-Travel-Saved-Pct": f"{float(tk_cnc['giam_air_travel_pct']):.2f}",
                "X-CNC-Air-Travel-Before-Mm": f"{float(tk_cnc['air_travel_truoc_mm']):.2f}",
                "X-CNC-Air-Travel-After-Mm": f"{float(tk_cnc['air_travel_sau_mm']):.2f}",
            }
            return out_cut.read_bytes(), "text/plain; charset=ascii", f"{ten_goc}.cut", extra

    # Định dạng JSON: báo giá ERP đầy đủ + thông tin sơ đồ đã cập nhật
    with phien.lock:
        da_giac_xuat = dict(phien.da_giac)
    da_giac_xuat[ty_le] = sd
    erp = xuat_bao_gia_erp(
        phien.rap_cat,
        phien.ke_hoach,
        da_giac_xuat,
        phien.cfg_goc,
        uu_tien=phien.uu_tien,
        meta={"ten_rap": phien.ten_rap, "session_id": phien.session_id},
    )
    lop, ban = phien.ke_hoach[ty_le]
    goi_json = {
        "erp": erp,
        "so_do_xuat": _dong_goi_so_do(
            idx, ty_le, lop, ban, sd, phien.rap_cat, phien.cfg_chay, phien.quy_tac_mo_rong
        ),
    }
    raw = json.dumps(goi_json, ensure_ascii=False, indent=2).encode("utf-8")
    return raw, "application/json; charset=utf-8", f"bao_gia_erp_{ten_goc}.json", {}


def _xu_ly_chay_ke_hoach(payload: Mapping[str, Any]) -> tuple[PhienLamViec, dict[str, Any], bool, int, float]:
    """Đọc cấu hình ERP + rập, áp bù độ co 1 lần, chạy `toi_uu`, tạo phiên và báo giá ERP."""
    payload, cfg_goc, uu_tien, rap, ten_rap, thong_tin_de = _doc_dau_vao(payload)
    mo_rong = doc_quy_tac_mo_rong(payload)  # đã kiểm trong `doc_don_erp`
    ma_vai_co_san = sorted({ct.ma_vai for ds in rap.values() for ct in ds})

    if cfg_goc.do_co_x or cfg_goc.do_co_y:
        rap_cat = ap_dung_do_co(rap, cfg_goc)
        cfg_chay = dataclasses.replace(cfg_goc, do_co_x=0.0, do_co_y=0.0)
    else:
        rap_cat = rap
        cfg_chay = cfg_goc

    bat_dau = time.monotonic()
    cac_pa: list[KeHoach] = []
    try:
        if thong_tin_de is None:
            ke_hoach, da_giac, xong = toi_uu(rap_cat, cfg_chay, uu_tien, in_ra=lambda _s: None)
        else:
            (ke_hoach, da_giac, xong), cfg_chay = _toi_uu_de(rap_cat, cfg_chay, uu_tien, thong_tin_de["gioi_han"],
                                                              thong_tin_de["ty_le"])
            if ke_hoach and not thong_tin_de["ty_le"]:
                cac_pa = _cac_phuong_an(rap_cat, cfg_chay, ke_hoach, da_giac)
                ke_hoach = cac_pa[0]
                cfg_chay = _du_ban(cfg_chay, ke_hoach)
            cfg_goc = cfg_chay  # file đề không có độ co nên hai cấu hình là một
            for khoa, o in thong_tin_de["gioi_han"].items():
                if o["de_xuat"]:
                    o["gia_tri"] = getattr(cfg_chay, khoa)
    except (ValueError, FileNotFoundError, TimeoutError) as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc
    except RuntimeError as exc:
        raise LoiYeuCau(f"Lỗi bộ giác nest: {exc}", HTTPStatus.UNPROCESSABLE_ENTITY) from exc
    thoi_gian_s = time.monotonic() - bat_dau
    if thong_tin_de is not None:
        thong_tin_de["thoi_gian_s"] = round(thoi_gian_s, 3)

    if not ke_hoach and thong_tin_de is not None:
        raise LoiYeuCau("Chưa tìm được kế hoạch cắt đúng số lượng từng cỡ. Hãy tăng số sơ đồ thử hoặc nới giới hạn đã nhập",
                        HTTPStatus.UNPROCESSABLE_ENTITY)
    if not ke_hoach:
        raise LoiYeuCau(
            "Không tìm được kế hoạch cắt thỏa ràng buộc. Hãy tăng tỷ lệ cắt dư, giảm bước lớp, tăng số bàn tối đa hoặc tăng số lần giác.",
            HTTPStatus.UNPROCESSABLE_ENTITY,
        )

    ds_ty_le = list(ke_hoach.keys())
    session_id = uuid.uuid4().hex
    phien = PhienLamViec(
        session_id=session_id,
        ten_rap=ten_rap,
        rap_cat=rap_cat,
        cfg_goc=cfg_goc,
        cfg_chay=cfg_chay,
        uu_tien=uu_tien,
        ke_hoach=ke_hoach,
        da_giac=dict(da_giac),
        ds_ty_le=ds_ty_le,
        so_do_goc={r: da_giac[r] for r in ds_ty_le},
        quy_tac_mo_rong=mo_rong,
        ma_vai_co_san=ma_vai_co_san,
        thong_tin_de=thong_tin_de,
        cac_phuong_an=cac_pa,
    )
    meta = {
        "ten_rap": ten_rap,
        "session_id": session_id,
        "dung_tu_nhien": bool(xong),
        "so_lan_giac": len(da_giac),
        "thoi_gian_s": round(thoi_gian_s, 3),
    }
    if isinstance(payload.get("ma_don"), str) and payload["ma_don"].strip():
        meta["ma_don"] = payload["ma_don"].strip()
    if isinstance(payload.get("khach_hang"), str) and payload["khach_hang"].strip():
        meta["khach_hang"] = payload["khach_hang"].strip()

    erp = xuat_bao_gia_erp(rap_cat, ke_hoach, da_giac, cfg_goc, uu_tien=uu_tien, meta=meta)
    return phien, erp, bool(xong), len(da_giac), thoi_gian_s


def _xu_ly_precosting(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Xử lý `POST /api/precosting` (báo giá nhanh dưới 60 giây, hỗ trợ so sánh nhiều khổ vải)."""
    if payload.get("de") is not None:
        raise LoiYeuCau("Báo giá nhanh chỉ dùng cho đơn nhập bằng DXF: khổ vải của file đề là cố định")
    payload, cfg_goc, uu_tien, rap, ten_rap, _ = _doc_dau_vao(payload)

    raw_ns = payload.get("ngan_sach_giay", 45.0)
    if raw_ns is None:
        ngan_sach_giay = 45.0
    elif isinstance(raw_ns, (int, float)) and not isinstance(raw_ns, bool) and math.isfinite(float(raw_ns)) and float(raw_ns) > 0:
        ngan_sach_giay = float(raw_ns)
    else:
        raise LoiYeuCau(f"Trường 'ngan_sach_giay' không hợp lệ: {raw_ns!r}")

    raw_kho = payload.get("kho_vai_so_sanh")
    kho_so_sanh: list[float] | None = None
    if raw_kho is not None:
        if isinstance(raw_kho, str):
            ds_raw = [x.strip() for x in raw_kho.split(",") if x.strip()]
            try:
                kho_so_sanh = [float(x) for x in ds_raw] if ds_raw else None
            except ValueError as exc:
                raise LoiYeuCau(f"Danh sách 'kho_vai_so_sanh' không hợp lệ: {exc}") from exc
        elif isinstance(raw_kho, (list, tuple)):
            kho_so_sanh = []
            for item in raw_kho:
                if not isinstance(item, (int, float)) or isinstance(item, bool) or not math.isfinite(float(item)):
                    raise LoiYeuCau(f"Giá trị khổ vải trong 'kho_vai_so_sanh' không hợp lệ: {item!r}")
                kho_so_sanh.append(float(item))
            if not kho_so_sanh:
                kho_so_sanh = None
        else:
            raise LoiYeuCau("Trường 'kho_vai_so_sanh' phải là danh sách số hoặc chuỗi cách nhau bằng dấu phẩy")

    try:
        kq = chay_pre_costing(
            rap,
            cfg_goc,
            uu_tien,
            ngan_sach_giay=ngan_sach_giay,
            kho_vai_so_sanh=kho_so_sanh,
            in_ra=lambda _s: None,
        )
    except ValueError as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc
    except RuntimeError as exc:
        raise LoiYeuCau(f"Lỗi bộ giác nest: {exc}", HTTPStatus.UNPROCESSABLE_ENTITY) from exc
    kq["ten_rap"] = ten_rap
    return kq


def _xu_ly_pareto(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Xử lý `POST /api/pareto`: so 3 mục tiêu ít vải / rẻ nhất / ít bàn trên cùng một đơn."""
    giay = _doc_giay(payload, "giay_moi_muc_tieu", *GIAY_PARETO)
    _, cfg_goc, _, rap, ten_rap, de = _doc_dau_vao(payload)
    ham = _ham_bat_buoc("giac.erp", "chay_pareto_ba_muc_tieu")
    kem = {}
    if de is not None:  # cùng cách tự bớt số bộ với /api/plan
        if de["ty_le"]:
            raise LoiYeuCau("So 3 mục tiêu chỉ dùng cho kế hoạch cả đơn")
        kem["ham_toi_uu"] = lambda r, c, muc_tieu: _toi_uu_de(r, c, muc_tieu, de["gioi_han"])
    return {**_goi_bo_giac(ham, rap, cfg_goc, giay_moi_muc_tieu=giay, **kem), "ten_rap": ten_rap}


def _xu_ly_sua_so_do(payload: Mapping[str, Any], kho_phien: KhoPhien, *, khoa_manh: bool) -> dict[str, Any]:
    """Phần chung của `/api/pin-renest` (`khoa_manh=True`) và `/api/optimize-marker`.

    Chỉ ghi vào phiên khi sơ đồ mới qua được bộ kiểm khe; nếu không thì báo 422 và giữ sơ đồ cũ.
    """
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        raise LoiYeuCau("Thiếu 'session_id'")
    phien = kho_phien.lay(session_id)
    if phien is None:
        raise LoiYeuCau("Phiên làm việc không tồn tại hoặc đã hết hạn", HTTPStatus.NOT_FOUND)
    idx, ty_le = _tim_ty_le_phien(phien, payload)
    rap_cat, cfg = phien.rap_cat, phien.cfg_chay
    sd_cu, _ = _dung_so_do_tu_vi_tri(ty_le, payload.get("vi_tri"), rap_cat, cfg)
    if Counter(vt.ma for vt in sd_cu.vi_tri) != Counter(vt.ma for vt in phien.so_do_goc[ty_le].vi_tri):
        raise LoiYeuCau("'vi_tri' phải có đủ và đúng các mảnh của sơ đồ trong phiên")
    khoa = _doc_chi_so_khoa(payload.get("chi_so_khoa"), len(sd_cu.vi_tri)) if khoa_manh else []
    giay = _doc_giay(payload, "giay", *GIAY_SUA_SO_DO)

    bat_dau = time.perf_counter()
    if khoa_manh:
        ham = _ham_bat_buoc("giac.phan_tich", "giac_phan_con_lai")
        sd_moi = _goi_bo_giac(ham, rap_cat, ty_le, sd_cu.vi_tri, khoa, cfg, giay=giay)
        khoa = _tim_manh_khoa(sd_cu.vi_tri, sd_moi.vi_tri, khoa)
    else:
        ham = _ham_bat_buoc("giac.phan_tich", "nen_chat_so_do")
        sd_moi = _goi_bo_giac(ham, rap_cat, ty_le, sd_cu.vi_tri, cfg, giay=giay)
        if sd_moi.dai > sd_cu.dai and kiem_so_do_chi_tiet(rap_cat, sd_cu, cfg)["hop_le"]:
            sd_moi = sd_cu  # nén không được làm sơ đồ hợp lệ dài ra
    thoi_gian = time.perf_counter() - bat_dau

    lop, ban = phien.ke_hoach[ty_le]
    so_do = _dong_goi_so_do(idx, ty_le, lop, ban, sd_moi, rap_cat, cfg, phien.quy_tac_mo_rong)
    if not so_do["hop_le"]:
        raise LoiYeuCau(
            "Không tìm được sơ đồ hợp lệ, giữ nguyên sơ đồ cũ: " + "; ".join(str(x) for x in so_do["loi"][:3]),
            HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    with phien.lock:
        phien.da_giac[ty_le] = sd_moi
        da_giac = dict(phien.da_giac)
    erp = xuat_bao_gia_erp(
        rap_cat, phien.ke_hoach, da_giac, phien.cfg_goc, uu_tien=phien.uu_tien,
        meta={"ten_rap": phien.ten_rap, "session_id": phien.session_id, "da_sua_tay": True},
    )
    kq = {"session_id": phien.session_id, "so_do_index": idx, "so_do": so_do, "erp": erp,
          "thoi_gian_giay": round(thoi_gian, 3)}
    if khoa_manh:
        return {**kq, "so_manh_khoa": len(khoa), "chi_so_khoa": khoa}
    return {**kq, "dai_truoc_mm": round(sd_cu.dai, 6), "dai_sau_mm": round(sd_moi.dai, 6),
            "rut_ngan_mm": round(sd_cu.dai - sd_moi.dai, 6)}


def _xu_ly_shadow_compare(payload: Mapping[str, Any], kho_phien: KhoPhien | None = None) -> dict[str, Any]:
    """Xử lý `POST /api/shadow-compare` (đối chứng kết quả AI với số liệu hoặc file DXF xưởng)."""
    erp_ai = payload.get("erp_ai")
    cfg_ref: CauHinh | None = None
    session_id = payload.get("session_id")
    if erp_ai is None and isinstance(session_id, str) and session_id.strip():
        if kho_phien is None:
            raise LoiYeuCau("Không tìm thấy phiên làm việc", HTTPStatus.NOT_FOUND)
        phien = kho_phien.lay(session_id.strip())
        if phien is None:
            raise LoiYeuCau("Phiên làm việc không tồn tại hoặc đã hết hạn", HTTPStatus.NOT_FOUND)
        with phien.lock:
            da_giac_snap = dict(phien.da_giac)
        erp_ai = xuat_bao_gia_erp(
            phien.rap_cat,
            phien.ke_hoach,
            da_giac_snap,
            phien.cfg_goc,
            uu_tien=phien.uu_tien,
            meta={"ten_rap": phien.ten_rap, "session_id": phien.session_id},
        )
        cfg_ref = phien.cfg_goc

    if not isinstance(erp_ai, Mapping):
        raise LoiYeuCau("Cần truyền 'erp_ai' (kết quả ERP/Pre-Costing) hoặc 'session_id' đang hoạt động")

    if cfg_ref is None and any(k in payload and payload[k] is not None for k in ("gia_vai", "dau_ban", "kho_vai")):
        cap_nhat: dict[str, Any] = {}
        if payload.get("gia_vai") is not None:
            cap_nhat["gia_vai"] = int(payload["gia_vai"])
        if payload.get("dau_ban") is not None:
            cap_nhat["dau_ban"] = float(payload["dau_ban"])
        if payload.get("kho_vai") is not None:
            cap_nhat["kho_vai"] = float(payload["kho_vai"])
        cfg_ref = dataclasses.replace(CauHinh(), **cap_nhat)

    san_luong_nam = payload.get("san_luong_nam", 100000)
    dxf_txt = payload.get("dxf_xuong_text")
    dxf_b64 = payload.get("dxf_xuong_base64")

    try:
        with tempfile.TemporaryDirectory() as tmp:
            file_dxf: Path | None = None
            if isinstance(dxf_txt, str) and dxf_txt.strip():
                file_dxf = Path(tmp) / "xuong.dxf"
                file_dxf.write_text(dxf_txt, encoding="utf-8")
            elif isinstance(dxf_b64, str) and dxf_b64.strip():
                try:
                    raw = base64.b64decode(dxf_b64.strip(), validate=True)
                except Exception as exc:
                    raise LoiYeuCau(f"Nội dung 'dxf_xuong_base64' không hợp lệ: {exc}") from exc
                file_dxf = Path(tmp) / "xuong_b64.dxf"
                file_dxf.write_bytes(raw)

            return doi_chung_shadow_mode(
                erp_ai,
                dai_xuong_mm=payload.get("dai_xuong_mm"),
                hieu_suat_xuong_pct=payload.get("hieu_suat_xuong_pct"),
                tong_vai_xuong_m=payload.get("tong_vai_xuong_m"),
                file_dxf_xuong=file_dxf,
                cfg=cfg_ref,
                san_luong_nam=san_luong_nam if san_luong_nam is not None else 100000,
            )
    except LoiYeuCau:
        raise
    except (ValueError, TypeError, ezdxf.DXFError, OSError) as exc:
        raise LoiYeuCau(f"Lỗi đối chứng Shadow Mode: {exc}", HTTPStatus.BAD_REQUEST) from exc


def _doc_ds_cuon_vai(raw_cuon: Any) -> list[dict[str, Any]]:
    """Kiểm định danh sách cuộn vải đầu vào cho `/api/plan/multi-roll`."""
    if not isinstance(raw_cuon, list) or not raw_cuon:
        raise LoiYeuCau("Trường 'cuon_vai' phải là danh sách không rỗng các cuộn vải")
    ds: list[dict[str, Any]] = []
    for i, item in enumerate(raw_cuon, 1):
        if not isinstance(item, Mapping):
            raise LoiYeuCau(f"cuon_vai[{i}] phải là đối tượng JSON")
        ma = item.get("ma_cuon")
        if not isinstance(ma, str) or not ma.strip():
            raise LoiYeuCau(f"cuon_vai[{i}].ma_cuon phải là chuỗi khác rỗng")
        kho = item.get("kho_vai")
        dai = item.get("dai_m")
        if not isinstance(kho, (int, float)) or isinstance(kho, bool) or not math.isfinite(float(kho)) or float(kho) <= 0:
            raise LoiYeuCau(f"cuon_vai[{i}].kho_vai phải là số dương")
        if not isinstance(dai, (int, float)) or isinstance(dai, bool) or not math.isfinite(float(dai)) or float(dai) <= 0:
            raise LoiYeuCau(f"cuon_vai[{i}].dai_m phải là số dương")
        lo_mau = str(item.get("lo_mau") or "L0").strip() or "L0"
        raw_co_x = item.get("do_co_x", 0.0)
        raw_co_y = item.get("do_co_y", 0.0)
        if not isinstance(raw_co_x, (int, float)) or isinstance(raw_co_x, bool) or not math.isfinite(float(raw_co_x)):
            raise LoiYeuCau(f"cuon_vai[{i}].do_co_x phải là số hữu hạn")
        if not isinstance(raw_co_y, (int, float)) or isinstance(raw_co_y, bool) or not math.isfinite(float(raw_co_y)):
            raise LoiYeuCau(f"cuon_vai[{i}].do_co_y phải là số hữu hạn")
        co_x, co_y = float(raw_co_x), float(raw_co_y)
        if not (0.0 <= co_x < 0.5) or not (0.0 <= co_y < 0.5):
            raise LoiYeuCau(f"cuon_vai[{i}]: do_co_x/do_co_y phải thuộc [0, 0.5)")
        gia = item.get("gia_vai")
        if gia is not None:
            if not isinstance(gia, int) or isinstance(gia, bool) or gia < 0:
                raise LoiYeuCau(f"cuon_vai[{i}].gia_vai phải là số nguyên >= 0")
        ds.append({
            "ma_cuon": ma.strip(),
            "kho_vai": float(kho),
            "dai_m": float(dai),
            "lo_mau": lo_mau,
            "do_co_x": co_x,
            "do_co_y": co_y,
            "gia_vai": gia,
        })
    return ds


def _chuan_hoa_json_da_cuon(obj: Any) -> Any:
    """Chuyển cấu trúc trả về của `toi_uu_da_cuon` (C2 hoặc adapter C3) sang JSON sạch."""
    if isinstance(obj, SoDo):
        return {
            "ty_le_tuple": list(obj.ty_le),
            "dai_mm": round(float(obj.dai), 4) if math.isfinite(obj.dai) else None,
            "hieu_suat_pct": round(float(obj.hieu_suat) * 100.0, 2),
            "so_chi_tiet": len(obj.vi_tri),
        }
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return _chuan_hoa_json_da_cuon(dataclasses.asdict(obj))
    if isinstance(obj, Mapping):
        ra: dict[str, Any] = {}
        for k, v in obj.items():
            key_str = ",".join(str(x) for x in k) if isinstance(k, tuple) else str(k)
            ra[key_str] = _chuan_hoa_json_da_cuon(v)
        return ra
    if isinstance(obj, (list, tuple)):
        return [_chuan_hoa_json_da_cuon(x) for x in obj]
    return obj


def _phan_bo_cuon_fallback(
    ke_hoach: KeHoach,
    da_giac: Mapping[TyLe, SoDo],
    cuon_nhom: Sequence[Mapping[str, Any]],
    cfg: CauHinh,
) -> dict[str, Any]:
    """Phân bổ bàn cắt vào các cuộn vải cùng nhóm bằng Best-Fit Decreasing (adapter tiền-merge C2)."""
    con_m = [float(c["dai_m"]) for c in cuon_nhom]
    da_mo = [False] * len(cuon_nhom)
    phan_bo_ban: list[dict[str, Any]] = []
    du_ton_kho = True
    thieu_m = 0.0

    # Sắp bàn theo chiều dài mỗi lớp giảm dần để ghép khít nhất
    ds_ban = sorted(
        ke_hoach.items(),
        key=lambda kv: (da_giac[kv[0]].dai + cfg.dau_ban) if kv[0] in da_giac else 0.0,
        reverse=True,
    )
    dai_lop_ds = []
    for r, (lop, _ban) in ds_ban:
        sd = da_giac[r]
        dai_lop_m = (sd.dai + cfg.dau_ban) / 1000.0
        dai_lop_ds.append(dai_lop_m)
        can_lop = int(lop)
        cuon_sd: list[dict[str, Any]] = []
        while can_lop > 0:
            ung_vien = [
                (i, int((con_m[i] + 1e-9) // dai_lop_m))
                for i in range(len(cuon_nhom))
                if int((con_m[i] + 1e-9) // dai_lop_m) >= 1
            ]
            if not ung_vien:
                du_ton_kho = False
                thieu_m += can_lop * dai_lop_m
                break
            vua_du = [(i, k) for i, k in ung_vien if k >= can_lop]
            if vua_du:
                chon_i, _ = min(vua_du, key=lambda ik: con_m[ik[0]] - can_lop * dai_lop_m)
                lay = can_lop
            else:
                chon_i, lay = min(ung_vien, key=lambda ik: (con_m[ik[0]] - ik[1] * dai_lop_m, -ik[1]))
            dai_cat = lay * dai_lop_m
            con_m[chon_i] = max(0.0, con_m[chon_i] - dai_cat)
            da_mo[chon_i] = True
            can_lop -= lay
            cuon_sd.append({
                "ma_cuon": cuon_nhom[chon_i]["ma_cuon"],
                "so_lop": int(lay),
                "dai_m": round(dai_cat, 4),
            })
        phan_bo_ban.append({
            "ty_le": dict(zip(cfg.sizes, r)),
            "ty_le_tuple": list(r),
            "lop": int(lop),
            "dai_lop_mm": round(sd.dai + cfg.dau_ban, 2),
            "cuon_su_dung": cuon_sd,
        })

    vai_dung_m = sum(float(c["dai_m"]) - con_m[i] for i, c in enumerate(cuon_nhom))
    min_lop_m = min(dai_lop_ds) if dai_lop_ds else 0.0
    dau_cay_du_m = sum(
        con_m[i] for i in range(len(cuon_nhom))
        if da_mo[i] and con_m[i] > 1e-6 and (min_lop_m <= 0.0 or con_m[i] < min_lop_m)
    )
    return {
        "phan_bo_ban": phan_bo_ban,
        "vai_dung_m": round(vai_dung_m, 4),
        "dau_cay_du_m": round(dau_cay_du_m, 4),
        "du_ton_kho": du_ton_kho,
        "thieu_m": round(thieu_m, 4),
    }


def _chay_da_cuon_fallback(
    rap: Mapping[str, Sequence[ChiTiet]],
    cuon_sach: Sequence[Mapping[str, Any]],
    cfg_goc: CauHinh,
    uu_tien: str,
    nguong_gom_co: float,
) -> dict[str, Any]:
    """Adapter tiền-merge C2: gom nhóm theo `(lo_mau, kho_vai, do_co)` và chạy `toi_uu` từng nhóm theo đúng Hợp đồng C2↔C3."""
    # 1. Gom theo (lo_mau, kho_vai_lam_tron) rồi gom cụm độ co theo nguong_gom_co (tất định)
    theo_lo_kho: dict[tuple[str, float], list[Mapping[str, Any]]] = {}
    for c in sorted(cuon_sach, key=lambda x: (x["lo_mau"], round(x["kho_vai"], 1), x["do_co_x"], x["do_co_y"], x["ma_cuon"])):
        theo_lo_kho.setdefault((c["lo_mau"], round(c["kho_vai"], 1)), []).append(c)

    nhom_tho: list[dict[str, Any]] = []
    for (lo_mau, kho_vai), ds_c in theo_lo_kho.items():
        cum_list: list[list[Mapping[str, Any]]] = []
        for c in ds_c:
            da_vao = False
            for cum in cum_list:
                if all(abs(c["do_co_x"] - x["do_co_x"]) <= nguong_gom_co + 1e-9
                       and abs(c["do_co_y"] - x["do_co_y"]) <= nguong_gom_co + 1e-9 for x in cum):
                    cum.append(c)
                    da_vao = True
                    break
            if not da_vao:
                cum_list.append([c])
        for stt, cum in enumerate(cum_list, 1):
            ton = sum(float(x["dai_m"]) for x in cum)
            co_x = sum(float(x["do_co_x"]) * float(x["dai_m"]) for x in cum) / ton
            co_y = sum(float(x["do_co_y"]) * float(x["dai_m"]) for x in cum) / ton
            gia_tb = round(sum(float(x["gia_vai"] if x["gia_vai"] is not None else cfg_goc.gia_vai) * float(x["dai_m"]) for x in cum) / ton)
            nhom_tho.append({
                "nhom_id": f"{lo_mau}_W{int(round(kho_vai))}_C{stt}",
                "lo_mau": lo_mau,
                "kho_vai": float(kho_vai),
                "do_co_x": round(co_x, 6),
                "do_co_y": round(co_y, 6),
                "ton_kho_m": round(ton, 4),
                "gia_vai": int(gia_tb),
                "cuon": cum,
            })

    # Giới hạn số nhóm hoạt động không vượt quá ban_toi_da (ưu tiên nhóm tồn kho lớn nhất)
    nhom_tho.sort(key=lambda x: (-x["ton_kho_m"], x["nhom_id"]))
    nhom_chon = nhom_tho[: max(1, cfg_goc.ban_toi_da)]
    tong_ton = sum(n["ton_kho_m"] for n in nhom_chon)

    # 2. Phân bổ đơn hàng nguyên theo tỷ trọng tồn kho (ưu tiên chia chẵn theo buoc_lop nếu có thể)
    don_theo_nhom: list[dict[str, int]] = [{s: 0 for s in cfg_goc.sizes} for _ in nhom_chon]
    buoc = max(1, cfg_goc.buoc_lop)
    for s in cfg_goc.sizes:
        tong_s = cfg_goc.don_hang[s]
        if len(nhom_chon) == 1:
            don_theo_nhom[0][s] = tong_s
            continue
        don_vi = buoc if tong_s % buoc == 0 else 1
        tong_dv = tong_s // don_vi
        ly_thuyet = [tong_dv * (n["ton_kho_m"] / tong_ton) for n in nhom_chon]
        phan = [int(math.floor(x)) for x in ly_thuyet]
        con_du = tong_dv - sum(phan)
        thu_tu_du = sorted(range(len(nhom_chon)), key=lambda i: (ly_thuyet[i] - phan[i], nhom_chon[i]["ton_kho_m"]), reverse=True)
        for i in thu_tu_du[:con_du]:
            phan[i] += 1
        for i, v in enumerate(phan):
            don_theo_nhom[i][s] = v * don_vi

    # Phân bổ giới hạn số bàn sao cho tổng <= cfg_goc.ban_toi_da
    nhom_hoat_dong = [(n, dh) for n, dh in zip(nhom_chon, don_theo_nhom) if any(v > 0 for v in dh.values())]
    ban_phan_bo = [1] * len(nhom_hoat_dong)
    ban_du = max(0, cfg_goc.ban_toi_da - len(nhom_hoat_dong))
    idx_b = 0
    while ban_du > 0 and nhom_hoat_dong:
        ban_phan_bo[idx_b % len(nhom_hoat_dong)] += 1
        ban_du -= 1
        idx_b += 1

    # 3. Chạy toi_uu & kiểm định cho từng nhóm (tuyệt đối không trộn lô màu/khổ vải)
    loi_tong: list[str] = []
    ds_nhom_kq: list[dict[str, Any]] = []
    tong_ao_cat = 0
    tong_vai_m = 0.0
    tong_dau_cay_du_m = 0.0
    tong_so_ban = 0
    tong_chi_phi_dong = 0.0

    for (nhom, dh_full), ban_max in zip(nhom_hoat_dong, ban_phan_bo):
        dh_nhom = {s: v for s, v in dh_full.items() if v > 0}
        rap_con = {s: rap[s] for s in dh_nhom}
        cfg_nhom_goc = dataclasses.replace(
            cfg_goc,
            don_hang=dh_nhom,
            kho_vai=nhom["kho_vai"],
            do_co_x=nhom["do_co_x"],
            do_co_y=nhom["do_co_y"],
            gia_vai=nhom["gia_vai"],
            ban_toi_da=ban_max,
        )
        if cfg_nhom_goc.do_co_x or cfg_nhom_goc.do_co_y:
            rap_chay = ap_dung_do_co(rap_con, cfg_nhom_goc)
            cfg_chay = dataclasses.replace(cfg_nhom_goc, do_co_x=0.0, do_co_y=0.0)
        else:
            rap_chay = rap_con
            cfg_chay = cfg_nhom_goc

        ke_hoach, da_giac, _ = toi_uu(rap_chay, cfg_chay, uu_tien, in_ra=lambda _s: None)
        if not ke_hoach:
            loi_tong.append(f"Nhóm {nhom['nhom_id']}: không tìm được kế hoạch cắt hợp lệ")
            ds_nhom_kq.append({
                "nhom_id": nhom["nhom_id"],
                "lo_mau": nhom["lo_mau"],
                "kho_vai": nhom["kho_vai"],
                "do_co_x": nhom["do_co_x"],
                "do_co_y": nhom["do_co_y"],
                "ton_kho_m": nhom["ton_kho_m"],
                "vai_dung_m": 0.0,
                "dau_cay_du_m": 0.0,
                "so_ban": 0,
                "chi_phi_dong": 0.0,
                "ke_hoach": {},
                "da_giac": {},
                "phan_bo_cuon": {"phan_bo_ban": [], "vai_dung_m": 0.0, "dau_cay_du_m": 0.0, "du_ton_kho": False, "thieu_m": 0.0},
            })
            continue

        loi_nhom = kiem_tra(rap_chay, ke_hoach, da_giac, cfg_chay)
        loi_tong.extend(f"[{nhom['nhom_id']}] {e}" for e in loi_nhom)

        pb = _phan_bo_cuon_fallback(ke_hoach, da_giac, nhom["cuon"], cfg_nhom_goc)
        if not pb["du_ton_kho"]:
            loi_tong.append(
                f"[{nhom['nhom_id']}] Thiếu tồn kho cuộn vải {pb['thieu_m']:.2f} m (tồn {nhom['ton_kho_m']:.2f} m)"
            )

        ao_nhom = sum(sum(r) * lop for r, (lop, _) in ke_hoach.items())
        ban_nhom = sum(int(b) for _, b in ke_hoach.values())
        vai_nhom = sum(lop * (da_giac[r].dai + cfg_nhom_goc.dau_ban) / 1000.0 for r, (lop, _) in ke_hoach.items())
        cp_nhom = vai_nhom * cfg_nhom_goc.gia_vai + ban_nhom * cfg_nhom_goc.chi_phi_ban

        tong_ao_cat += ao_nhom
        tong_so_ban += ban_nhom
        tong_vai_m += vai_nhom
        tong_dau_cay_du_m += pb["dau_cay_du_m"]
        tong_chi_phi_dong += cp_nhom

        ds_nhom_kq.append({
            "nhom_id": nhom["nhom_id"],
            "lo_mau": nhom["lo_mau"],
            "kho_vai": nhom["kho_vai"],
            "do_co_x": nhom["do_co_x"],
            "do_co_y": nhom["do_co_y"],
            "ton_kho_m": nhom["ton_kho_m"],
            "vai_dung_m": round(vai_nhom, 4),
            "dau_cay_du_m": pb["dau_cay_du_m"],
            "so_ban": ban_nhom,
            "chi_phi_dong": round(cp_nhom, 2),
            "ke_hoach": {
                ",".join(str(x) for x in r): {"ty_le": dict(zip(cfg_nhom_goc.sizes, r)), "lop": int(lop), "ban": int(ban)}
                for r, (lop, ban) in ke_hoach.items()
            },
            "da_giac": {
                ",".join(str(x) for x in r): {
                    "ty_le": dict(zip(cfg_nhom_goc.sizes, r)),
                    "dai_mm": round(float(da_giac[r].dai), 4),
                    "hieu_suat_pct": round(float(da_giac[r].hieu_suat) * 100.0, 2),
                    "so_chi_tiet": len(da_giac[r].vi_tri),
                }
                for r in ke_hoach
            },
            "phan_bo_cuon": pb,
        })

    tong_ao_dat = sum(cfg_goc.don_hang.values())
    return {
        "hop_le": len(loi_tong) == 0 and bool(ds_nhom_kq),
        "loi": loi_tong,
        "nhom": ds_nhom_kq,
        "tong_ao_dat": int(tong_ao_dat),
        "tong_ao_cat": int(tong_ao_cat),
        "tong_vai_m": round(tong_vai_m, 4),
        "tong_dau_cay_du_m": round(tong_dau_cay_du_m, 4),
        "tong_so_ban": int(tong_so_ban),
        "tong_chi_phi_dong": round(tong_chi_phi_dong, 2),
        "che_do": "c3_adapter",
    }


def _xu_ly_multi_roll(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Xử lý `POST /api/plan/multi-roll`: gọi `vong_lap.toi_uu_da_cuon` khi đã merge C2, ngược lại dùng adapter sạch."""
    try:
        cfg_goc, uu_tien = doc_don_erp(payload)
    except ValueError as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc

    cache_an_toan = _chuan_hoa_cache_web(cfg_goc.thu_muc_cache)
    if cache_an_toan != cfg_goc.thu_muc_cache:
        cfg_goc = dataclasses.replace(cfg_goc, thu_muc_cache=cache_an_toan)

    cuon_sach = _doc_ds_cuon_vai(payload.get("cuon_vai"))
    raw_nguong = payload.get("nguong_gom_co", 0.005)
    if raw_nguong is None:
        nguong_gom_co = 0.005
    elif isinstance(raw_nguong, (int, float)) and not isinstance(raw_nguong, bool) and math.isfinite(float(raw_nguong)) and float(raw_nguong) >= 0:
        nguong_gom_co = float(raw_nguong)
    else:
        raise LoiYeuCau(f"Trường 'nguong_gom_co' không hợp lệ: {raw_nguong!r}")

    rap, ten_rap = _doc_rap_tu_yeu_cau(payload, cfg_goc)

    fn_da_cuon = getattr(vong_lap_mod, "toi_uu_da_cuon", None)
    cls_cuon = getattr(cau_hinh_mod, "CuonVai", None)
    try:
        if callable(fn_da_cuon) and cls_cuon is not None:
            ds_cuon_obj = [cls_cuon(**c) for c in cuon_sach]
            kq_raw = fn_da_cuon(rap, ds_cuon_obj, cfg_goc, uu_tien, nguong_gom_co=nguong_gom_co, in_ra=lambda _s: None)
            kq = _chuan_hoa_json_da_cuon(kq_raw)
            if isinstance(kq, dict):
                kq.setdefault("che_do", "c2_native")
                kq["ten_rap"] = ten_rap
            return kq
        kq = _chay_da_cuon_fallback(rap, cuon_sach, cfg_goc, uu_tien, nguong_gom_co)
        kq["ten_rap"] = ten_rap
        return kq
    except LoiYeuCau:
        raise
    except (ValueError, TimeoutError) as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc
    except RuntimeError as exc:
        raise LoiYeuCau(f"Lỗi bộ giác nest: {exc}", HTTPStatus.UNPROCESSABLE_ENTITY) from exc


# Trường không cho ghi đè theo mã vải từ Web: đơn hàng do vải chính quyết định, cache dùng chung một thư mục an toàn
TRUONG_VAI_BI_CAM = frozenset({"don_hang", "thu_muc_cache"})


def _doc_cau_hinh_theo_vai(raw: Any) -> dict[str, dict[str, Any]]:
    """Kiểm và ép kiểu `cau_hinh_theo_vai` từ JSON bằng cùng bộ kiểm của `doc_don_erp`; giá trị null được bỏ qua."""
    if raw is None:
        return {}
    if not isinstance(raw, Mapping):
        raise LoiYeuCau("Trường 'cau_hinh_theo_vai' phải là bảng {mã vải: {tham số: giá trị}}")
    ten_truong = {f.name for f in dataclasses.fields(CauHinh)} - TRUONG_VAI_BI_CAM
    ra: dict[str, dict[str, Any]] = {}
    for ma, ghi_de in raw.items():
        if not isinstance(ghi_de, Mapping):
            raise LoiYeuCau(f"cau_hinh_theo_vai['{ma}'] phải là đối tượng JSON")
        if la := sorted(set(ghi_de) - ten_truong):
            raise LoiYeuCau(f"cau_hinh_theo_vai['{ma}'] có trường không hỗ trợ: {la}")
        co = {k: v for k, v in ghi_de.items() if v is not None}
        try:
            cfg_vai, _ = doc_don_erp(co)
        except ValueError as exc:
            raise LoiYeuCau(f"cau_hinh_theo_vai['{ma}']: {exc}") from exc
        ma_chuan = str(ma).strip().upper()
        if ma_chuan in ra:
            raise LoiYeuCau(f"cau_hinh_theo_vai có mã vải trùng nhau: '{ma_chuan}'")
        ra[ma_chuan] = {k: getattr(cfg_vai, k) for k in co}
    return ra


def _hieu_suat_tb_pct(vai: Mapping[str, Any]) -> float | None:
    """Hiệu suất trung bình (%) của một mã vải, trọng số lớp × dài như `xuat_bao_gia_erp`; None khi không có kế hoạch."""
    lop_dai = [(lop * vai["da_giac"][ty_le].dai, vai["da_giac"][ty_le].hieu_suat)
               for ty_le, (lop, _ban) in vai["ke_hoach"].items()]
    tong = sum(d for d, _ in lop_dai)
    return round(sum(d * hs for d, hs in lop_dai) / tong * 100.0, 2) if tong > 0 else None


def _xu_ly_multi_fabric(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Xử lý `POST /api/plan/multi-fabric`: vải chính trước, lót/keo theo số áo vải chính thực cắt."""
    try:
        cfg, uu_tien = doc_don_erp(payload)
    except ValueError as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc
    cfg = dataclasses.replace(cfg, thu_muc_cache=_chuan_hoa_cache_web(cfg.thu_muc_cache))
    theo_vai = _doc_cau_hinh_theo_vai(payload.get("cau_hinh_theo_vai"))
    ma_vai_chinh = payload.get("ma_vai_chinh") or "CHINH"
    if not isinstance(ma_vai_chinh, str):
        raise LoiYeuCau("Trường 'ma_vai_chinh' phải là chuỗi")

    # Cần đủ mọi mã vải nên bỏ bộ lọc `ma_vai` của form
    rap, ten_rap = _doc_rap_tu_yeu_cau({k: v for k, v in payload.items() if k != "ma_vai"}, cfg)
    try:
        kq = vong_lap_mod.toi_uu_da_ma_vai(rap, cfg, theo_vai, uu_tien,
                                           ma_vai_chinh=ma_vai_chinh.strip().upper(), in_ra=lambda _s: None)
    except (ValueError, TimeoutError) as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc
    except RuntimeError as exc:
        raise LoiYeuCau(f"Lỗi bộ giác nest: {exc}", HTTPStatus.UNPROCESSABLE_ENTITY) from exc
    ra = _chuan_hoa_json_da_cuon(kq)
    for ma, vai in ra["theo_ma_vai"].items():
        vai["cau_hinh"].pop("thu_muc_cache", None)  # không lộ đường dẫn trên máy chủ
        vai["hieu_suat_tb_pct"] = _hieu_suat_tb_pct(kq["theo_ma_vai"][ma])
    return {**ra, "ten_rap": ten_rap}


# --- Báo cáo sản xuất A4 offline ---
MAU_SIZE_BAO_CAO = (*xuat_mod.MAU, "#0ea5e9", "#d97706", "#14b8a6", "#9333ea")  # cùng thứ tự với PALETTE trong app.js
SO_SPLICE_VE = 3  # chỉ vẽ các điểm nối tốt nhất cho dễ đọc
TEN_CANH_SOI = {
    "hai_chieu": "2 chiều (0° / 180°)", "mot_chieu": "1 chiều (0°)", "nghieng_nhe": "Nghiêng nhẹ",
    "cung_chieu_ao": "Cùng chiều mỗi áo", "bon_chieu": "4 chiều (0° / 90° / 180° / 270°)", "tu_do": "Xoay tự do",
}
TEN_HUONG_DE = {"mot_chieu": "Cả đơn 1 chiều", "moi_bo": "Mỗi bộ 1 chiều", "tu_do": "Tự do 0° / 180° từng chi tiết"}
TEN_UU_TIEN = {"it_vai": "Ít vải nhất", "re_nhat": "Rẻ nhất", "it_ban": "Ít bàn cắt nhất"}
TEN_Y_BAND = {"TOT": "Tốt", "TRUNG_BINH": "Trung bình", "CANH_BAO": "Cảnh báo"}
CSS_BAO_CAO = """
@page { size: A4 landscape; margin: 10mm; }
* { box-sizing: border-box; }
body { margin: 0 auto; padding: 16px; max-width: 1120px; color: #0f172a; background: #fff;
  font: 13px/1.45 -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
header { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start;
  border-bottom: 2px solid #0f172a; padding-bottom: 10px; }
h1 { margin: 0; font-size: 20px; overflow-wrap: anywhere; }
h2 { margin: 20px 0 8px; font-size: 15px; break-after: avoid; }
h3 { margin: 0 0 6px; font-size: 13px; }
dl { display: grid; grid-template-columns: auto 1fr; gap: 2px 12px; margin: 8px 0 0; }
dt { color: #475569; } dd { margin: 0; overflow-wrap: anywhere; }
.ma { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 11px; }
button { padding: 9px 16px; border: 0; border-radius: 6px; background: #1d4ed8; color: #fff;
  font: 600 13px/1 inherit; white-space: nowrap; cursor: pointer; }
.kpi { display: grid; grid-template-columns: repeat(5, auto); gap: 8px; margin-top: 14px; }
.kpi div { border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px 10px; }
.kpi span { display: block; color: #475569; font-size: 11px; }
.kpi b { font-size: 17px; white-space: nowrap; font-variant-numeric: tabular-nums; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; }
th, td { border: 1px solid #cbd5e1; padding: 5px 7px; text-align: right; }
th { background: #f1f5f9; font-weight: 600; } th:first-child, td:first-child { text-align: left; }
tr, .so-do { break-inside: avoid; } thead { display: table-header-group; }
.so-do { margin-top: 14px; border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px; }
.so-do svg { display: block; width: 100%; height: auto; max-height: 165mm; }
.bao { margin: 12px 0 0; padding: 8px 12px; border: 1px solid; border-radius: 6px; }
.bao ul { margin: 4px 0 0; padding-left: 18px; }
.loi { color: #991b1b; background: #fef2f2; } .dat { color: #065f46; background: #ecfdf5; }
.ghi-chu { color: #475569; font-size: 12px; margin: 6px 0 0; }
.mau { display: inline-block; width: 10px; height: 10px; margin: 0 4px 0 10px; border-radius: 2px; }
@media screen and (max-width: 720px) { .kpi { grid-template-columns: 1fr 1fr; } .cuon { overflow-x: auto; } }
@media print { .no-print { display: none !important; } body { padding: 0; max-width: none; } }
"""


def _chu(v: Any) -> str:
    """Chuỗi an toàn để chèn vào HTML/SVG; None thành gạch ngang."""
    return "—" if v is None else html.escape(str(v), quote=True)


def _so_vn(v: Any, le: int = 2, don_vi: str = "", dau: bool = False) -> str:
    """Số kiểu Việt Nam (1.234,56). Dữ liệu trình duyệt gửi lên không phải số hữu hạn thì trả gạch ngang."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) < 1e15:
        return "—"
    so = f"{v:{'+' if dau else ''},.{le}f}".translate(str.maketrans(",.", ".,"))
    return f"{so}\u00a0{don_vi}" if don_vi else so


def _bang(cot: Sequence[str], dong: Sequence[Sequence[str]]) -> str:
    """Bảng HTML; mọi ô phải được `_chu` / `_so_vn` xử lý trước."""
    dau = "".join(f"<th>{c}</th>" for c in cot)
    than = "".join("<tr>" + "".join(f"<td>{o}</td>" for o in d) + "</tr>" for d in dong)
    return f'<div class="cuon"><table><thead><tr>{dau}</tr></thead><tbody>{than}</tbody></table></div>'


def _ds_dict(v: Any) -> list[Mapping[str, Any]]:
    """Các phần tử là đối tượng trong một danh sách không tin cậy."""
    return [x for x in v if isinstance(x, Mapping)] if isinstance(v, list) else []


def _svg_so_do(sd: Mapping[str, Any], mau_size: Mapping[str, str]) -> str:
    """Vẽ một sơ đồ đã đóng gói bằng SVG nhúng (không cần xmlns): khung vải, mảnh, vùng lỗi, điểm nối vải."""
    dai, kho = sd["dai_mm"], sd["kho_vai"]
    if not dai or not sd["chi_tiet"]:
        return '<p class="ghi-chu">Sơ đồ chưa có lời giải để vẽ.</p>'
    # Mảnh sửa tay có thể nằm ngoài vải: nới khung nhìn để vẫn thấy được
    xs = [x for ct in sd["chi_tiet"] for x, _ in ct["vertices"]]
    ys = [y for ct in sd["chi_tiet"] for _, y in ct["vertices"]]
    x0, x1 = min(0.0, *xs), max(dai, *xs)
    y0, y1 = min(0.0, *ys), max(kho, *ys)
    chu = max((x1 - x0) / 95.0, kho / 60.0)  # cỡ chữ theo mm vải
    noi_vai = (sd["phan_tich"].get("noi_vai") or {}).get("goi_y") or []
    noi_vai = noi_vai[:SO_SPLICE_VE]
    dem_tren = chu * (1.4 * len(noi_vai) + 0.6)
    net = chu / 9.0
    ma_vung = f"vung-loi-{int(sd['index'])}"

    def khung(xa: float, ya: float, xb: float, yb: float, thuoc_tinh: str) -> str:
        """Hình chữ nhật theo tọa độ vải (trục y hướng lên)."""
        return f'<rect x="{xa:.1f}" y="{kho - yb:.1f}" width="{xb - xa:.1f}" height="{yb - ya:.1f}" {thuoc_tinh}/>'

    ra = [
        f'<svg role="img" aria-label="Sơ đồ {int(sd["index"]) + 1}" viewBox="{x0 - chu:.1f} '
        f'{kho - y1 - dem_tren:.1f} {x1 - x0 + 2 * chu:.1f} {y1 - y0 + dem_tren + chu:.1f}">',
        f'<defs><pattern id="{ma_vung}" width="{chu:.1f}" height="{chu:.1f}" patternUnits="userSpaceOnUse" '
        f'patternTransform="rotate(45)"><rect width="{chu / 2:.1f}" height="{chu:.1f}" fill="#dc2626"/></pattern></defs>',
        khung(0.0, 0.0, dai, kho, f'fill="#f8fafc" stroke="#0f172a" stroke-width="{net * 1.5:.2f}"'),
    ]
    xau = set(sd["bad_placements"])
    for ct in sd["chi_tiet"]:
        dinh = " ".join(f"{x:.1f},{kho - y:.1f}" for x, y in ct["vertices"])
        mau = mau_size.get(ct["size"], MAU_SIZE_BAO_CAO[0])
        vien = f'stroke="#dc2626" stroke-width="{net * 3:.2f}"' if ct["idx"] in xau else \
            f'stroke="#0f172a" stroke-width="{net:.2f}"'
        ra.append(f'<polygon points="{dinh}" fill="{mau}" fill-opacity="0.55" {vien}>'
                  f'<title>{_chu(ct["ten"])} {_chu(ct["size"])}</title></polygon>')
    for ct in sd["chi_tiet"]:
        px, py = [p[0] for p in ct["vertices"]], [p[1] for p in ct["vertices"]]
        nhan = f"{ct['ten']} {ct['size']}".strip()
        co = min(chu, (max(px) - min(px)) / (0.62 * max(len(nhan), 1)))
        if co >= chu * 0.45 and max(py) - min(py) >= co * 1.4:  # mảnh quá nhỏ thì chỉ còn màu và <title>
            ra.append(f'<text x="{(max(px) + min(px)) / 2:.1f}" y="{kho - (max(py) + min(py)) / 2 + co * 0.35:.1f}" '
                      f'font-size="{co:.1f}" text-anchor="middle" fill="#0f172a">{_chu(nhan)}</text>')
    for a, b, c, d in sd["vung_loi_vai"] or []:
        # Vùng lỗi có thể khai quá đầu sơ đồ: chỉ vẽ phần nằm trong khung vải
        a, b, c, d = max(a, 0.0), max(b, 0.0), min(c, dai), min(d, kho)
        if c > a and d > b:
            ra.append(khung(a, b, c, d, f'fill="url(#{ma_vung})" fill-opacity="0.75" stroke="#dc2626" '
                                        f'stroke-width="{net * 1.5:.2f}"').replace(
                "/>", "><title>Vùng lỗi vải</title></rect>"))
    for hang, gy in enumerate(noi_vai):
        x = float(gy["x_noi_mm"])
        y_chu = kho - y1 - dem_tren + chu * (1.4 * hang + 1.1)
        neo = "start" if x < x0 + (x1 - x0) * 0.12 else "end" if x > x1 - (x1 - x0) * 0.12 else "middle"
        ra.append(f'<line x1="{x:.1f}" y1="{y_chu + chu * 0.2:.1f}" x2="{x:.1f}" y2="{kho:.1f}" stroke="#92400e" '
                  f'stroke-width="{net * 2.5:.2f}" stroke-dasharray="{chu:.1f} {chu * 0.6:.1f}"/>'
                  f'<text x="{x:.1f}" y="{y_chu:.1f}" font-size="{chu:.1f}" font-weight="700" text-anchor="{neo}" '
                  f'fill="#92400e">SPLICE #{int(gy["thu_tu"])} · x = {_so_vn(x, 0)} mm</text>')
    ra.append("</svg>")
    return "".join(ra)


def _html_shadow(sh: Mapping[str, Any], tong_vai_m: float) -> str:
    """Bảng đối chứng Shadow Mode."""
    ra = "<h2>Shadow Mode: đối chứng với sơ đồ của xưởng</h2>" + _bang(
        ["Chỉ tiêu", "Hệ thống", "Xưởng", "Chênh lệch (dương = có lợi)"],
        [
            ["Tổng vải", _so_vn(sh.get("vai_ai_m"), 2, "m"), _so_vn(sh.get("vai_xuong_m"), 2, "m"),
             f'{_so_vn(sh.get("tiet_kiem_vai_m"), 2, "m", True)} ({_so_vn(sh.get("tiet_kiem_pct"), 2, "%", True)})'],
            ["Hiệu suất", _so_vn(sh.get("hieu_suat_ai_pct"), 2, "%"), _so_vn(sh.get("hieu_suat_xuong_pct"), 2, "%"),
             _so_vn(sh.get("chenh_hieu_suat_pp"), 2, "điểm %", True)],
            ["Tiền vải đơn này", "", "", _so_vn(sh.get("tiet_kiem_dong"), 0, "đ", True)],
            [f'Ước tính một năm ({_so_vn(sh.get("san_luong_nam"), 0)} áo)', "", "",
             _so_vn(sh.get("tiet_kiem_nam_uoc_tinh_dong"), 0, "đ", True)],
        ])
    if sh.get("ket_luan"):
        ra += f'<p class="ghi-chu">{_chu(sh["ket_luan"])}</p>'
    vai = sh.get("vai_ai_m")
    if not isinstance(vai, bool) and isinstance(vai, (int, float)) and math.isfinite(vai) and abs(vai - tong_vai_m) > 0.01:
        ra += ('<p class="ghi-chu"><b>Lưu ý:</b> bảng này được tính trước lần sửa sơ đồ gần nhất '
               f"(hiện tại {_so_vn(tong_vai_m, 2, 'm')}). Hãy chạy lại đối chứng để có số mới.</p>")
    return ra


def _html_pareto(pa: Mapping[str, Any], co_gia: bool = True) -> str:
    """Bảng so 3 mục tiêu; phương án không có lời giải được ghi rõ. Đề không cho giá thì bỏ hai cột chi phí."""
    dong = []
    for p in _ds_dict(pa.get("phuong_an")):
        ma = p.get("uu_tien")
        ten = _chu(p.get("nhan") or (TEN_UU_TIEN.get(ma, ma) if isinstance(ma, str) else None))
        if p.get("hop_le") is not True:
            dong.append([ten, "Không có phương án hợp lệ", *["—"] * 6])
            continue
        dong.append([
            ten, _so_vn(p.get("tong_vai_m"), 2), _so_vn(p.get("dinh_muc_moi_ao_m"), 4), _so_vn(p.get("so_ban"), 0),
            _so_vn(p.get("hieu_suat_tb_pct"), 2), _so_vn(p.get("tong_chi_phi_dong"), 0, "đ"),
            _so_vn(p.get("chenh_vai_m"), 2, "", True), _so_vn(p.get("chenh_chi_phi_dong"), 0, "đ", True)])
    if not dong:
        return ""
    cot = ["Mục tiêu", "Tổng vải (m)", "Định mức (m/áo)", "Số bàn", "Hiệu suất TB (%)", "Tổng chi phí", "Chênh vải (m)", "Chênh chi phí"]
    if not co_gia:
        cot, *dong = ([o for i, o in enumerate(h) if i not in (5, 7)] for h in (cot, *dong))
    return "<h2>Pareto: so 3 mục tiêu</h2>" + _bang(cot, dong)


def _html_da_cuon(mr: Mapping[str, Any]) -> str:
    """Tóm tắt kế hoạch đa khổ cuộn / lô màu."""
    dat = mr.get("hop_le") is True
    ra = "<h2>Đa cuộn: phân bổ theo khổ và lô màu</h2>"
    if not dat:
        ds_loi = mr.get("loi") if isinstance(mr.get("loi"), list) else []
        ra += '<div class="bao loi"><b>Kế hoạch đa cuộn KHÔNG HỢP LỆ</b><ul>' + "".join(
            f"<li>{_chu(x)}</li>" for x in ds_loi) + "</ul></div>"
    ra += (f'<p>Tổng vải <b>{_so_vn(mr.get("tong_vai_m"), 2, "m")}</b> · Đầu cây dư '
           f'<b>{_so_vn(mr.get("tong_dau_cay_du_m"), 2, "m")}</b> · <b>{_so_vn(mr.get("tong_so_ban"), 0)}</b> bàn · '
           f'Cắt/đặt <b>{_so_vn(mr.get("tong_ao_cat"), 0)}/{_so_vn(mr.get("tong_ao_dat"), 0)}</b> áo · '
           f'Chi phí <b>{_so_vn(mr.get("tong_chi_phi_dong"), 0, "đ")}</b></p>')
    dong = [[_chu(n.get("nhom_id")), _chu(n.get("lo_mau")), _so_vn(n.get("kho_vai"), 0), _so_vn(n.get("ton_kho_m"), 1),
             _so_vn(n.get("vai_dung_m"), 2), _so_vn(n.get("dau_cay_du_m"), 2), _so_vn(n.get("so_ban"), 0),
             _so_vn(n.get("chi_phi_dong"), 0, "đ")] for n in _ds_dict(mr.get("nhom"))]
    return ra + (_bang(["Nhóm", "Lô màu", "Khổ (mm)", "Tồn kho (m)", "Vải dùng (m)", "Đầu cây dư (m)", "Số bàn",
                        "Chi phí"], dong) if dong else "")


def _bang_chi_tieu_de(ds_so_do: Sequence[Mapping[str, Any]], dt_bo: Mapping[str, float], giay: float) -> str:
    """Tám chỉ tiêu ở mục 3.2 của đề. `dt_bo` là diện tích một bộ của từng cỡ (mm²)."""
    vai_co: Counter[str] = Counter()
    sp_co: Counter[str] = Counter()
    vai = chiem = 0.0  # mm dài, đã nhân số lớp
    for sd in ds_so_do:
        ca = sum(dt_bo[s] * n for s, n in sd["ty_le"].items())
        vai += sd["dai_mm"] * sd["lop"]
        chiem += ca / sd["kho_vai"] * sd["lop"]
        for s, n in sd["ty_le"].items():  # vải của một sơ đồ chia cho các cỡ theo diện tích chi tiết
            vai_co[s] += sd["dai_mm"] * sd["lop"] * dt_bo[s] * n / ca
            sp_co[s] += n * sd["lop"]
    tung = lambda khoa, chia, le, dv: "; ".join(  # noqa: E731
        f"#{int(sd['index']) + 1}: {_so_vn(sd[khoa] / chia, le, dv)}" for sd in ds_so_do)
    dinh_muc = "; ".join(f"{_chu(s)}: {_so_vn(vai_co[s] / 1000 / n, 4)}" for s, n in sp_co.items() if n)
    return "<h2>Bảng chỉ tiêu</h2>" + _bang(["Chỉ tiêu", "Kết quả"], [
        ["Số lượng sơ đồ", _so_vn(len(ds_so_do), 0)],
        ["Số bàn trải", _so_vn(sum(sd["ban"] for sd in ds_so_do), 0)],
        ["Chiều dài từng sơ đồ", tung("dai_mm", 1000, 3, "m")],
        ["Hiệu suất giác sơ đồ", f"Cả đơn: {_so_vn(100 * chiem / vai, 2, '%')}; " + tung("hieu_suat_pct", 1, 2, "%")],
        ["Tổng lượng vải sử dụng", _so_vn(vai / 1000, 2, "m")],
        ["Định mức (m/sản phẩm)", f"Bình quân: {_so_vn(vai / 1000 / sum(sp_co.values()), 4)}; {dinh_muc}"],
        ["Lượng vải thừa", _so_vn((vai - chiem) / 1000, 2, "m")],
        ["Thời gian xử lý", _so_vn(giay / 60, 2, "phút")],
    ])


def tao_bao_cao_html(
    ten_rap: str,
    cfg: CauHinh,
    erp: Mapping[str, Any],
    ds_so_do: Sequence[Mapping[str, Any]],
    shadow: Mapping[str, Any] | None = None,
    pareto: Mapping[str, Any] | None = None,
    multi_roll: Mapping[str, Any] | None = None,
    thoi_diem: datetime | None = None,
    de: Mapping[str, Any] | None = None,
) -> str:
    """Báo cáo sản xuất A4 một file: không URL ngoài, không script tải thêm, mọi chuỗi đều được escape.

    `ds_so_do` là kết quả của `_dong_goi_so_do`; `shadow`/`pareto`/`multi_roll` là JSON các API tương ứng đã trả.
    `de` (`huong`, `thoi_gian_s`, `dt_bo`) chỉ có khi nhập bằng file đề: thêm bảng chỉ tiêu, bỏ chi phí vì đề không cho giá.
    """
    mau_size = {s: MAU_SIZE_BAO_CAO[i % len(MAU_SIZE_BAO_CAO)] for i, s in enumerate(cfg.sizes)}
    canh_soi = TEN_CANH_SOI.get(cfg.che_do_canh_soi, cfg.che_do_canh_soi)
    if cfg.nghieng_toi_da and cfg.che_do_canh_soi not in ("bon_chieu", "tu_do"):
        canh_soi += f", nghiêng tối đa ±{cfg.nghieng_toi_da:g}°"
    if de:
        canh_soi = TEN_HUONG_DE[de["huong"]]
    if erp["hop_le"]:
        bao = '<div class="bao dat"><b>HỢP LỆ</b>: mọi sơ đồ đạt kiểm tra khe cắt, biên vải và góc canh sợi.</div>'
    else:
        bao = ('<div class="bao loi"><b>KHÔNG HỢP LỆ: không đưa bản này xuống xưởng cắt</b><ul>'
               + "".join(f"<li>{_chu(x)}</li>" for x in erp["loi"]) + "</ul></div>")
    kpi = "".join(f"<div><span>{ten}</span><b>{gt}</b></div>" for ten, gt in (
        ("Tổng vải", _so_vn(erp["tong_vai_m"], 2, "m")),
        ("Định mức mỗi áo", _so_vn(erp["dinh_muc_moi_ao_m"], 4, "m")),
        ("Hiệu suất trung bình", _so_vn(erp["hieu_suat_tb_pct"], 2, "%")),
        ("Số bàn cắt", _so_vn(erp["so_ban"], 0)),
        ("Tổng chi phí", _so_vn(erp["tong_chi_phi_dong"], 0, "VNĐ")),
    )[:4 if de else 5])

    dong, hinh = [], []
    for sd in ds_so_do:
        if de:  # điểm nối vải và lệch màu là gợi ý cho xưởng, đề không hỏi
            sd = {**sd, "phan_tich": {}}
        so = int(sd["index"]) + 1
        ty_le = _chu(", ".join(f"{s}×{n}" for s, n in sd["ty_le"].items() if n))
        noi_vai, y_band = sd["phan_tich"].get("noi_vai"), sd["phan_tich"].get("lech_mau_y")
        chu_y = "—"
        if y_band:
            chu_y = _chu(TEN_Y_BAND.get(y_band.get("muc_do_tong"), y_band.get("muc_do_tong")))
            if y_band.get("so_size_canh_bao"):
                chu_y += f" ({int(y_band['so_size_canh_bao'])} size)"
        q, r = divmod(sd["lop"], sd["ban"])
        lop = " + ".join(_so_vn(q + (i < r), 0) for i in range(sd["ban"])) if de else _so_vn(sd["lop"], 0)
        dong.append([f"#{so}", ty_le, lop, _so_vn(sd["ban"], 0), _so_vn(sd["dai_mm"], 1),
                     _so_vn(sd["hieu_suat_pct"], 2), _so_vn(sd["min_gap_mm"], 4),
                     "Đạt" if sd["hop_le"] else "<b>KHÔNG ĐẠT</b>", chu_y,
                     _so_vn(noi_vai["so_goi_y"], 0) if noi_vai else "—"])
        chu_giai = "".join(f'<span class="mau" style="background:{mau_size[s]}"></span>{_chu(s)}'
                           for s, n in sd["ty_le"].items() if n)
        hinh.append(f'<section class="so-do"><h3>Sơ đồ #{so}: {ty_le} · {_so_vn(sd["lop"], 0)} lớp · dài '
                    f'{_so_vn(sd["dai_mm"], 1, "mm")} · {_so_vn(sd["hieu_suat_pct"], 2, "%")}{chu_giai}</h3>'
                    f"{_svg_so_do(sd, mau_size)}</section>")
    cot = ["Sơ đồ", "Tỷ lệ size", "Lớp từng bàn" if de else "Số lớp", "Số bàn", "Dài (mm)", "Hiệu suất (%)",
           "Khe nhỏ nhất (mm)", "Kiểm định", "Y-band", "Splice Marks"]
    so_cot = 8 if de else 10  # hai cột cuối là gợi ý cho xưởng, đề không hỏi
    bang_so_do = _bang(cot[:so_cot], [d[:so_cot] for d in dong]) if dong else "<p>Chưa có sơ đồ nào.</p>"

    than = "".join((
        f'<header><div><h1>Báo cáo sản xuất: {_chu(ten_rap)}</h1><dl>'
        f"<dt>Canh sợi</dt><dd>{_chu(canh_soi)}</dd>"
        f"<dt>Khổ vải</dt><dd>{_so_vn(float(cfg.kho_vai), 0, 'mm')}</dd>"
        f"<dt>Khe giữa các chi tiết</dt><dd>{'được chạm nhau' if cfg.bien_khe <= KHE_CHAM else 'từ ' + f'{cfg.bien_khe:g}'.replace('.', ',') + ' mm'}</dd>"
        f'<dt>Số áo đặt / cắt</dt><dd>{_so_vn(erp["tong_ao_dat"], 0)} / {_so_vn(erp["tong_ao_cat"], 0)}</dd>'
        f"<dt>Ngày giờ xuất</dt><dd>{(thoi_diem or datetime.now()).strftime('%d/%m/%Y %H:%M:%S')}</dd>"
        f'<dt>Mã lưu vết SHA-256</dt><dd class="ma">{_chu((erp.get("luu_vet") or {}).get("hash_tong"))}</dd>'
        '</dl></div><button type="button" class="no-print" onclick="window.print()">In / Lưu PDF</button></header>',
        bao, f'<div class="kpi">{kpi}</div>',
        _bang_chi_tieu_de(ds_so_do, de["dt_bo"], de["thoi_gian_s"]) if de else "",
        _html_shadow(shadow, float(erp["tong_vai_m"])) if shadow else "",
        _html_pareto(pareto, co_gia=de is None) if pareto else "",
        _html_da_cuon(multi_roll) if multi_roll else "",
        "<h2>Chi tiết sơ đồ cắt</h2>", bang_so_do,
        "" if de else '<p class="ghi-chu">Y-band: mức lệch màu theo khổ vải giữa các chi tiết cùng size. '
        f"Splice Marks: số điểm nối vải gợi ý, hình vẽ tối đa {SO_SPLICE_VE} điểm tốt nhất. "
        "Ô gạch chéo đỏ là vùng lỗi vải.</p>", *hinh,
    ))
    return ('<!DOCTYPE html>\n<html lang="vi"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>Báo cáo sản xuất: {_chu(ten_rap)}</title><style>{CSS_BAO_CAO}</style></head>"
            f"<body>{than}</body></html>\n")


def _slug(ten: str) -> str:
    """Tên file ASCII an toàn, ví dụ 'Áo đầm 01' -> 'ao_dam_01'."""
    khong_dau = unicodedata.normalize("NFKD", ten.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", khong_dau.lower()).strip("_")[:60].strip("_") or "rap"


def _xu_ly_xuat_bao_cao(payload: Mapping[str, Any], kho_phien: KhoPhien) -> dict[str, Any]:
    """Xử lý `POST /api/export-report`: dựng báo cáo HTML từ trạng thái hiện tại của phiên."""
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        raise LoiYeuCau("Thiếu 'session_id'")
    kem = {k: payload.get(k) for k in ("shadow", "pareto", "multi_roll")}
    for ten, gia_tri in kem.items():
        if gia_tri is not None and not isinstance(gia_tri, dict):
            raise LoiYeuCau(f"Trường '{ten}' phải là đối tượng JSON hoặc null")
    phien = kho_phien.lay(session_id)
    if phien is None:
        raise LoiYeuCau("Phiên làm việc không tồn tại hoặc đã hết hạn", HTTPStatus.NOT_FOUND)
    with phien.lock:
        da_giac = dict(phien.da_giac)

    erp = xuat_bao_gia_erp(phien.rap_cat, phien.ke_hoach, da_giac, phien.cfg_goc, uu_tien=phien.uu_tien,
                           meta={"ten_rap": phien.ten_rap, "session_id": phien.session_id})
    ds_so_do = [
        _dong_goi_so_do(i, ty_le, *phien.ke_hoach[ty_le], da_giac[ty_le], phien.rap_cat, phien.cfg_chay,
                        phien.quy_tac_mo_rong)
        for i, ty_le in enumerate(phien.ds_ty_le)
    ]
    de = None
    if phien.thong_tin_de:
        sizes = phien.cfg_chay.sizes
        don_vi = {s: tuple(int(s == x) for x in sizes) for s in sizes}
        de = {**phien.thong_tin_de, "dt_bo": {s: dien_tich(phien.rap_cat, v, phien.cfg_chay) for s, v in don_vi.items()}}
    noi_dung = tao_bao_cao_html(phien.ten_rap, phien.cfg_chay, erp, ds_so_do, **kem, de=de)
    return {
        "ten_file": f"bao_cao_san_xuat_{_slug(phien.ten_rap)}.html",
        "html": noi_dung,
        "noi_dung_base64": base64.b64encode(noi_dung.encode("utf-8")).decode("ascii"),
        "so_so_do": len(ds_so_do),
    }


class GiacHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer có kho phiên LRU riêng cho mỗi thực thể server."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int], handler_cls: type[BaseHTTPRequestHandler],
                 quiet: bool = False) -> None:
        self.kho_phien = KhoPhien(MAX_SESSIONS)
        self.quiet = quiet
        super().__init__(server_address, handler_cls)


class GiacRequestHandler(BaseHTTPRequestHandler):
    """Xử lý tài nguyên tĩnh (chống path traversal) và các API JSON Bước 12."""

    server: GiacHTTPServer
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        if not getattr(self.server, "quiet", False):
            super().log_message(fmt, *args)

    def _gui_bytes(self, status: int, data: bytes, content_type: str,
                   extra_headers: Mapping[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _gui_json(self, status: int, obj: Any) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._gui_bytes(status, raw, "application/json; charset=utf-8")

    def _doc_json(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise LoiYeuCau("Thiếu header Content-Length", HTTPStatus.BAD_REQUEST)
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise LoiYeuCau("Header Content-Length không hợp lệ", HTTPStatus.BAD_REQUEST) from exc
        if length < 0 or length > MAX_BODY_BYTES:
            raise LoiYeuCau(f"Kích thước dữ liệu vượt giới hạn ({MAX_BODY_BYTES // (1024 * 1024)} MB)",
                            HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        body = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LoiYeuCau(f"Nội dung JSON không hợp lệ: {exc}", HTTPStatus.BAD_REQUEST) from exc
        if not isinstance(data, dict):
            raise LoiYeuCau("Thân yêu cầu phải là đối tượng JSON", HTTPStatus.BAD_REQUEST)
        return data

    def _phuc_vu_tinh(self, rel_path: str) -> None:
        """Phục vụ tệp trong `web/static/`, chặn tuyệt đối mọi kiểu path traversal."""
        decoded = urllib.parse.unquote(rel_path)
        if "\x00" in decoded or "\\" in decoded or decoded.startswith("/"):
            self._gui_json(HTTPStatus.FORBIDDEN, {"loi": "Đường dẫn không hợp lệ"})
            return
        parts = [p for p in decoded.split("/") if p != ""]
        if not parts or any(p in (".", "..") for p in parts):
            self._gui_json(HTTPStatus.FORBIDDEN, {"loi": "Truy cập bị từ chối"})
            return
        try:
            target = (STATIC_DIR.joinpath(*parts)).resolve()
        except OSError:
            self._gui_json(HTTPStatus.BAD_REQUEST, {"loi": "Đường dẫn không hợp lệ"})
            return
        if not target.is_relative_to(STATIC_DIR):
            self._gui_json(HTTPStatus.FORBIDDEN, {"loi": "Truy cập ngoài thư mục tĩnh bị chặn"})
            return
        if not target.is_file():
            self._gui_json(HTTPStatus.NOT_FOUND, {"loi": "Không tìm thấy tệp tĩnh"})
            return
        mime = MIME_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._gui_bytes(HTTPStatus.OK, target.read_bytes(), mime)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        try:
            if path in ("/", "/index.html"):
                self._phuc_vu_tinh("index.html")
                return
            if path.startswith("/static/"):
                self._phuc_vu_tinh(path[len("/static/"):])
                return
            if path == "/api/health":
                self._gui_json(HTTPStatus.OK, {"ok": True, "phien_ban": xuat_mod._phien_ban()})
                return
            if path == "/api/presets":
                self._gui_json(HTTPStatus.OK, {"presets": liet_ke_presets()})
                return
            if path == "/api/de-co-san":
                self._gui_json(HTTPStatus.OK, {"ten": _liet_ke_de()})
                return
            if path.startswith("/api/de-co-san/"):
                ten = urllib.parse.unquote(path[len("/api/de-co-san/"):])
                if ten not in _liet_ke_de():  # chỉ nhận đúng tên đã liệt kê nên không thoát được khỏi thư mục
                    raise LoiYeuCau(f"Không có file đề '{ten}'", HTTPStatus.NOT_FOUND)
                self._gui_bytes(HTTPStatus.OK, (DE_CO_SAN_DIR / ten).read_bytes(), MIME_TYPES[".json"])
                return
            self._gui_json(HTTPStatus.NOT_FOUND, {"loi": f"Không tìm thấy đường dẫn '{path}'"})
        except LoiYeuCau as exc:
            self._gui_json(exc.status, {"loi": exc.thong_bao})
        except Exception as exc:
            self._gui_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"loi": f"Lỗi máy chủ: {exc}"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        try:
            if path == "/api/plan":
                self._api_plan()
            elif path == "/api/de":
                self._gui_json(HTTPStatus.OK, _xu_ly_doc_de(self._doc_json()))
            elif path == "/api/hinh-dau-vao":
                self._gui_json(HTTPStatus.OK, _xu_ly_hinh_dau_vao(self._doc_json()))
            elif path == "/api/phuong-an":
                self._gui_json(HTTPStatus.OK, _xu_ly_phuong_an(self._doc_json(), self.server.kho_phien))
            elif path == "/api/plan/multi-roll":
                self._api_plan_multi_roll()
            elif path == "/api/plan/multi-fabric":
                self._api_plan_multi_fabric()
            elif path == "/api/cnc-path":
                self._api_cnc_path()
            elif path == "/api/precosting":
                self._api_precosting()
            elif path == "/api/shadow-compare":
                self._api_shadow_compare()
            elif path == "/api/recheck":
                self._api_recheck()
            elif path in ("/api/pin-renest", "/api/optimize-marker"):
                self._gui_json(HTTPStatus.OK, _xu_ly_sua_so_do(
                    self._doc_json(), self.server.kho_phien, khoa_manh=path == "/api/pin-renest"))
            elif path == "/api/pareto":
                self._gui_json(HTTPStatus.OK, _xu_ly_pareto(self._doc_json()))
            elif path == "/api/export-report":
                self._gui_json(HTTPStatus.OK, _xu_ly_xuat_bao_cao(self._doc_json(), self.server.kho_phien))
            elif path == "/api/export":
                self._api_export()
            elif path == "/api/export-de":
                raw, ten = _xu_ly_xuat_de(self._doc_json(), self.server.kho_phien)
                self._gui_bytes(HTTPStatus.OK, raw, MIME_TYPES[".json"], extra_headers={
                    "Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(ten)}"})
            elif path == "/api/erp/quote":
                self._api_erp_quote()
            else:
                self._gui_json(HTTPStatus.NOT_FOUND, {"loi": f"Không tìm thấy API '{path}'"})
        except LoiYeuCau as exc:
            self._gui_json(exc.status, {"loi": exc.thong_bao})
        except Exception as exc:
            self._gui_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"loi": f"Lỗi xử lý máy chủ: {exc}"})

    def _api_plan(self) -> None:
        payload = self._doc_json()
        phien, erp, dung_tu_nhien, so_lan_giac, thoi_gian_s = _xu_ly_chay_ke_hoach(payload)
        self.server.kho_phien.luu(phien)

        ten_ct = sorted({ct.ten for ds in phien.rap_cat.values() for ct in ds})
        self._gui_json(HTTPStatus.OK, {
            "session_id": phien.session_id,
            "ten_rap": phien.ten_rap,
            "sizes": phien.cfg_chay.sizes,
            "ten_chi_tiet": ten_ct,
            "ma_vai_co_san": phien.ma_vai_co_san,
            "goc_cho_phep": list(goc_cho_phep(phien.cfg_chay)),
            "quy_tac_mo_rong": _hien_thi_quy_tac_mo_rong(phien.cfg_goc, phien.quy_tac_mo_rong),
            "quy_tac_chua_ap_dung": canh_bao_quy_tac_chua_ap_dung(payload),
            "de": phien.thong_tin_de,
            "erp": erp,
            "dung_tu_nhien": dung_tu_nhien,
            "so_lan_giac": so_lan_giac,
            "thoi_gian_s": round(thoi_gian_s, 3),
            "so_do": _dong_goi_phien(phien),
            "phuong_an": _tom_tat_phuong_an(phien),
        })

    def _api_precosting(self) -> None:
        payload = self._doc_json()
        self._gui_json(HTTPStatus.OK, _xu_ly_precosting(payload))

    def _api_shadow_compare(self) -> None:
        payload = self._doc_json()
        self._gui_json(HTTPStatus.OK, _xu_ly_shadow_compare(payload, kho_phien=self.server.kho_phien))

    def _api_plan_multi_roll(self) -> None:
        payload = self._doc_json()
        self._gui_json(HTTPStatus.OK, _xu_ly_multi_roll(payload))

    def _api_plan_multi_fabric(self) -> None:
        payload = self._doc_json()
        self._gui_json(HTTPStatus.OK, _xu_ly_multi_fabric(payload))

    def _api_cnc_path(self) -> None:
        """Đường chạy không của đầu cắt trước và sau tối ưu, cho sơ đồ trong phiên hoặc `vi_tri` đang sửa tay."""
        payload = self._doc_json()
        session_id = payload.get("session_id")
        if not isinstance(session_id, str) or not session_id:
            raise LoiYeuCau("Thiếu 'session_id'")
        phien = self.server.kho_phien.lay(session_id)
        if phien is None:
            raise LoiYeuCau("Phiên làm việc không tồn tại hoặc đã hết hạn", HTTPStatus.NOT_FOUND)
        idx, ty_le = _tim_ty_le_phien(phien, payload)
        if payload.get("vi_tri") is not None:
            sd, _ = _dung_so_do_tu_vi_tri(ty_le, payload["vi_tri"], phien.rap_cat, phien.cfg_chay)
        else:
            with phien.lock:
                sd = phien.da_giac[ty_le]
        self._gui_json(HTTPStatus.OK, {
            "session_id": phien.session_id, "so_do_index": idx,
            **xuat_mod.so_sanh_lo_trinh_cnc(sd, phien.rap_cat),
        })

    def _api_recheck(self) -> None:
        payload = self._doc_json()
        session_id = payload.get("session_id")
        if not isinstance(session_id, str) or not session_id:
            raise LoiYeuCau("Thiếu 'session_id'")
        phien = self.server.kho_phien.lay(session_id)
        if phien is None:
            raise LoiYeuCau("Phiên làm việc không tồn tại hoặc đã hết hạn", HTTPStatus.NOT_FOUND)

        idx, ty_le = _tim_ty_le_phien(phien, payload)

        # Hỗ trợ tùy chọn reset về vị trí gốc sau giác
        if payload.get("dat_lai_goc") is True:
            sd_moi = phien.so_do_goc[ty_le]
            hinh = hinh_theo_ma(phien.rap_cat)
            all_verts = [[[float(x), float(y)] for x, y in dinh_dat(hinh[vt.ma], vt)] for vt in sd_moi.vi_tri]
        else:
            sd_moi, all_verts = _dung_so_do_tu_vi_tri(ty_le, payload.get("vi_tri"), phien.rap_cat, phien.cfg_chay)

        kq_kiem = kiem_so_do_chi_tiet(phien.rap_cat, sd_moi, phien.cfg_chay)

        luu_vao_phien = bool(payload.get("luu_vao_phien", True))
        if payload.get("chi_luu_khi_hop_le") is True and not kq_kiem["hop_le"]:
            luu_vao_phien = False  # trang web sẽ trả sơ đồ về bản hợp lệ đang có trong phiên
        with phien.lock:
            da_giac_moi = dict(phien.da_giac)
            da_giac_moi[ty_le] = sd_moi
            if luu_vao_phien:
                phien.da_giac[ty_le] = sd_moi

        erp_moi = xuat_bao_gia_erp(
            phien.rap_cat,
            phien.ke_hoach,
            da_giac_moi,
            phien.cfg_goc,
            uu_tien=phien.uu_tien,
            meta={"ten_rap": phien.ten_rap, "session_id": phien.session_id, "da_sua_tay": True},
        )

        lop, ban = phien.ke_hoach[ty_le]
        so_do_goi = _dong_goi_so_do(
            idx, ty_le, lop, ban, sd_moi, phien.rap_cat, phien.cfg_chay, phien.quy_tac_mo_rong
        )

        self._gui_json(HTTPStatus.OK, {
            "session_id": phien.session_id,
            "so_do_index": idx,
            "ty_le": dict(zip(phien.cfg_chay.sizes, ty_le)),
            "dai_mm": round(float(sd_moi.dai), 6),
            "hieu_suat": round(float(sd_moi.hieu_suat), 6),
            "hieu_suat_pct": round(float(sd_moi.hieu_suat) * 100.0, 2),
            "hop_le": kq_kiem["hop_le"],
            "da_luu": luu_vao_phien,
            "min_gap_mm": round(kq_kiem["min_gap_mm"], 6) if kq_kiem["min_gap_mm"] is not None else None,
            "loi": kq_kiem["loi"],
            "bad_placements": kq_kiem["bad_placements"],
            "vertices": all_verts,
            "chi_tiet": so_do_goi["chi_tiet"],
            "phan_tich": so_do_goi["phan_tich"],
            "tong_vai_m": erp_moi["tong_vai_m"],
            "tong_chi_phi_dong": erp_moi["tong_chi_phi_dong"],
            "erp": erp_moi,
        })

    def _api_export(self) -> None:
        payload = self._doc_json()
        session_id = payload.get("session_id")
        if not isinstance(session_id, str) or not session_id:
            raise LoiYeuCau("Thiếu 'session_id'")
        phien = self.server.kho_phien.lay(session_id)
        if phien is None:
            raise LoiYeuCau("Phiên làm việc không tồn tại hoặc đã hết hạn", HTTPStatus.NOT_FOUND)

        idx, ty_le = _tim_ty_le_phien(phien, payload)
        dinh_dang = payload.get("dinh_dang")
        if not isinstance(dinh_dang, str) or not dinh_dang.strip():
            raise LoiYeuCau("Thiếu 'dinh_dang' (dxf | svg | plt | cut | json)")

        if payload.get("vi_tri") is not None:
            sd, _ = _dung_so_do_tu_vi_tri(ty_le, payload["vi_tri"], phien.rap_cat, phien.cfg_chay)
        else:
            with phien.lock:
                sd = phien.da_giac[ty_le]

        toi_uu_cnc = payload.get("toi_uu_cnc", True)
        if not isinstance(toi_uu_cnc, bool):
            raise LoiYeuCau("Trường 'toi_uu_cnc' phải là boolean (true/false)")
        raw, content_type, filename, extra_headers = _xuat_tep(
            phien, idx, ty_le, sd, dinh_dang, toi_uu_cnc=toi_uu_cnc
        )
        headers = {"Content-Disposition": f'attachment; filename="{filename}"', **extra_headers}
        self._gui_bytes(
            HTTPStatus.OK,
            raw,
            content_type,
            extra_headers=headers,
        )

    def _api_erp_quote(self) -> None:
        payload = self._doc_json()
        _, erp, _, _, _ = _xu_ly_chay_ke_hoach(payload)
        self._gui_json(HTTPStatus.OK, erp)


def tao_server(host: str = "127.0.0.1", port: int = 0, quiet: bool = False) -> GiacHTTPServer:
    """Tạo thực thể HTTP server (port=0 chọn cổng trống ngẫu nhiên, tiện cho test tự động)."""
    return GiacHTTPServer((host, port), GiacRequestHandler, quiet=quiet)


def chay_server(host: str = "127.0.0.1", port: int = 8765, quiet: bool = False) -> None:
    """Chạy máy chủ Web tương tác cho tới khi nhấn Ctrl+C."""
    srv = tao_server(host=host, port=port, quiet=quiet)
    addr, actual_port = srv.server_address[:2]
    print(f"Đang chạy Giao diện Giác Sơ Đồ tại http://{addr}:{actual_port}  (nhấn Ctrl+C để dừng)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng máy chủ Web.")
    finally:
        srv.server_close()
