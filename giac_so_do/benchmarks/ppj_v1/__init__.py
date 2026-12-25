"""PPJ-Bench v1: Bộ benchmark chuẩn hóa mô phỏng thực tế sản xuất của PPJ Group (Việt Nam).

Gồm 4 phân khối đúng tỷ trọng năng lực vải/nhà máy của PPJ:
- Denim / Jeans (35%)
- Woven / Dệt thoi (30%)
- Knit / Dệt kim (25%)
- Suit & Outerwear (10%)
"""
from .danh_muc import (
    CHUONG_TRINH_PO,
    ESICUP_SOTA,
    MA_HANG_CORE,
    MA_HANG_FULL,
    PHAN_KHOI_PPJ,
    MaHangPPJ,
    POThucTe,
    lay_danh_muc,
)

__all__ = [
    "CHUONG_TRINH_PO",
    "ESICUP_SOTA",
    "MA_HANG_CORE",
    "MA_HANG_FULL",
    "PHAN_KHOI_PPJ",
    "MaHangPPJ",
    "POThucTe",
    "lay_danh_muc",
]
