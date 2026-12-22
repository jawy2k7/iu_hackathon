"""Bước 1: tham số của một lần chạy. Mọi kích thước tính bằng mm; trục x là chiều dài vải, trục y là khổ vải."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

GOC_REPO = Path(__file__).resolve().parents[2]  # thư mục gốc repo (có solver_cpp/ và src/)
NEST = GOC_REPO / "solver_cpp" / "bin" / "nest"

CHE_DO_CANH_SOI = ("hai_chieu", "mot_chieu", "nghieng_nhe", "cung_chieu_ao")


def _don_mac_dinh() -> dict[str, int]:
    return {"S": 100, "M": 250, "L": 200, "XL": 50}


@dataclass(frozen=True)
class CauHinh:
    """Mặc định lấy theo tài liệu, trừ `bien_khe` (team chốt 22/12) và `dung_sai_cong`.

    >>> CauHinh().sizes
    ['S', 'M', 'L', 'XL']
    """
    don_hang: dict[str, int] = field(default_factory=_don_mac_dinh)  # số áo mỗi size, theo thứ tự size
    kho_vai: float = 1750.0       # khổ vải dùng được, đã trừ biên
    dai_toi_da: float = 8000.0    # chiều dài sơ đồ tối đa
    lop_toi_da: int = 100         # số lớp tối đa mỗi bàn
    buoc_lop: int = 10            # số lớp là bội số của số này
    ban_toi_da: int = 3           # số bàn cắt tối đa
    ao_toi_da: int = 6            # số áo tối đa trong một sơ đồ
    cat_du: float = 0.0           # tỷ lệ cho phép cắt dư, ví dụ 0.03 là 3%
    dau_ban: float = 40.0         # vải hao ở hai đầu bàn, tính cho mỗi lớp
    bien_khe: float = 1.0005      # khe tối thiểu khi giác và khi kiểm tra (đề: >= 1 mm)
    gia_vai: int = 60000          # đồng/m
    chi_phi_ban: int = 500000     # đồng cho mỗi bàn cắt
    giay_moi_so_do: float = 8.0   # thời gian giác một sơ đồ
    so_lan_giac: int = 30         # số sơ đồ được giác thật tối đa
    giay_chon: float = 15.0       # thời gian tối đa cho mỗi lần chọn kế hoạch
    luong: int = min(os.cpu_count() or 1, 8)  # số luồng của nest
    seed: int = 1
    dung_sai_cong: float = 0.05   # độ lệch tối đa khi đổi đường cong DXF thành đa giác

    # --- Bước 9: Quy tắc vải ngành may (mặc định tắt / vải trơn 2 chiều để giữ tương thích GĐ 1) ---
    che_do_canh_soi: str = "hai_chieu"  # hai_chieu (0/180), mot_chieu (0), nghieng_nhe (±deg), cung_chieu_ao
    nghieng_toi_da: float = 0.0         # độ nghiêng tối đa (độ) khi che_do_canh_soi == "nghieng_nhe"
    do_co_x: float = 0.0                # độ co chiều dài (vd 0.02 = 2%), phóng 1/(1 - do_co_x) trước khi giác
    do_co_y: float = 0.0                # độ co khổ vải (vd 0.02 = 2%)
    khe_rieng: dict[str, float] = field(default_factory=dict)  # {tên chi tiết: mm nới thêm quanh đường cắt}
    nhom_ep_keo: tuple[str, ...] = ()   # tên các chi tiết gom thành một khối ép keo trước khi giác
    chong_lech_mau: bool = False        # chia sơ đồ theo đoạn (shading/zoning) để giữ chi tiết 1 áo gần nhau
    ao_moi_doan: int = 2                # số áo tối đa mỗi đoạn khi bật chong_lech_mau

    # --- Bước 10: Tăng tốc & chia đơn lớn (mặc định an toàn) ---
    thu_muc_cache: str | None = None    # đường dẫn thư mục cache SQLite; None = không ghi đĩa
    song_song_so_do: int = 1            # số sơ đồ giác song song cùng lúc (>= 1)
    giay_nhanh: float | None = None     # chế độ 2 pha: giác nhanh để lọc, rồi giác kỹ giay_moi_so_do cho sơ đồ chọn
    dung_uoc_tinh_thong_minh: bool = False  # True: dùng bộ ước tính hồi quy thay cho hằng số +1%
    dung_column_generation: bool = True     # tự dùng sinh cột khi số tổ hợp tỷ lệ size vượt ngưỡng

    @property
    def sizes(self) -> list[str]:
        """Danh sách size theo đúng thứ tự trong đơn hàng; tỷ lệ size là tuple cùng thứ tự."""
        return list(self.don_hang)
