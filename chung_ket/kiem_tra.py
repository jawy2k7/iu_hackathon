"""Kiểm file kết quả theo mục 6 của đề, độc lập với phần xếp rập.

Dùng: uv run python -m chung_ket.kiem_tra de.json ket_qua.json --huong moi_bo
"""

import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import pyclipper

from chung_ket.don_hang import Dinh, DonHang, doc

SAI_SO = 0.01  # mm, theo mục 6
TI_LE = 100_000  # pyclipper tính trên số nguyên: 1 đơn vị = 0,00001 mm
HUONG = {"mot_chieu": "Tất cả 1 chiều", "moi_bo": "Mỗi bộ 1 chiều", "tu_do": "Tự do (xoay 180°)"}


@dataclass(frozen=True)
class GioiHan:
    """Giới hạn người dùng nhập; None là không giới hạn."""

    max_lop: int | None = None
    max_bo: int | None = None
    dai_ban_mm: float | None = None


def goc_xoay(goc: Dinh, dat: Dinh, sai_so: float = SAI_SO) -> set[int]:
    """Các góc (0, 180) đưa rập gốc về đúng vị trí đã đặt. Rỗng: sai hình, bị lật hoặc sai thứ tự đỉnh."""
    ra: set[int] = set()
    if len(goc) != len(dat):
        return ra
    for g, dau in ((0, 1), (180, -1)):
        lech = [(q[0] - dau * p[0], q[1] - dau * p[1]) for p, q in zip(goc, dat)]
        # Có một vectơ dời chung khi độ tản của các vectơ không quá hai lần sai số
        if all(max(v[k] for v in lech) - min(v[k] for v in lech) <= 2 * sai_so for k in (0, 1)):
            ra.add(g)
    return ra


def _thu_nho(dinh: Dinh, mm: float) -> list[Any]:
    """Thu đa giác vào trong mm, trả các đường viền số nguyên của pyclipper."""
    p = [(round(x * TI_LE), round(y * TI_LE)) for x, y in dinh]
    if not pyclipper.Orientation(p):
        p.reverse()
    o = pyclipper.PyclipperOffset(4.0)
    o.AddPath(p, pyclipper.JT_MITER, pyclipper.ET_CLOSEDPOLYGON)
    return o.Execute(-mm * TI_LE)


def cap_chong(manh: list[Dinh], sai_so: float = SAI_SO) -> list[tuple[int, int]]:
    """Các cặp chồng lên nhau quá sai số. Chạm biên không tính là chồng."""
    nho = [_thu_nho(m, sai_so / 2) for m in manh]
    hop = [(min(x for x, _ in m), min(y for _, y in m), max(x for x, _ in m), max(y for _, y in m)) for m in manh]
    ra, mo = [], []
    for i in sorted(range(len(manh)), key=lambda k: hop[k][0]):
        a = hop[i]
        mo = [j for j in mo if hop[j][2] > a[0] + sai_so]
        for j in mo:
            if hop[j][1] < a[3] - sai_so and a[1] < hop[j][3] - sai_so and nho[i] and nho[j]:
                c = pyclipper.Pyclipper()
                c.AddPaths(nho[i], pyclipper.PT_SUBJECT, True)
                c.AddPaths(nho[j], pyclipper.PT_CLIP, True)
                if c.Execute(pyclipper.CT_INTERSECTION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO):
                    ra.append((min(i, j), max(i, j)))
        mo.append(i)
    return sorted(ra)


