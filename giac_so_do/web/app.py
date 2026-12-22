"""Bước 12: Máy chủ Web tương tác (ThreadingHTTPServer thuần stdlib) + API sửa tay/kiểm khe/xuất file/ERP.

Khởi chạy:
    uv run python -m web --port 8765

Dùng trong test tự động:
    server = tao_server(host="127.0.0.1", port=0)
"""
from __future__ import annotations

import base64
import dataclasses
import json
import math
import tempfile
import threading
import time
import urllib.parse
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Mapping, Sequence

import ezdxf

from giac import xuat as xuat_mod
from giac.cau_hinh import CauHinh
from giac.doc_rap import ChiTiet, doc_rap
from giac.erp import doc_don_erp, kiem_so_do_chi_tiet, xuat_bao_gia_erp
from giac.giac import SoDo, ViTri, dinh_dat, hinh_theo_ma
from giac.hinh_hoc import doi, trong_tam, xoay
from giac.ke_hoach import KeHoach
from giac.quy_tac import ap_dung_do_co, goc_cho_phep
from giac.rap_mau import tao_rap_mau
from giac.ty_le import TyLe, dien_tich
from giac.vong_lap import toi_uu

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = (WEB_DIR / "static").resolve()
PROJECT_DIR = WEB_DIR.parent  # giac_so_do/
GD3_DXF_DIR = (PROJECT_DIR / "ket_qua" / "gd3" / "dxf").resolve()
CACHE_WEB_DIR = (PROJECT_DIR / "ket_qua" / "cache_web").resolve()

MAX_BODY_BYTES = 32 * 1024 * 1024  # 32 MB
MAX_SESSIONS = 32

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
        }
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
    """Đọc bộ rập từ `dxf_text`, `dxf_base64`, hoặc `preset` (`rap_mau` / `gd3/<file>.dxf`)."""
    raw_ti_le = payload.get("ti_le", 1.0)
    if raw_ti_le is None:
        ti_le = 1.0
    elif isinstance(raw_ti_le, (int, float)) and not isinstance(raw_ti_le, bool) and math.isfinite(float(raw_ti_le)) and float(raw_ti_le) > 0:
        ti_le = float(raw_ti_le)
    else:
        raise LoiYeuCau(f"Hệ số đơn vị 'ti_le' không hợp lệ: {raw_ti_le!r}")

    dxf_text = payload.get("dxf_text")
    dxf_b64 = payload.get("dxf_base64")
    preset = payload.get("preset")

    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            if isinstance(dxf_text, str) and dxf_text.strip():
                ten_file = str(tmp_dir / "upload.dxf")
                Path(ten_file).write_text(dxf_text, encoding="utf-8")
                ten_rap = str(payload.get("ten_file") or "DXF tải lên")
                return doc_rap(ten_file, cfg.sizes, ti_le=ti_le, dung_sai=cfg.dung_sai_cong), ten_rap

            if isinstance(dxf_b64, str) and dxf_b64.strip():
                try:
                    raw = base64.b64decode(dxf_b64.strip(), validate=True)
                except Exception as exc:
                    raise LoiYeuCau(f"Nội dung 'dxf_base64' không hợp lệ: {exc}") from exc
                ten_file = str(tmp_dir / "upload_b64.dxf")
                Path(ten_file).write_bytes(raw)
                ten_rap = str(payload.get("ten_file") or "DXF tải lên (base64)")
                return doc_rap(ten_file, cfg.sizes, ti_le=ti_le, dung_sai=cfg.dung_sai_cong), ten_rap

            preset_id = (preset or "rap_mau").strip() if isinstance(preset, str) else "rap_mau"
            if preset_id == "rap_mau":
                ten_file = str(tmp_dir / "rap_mau.dxf")
                tao_rap_mau(ten_file, cfg.sizes)
                return doc_rap(ten_file, cfg.sizes, ti_le=1.0, dung_sai=cfg.dung_sai_cong), "rap_mau"

            if preset_id.startswith("gd3/"):
                ten_tep = preset_id[4:]
                if not ten_tep or "/" in ten_tep or "\\" in ten_tep or ".." in ten_tep:
                    raise LoiYeuCau(f"Tên preset không hợp lệ: {preset_id!r}", HTTPStatus.BAD_REQUEST)
                path = (GD3_DXF_DIR / ten_tep).resolve()
                if not path.is_relative_to(GD3_DXF_DIR) or path.suffix.lower() != ".dxf" or not path.is_file():
                    raise LoiYeuCau(f"Không tìm thấy preset '{preset_id}'", HTTPStatus.NOT_FOUND)
                return doc_rap(str(path), cfg.sizes, ti_le=ti_le, dung_sai=cfg.dung_sai_cong), preset_id

            raise LoiYeuCau(f"Preset không hỗ trợ: {preset_id!r}", HTTPStatus.NOT_FOUND)
    except LoiYeuCau:
        raise
    except (ValueError, ezdxf.DXFError, OSError) as exc:
        raise LoiYeuCau(f"Lỗi đọc rập DXF: {exc}", HTTPStatus.BAD_REQUEST) from exc


