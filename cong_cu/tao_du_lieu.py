"""Dựng train/, test/ và kho/ sát với 11 file chung kết của BTC. Chỉ dùng thư viện chuẩn, chạy lại ra đúng từng byte.

Hai cách tạo, đều đi từ rập BTC:
  don   rập BTC giữ nguyên, đơn hàng mới theo đúng quy luật của BTC (xem QUY LUẬT).
  bien  rập BTC đổi dài, rộng, bước nhảy cỡ; có khi thay bộ phụ kiện bằng của mã khác cùng loại.
QUY LUẬT đo được trên 10 file BTC đủ cỡ: tổng diện tích rập của cả đơn 897-908 m2 (đích 900), số lượng chia hết cho 5.
Chạy: python cong_cu/tao_du_lieu.py
"""
import csv
import json
import random
import shutil
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
CO = ("S", "M", "L", "XL")
TEST = {"54304", "PPJ-QJM-002-100CT", "V3207-BLUE"}  # rập của ba mã này không bao giờ vào train
QUAN = {"228", "232161", "282626", "44720", "9968", "PPJ-QJM-002-100CT", "V3207-BLUE"}
DICH_M2 = 900
SO_FILE = {"train": {"don": 5, "bien": 13}, "test": {"don": 4, "bien": 8}}  # số file cho mỗi mã gốc


# ---------- hình học ----------
def dt(v):
    return sum(v[i - 1][0] * v[i][1] - v[i][0] * v[i - 1][1] for i in range(len(v))) / 2


def hop(v):
    return max(x for x, _ in v) - min(x for x, _ in v), max(y for _, y in v) - min(y for _, y in v)


def ve_goc(v):
    x0, y0 = min(x for x, _ in v), min(y for _, y in v)
    return [[round(x - x0, 3), round(y - y0, 3)] for x, y in v]


def cheo(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def tren_doan(a, b, p):
    """Điểm p nằm trên đoạn ab."""
    return cheo(a, b, p) == 0 and min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])


