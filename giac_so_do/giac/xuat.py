"""Bước 8 (xuất): ghi DXF (gồm metadata AAMA layer 4/8/13/14), SVG, HPGL/PLT và lưu vết phiên bản.

Tọa độ của đường cắt và mọi dấu/đường đi kèm luôn được tính lại từ hình gốc bằng phép biến đổi cứng
`(vt.goc, vt.tx, vt.ty)` để giữ chính xác float64.
"""
from __future__ import annotations

import hashlib
import html
import math
import subprocess
import tomllib
import unicodedata
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version as pkg_version
from pathlib import Path
from typing import Any, Mapping, Sequence

import ezdxf

from .cau_hinh import GOC_REPO, NEST, CauHinh
from .doc_rap import LAYER_DAU_BAM, LAYER_DAU_DUI, LAYER_DUONG_MAY, LAYER_NOI_BO, ChiTiet
from .giac import SoDo, dinh_dat
from .hinh_hoc import DaGiac, Diem, trong_tam

MAU = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]  # bảng màu phân loại đã kiểm định
HPGL_DON_VI_MOI_MM = 40.0  # chuẩn HPGL/PLT công nghiệp: 40 đơn vị = 1 mm (0,025 mm/đơn vị)
BAN_KINH_DAU_DUI_MM = 1.5  # bán kính lỗ dùi mặc định khi xuất DXF (đường kính 3 mm)


def _chi_tiet_theo_ma(rap: Mapping[str, Sequence[ChiTiet]]) -> dict[str, ChiTiet]:
    """{mã chi tiết: ChiTiet}."""
    return {ct.ma: ct for ds in rap.values() for ct in ds}


def _them_duong_dxf(msp, pts: Sequence[Diem], layer: str) -> None:
    """Ghi một đường nội bộ / đường may lên layer DXF; tự khép kín nếu điểm cuối trùng điểm đầu."""
    if len(pts) < 2:
        return
    if len(pts) >= 4 and math.dist(pts[0], pts[-1]) <= 1e-6:
        msp.add_lwpolyline(pts[:-1], close=True, dxfattribs={"layer": layer})
    else:
        msp.add_lwpolyline(pts, close=False, dxfattribs={"layer": layer})


def _ascii_hpgl(text: str) -> str:
    """Chuyển nhãn sang 7-bit ASCII sạch (bỏ dấu tiếng Việt & ký tự điều khiển) cho máy vẽ HPGL/PLT."""
    s = text.replace("|", " ").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    return "".join(ch for ch in s if 32 <= ord(ch) <= 126)


def _hpgl_xy(x: float, y: float) -> str:
    """Đổi tọa độ (mm) sang cặp số nguyên theo đơn vị HPGL (40 đơn vị / mm)."""
    return f"{round(x * HPGL_DON_VI_MOI_MM)},{round(y * HPGL_DON_VI_MOI_MM)}"


def _hpgl_duong(pts: Sequence[Diem], khep_kin: bool = False) -> str | None:
    """Một lệnh vẽ HPGL `PUx0,y0;PDx1,y1,...;PU;` từ dãy điểm mm."""
    if len(pts) < 2:
        return None
    dich = list(pts[1:]) + ([pts[0]] if khep_kin else [])
    chuoi_pd = ",".join(_hpgl_xy(x, y) for x, y in dich)
    return f"PU{_hpgl_xy(*pts[0])};PD{chuoi_pd};PU;"


