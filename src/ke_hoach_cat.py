"""Kế hoạch cắt: chia đơn hàng thành vài bản vẽ, chọn cách ghép cỡ và khổ vải tốn ít vải nhất.

Yêu cầu (JSON):
    {"kho": [1500, 1600],            # các khổ vải có trong kho (mm)
     "max_L": 12000,                 # chiều dài bàn cắt (mm)
     "max_lop": 80,                  # số lớp vải tối đa một lần cắt
     "hao_dau": 40,                  # vải bỏ ở hai đầu mỗi lớp (mm), mặc định 40
     "max_ban_ve": 4,                # số bản vẽ khác nhau tối đa, 1 tới 6, mặc định 4
     "huong": "moi_bo", "khe": 1,    # như src/so_do.py
     "sizes": [{"size": "S", "so_luong": 200, "pieces": [...]}]}

Cách làm: diện tích rập là cố định, nên phần vải phí thêm tỉ lệ với TỔNG SỐ LỚP (mỗi lớp mất phần đầu bàn và hai
mép bản vẽ). Vì vậy liệt kê các cách chia ĐÚNG số lượng (không dư, không thiếu) theo tổng số lớp tăng dần, rồi gọi
bộ xếp thật cho các cách đầu danh sách. Cách "mỗi cỡ một bản vẽ riêng" luôn được xét. Số vải báo ra là số của bản vẽ thật đã qua
`kiem_tra`, không phải số ước lượng.

Liệt kê: O(max_lop^2) cặp số lớp, dừng ngay khi đủ SO_UNG_VIEN phương án.

Chạy:
    uv run python -m src.ke_hoach_cat yeu_cau.json ke_hoach.json --moi 12 --tong 120
"""
from __future__ import annotations

import argparse
import json
import math
import random
from collections.abc import Callable, Iterator
from itertools import chain, islice, zip_longest
from pathlib import Path
from typing import Any

from src.so_do import giai

RHO = 0.80       # độ phủ đoán cho bản vẽ đầu tiên; sau đó dùng độ phủ thật của chính rập này
DU_PHONG = 0.985  # chừa cho các bản vẽ khác xếp kém hơn bản đã đo
SO_UNG_VIEN = 200  # dừng liệt kê khi đủ chừng này phương án, mỗi khổ
MOI_CAP = 20     # số cách chia lấy tối đa cho mỗi cặp số lớp
BUOC_DO = 400    # số bước dò tối đa cho mỗi cặp số lớp, để đơn nhiều cỡ không bị chậm

BanVe = tuple[int, tuple[int, ...]]  # (số lớp, số bộ mỗi cỡ trong bản vẽ)
Giai = Callable[[dict[str, Any], float], dict[str, Any]]


def doc_yeu_cau(yc: dict[str, Any]) -> dict[str, Any]:
    """Kiểm tra yêu cầu và điền mặc định; ValueError nếu sai."""
    ra = {"hao_dau": 40, "max_ban_ve": 4, "huong": "moi_bo", "khe": 1, **yc}
    kho = ra["kho"] if isinstance(ra.get("kho"), list) else [ra.get("kho")]
    if not kho or not all(isinstance(w, (int, float)) and w > 0 for w in kho):
        raise ValueError("kho phải là một hoặc nhiều số dương (mm)")
    for ten in ("max_L", "max_lop"):
        if not isinstance(ra.get(ten), (int, float)) or ra[ten] <= 0:
            raise ValueError(f"thiếu hoặc sai {ten}")
    if ra["max_ban_ve"] not in range(1, 7):
        raise ValueError("max_ban_ve phải từ 1 tới 6")
    if ra["hao_dau"] < 0:
        raise ValueError("hao_dau không được âm")
    sizes = [c for c in ra.get("sizes", []) if c.get("so_luong", 0) != 0]
    if not sizes or not all(isinstance(c["so_luong"], int) and c["so_luong"] > 0 for c in sizes):
        raise ValueError("cần ít nhất một cỡ có so_luong là số nguyên dương")
    return {**ra, "kho": sorted(set(kho)), "max_lop": int(ra["max_lop"]), "sizes": sizes}


def dien_tich_bo(pieces: list[dict[str, Any]]) -> float:
    """Diện tích một bộ (mm2)."""
    s = 0.0
    for m in pieces:
        if "radius" in m:
            s += m["quantity"] * math.pi * m["radius"] ** 2
        else:
            v = m["vertices"]
            s += m["quantity"] * abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(v, v[1:] + v[:1]))) / 2
    return s


