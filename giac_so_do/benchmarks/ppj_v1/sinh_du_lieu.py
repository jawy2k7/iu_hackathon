"""Trình sinh bộ dữ liệu chuẩn hóa PPJ-Bench v1 (DXF AAMA đa size + ESICUP SOTA + SHA-256 manifest).

Chạy (bằng venv có GarmentCode ở benchmarks_raw/.venv để sinh đầy đủ cả GarmentCode + ESICUP + train):
    MPLCONFIGDIR=/tmp/mpl /Users/macc/hackathon/benchmarks_raw/.venv/bin/python \
        /Users/macc/hackathon/giac-so-do/giac_so_do/benchmarks/ppj_v1/sinh_du_lieu.py --tang core
    (hoặc --tang full để sinh đủ 60 mã hàng PPJ-Full)

Mọi file DXF sinh ra đều được đọc ngược ngay bằng `giac.doc_rap.doc_rap` để kiểm tra:
- 0 lỗi tự cắt, đủ 100% size và chi tiết;
- sai số diện tích roundtrip < 1e-5;
- mọi chi tiết vừa khổ vải ở 0° (kể cả sau khi bù độ co vải).
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
import types
from pathlib import Path
from typing import Any, Mapping, Sequence

import ezdxf

GOC_GIAC = Path(__file__).resolve().parents[2]
GOC_REPO = GOC_GIAC.parent
GOC_WS = GOC_REPO.parent
THU_MUC_RAW = GOC_WS / "benchmarks_raw"
THU_MUC_TRAIN = GOC_WS / "ITHackathon" / "train"
THU_MUC_RA_MAC_DINH = GOC_GIAC / "ket_qua" / "ppj_v1"

if str(GOC_GIAC) not in sys.path:
    sys.path.insert(0, str(GOC_GIAC))

from benchmarks.ppj_v1.danh_muc import (  # noqa: E402
    BANG_NHAY_THEO_TEN,
    ESICUP_SOTA,
    MaHangPPJ,
    lay_danh_muc,
)
from giac.doc_rap import (  # noqa: E402
    LAYER_CANH_SOI,
    LAYER_CAT,
    LAYER_DAU_BAM,
    doc_rap,
)
from giac.hinh_hoc import (  # noqa: E402
    DaGiac,
    Diem,
    dien_tich,
    dien_tich_co_dau,
    hop_bao,
    lam_sach,
    phong,
    phong_xy,
    tu_cat,
    ve_goc,
)

# Các khóa số đo cơ thể GarmentCode chia theo trục dọc (chiều cao) và trục ngang (vòng đo)
KHOA_DOC_GC = {
    "height", "head_l", "waist_line", "hips_line", "bust_line",
    "vert_bust_line", "waist_over_bust_line", "armscye_depth",
    "crotch_hip_diff", "arm_length",
}
KHOA_NGANG_GC = {
    "bust", "underbust", "waist", "hips", "back_width", "waist_back_width",
    "hip_back_width", "shoulder_w", "neck_w", "bust_points", "bum_points",
    "leg_circ", "wrist",
}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _chuan_hoa_da_giac(pts: Sequence[Diem], min_canh: float = 0.25) -> DaGiac:
    """Làm sạch đa giác: bỏ đỉnh trùng/quá gần, bảo đảm ngược chiều kim đồng hồ và không tự cắt."""
    sach = list(lam_sach([(float(x), float(y)) for x, y in pts]))
    if len(sach) < 3:
        raise ValueError("Đa giác có dưới 3 đỉnh sau khi làm sạch")
    # Rút gọn các cạnh vi mô < min_canh mm (thường sinh ra gần mũi chiết ly) để tránh nhiễu số
    loc: list[Diem] = [sach[0]]
    for p in sach[1:]:
        if math.hypot(p[0] - loc[-1][0], p[1] - loc[-1][1]) >= min_canh:
            loc.append(p)
    if len(loc) >= 3 and math.hypot(loc[-1][0] - loc[0][0], loc[-1][1] - loc[0][1]) < min_canh:
        loc.pop()
    kq = lam_sach(loc) if len(loc) >= 3 else tuple(sach)
    if dien_tich_co_dau(kq) < 0:
        kq = tuple(reversed(kq))
    if tu_cat(kq):
        # Thử giữ nguyên tập đỉnh gốc chưa lọc min_canh
        kq2 = tuple(reversed(sach)) if dien_tich_co_dau(sach) < 0 else tuple(sach)
        if not tu_cat(kq2):
            return kq2
        raise ValueError("Đa giác tự cắt nhau sau khi chuẩn hóa")
    return kq


def _hinh_chu_nhat(rong: float, cao: float) -> DaGiac:
    return ((0.0, 0.0), (rong, 0.0), (rong, cao), (0.0, cao))


def _tui_sau_jeans(rong: float, cao: float) -> DaGiac:
    """Hình ngũ giác túi sau quần jeans 5 túi chuẩn (đáy nhọn chữ V)."""
    vai = 0.78 * cao
    return (
        (0.0, vai),
        (0.0, cao),
        (rong, cao),
        (rong, vai),
        (0.5 * rong, 0.0),
    )


def _j_fly_jeans(rong: float, cao: float) -> DaGiac:
    """Nẹp khóa kéo J-fly đặc trưng quần jeans (bo cong một góc)."""
    return (
        (0.0, 0.0),
        (0.65 * rong, 0.0),
        (0.92 * rong, 0.08 * cao),
        (rong, 0.22 * cao),
        (rong, cao),
        (0.0, cao),
    )


def _chi_tiet_phu_theo_kieu(kieu: str, kx: float, ky: float) -> list[tuple[str, DaGiac, int, str]]:
    """Các chi tiết phụ thực tế xưởng PPJ (túi, nẹp khóa, ba-ghết, cầu vai) tỷ lệ theo size.

    Trả về list (tên, đa giác mm, số lượng, hướng canh sợi 'X' hoặc 'Y').
    """
    if kieu == "jeans_5pocket":
        return [
            ("back_pocket", _tui_sau_jeans(148.0 * ky, 162.0 * kx), 2, "Y"),
            ("front_pocket_facing", _hinh_chu_nhat(155.0 * ky, 130.0 * kx), 2, "Y"),
            ("coin_pocket", _hinh_chu_nhat(78.0 * ky, 88.0 * kx), 1, "Y"),
            ("fly_shield", _j_fly_jeans(48.0 * ky, 185.0 * kx), 1, "Y"),
        ]
    if kieu == "denim_jacket":
        return [
            ("chest_pocket_flap", _tui_sau_jeans(122.0 * ky, 132.0 * kx), 2, "Y"),
        ]
    if kieu == "dress_shirt":
        return [
            ("chest_pocket", _tui_sau_jeans(118.0 * ky, 136.0 * kx), 1, "Y"),
            ("back_yoke", _hinh_chu_nhat(455.0 * ky, 115.0 * kx), 1, "X"),
        ]
    if kieu == "chinos_pants":
        return [
            ("side_pocket_facing", _hinh_chu_nhat(70.0 * ky, 210.0 * kx), 2, "Y"),
            ("back_welt_bag", _hinh_chu_nhat(145.0 * ky, 175.0 * kx), 2, "Y"),
        ]
    if kieu == "tshirt_crew":
        return [
            ("neck_rib_band", _hinh_chu_nhat(490.0 * ky, 46.0 * kx), 1, "X"),
        ]
    if kieu == "hoodie_terry":
        return [
            ("kangaroo_pocket", (
                (0.0, 0.0), (350.0 * ky, 0.0), (350.0 * ky, 130.0 * kx),
                (290.0 * ky, 215.0 * kx), (60.0 * ky, 215.0 * kx), (0.0, 130.0 * kx),
            ), 1, "Y"),
        ]
    if kieu == "blazer_suit":
        return [
            ("pocket_flap", _hinh_chu_nhat(155.0 * ky, 58.0 * kx), 2, "X"),
            ("breast_welt", _hinh_chu_nhat(112.0 * ky, 36.0 * kx), 1, "X"),
            ("front_facing", _hinh_chu_nhat(95.0 * ky, 490.0 * kx), 2, "Y"),
        ]
    return []


# =============================================================================
# BỘ SINH GARMENTCODE (MIT — ETH ZURICH)
# =============================================================================
_GC_CACHE: dict[str, Any] = {}


def _khoi_tao_garmentcode() -> tuple[Any, Any, dict[str, Any]]:
    """Nạp lazy GarmentCode kèm bản vá tương thích NumPy 2.x cho np.cross 2D."""
    if _GC_CACHE:
        return _GC_CACHE["MetaGarment"], _GC_CACHE["BodyParameters"], _GC_CACHE["base"]

    import numpy as np
    import yaml

    _orig_cross = np.cross

    def _compat_cross(a: Any, b: Any, *args: Any, **kwargs: Any) -> Any:
        aa, bb = np.asarray(a), np.asarray(b)
        if aa.ndim >= 1 and bb.ndim >= 1 and aa.shape[-1] == 2 and bb.shape[-1] == 2 and not args and not kwargs:
            return aa[..., 0] * bb[..., 1] - aa[..., 1] * bb[..., 0]
        return _orig_cross(a, b, *args, **kwargs)

    np.cross = _compat_cross  # type: ignore[assignment]
    for mod in ("cairosvg", "psutil"):
        if mod not in sys.modules:
            sys.modules[mod] = types.ModuleType(mod)

    gc_root = THU_MUC_RAW / "GarmentCode"
    if not gc_root.exists():
        raise FileNotFoundError(f"Chưa có GarmentCode tại {gc_root}")
    if str(gc_root) not in sys.path:
        sys.path.insert(0, str(gc_root))

    from assets.bodies.body_params import BodyParameters  # type: ignore[import-not-found]
    from assets.garment_programs.meta_garment import MetaGarment  # type: ignore[import-not-found]

    base = yaml.safe_load((gc_root / "assets" / "design_params" / "default.yaml").read_text(encoding="utf-8"))["design"]
    _GC_CACHE.update({"MetaGarment": MetaGarment, "BodyParameters": BodyParameters, "base": base})
    return MetaGarment, BodyParameters, base


def _cau_hinh_garmentcode(kieu: str, base: Mapping[str, Any]) -> dict[str, Any]:
    """Định nghĩa 11 thiết kế GarmentCode đặc trưng cho 4 phân khối PPJ."""
    import yaml

    def ap(mods: Mapping[str, Any], goc: Mapping[str, Any] = base) -> dict[str, Any]:
        d = copy.deepcopy(dict(goc))
        for path, val in mods.items():
            cur: Any = d
            parts = path.split(".")
            for k in parts[:-1]:
                cur = cur[k]
            cur[parts[-1]]["v"] = val
        return d

    if kieu == "jeans_5pocket":
        return ap({
            "meta.upper": None, "meta.wb": "StraightWB", "meta.bottom": "Pants",
            "pants.length": 0.90, "pants.width": 1.08, "pants.flare": 0.92, "pants.rise": 0.95,
        })
    if kieu == "wide_jeans_female":
        return ap({
            "meta.upper": None, "meta.wb": "FittedWB", "meta.bottom": "Pants",
            "pants.length": 0.92, "pants.width": 1.32, "pants.flare": 1.12, "pants.rise": 1.0,
        })
    if kieu == "denim_jacket":
        return ap({
            "meta.upper": "Shirt", "meta.wb": "StraightWB", "meta.bottom": None,
            "shirt.length": 1.38, "shirt.width": 1.12,
            "collar.component.style": "SimpleLapel", "collar.component.depth": 6,
            "sleeve.sleeveless": False, "sleeve.length": 0.92, "sleeve.cuff.type": "CuffBand",
        })
    if kieu == "dress_shirt":
        return ap({
            "meta.upper": "Shirt", "meta.wb": None, "meta.bottom": None,
            "shirt.length": 1.68, "shirt.width": 1.08,
            "collar.component.style": "SimpleLapel", "collar.component.depth": 5,
            "sleeve.sleeveless": False, "sleeve.length": 0.94, "sleeve.cuff.type": "CuffBand",
        })
    if kieu == "chinos_pants":
        return ap({
            "meta.upper": None, "meta.wb": "FittedWB", "meta.bottom": "Pants",
            "pants.length": 0.88, "pants.width": 1.15, "pants.flare": 0.96, "pants.rise": 0.95,
        })
    if kieu == "woven_dress":
        return ap({
            "meta.upper": "Shirt", "meta.wb": "FittedWB", "meta.bottom": "SkirtManyPanels",
            "shirt.length": 1.05, "skirt.length": 0.60,
            "flare-skirt.skirt-many-panels.n_panels": 6,
            "sleeve.sleeveless": False, "sleeve.length": 0.35,
        })
    if kieu == "pencil_skirt":
        return ap({
            "meta.upper": None, "meta.wb": "FittedWB", "meta.bottom": "PencilSkirt",
            "pencil-skirt.length": 0.58, "pencil-skirt.flare": 0.92, "pencil-skirt.back_slit": 0.25,
        })
    if kieu == "tshirt_crew":
        ts = yaml.safe_load((THU_MUC_RAW / "GarmentCode" / "assets" / "design_params" / "t-shirt.yaml").read_text(encoding="utf-8"))["design"]
        return ap({"shirt.length": 1.50, "shirt.width": 1.08}, goc=ts)
    if kieu == "hoodie_terry":
        return ap({
            "meta.upper": "Shirt", "meta.wb": None, "meta.bottom": None,
            "shirt.length": 1.55, "shirt.width": 1.16,
            "collar.component.style": "Hood2Panels",
            "sleeve.sleeveless": False, "sleeve.length": 0.95, "sleeve.cuff.type": "CuffBand",
        })
    if kieu == "polo_pique":
        return ap({
            "meta.upper": "Shirt", "meta.wb": None, "meta.bottom": None,
            "shirt.length": 1.55, "shirt.width": 1.08,
            "collar.component.style": "SimpleLapel", "collar.component.depth": 5,
            "sleeve.sleeveless": False, "sleeve.length": 0.38, "sleeve.cuff.type": "CuffBand",
        })
    if kieu == "sweatpants_cuff":
        return ap({
            "meta.upper": None, "meta.wb": "StraightWB", "meta.bottom": "Pants",
            "pants.length": 0.86, "pants.width": 1.22, "pants.flare": 0.84,
            "pants.cuff.type": "CuffBand", "pants.cuff.cuff_len": 0.08,
        })
    if kieu == "blazer_suit":
        return ap({
            "meta.upper": "FittedShirt", "meta.wb": None, "meta.bottom": "PencilSkirt",
            "pencil-skirt.length": 0.26, "pencil-skirt.flare": 1.02, "pencil-skirt.rise": 1.0,
            "collar.component.style": "SimpleLapel", "collar.component.lapel_standing": True,
            "collar.component.depth": 7,
            "sleeve.sleeveless": False, "sleeve.length": 0.95, "sleeve.cuff.type": "CuffBand",
        })
    if kieu == "suit_trousers":
        return ap({
            "meta.upper": None, "meta.wb": "FittedWB", "meta.bottom": "Pants",
            "pants.length": 0.92, "pants.width": 1.12, "pants.flare": 0.95, "pants.rise": 1.0,
        })
    raise ValueError(f"Kiểu GarmentCode chưa định nghĩa: '{kieu}'")


def _huong_canh_soi_gc(ten_panel: str) -> str:
    """Trả về trục canh sợi ('X' hoặc 'Y') đúng theo quy ước vẽ của GarmentCode."""
    low = ten_panel.lower()
    if any(k in low for k in ("sleeve", "wb_", "cuff", "collar_back")):
        return "X"
    return "Y"


def _lay_mau_panel_gc(pat: Any, ten_panel: str, buoc_cong_mm: float = 12.0) -> DaGiac:
    """Chuyển panel GarmentCode (cm, gồm đoạn thẳng + Bezier + cung tròn) sang đa giác kín mm.

    Lưu ý: `VisPattern._edge_as_curve` lật dấu độ cong theo hệ tọa độ SVG (trục Y hướng xuống),
    nên phải lật `verts[:, 1] *= -1` trước khi tạo đường cong, rồi lật ngược Y về hệ tọa độ toán học.
    """
    import numpy as np
    import svgpathtools as svgpath

    panel = pat.pattern["panels"][ten_panel]
    verts = np.asarray(panel["vertices"], dtype=float).copy()
    verts[:, 1] *= -1.0
    segs = [pat._edge_as_curve(verts, e) for e in panel["edges"]]
    pts: list[Diem] = []
    for seg in segs:
        if isinstance(seg, svgpath.Line):
            p0 = seg.point(0.0)
            pts.append((float(p0.real) * 10.0, -float(p0.imag) * 10.0))
        else:
            dai_mm = max(float(seg.length()) * 10.0, 1.0)
            so_doan = max(4, min(20, int(math.ceil(dai_mm / buoc_cong_mm))))
            for i in range(so_doan):
                pt = seg.point(i / so_doan)
                pts.append((float(pt.real) * 10.0, -float(pt.imag) * 10.0))
    return _chuan_hoa_da_giac(pts, min_canh=0.35)


def _sinh_manh_garmentcode(mh: MaHangPPJ) -> dict[str, list[tuple[str, DaGiac, int, str]]]:
    """Sinh toàn bộ chi tiết theo từng size bằng GarmentCode với nhảy size nhân trắc học thật."""
    MetaGarment, BodyParameters, base = _khoi_tao_garmentcode()
    kieu = str(mh.tham_so_nguon["kieu"])
    gioi = str(mh.tham_so_nguon.get("gioi", "male"))
    body_file = THU_MUC_RAW / "GarmentCode" / "assets" / "bodies" / ("mean_female.yaml" if gioi == "female" else "mean_male.yaml")
    design = _cau_hinh_garmentcode(kieu, base)
    bang = BANG_NHAY_THEO_TEN[mh.bang_size]

    ket_qua: dict[str, list[tuple[str, DaGiac, int, str]]] = {}
    for size, (kx, ky) in bang.items():
        body = BodyParameters(str(body_file))
        for k, v in list(body.params.items()):
            if isinstance(v, (int, float)):
                if k in KHOA_DOC_GC:
                    body.params[k] = float(v) * kx
                elif k in KHOA_NGANG_GC:
                    body.params[k] = float(v) * ky
        # Cập nhật các thuộc tính suy dẫn nội bộ của BodyParameters
        body.eval_dependencies()
        mg = MetaGarment(f"{mh.ma}_{size}", body, design)
        pat = mg.assembly()
        ds: list[tuple[str, DaGiac, int, str]] = []
        for pname in sorted(pat.pattern["panels"]):
            poly = _lay_mau_panel_gc(pat, pname)
            ds.append((pname, poly, 1, _huong_canh_soi_gc(pname)))
        ds.extend(_chi_tiet_phu_theo_kieu(kieu, kx, ky))
        ket_qua[size] = ds
    return ket_qua


# =============================================================================
# BỘ SINH ESICUP & ITHACKATHON/TRAIN (NHẢY SIZE PHI TUYẾN 1:1)
# =============================================================================
def _sinh_manh_esicup(mh: MaHangPPJ) -> dict[str, list[tuple[str, DaGiac, int, str]]]:
    ten_file = str(mh.tham_so_nguon["ten_file"])
    chia = int(mh.tham_so_nguon["chia_so_luong"])
    kho_tc = float(mh.tham_so_nguon["kho_tham_chieu"])
    d = json.loads((THU_MUC_RAW / "esicup" / f"{ten_file}.json").read_text(encoding="utf-8"))
    ti_le_goc = kho_tc / float(d["strip_height"])
    # Thu nhỏ nhẹ 1% để ở size lớn nhất + co vải mọi mảnh vẫn lọt gọn khổ vải
    ti_le_chuan = ti_le_goc * 0.96

    manh_goc: list[tuple[str, DaGiac, int]] = []
    for it in d["items"]:
        pid = f"{ten_file}_p{int(it['id']):02d}"
        qty = max(1, int(round(int(it["demand"]) / chia)))
        poly = _chuan_hoa_da_giac(phong([(float(x), float(y)) for x, y in it["shape"]["data"]], ti_le_chuan), min_canh=0.1)
        manh_goc.append((pid, poly, qty))

    bang = BANG_NHAY_THEO_TEN[mh.bang_size]
    ket_qua: dict[str, list[tuple[str, DaGiac, int, str]]] = {}
    for size, (kx, ky) in bang.items():
        ket_qua[size] = [(pid, _chuan_hoa_da_giac(phong_xy(poly, kx, ky), min_canh=0.1), qty, "X")
                         for pid, poly, qty in manh_goc]
    return ket_qua


def _sinh_manh_train(mh: MaHangPPJ) -> dict[str, list[tuple[str, DaGiac, int, str]]]:
    ten_de = str(mh.tham_so_nguon["ten_de"])
    he_so = float(mh.tham_so_nguon.get("he_so_1_1", 1.6))
    d = json.loads((THU_MUC_TRAIN / f"{ten_de}.json").read_text(encoding="utf-8"))
    bang = BANG_NHAY_THEO_TEN[mh.bang_size]
    max_ky = max(ky for _, ky in bang.values())
    # Tự điều chỉnh hệ số phóng nếu mảnh lớn nhất sau khi nhảy size + co vải gần chạm khổ vải
    manh_tho: list[tuple[str, DaGiac, int]] = []
    cao_max = 0.0
    for pc in d["pieces"]:
        if "vertices" in pc:
            poly = _chuan_hoa_da_giac([(float(x), float(y)) for x, y in pc["vertices"]], min_canh=0.1)
        else:
            r = float(pc["radius"]) / math.cos(math.pi / 32)
            poly = tuple((r * math.cos(2 * math.pi * i / 32), r * math.sin(2 * math.pi * i / 32)) for i in range(32))
        _, y0, _, y1 = hop_bao(poly)
        cao_max = max(cao_max, y1 - y0)
        manh_tho.append((str(pc["id"]), poly, int(pc["quantity"])))

    he_so_co_y = 1.0 / (1.0 - mh.do_co_y)
    tran_he_so = (mh.kho_vai * 0.90) / max(cao_max * max_ky * he_so_co_y, 1e-6)
    he_so_thuc = min(he_so, tran_he_so)

    ket_qua: dict[str, list[tuple[str, DaGiac, int, str]]] = {}
    for size, (kx, ky) in bang.items():
        ket_qua[size] = [
            (pid, _chuan_hoa_da_giac(phong_xy(poly, he_so_thuc * kx, he_so_thuc * ky), min_canh=0.1), qty, "X")
            for pid, poly, qty in manh_tho
        ]
    return ket_qua


# =============================================================================
# GHI DXF AAMA & TỰ KIỂM CHỨNG ĐỌC NGƯỢC BẰNG `doc_rap`
# =============================================================================
def _ghi_dxf_aama(
    file_dxf: Path,
    du_lieu_size: Mapping[str, Sequence[tuple[str, DaGiac, int, str]]],
) -> dict[str, float]:
    """Ghi rập đa size ra file DXF AAMA (layer 1 đường cắt, layer 4 dấu bấm, layer 7 canh sợi)."""
    doc = ezdxf.new("R2000", units=4)  # 4 = mm
    for lop, mau in ((LAYER_CAT, 7), (LAYER_DAU_BAM, 3), (LAYER_CANH_SOI, 1)):
        if lop not in doc.layers:
            doc.layers.add(lop, color=mau)
    msp = doc.modelspace()

    dt_ky_vong: dict[str, float] = {}
    y_hang = 0.0
    for size, ds in du_lieu_size.items():
        x_cot = 0.0
        cao_hang = 0.0
        tong_dt = 0.0
        for ten, poly, qty, huong in ds:
            hinh = ve_goc(poly)
            x0, y0, x1, y1 = hop_bao(hinh)
            rong, cao = x1 - x0, y1 - y0
            tong_dt += dien_tich(hinh) * qty

            khoi = doc.blocks.new(f"{ten}_{size}")
            khoi.add_lwpolyline(hinh, close=True, dxfattribs={"layer": LAYER_CAT})
            # Đường canh sợi trên layer 7 theo đúng trục warp thật của chi tiết
            if huong == "Y":
                xm = (x0 + x1) / 2.0
                if cao >= 10.0:
                    khoi.add_line((xm, y0 + 0.2 * cao), (xm, y0 + 0.8 * cao), dxfattribs={"layer": LAYER_CANH_SOI})
                else:
                    khoi.add_line((xm, y0), (xm, y0 + max(cao, 5.0)), dxfattribs={"layer": LAYER_CANH_SOI})
            else:
                ym = (y0 + y1) / 2.0
                if rong >= 10.0:
                    khoi.add_line((x0 + 0.2 * rong, ym), (x0 + 0.8 * rong, ym), dxfattribs={"layer": LAYER_CANH_SOI})
                else:
                    khoi.add_line((x0, ym), (x0 + max(rong, 5.0), ym), dxfattribs={"layer": LAYER_CANH_SOI})
            # Dấu bấm khớp may (layer 4) tại trung điểm cạnh đầu tiên của đường cắt
            p0, p1 = hinh[0], hinh[1]
            khoi.add_point(((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0), dxfattribs={"layer": LAYER_DAU_BAM})

            for idx, dong in enumerate((f"Piece Name: {ten}", f"Size: {size}", f"Quantity: {qty}")):
                khoi.add_text(dong, dxfattribs={"layer": LAYER_CAT, "height": 8, "insert": (x0, y0 - 12 * (idx + 1))})
            msp.add_blockref(khoi.name, (x_cot, y_hang))
            x_cot += rong + 50.0
            cao_hang = max(cao_hang, cao)
        y_hang += cao_hang + 100.0
        dt_ky_vong[size] = tong_dt

    file_dxf.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(file_dxf))
    return dt_ky_vong


def _kiem_chung_dxf(mh: MaHangPPJ, file_dxf: Path, dt_ky_vong: Mapping[str, float]) -> dict[str, Any]:
    """Đọc ngược DXF bằng `doc_rap` và xác nhận 100% hợp lệ về diện tích, số mảnh và khổ vải."""
    rap = doc_rap(str(file_dxf), mh.sizes)
    sai_so_max = 0.0
    cao_lon_nhat = 0.0
    dai_lon_nhat = 0.0
    so_loai = len(rap[mh.sizes[0]])
    so_manh = sum(ct.so_luong for ct in rap[mh.sizes[0]])
    he_so_co_y = 1.0 / (1.0 - mh.do_co_y)

    dt_theo_size: dict[str, float] = {}
    for s in mh.sizes:
        ds = rap[s]
        if len(ds) != so_loai:
            raise ValueError(f"{mh.ma} size {s}: lệch số loại chi tiết ({len(ds)} != {so_loai})")
        dt_thuc = 0.0
        for ct in ds:
            if tu_cat(ct.hinh):
                raise ValueError(f"{mh.ma} size {s} {ct.ten}: tự cắt sau doc_rap")
            x0, y0, x1, y1 = hop_bao(ct.hinh)
            rong, cao = x1 - x0, y1 - y0
            dai_lon_nhat = max(dai_lon_nhat, rong)
            cao_lon_nhat = max(cao_lon_nhat, cao)
            if cao * he_so_co_y > mh.kho_vai - 3.0:
                raise ValueError(
                    f"{mh.ma} size {s} {ct.ten}: cao sau co {cao * he_so_co_y:.1f} mm vượt khổ vải {mh.kho_vai} mm"
                )
            dt_thuc += dien_tich(ct.hinh) * ct.so_luong
        sai_so = abs(dt_thuc - dt_ky_vong[s]) / dt_ky_vong[s]
        sai_so_max = max(sai_so_max, sai_so)
        if sai_so >= 1e-5:
            raise ValueError(f"{mh.ma} size {s}: sai số diện tích {sai_so:.2e} >= 1e-5")
        dt_theo_size[s] = round(dt_thuc / 1e6, 6)

    # Xác nhận các tên trong nhom_ep_keo đều tồn tại trong rập
    ten_co = {ct.ten for ct in rap[mh.sizes[0]]}
    thieu_keo = set(mh.nhom_ep_keo) - ten_co
    if thieu_keo:
        raise ValueError(f"{mh.ma}: nhom_ep_keo thiếu chi tiết {sorted(thieu_keo)} trong {sorted(ten_co)}")

    return {
        "ma": mh.ma,
        "ten": mh.ten,
        "phan_khoi": mh.phan_khoi,
        "tang": mh.tang,
        "nguon": mh.nguon,
        "file_dxf": str(file_dxf.relative_to(file_dxf.parents[1])),
        "sha256": _sha256(file_dxf),
        "sizes": list(mh.sizes),
        "so_loai_chi_tiet": so_loai,
        "so_manh_moi_sp": so_manh,
        "kho_vai_mm": mh.kho_vai,
        "dai_manh_max_mm": round(dai_lon_nhat, 2),
        "cao_manh_max_mm": round(cao_lon_nhat, 2),
        "dt_m2_theo_size": dt_theo_size,
        "sai_so_roundtrip_max": sai_so_max,
    }


def _xuat_esicup_sota(thu_muc_ra: Path) -> list[dict[str, Any]]:
    """Chuyển 7 bộ ESICUP chuẩn quốc tế sang JSON mm đúng chuẩn đầu vào `nest` để đối chứng SOTA."""
    thu_muc_es = thu_muc_ra / "esicup_sota"
    thu_muc_es.mkdir(parents=True, exist_ok=True)
    danh_sach: list[dict[str, Any]] = []
    for ten, tt in ESICUP_SOTA.items():
        goc = THU_MUC_RAW / "esicup" / f"{ten}.json"
        if not goc.exists():
            continue
        d = json.loads(goc.read_text(encoding="utf-8"))
        kho_mm = float(tt["kho_chuan_mm"])
        k = kho_mm / float(d["strip_height"])
        pieces = []
        tong_dt = 0.0
        tong_chu_vi = 0.0
        for it in d["items"]:
            poly = _chuan_hoa_da_giac(phong([(float(x), float(y)) for x, y in it["shape"]["data"]], k), min_canh=0.05)
            qty = int(it["demand"])
            tong_dt += dien_tich(poly) * qty
            cv = sum(math.hypot(poly[(i + 1) % len(poly)][0] - poly[i][0],
                                poly[(i + 1) % len(poly)][1] - poly[i][1]) for i in range(len(poly)))
            tong_chu_vi += cv * qty
            pieces.append({"id": f"{ten}_p{int(it['id']):02d}", "quantity": qty,
                           "vertices": [[round(x, 6), round(y, 6)] for x, y in poly]})
        de_nest = {
            "L": max(20000.0, (tong_dt / kho_mm) * 3.0),
            "W": kho_mm,
            "objective": "min_length",
            "demands": {"sets": 1},
            "pieces": pieces,
        }
        out_path = thu_muc_es / f"{ten}_ppj_mm.json"
        out_path.write_text(json.dumps(de_nest, indent=1), encoding="utf-8")
        # Ước lượng cận trên hiệu suất lý thuyết khi có khe 1,0005 mm so với khe = 0 mm
        hao_khe_ly_thuyet = (tong_chu_vi * 0.50025) / (tong_dt + tong_chu_vi * 0.50025)
        danh_sach.append({
            "ten": ten,
            "phan_khoi": tt["phan_khoi"],
            "file_json": str(out_path.relative_to(thu_muc_ra)),
            "sha256": _sha256(out_path),
            "kho_mm": kho_mm,
            "he_so_quy_doi_mm": round(k, 6),
            "so_loai": len(pieces),
            "so_manh": sum(p["quantity"] for p in pieces),
            "tong_dt_m2": round(tong_dt / 1e6, 6),
            "goc_esicup": list(tt["goc_esicup"]),
            "sota_hieu_suat_khe0": tt["sota_hieu_suat_khe0"],
            "hao_khe_1mm_uoc_luong": round(hao_khe_ly_thuyet, 4),
            "nguon": tt["nguon"],
        })
    return danh_sach


def sinh_bo_ppj(tang: str = "core", thu_muc_ra: Path = THU_MUC_RA_MAC_DINH) -> dict[str, Any]:
    """Sinh toàn bộ file DXF AAMA, ESICUP SOTA JSON và ghi manifest SHA-256."""
    danh_muc = lay_danh_muc(tang)
    thu_muc_dxf = thu_muc_ra / "dxf"
    thu_muc_dxf.mkdir(parents=True, exist_ok=True)

    print(f"=== Sinh bộ PPJ-Bench v1 (tầng={tang}, {len(danh_muc)} mã hàng) ===")
    print(f"{'Mã hàng':<32} {'Khối':<6} {'Nguồn':<11} {'Size':>4} {'Loại':>4} {'Mảnh':>4} {'Cao max':>8} {'Sai số':>10}")
    print("-" * 88)

    ban_ghi: list[dict[str, Any]] = []
    for mh in danh_muc:
        if mh.nguon == "garmentcode":
            du_lieu = _sinh_manh_garmentcode(mh)
        elif mh.nguon == "esicup":
            du_lieu = _sinh_manh_esicup(mh)
        elif mh.nguon == "train":
            du_lieu = _sinh_manh_train(mh)
        else:
            raise ValueError(f"Nguồn không hỗ trợ: {mh.nguon}")

        file_dxf = thu_muc_dxf / f"{mh.ma}.dxf"
        dt_ky_vong = _ghi_dxf_aama(file_dxf, du_lieu)
        kq = _kiem_chung_dxf(mh, file_dxf, dt_ky_vong)
        ban_ghi.append(kq)
        print(f"{mh.ma:<32} {mh.phan_khoi:<6} {mh.nguon:<11} {len(mh.sizes):>4} "
              f"{kq['so_loai_chi_tiet']:>4} {kq['so_manh_moi_sp']:>4} "
              f"{kq['cao_manh_max_mm']:>7.1f}m {kq['sai_so_roundtrip_max']:>10.2e}")

    esicup_list = _xuat_esicup_sota(thu_muc_ra)
    manifest = {
        "phien_ban": "PPJ-Bench-v1",
        "tang": tang,
        "tong_ma_hang": len(ban_ghi),
        "phan_bo_khoi": {k: sum(1 for b in ban_ghi if b["phan_khoi"] == k) for k in ("denim", "woven", "knit", "suit")},
        "ma_hang": ban_ghi,
        "esicup_sota": esicup_list,
    }
    manifest_path = thu_muc_ra / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nĐã sinh & kiểm chứng {len(ban_ghi)} mã hàng + {len(esicup_list)} bộ ESICUP SOTA -> {manifest_path}")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sinh bộ rập AAMA DXF chuẩn hóa cho PPJ-Bench v1")
    ap.add_argument("--tang", choices=("core", "full"), default="full",
                    help="core = 12 mã chính, full = đủ 60 mã hàng (mặc định: full)")
    ap.add_argument("--ra", type=Path, default=THU_MUC_RA_MAC_DINH, help="thư mục lưu DXF và manifest.json")
    a = ap.parse_args(argv)
    sinh_bo_ppj(tang=a.tang, thu_muc_ra=a.ra)
    return 0


if __name__ == "__main__":
    sys.exit(main())