def xuat_plt(sd: SoDo, rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh,
             duong_dan_plt: str | Path) -> Path:
    """Xuất sơ đồ ra định dạng HPGL/PLT chuẩn máy in/máy cắt công nghiệp (40 đơn vị = 1 mm).

    - Bút 1 (`SP1`): khung khổ vải `[0, sd.dai] × [0, cfg.kho_vai]` và từng đường cắt khép kín.
    - Bút 2 (`SP2`): đường nội bộ (layer 8), đường may (layer 14), dấu bấm (layer 4),
      dấu dùi (layer 13) và nhãn chi tiết (`LB...\\x03;`).
    - Kết thúc bằng `SP0;PG;`.
    """
    ct_ma = _chi_tiet_theo_ma(rap)
    kho = cfg.kho_vai
    lenh: list[str] = ["IN;SP1;"]

    # Khung khổ vải trên bút 1
    khung = _hpgl_duong([(0.0, 0.0), (sd.dai, 0.0), (sd.dai, kho), (0.0, kho)], khep_kin=True)
    if khung:
        lenh.append(khung)

    # Đường cắt từng chi tiết trên bút 1
    da_dat: list[tuple[ChiTiet, DaGiac, Any]] = []
    for vt in sd.vi_tri:
        ct = ct_ma[vt.ma]
        diem = dinh_dat(ct.hinh, vt)
        da_dat.append((ct, diem, vt))
        ve = _hpgl_duong(diem, khep_kin=True)
        if ve:
            lenh.append(ve)

    # Bút 2: đường phụ, dấu bấm, dấu dùi, nhãn
    lenh.append("SP2;")
    for ct, diem, vt in da_dat:
        for duong in ct.duong_noi_bo:
            ve = _hpgl_duong(dinh_dat(duong, vt), khep_kin=False)
            if ve:
                lenh.append(ve)
        for duong in ct.duong_may:
            ve = _hpgl_duong(dinh_dat(duong, vt), khep_kin=False)
            if ve:
                lenh.append(ve)
        for x, y in dinh_dat(ct.dau_bam, vt):
            r = 3.0  # dấu cộng ±3 mm cho dấu bấm
            lenh.append(f"PU{_hpgl_xy(x - r, y)};PD{_hpgl_xy(x + r, y)};PU;")
            lenh.append(f"PU{_hpgl_xy(x, y - r)};PD{_hpgl_xy(x, y + r)};PU;")
        for x, y in dinh_dat(ct.dau_dui, vt):
            r = 2.0  # hình thoi bán kính 2 mm cho dấu dùi
            thoi = _hpgl_duong([(x + r, y), (x, y + r), (x - r, y), (x, y - r)], khep_kin=True)
            if thoi:
                lenh.append(thoi)
        tx, ty = trong_tam(diem)
        nhan = _ascii_hpgl(vt.ma)
        lenh.append(f"PU{_hpgl_xy(tx, ty)};LB{nhan}\x03;")

    lenh.append("SP0;PG;")
    ra = Path(duong_dan_plt)
    ra.parent.mkdir(parents=True, exist_ok=True)
    ra.write_text("\n".join(lenh) + "\n", encoding="ascii")
    return ra


def _sha256_file(duong_dan: str | Path | None) -> str | None:
    """Mã băm SHA-256 của file (hex), hoặc None nếu file không tồn tại."""
    if duong_dan is None:
        return None
    p = Path(duong_dan)
    if not p.is_file():
        return None
    h = hashlib.sha256()
    with p.open("rb") as f:
        for khoi in iter(lambda: f.read(65536), b""):
            h.update(khoi)
    return h.hexdigest()


