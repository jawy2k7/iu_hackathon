"""Dựng train/, test/ và kho/ sát với 11 file chung kết của BTC.

Hai cách tạo, đều đi từ rập BTC:
  don   giữ nguyên rập, đơn hàng mới.
  bien  đổi dài, rộng, bước nhảy cỡ của rập; có khi thay phụ kiện bằng của mã khác cùng loại.

Đơn hàng theo quy luật đo được trên 10 file BTC đủ bốn cỡ: tổng diện tích rập khoảng 900 m2, số lượng chia hết cho 5.
Chỉ dùng thư viện chuẩn. Chạy lại ra đúng từng byte: python cong_cu/tao_du_lieu.py
"""
from __future__ import annotations

import copy
import csv
import json
import random
import shutil
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
CAC_CO = ("S", "M", "L", "XL")
MA_TEST = {"54304", "PPJ-QJM-002-100CT", "V3207-BLUE"}  # rập của ba mã này không bao giờ vào train
MA_QUAN = {"228", "232161", "282626", "44720", "9968", "PPJ-QJM-002-100CT", "V3207-BLUE"}
SO_FILE = {"train": {"don": 1, "bien": 1}, "test": {"don": 2, "bien": 2}}  # số file cho mỗi mã gốc
DIEN_TICH_DON = 900e6  # mm2
KHO_VAI = {1500: 88, 1390: 8, 1450: 4}  # khổ vải (mm): xác suất (%)
SO_LAN_THU = 400
COT_DANH_SACH = ("file", "tap", "cach_tao", "ma_goc", "W_mm", *CAC_CO, "tong_sp", "so_muc_rap", "so_mieng_moi_bo",
                 "dien_tich_rap_m2", "vai_toi_thieu_m")


# ---------- hình học ----------
def dien_tich(v: list) -> float:
    """Diện tích có dấu, dương khi các đỉnh ngược chiều kim đồng hồ."""
    return sum(v[i - 1][0] * v[i][1] - v[i][0] * v[i - 1][1] for i in range(len(v))) / 2


def kich_thuoc(v: list) -> tuple[float, float]:
    """Dài (theo x) và rộng (theo y) của khung chữ nhật bao quanh."""
    xs, ys = zip(*v)
    return max(xs) - min(xs), max(ys) - min(ys)


def dua_ve_goc(v: list) -> list:
    """Dời hình về sát gốc tọa độ, làm tròn 3 chữ số như file BTC."""
    x0, y0 = min(x for x, _ in v), min(y for _, y in v)
    return [[round(x - x0, 3), round(y - y0, 3)] for x, y in v]


def tich_cheo(o, a, b) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def tren_doan(a, b, p) -> bool:
    """Điểm p nằm trên đoạn ab."""
    return tich_cheo(a, b, p) == 0 and min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def cham_nhau(a, b, c, d) -> bool:
    """Đoạn ab và đoạn cd cắt hoặc chạm nhau."""
    if tich_cheo(a, b, c) * tich_cheo(a, b, d) < 0 and tich_cheo(c, d, a) * tich_cheo(c, d, b) < 0:
        return True
    return tren_doan(a, b, c) or tren_doan(a, b, d) or tren_doan(c, d, a) or tren_doan(c, d, b)


def la_da_giac_don(v: list) -> bool:
    """Không có đỉnh trùng liên tiếp, không tự cắt."""
    n = len(v)
    if n < 3 or any(v[i] == v[i - 1] for i in range(n)):
        return False
    canh = [(v[i], v[(i + 1) % n]) for i in range(n)]
    # Bỏ qua các cạnh kề nhau, vì chúng luôn chung một đỉnh.
    return not any(cham_nhau(*canh[i], *canh[j]) for i in range(n) for j in range(i + 2, n) if (i, j) != (0, n - 1))


def dien_tich_bao_loi(v: list) -> float:
    diem, bao = sorted(map(tuple, v)), []
    for luot in (diem, diem[::-1]):
        dau = len(bao)
        for p in luot:
            while len(bao) - dau >= 2 and tich_cheo(bao[-2], bao[-1], p) <= 0:
                bao.pop()
            bao.append(p)
        bao.pop()
    return dien_tich(bao)