def _dong_goi_so_do(
    idx: int,
    ty_le: TyLe,
    lop: int,
    ban: int,
    sd: SoDo,
    rap_cat: Mapping[str, Sequence[ChiTiet]],
    cfg_chay: CauHinh,
) -> dict[str, Any]:
    """Chuyển 1 sơ đồ sang JSON cho trình duyệt vẽ & kéo thả."""
    hinh = hinh_theo_ma(rap_cat)
    kq_kiem = kiem_so_do_chi_tiet(rap_cat, sd, cfg_chay)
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
        "goc_cho_phep": list(goc_cho_phep(cfg_chay)),
        "min_gap_mm": round(kq_kiem["min_gap_mm"], 6) if kq_kiem["min_gap_mm"] is not None else None,
        "hop_le": kq_kiem["hop_le"],
        "loi": kq_kiem["loi"],
        "bad_placements": kq_kiem["bad_placements"],
        "chi_tiet": ds_ct,
    }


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
) -> tuple[bytes, str, str]:
    """Trả về `(bytes_noi_dung, content_type, filename)` cho 4 định dạng `dxf|svg|plt|json`."""
    fmt = dinh_dang.strip().lower()
    if fmt not in ("dxf", "svg", "plt", "json"):
        raise LoiYeuCau(f"Định dạng xuất '{dinh_dang}' không hỗ trợ (chỉ nhận: dxf, svg, plt, json)")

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
                )
            return (
                (Path(tmp) / f"{ten_goc}.svg").read_bytes(),
                "image/svg+xml; charset=utf-8",
                f"{ten_goc}.svg",
            )

    if fmt == "plt":
        with tempfile.TemporaryDirectory() as tmp:
            out_plt = Path(tmp) / f"{ten_goc}.plt"
            xuat_mod.xuat_plt(sd, phien.rap_cat, phien.cfg_chay, out_plt)
            return out_plt.read_bytes(), "application/vnd.hp-hpgl; charset=ascii", f"{ten_goc}.plt"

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
        "so_do_xuat": _dong_goi_so_do(idx, ty_le, lop, ban, sd, phien.rap_cat, phien.cfg_chay),
    }
    raw = json.dumps(goi_json, ensure_ascii=False, indent=2).encode("utf-8")
    return raw, "application/json; charset=utf-8", f"bao_gia_erp_{ten_goc}.json"


