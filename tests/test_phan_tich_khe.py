"""Phân loại chỗ trống: các phần phải cộng đủ 100% và hốc giữa bốn mảnh phải được nhận ra."""
import pytest

pytest.importorskip("shapely")
from shapely.geometry import box  # noqa: E402

from scripts.phan_tich_khe import tach  # noqa: E402


def test_hoc_giua_khung() -> None:
    """Bốn thanh ghép thành khung 1000 x 1000, chừa hốc 200 x 200 ở giữa (4% diện tích)."""
    khung = [box(0, 0, 1000, 399), box(0, 601, 1000, 1000), box(0, 400, 399, 600), box(601, 400, 1000, 600)]
    s = tach(1000, khung)
    assert sum(s.values()) == pytest.approx(100, abs=0.3)
    assert s["hoc40"] == pytest.approx(4.0, abs=0.2)
    assert s["hoc20"] + s["hep"] + s["mep"] + s["dau"] < 0.3