# ---------- giữ file mới trong khoảng của BTC ----------
def dien_tich_bo(de: dict) -> dict[str, float]:
    """Diện tích một bộ của từng cỡ có trong đơn (mm2)."""
    return {co: sum(dien_tich(p["vertices"]) * p["quantity"] for p in de["pieces"] if p["size"] == co) for co in de["order"]}


def dac_trung(de: dict) -> dict[str, float]:
    """15 đặc trưng của một đề đủ bốn cỡ; hình dạng rập đo trên cỡ M."""
    bo, don = dien_tich_bo(de), de["order"]
    rap = [(p["quantity"], dien_tich(p["vertices"]), kich_thuoc(p["vertices"]), p["vertices"]) for p in de["pieces"] if p["size"] == "M"]
    mot_bo, so_mieng = bo["M"], sum(sl for sl, *_ in rap)
    return {
        "dien_tich_bo": mot_bo,
        "so_muc_rap": len(rap),
        "so_mieng": so_mieng,
        "so_dinh_tb": sum(len(v) for *_, v in rap) / len(rap),
        "mieng_lon_nhat": max(s for _, s, *_ in rap) / mot_bo,
        "ty_le_mieng_nho": sum(sl for sl, s, *_ in rap if s < 0.02 * mot_bo) / so_mieng,
        "do_lom": 1 - sum(s**2 / dien_tich_bao_loi(v) * sl for sl, s, _, v in rap) / mot_bo,
        "lap_day_khung": mot_bo / sum(w * h * sl for sl, _, (w, h), _ in rap),
        "canh_dai_nhat": max(max(kt) for _, _, kt, _ in rap) / de["W"],
        "nhay_co": bo["XL"] / bo["S"] - 1,
        "dien_tich_don": sum(bo[co] * don[co] for co in bo),
        **{f"ty_le_{co}": don[co] / sum(don.values()) for co in CAC_CO},
    }


def khoang_cua_btc(btc: dict[str, dict], noi: float = 0.10) -> dict[str, tuple[float, float]]:
    """Khoảng [nhỏ nhất, lớn nhất] của từng đặc trưng, nới mỗi đầu 10% bề rộng."""
    bang = [dac_trung(de) for de in btc.values()]
    khoang = {}
    for ten in bang[0]:
        nho, lon = min(x[ten] for x in bang), max(x[ten] for x in bang)
        khoang[ten] = (nho - noi * (lon - nho), lon + noi * (lon - nho))
    return khoang


def dat_yeu_cau(de: dict, khoang: dict[str, tuple[float, float]]) -> bool:
    """Hình không lỗi, chi tiết lọt khổ vải, mọi đặc trưng nằm trong khoảng của BTC."""
    for p in de["pieces"]:
        v = p["vertices"]
        if dien_tich(v) <= 0 or kich_thuoc(v)[1] > de["W"] or not la_da_giac_don(v):
            return False
    return all(khoang[ten][0] <= x <= khoang[ten][1] for ten, x in dac_trung(de).items())


# ---------- tạo đơn hàng và rập ----------
def tao_don(rap: list, btc: dict[str, dict], rng: random.Random) -> dict:
    """Lấy tỷ lệ cỡ của một mã BTC, lệch thêm tối đa 4%, nhân lên cho đủ 900 m2, làm tròn về bội của 5."""
    mau = btc[rng.choice(sorted(btc))]["order"]
    ty_le = {co: mau[co] * rng.uniform(0.96, 1.04) for co in CAC_CO}
    bo = dien_tich_bo({"order": ty_le, "pieces": rap})
    he_so = DIEN_TICH_DON / sum(bo[co] * ty_le[co] for co in CAC_CO)
    kho_vai = rng.choices(list(KHO_VAI), list(KHO_VAI.values()))[0]
    return {"W": kho_vai, "order": {co: max(5, 5 * round(he_so * ty_le[co] / 5)) for co in CAC_CO}, "pieces": rap}


def ten_phu_kien(de: dict) -> set[str]:
    """Tên các chi tiết nhỏ hơn 5% diện tích một bộ, đo ở cỡ M."""
    nguong = 0.05 * dien_tich_bo(de)["M"]
    return {p["id"] for p in de["pieces"] if p["size"] == "M" and dien_tich(p["vertices"]) < nguong}


