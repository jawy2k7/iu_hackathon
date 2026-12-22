"""Sinh bộ dữ liệu huấn luyện / hiệu chỉnh "ĐƠN HÀNG ĐA SIZE" cho bài giác sơ đồ của PPJ (Train-v1).

Mỗi file `orders/ord_NNNNNN.json` mô tả MỘT đơn cắt cho MỘT nhóm vải (một loại vải + một màu), gồm:
  - nhiều size, mỗi size có số bộ cần cắt (`demand`) và danh sách mảnh theo ĐÚNG định dạng đề thi
    (`id`, `quantity`, `vertices` hoặc `radius`) nên cắt riêng một size là ra ngay một đề cuộc thi hợp lệ;
  - ràng buộc sản xuất: chế độ xoay (3 chế độ), maxL, maxN, số lớp tối đa, hao đầu bàn;
  - vải: loại, khổ W, mức wash và độ co (X/Y), rập đã bù co hay chưa;
  - mục tiêu độ phủ (82% có ràng buộc góc, 90% xoay tự do), cận dưới chiều dài vải theo diện tích.

Chạy (trong giac_so_do/):
    python -m benchmarks.train_v1.sinh_train --ra ket_qua/train_v1 --n 1000 --seed 2026
    python -m benchmarks.train_v1.sinh_train --ra ket_qua/train_v1 --n 1000 --train-dir /duong/dan/train   # thêm họ jeans thật
Trục x là chiều DÀI vải và cũng là canh sợi: thân, ống, tay... nằm dọc theo x. `pieces` là rập thành phẩm; muốn rập để cắt thì gọi
`rap_cat(don, size)` (tự bù co đúng một lần, theo mức wash riêng của từng size).
Cùng (seed, n, train-dir) cho ra đúng từng byte như nhau (kiểm bằng SHA-256 trong MANIFEST.json).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from benchmarks.train_v1.mau_rap import be_rong_nho_nhat, dien_tich_co_dau, dung_hinh, la_da_giac_don  # noqa: E402

PHIEN_BAN = "train_v1.1"
GAP_MM = 1.0
GIOI_HAN_LOAI, GIOI_HAN_MANH, GIOI_HAN_DINH = 30, 40, 256
DT_BO_TOI_THIEU = 25000.0  # mm², cỡ 0,025 m²: nhỏ hơn thì bỏ (trừ họ biên)


# ============================================================ danh mục sản phẩm
@dataclass(frozen=True)
class Manh:
    """Một loại mảnh của sản phẩm ở size gốc. `gw`, `gh`: mức tăng tương đối của rộng/cao cho mỗi bậc size."""
    id: str
    sl: int
    hinh: str
    w: float
    h: float
    gw: float = 0.03
    gh: float = 0.015
    nhom: str = "than"      # than | tui | keo | vien
    guong: bool = False
    tham_so: tuple = ()     # ((khóa, giá trị), ...)


def _lr(id_: str, hinh: str, w: float, h: float, **kw) -> list[Manh]:
    """Cặp mảnh trái/phải: hai loại riêng, hình đối gương."""
    return [Manh(id_ + "_L", 1, hinh, w, h, **kw), Manh(id_ + "_R", 1, hinh, w, h, guong=True, **kw)]


QUAN_SIZE = ("28", "30", "32", "34", "36", "38", "40")
AO_SIZE = ("XS", "S", "M", "L", "XL", "2XL", "3XL")
VAY_SIZE = ("4", "6", "8", "10", "12", "14", "16")

SAN_PHAM: dict[str, dict[str, Any]] = {
    "jeans5": {"sizes": QUAN_SIZE, "goc": 2, "vai": ("denim",), "manh": [
        *_lr("truoc", "ong_truoc", 340, 1080, gw=0.035, gh=0.012),
        *_lr("sau", "ong_sau", 360, 1080, gw=0.035, gh=0.012),
        Manh("yoke", 2, "yoke", 420, 120, gw=0.035), Manh("cap", 2, "dai", 900, 70, gw=0.035, gh=0.0),
        Manh("tui_lot", 2, "tui_d", 190, 240, nhom="tui"), Manh("tui_sau", 2, "tui_nhon", 150, 170, gw=0.01, gh=0.01),
        Manh("tui_xu", 1, "tui_nhon", 70, 80, gw=0.0, gh=0.0), Manh("nep_khoa", 1, "chu_nhat", 45, 210, gw=0.0, gh=0.01),
        Manh("passant", 5, "chu_nhat", 14, 85, gw=0.0, gh=0.0),
        Manh("keo_cap", 2, "dai", 900, 62, gw=0.035, gh=0.0, nhom="keo"), Manh("keo_khoa", 2, "chu_nhat", 40, 190, gw=0.0, gh=0.01, nhom="keo")]},
    "chinos": {"sizes": QUAN_SIZE, "goc": 2, "vai": ("woven", "suit"), "manh": [
        *_lr("truoc", "ong_truoc", 330, 1050, gw=0.035, gh=0.012), *_lr("sau", "ong_sau", 350, 1050, gw=0.035, gh=0.012),
        Manh("cap", 2, "dai", 900, 65, gw=0.035, gh=0.0), Manh("tui_lot", 2, "tui_d", 200, 250, nhom="tui"),
        Manh("vien_tui", 2, "chu_nhat", 160, 35, gw=0.01, gh=0.0), Manh("passant", 6, "chu_nhat", 14, 90, gw=0.0, gh=0.0),
        Manh("keo_cap", 2, "dai", 900, 58, gw=0.035, gh=0.0, nhom="keo")]},
    "shorts": {"sizes": QUAN_SIZE, "goc": 2, "vai": ("woven", "denim"), "manh": [
        *_lr("truoc", "ong_truoc", 360, 560, gw=0.035, gh=0.01, tham_so=(("dung", 0.42), ("lai", 0.80))),
        *_lr("sau", "ong_sau", 380, 560, gw=0.035, gh=0.01, tham_so=(("dung", 0.42), ("lai", 0.80))),
        Manh("cap", 2, "dai", 900, 60, gw=0.035, gh=0.0), Manh("tui_lot", 2, "tui_d", 190, 230, nhom="tui"),
        Manh("tui_dap", 2, "nap_tui", 150, 170, gw=0.01, gh=0.01), Manh("keo_cap", 2, "dai", 900, 55, gw=0.035, gh=0.0, nhom="keo")]},
    "somi": {"sizes": AO_SIZE, "goc": 2, "vai": ("woven", "suit"), "manh": [
        *_lr("truoc", "than_truoc_nua", 330, 760, gw=0.04, gh=0.02), Manh("sau", 1, "than_sau", 600, 740, gw=0.04, gh=0.02),
        Manh("yoke", 2, "yoke", 580, 110, gw=0.04), *_lr("tay", "tay", 330, 640, gw=0.035, gh=0.02),
        Manh("bo_tay", 2, "chu_nhat", 260, 80, gw=0.03, gh=0.0, nhom="vien"), Manh("chan_co", 1, "chan_co", 430, 60, gw=0.03, gh=0.0),
        Manh("co", 2, "co_ao", 220, 90, gw=0.03, gh=0.0), Manh("nep", 2, "dai", 700, 45, gw=0.0, gh=0.02, nhom="vien"),
        Manh("tui", 1, "nap_tui", 130, 150, gw=0.0, gh=0.0, nhom="tui"),
        Manh("keo_co", 2, "co_ao", 210, 82, gw=0.03, gh=0.0, nhom="keo"), Manh("keo_chan_co", 1, "chan_co", 420, 52, gw=0.03, gh=0.0, nhom="keo"),
        Manh("keo_bo_tay", 2, "chu_nhat", 250, 70, gw=0.03, gh=0.0, nhom="keo")]},
    "thun_polo": {"sizes": AO_SIZE, "goc": 2, "vai": ("knit",), "manh": [
        Manh("truoc", 1, "than_truoc", 560, 700, gw=0.045, gh=0.02), Manh("sau", 1, "than_sau", 560, 710, gw=0.045, gh=0.02),
        *_lr("tay", "tay", 320, 280, gw=0.04, gh=0.02), Manh("bo_co", 1, "chu_nhat", 440, 70, gw=0.03, gh=0.0, nhom="vien"),
        Manh("nep_polo", 2, "chu_nhat", 70, 150, gw=0.0, gh=0.01, nhom="vien"), Manh("bo_tay", 2, "chu_nhat", 220, 60, gw=0.03, gh=0.0, nhom="vien"),
        Manh("keo_nep", 2, "chu_nhat", 60, 140, gw=0.0, gh=0.01, nhom="keo")]},
    "hoodie": {"sizes": AO_SIZE, "goc": 2, "vai": ("knit",), "manh": [
        Manh("truoc", 1, "than_truoc", 580, 680, gw=0.045, gh=0.02), Manh("sau", 1, "than_sau", 580, 690, gw=0.045, gh=0.02),
        *_lr("tay", "tay", 340, 640, gw=0.04, gh=0.02), *_lr("mu", "mu", 300, 380, gw=0.025, gh=0.02),
        Manh("tui_kangaroo", 1, "hinh_thang", 380, 200, gw=0.04, gh=0.0, nhom="tui"), Manh("bo_tay", 2, "chu_nhat", 120, 85, gw=0.03, gh=0.0, nhom="vien"),
        Manh("bo_lai", 1, "chu_nhat", 600, 80, gw=0.045, gh=0.0, nhom="vien")]},
    "ao_khoac": {"sizes": AO_SIZE, "goc": 2, "vai": ("denim", "woven", "suit"), "manh": [
        *_lr("truoc", "than_truoc_nua", 330, 720, gw=0.04, gh=0.02), Manh("sau", 1, "than_sau", 620, 700, gw=0.04, gh=0.02),
        *_lr("hong", "vay", 150, 420, gw=0.04, gh=0.02), *_lr("tay_ngoai", "tay", 300, 650, gw=0.035, gh=0.02),
        *_lr("tay_trong", "tay", 220, 650, gw=0.035, gh=0.02, tham_so=(("x", 1),)), Manh("co", 2, "co_ao", 260, 110, gw=0.03, gh=0.0),
        Manh("bo_tay", 2, "chu_nhat", 270, 85, gw=0.03, gh=0.0, nhom="vien"), *_lr("nap_tui", "nap_tui", 150, 80, nhom="tui", gw=0.0, gh=0.0),
        *_lr("tui_nguc", "tui_nhon", 130, 140, nhom="tui", gw=0.01, gh=0.01), Manh("keo_co", 2, "co_ao", 250, 98, gw=0.03, gh=0.0, nhom="keo"),
        *_lr("keo_truoc", "than_truoc_nua", 90, 700, gw=0.0, gh=0.02, nhom="keo")]},
    "vay_dam": {"sizes": VAY_SIZE, "goc": 2, "vai": ("woven", "knit", "suit"), "manh": [
        Manh("muivay", 6, "vay", 300, 640, gw=0.03, gh=0.01), Manh("cap", 1, "dai", 780, 70, gw=0.04, gh=0.0),
        *_lr("than_tren", "than_truoc_nua", 280, 330, gw=0.04, gh=0.015), Manh("sau_tren", 1, "than_sau", 520, 330, gw=0.04, gh=0.015),
        Manh("nep_lot", 2, "nep_cong", 360, 110, gw=0.02, gh=0.0, nhom="vien"), Manh("keo_cap", 1, "dai", 770, 62, gw=0.04, gh=0.0, nhom="keo")]},
}

# nhóm vải (một đơn chỉ cắt các mảnh của MỘT nhóm): ít loại mảnh, đúng như ràng buộc màu/loại vải
NHOM_VAI = {"chinh": ("than", "tui", "vien"), "tui": ("tui",), "phoi": ("vien", "tui"), "keo": ("keo",)}
VAI = {  # loại vải: khổ có thể, số lớp tối đa, mức wash -> độ co (x, y) theo %. x = chiều DÀI vải (trục L), y = chiều KHỔ (trục W)
    "denim": {"kho": (1480, 1500, 1520, 1500), "lop": (40, 50, 80), "co": {"khong": (0, 0), "nhe": (3.0, 1.5), "vua": (5.0, 2.5), "nang": (6.5, 3.0), "rat_nang": (8.0, 4.0)}},
    "woven": {"kho": (1440, 1480, 1500, 1520), "lop": (60, 70, 80), "co": {"khong": (0, 0), "nhe": (1.0, 0.5), "vua": (2.0, 1.0)}},
    "knit": {"kho": (1650, 1750, 1800), "lop": (80, 100, 110), "co": {"vua": (3.0, 4.0), "nang": (4.0, 5.0), "nhe": (2.0, 2.5)}},
    "suit": {"kho": (1400, 1480, 1500, 1520), "lop": (20, 25, 30), "co": {"khong": (0, 0), "nhe": (0.5, 0.5)}},
}
CHE_DO_XOAY = ("per_set_one_way", "all_one_way", "free")
HO = ("jeans5", "chinos", "shorts", "somi", "thun_polo", "hoodie", "ao_khoac", "vay_dam", "jeans_that", "bien")
# số đơn theo họ khi n=1000 (tỷ lệ), jeans_that chỉ có khi cho --train-dir
TY_LE_HO = {"jeans5": 130, "chinos": 70, "shorts": 50, "somi": 120, "thun_polo": 100, "hoodie": 60, "ao_khoac": 80,
            "vay_dam": 70, "jeans_that": 130, "bien": 90}


# ============================================================ dựng mảnh từng size
def _lam_tron(x: float) -> float:
    return round(x, 3)


def ten_doi(m: Manh) -> str:
    """Tên chung của cặp mảnh trái/phải: "truoc_L" và "truoc_R" -> "truoc"."""
    return m.id[:-2] if m.id.endswith(("_L", "_R")) else m.id


def nam_ngang(m: Manh) -> bool:
    """True nếu cạnh `w` đã nằm dọc canh sợi (cạp, nẹp, cổ, bo...). Các mảnh khác có chiều cao `h` theo canh sợi nên phải xoay 90°."""
    return m.hinh in ("dai", "co_ao", "chan_co", "nep_cong") or (m.hinh == "chu_nhat" and m.w > m.h)


def rap_cat(don: dict[str, Any], size: dict[str, Any]) -> list[dict[str, Any]]:
    """Rập để cắt của một size: phóng 1/(1 - co) theo x và y, trừ khi rập đã bù co. Hình tròn co lệch thành đa giác bao ngoài."""
    co = size["shrink_pct"]
    if don["fabric"]["pattern_includes_shrink"] or not (co["x"] or co["y"]):
        return size["pieces"]
    kx, ky = 1 / (1 - co["x"] / 100), 1 / (1 - co["y"] / 100)
    ra = []
    for p in size["pieces"]:
        if "radius" in p:
            rn = p["radius"] / math.cos(math.pi / 48)
            v = [(rn * math.cos(math.pi * i / 24), rn * math.sin(math.pi * i / 24)) for i in range(48)]
        else:
            v = p["vertices"]
        ra.append({"id": p["id"], "quantity": p["quantity"], "vertices": [[round(x * kx, 6), round(y * ky, 6)] for x, y in v]})
    return ra


def dung_manh(m: Manh, k: int, he_so: float, r: random.Random, jit: dict[str, float]) -> dict[str, Any] | None:
    """Mảnh `m` ở bậc size `k` (so với size gốc). `jit`: sai khác ngẫu nhiên cố định cho cả đơn (mỗi loại mảnh một số)."""
    w = m.w * he_so * jit["w"] * max(0.3, 1 + m.gw * k)
    h = m.h * he_so * jit["h"] * max(0.3, 1 + m.gh * k)
    v = dung_hinh(m.hinh, max(w, 6.0), max(h, 6.0), random.Random(jit["seed"]), guong=m.guong, xoay_90=not nam_ngang(m), **dict(m.tham_so))
    return {"id": m.id, "quantity": m.sl, "vertices": [[a, b] for a, b in v]}


def _vua_kho(manh: list[dict], kho: int) -> bool:
    """Mọi mảnh quay được sao cho bề rộng không vượt khổ vải."""
    return all("radius" in p or be_rong_nho_nhat(p["vertices"]) <= kho - 2 for p in manh)


def dien_tich_manh(p: dict[str, Any]) -> float:
    return math.pi * p["radius"] ** 2 if "radius" in p else abs(dien_tich_co_dau([tuple(q) for q in p["vertices"]]))


def dien_tich_bo(manh: list[dict]) -> float:
    return sum(p["quantity"] * dien_tich_manh(p) for p in manh)


# ============================================================ nhu cầu theo size
def chia_nhu_cau(r: random.Random, so_size: int, kieu: str) -> list[int]:
    tong = int(min(3000, max(1, math.exp(r.uniform(math.log(30), math.log(2500))))))
    if kieu == "nho":
        tong = r.randint(max(so_size, 2), 40)
    if kieu == "bulk":
        w = [0.03] * so_size
        w[r.randrange(so_size)] = 1.0
    elif kieu == "le":  # đơn lẻ: tỷ lệ không đều, có size rất ít
        w = [r.choice((0.02, 0.1, 0.5, 1.0, 1.5)) for _ in range(so_size)]
    else:  # chuông quanh size giữa
        c = r.uniform(0.3, 0.7) * (so_size - 1)
        sg = r.uniform(0.8, 1.6)
        w = [math.exp(-((i - c) / sg) ** 2) * r.uniform(0.8, 1.2) for i in range(so_size)]
    s = sum(w)
    d = [max(1, round(tong * x / s)) for x in w]
    return d


# ============================================================ ràng buộc / mục tiêu của đơn
def rang_buoc(r: random.Random, kho: int, vai: str, a_bo_max: float, min_len_bo: float, vua_0_do: bool = True, du: float = 1.25) -> dict[str, Any]:
    mode = r.choices(CHE_DO_XOAY, weights=(1, 1, 1))[0]
    if not vua_0_do:
        mode = "free"  # có mảnh chỉ lọt khổ vải khi xoay nghiêng
    lop = r.choice(VAI[vai]["lop"])
    # chiều dài một bộ tối thiểu theo diện tích (hiệu suất 0.7), mọi maxL phải chứa được ít nhất 1 bộ
    can_1_bo = max(a_bo_max / (kho * 0.70), min_len_bo)
    max_l = r.choice((3000, 4500, 6000, 8000, 10300, 12000, 15000))
    max_l = max(max_l, int(math.ceil(can_1_bo * du / 100.0) * 100))
    max_n = r.choice((None, None, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20))
    return {
        "rotation_mode": mode,
        "allowed_angles_deg": [0, 180] if mode != "free" else None,
        "max_length_mm": max_l,
        "max_sets_per_marker": max_n,
        "max_layers": lop,
        "end_loss_mm": r.choice((20, 30, 40, 40, 50, 60)),
        "layer_step": r.choice((1, 1, 1, 2, 5)),
        "time_limit_s": r.choice((60, 120, 300, 300)),
    }


def muc_tieu(mode: str) -> float:
    """82% khi có ràng buộc góc xoay; 90% khi xoay tự do (mục tiêu đội tự đặt)."""
    return 0.90 if mode == "free" else 0.82


# ============================================================ đơn từ catalog
def don_tu_san_pham(idx: int, ho: str, seed: str, r: random.Random) -> dict[str, Any]:
    sp = SAN_PHAM[ho]
    vai = r.choice(sp["vai"])
    v_info = VAI[vai]
    kho = r.choice(v_info["kho"])
    nhom_vai = r.choices(("chinh", "tui", "phoi", "keo"), weights=(55, 10, 15, 20))[0]
    ds = [m for m in sp["manh"] if m.nhom in NHOM_VAI[nhom_vai]]
    if not ds:
        nhom_vai = "chinh"
        ds = [m for m in sp["manh"] if m.nhom in NHOM_VAI["chinh"]]
    if nhom_vai == "chinh" and r.random() < 0.3 and len(ds) > 5:  # bỏ bớt vài chi tiết nhỏ (một nhà máy chỉ cắt một phần ở vải này)
        nho = [m for m in ds if m.w * m.h < 30000]
        ds = [m for m in ds if m not in r.sample(nho, min(len(nho), r.randint(1, 2)))]
    lop_kich = r.choices((1.0, 0.62, 0.38), weights=(70, 20, 10))[0]  # người lớn / trẻ em / mini
    sizes_all = sp["sizes"]
    n_size = min(len(sizes_all), r.choices((3, 4, 5, 6, 7), weights=(10, 25, 30, 20, 15))[0])
    i0 = r.randint(0, len(sizes_all) - n_size)
    sizes = sizes_all[i0:i0 + n_size]
    goc = sp["goc"] if sp["goc"] < len(sizes_all) else len(sizes_all) // 2
    # mảnh trái và phải dùng chung một bộ số để thật sự đối gương nhau
    jit = {k: {"w": r.uniform(0.9, 1.1), "h": r.uniform(0.9, 1.1), "seed": r.randrange(1 << 30)}
           for k in dict.fromkeys(ten_doi(m) for m in ds)}
    # co: rập hiện có của PPJ là rập thành phẩm hay đã bù co (chưa rõ), đánh dấu ngẫu nhiên
    wash = r.choice(list(v_info["co"]))
    cx, cy = v_info["co"][wash]
    kieu = r.choices(("chuong", "le", "bulk", "nho"), weights=(60, 20, 12, 8))[0]
    dem = chia_nhu_cau(r, n_size, kieu)
    ds_size: list[dict] = []
    for s, d in zip(sizes, dem):
        k = sizes_all.index(s) - goc
        manh = [dung_manh(m, k, lop_kich, r, jit[ten_doi(m)]) for m in ds]
        ds_size.append({"name": s, "demand": d, "pieces": manh})
    return {"family": ho, "fabric_type": vai, "kho": kho, "fabric_group": nhom_vai, "scale_class": lop_kich,
            "wash": wash, "co": (cx, cy), "sizes": ds_size}


def don_tu_train_that(f: Path, r: random.Random) -> dict[str, Any]:
    """Họ `jeans_that`: lấy rập quần thật của đề train, phóng thành nhiều size (không đồng dạng: rộng nhanh hơn dài)."""
    base = json.loads(f.read_text(encoding="utf-8"))["pieces"]
    n_size = r.choices((4, 5, 6, 7), weights=(25, 35, 25, 15))[0]
    c = n_size // 2
    ax, ay = r.uniform(0.02, 0.045), r.uniform(0.008, 0.02)
    dem = chia_nhu_cau(r, n_size, r.choices(("chuong", "le", "bulk", "nho"), weights=(60, 20, 12, 8))[0])
    vai = r.choice(("denim", "woven", "denim"))
    wash = r.choice(list(VAI[vai]["co"]))
    names = [str(28 + 2 * (i + max(0, 3 - c))) for i in range(n_size)]
    ds: list[dict] = []
    for i in range(n_size):
        k = i - c
        sx, sy = 1 + ay * k, 1 + ax * k  # rập đề train nằm dọc theo x: y là bề rộng, tăng nhanh hơn
        manh = []
        for p in base:
            v = [[round(x * sx, 3), round(y * sy, 3)] for x, y in p["vertices"]]
            manh.append({"id": p["id"], "quantity": p["quantity"], "vertices": v})
        ds.append({"name": names[i], "demand": dem[i], "pieces": manh})
    return {"family": "jeans_that", "fabric_type": vai, "kho": r.choice(VAI[vai]["kho"]), "fabric_group": "chinh",
            "scale_class": 1.0, "wash": wash, "co": VAI[vai]["co"][wash], "sizes": ds, "nguon_train": f.name}


# ============================================================ họ "biên" (kiểm tra độ bền của solver)
KIEU_BIEN = ("tron", "nhieu_loai", "da_giac_256", "manh_khong", "mot_manh", "lom", "bo_to", "khong_vua", "nho_le", "tron_hon_hop")


def don_bien(idx: int, r: random.Random) -> dict[str, Any]:
    kieu = KIEU_BIEN[idx % len(KIEU_BIEN)]
    kho = r.choice((1480, 1500, 1520, 1750))
    n_size = r.choice((1, 2, 3, 4))
    vai = r.choice(list(VAI))
    wash = r.choice(list(VAI[vai]["co"]))

    def mot_size(ti_le: float) -> list[dict]:
        sg = random.Random(r.randrange(1 << 30))
        if kieu == "tron":
            ps = [{"id": f"nut{j}", "quantity": r.randint(2, 8), "radius": max(1, round(r.randint(6, 40) * ti_le))} for j in range(r.randint(1, 3))]
            ps += [{"id": "than", "quantity": 2, "vertices": [list(p) for p in dung_hinh("than_truoc", 400 * ti_le, 600 * ti_le, sg)]}]
            return ps
        if kieu == "tron_hon_hop":
            ps = [{"id": f"tr{j}", "quantity": r.randint(1, 3), "radius": r.randint(20, 220)} for j in range(r.randint(2, 4))]
            for j, ten in enumerate(r.sample(["tui_d", "ngau_nhien", "chu_l", "chu_t", "sao", "vay"], 3)):
                ps.append({"id": f"{ten}{j}", "quantity": r.randint(1, 3),
                           "vertices": [list(p) for p in dung_hinh(ten, r.uniform(120, 500) * ti_le, r.uniform(150, 700) * ti_le, sg)]})
            return ps
        if kieu == "nhieu_loai":
            ten = ["chu_nhat", "hinh_thang", "tui_d", "tui_nhon", "ngau_nhien", "chu_l", "chu_t", "sao", "nep_cong", "nap_tui", "vay", "co_ao"]
            return [{"id": f"m{j:02d}", "quantity": 1 if j > 14 else r.randint(1, 2),
                     "vertices": [list(p) for p in dung_hinh(sg.choice(ten), sg.uniform(40, 420) * ti_le, sg.uniform(40, 520) * ti_le, sg)]}
                    for j in range(r.randint(22, 30))]
        if kieu == "da_giac_256":
            return [{"id": f"p{j}", "quantity": r.randint(1, 3),
                     "vertices": [list(p) for p in dung_hinh("ngau_nhien", sg.uniform(200, 600) * ti_le, sg.uniform(200, 800) * ti_le, sg, n=256)]}
                    for j in range(r.randint(2, 6))]
        if kieu == "mot_manh":
            return [{"id": "tam", "quantity": r.randint(1, 4),
                     "vertices": [list(p) for p in dung_hinh("hinh_thang", r.uniform(200, 900) * ti_le, r.uniform(300, 1200) * ti_le, sg)]}]
        if kieu == "lom":
            return [{"id": f"l{j}", "quantity": r.randint(1, 4),
                     "vertices": [list(p) for p in dung_hinh(sg.choice(("chu_l", "chu_t", "sao", "ngau_nhien", "nep_cong")), sg.uniform(150, 520) * ti_le,
                                                             sg.uniform(150, 700) * ti_le, sg)]} for j in range(r.randint(3, 8))]
        if kieu == "bo_to":  # mảnh rất to: chỉ vừa 1-2 bộ trên một sơ đồ
            return [{"id": f"to{j}", "quantity": 1, "vertices": [list(p) for p in dung_hinh("ngau_nhien", r.uniform(0.35, 0.8) * kho * ti_le,
                                                                                         r.uniform(0.6, 1.0) * kho * ti_le, sg)]} for j in range(r.randint(1, 3))]
        if kieu == "khong_vua":  # có mảnh rộng hơn khổ vải theo mọi hướng: không bộ nào cắt được (n = 0)
            return [{"id": "qua_to", "quantity": 1, "vertices": [list(p) for p in dung_hinh("chu_nhat", kho * 1.3 * ti_le, kho * 1.4 * ti_le, sg)]},
                    {"id": "nho", "quantity": 2, "vertices": [list(p) for p in dung_hinh("tui_d", 120, 150, sg)]}]
        if kieu == "manh_khong":  # mảnh siêu nhỏ cạnh mảnh lớn
            return [{"id": "to", "quantity": 1, "vertices": [list(p) for p in dung_hinh("than_sau", 600 * ti_le, 700 * ti_le, sg)]},
                    {"id": "bi", "quantity": 20, "vertices": [list(p) for p in dung_hinh("chu_nhat", 8, 12, sg)]}]
        return [{"id": f"n{j}", "quantity": r.randint(1, 5), "vertices": [list(p) for p in dung_hinh(sg.choice(("tui_d", "tui_nhon", "chu_nhat", "ellip")),
                                                                                                      sg.uniform(15, 120), sg.uniform(15, 120), sg)]}
                for j in range(r.randint(3, 8))]  # nho_le

    sizes = []
    names = ("S", "M", "L", "XL")[:n_size]
    tong_sl = None
    for i, nm in enumerate(names):
        ps = mot_size(1.0 + 0.06 * (i - n_size // 2))
        # giữ trần 30 loại / 40 mảnh theo cam kết đề
        while len(ps) > GIOI_HAN_LOAI or sum(p["quantity"] for p in ps) > GIOI_HAN_MANH:
            ps = ps[:-1] if len(ps) > 1 else ps
            if len(ps) == 1:
                ps[0]["quantity"] = 1
                break
        sizes.append({"name": nm, "demand": 1 if kieu in ("bo_to", "khong_vua") else r.choice((1, 1, 2, 5, 20, 100)), "pieces": ps})
    co = VAI[vai]["co"][wash]
    return {"family": "bien", "fabric_type": vai, "kho": kho, "fabric_group": "chinh", "scale_class": 1.0, "wash": wash, "co": co,
            "sizes": sizes, "kieu_bien": kieu, "du_kien_khong_giai_duoc": kieu == "khong_vua"}


# ============================================================ đơn bổ sung: khổ hẹp, trộn hai mức wash
def don_kho_hep(idx: int, r: random.Random) -> dict[str, Any]:
    """Khổ 1.300-1.400 mm, chỉ cắt nhóm vải chính (mảnh to) để khổ hẹp thật sự gây khó."""
    ho = ("jeans5", "chinos", "somi", "ao_khoac")[idx % 4]
    while True:
        tho = don_tu_san_pham(idx, ho, "", r)
        if tho["fabric_group"] == "chinh" and tho["scale_class"] == 1.0:
            break
    tho["kho"] = (1300, 1320, 1350, 1380, 1400)[(idx // 4) % 5]
    return {**tho, "bo_sung": "kho_hep"}


def don_tron_wash(idx: int, r: random.Random) -> dict[str, Any]:
    """Một loại denim, hai mức wash cắt chung: "32|nhe" và "32|nang" là hai size có độ co khác nhau."""
    ho = ("jeans5", "ao_khoac", "shorts")[idx % 3]
    while True:
        tho = don_tu_san_pham(idx, ho, "", r)
        if tho["fabric_type"] == "denim" and tho["fabric_group"] == "chinh":
            break
    muc = r.sample([w for w in VAI["denim"]["co"]], 2)
    giua = len(tho["sizes"]) // 2
    goc = tho["sizes"][max(0, giua - 1):giua + 2]  # 3 size giữa x 2 mức wash = 6 size
    tho["sizes"] = [{"name": f"{s['name']}|{w}", "demand": max(1, round(s["demand"] * t)), "pieces": s["pieces"], "wash": w,
                     "co": VAI["denim"]["co"][w]} for w, t in zip(muc, (0.6, 0.4)) for s in goc]
    return {**tho, "wash": "tron_2_muc", "co": None, "bo_sung": "tron_wash"}


# ============================================================ gói thành file đơn
def _hop(p: dict[str, Any]) -> tuple[float, float]:
    """(dài theo x, rộng theo y) của mảnh ở 0°."""
    if "radius" in p:
        return 2.0 * p["radius"], 2.0 * p["radius"]
    xs, ys = zip(*p["vertices"])
    return max(xs) - min(xs), max(ys) - min(ys)


def hoan_thien(idx: int, seed: str, tho: dict[str, Any], r: random.Random) -> dict[str, Any]:
    """Thêm ràng buộc, mục tiêu và số liệu vào đơn thô; mọi ràng buộc kích thước tính trên rập ĐÃ bù co."""
    kho = tho["kho"]
    cac_co = [s.get("co") or tho["co"] for s in tho["sizes"]]
    bu_co = tho["co"] is not None and any(tho["co"]) and r.random() < 0.5
    co = tho["co"] or (None, None)
    don: dict[str, Any] = {
        "schema": "order_v1", "generator": PHIEN_BAN, "id": f"ord_{idx:06d}", "seed": seed,
        "family": tho["family"], "scale_class": tho["scale_class"],
        "fabric": {"type": tho["fabric_type"], "group": tho["fabric_group"], "width_W_mm": kho, "gap_mm": GAP_MM,
                   "wash": tho["wash"], "shrink_pct": {"x": co[0], "y": co[1]},
                   "pattern_includes_shrink": bu_co, "shade_grouping": r.random() < 0.25},
        "meta": {k: v for k, v in tho.items() if k in ("nguon_train", "kieu_bien", "du_kien_khong_giai_duoc", "bo_sung")},
        "sizes": [{"name": s["name"], "demand": s["demand"], "wash": s.get("wash") or tho["wash"], "shrink_pct": {"x": c[0], "y": c[1]},
                   "area_per_set_mm2": round(dien_tich_bo(s["pieces"]), 1), "n_types": len(s["pieces"]),
                   "n_pieces": sum(p["quantity"] for p in s["pieces"]), "pieces": s["pieces"]} for s, c in zip(tho["sizes"], cac_co)],
    }
    cat = [rap_cat(don, s) for s in don["sizes"]]
    if not tho.get("du_kien_khong_giai_duoc") and not all(_vua_kho(m, kho) for m in cat):
        raise ValueError("có mảnh không lọt khổ vải sau khi bù co")
    dt = [dien_tich_bo(m) for m in cat]
    hop = [_hop(p) for m in cat for p in m]
    vua_0 = max(h for _, h in hop) <= kho - 2 or bool(tho.get("du_kien_khong_giai_duoc"))
    rb = rang_buoc(r, kho, tho["fabric_type"], max(dt), max(d for d, _ in hop) + 60, vua_0, 2.0 if tho["family"] == "bien" else 1.25)
    buoc = rb["layer_step"]
    for s in don["sizes"]:  # số lớp là bội của `buoc` và không cắt dư thì số bộ cũng phải là bội của `buoc`
        s["demand"] = -(-s["demand"] // buoc) * buoc
    lb_mm = sum(s["demand"] * a for s, a in zip(don["sizes"], dt)) / kho
    muc = muc_tieu(rb["rotation_mode"])
    don["constraints"] = rb
    don["targets"] = {"efficiency_target": muc, "total_sets": sum(s["demand"] for s in don["sizes"]),
                      "area_lower_bound_length_mm": round(lb_mm, 1), "fabric_length_at_target_mm": round(lb_mm / muc, 1)}
    return don


def chia_tap(thu_tu: int) -> str:
    """Chia 60/20/20, xoay vòng trong từng nhóm (họ sản phẩm, hoặc kiểu biên)."""
    return ("train", "train", "val", "train", "holdout")[thu_tu % 5]


def kho_rap_that(train_dir: Path | None) -> dict[str, list[Path]]:
    """Rập đề train theo tập, đúng cách chia của đội trong mr2_split.json: đề `giu_rieng` chỉ vào holdout. Rỗng nếu không có dữ liệu."""
    if not train_dir or not train_dir.is_dir():
        return {}
    chia = json.loads((GOC.parent / "solver_cpp" / "tools" / "mr2_split.json").read_text(encoding="utf-8"))
    return {tap: [train_dir / f"set_{i:06d}.json" for i in chia[k]]
            for tap, k in (("train", "huan_luyen"), ("val", "phat_trien"), ("holdout", "giu_rieng"))}


def _dung_don(idx: int, ho: str, seed: str, tap: str, thu_tu: int, that: dict[str, list[Path]]) -> dict[str, Any]:
    """Một đơn hoàn chỉnh; thử lại với cùng dòng số ngẫu nhiên nếu bộ quá nhỏ, không lọt khổ, hoặc hình hỏng."""
    r = random.Random(seed)
    for _ in range(40):
        try:
            if ho == "jeans_that":
                tho = don_tu_train_that(that[tap].pop(r.randrange(len(that[tap]))), r)  # mỗi rập thật chỉ dùng một lần
            elif ho == "bien":
                tho = don_bien(thu_tu, r)
            elif ho == "kho_hep":
                tho = don_kho_hep(thu_tu, r)
            elif ho == "tron_wash":
                tho = don_tron_wash(thu_tu, r)
            else:
                tho = don_tu_san_pham(idx, ho, seed, r)
            if ho != "bien" and min(dien_tich_bo(s["pieces"]) for s in tho["sizes"]) < DT_BO_TOI_THIEU:
                continue  # bộ quá nhỏ (vài chục cm²) thì không còn là bài giác sơ đồ thực tế
            return hoan_thien(idx, seed, tho, r)
        except ValueError:
            continue
    raise RuntimeError(f"không dựng được đơn {idx} ({ho})")


def sinh(n: int, seed: int, train_dir: Path | None, them: int = 0) -> list[dict[str, Any]]:
    """`n` đơn chính và `them` đơn bổ sung (nửa khổ hẹp, nửa trộn hai mức wash)."""
    that = kho_rap_that(train_dir)
    ty = dict(TY_LE_HO)
    if not that:
        ty["jeans5"] += ty.pop("jeans_that")
    tong = sum(ty.values())
    sl = {h: int(round(n * v / tong)) for h, v in ty.items()}
    sl[max(sl, key=sl.get)] += n - sum(sl.values())
    lich: list[str] = []
    for h, c in sl.items():
        lich += [h] * c
    random.Random(f"{seed}-lich").shuffle(lich)
    lich += ["kho_hep"] * (them // 2) + ["tron_wash"] * (them - them // 2)
    dem_ho: dict[str, int] = {}
    out = []
    for idx, ho in enumerate(lich):
        k = dem_ho.get(ho, 0)
        dem_ho[ho] = k + 1
        # họ biên có 10 kiểu xoay vòng theo k: chia tập theo từng kiểu để kiểu nào cũng có mặt ở cả ba tập
        tap = chia_tap(k // len(KIEU_BIEN) if ho == "bien" else k)
        don = _dung_don(idx, ho, f"{seed}-{idx}", tap, k, that)
        don["split"] = tap
        out.append(don)
    return out


def ghi(dons: list[dict], ra: Path, seed: int, n: int, train_dir: Path | None) -> None:
    (ra / "orders").mkdir(parents=True, exist_ok=True)
    man = []
    for d in dons:
        txt = json.dumps(d, separators=(",", ":"), ensure_ascii=False)
        (ra / "orders" / f"{d['id']}.json").write_text(txt, encoding="utf-8")
        man.append({"id": d["id"], "family": d["family"], "split": d["split"], "sha256": hashlib.sha256(txt.encode()).hexdigest(),
                    "bytes": len(txt.encode())})
    (ra / "MANIFEST.json").write_text(json.dumps({"generator": PHIEN_BAN, "seed": seed, "n": n, "with_real_jeans": bool(train_dir),
                                                  "files": man}, ensure_ascii=False, indent=1), encoding="utf-8")
    with (ra / "splits.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "family", "split"])
        w.writerows([(m["id"], m["family"], m["split"]) for m in man])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ra", type=Path, default=GOC / "ket_qua" / "train_v1")
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--them", type=int, default=40, help="số đơn bổ sung: nửa khổ hẹp, nửa trộn hai mức wash")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--train-dir", type=Path, default=None, help="thư mục set_*.json của đề train (không commit); bỏ trống = chỉ rập sinh công thức")
    a = ap.parse_args()
    dons = sinh(a.n, a.seed, a.train_dir, a.them)
    ghi(dons, a.ra, a.seed, a.n, a.train_dir)
    dem: dict[str, int] = {}
    for d in dons:
        dem[d["family"]] = dem.get(d["family"], 0) + 1
    print(f"Đã ghi {len(dons)} đơn vào {a.ra}/orders  ({', '.join(f'{k}:{v}' for k, v in sorted(dem.items()))})")


if __name__ == "__main__":
    main()
