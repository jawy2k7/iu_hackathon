"""Bước 2: rập áo thun giả định để chạy thử khi chưa có rập thật. Có rập DXF của xưởng thì bỏ qua."""
from __future__ import annotations

from typing import Sequence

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