def thay_phu_kien(de: dict, ma_khac: dict) -> dict:
    """Giữ thân của `de`, lấy toàn bộ phụ kiện của `ma_khac`; tên bị trùng thì thêm đuôi -B."""
    bo_di, lay_ve = ten_phu_kien(de), ten_phu_kien(ma_khac)
    than = [p for p in de["pieces"] if p["id"] not in bo_di]
    ten_than = {p["id"] for p in than}
    phu_kien = [{**p, "id": f"{p['id']}-B" if p["id"] in ten_than else p["id"]} for p in ma_khac["pieces"] if p["id"] in lay_ve]
    return {**de, "pieces": than + phu_kien}


def noi_suy(hinh_theo_co: list, t: float) -> list:
    """Hình ở bậc cỡ t (0 = S, 3 = XL), nội suy hoặc kéo dài từ hai cỡ gần nhất."""
    k = min(2, max(0, int(t)))
    phan = t - k
    return [[p[0] + (q[0] - p[0]) * phan, p[1] + (q[1] - p[1]) * phan] for p, q in zip(hinh_theo_co[k], hinh_theo_co[k + 1])]


def bien_dang(de: dict, rng: random.Random) -> dict:
    """Đổi dài, rộng của thân tối đa 8% và của phụ kiện tối đa 3%; dời và giãn bước nhảy cỡ."""
    co_than = rng.uniform(0.92, 1.08), rng.uniform(0.92, 1.08)
    co_phu_kien = rng.uniform(0.97, 1.03), rng.uniform(0.97, 1.03)
    doi_co, gian_co = rng.uniform(-0.5, 0.5), rng.uniform(0.85, 1.15)
    phu_kien = ten_phu_kien(de)
    hinh = {(p["id"], p["size"]): p["vertices"] for p in de["pieces"]}

    def hinh_moi(ten: str, co: str) -> list:
        theo_co = [hinh[ten, c] for c in CAC_CO]
        v = noi_suy(theo_co, 1.5 + (CAC_CO.index(co) - 1.5) * gian_co + doi_co)
        dai, rong = kich_thuoc(v)
        sx, sy = co_phu_kien if ten in phu_kien else co_than
        dai_theo_co = max(kich_thuoc(theo_co[3])) > 1.05 * max(kich_thuoc(theo_co[0]))
        if ten in phu_kien and dai_theo_co and max(dai, rong) > 6 * min(dai, rong):  # cạp, lưng: dài theo bề ngang thân
            sx, sy = (co_than[1], 1) if dai > rong else (1, co_than[1])
        return dua_ve_goc([[x * sx, y * sy] for x, y in v])

    return {**de, "pieces": [{**p, "vertices": hinh_moi(p["id"], p["size"])} for p in de["pieces"]]}


def tao_mot_file(ma: str, cach: str, so: int, btc: dict[str, dict], khoang: dict, da_co: set[str]) -> tuple[str, dict]:
    """Thử đến khi được một đề đạt yêu cầu và chưa có. Trả về nguồn gốc và đề."""
    rng = random.Random(f"{ma}|{cach}|{so}|2026")
    cung_loai = [x for x in btc if x != ma and (x in MA_TEST) == (ma in MA_TEST) and (x in MA_QUAN) == (ma in MA_QUAN)]
    for _ in range(SO_LAN_THU):
        de, nguon = btc[ma], ma
        if cach == "bien":
            if cung_loai and rng.random() < 0.5:
                khac = rng.choice(cung_loai)
                de, nguon = thay_phu_kien(de, btc[khac]), f"{ma} + phụ kiện {khac}"
            de = bien_dang(de, rng)
        de = tao_don(de["pieces"], btc, rng)
        dau_van_tay = json.dumps(de)
        if dau_van_tay not in da_co and dat_yeu_cau(de, khoang):
            da_co.add(dau_van_tay)
            return nguon, de
    raise SystemExit(f"không tạo được file {cach}_{ma}_{so} sau {SO_LAN_THU} lần thử")


