"""Đặc tả bất biến của bộ benchmark PPJ-Bench v1 (tầng Core 12 mã & tầng Full 60 mã).

Mọi tham số phân khối dựa trên số liệu công khai của PPJ Group (46 triệu sp/năm;
24M yd Denim, 40M yd Woven, 7.000 tấn Knit/năm; 4 phân khối Denim/Woven/Knit/Suit)
kết hợp quy chuẩn kỹ thuật nhà máy cắt xuất khẩu Mỹ/EU/Nhật.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any


# Trọng số 4 phân khối PPJ, giá vải tham chiếu (VNĐ/m) và chi phí trải bàn (VNĐ/bàn)
PHAN_KHOI_PPJ: dict[str, dict[str, Any]] = {
    "denim": {
        "ten": "Denim / Jeans",
        "trong_so": 0.35,
        "gia_vai": 95000,       # vải denim cotton-spandex/indigo khổ 58-60"
        "chi_phi_ban": 600000,  # bàn cắt vải dày + đối chiếu lô wash
        "kho_mac_dinh": 1480.0,
        "lop_mac_dinh": 50,
    },
    "woven": {
        "ten": "Woven / Dệt thoi",
        "trong_so": 0.30,
        "gia_vai": 72000,       # vải sơ mi / khaki / chinos khổ 58-60"
        "chi_phi_ban": 520000,
        "kho_mac_dinh": 1480.0,
        "lop_mac_dinh": 70,
    },
    "knit": {
        "ten": "Knit / Dệt kim",
        "trong_so": 0.25,
        "gia_vai": 58000,       # single jersey / pique / french terry khổ 175-180 cm
        "chi_phi_ban": 450000,
        "kho_mac_dinh": 1780.0,
        "lop_mac_dinh": 100,
    },
    "suit": {
        "ten": "Suit & Outerwear",
        "trong_so": 0.10,
        "gia_vai": 145000,      # vải wool-blend / dạ / veston cao cấp
        "chi_phi_ban": 750000,
        "kho_mac_dinh": 1480.0,
        "lop_mac_dinh": 30,
    },
}

# Các chế độ canh sợi chuẩn để đối chứng chẩn đoán
CHE_DO_CANH_SOI_BENCH: tuple[tuple[str, str, float], ...] = (
    ("hai_chieu", "hai_chieu", 0.0),
    ("mot_chieu", "mot_chieu", 0.0),
    ("nghieng_1", "nghieng_nhe", 1.0),
    ("nghieng_2", "nghieng_nhe", 2.0),
    ("nghieng_3", "nghieng_nhe", 3.0),
    ("cung_chieu_ao", "cung_chieu_ao", 0.0),
)

# 4 chế độ chính tương ứng với 4 chế độ của hệ thống (nghieng_nhe mặc định ±2° cho Knit/Woven, ±1° cho Denim/Suit)
CHE_DO_CHINH_4: tuple[str, ...] = ("hai_chieu", "mot_chieu", "nghieng_nhe", "cung_chieu_ao")

SEED_CORE: tuple[int, ...] = (1, 2, 3)

# Bảng nhảy size phi tuyến (trục dài kx, trục ngang ky) — chuẩn ngành may (ngang tăng nhanh hơn dọc)
BANG_NHAY_6: dict[str, tuple[float, float]] = {
    "XS": (0.94, 0.88),
    "S": (0.97, 0.94),
    "M": (1.00, 1.00),
    "L": (1.03, 1.06),
    "XL": (1.06, 1.13),
    "2XL": (1.09, 1.20),
}

BANG_NHAY_5_KNIT: dict[str, tuple[float, float]] = {
    "S": (0.96, 0.93),
    "M": (1.00, 1.00),
    "L": (1.04, 1.07),
    "XL": (1.07, 1.14),
    "2XL": (1.10, 1.21),
}

# Bảng nhảy size quần jeans theo vòng eo (waist 28..40 inch): dài ống tăng nhẹ, vòng eo/hông tăng rõ
BANG_NHAY_JEANS_6: dict[str, tuple[float, float]] = {
    "W28": (0.97, 0.87),
    "W30": (0.985, 0.93),
    "W32": (1.00, 1.00),
    "W34": (1.015, 1.06),
    "W36": (1.03, 1.13),
    "W38": (1.04, 1.19),
}

BANG_NHAY_JEANS_8: dict[str, tuple[float, float]] = {
    "W28": (0.97, 0.87),
    "W30": (0.985, 0.93),
    "W31": (0.992, 0.965),
    "W32": (1.00, 1.00),
    "W33": (1.008, 1.03),
    "W34": (1.015, 1.06),
    "W36": (1.03, 1.13),
    "W38": (1.04, 1.19),
}

BANG_NHAY_JEANS_10: dict[str, tuple[float, float]] = {
    "W28": (0.97, 0.87),
    "W29": (0.978, 0.90),
    "W30": (0.985, 0.93),
    "W31": (0.992, 0.965),
    "W32": (1.00, 1.00),
    "W33": (1.008, 1.03),
    "W34": (1.015, 1.06),
    "W36": (1.03, 1.13),
    "W38": (1.04, 1.19),
    "W40": (1.05, 1.25),
}

BANG_NHAY_SUIT_6: dict[str, tuple[float, float]] = {
    "46": (0.95, 0.90),
    "48": (0.975, 0.95),
    "50": (1.00, 1.00),
    "52": (1.025, 1.05),
    "54": (1.05, 1.11),
    "56": (1.075, 1.17),
}

BANG_NHAY_THEO_TEN: dict[str, dict[str, tuple[float, float]]] = {
    "nam_6": BANG_NHAY_6,
    "nu_6": BANG_NHAY_6,
    "knit_5": BANG_NHAY_5_KNIT,
    "jeans_6": BANG_NHAY_JEANS_6,
    "jeans_8": BANG_NHAY_JEANS_8,
    "jeans_10": BANG_NHAY_JEANS_10,
    "suit_6": BANG_NHAY_SUIT_6,
}

# Đường cong đơn hàng xuất khẩu (chuẩn hóa tỷ trọng size, áp linh hoạt cho 5/6/8/10 size)
CHUONG_TRINH_PO: dict[str, dict[str, Any]] = {
    "PO_BELL": {
        "mo_ta": "Đơn xuất khẩu Mỹ/EU phân phối chuông chuẩn (1.800–2.400 sp)",
        "cat_du": 0.0,
        "buoc_lop": 10,
        "ban_toi_da": 4,
        "theo_so_size": {
            5: (200, 450, 550, 400, 200),
            6: (100, 300, 550, 550, 350, 150),
            8: (100, 250, 300, 450, 400, 350, 250, 100),
            10: (80, 120, 220, 280, 400, 380, 320, 240, 160, 100),
        },
    },
    "PO_BROKEN": {
        "mo_ta": "Đơn bổ sung lẻ size (broken size, 300–450 sp, cho cắt dư 2%)",
        "cat_du": 0.02,
        "buoc_lop": 5,
        "ban_toi_da": 4,
        "theo_so_size": {
            5: (35, 115, 70, 95, 25),
            6: (25, 85, 130, 45, 95, 20),
            8: (15, 45, 30, 110, 65, 80, 35, 20),
            10: (15, 20, 45, 30, 95, 65, 75, 40, 25, 10),
        },
    },
    "PO_BULK": {
        "mo_ta": "Đơn xuất khẩu đại trà số lượng lớn (4.500–6.000 sp, ép nhiều bàn cắt)",
        "cat_du": 0.01,
        "buoc_lop": 10,
        "ban_toi_da": 6,
        "theo_so_size": {
            5: (500, 1200, 1500, 1100, 500),
            6: (300, 800, 1500, 1500, 900, 400),
            8: (250, 600, 750, 1150, 1050, 900, 650, 300),
            10: (200, 300, 550, 700, 1050, 950, 800, 600, 400, 250),
        },
    },
}

# Tham chiếu SOTA quốc tế trên bộ ESICUP (Sparrow 2025 / ESICUP literature, khe = 0 mm)
# Lưu ý: nest của đội luôn giữ khe an toàn >= 1,0005 mm, nên hiệu suất thực tế luôn thấp hơn khe=0
# một lượng hình học tính được từ tổng chu vi chi tiết × 0,5 mm.
ESICUP_SOTA: dict[str, dict[str, Any]] = {
    "trousers": {
        "phan_khoi": "denim",
        "kho_chuan_mm": 1480.0,
        "so_manh": 64,
        "goc_esicup": (0, 180),
        "sota_hieu_suat_khe0": 0.903,  # ~90.3% (Sparrow / Gardeyn 2025, gap=0)
        "nguon": "ESICUP trousers (Oliveira et al. 2000; Sparrow 2025)",
    },
    "shirts": {
        "phan_khoi": "woven",
        "kho_chuan_mm": 1480.0,
        "so_manh": 99,
        "goc_esicup": (0, 180),
        "sota_hieu_suat_khe0": 0.896,  # ~89.6% (Sparrow 2025, gap=0)
        "nguon": "ESICUP shirts (Dowsland et al. 1998; Sparrow 2025)",
    },
    "swim": {
        "phan_khoi": "knit",
        "kho_chuan_mm": 1750.0,
        "so_manh": 48,
        "goc_esicup": (0, 180),
        "sota_hieu_suat_khe0": 0.768,  # ~76.8% (Sparrow 2025, gap=0)
        "nguon": "ESICUP swim (Oliveira et al. 2000; Sparrow 2025)",
    },
    "albano": {
        "phan_khoi": "woven",
        "kho_chuan_mm": 1480.0,
        "so_manh": 24,
        "goc_esicup": (0, 180),
        "sota_hieu_suat_khe0": 0.892,  # ~89.2% (Sparrow 2025, gap=0)
        "nguon": "ESICUP albano (Albano & Sapuppo 1980; Sparrow 2025)",
    },
    "mao": {
        "phan_khoi": "denim",
        "kho_chuan_mm": 1480.0,
        "so_manh": 20,
        "goc_esicup": (0, 90, 180, 270),
        "sota_hieu_suat_khe0": 0.858,  # ~85.8% (4-way ESICUP, gap=0)
        "nguon": "ESICUP mao (terrestrial trouser marker)",
    },
    "marques": {
        "phan_khoi": "woven",
        "kho_chuan_mm": 1480.0,
        "so_manh": 24,
        "goc_esicup": (0, 90, 180, 270),
        "sota_hieu_suat_khe0": 0.909,  # ~90.9% (4-way ESICUP, gap=0)
        "nguon": "ESICUP marques (Marques et al. 1991)",
    },
    "dagli": {
        "phan_khoi": "suit",
        "kho_chuan_mm": 1480.0,
        "so_manh": 30,
        "goc_esicup": (0, 180),
        "sota_hieu_suat_khe0": 0.885,  # ~88.5% (2-way ESICUP, gap=0)
        "nguon": "ESICUP dagli (Ratanapan & Dagli 1997)",
    },
}


@dataclass(frozen=True)
class POThucTe:
    """Một kịch bản đơn hàng doanh nghiệp gắn với một mã hàng PPJ."""
    ma_po: str
    ma_hang: str
    loai_po: str
    don_hang: dict[str, int]
    cat_du: float
    buoc_lop: int
    ban_toi_da: int


@dataclass(frozen=True)
class MaHangPPJ:
    """Định nghĩa một mã hàng hoàn chỉnh trong bộ PPJ-Bench v1."""
    ma: str
    ten: str
    phan_khoi: str              # denim | woven | knit | suit
    tang: str                   # core | full
    nguon: str                  # esicup | garmentcode | train
    tham_so_nguon: dict[str, Any]
    bang_size: str              # khóa trong BANG_NHAY_THEO_TEN
    kho_vai: float              # mm
    dai_toi_da: float           # mm
    lop_toi_da: int
    ao_toi_da: int
    ty_le_loi: tuple[int, ...]  # tỷ lệ chuẩn cho bài test lõi 4 chế độ canh sợi
    nghieng_mac_dinh: float     # độ nghiêng thực tế cho phép ở phân khối này (1° Denim/Suit, 2° Woven/Knit)
    do_co_x: float = 0.0
    do_co_y: float = 0.0
    nhom_ep_keo: tuple[str, ...] = ()
    chong_lech_mau: bool = False
    ao_moi_doan: int = 2
    po_mac_dinh: str = "PO_BELL"

    @property
    def sizes(self) -> tuple[str, ...]:
        return tuple(BANG_NHAY_THEO_TEN[self.bang_size].keys())

    @property
    def gia_vai(self) -> int:
        return int(PHAN_KHOI_PPJ[self.phan_khoi]["gia_vai"])

    @property
    def chi_phi_ban(self) -> int:
        return int(PHAN_KHOI_PPJ[self.phan_khoi]["chi_phi_ban"])

    def tao_po(self, loai_po: str | None = None) -> POThucTe:
        loai = loai_po or self.po_mac_dinh
        mau = CHUONG_TRINH_PO[loai]
        sl = mau["theo_so_size"][len(self.sizes)]
        # Bảo đảm số bàn tối đa khả thi về mặt vật lý theo độ dày vải (lop_toi_da) và ao_toi_da
        suc_chua_ban = self.lop_toi_da * max(self.ao_toi_da - 1, 1)
        ban_toi_da = max(int(mau["ban_toi_da"]), math.ceil(sum(sl) / suc_chua_ban) + 3)
        return POThucTe(
            ma_po=f"{self.ma}__{loai}",
            ma_hang=self.ma,
            loai_po=loai,
            don_hang=dict(zip(self.sizes, sl)),
            cat_du=float(mau["cat_du"]),
            buoc_lop=int(mau["buoc_lop"]),
            ban_toi_da=ban_toi_da,
        )


# =============================================================================
# TẦNG 1: PPJ-CORE (12 MÃ HÀNG CHỦ LỰC — 4 DENIM, 4 WOVEN, 3 KNIT, 1 SUIT)
# =============================================================================
MA_HANG_CORE: tuple[MaHangPPJ, ...] = (
    # --- KHỐI 1: DENIM / JEANS (35%) ---
    MaHangPPJ(
        ma="DN01_esicup_trousers_6size",
        ten="Quần Denim/Trousers công nghiệp (ESICUP, 6 size W28-W38)",
        phan_khoi="denim",
        tang="core",
        nguon="esicup",
        tham_so_nguon={"ten_file": "trousers", "chia_so_luong": 4, "kho_tham_chieu": 1480.0},
        bang_size="jeans_6",
        kho_vai=1480.0,
        dai_toi_da=10000.0,
        lop_toi_da=50,
        ao_toi_da=6,
        ty_le_loi=(0, 1, 2, 1, 0, 0),  # 4 quần
        nghieng_mac_dinh=1.0,
        do_co_x=0.025,
        do_co_y=0.015,
        po_mac_dinh="PO_BELL",
    ),
    MaHangPPJ(
        ma="DN02_gc_jeans_5pocket_8size",
        ten="Quần Jeans 5 túi nam 1:1 (GarmentCode nhân trắc học, 8 size W28-W38)",
        phan_khoi="denim",
        tang="core",
        nguon="garmentcode",
        tham_so_nguon={"kieu": "jeans_5pocket", "gioi": "male"},
        bang_size="jeans_8",
        kho_vai=1480.0,
        dai_toi_da=10000.0,
        lop_toi_da=50,
        ao_toi_da=6,
        ty_le_loi=(0, 1, 0, 2, 0, 1, 1, 0),  # 5 quần jeans
        nghieng_mac_dinh=1.0,
        do_co_x=0.030,
        do_co_y=0.020,
        po_mac_dinh="PO_BULK",
    ),
    MaHangPPJ(
        ma="DN03_gc_denim_jacket_6size",
        ten="Áo khoác Denim Trucker (GarmentCode 18 chi tiết, 6 size XS-2XL)",
        phan_khoi="denim",
        tang="core",
        nguon="garmentcode",
        tham_so_nguon={"kieu": "denim_jacket", "gioi": "male"},
        bang_size="nam_6",
        kho_vai=1480.0,
        dai_toi_da=10000.0,
        lop_toi_da=40,
        ao_toi_da=6,
        ty_le_loi=(0, 1, 2, 1, 1, 0),  # 5 áo khoác
        nghieng_mac_dinh=1.0,
        do_co_x=0.020,
        do_co_y=0.015,
        nhom_ep_keo=("left_collar_back", "right_collar_back", "sl_left_cuff_f", "sl_right_cuff_f"),
        po_mac_dinh="PO_BROKEN",
    ),
    MaHangPPJ(
        ma="DN04_train_jeans_10size",
        ten="Quần Denim đa size lớn (ITHackathon set_000100 chuẩn 1:1, 10 size W28-W40)",
        phan_khoi="denim",
        tang="core",
        nguon="train",
        tham_so_nguon={"ten_de": "set_000100", "he_so_1_1": 1.65},
        bang_size="jeans_10",
        kho_vai=1500.0,
        dai_toi_da=10000.0,
        lop_toi_da=50,
        ao_toi_da=6,
        ty_le_loi=(0, 0, 1, 0, 2, 0, 1, 1, 0, 0),  # 5 quần
        nghieng_mac_dinh=1.0,
        do_co_x=0.025,
        do_co_y=0.015,
        po_mac_dinh="PO_BULK",
    ),
    # --- KHỐI 2: WOVEN / DỆT THOI (30%) ---
    MaHangPPJ(
        ma="WV01_esicup_shirts_6size",
        ten="Áo sơ mi dệt thoi công nghiệp (ESICUP shirts, 6 size XS-2XL)",
        phan_khoi="woven",
        tang="core",
        nguon="esicup",
        tham_so_nguon={"ten_file": "shirts", "chia_so_luong": 8, "kho_tham_chieu": 1480.0},
        bang_size="nam_6",
        kho_vai=1480.0,
        dai_toi_da=10000.0,
        lop_toi_da=70,
        ao_toi_da=6,
        ty_le_loi=(0, 1, 2, 2, 1, 0),  # 6 áo sơ mi
        nghieng_mac_dinh=2.0,
        po_mac_dinh="PO_BELL",
    ),
    MaHangPPJ(
        ma="WV02_gc_dress_shirt_6size",
        ten="Áo sơ mi công sở tay dài (GarmentCode 18 chi tiết, 6 size XS-2XL)",
        phan_khoi="woven",
        tang="core",
        nguon="garmentcode",
        tham_so_nguon={"kieu": "dress_shirt", "gioi": "male"},
        bang_size="nam_6",
        kho_vai=1480.0,
        dai_toi_da=10000.0,
        lop_toi_da=70,
        ao_toi_da=6,
        ty_le_loi=(0, 1, 2, 1, 1, 0),  # 5 áo
        nghieng_mac_dinh=2.0,
        do_co_x=0.010,
        do_co_y=0.010,
        nhom_ep_keo=("left_collar_back", "right_collar_back", "sl_left_cuff_f", "sl_right_cuff_f"),
        po_mac_dinh="PO_BELL",
    ),
    MaHangPPJ(
        ma="WV03_gc_chinos_8size",
        ten="Quần Khaki / Chinos xuất Mỹ (GarmentCode 10 chi tiết, 8 size W28-W38)",
        phan_khoi="woven",
        tang="core",
        nguon="garmentcode",
        tham_so_nguon={"kieu": "chinos_pants", "gioi": "male"},
        bang_size="jeans_8",
        kho_vai=1480.0,
        dai_toi_da=10000.0,
        lop_toi_da=60,
        ao_toi_da=6,
        ty_le_loi=(0, 1, 0, 2, 1, 1, 0, 0),  # 5 quần
        nghieng_mac_dinh=1.5,
        do_co_x=0.015,
        do_co_y=0.010,
        po_mac_dinh="PO_BULK",
    ),
    MaHangPPJ(
        ma="WV04_gc_woven_dress_6size",
        ten="Đầm dệt thoi nữ 6 mảnh xòe (GarmentCode 16 chi tiết, 6 size XS-2XL)",
        phan_khoi="woven",
        tang="core",
        nguon="garmentcode",
        tham_so_nguon={"kieu": "woven_dress", "gioi": "female"},
        bang_size="nu_6",
        kho_vai=1480.0,
        dai_toi_da=10000.0,
        lop_toi_da=70,
        ao_toi_da=5,
        ty_le_loi=(0, 1, 2, 1, 0, 0),  # 4 đầm
        nghieng_mac_dinh=2.0,
        po_mac_dinh="PO_BROKEN",
    ),
    # --- KHỐI 3: KNIT / DỆT KIM (25%) ---
    MaHangPPJ(
        ma="KN01_gc_tshirt_crew_6size",
        ten="Áo thun Single Jersey cổ tròn (GarmentCode 9 chi tiết, 6 size XS-2XL)",
        phan_khoi="knit",
        tang="core",
        nguon="garmentcode",
        tham_so_nguon={"kieu": "tshirt_crew", "gioi": "male"},
        bang_size="nam_6",
        kho_vai=1780.0,
        dai_toi_da=10000.0,
        lop_toi_da=110,
        ao_toi_da=6,
        ty_le_loi=(0, 1, 2, 2, 1, 0),  # 6 áo thun
        nghieng_mac_dinh=2.0,
        do_co_x=0.040,
        do_co_y=0.035,
        po_mac_dinh="PO_BELL",
    ),
    MaHangPPJ(
        ma="KN02_gc_hoodie_terry_6size",
        ten="Áo Hoodie nỉ French Terry (GarmentCode 15 chi tiết có nón, 6 size XS-2XL)",
        phan_khoi="knit",
        tang="core",
        nguon="garmentcode",
        tham_so_nguon={"kieu": "hoodie_terry", "gioi": "male"},
        bang_size="nam_6",
        kho_vai=1800.0,
        dai_toi_da=10000.0,
        lop_toi_da=80,
        ao_toi_da=6,
        ty_le_loi=(0, 1, 2, 1, 1, 0),  # 5 hoodie
        nghieng_mac_dinh=2.0,
        do_co_x=0.035,
        do_co_y=0.030,
        po_mac_dinh="PO_BELL",
    ),
    MaHangPPJ(
        ma="KN03_esicup_swim_5size",
        ten="Đồ thể thao / Activewear cong lõm gắt (ESICUP swim, 5 size S-2XL)",
        phan_khoi="knit",
        tang="core",
        nguon="esicup",
        tham_so_nguon={"ten_file": "swim", "chia_so_luong": 3, "kho_tham_chieu": 1750.0},
        bang_size="knit_5",
        kho_vai=1750.0,
        dai_toi_da=10000.0,
        lop_toi_da=100,
        ao_toi_da=6,
        ty_le_loi=(1, 2, 2, 1, 0),  # 6 bộ
        nghieng_mac_dinh=2.0,
        do_co_x=0.030,
        do_co_y=0.030,
        po_mac_dinh="PO_BROKEN",
    ),
    # --- KHỐI 4: SUIT & OUTERWEAR (10%) ---
    MaHangPPJ(
        ma="SU01_gc_blazer_suit_6size",
        ten="Áo Veston / Blazer công sở (GarmentCode 20 chi tiết chiết ly, 6 size 46-56)",
        phan_khoi="suit",
        tang="core",
        nguon="garmentcode",
        tham_so_nguon={"kieu": "blazer_suit", "gioi": "male"},
        bang_size="suit_6",
        kho_vai=1480.0,
        dai_toi_da=9000.0,
        lop_toi_da=30,
        ao_toi_da=5,
        ty_le_loi=(0, 1, 2, 1, 0, 0),  # 4 veston
        nghieng_mac_dinh=1.0,
        do_co_x=0.010,
        do_co_y=0.010,
        nhom_ep_keo=("left_collar_front", "right_collar_front", "left_collar_back", "right_collar_back"),
        chong_lech_mau=True,
        ao_moi_doan=2,
        po_mac_dinh="PO_BROKEN",
    ),
)


def _tao_danh_muc_mo_rong_full() -> tuple[MaHangPPJ, ...]:
    """48 mã hàng mở rộng (8 mã ESICUP/GarmentCode + 40 mã ITHackathon/train chuẩn 1:1) -> tổng 60 mã PPJ-Full."""
    bo_sung_cad: tuple[MaHangPPJ, ...] = (
        MaHangPPJ(
            ma="DN05_esicup_mao_6size",
            ten="Quần Denim công nghiệp Mao (ESICUP mao, 6 size W28-W38)",
            phan_khoi="denim", tang="full", nguon="esicup",
            tham_so_nguon={"ten_file": "mao", "chia_so_luong": 2, "kho_tham_chieu": 1480.0},
            bang_size="jeans_6", kho_vai=1480.0, dai_toi_da=10000.0, lop_toi_da=50, ao_toi_da=6,
            ty_le_loi=(0, 1, 2, 1, 1, 0), nghieng_mac_dinh=1.0, do_co_x=0.025, do_co_y=0.015,
        ),
        MaHangPPJ(
            ma="DN06_gc_wide_jeans_6size",
            ten="Quần Jeans ống rộng nữ cạp cao (GarmentCode, 6 size XS-2XL)",
            phan_khoi="denim", tang="full", nguon="garmentcode",
            tham_so_nguon={"kieu": "wide_jeans_female", "gioi": "female"},
            bang_size="nu_6", kho_vai=1480.0, dai_toi_da=10000.0, lop_toi_da=50, ao_toi_da=6,
            ty_le_loi=(0, 1, 2, 1, 1, 0), nghieng_mac_dinh=1.0, do_co_x=0.025, do_co_y=0.020,
        ),
        MaHangPPJ(
            ma="WV05_esicup_albano_6size",
            ten="Áo khoác dệt thoi Albano (ESICUP albano, 6 size XS-2XL)",
            phan_khoi="woven", tang="full", nguon="esicup",
            tham_so_nguon={"ten_file": "albano", "chia_so_luong": 2, "kho_tham_chieu": 1480.0},
            bang_size="nam_6", kho_vai=1480.0, dai_toi_da=10000.0, lop_toi_da=60, ao_toi_da=5,
            ty_le_loi=(0, 1, 2, 1, 0, 0), nghieng_mac_dinh=1.5,
        ),
        MaHangPPJ(
            ma="WV06_esicup_marques_6size",
            ten="Dệt thoi đa giác Marques (ESICUP marques, 6 size XS-2XL)",
            phan_khoi="woven", tang="full", nguon="esicup",
            tham_so_nguon={"ten_file": "marques", "chia_so_luong": 2, "kho_tham_chieu": 1480.0},
            bang_size="nam_6", kho_vai=1480.0, dai_toi_da=10000.0, lop_toi_da=70, ao_toi_da=6,
            ty_le_loi=(0, 1, 2, 1, 1, 0), nghieng_mac_dinh=2.0,
        ),
        MaHangPPJ(
            ma="WV07_gc_pencil_skirt_6size",
            ten="Chân váy bút chì công sở (GarmentCode, 6 size XS-2XL)",
            phan_khoi="woven", tang="full", nguon="garmentcode",
            tham_so_nguon={"kieu": "pencil_skirt", "gioi": "female"},
            bang_size="nu_6", kho_vai=1480.0, dai_toi_da=9000.0, lop_toi_da=70, ao_toi_da=6,
            ty_le_loi=(0, 1, 2, 2, 1, 0), nghieng_mac_dinh=2.0,
        ),
        MaHangPPJ(
            ma="KN04_gc_polo_pique_6size",
            ten="Áo Polo vải Pique cổ bẻ (GarmentCode, 6 size XS-2XL)",
            phan_khoi="knit", tang="full", nguon="garmentcode",
            tham_so_nguon={"kieu": "polo_pique", "gioi": "male"},
            bang_size="nam_6", kho_vai=1780.0, dai_toi_da=10000.0, lop_toi_da=100, ao_toi_da=6,
            ty_le_loi=(0, 1, 2, 2, 1, 0), nghieng_mac_dinh=2.0, do_co_x=0.035, do_co_y=0.030,
        ),
        MaHangPPJ(
            ma="KN05_gc_sweatpants_6size",
            ten="Quần Jogger nỉ có bo gấu (GarmentCode, 6 size XS-2XL)",
            phan_khoi="knit", tang="full", nguon="garmentcode",
            tham_so_nguon={"kieu": "sweatpants_cuff", "gioi": "male"},
            bang_size="nam_6", kho_vai=1800.0, dai_toi_da=10000.0, lop_toi_da=90, ao_toi_da=6,
            ty_le_loi=(0, 1, 2, 1, 1, 0), nghieng_mac_dinh=2.0, do_co_x=0.035, do_co_y=0.030,
        ),
        MaHangPPJ(
            ma="SU02_gc_suit_trousers_6size",
            ten="Quần âu Veston cao cấp (GarmentCode, 6 size 46-56)",
            phan_khoi="suit", tang="full", nguon="garmentcode",
            tham_so_nguon={"kieu": "suit_trousers", "gioi": "male"},
            bang_size="suit_6", kho_vai=1480.0, dai_toi_da=9000.0, lop_toi_da=30, ao_toi_da=6,
            ty_le_loi=(0, 1, 2, 1, 1, 0), nghieng_mac_dinh=1.0, chong_lech_mau=True, ao_moi_doan=2,
        ),
    )

    # 40 mã hàng mở rộng từ ITHackathon/train (bước 25, loại trừ set_000100 đã ở Core, thêm set_000125)
    # Phân bổ đúng tỷ trọng PPJ: 15 Denim, 11 Woven, 10 Knit, 4 Suit (tổng Full 60 = 21 Denim [35%], 18 Woven [30%], 15 Knit [25%], 6 Suit [10%])
    chi_so_train = [i for i in range(0, 1000, 25) if i != 100] + [125]
    assert len(chi_so_train) == 40
    phan_bo = (
        [("denim", "jeans_8", 1480.0, 50, (0, 1, 0, 2, 0, 1, 1, 0), 1.0, 0.025, 0.015)] * 15
        + [("woven", "nam_6", 1480.0, 70, (0, 1, 2, 1, 1, 0), 2.0, 0.010, 0.010)] * 11
        + [("knit", "nam_6", 1780.0, 100, (0, 1, 2, 2, 1, 0), 2.0, 0.035, 0.030)] * 10
        + [("suit", "suit_6", 1480.0, 30, (0, 1, 2, 1, 0, 0), 1.0, 0.010, 0.010)] * 4
    )
    bo_sung_train: list[MaHangPPJ] = []
    dem_khoi = {"denim": 7, "woven": 8, "knit": 6, "suit": 3}
    tien_to = {"denim": "DN", "woven": "WV", "knit": "KN", "suit": "SU"}
    for idx_set, (khoi, bsize, kho, lop, tl, ngh, cx, cy) in zip(chi_so_train, phan_bo):
        stt = dem_khoi[khoi]
        dem_khoi[khoi] += 1
        ten_de = f"set_{idx_set:06d}"
        bo_sung_train.append(MaHangPPJ(
            ma=f"{tien_to[khoi]}{stt:02d}_train_{ten_de}",
            ten=f"Mẫu công nghiệp {khoi.upper()} ({ten_de} chuẩn 1:1)",
            phan_khoi=khoi,
            tang="full",
            nguon="train",
            tham_so_nguon={"ten_de": ten_de, "he_so_1_1": 1.60},
            bang_size=bsize,
            kho_vai=kho,
            dai_toi_da=10000.0,
            lop_toi_da=lop,
            ao_toi_da=6,
            ty_le_loi=tl,
            nghieng_mac_dinh=ngh,
            do_co_x=cx,
            do_co_y=cy,
            chong_lech_mau=(khoi == "suit"),
            ao_moi_doan=2,
        ))
    return bo_sung_cad + tuple(bo_sung_train)


MA_HANG_FULL: tuple[MaHangPPJ, ...] = MA_HANG_CORE + _tao_danh_muc_mo_rong_full()


def lay_danh_muc(tang: str = "core") -> tuple[MaHangPPJ, ...]:
    """Lấy danh mục mã hàng theo tầng ('core' = 12 mã, 'full' = 60 mã)."""
    if tang == "core":
        return MA_HANG_CORE
    if tang == "full":
        return MA_HANG_FULL
    raise ValueError(f"Tầng không hợp lệ: '{tang}' (chọn 'core' hoặc 'full')")