def kiem(don: DonHang, kq: Mapping[str, Any], huong: str, gh: GioiHan = GioiHan(), khoa_goc: Mapping[str, int] | None = None) -> list[str]:
    """Danh sách lỗi bằng tiếng Việt; rỗng là hợp lệ.

    `khoa_goc`: góc người dùng đặt cho từng chi tiết ở chế độ tự do, ví dụ {"BK20": 180}.
    """
    if huong not in HUONG:
        raise ValueError(f"Chế độ hướng không có: {huong}")
    loi: list[str] = []
    lop: dict[Any, int] = {}
    for m in kq["markers"]:
        ma, sp = m["marker_id"], m["spreads"]
        if ma in lop:
            loi.append(f"Sơ đồ {ma} bị ghi hai lần")
        if not sp or any(isinstance(x, bool) or not isinstance(x, int) or x < 1 for x in sp):
            loi.append(f"Sơ đồ {ma}: số lớp phải là số nguyên dương, đang là {sp}")
            sp = [x for x in sp if isinstance(x, int) and x > 0]
        if gh.max_lop is not None and any(x > gh.max_lop for x in sp):
            loi.append(f"Sơ đồ {ma}: có bàn {max(sp)} lớp, quá {gh.max_lop} lớp")
        lop[ma] = sum(sp)
    theo: dict[Any, list[Mapping[str, Any]]] = defaultdict(list)
    for p in kq["placements"]:
        theo[p["marker_id"]].append(p)
    loi += [f"Sơ đồ {ma} không có chi tiết nào" for ma in lop if ma not in theo]
    loi += [f"Chi tiết đặt vào sơ đồ {ma} không có trong markers" for ma in theo if ma not in lop]

    cat: Counter[str] = Counter()
    for ma, ds in theo.items():
        hinh = [[(float(x), float(y)) for x, y in p["vertices"]] for p in ds]
        bo: dict[Any, list[int]] = defaultdict(list)
        goc: list[set[int]] = []
        for k, (p, v) in enumerate(zip(ds, hinh)):
            ten = f"Sơ đồ {ma}, bộ {p['set_id']}, {p['piece_id']} cỡ {p['size']}"
            bo[p["set_id"]].append(k)
            c = don.rap.get(p["size"], {}).get(p["piece_id"])
            g = goc_xoay(c.dinh, v) if c else set()
            if c is None:
                loi.append(f"{ten}: không có trong đề")
            elif not g:
                loi.append(f"{ten}: sai hình dạng, bị lật, sai thứ tự đỉnh hoặc xoay khác 0°/180°")
            elif huong == "mot_chieu" and 0 not in g:
                loi.append(f"{ten}: bị xoay 180° trong chế độ tất cả 1 chiều")
            elif huong == "tu_do" and khoa_goc and khoa_goc.get(p["piece_id"], min(g)) not in g:
                loi.append(f"{ten}: không đúng góc {khoa_goc[p['piece_id']]}° đã đặt")
            goc.append(g)
            if min(x for x, _ in v) < -SAI_SO or min(y for _, y in v) < -SAI_SO or max(y for _, y in v) > don.W + SAI_SO:
                loi.append(f"{ten}: nằm ngoài tấm vải")
        for b, ks in bo.items():
            co = {ds[k]["size"] for k in ks}
            if len(co) > 1:
                loi.append(f"Sơ đồ {ma}, bộ {b}: lẫn nhiều cỡ {sorted(co)}")
                continue
            c = co.pop()
            can = {i: x.so_luong for i, x in don.rap.get(c, {}).items()}
            co_ = Counter(ds[k]["piece_id"] for k in ks)
            lech = [f"{i} {co_[i]}/{can.get(i, 0)}" for i in sorted(can.keys() | co_.keys()) if co_[i] != can.get(i, 0)]
            if lech:
                loi.append(f"Sơ đồ {ma}, bộ {b} cỡ {c}: không đủ bộ ({', '.join(lech)})")
            if huong == "moi_bo" and all(goc[k] for k in ks) and not set.intersection(*(goc[k] for k in ks)):
                loi.append(f"Sơ đồ {ma}, bộ {b}: các chi tiết không cùng một chiều")
            cat[c] += lop.get(ma, 0)
        if gh.max_bo is not None and len(bo) > gh.max_bo:
            loi.append(f"Sơ đồ {ma}: {len(bo)} bộ, quá {gh.max_bo} bộ")
        dai = max(x for v in hinh for x, _ in v)
        if gh.dai_ban_mm is not None and dai > gh.dai_ban_mm + SAI_SO:
            loi.append(f"Sơ đồ {ma}: dài {dai:.2f} mm, quá bàn cắt {gh.dai_ban_mm:g} mm")
        for i, j in cap_chong(hinh):
            loi.append(f"Sơ đồ {ma}: {ds[i]['piece_id']} (bộ {ds[i]['set_id']}) chồng lên {ds[j]['piece_id']} (bộ {ds[j]['set_id']})")
    for co in sorted(don.dat.keys() | cat.keys()):
        if cat[co] != don.dat.get(co, 0):
            loi.append(f"Cỡ {co}: cắt {cat[co]} sản phẩm, đơn đặt {don.dat.get(co, 0)}")
    return loi


def main(argv: list[str] | None = None) -> int:
    from chung_ket.chi_tieu import bang, tinh

    a = argparse.ArgumentParser(description="Kiểm file kết quả và in 8 chỉ tiêu")
    a.add_argument("de", type=Path)
    a.add_argument("ket_qua", type=Path)
    a.add_argument("--huong", choices=list(HUONG), default="moi_bo")
    a.add_argument("--max-lop", type=int)
    a.add_argument("--max-bo", type=int)
    a.add_argument("--dai-ban", type=float, help="mm")
    t = a.parse_args(argv)
    don, kq = doc(t.de), json.loads(t.ket_qua.read_text(encoding="utf-8"))
    loi = kiem(don, kq, t.huong, GioiHan(t.max_lop, t.max_bo, t.dai_ban))
    print("\n".join(loi) if loi else "HỢP LỆ")
    if not loi:
        print(bang(tinh(don, kq)))
    return 1 if loi else 0


if __name__ == "__main__":
    sys.exit(main())
