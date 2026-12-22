"""GĐ 3: Chuyển 10 đề thực tế từ ITHackathon/train thành bộ rập 4 size (S/M/L/XL) chuẩn DXF AAMA.

Chạy (trong giac_so_do/):
    .venv/bin/python scripts/tao_bo_da_size.py
Tự động đọc ngược lại từng file DXF bằng `giac.doc_rap.doc_rap` và kiểm tra khớp 100%
số chi tiết & diện tích (sai số tương đối < 1e-6, tỷ lệ diện tích = bình phương hệ số phóng).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any, Mapping

import ezdxf

GOC_GIAC = Path(__file__).resolve().parents[1]
if str(GOC_GIAC) not in sys.path:
    sys.path.insert(0, str(GOC_GIAC))

from giac.cau_hinh import GOC_REPO  # noqa: E402
from giac.doc_rap import LAYER_CANH_SOI, LAYER_CAT, doc_rap  # noqa: E402
from giac.hinh_hoc import DaGiac, dien_tich, hop_bao, lam_sach, phong, ve_goc  # noqa: E402

TI_LE_SIZE: dict[str, float] = {"S": 0.92, "M": 1.00, "L": 1.08, "XL": 1.16}
BO_MAC_DINH: tuple[str, ...] = tuple(f"set_{i * 100:06d}" for i in range(10))
SO_CANH_TRON = 32


def hinh_tron_ngoai_tiep(ban_kinh: float, so_canh: int = SO_CANH_TRON) -> DaGiac:
    """Đa giác đều ngoại tiếp hình tròn bán kính `ban_kinh` (`so_canh` cạnh, ngược chiều kim đồng hồ).

    Mọi cạnh đều tiếp xúc ngoài với đường tròn nên đa giác bao trọn hình tròn gốc.
    """
    if ban_kinh <= 0 or so_canh < 3:
        raise ValueError(f"Tham số hình tròn không hợp lệ: ban_kinh={ban_kinh}, so_canh={so_canh}")
    r_ngoai = ban_kinh / math.cos(math.pi / so_canh)
    return tuple(
        (r_ngoai * math.cos(2.0 * math.pi * i / so_canh),
         r_ngoai * math.sin(2.0 * math.pi * i / so_canh))
        for i in range(so_canh)
    )


def _da_giac_goc(piece: Mapping[str, Any], so_canh_tron: int = SO_CANH_TRON) -> DaGiac:
    """Lấy đa giác gốc từ 1 mảnh JSON (hỗ trợ cả đa giác lẫn hình tròn)."""
    if "vertices" in piece:
        return lam_sach(piece["vertices"])
    if "radius" in piece:
        return hinh_tron_ngoai_tiep(float(piece["radius"]), so_canh=so_canh_tron)
    raise ValueError(f"Mảnh {piece.get('id')} thiếu cả 'vertices' lẫn 'radius'")


def kiem_chung_dxf_4size(
    file_json: str | Path,
    file_dxf: str | Path,
    ti_le_size: Mapping[str, float] = TI_LE_SIZE,
    so_canh_tron: int = SO_CANH_TRON,
    sai_so_toi_da: float = 1e-6,
) -> dict[str, Any]:
    """Đọc ngược `file_dxf` bằng `doc_rap` và kiểm khớp 100% số chi tiết & diện tích theo từng size."""
    du_lieu = json.loads(Path(file_json).read_text(encoding="utf-8"))
    pieces = du_lieu["pieces"]
    goc_theo_id = {pc["id"]: (_da_giac_goc(pc, so_canh_tron), int(pc["quantity"])) for pc in pieces}
    dt_goc_theo_id = {pid: dien_tich(h) for pid, (h, _) in goc_theo_id.items()}
    tong_dt_goc = sum(dt_goc_theo_id[pid] * qty for pid, (_, qty) in goc_theo_id.items())
    tong_so_manh = sum(qty for _, qty in goc_theo_id.values())

    sizes = list(ti_le_size)
    rap = doc_rap(str(file_dxf), sizes)

    sai_so_lon_nhat = 0.0
    dt_theo_size: dict[str, float] = {}
    for s, k in ti_le_size.items():
        ds = rap[s]
        if len(ds) != len(pieces):
            raise ValueError(f"{file_dxf} size {s}: có {len(ds)} loại chi tiết, gốc có {len(pieces)}")
        tong_sl = sum(ct.so_luong for ct in ds)
        if tong_sl != tong_so_manh:
            raise ValueError(f"{file_dxf} size {s}: tổng {tong_sl} mảnh, gốc có {tong_so_manh}")

        tong_dt_s = 0.0
        for ct in ds:
            if ct.ten not in goc_theo_id:
                raise ValueError(f"{file_dxf} size {s}: tên lạ '{ct.ten}'")
            _, qty_goc = goc_theo_id[ct.ten]
            if ct.so_luong != qty_goc:
                raise ValueError(f"{file_dxf} size {s} {ct.ten}: số lượng {ct.so_luong} != {qty_goc}")
            dt_thuc = dien_tich(ct.hinh)
            dt_ky_vong = dt_goc_theo_id[ct.ten] * (k * k)
            sai_so = abs(dt_thuc - dt_ky_vong) / dt_ky_vong
            sai_so_lon_nhat = max(sai_so_lon_nhat, sai_so)
            if sai_so >= sai_so_toi_da:
                raise ValueError(
                    f"{file_dxf} size {s} {ct.ten}: lệch diện tích {sai_so:.2e} >= {sai_so_toi_da}"
                )
            tong_dt_s += dt_thuc * ct.so_luong

        sai_so_tong = abs(tong_dt_s - tong_dt_goc * (k * k)) / (tong_dt_goc * (k * k))
        sai_so_lon_nhat = max(sai_so_lon_nhat, sai_so_tong)
        if sai_so_tong >= sai_so_toi_da:
            raise ValueError(f"{file_dxf} size {s}: lệch tổng diện tích {sai_so_tong:.2e}")
        dt_theo_size[s] = tong_dt_s

    return {
        "de": Path(file_json).stem,
        "file_dxf": str(file_dxf),
        "L_mm": float(du_lieu["L"]),
        "W_mm": float(du_lieu["W"]),
        "so_loai_manh": len(pieces),
        "so_manh_moi_bo": tong_so_manh,
        "dt_M_m2": dt_theo_size.get("M", tong_dt_goc) / 1e6,
        "dt_theo_size_mm2": dt_theo_size,
        "sai_so_tuong_doi_max": sai_so_lon_nhat,
        "hop_le": True,
    }


def chuyen_json_sang_dxf_4size(
    file_json: str | Path,
    file_dxf: str | Path,
    ti_le_size: Mapping[str, float] = TI_LE_SIZE,
    so_canh_tron: int = SO_CANH_TRON,
) -> dict[str, Any]:
    """Chuyển một file JSON đề thi sang file DXF AAMA 4 size và tự kiểm chứng bằng `doc_rap`."""
    du_lieu = json.loads(Path(file_json).read_text(encoding="utf-8"))
    pieces = du_lieu["pieces"]
    doc = ezdxf.new("R2000", units=4)  # 4 = mm
    for lop, mau in ((LAYER_CAT, 7), (LAYER_CANH_SOI, 1)):
        if lop not in doc.layers:
            doc.layers.add(lop, color=mau)
    msp = doc.modelspace()

    y_hang = 0.0
    for s, k in ti_le_size.items():
        x_cot = 0.0
        cao_hang = 0.0
        for pc in pieces:
            pid = str(pc["id"])
            qty = int(pc["quantity"])
            hinh = ve_goc(phong(_da_giac_goc(pc, so_canh_tron), k))
            x0, y0, x1, y1 = hop_bao(hinh)
            rong, cao = x1 - x0, y1 - y0

            khoi = doc.blocks.new(f"{pid}_{s}")
            khoi.add_lwpolyline(hinh, close=True, dxfattribs={"layer": LAYER_CAT})
            # Đường canh sợi dọc trục +x nằm giữa chi tiết (layer 7)
            ym = (y0 + y1) / 2.0
            if rong >= 10.0:
                khoi.add_line((x0 + 0.2 * rong, ym), (x0 + 0.8 * rong, ym), dxfattribs={"layer": LAYER_CANH_SOI})
            else:
                khoi.add_line((x0, ym), (x0 + max(rong, 5.0), ym), dxfattribs={"layer": LAYER_CANH_SOI})

            for idx, dong in enumerate((f"Piece Name: {pid}", f"Size: {s}", f"Quantity: {qty}")):
                khoi.add_text(dong, dxfattribs={"layer": LAYER_CAT, "height": 8, "insert": (x0, y0 - 12 * (idx + 1))})
            msp.add_blockref(khoi.name, (x_cot, y_hang))
            x_cot += rong + 40.0
            cao_hang = max(cao_hang, cao)
        y_hang += cao_hang + 80.0

    ra = Path(file_dxf)
    ra.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(ra))
    return kiem_chung_dxf_4size(file_json, ra, ti_le_size=ti_le_size, so_canh_tron=so_canh_tron)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Tạo bộ 10 đề train phóng 4 size (S/M/L/XL) dạng DXF AAMA")
    ap.add_argument("--nguon", type=Path, default=GOC_REPO.parent / "ITHackathon" / "train",
                    help="thư mục chứa các file set_*.json")
    ap.add_argument("--ra", type=Path, default=GOC_GIAC / "ket_qua" / "gd3" / "dxf",
                    help="thư mục lưu các file *_4size.dxf")
    ap.add_argument("--de", nargs="*", default=list(BO_MAC_DINH), help="danh sách tên đề (vd set_000000)")
    a = ap.parse_args(argv)

    a.ra.mkdir(parents=True, exist_ok=True)
    ket_qua: list[dict[str, Any]] = []
    print(f"{'Đề':<12} {'Loại':>5} {'Mảnh/bộ':>8} {'DT M (m²)':>10} {'S/M':>8} {'L/M':>8} {'XL/M':>8} {'Sai số max':>12} {'KQ':>5}")
    print("-" * 86)
    for ten in a.de:
        file_json = a.nguon / f"{ten}.json"
        file_dxf = a.ra / f"{ten}_4size.dxf"
        kq = chuyen_json_sang_dxf_4size(file_json, file_dxf)
        ket_qua.append(kq)
        dt = kq["dt_theo_size_mm2"]
        print(f"{ten:<12} {kq['so_loai_manh']:>5} {kq['so_manh_moi_bo']:>8} {kq['dt_M_m2']:>10.4f} "
              f"{dt['S'] / dt['M']:>8.4f} {dt['L'] / dt['M']:>8.4f} {dt['XL'] / dt['M']:>8.4f} "
              f"{kq['sai_so_tuong_doi_max']:>12.2e} {'ĐẠT':>5}")

    file_csv = a.ra / "kiem_chung_da_size.csv"
    with file_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["de", "file_dxf", "L_mm", "W_mm", "so_loai_manh", "so_manh_moi_bo",
                    "dt_S_m2", "dt_M_m2", "dt_L_m2", "dt_XL_m2", "sai_so_tuong_doi_max", "hop_le"])
        for kq in ket_qua:
            dt = kq["dt_theo_size_mm2"]
            w.writerow([kq["de"], Path(kq["file_dxf"]).name, kq["L_mm"], kq["W_mm"],
                        kq["so_loai_manh"], kq["so_manh_moi_bo"],
                        f"{dt['S'] / 1e6:.6f}", f"{dt['M'] / 1e6:.6f}",
                        f"{dt['L'] / 1e6:.6f}", f"{dt['XL'] / 1e6:.6f}",
                        f"{kq['sai_so_tuong_doi_max']:.3e}", kq["hop_le"]])
    print(f"\nĐã tạo và kiểm chứng {len(ket_qua)} file DXF AAMA tại {a.ra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