def _xu_ly_chay_ke_hoach(payload: Mapping[str, Any]) -> tuple[PhienLamViec, dict[str, Any], bool, int, float]:
    """Đọc cấu hình ERP + rập, áp bù độ co 1 lần, chạy `toi_uu`, tạo phiên và báo giá ERP."""
    try:
        cfg_goc, uu_tien = doc_don_erp(payload)
    except ValueError as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc

    cache_an_toan = _chuan_hoa_cache_web(cfg_goc.thu_muc_cache)
    if cache_an_toan != cfg_goc.thu_muc_cache:
        cfg_goc = dataclasses.replace(cfg_goc, thu_muc_cache=cache_an_toan)

    rap, ten_rap = _doc_rap_tu_yeu_cau(payload, cfg_goc)

    if cfg_goc.do_co_x or cfg_goc.do_co_y:
        rap_cat = ap_dung_do_co(rap, cfg_goc)
        cfg_chay = dataclasses.replace(cfg_goc, do_co_x=0.0, do_co_y=0.0)
    else:
        rap_cat = rap
        cfg_chay = cfg_goc

    bat_dau = time.monotonic()
    try:
        ke_hoach, da_giac, xong = toi_uu(rap_cat, cfg_chay, uu_tien, in_ra=lambda _s: None)
    except (ValueError, FileNotFoundError, TimeoutError) as exc:
        raise LoiYeuCau(str(exc), HTTPStatus.BAD_REQUEST) from exc
    except RuntimeError as exc:
        raise LoiYeuCau(f"Lỗi bộ giác nest: {exc}", HTTPStatus.UNPROCESSABLE_ENTITY) from exc
    thoi_gian_s = time.monotonic() - bat_dau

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
            if path == "/api/presets":
                self._gui_json(HTTPStatus.OK, {"presets": liet_ke_presets()})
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
            elif path == "/api/recheck":
                self._api_recheck()
            elif path == "/api/export":
                self._api_export()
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

        ds_so_do = []
        for idx, ty_le in enumerate(phien.ds_ty_le):
            lop, ban = phien.ke_hoach[ty_le]
            sd = phien.da_giac[ty_le]
            ds_so_do.append(_dong_goi_so_do(idx, ty_le, lop, ban, sd, phien.rap_cat, phien.cfg_chay))

        ten_ct = sorted({ct.ten for ds in phien.rap_cat.values() for ct in ds})
        self._gui_json(HTTPStatus.OK, {
            "session_id": phien.session_id,
            "ten_rap": phien.ten_rap,
            "sizes": phien.cfg_chay.sizes,
            "ten_chi_tiet": ten_ct,
            "goc_cho_phep": list(goc_cho_phep(phien.cfg_chay)),
            "erp": erp,
            "dung_tu_nhien": dung_tu_nhien,
            "so_lan_giac": so_lan_giac,
            "thoi_gian_s": round(thoi_gian_s, 3),
            "so_do": ds_so_do,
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

        luu_vao_phien = payload.get("luu_vao_phien", True)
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
        so_do_goi = _dong_goi_so_do(idx, ty_le, lop, ban, sd_moi, phien.rap_cat, phien.cfg_chay)

        self._gui_json(HTTPStatus.OK, {
            "session_id": phien.session_id,
            "so_do_index": idx,
            "ty_le": dict(zip(phien.cfg_chay.sizes, ty_le)),
            "dai_mm": round(float(sd_moi.dai), 6),
            "hieu_suat": round(float(sd_moi.hieu_suat), 6),
            "hieu_suat_pct": round(float(sd_moi.hieu_suat) * 100.0, 2),
            "hop_le": kq_kiem["hop_le"],
            "min_gap_mm": round(kq_kiem["min_gap_mm"], 6) if kq_kiem["min_gap_mm"] is not None else None,
            "loi": kq_kiem["loi"],
            "bad_placements": kq_kiem["bad_placements"],
            "vertices": all_verts,
            "chi_tiet": so_do_goi["chi_tiet"],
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
            raise LoiYeuCau("Thiếu 'dinh_dang' (dxf | svg | plt | json)")

        if payload.get("vi_tri") is not None:
            sd, _ = _dung_so_do_tu_vi_tri(ty_le, payload["vi_tri"], phien.rap_cat, phien.cfg_chay)
        else:
            with phien.lock:
                sd = phien.da_giac[ty_le]

        raw, content_type, filename = _xuat_tep(phien, idx, ty_le, sd, dinh_dang)
        self._gui_bytes(
            HTTPStatus.OK,
            raw,
            content_type,
            extra_headers={"Content-Disposition": f'attachment; filename="{filename}"'},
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
