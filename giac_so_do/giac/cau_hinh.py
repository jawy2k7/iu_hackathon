"""Bước 1: tham số của một lần chạy. Mọi kích thước tính bằng mm; trục x là chiều dài vải, trục y là khổ vải."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path

GOC_REPO = Path(__file__).resolve().parents[2]  # thư mục gốc repo (có solver_cpp/ và src/)
NEST = GOC_REPO / "solver_cpp" / "bin" / "nest_giac"
NEST_NFP = GOC_REPO / "solver_cpp" / "bin" / "nest"
DONG_CO_HOP_LE = ("wave6", "nfp", "tu_dong", "song_song", "nfp_ep")

CHE_DO_CANH_SOI = ("hai_chieu", "mot_chieu", "nghieng_nhe", "cung_chieu_ao", "bon_chieu", "tu_do")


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
    # hai_chieu / nghieng_nhe (0, 180), mot_chieu (0), cung_chieu_ao (mỗi áo 0 hoặc 180), bon_chieu (bội 90), tu_do
    che_do_canh_soi: str = "hai_chieu"
    nghieng_toi_da: float = 0.0         # độ nghiêng ± quanh mỗi chiều, 0..15; bon_chieu và tu_do bỏ qua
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

    # --- PPJ Wave 1: góc riêng từng chi tiết, vải sọc/caro, vùng lỗi vải (mặc định tắt) ---
    goc_chi_tiet: dict[str, tuple[float, ...]] = field(default_factory=dict)  # {tên chi tiết: các góc (độ) được đặt}
    chu_ky_soc_x: float = 0.0           # chu kỳ sọc theo chiều dài vải; 0 = không canh theo trục này
    chu_ky_soc_y: float = 0.0           # chu kỳ sọc theo khổ vải; 0 = không canh theo trục này
    dung_sai_soc: float = 1.0           # độ lệch pha sọc cho phép
    nhom_canh_soc: tuple[tuple[str, ...], ...] = ()  # các nhóm tên chi tiết phải trùng pha sọc trong cùng một áo
    vung_loi_vai: tuple[tuple[float, float, float, float], ...] = ()  # (x0, y0, x1, y1) trên sơ đồ, cấm đặt chi tiết
    # wave6 | nfp | tu_dong | song_song | nfp_ep. Mặc định nfp từ 25/12: Kaggle 12 mã × 3 seed, hơn wave6 ở mọi chế độ đo
    # (4 giây: +1,6 đến +4,0 điểm độ phủ; 15 giây: +1,2 đến +3,7). Sọc, vùng lỗi, góc riêng thì tự về wave6.
    dong_co: str = "nfp"

    def __post_init__(self) -> None:
        """Kiểm các trường PPJ Wave 1 và lựa chọn động cơ; sai thì báo ngay thay vì để lỗi lọt xuống lúc giác.

        >>> CauHinh(vung_loi_vai=((10, 0, 10, 5),))
        Traceback (most recent call last):
        ...
        ValueError: vung_loi_vai: (10, 0, 10, 5) phải có x1 > x0 và y1 > y0
        """
        if self.dong_co not in DONG_CO_HOP_LE:
            raise ValueError(f"dong_co '{self.dong_co}' không thuộc {DONG_CO_HOP_LE}")
        for ten in ("chu_ky_soc_x", "chu_ky_soc_y", "dung_sai_soc"):
            v = getattr(self, ten)
            if not (math.isfinite(v) and v >= 0):
                raise ValueError(f"{ten} phải hữu hạn và >= 0, đang là {v}")
        for vung in self.vung_loi_vai:
            if len(vung) != 4 or not all(math.isfinite(t) for t in vung):
                raise ValueError(f"vung_loi_vai: {vung} phải gồm 4 số hữu hạn (x0, y0, x1, y1)")
            if not (vung[2] > vung[0] and vung[3] > vung[1]):
                raise ValueError(f"vung_loi_vai: {vung} phải có x1 > x0 và y1 > y0")
        for ten, goc in self.goc_chi_tiet.items():
            if not goc:
                raise ValueError(f"goc_chi_tiet[{ten!r}] không được rỗng")
            if not all(math.isfinite(g) for g in goc):
                raise ValueError(f"goc_chi_tiet[{ten!r}] có góc không hữu hạn: {tuple(goc)}")

    @property
    def sizes(self) -> list[str]:
        """Danh sách size theo đúng thứ tự trong đơn hàng; tỷ lệ size là tuple cùng thứ tự."""
        return list(self.don_hang)


def _kiem_do_co(ten: str, *do_co: float) -> None:
    if not all(math.isfinite(c) and 0 <= c < 0.5 for c in do_co):
        raise ValueError(f"{ten}: độ co phải nằm trong [0; 0,5), đang là {do_co}")


@dataclass(frozen=True)
class CuonVai:
    """Một cây vải trong kho: khổ dùng được (mm), chiều dài còn lại (m), lô màu, độ co sau wash.

    >>> CuonVai("C01", 1500, 120.0).lo_mau
    'L0'
    """
    ma_cuon: str
    kho_vai: float
    dai_m: float
    lo_mau: str = "L0"
    do_co_x: float = 0.0
    do_co_y: float = 0.0
    gia_vai: int | None = None  # đồng/m; None = lấy cfg.gia_vai

    def __post_init__(self) -> None:
        if not (math.isfinite(self.kho_vai) and self.kho_vai > 0):
            raise ValueError(f"cuộn {self.ma_cuon}: kho_vai phải > 0")
        if not (math.isfinite(self.dai_m) and self.dai_m >= 0):
            raise ValueError(f"cuộn {self.ma_cuon}: dai_m phải >= 0")
        if self.gia_vai is not None and self.gia_vai < 0:
            raise ValueError(f"cuộn {self.ma_cuon}: gia_vai phải >= 0")
        _kiem_do_co(f"cuộn {self.ma_cuon}", self.do_co_x, self.do_co_y)


@dataclass(frozen=True)
class NhomDoCo:
    """Nhóm vải cùng độ co. `don_hang` là số áo của nhóm; bỏ trống thì chia đơn theo `ty_trong`."""
    ten_nhom: str
    do_co_x: float
    do_co_y: float
    don_hang: dict[str, int] | None = None
    ty_trong: float | None = None

    def __post_init__(self) -> None:
        _kiem_do_co(f"nhóm {self.ten_nhom}", self.do_co_x, self.do_co_y)
        if self.ty_trong is not None and not (math.isfinite(self.ty_trong) and self.ty_trong >= 0):
            raise ValueError(f"nhóm {self.ten_nhom}: ty_trong phải >= 0")
