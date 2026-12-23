"""Kế hoạch cắt: từ tổng số bộ cần may mỗi cỡ, tự chọn số bản vẽ, số bộ trên từng bản và số lớp vải.

Yêu cầu (JSON), giống đơn của src/so_do.py nhưng ghi `can` (tổng số bộ cần may) thay cho `sets`:
    {"W": 1500, "huong": "moi_bo", "max_L": 10000, "max_lop": 80, "du_toi_da": 3, "max_ban_ve": 3,
     "sizes": [{"size": "S", "can": 100, "pieces": [...]}]}
max_L: chiều dài bàn cắt (mm, mặc định 10000). max_lop: số lớp tối đa một lần trải (bỏ trống: không giới hạn).
du_toi_da: % bộ cắt dư tối đa trên tổng đơn (mặc định 3). max_ban_ve: số bản vẽ khác nhau tối đa (mặc định 3).
tiet_kiem_toi_thieu: chỉ thêm một bản vẽ khi bớt được hơn chừng này % vải (mặc định 1).
Không bao giờ cắt thiếu cỡ nào.

Cách làm: ước lượng chiều dài bản vẽ bằng `hao + diện tích / (W * độ phủ)`, dò số lớp của từng bản để tổng vải ít nhất,
rồi gọi solver xếp thật từng bản. Đây là dò tìm tốt, không chứng minh là tối ưu tuyệt đối.

Chạy:
    uv run python -m src.ke_hoach yeu_cau.json ra.json --time 290
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.so_do import HUONG, _loai_manh, giai

HAO_MM = 60.0       # vải mất ở hai đầu một bản vẽ (ước lượng, chỉ dùng để so các kế hoạch)
DANG_THEM = 1.0     # %: chỉ thêm bản vẽ khi tiết kiệm được hơn chừng này tổng vải (mỗi lần cắt đều tốn công)
BEAM = 24


@dataclass
class KeHoach:
    """`lop[i]` lớp của bản vẽ i; `bo[i][z]` là số bộ cỡ z trên bản đó; `vai` là tổng vải ước lượng (mm)."""

    lop: tuple[int, ...]
    bo: tuple[tuple[int, ...], ...]
    vai: float
    du: tuple[int, ...]


def chia_co(can: int, lop: tuple[int, ...], tran: int, du: int) -> list[tuple[int, tuple[int, ...]]]:
    """Mọi cách phủ `can` bộ của một cỡ bằng các bản có số lớp cho trước: (số dư, số bộ trên từng bản), dư ít trước."""
    ra: list[tuple[int, tuple[int, ...]]] = []

    def di(i: int, con: int, da: tuple[int, ...]) -> None:
        if i == len(lop) - 1:
            n = max(0, -(-con // lop[i]))
            if n <= tran and n * lop[i] - con <= du:
                ra.append((n * lop[i] - con, (*da, n)))
            return
        for n in range(min(tran, max(0, -(-con // lop[i]))) + 1):
            if n * lop[i] - con > du:
                break
            di(i + 1, con - n * lop[i], (*da, n))

    di(0, can, ())
    ra.sort()
    return ra


def xep_bo(can: list[int], dai: list[float], lop: tuple[int, ...], cho: float, du: int) -> KeHoach | None:
    """Số bộ trên từng bản khi đã biết số lớp: ít vải nhất, mỗi bản không dài quá `cho` (mm, chưa kể hao), dư không quá `du`."""
    k = len(lop)
    if sum(c * d for c, d in zip(can, dai)) > cho * sum(lop):
        return None
    # trạng thái: (vải dư, số bộ dư, chiều dài từng bản, cách chia các cỡ đã xét)
    tt: list[tuple[float, int, tuple[float, ...], tuple[tuple[int, ...], ...]]] = [(0.0, 0, (0.0,) * k, ())]
    thu_tu = sorted(range(len(can)), key=lambda z: -can[z] * dai[z])
    for z in thu_tu:
        cach = chia_co(can[z], lop, int(cho / dai[z] + 1e-9), du)[:60]
        moi = []
        for vd, sd, L, da in tt:
            for s, n in cach:
                if sd + s > du:
                    break
                L2 = tuple(a + b * dai[z] for a, b in zip(L, n))
                if max(L2) <= cho + 1e-9:
                    moi.append((vd + s * dai[z], sd + s, L2, (*da, n)))
        if not moi:
            return None
        moi.sort(key=lambda t: (t[0], max(t[2])))
        tt = moi[:BEAM]
    _, _, L, da = tt[0]
    if min(L) <= 0:
        return None  # có bản trống: đã xét ở số bản ít hơn
    theo_co = {z: da[i] for i, z in enumerate(thu_tu)}
    bo = tuple(tuple(theo_co[z][i] for z in range(len(can))) for i in range(k))
    du_co = tuple(sum(p * b[z] for p, b in zip(lop, bo)) - can[z] for z in range(len(can)))
    return KeHoach(lop, bo, sum(p * (HAO_MM + x) for p, x in zip(lop, L)), du_co)


def tim(can: list[int], dai: list[float], max_L: float, so_ban: int, du: int, giay: float = 2.0, seed: int = 1) -> KeHoach | None:
    """Kế hoạch ít vải nhất với đúng `so_ban` bản vẽ, dò theo số lớp trong `giay` giây; None nếu không tìm thấy."""
    cho = max_L - HAO_MM
    if cho < max(dai):
        return None
    het = time.monotonic() + giay
    tot: KeHoach | None = None
    xem: set[tuple[int, ...]] = set()

    def thu(lop: tuple[int, ...]) -> None:
        nonlocal tot
        lop = tuple(sorted(lop, reverse=True))
        if lop[-1] < 1 or lop in xem:
            return
        xem.add(lop)
        # chặn dưới: phủ đúng nhu cầu, không dư
        if tot and sum(c * d for c, d in zip(can, dai)) + HAO_MM * sum(lop) >= tot.vai:
            return
        k = xep_bo(can, dai, lop, cho, du)
        if k and (tot is None or k.vai < tot.vai - 1e-6):
            tot = k

    if so_ban == 1:
        for p in range(1, max(can) + 1):
            thu((p,))
        return tot
    rng = random.Random(seed)
    goc = sorted({q for c in can for n in range(1, int(cho / min(dai)) + 1) for q in (c // n, -(-c // n)) if q})

    def phan_con(lop: list[int]) -> int:
        """Số lớp hợp với phần còn lại của một cỡ sau khi trừ các bản đã chọn."""
        c = rng.choice(can)
        for p in lop:
            c -= p * rng.randint(0, c // p) if c >= p else 0
        return max(1, -(-c // rng.randint(1, 6))) if c > 0 else rng.choice(goc)

    if so_ban == 2 and len(goc) <= 60:
        for cap in itertools.combinations_with_replacement(goc, 2):
            if time.monotonic() > het:
                break
            thu(cap)
    while time.monotonic() < het:
        if tot and rng.random() < 0.6:
            lop = list(tot.lop)
            i = rng.randrange(so_ban)
            lop[i] = max(1, lop[i] + rng.choice((-3, -2, -1, 1, 2, 3))) if rng.random() < 0.6 else phan_con(lop[:i] + lop[i + 1:])
        else:
            lop = [rng.choice(goc)]
            while len(lop) < so_ban:
                lop.append(phan_con(lop))
        thu(tuple(lop))
    return tot


def cac_ke_hoach(can: list[int], dai: list[float], max_L: float, du: int, max_ban: int, giay: float = 2.0) -> dict[int, KeHoach]:
    """Kế hoạch tốt nhất ứng với 1, 2, ... `max_ban` bản vẽ (bỏ số bản không có cách đạt mức dư)."""
    ra = {}
    for k in range(1, max_ban + 1):
        t = tim(can, dai, max_L, k, du, giay)
        if t:
            ra[k] = t
    return ra


def chon(kh: dict[int, KeHoach], dang_them: float = DANG_THEM) -> KeHoach:
    """Ít bản vẽ nhất trong các kế hoạch tốn không quá `dang_them` % so với kế hoạch ít vải nhất."""
    it = min(k.vai for k in kh.values())
    return next(kh[k] for k in sorted(kh) if kh[k].vai <= it * (1 + dang_them / 100))


def don_ban_ve(yc: dict[str, Any], bo: tuple[int, ...]) -> dict[str, Any]:
    """Đơn cho src/so_do.py ứng với một bản vẽ."""
    return {"W": yc["W"], "huong": yc.get("huong", "moi_bo"),
            "sizes": [{"size": c["size"], "sets": n, "pieces": c["pieces"]} for c, n in zip(yc["sizes"], bo) if n]}


def lap(yc: dict[str, Any], time_s: float = 290.0, threads: int = 0, nest: str | None = None) -> dict[str, Any]:
    """Lập kế hoạch cắt rồi xếp thật từng bản vẽ; ValueError nếu yêu cầu sai hoặc không có cách đạt mức dư."""
    t0 = time.monotonic()
    W, max_L = float(yc["W"]), float(yc.get("max_L") or 10000)
    max_lop, max_ban = int(yc.get("max_lop") or 0), int(yc.get("max_ban_ve") or 3)
    phan_du, dang_them = float(yc.get("du_toi_da", 3.0)), float(yc.get("tiet_kiem_toi_thieu", DANG_THEM))
    if yc.get("huong", "moi_bo") not in HUONG:
        raise ValueError(f"huong phải là một trong {HUONG}")
    if any(not isinstance(c["can"], int) or c["can"] < 0 for c in yc["sizes"]) or min(phan_du, dang_them, max_lop) < 0 or max_ban < 1:
        raise ValueError("số bộ cần may, % dư, số lớp phải là số không âm; số bản vẽ ít nhất là 1")
    yc = {**yc, "sizes": [c for c in yc["sizes"] if c["can"]]}
    if not yc["sizes"]:
        raise ValueError("đơn rỗng")
    can = [c["can"] for c in yc["sizes"]]
    loai = _loai_manh(yc)
    dt = [sum(m["quantity"] * loai[(c["size"], m["id"])].area for m in c["pieces"]) / W for c in yc["sizes"]]
    du = int(phan_du / 100 * sum(can) + 1e-9)

    # Độ phủ thật của bộ rập này: xếp nhanh một bản vừa phải theo tỉ lệ đơn
    mau = tuple(max(1, round(4 * c / max(can))) for c in can)
    thu = giai(don_ban_ve(yc, mau), max(3.0, 0.06 * time_s), threads, nest=nest)
    phu = sum(a * n for a, n in zip(dt, mau)) / max(1.0, thu["length"] - HAO_MM)

    for _ in range(4):
        dai = [a / phu for a in dt]
        kh = cac_ke_hoach(can, dai, max_L, du, max_ban, min(2.0, 0.02 * time_s))
        if not kh:
            raise ValueError(goi_y(can, dai, max_L, max_ban, phan_du))
        k = chon(kh, dang_them)
        # Xếp nhanh trước để chắc chắn từng bản nằm gọn trên bàn cắt; bản nào quá dài thì hạ độ phủ ước lượng và chia lại
        nhanh = [giai(don_ban_ve(yc, b), max(2.0, 0.1 * time_s / len(k.lop)), threads, nest=nest) for b in k.bo]
        qua = max(r["length"] for r in nhanh) / max_L
        if qua <= 1:
            break
        phu /= qua * 1.005
    else:
        raise ValueError("bản vẽ vẫn dài hơn bàn cắt sau 4 lần chia lại: tăng max_L hoặc thời gian")

    con = time_s - (time.monotonic() - t0) - 1.0
    tong = sum(p * r["length"] for p, r in zip(k.lop, nhanh))
    ban = []
    for p, b, r in zip(k.lop, k.bo, nhanh):
        t = con * p * r["length"] / tong  # bản dùng nhiều vải được nhiều thời gian hơn
        if t >= 4:
            r = min(r, giai(don_ban_ve(yc, b), t, threads, seed=2, nest=nest), key=lambda x: x["length"])
        ban.append({"so_bo": {c["size"]: n for c, n in zip(yc["sizes"], b) if n}, "so_lop": p,
                    "so_lan_trai": -(-p // max_lop) if max_lop else 1, "length": r["length"], "density": r["density"],
                    "min_gap": r["min_gap"], "placements": r["placements"]})
    vai = sum(b["length"] * b["so_lop"] for b in ban)
    cat = {c["size"]: sum(b["so_lop"] * b["so_bo"].get(c["size"], 0) for b in ban) for c in yc["sizes"]}
    return {"W": W, "tong_vai_m": vai / 1000, "phu_theo_don": sum(a * c for a, c in zip(dt, can)) / vai,
            "so_lan_cat": sum(b["so_lan_trai"] for b in ban), "cat_ra": cat,
            "du": {c["size"]: cat[c["size"]] - c["can"] for c in yc["sizes"]},
            "so_sanh": [{"so_ban_ve": n, "vai_uoc_m": x.vai / 1000, "du": sum(x.du), "lop": list(x.lop)} for n, x in kh.items()],
            "ban_ve": ban}


def goi_y(can: list[int], dai: list[float], max_L: float, max_ban: int, phan_du: float) -> str:
    """Lời báo khi không đạt mức dư: cho biết cần nới tới bao nhiêu %."""
    if max_L - HAO_MM < max(dai):
        return "bàn cắt (max_L) ngắn hơn một bộ: tăng max_L"
    for them in (1, 2, 5, 10, 20, 50, 100, 300, 1000):
        for n in range(1, max_ban + 1):
            t = tim(can, dai, max_L, n, int((phan_du + them) / 100 * sum(can)), 0.5)
            if t:
                return (f"không chia được với mức dư {phan_du:g}% và tối đa {max_ban} bản vẽ; "
                        f"cần cho dư khoảng {100 * sum(t.du) / sum(can):.1f}% hoặc cho thêm bản vẽ")
    return f"không chia được với tối đa {max_ban} bản vẽ: cho thêm bản vẽ hoặc tăng max_L"


def main() -> int:
    """Đọc yêu cầu, lập kế hoạch cắt, ghi kết quả."""
    ap = argparse.ArgumentParser(description="Kế hoạch cắt cho đơn hàng nhiều cỡ")
    ap.add_argument("yeu_cau")
    ap.add_argument("ra")
    ap.add_argument("--time", type=float, default=290.0, help="tổng thời gian cho mọi bản vẽ (giây)")
    ap.add_argument("--threads", type=int, default=0, help="0 = mọi luồng")
    a = ap.parse_args()
    kq = lap(json.loads(Path(a.yeu_cau).read_text(encoding="utf-8-sig")), a.time, a.threads)
    Path(a.ra).write_text(json.dumps(kq, ensure_ascii=False), encoding="utf-8")
    for s in kq["so_sanh"]:
        print(f"ước lượng {s['so_ban_ve']} bản vẽ: {s['vai_uoc_m']:.1f} m vải, dư {s['du']} bộ, số lớp {s['lop']}")
    for i, b in enumerate(kq["ban_ve"], 1):
        print(f"Bản {i}: {b['so_bo']} x {b['so_lop']} lớp ({b['so_lan_trai']} lần trải), dài {b['length'] / 1000:.3f} m, phủ {100 * b['density']:.2f}%")
    print(f"Tổng {kq['tong_vai_m']:.1f} m vải, cắt ra {kq['cat_ra']}, dư {kq['du']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
