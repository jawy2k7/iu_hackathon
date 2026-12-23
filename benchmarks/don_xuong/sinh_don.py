"""Sinh 1.000 đơn cỡ xưởng (dạng `ke_hoach` đọc thẳng được). Cùng hạt giống và cùng nguồn thì ra đúng từng byte.

    python benchmarks/don_xuong/sinh_don.py --repo-do ../giac_so_do --v11 /tmp/s/dl --ra /tmp/s/xuong

Thêm `--co-cau benchmarks/don_xuong/co_cau.json` để sinh bộ theo cơ cấu sản phẩm (đơn cc_*, hạt giống 2028).
Mức số lượng, bàn, lớp, khổ là THAM KHẢO từ tài liệu công khai, không phải số của một doanh nghiệp (xem README.md).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

HAT_GIONG = 2027
HAT_GIONG_CO_CAU = 2028
M_MOI_LAN_CAT = 8.3333
TAP = ("train", "val", "holdout")
# họ rập sinh mới bằng công thức (880 đơn) và số đơn mượn rập jeans_that của v1.1 theo tập (120 đơn)
HO_MOI = {"jeans5": 230, "chinos": 90, "shorts": 70, "somi": 130, "thun_polo": 110, "hoodie": 70, "ao_khoac": 90, "vay_dam": 90}
MUON = {"train": 72, "val": 24, "holdout": 24}
KHO_KHO = ("co12", "co_vai_cai", "so_nguyen_to", "ban_ngan")  # 15 đơn khó mỗi kiểu, tập 9/3/3

CO_12 = {
    "quan": tuple(str(x) for x in range(26, 50, 2)),
    "ao": ("3XS", "2XS", "XS", "S", "M", "L", "XL", "2XL", "3XL", "4XL", "5XL", "6XL"),
    "vay": tuple(str(x) for x in range(0, 24, 2))}
LOAI_CO = {"jeans5": "quan", "chinos": "quan", "shorts": "quan", "somi": "ao", "thun_polo": "ao", "hoodie": "ao",
           "ao_khoac": "ao", "vay_dam": "vay", "legging": "ao", "jogger_thun": "ao", "ba_lo": "ao", "bra_the_thao": "ao",
           "short_denim": "quan", "ao_khoac_denim": "ao", "vay_denim": "vay"}
# khổ vải (mm) và số lớp (giá trị, trọng số) theo loại vải
KHO = {"denim": (1450, 1500, 1500, 1520, 1600), "woven": (1300, 1400, 1450, 1500, 1520), "knit": (1600, 1700, 1750, 1800),
       "suit": (1400, 1480, 1500), "tui": (1300, 1400, 1500)}
LOP = {"denim": ((40, 2), (50, 3), (60, 5), (70, 6), (80, 7), (90, 3), (100, 2)),
       "woven": ((50, 1), (60, 3), (70, 4), (80, 7), (90, 4), (100, 3), (120, 1)),
       "knit": ((60, 2), (70, 3), (80, 6), (90, 5), (100, 4), (110, 2), (120, 2)),
       "suit": ((40, 2), (50, 3), (60, 4), (70, 3), (80, 2)),
       "tui": ((70, 1), (80, 3), (90, 3), (100, 4), (110, 2), (120, 2))}
BAN = ((6000, 7), (7000, 12), (8000, 26), (9000, 22), (10000, 22), (11000, 6), (12000, 5))


def chon(r: random.Random, bang: tuple) -> Any:
    return r.choices([a for a, _ in bang], weights=[b for _, b in bang])[0]


def nguyen_to(n: int) -> int:
    """Số nguyên tố nhỏ nhất không bé hơn n."""
    n = max(2, n)
    while any(n % k == 0 for k in range(2, math.isqrt(n) + 1)):
        n += 1
    return n


def tong_don(r: random.Random) -> int:
    """90% trong 300–6.000 (đều theo log), 5% nhỏ hơn (60–300), 5% lớn hơn (6.000–12.000)."""
    a, b = chon(r, (((300, 6000), 90), ((60, 300), 5), ((6000, 12000), 5)))
    return round(a * (b / a) ** r.random())


def so_luong(r: random.Random, n: int, tong: int) -> list[int]:
    """Chia `tong` cho n cỡ theo hình chuông lệch (hai sườn rộng khác nhau)."""
    c = r.uniform(0.25, 0.75) * (n - 1)
    trai, phai = r.uniform(0.18, 0.4) * n + 0.4, r.uniform(0.18, 0.4) * n + 0.4
    w = [math.exp(-((i - c) / (trai if i < c else phai)) ** 2) * r.uniform(0.85, 1.15) + 0.02 for i in range(n)]
    tron = chon(r, ((1, 2), (5, 5), (10, 3)))
    return [max(5, round(tong * x / sum(w) / tron) * tron) for x in w]


def rang_buoc(r: random.Random, vai: str, kieu: str) -> dict[str, Any]:
    """Ràng buộc sản xuất, chưa gồm khổ vải và số lần cắt."""
    cd = {"dai_ban_mm": chon(r, BAN), "max_lop": chon(r, LOP[vai]), "min_lop": 1,
          "max_bo": r.randint(6, 10) if r.random() < 0.3 else 60, "dau_ban_mm": r.choice((20, 30, 40, 40, 50)),
          "huong": "moi_bo" if r.random() < 0.7 else "mot_chieu", "lop_chan": r.random() < 0.1, "cat_du": 0,
          "gia_cat_m": M_MOI_LAN_CAT}
    if r.random() < 0.1:
        cd["min_lop"] = r.choice((5, 10, 10, 20))
    if r.random() < 0.1:
        cd["cat_du"] = r.choice((1, 2, 3))
    if kieu == "co_vai_cai":
        cd.update(min_lop=1, cat_du=0)
    if kieu == "ban_ngan":
        cd["dai_ban_mm"] = r.choice((4000, 4500, 5000))
    return cd


def dien_tich(manh: list[dict[str, Any]]) -> float:
    def mot(v: list[list[float]]) -> float:
        return abs(sum(v[i - 1][0] * v[i][1] - v[i][0] * v[i - 1][1] for i in range(len(v)))) / 2
    return sum(p["quantity"] * mot(p["vertices"]) for p in manh)


def lan_cat_du_dung(sl: list[int], dt: list[float], kho: int, cd: dict[str, Any]) -> tuple[int, int]:
    """(số lần cắt theo diện tích, số lần cắt chắc đủ khi mỗi cỡ cắt riêng kể cả phần lẻ)."""
    D = cd["dai_ban_mm"] - cd["dau_ban_mm"]
    L = cd["max_lop"] // 2 * 2 if cd["lop_chan"] else cd["max_lop"]
    it = max(math.ceil(sum(q * a for q, a in zip(sl, dt)) / (kho * D * 0.75 * L)), math.ceil(sum(sl) / (cd["max_bo"] * L)))
    rieng = 0
    for q, a in zip(sl, dt):
        n = max(1, min(cd["max_bo"], int(0.65 * kho * D / a)))
        rieng += q // (n * L) + 3  # các lần đầy, phần dư chia đủ lớp, và phần lẻ
    return it, rieng


def doi_lop_toi_thieu(sl: list[int], cd: dict[str, Any]) -> list[int]:
    """Cỡ có ít hơn số lớp tối thiểu thì không cắt đúng số được, nên nâng lên."""
    return [max(q, cd["min_lop"]) for q in sl]


class Nguon:
    """Bộ sinh cũ (chỉ đọc) và đơn v1.1."""

    def __init__(self, repo_do: Path, v11: Path | None) -> None:
        sys.path.insert(0, str(repo_do.resolve()))
        from benchmarks.train_v1 import sinh_train
        self.st = sinh_train
        self.that: dict[str, list[dict[str, Any]]] = {t: [] for t in TAP}
        if v11:
            for f in sorted((v11 / "orders").glob("*.json")):
                d = json.loads(f.read_text(encoding="utf-8"))
                if d["family"] == "jeans_that":
                    self.that[d["split"]].append(d)

    def rap_moi(self, ho: str, so_co: int, r: random.Random,
                sp: dict[str, Any] | None = None) -> tuple[list[tuple[str, list]], str, str]:
        """Rập mới từ công thức: (các cỡ, loại vải, nhóm vải). Cùng cách nhảy cỡ như sinh_train nhưng tới 12 cỡ."""
        st = self.st
        sp = sp or st.SAN_PHAM[ho]
        vai = r.choice(sp["vai"])
        nhom = chon(r, (("chinh", 75), ("tui", 7), ("phoi", 8), ("keo", 10)))
        ds = [m for m in sp["manh"] if m.nhom in st.NHOM_VAI[nhom]]
        if not ds:
            nhom, ds = "chinh", [m for m in sp["manh"] if m.nhom in st.NHOM_VAI["chinh"]]
        jit = {k: {"w": r.uniform(0.9, 1.1), "h": r.uniform(0.9, 1.1), "seed": r.randrange(1 << 30)}
               for k in dict.fromkeys(st.ten_doi(m) for m in ds)}
        wash = r.choice(list(st.VAI[vai]["co"]))
        cx, cy = st.VAI[vai]["co"][wash]
        ten = CO_12[LOAI_CO[ho]]
        i0 = r.randint(max(0, min(2, 12 - so_co)), max(0, min(12 - so_co, 4))) if so_co < 10 else r.randint(0, 12 - so_co)
        goc = i0 + so_co // 2  # cỡ gốc nằm giữa dải cỡ của đơn
        ra = []
        for i in range(i0, i0 + so_co):
            manh = [st.dung_manh(m, i - goc, 1.0, r, jit[st.ten_doi(m)]) for m in ds]
            don = {"fabric": {"pattern_includes_shrink": False}}
            ra.append((ten[i], st.rap_cat(don, {"pieces": manh, "shrink_pct": {"x": cx, "y": cy}})))
        return ra, "tui" if nhom == "tui" else vai, nhom


def dung_don(ng: Nguon, idx: int, ho: str, kieu: str, goc: dict[str, Any] | None, hat: int,
             sp: dict[str, Any] | None = None) -> tuple[dict[str, Any], str]:
    """Một đơn; thử lại trên cùng dòng ngẫu nhiên nếu bộ quá nhỏ, không vừa khổ/bàn hoặc quá nhiều lần cắt."""
    r = random.Random(f"xuong-{hat}-{idx}")
    for _ in range(60):
        try:
            if goc:
                co = [(s["name"], ng.st.rap_cat(goc, s)) for s in goc["sizes"]]
                vai, nhom, kho = goc["fabric"]["type"], "chinh", goc["fabric"]["width_W_mm"]
            else:
                n = 12 if kieu == "co12" else chon(r, ((4, 12), (5, 20), (6, 24), (7, 20), (8, 14), (9, 10)))
                co, vai, nhom = ng.rap_moi(ho, n, r, sp)
                kho = r.choice(KHO[vai])
        except ValueError:
            continue
        cd = rang_buoc(r, vai, kieu)
        dt = [dien_tich(m) for _, m in co]
        if min(dt) < 25000:
            continue
        hop = [(max(x for x, _ in p["vertices"]) - min(x for x, _ in p["vertices"]),
                max(y for _, y in p["vertices"]) - min(y for _, y in p["vertices"])) for _, m in co for p in m]
        if max(h for _, h in hop) > kho - 2 or max(d for d, _ in hop) > cd["dai_ban_mm"] - cd["dau_ban_mm"] - 2:
            continue
        sl = so_luong(r, len(co), tong_don(r))
        if kieu == "co_vai_cai":
            sl[r.choice((0, len(sl) - 1, r.randrange(len(sl))))] = r.randint(1, 7)
        if kieu == "so_nguyen_to":
            sl = [nguyen_to(q + r.randint(0, 3)) for q in sl]
        sl = doi_lop_toi_thieu(sl, cd)
        it, rieng = lan_cat_du_dung(sl, dt, kho, cd)
        if max(it, rieng) > 60:
            continue
        cd = {"kho_mm": kho, **cd, "max_lan_cat": min(60, max(it + 6, rieng))}
        don = {"ten": f"xg_{idx:06d}",
               "rap": {"sizes": [{"size": s, "pieces": m} for s, m in co]},
               "co": [{"ten": s, "so_luong": q} for (s, _), q in zip(co, sl)],
               "cai_dat": cd}
        return don, nhom
    raise RuntimeError(f"không dựng được đơn {idx} ({ho}, {kieu})")


def lich(ng: Nguon, hat: int) -> list[tuple[str, str, str, dict | None]]:
    """Danh sách (họ, kiểu khó, tập, đơn v1.1 cho mượn rập). Đơn mượn luôn ở đúng tập của đơn gốc."""
    r = random.Random(f"xuong-lich-{hat}")
    muon = []
    for t in TAP:
        if ng.that[t]:
            muon += [("jeans_that", "", t, d) for d in r.sample(ng.that[t], MUON[t])]
    ho = [h for h, c in HO_MOI.items() for _ in range(c)]
    ho += ["jeans5"] * (1000 - len(ho) - len(muon))
    r.shuffle(ho)
    can = {t: tong - sum(x[2] == t for x in muon) for t, tong in zip(TAP, (600, 200, 200))}
    moi = []
    i = 0
    for k in KHO_KHO:
        for t, c in zip(TAP, (9, 3, 3)):
            moi += [(ho[i + j], k, t, None) for j in range(c)]
            i += c
            can[t] -= c
    nhan = [t for t in TAP for _ in range(can[t])]
    r.shuffle(nhan)
    moi += [(h, "", t, None) for h, t in zip(ho[i:], nhan)]
    ds = muon + moi
    r.shuffle(ds)
    return ds


def chia_phan(tong: int, trong_so: dict[str, float]) -> dict[str, int]:
    """Chia `tong` đơn theo trọng số, làm tròn theo phần dư lớn nhất (tổng đúng bằng `tong`)."""
    s = sum(trong_so.values())
    if s <= 0 or min(trong_so.values()) < 0:
        raise ValueError("trọng số phải không âm và có tổng dương")
    that = {k: tong * v / s for k, v in trong_so.items()}
    ra = {k: int(x) for k, x in that.items()}
    for k in sorted(that, key=lambda k: ra[k] - that[k])[:tong - sum(ra.values())]:
        ra[k] += 1
    return ra


def lich_co_cau(ng: Nguon, hat: int, cc: dict[str, Any], sp: dict[str, Any]) -> list[tuple[str, str, str, dict | None, str]]:
    """Như `lich` nhưng theo co_cau.json: (họ, kiểu khó, tập, đơn mượn rập, nhóm lớn), chia tầng theo nhóm và họ."""
    r = random.Random(f"xuong-cocau-{hat}")
    nhom = cc["nhom_lon"]
    so_nhom = chia_phan(1000, {g: x["trong_so"] for g, x in nhom.items()})
    day = [(g, h) for g, x in nhom.items()
           for h, c in chia_phan(so_nhom[g], {h: v["ti_trong"] for h, v in x["ho"].items()}).items() for _ in range(c)]
    # xếp liền nhau theo (nhóm, họ) rồi phát vòng 3:1:1 nên nhóm và họ nào cũng được chia 600/200/200
    vong = ("train", "val", "train", "holdout", "train")
    ds = [(g, h, vong[i % 5]) for i, (g, h) in enumerate(day)]
    # đơn khó: rập lấy theo tỉ trọng các họ công thức của những nhóm còn lại
    nen = {h: nhom[g]["trong_so"] * v["ti_trong"] / sum(u["ti_trong"] for u in nhom[g]["ho"].values())
           for g, x in nhom.items() for h, v in x["ho"].items() if h in sp}
    # đơn mượn rập: ưu tiên đơn gốc bộ cũ chưa dùng (lặp lại đúng phép bốc của `lich`), mỗi đơn gốc một lần
    cu = random.Random(f"xuong-lich-{HAT_GIONG}")
    kho_muon = {}
    for t in TAP:
        da = {d["id"] for d in cu.sample(ng.that[t], MUON[t])} if ng.that[t] else set()
        x = r.sample(ng.that[t], len(ng.that[t]))
        kho_muon[t] = sorted(x, key=lambda d: d["id"] in da)
    ra = []
    for g, h, t in ds:
        kieu, goc = "", None
        if h.startswith("kho_"):
            kieu = h[4:]
            if kieu not in KHO_KHO:
                raise ValueError(f"không biết đơn khó {h}")
            h = r.choices(list(nen), weights=list(nen.values()))[0]
        elif h == "jeans_that":
            if not ng.that[t]:
                h = "jeans5"  # không có --v11
            elif not kho_muon[t]:
                raise ValueError(f"hết đơn v1.1 tập {t} để mượn, giảm ti_trong của jeans_that")
            else:
                goc = kho_muon[t].pop(0)
        elif h not in sp:
            raise ValueError(f"không biết họ {h}")
        ra.append((h, kieu, t, goc, g))
    r.shuffle(ra)
    return ra


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo-do", type=Path, required=True, help="thư mục giac_so_do của nhánh so-hai-ban (chỉ đọc)")
    ap.add_argument("--v11", type=Path, help="bộ Train-v1.1 đã sinh đủ 1.040 đơn; bỏ trống thì không mượn rập jeans_that")
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--seed", type=int, help=f"mặc định {HAT_GIONG}, có --co-cau thì {HAT_GIONG_CO_CAU}")
    ap.add_argument("--co-cau", type=Path, help="file JSON trọng số cơ cấu sản phẩm (xem co_cau.json)")
    a = ap.parse_args()
    if a.seed is None:
        a.seed = HAT_GIONG_CO_CAU if a.co_cau else HAT_GIONG
    ng = Nguon(a.repo_do, a.v11)
    (a.ra / "orders").mkdir(parents=True, exist_ok=True)
    man = []
    sp: dict[str, Any] = {}
    if a.co_cau:
        import rap_them
        cc = json.loads(a.co_cau.read_text(encoding="utf-8"))
        moi = rap_them.san_pham(ng.st)
        sp = {**ng.st.SAN_PHAM, **moi}
        for x in cc["nhom_lon"].values():
            for h, v in x["ho"].items():
                if "vai" in v and h in sp:
                    sp[h] = {**sp[h], "vai": tuple(v["vai"])}
        ds = lich_co_cau(ng, a.seed, cc, sp)
    else:
        moi = {}
        ds = [(*x, "") for x in lich(ng, a.seed)]
    cot = ["id", "split", "nhom", "ho", "nguon_rap"] + (["nhom_lon"] if a.co_cau else [])
    for idx, (ho, kieu, tap, goc, nhom_lon) in enumerate(ds):
        don, nhom_vai = dung_don(ng, idx, ho, kieu, goc, a.seed, sp.get(ho))
        if a.co_cau:
            don["ten"] = f"cc_{idx:06d}"
        meta = {"id": don["ten"], "split": tap, "nhom": f"kho_{kieu}" if kieu else ho, "ho": ho, "nhom_vai": nhom_vai,
                "nguon_rap": f"v1.1:{goc['id']}" if goc else ("moi:rap_them" if ho in moi else "moi:mau_rap"),
                "hat_giong": f"xuong-{a.seed}-{idx}"}
        if a.co_cau:
            meta["nhom_lon"] = nhom_lon
        don["meta"] = meta
        txt = json.dumps(don, separators=(",", ":"), ensure_ascii=False)
        (a.ra / "orders" / f"{don['ten']}.json").write_text(txt, encoding="utf-8")
        man.append({**{k: meta[k] for k in cot},
                    "sha256": hashlib.sha256(txt.encode()).hexdigest()})
    (a.ra / "MANIFEST.json").write_text(json.dumps({"seed": a.seed, "n": len(man), "muon_rap_v11": bool(a.v11), "files": man},
                                                   ensure_ascii=False, indent=0), encoding="utf-8")
    with (a.ra / "splits.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cot, extrasaction="ignore")
        w.writeheader()
        w.writerows(man)
    print(f"Đã ghi {len(man)} đơn vào {a.ra}/orders")


if __name__ == "__main__":
    main()