def _git_head() -> str | None:
    """Commit SHA hiện tại của repo (nếu có git), hoặc None."""
    try:
        kq = subprocess.run(["git", "-C", str(GOC_REPO), "rev-parse", "HEAD"],
                            capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return kq.stdout.strip() or None if kq.returncode == 0 else None


def _phien_ban() -> str:
    """Phiên bản `giac_so_do` đọc từ pyproject.toml hoặc metadata gói."""
    pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if pyproject.is_file():
        try:
            du_lieu = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            ver = du_lieu.get("project", {}).get("version")
            if isinstance(ver, str) and ver:
                return ver
        except (OSError, tomllib.TOMLDecodeError):
            pass
    try:
        return pkg_version("giac-so-do")
    except PackageNotFoundError:
        return "0.1.0"


def luu_vet_ke_hoach(file_rap: str | Path | None, cfg: CauHinh) -> dict[str, Any]:
    """Tạo bản ghi lưu vết phiên bản cho `ke_hoach.json` (SHA-256 rập/nest, git HEAD, UTC, quy tắc bật)."""
    quy_tac = {
        "che_do_canh_soi": cfg.che_do_canh_soi,
        "nghieng_toi_da": cfg.nghieng_toi_da,
        "do_co_x": cfg.do_co_x,
        "do_co_y": cfg.do_co_y,
        "khe_rieng": dict(cfg.khe_rieng),
        "nhom_ep_keo": list(cfg.nhom_ep_keo),
        "chong_lech_mau": cfg.chong_lech_mau,
        "ao_moi_doan": cfg.ao_moi_doan,
        "bien_khe": cfg.bien_khe,
        "cat_du": cfg.cat_du,
        "dung_uoc_tinh_thong_minh": cfg.dung_uoc_tinh_thong_minh,
        "giay_nhanh": cfg.giay_nhanh,
        "song_song_so_do": cfg.song_song_so_do,
        "dung_cache": bool(cfg.thu_muc_cache),
        "dung_column_generation": cfg.dung_column_generation,
    }
    bat: list[str] = []
    if cfg.che_do_canh_soi != "hai_chieu":
        chi_tiet = f"±{cfg.nghieng_toi_da:g}°" if cfg.che_do_canh_soi == "nghieng_nhe" else ""
        bat.append(f"canh_soi:{cfg.che_do_canh_soi}{chi_tiet}")
    if cfg.do_co_x or cfg.do_co_y:
        bat.append(f"do_co:{cfg.do_co_x * 100:.2g}%/{cfg.do_co_y * 100:.2g}%")
    if cfg.khe_rieng:
        bat.append(f"khe_rieng:{len(cfg.khe_rieng)}")
    if cfg.nhom_ep_keo:
        bat.append(f"ep_keo:{','.join(cfg.nhom_ep_keo)}")
    if cfg.chong_lech_mau:
        bat.append(f"chong_lech_mau:{cfg.ao_moi_doan}ao")
    if cfg.dung_uoc_tinh_thong_minh:
        bat.append("uoc_tinh_thong_minh")
    if cfg.giay_nhanh is not None:
        bat.append(f"hai_pha:{cfg.giay_nhanh:g}s")
    if cfg.song_song_so_do > 1:
        bat.append(f"song_song:{cfg.song_song_so_do}")
    if cfg.thu_muc_cache:
        bat.append("cache")

    return {
        "phien_ban": _phien_ban(),
        "thoi_gian_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git_head": _git_head(),
        "file_rap": str(file_rap) if file_rap is not None else None,
        "sha256_rap": _sha256_file(file_rap),
        "nest_binary": str(NEST),
        "sha256_nest": _sha256_file(NEST),
        "quy_tac": quy_tac,
        "quy_tac_bat": bat,
    }


def xuat(sd: SoDo, rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh,
         ten: str | Path, ghi_plt: bool = True) -> None:
    """Ghi `<ten>.dxf` (KHO_VAI, CAT, CHU + AAMA layer 4/8/13/14), `<ten>.svg` và `<ten>.plt`.

    Thứ tự `LWPOLYLINE` trên layer `CAT` rồi ngay sau là `TEXT` trên layer `CHU` được giữ nguyên
    để tương thích 100% với `scripts/ve_ke_hoach.py`.
    """
    ct_ma = _chi_tiet_theo_ma(rap)
    mau = {s: MAU[i % len(MAU)] for i, s in enumerate(cfg.sizes)}
    kho = cfg.kho_vai
    doc = ezdxf.new("R2000", units=4)  # 4 = mm
    for lop, mau_cad in (("KHO_VAI", 8), ("CAT", 7), ("CHU", 2),
                         (LAYER_DAU_BAM, 1), (LAYER_NOI_BO, 5), (LAYER_DAU_DUI, 6), (LAYER_DUONG_MAY, 3)):
        if lop not in doc.layers:
            doc.layers.add(lop, color=mau_cad)
    msp = doc.modelspace()
    msp.add_lwpolyline([(0, 0), (sd.dai, 0), (sd.dai, kho), (0, kho)], close=True, dxfattribs={"layer": "KHO_VAI"})

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-10 -10 {sd.dai + 20:.0f} {kho + 20:.0f}">',
           f'<rect width="{sd.dai:.1f}" height="{kho}" fill="#fff" stroke="#333" stroke-width="4"/>']
    for vt in sd.vi_tri:
        ct = ct_ma[vt.ma]
        diem = dinh_dat(ct.hinh, vt)
        size = vt.ma.split("|")[1] if "|" in vt.ma else ""
        tx, ty = trong_tam(diem)
        # Giữ đúng cặp CAT -> CHU liên tiếp cho scripts/ve_ke_hoach.py
        msp.add_lwpolyline(diem, close=True, dxfattribs={"layer": "CAT"})
        msp.add_text(vt.ma.replace("|", " "), dxfattribs={"layer": "CHU", "height": 15, "insert": (tx, ty)})

        diem_svg = " ".join(f"{x:.2f},{kho - y:.2f}" for x, y in diem)  # SVG có trục y hướng xuống
        svg.append(f'<polygon points="{diem_svg}" fill="{mau.get(size, MAU[0])}" stroke="#333" stroke-width="3"/>')

        # Xuất metadata AAMA đã biến đổi cứng (vt.goc, vt.tx, vt.ty)
        for duong in ct.duong_may:
            pts = dinh_dat(duong, vt)
            _them_duong_dxf(msp, pts, LAYER_DUONG_MAY)
            if len(pts) >= 2:
                p_svg = " ".join(f"{x:.2f},{kho - y:.2f}" for x, y in pts)
                svg.append(f'<polyline points="{p_svg}" fill="none" stroke="#1f2937" stroke-width="1.8" '
                           f'stroke-dasharray="10,6" data-layer="{LAYER_DUONG_MAY}"/>')
        for duong in ct.duong_noi_bo:
            pts = dinh_dat(duong, vt)
            _them_duong_dxf(msp, pts, LAYER_NOI_BO)
            if len(pts) >= 2:
                p_svg = " ".join(f"{x:.2f},{kho - y:.2f}" for x, y in pts)
                svg.append(f'<polyline points="{p_svg}" fill="none" stroke="#0f172a" stroke-width="1.8" '
                           f'stroke-dasharray="5,4" data-layer="{LAYER_NOI_BO}"/>')
        for x, y in dinh_dat(ct.dau_bam, vt):
            msp.add_point((x, y), dxfattribs={"layer": LAYER_DAU_BAM})
            svg.append(f'<circle cx="{x:.2f}" cy="{kho - y:.2f}" r="4.5" fill="#d63031" '
                       f'stroke="#fff" stroke-width="1.2" data-layer="{LAYER_DAU_BAM}"/>')
        for x, y in dinh_dat(ct.dau_dui, vt):
            msp.add_circle((x, y), radius=BAN_KINH_DAU_DUI_MM, dxfattribs={"layer": LAYER_DAU_DUI})
            svg.append(f'<circle cx="{x:.2f}" cy="{kho - y:.2f}" r="5" fill="none" '
                       f'stroke="#111" stroke-width="1.8" data-layer="{LAYER_DAU_DUI}"/>'
                       f'<circle cx="{x:.2f}" cy="{kho - y:.2f}" r="1.5" fill="#111" '
                       f'data-layer="{LAYER_DAU_DUI}"/>')

        svg.append(f'<text x="{tx:.0f}" y="{kho - ty:.0f}" font-size="60" '
                   f'text-anchor="middle">{html.escape(size)}</text>')

    Path(f"{ten}.dxf").parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(f"{ten}.dxf")
    Path(f"{ten}.svg").write_text("\n".join(svg) + "</svg>", encoding="utf-8")
    if ghi_plt:
        xuat_plt(sd, rap, cfg, f"{ten}.plt")