def chia_hai(can: list[int], dt: list[float], dt_max: float, n1: int, n2: int,
             rng: random.Random) -> Iterator[tuple[tuple[int, ...], tuple[int, ...]]]:
    """Mọi cặp tỉ lệ (a, b) với n1*a + n2*b = can đúng từng cỡ, mỗi bản vẽ có diện tích <= dt_max."""
    chon = []
    for c in can:
        x = [(k, (c - n1 * k) // n2) for k in range(c // n1 + 1) if (c - n1 * k) % n2 == 0]
        rng.shuffle(x)
        x.sort(key=lambda ab: ab[0] > 0 and ab[1] > 0)  # ưu tiên dồn cả cỡ vào một bản vẽ: ít cỡ thì xếp dày hơn
        if not x:
            return
        chon.append(x)
    buoc = 0

    def di(i: int, s1: float, s2: float, a: tuple[int, ...], b: tuple[int, ...]) -> Iterator[Any]:
        nonlocal buoc
        buoc += 1
        if s1 > dt_max or s2 > dt_max or buoc > BUOC_DO:
            return
        if i == len(can):
            if any(a) and any(b):
                yield a, b
            return
        for k1, k2 in chon[i]:
            yield from di(i + 1, s1 + k1 * dt[i], s2 + k2 * dt[i], a + (k1,), b + (k2,))
    yield from di(0, 0.0, 0.0, (), ())


def chia_don(can: list[int], dt: list[float], dt_max: float, lop: int, so_ban: int, rng: random.Random,
             du: int = SO_UNG_VIEN) -> list[tuple[BanVe, ...]]:
    """Các cách chia đúng `can` thành tối đa `so_ban` bản vẽ, ít tổng số lớp nhất trước; dừng khi có `du` cách.

    Từ 3 bản vẽ trở lên chỉ dùng khi 2 bản không chia đúng được (số lượng lẻ): bản đầu lấy nhiều nhất có thể, phần còn
    lại chia tiếp. ponytail: tham lam ở bản đầu, đổi sang column generation nếu đơn có rất nhiều cỡ.
    """
    g = math.gcd(*can)
    ra: list[tuple[BanVe, ...]] = []
    it_nhat = max(1, math.ceil(sum(c * s for c, s in zip(can, dt)) / dt_max - 1e-9))
    for tong in range(it_nhat, min(so_ban, 2) * lop + 1):
        if tong <= lop and g % tong == 0:
            ra.append(((tong, tuple(c // tong for c in can)),))
        for n2 in range(max(1, tong - lop), tong // 2 + 1) if so_ban >= 2 else ():
            n1 = tong - n2
            cap = islice(chia_hai(can, dt, dt_max, n1, n2, rng), MOI_CAP)
            ra += [((n1, a), (n2, b)) for a, b in cap if a != b]  # a == b chính là một bản vẽ nhiều lớp hơn
        if len(ra) >= du:
            return ra
    if ra or so_ban < 3:
        return ra
    for n in range(lop, 0, -1):
        a = [c // n for c in can]
        while sum(k * s for k, s in zip(a, dt)) > dt_max:
            a[max(range(len(a)), key=lambda i: a[i])] -= 1
        con = [c - n * k for c, k in zip(can, a)]
        if any(a) and any(con):
            ra += [((n, tuple(a)), *sau) for sau in chia_don(con, dt, dt_max, lop, so_ban - 1, rng, 5)[:5]]
        if len(ra) >= du:
            break
    return sorted(ra, key=lambda pa: (sum(n for n, _ in pa), len(pa)))


def liet_ke(yc: dict[str, Any], W: float, rho: float = RHO) -> list[tuple[BanVe, ...]]:
    """Các cách chia đơn trên khổ W; `rho`: độ phủ dự kiến, để biết một bàn cắt chứa được bao nhiêu bộ."""
    can, dt = [c["so_luong"] for c in yc["sizes"]], [dien_tich_bo(c["pieces"]) for c in yc["sizes"]]
    dt_max, lop, n, rng = yc["max_L"] * W * rho, yc["max_lop"], len(can), random.Random(1)
    ra = chia_don(can, dt, dt_max, lop, yc["max_ban_ve"], rng)
    # Cùng số lớp thì xét trước cách có ít cỡ trong mỗi bản vẽ.
    ra.sort(key=lambda pa: (sum(k for k, _ in pa), sum(x > 0 for _, a in pa for x in a)))
    # Mỗi cỡ một bản vẽ riêng: nhiều bản vẽ hơn nhưng thường xếp dày nhất, nên luôn được xét đầu tiên.
    if 1 < n <= yc["max_ban_ve"]:
        rieng = [chia_don([c], [s], dt_max, lop, 1, rng) for c, s in zip(can, dt)]
        if all(rieng):
            ra.insert(0, tuple((x[0][0][0], tuple(x[0][0][1][0] if j == i else 0 for j in range(n))) for i, x in enumerate(rieng)))
    return ra


def don_cua(yc: dict[str, Any], W: float, a: tuple[int, ...]) -> dict[str, Any]:
    """Đơn hàng cho bộ xếp của một bản vẽ."""
    return {"W": W, "huong": yc["huong"], "khe": yc["khe"], "max_L": yc["max_L"],
            "sizes": [{"size": c["size"], "sets": k, "pieces": c["pieces"]} for c, k in zip(yc["sizes"], a) if k]}


def lap_ke_hoach(yeu_cau: dict[str, Any], moi: float = 12.0, tong: float = 120.0, giai_ban: Giai | None = None,
                 log: Callable[[str], None] = lambda s: None) -> dict[str, Any]:
    """Phương án tốn ít diện tích vải nhất trong số đã xếp thật. RuntimeError nếu không có phương án nào vừa."""
    yc = doc_yeu_cau(yeu_cau)
    giai_ban = giai_ban or (lambda don, t: giai(don, t))

    def ung_vien(rho: float) -> list[tuple[float, tuple[BanVe, ...]]]:
        theo_kho = [[(W, pa) for pa in liet_ke(yc, W, rho)] for W in yc["kho"]]
        return [x for x in chain.from_iterable(zip_longest(*theo_kho)) if x]  # xen kẽ để khổ nào cũng được thử

    da_xep: dict[tuple[float, tuple[int, ...]], dict[str, Any]] = {}
    con_lai = max(1, int(tong / moi))
    xong: list[dict[str, Any]] = []

    def xep(W: float, a: tuple[int, ...]) -> dict[str, Any]:
        nonlocal con_lai
        if (W, a) not in da_xep:
            da_xep[W, a] = giai_ban(don_cua(yc, W, a), moi)
            con_lai -= 1
        return da_xep[W, a]

    rho, do_thu = RHO, False
    while not xong:
        ds = ung_vien(rho)
        if not ds:
            raise RuntimeError("không có cách chia đúng số lượng trong giới hạn đã cho; thử tăng max_ban_ve, max_lop hoặc max_L")
        if not do_thu:  # xếp thật một bản để biết độ phủ của rập này, rồi chia lại theo độ phủ đó
            do_thu = True
            rho = DU_PHONG * xep(ds[0][0], ds[0][1][0][1])["density"]
            continue
        for W, pa in ds:
            if xong and sum((W, a) not in da_xep for _, a in pa) > con_lai:
                continue  # vẫn duyệt tiếp: phương án sau có thể dùng lại các bản vẽ đã xếp
            ban = [{"so_lop": n, "ti_le": {c["size"]: k for c, k in zip(yc["sizes"], a) if k}, **xep(W, a)} for n, a in pa]
            if any(b["length"] > yc["max_L"] for b in ban):
                if not xong:  # đoán vẫn lạc quan: hạ độ phủ dự kiến rồi chia lại
                    rho = min(0.99 * rho, DU_PHONG * min(b["density"] for b in ban))
                    break
                continue
            dai = sum(b["so_lop"] * (b["length"] + yc["hao_dau"]) for b in ban)
            xong.append({"kho": W, "met_vai": dai / 1000, "m2_vai": dai * W / 1e6, "ban_ve": ban})
            log(f"khổ {W:g}: " + " + ".join(f"{b['so_lop']} lớp x {b['ti_le']} ({100 * b['density']:.1f}%)" for b in ban)
                + f" -> {dai / 1000:.1f} m, {dai * W / 1e6:.2f} m2")
    tot = min(xong, key=lambda p: p["m2_vai"])
    so_sp = sum(c["so_luong"] for c in yc["sizes"])
    dt_sp = sum(c["so_luong"] * dien_tich_bo(c["pieces"]) for c in yc["sizes"])
    return {**tot, "m2_moi_san_pham": tot["m2_vai"] / so_sp, "hieu_suat": dt_sp / 1e6 / tot["m2_vai"],
            "so_phuong_an_da_xep": len(xong), "m2_kem_nhat": max(p["m2_vai"] for p in xong)}


def main() -> int:
    """Đọc yêu cầu, ghi kế hoạch."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("yeu_cau")
    ap.add_argument("ra")
    ap.add_argument("--moi", type=float, default=12.0, help="số giây xếp mỗi bản vẽ")
    ap.add_argument("--tong", type=float, default=120.0, help="tổng số giây xếp")
    a = ap.parse_args()
    if a.moi <= 0 or a.tong <= 0:
        ap.error("--moi và --tong phải dương")
    kh = lap_ke_hoach(json.loads(Path(a.yeu_cau).read_text(encoding="utf-8-sig")), a.moi, a.tong,
                      log=lambda s: print(s, flush=True))
    Path(a.ra).write_text(json.dumps(kh, ensure_ascii=False), encoding="utf-8")
    print(f"Chọn khổ {kh['kho']:g}: {kh['met_vai']:.1f} m vải, {kh['m2_moi_san_pham']:.4f} m2/sản phẩm, "
          f"hiệu suất {100 * kh['hieu_suat']:.2f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