def don_gian(v):
    """Đa giác không tự cắt, không có đỉnh trùng nhau liên tiếp."""
    n = len(v)
    if n < 3 or any(v[i] == v[i - 1] for i in range(n)):
        return False
    for i in range(n):
        a, b = v[i], v[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = v[j], v[(j + 1) % n]
            if cheo(a, b, c) * cheo(a, b, d) < 0 and cheo(c, d, a) * cheo(c, d, b) < 0:
                return False
            if any(tren_doan(*x) for x in ((a, b, c), (a, b, d), (c, d, a), (c, d, b))):
                return False
    return True


def bao_loi(v):
    p, ra = sorted(map(tuple, v)), []
    for day in (p, p[::-1]):
        k = len(ra)
        for q in day:
            while len(ra) - k >= 2 and cheo(ra[-2], ra[-1], q) <= 0:
                ra.pop()
            ra.append(q)
        ra.pop()
    return dt(ra)


# ---------- đo đặc trưng, giữ file trong khoảng của BTC ----------
def dt_bo(d):
    return {s: sum(dt(p["vertices"]) * p["quantity"] for p in d["pieces"] if p["size"] == s) for s in d["order"]}


def dac_trung(d):
    a = dt_bo(d)
    m = [p for p in d["pieces"] if p["size"] == "M"]
    tong, sl = a["M"], sum(p["quantity"] for p in m)
    canh = [max(hop(p["vertices"])) for p in m]
    return {
        "dt_bo_m2": tong / 1e6,
        "so_muc": len(m),
        "so_mieng": sl,
        "dinh_tb": sum(len(p["vertices"]) for p in m) / len(m),
        "mieng_lon_nhat": max(dt(p["vertices"]) for p in m) / tong,
        "mieng_nho": sum(p["quantity"] for p in m if dt(p["vertices"]) < 0.02 * tong) / sl,
        "do_lom": 1 - sum(dt(p["vertices"]) ** 2 / bao_loi(p["vertices"]) * p["quantity"] for p in m) / tong,
        "lap_day_hop": tong / sum(hop(p["vertices"])[0] * hop(p["vertices"])[1] * p["quantity"] for p in m),
        "dai_nhat": max(canh) / d["W"],
        "nhay_co": a["XL"] / a["S"] - 1,
        "net_m2": sum(a[s] * d["order"][s] for s in a) / 1e6,
        **{f"ty_le_{s}": d["order"][s] / sum(d["order"].values()) for s in CO},
    }


def khoang_btc(btc, noi=0.10):
    """Khoảng [nhỏ nhất, lớn nhất] của 10 file BTC đủ cỡ, nới mỗi đầu 10% bề rộng khoảng."""
    x = [dac_trung(d) for d in btc.values()]
    ra = {}
    for k in x[0]:
        lo, hi = min(r[k] for r in x), max(r[k] for r in x)
        ra[k] = (lo - noi * (hi - lo), hi + noi * (hi - lo))
    return ra


def dat(d, khoang):
    if not all(don_gian(p["vertices"]) and dt(p["vertices"]) > 0 and hop(p["vertices"])[1] <= d["W"] for p in d["pieces"]):
        return False
    return all(lo <= v <= hi for v, (lo, hi) in ((v, khoang[k]) for k, v in dac_trung(d).items()))


# ---------- tạo đơn hàng và rập ----------
def don_hang(pieces, btc, r):
    """Tỷ lệ cỡ của một mã BTC lệch thêm tối đa 4%, nhân lên cho đủ 900 m2, làm tròn về bội của 5."""
    mau = r.choice(sorted(btc))
    c = {s: btc[mau]["order"][s] * r.uniform(0.96, 1.04) for s in CO}
    a = dt_bo({"order": c, "pieces": pieces})
    k = DICH_M2 * 1e6 / sum(a[s] * c[s] for s in CO)
    W = r.choices((1500, 1390, 1450), (88, 8, 4))[0]
    return {"W": W, "order": {s: max(5, 5 * round(k * c[s] / 5)) for s in CO}, "pieces": pieces}


def theo_ma(d):
    ra = {}
    for p in d["pieces"]:
        ra.setdefault(p["id"], {})[p["size"]] = p
    return ra


def phu_kien(d):
    """Tên các chi tiết nhỏ hơn 5% diện tích một bộ."""
    tong = dt_bo(d)["M"]
    return {i for i, g in theo_ma(d).items() if dt(g["M"]["vertices"]) < 0.05 * tong}


def doi_phu_kien(d, khac):
    bo, lay = phu_kien(d), phu_kien(khac)
    giu = [p for p in d["pieces"] if p["id"] not in bo]
    ten = {p["id"] for p in giu}
    return {**d, "pieces": giu + [{**p, "id": p["id"] + ("-B" if p["id"] in ten else "")} for p in khac["pieces"] if p["id"] in lay]}


def bien_rap(d, r):
    """Đổi dài, rộng của thân tối đa 8%, phụ kiện tối đa 3%; dời và giãn bước nhảy cỡ bằng nội suy giữa bốn cỡ gốc."""
    fx, fy = r.uniform(0.92, 1.08), r.uniform(0.92, 1.08)
    gx, gy = r.uniform(0.97, 1.03), r.uniform(0.97, 1.03)
    doi, gian = r.uniform(-0.5, 0.5), r.uniform(0.85, 1.15)
    nho, ma, moi = phu_kien(d), theo_ma(d), {}
    for i, g in ma.items():
        hinh = [g[s]["vertices"] for s in CO]
        dai = [max(hop(v)) for v in hinh]
        for k, s in enumerate(CO):
            t = 1.5 + (k - 1.5) * gian + doi
            a = min(2, max(0, int(t)))
            v = [[p[0] + (q[0] - p[0]) * (t - a), p[1] + (q[1] - p[1]) * (t - a)] for p, q in zip(hinh[a], hinh[a + 1])]
            w, h = hop(v)
            sx, sy = (gx, gy) if i in nho else (fx, fy)
            if i in nho and max(w, h) > 6 * min(w, h) and dai[3] > dai[0] * 1.05:  # cạp, lưng: dài theo bề ngang thân
                sx, sy = (fy, 1) if w > h else (1, fy)
            moi[i, s] = ve_goc([[x * sx, y * sy] for x, y in v])
    return {**d, "pieces": [{**p, "vertices": moi[p["id"], p["size"]]} for p in d["pieces"]]}


def ca_kho(btc):
    """Ca thử độ bền: cố ý khác BTC, chỉ để kiểm phần mềm vẫn ra kết quả hợp lệ."""
    sua = lambda m, **o: {**json.loads(json.dumps(btc[m])), **o}  # noqa: E731
    r1 = lambda s, w, h: {"id": "R1", "size": s, "quantity": 1, "vertices": [[0, 0], [w, 0], [w, h], [0, h]]}  # noqa: E731
    ra = {
        "vi_du_trong_de": {"W": 1500, "order": {"S": 60, "M": 30}, "pieces": [r1("S", 60, 80), r1("M", 64, 84)]},
        "chi_dat_mot_co": sua("228", order={"L": 340}),
        "vang_co_M_trong_don": sua("PPJ-QJM-002-100CT", order={"S": 300, "L": 340, "XL": 310}),
        "co_S_dat_0": sua("232161", order={"S": 0, "M": 520, "L": 400, "XL": 330}),
        "so_luong_nguyen_to": sua("54304", order={"S": 337, "M": 293, "L": 211, "XL": 149}),
        "don_7_san_pham": sua("V3207-BLUE", order={"S": 1, "M": 2, "L": 3, "XL": 1}),
        "don_gap_5": sua("44720", order={"S": 800, "M": 800, "L": 625, "XL": 425}),
        "kho_vai_1120": sua("282626", W=1120),
        "nguoc_chieu_toa_do_am": sua("Z80252"),
        "dinh_trung": sua("9968"),
    }
    for p in ra["nguoc_chieu_toa_do_am"]["pieces"]:
        p["vertices"] = [[round(x - 250.5, 3), round(y - 80.25, 3)] for x, y in reversed(p["vertices"])]
    for p in ra["dinh_trung"]["pieces"]:
        p["vertices"] = [p["vertices"][0], *p["vertices"], p["vertices"][0]]
    return ra


def ghi(f, d):
    f.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def main():
    tat_ca = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted((GOC / "btc").glob("*.json"))}
    btc = {m: d for m, d in tat_ca.items() if len(d["order"]) == 4}
    khoang = khoang_btc(btc)
    for t in ("train", "test", "kho"):
        shutil.rmtree(GOC / t, ignore_errors=True)
        (GOC / t).mkdir()
    da_co = set()
    hang = [("btc", m, "goc", m, d) for m, d in tat_ca.items()]
    for m in btc:
        tap = "test" if m in TEST else "train"
        cung_tap = {x: d for x, d in btc.items() if (x in TEST) == (tap == "test")}
        ban = [x for x in cung_tap if x != m and (x in QUAN) == (m in QUAN)]
        for cach, n in SO_FILE[tap].items():
            for k in range(1, n + 1):
                r = random.Random(f"{m}|{cach}|{k}|2026")
                for _ in range(400):
                    d, goc = btc[m], m
                    if cach == "bien":
                        if ban and r.random() < 0.5:
                            x = r.choice(ban)
                            d, goc = doi_phu_kien(d, btc[x]), f"{m} + phụ kiện {x}"
                        d = bien_rap(d, r)
                    d = don_hang(d["pieces"], btc, r)
                    if (dau := json.dumps(d)) not in da_co and dat(d, khoang):
                        da_co.add(dau)
                        break
                else:
                    raise SystemExit(f"không tạo được {m} {cach} {k}")
                hang.append((tap, f"{cach}_{m}_{k}", cach, goc, d))
    hang += [("kho", t, "kho", "", d) for t, d in ca_kho(btc).items()]
    with open(GOC / "danh_sach.csv", "w", newline="", encoding="utf-8-sig") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(["file", "tap", "cach_tao", "ma_goc", "W_mm", *CO, "tong_sp", "so_muc_rap", "so_mieng_moi_bo", "dien_tich_rap_m2", "vai_toi_thieu_m"])
        for tap, ten, cach, goc, d in hang:
            if tap != "btc":
                ghi(GOC / tap / f"{ten}.json", d)
            s0 = max(d["order"], key=d["order"].get)
            bo = [p for p in d["pieces"] if p["size"] == s0]
            net = sum(abs(dt(p["vertices"])) * p["quantity"] * d["order"].get(p["size"], 0) for p in d["pieces"]) / 1e6
            w.writerow([f"{tap}/{ten}.json", tap, cach, goc, d["W"], *(d["order"].get(s, 0) for s in CO), sum(d["order"].values()),
                        len(bo), sum(p["quantity"] for p in bo), round(net, 1), round(net / d["W"] * 1000, 1)])
    print({t: sum(x[0] == t for x in hang) for t in ("btc", "train", "test", "kho")})


if __name__ == "__main__":
    main()
