"""Bước 2: rập áo thun giả định để chạy thử khi chưa có rập thật. Có rập DXF của xưởng thì bỏ qua."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

import ezdxf

from .hinh_hoc import Diem


def cung(a: Diem, c: Diem, b: Diem, n: int = 8) -> list[Diem]:
    """Đường cong bậc hai từ a đến b, điểm kéo là c, gồm n + 1 điểm."""
    return [((1 - t) ** 2 * a[0] + 2 * t * (1 - t) * c[0] + t * t * b[0],
             (1 - t) ** 2 * a[1] + 2 * t * (1 - t) * c[1] + t * t * b[1])
            for t in (i / n for i in range(n + 1))]


def doi_xung(nua: list[Diem]) -> list[Diem]:
    """Ghép nửa trên (y >= 0) với ảnh gương của nó qua trục x."""
    return nua + [(x, -y) for x, y in reversed(nua) if abs(y) > 1e-9]


def than_ao(k: int, sau_co: float) -> list[Diem]:
    """Thân áo size thứ k; `sau_co` là độ khoét cổ (thân trước 95, thân sau 25)."""
    rong, dai, nach = 500 + 30 * k, 690 + 20 * k, 215 + 8 * k
    co, vai = 88 + 3 * k, (500 + 30 * k) / 2 - 42
    return doi_xung([(0, rong / 2)]
                    + cung((dai - nach, rong / 2), (dai - nach + 30, vai - 15), (dai - 40, vai))
                    + cung((dai, co), (dai - sau_co, co * 0.9), (dai - sau_co, 0)))


def tay_ao(k: int) -> list[Diem]:
    """Tay áo size thứ k."""
    rong, dai = (400 + 18 * k) / 2, 215 + 6 * k
    return doi_xung([(0, rong - 35)] + cung((dai - 130, rong), (dai - 45, rong * 0.55), (dai, 0)))


def vien_co(k: int) -> list[Diem]:
    """Viền cổ size thứ k (hình chữ nhật 45 mm)."""
    return [(0, 0), (45, 0), (45, 470 + 16 * k), (0, 470 + 16 * k)]


def chi_tiet_mau(k: int) -> list[tuple[str, list[Diem], str]]:
    """(tên, đường cắt khi canh sợi dọc trục x, chuỗi Quantity) của size thứ k."""
    return [("THAN_TRUOC", than_ao(k, 95), "1"), ("THAN_SAU", than_ao(k, 25), "1"),
            ("TAY", tay_ao(k), "1,1"), ("VIEN_CO", vien_co(k), "1")]


def tao_rap_mau(ten_file: str, sizes: Sequence[str]) -> None:
    """Ghi DXF kiểu AAMA: mỗi chi tiết một block, đường cắt layer 1, canh sợi layer 7.

    Hình được xoay 90° để thử bước đưa canh sợi về trục x khi đọc (Bước 3).
    """
    doc = ezdxf.new("R2000")
    for k, size in enumerate(sizes):
        for ten, hinh, so_luong in chi_tiet_mau(k):
            khoi = doc.blocks.new(f"{ten}_{size}")
            khoi.add_lwpolyline([(-y, x) for x, y in hinh], close=True, dxfattribs={"layer": "1"})
            khoi.add_line((0, 10), (0, 40), dxfattribs={"layer": "7"})
            for i, chu in enumerate([f"Piece Name: {ten}", f"Size: {size}", f"Quantity: {so_luong}"]):
                khoi.add_text(chu, dxfattribs={"layer": "1", "insert": (0, -20 * i)})
            doc.modelspace().add_blockref(khoi.name, (0, 0))
    doc.saveas(ten_file)


# --- Rập mẫu sản xuất: đủ loại ký hiệu AAMA và 3 mã vải ---

@dataclass(frozen=True)
class MauSanXuat:
    """Một chi tiết của rập mẫu sản xuất, vẽ với canh sợi dọc trục x."""
    ten: str
    hinh: list[Diem]
    so_luong: str = "1"
    vai: str = "CHINH"
    gap: tuple[Diem, Diem] | None = None                    # đường gập đôi, layer 11 (hình chỉ vẽ nửa)
    bam: tuple[list[Diem], ...] = ()                        # dấu bấm chữ V, layer 4
    dui: tuple[Diem, ...] = ()                              # dấu dùi, layer 13
    noi_bo: tuple[list[Diem], ...] = ()                     # đường nội bộ, layer 8
    may: tuple[list[Diem], ...] = ()                        # đường may, layer 14


def nua_than(k: int, sau_co: float, cat_gau: float = 0.0) -> list[Diem]:
    """Nửa thân áo (y >= 0) có cạnh gập nằm trên trục x; `cat_gau` là phần gấu cắt ngắn (dùng cho vải lót).

    >>> nua = nua_than(0, 95); nua[0], nua[-1], min(y for _, y in nua) >= 0
    ((0, 250.0), (0.0, 0.0), True)
    """
    nua = [p for p in than_ao(k, sau_co) if p[1] >= 0]
    return [(max(0, x - cat_gau), y) for x, y in nua] + [(0.0, 0.0)]


def chi_tiet_san_xuat(k: int) -> list[MauSanXuat]:
    """Các chi tiết của size thứ k: thân vẽ nửa + gập đôi, tay, viền cổ (vải chính), thân lót và keo cổ / nẹp."""
    rong, nach = (500 + 30 * k) / 2, 475 + 12 * k           # nửa rộng thân; điểm nách tính từ gấu
    tay = (400 + 18 * k) / 2                                # nửa rộng tay
    dai_co = 470 + 16 * k

    def than(ten: str, sau_co: float, dui: tuple[Diem, ...]) -> MauSanXuat:
        nua = nua_than(k, sau_co)
        bam = [(nach / 2 - 3, rong), (nach / 2, rong - 6), (nach / 2 + 3, rong)]
        return MauSanXuat(ten, nua, gap=(nua[-1], nua[-2]), bam=(bam,), dui=dui,
                          noi_bo=([(25, 0), (25, rong - 12)],), may=([(12, rong - 10), (nach - 12, rong - 10)],))

    def than_lot(ten: str, sau_co: float) -> MauSanXuat:
        nua = nua_than(k, sau_co, cat_gau=30)
        return MauSanXuat(ten, nua, vai="LOT", gap=(nua[-1], nua[-2]))

    return [
        than("THAN_TRUOC", 95, ((nach - 60, 70), (nach - 60, 150))),
        than("THAN_SAU", 25, ()),
        MauSanXuat("TAY", tay_ao(k), "1,1", bam=([(0, -3), (6, 0), (0, 3)],),
                   may=([(12, -(tay - 48)), (12, tay - 48)],)),
        MauSanXuat("VIEN_CO", vien_co(k), noi_bo=([(22.5, 10), (22.5, dai_co - 10)],)),
        than_lot("LOT_TRUOC", 95),
        than_lot("LOT_SAU", 25),
        MauSanXuat("KEO_CO", [(0, 0), (41, 0), (41, dai_co - 4), (0, dai_co - 4)], vai="KEO"),
        MauSanXuat("KEO_NEP", [(0, 0), (180, 0), (180, 35), (0, 35)], "2", vai="KEO"),
    ]


def tao_rap_mau_san_xuat(ten_file: str, sizes: Sequence[str]) -> None:
    """Ghi DXF AAMA giống file CAD của xưởng: gập đôi (11), bấm V (4), dùi (13), nội bộ (8), may (14), 3 mã vải."""
    def quay(ds: Iterable[Diem]) -> list[Diem]:
        return [(-y, x) for x, y in ds]                     # canh sợi về trục y như `tao_rap_mau`

    doc = ezdxf.new("R2000")
    for k, size in enumerate(sizes):
        for ct in chi_tiet_san_xuat(k):
            khoi = doc.blocks.new(f"{ct.ten}_{size}")
            khoi.add_lwpolyline(quay(ct.hinh), close=True, dxfattribs={"layer": "1"})
            khoi.add_line(*quay([(10, 15), (30, 15)]), dxfattribs={"layer": "7"})
            if ct.gap:
                khoi.add_line(*quay(ct.gap), dxfattribs={"layer": "11"})
            for lop, ds_duong in (("4", ct.bam), ("8", ct.noi_bo), ("14", ct.may)):
                for duong in ds_duong:
                    khoi.add_lwpolyline(quay(duong), dxfattribs={"layer": lop})
            for diem in quay(ct.dui):
                khoi.add_point(diem, dxfattribs={"layer": "13"})
            for i, chu in enumerate([f"Piece Name: {ct.ten}", f"Size: {size}", f"Quantity: {ct.so_luong}",
                                     f"Fabric: {ct.vai}"]):
                khoi.add_text(chu, dxfattribs={"layer": "1", "insert": (0, -20 * i)})
            doc.modelspace().add_blockref(khoi.name, (0, 0))
    doc.saveas(ten_file)