def ca_la(btc: dict[str, dict]) -> dict[str, dict]:
    """Ca lạ, cố ý khác BTC, chỉ để kiểm phần mềm vẫn ra kết quả hợp lệ."""

    def sua(ma: str, **thay_doi) -> dict:
        return {**copy.deepcopy(btc[ma]), **thay_doi}

    def chu_nhat(co: str, dai: int, rong: int) -> dict:
        return {"id": "R1", "size": co, "quantity": 1, "vertices": [[0, 0], [dai, 0], [dai, rong], [0, rong]]}

    nguoc_chieu, dinh_trung = sua("Z80252"), sua("9968")
    for p in nguoc_chieu["pieces"]:
        p["vertices"] = [[round(x - 250.5, 3), round(y - 80.25, 3)] for x, y in reversed(p["vertices"])]
    for p in dinh_trung["pieces"]:
        p["vertices"] = [p["vertices"][0], *p["vertices"], p["vertices"][0]]
    return {
        "vi_du_trong_de": {"W": 1500, "order": {"S": 60, "M": 30}, "pieces": [chu_nhat("S", 60, 80), chu_nhat("M", 64, 84)]},
        "chi_dat_mot_co": sua("228", order={"L": 340}),
        "vang_co_M_trong_don": sua("PPJ-QJM-002-100CT", order={"S": 300, "L": 340, "XL": 310}),
        "co_S_dat_0": sua("232161", order={"S": 0, "M": 520, "L": 400, "XL": 330}),
        "so_luong_nguyen_to": sua("54304", order={"S": 337, "M": 293, "L": 211, "XL": 149}),
        "don_7_san_pham": sua("V3207-BLUE", order={"S": 1, "M": 2, "L": 3, "XL": 1}),
        "don_gap_5": sua("44720", order={"S": 800, "M": 800, "L": 625, "XL": 425}),
        "kho_vai_1120": sua("282626", W=1120),
        "nguoc_chieu_toa_do_am": nguoc_chieu,
        "dinh_trung": dinh_trung,
    }


# ---------- ghi file ----------
def ghi_de(tap: str, ten: str, de: dict) -> None:
    (GOC / tap / f"{ten}.json").write_text(json.dumps(de, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def dong_danh_sach(tap: str, ten: str, cach: str, nguon: str, de: dict) -> list:
    don = de["order"]
    co_nhieu_nhat = max(don, key=don.get)
    mot_bo = [p["quantity"] for p in de["pieces"] if p["size"] == co_nhieu_nhat]
    rap_m2 = sum(abs(dien_tich(p["vertices"])) * p["quantity"] * don.get(p["size"], 0) for p in de["pieces"]) / 1e6
    return [f"{tap}/{ten}.json", tap, cach, nguon, de["W"], *(don.get(co, 0) for co in CAC_CO), sum(don.values()),
            len(mot_bo), sum(mot_bo), round(rap_m2, 1), round(rap_m2 / de["W"] * 1000, 1)]


def main() -> None:
    goc = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted((GOC / "btc").glob("*.json"))}
    btc = {ma: de for ma, de in goc.items() if len(de["order"]) == len(CAC_CO)}  # bỏ dev3-105-pcs vì chỉ có cỡ M
    khoang, da_co = khoang_cua_btc(btc), set()

    file_moi = []  # (tập, tên, cách tạo, nguồn gốc, đề)
    for ma in btc:
        tap = "test" if ma in MA_TEST else "train"
        for cach, so_file in SO_FILE[tap].items():
            for so in range(1, so_file + 1):
                file_moi.append((tap, f"{cach}_{ma}_{so}", cach, *tao_mot_file(ma, cach, so, btc, khoang, da_co)))
    file_moi += [("kho", ten, "kho", "", de) for ten, de in ca_la(btc).items()]

    for tap in ("train", "test", "kho"):
        shutil.rmtree(GOC / tap, ignore_errors=True)
        (GOC / tap).mkdir()
    for tap, ten, _, _, de in file_moi:
        ghi_de(tap, ten, de)

    tat_ca = [("btc", ma, "goc", ma, de) for ma, de in goc.items()] + file_moi
    with open(GOC / "danh_sach.csv", "w", newline="", encoding="utf-8-sig") as f:
        bang = csv.writer(f, lineterminator="\n")
        bang.writerow(COT_DANH_SACH)
        bang.writerows(dong_danh_sach(*x) for x in tat_ca)
    print({tap: sum(x[0] == tap for x in tat_ca) for tap in ("btc", "train", "test", "kho")})


if __name__ == "__main__":
    main()
