"""Chiều dài L cố định: chọn mỗi cỡ bao nhiêu bộ để phủ L nhiều nhất, rồi xếp thật.

Đơn vào như src/so_do.py, bắt buộc có `max_L`; `sets` của mỗi cỡ là số bộ còn cần, tức nhiều nhất được xếp vào bản vẽ này.
Vì sao phải trộn cỡ: số bộ là số nguyên, nên một cỡ duy nhất thường thừa một khúc không đủ thêm một bộ.

Cách tìm: nhị phân theo tổng diện tích. `lo` là diện tích đã xếp lọt, `hi` là mức coi như không lọt. Mỗi bước chọn cách
trộn có diện tích gần giữa hai mức rồi xếp thật, nên cần khoảng log2(số cách trộn) lần xếp. Vài lần đầu thử từng cỡ xếp
riêng: khối một cỡ dễ xếp khít nhất, và có khi vừa đúng L sẵn.
ponytail: một lần xếp không lọt chưa chứng minh là không thể lọt; tăng `moi_lan` nếu cần chắc hơn.

Ví dụ: uv run python -m src.day_l don.json ra.json --time 60
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import time
from pathlib import Path
from typing import Any

from src.so_do import giai

GIOI_HAN = 200_000  # số cách trộn liệt kê nhiều nhất


def dien_tich_bo(co: dict[str, Any]) -> float:
    """Diện tích một bộ của một cỡ (mm2).

    >>> dien_tich_bo({"pieces": [{"quantity": 2, "vertices": [[0, 0], [10, 0], [10, 5], [0, 5]]}]})
    100.0
    """
    tong = 0.0
    for m in co["pieces"]:
        if "vertices" in m:
            v = m["vertices"]
            dt = abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(v, v[1:] + v[:1]))) / 2
        else:
            dt = math.pi * m["radius"] ** 2
        tong += dt * m["quantity"]
    return tong


def cach_tron(dt: list[float], tran: list[int], S: float) -> list[tuple[float, tuple[int, ...]]]:
    """Mọi cách trộn có diện tích dương và không quá S, xếp tăng dần; ValueError nếu quá nhiều.

    >>> cach_tron([2.0, 3.0], [2, 1], 5.0)
    [(2.0, (1, 0)), (3.0, (0, 1)), (4.0, (2, 0)), (5.0, (1, 1))]
    """
    day = [range(min(t, int(S // a)) + 1) for a, t in zip(dt, tran)]
    if math.prod(len(d) for d in day) > GIOI_HAN * 50:
        raise ValueError("quá nhiều cỡ hoặc quá nhiều bộ để liệt kê")
    ra = [(s, v) for v in itertools.product(*day) if 0 < (s := sum(n * a for n, a in zip(v, dt))) <= S]
    return sorted(ra)


def co_rieng(v: tuple[int, ...]) -> int:
    """Chỉ số của cỡ duy nhất có mặt trong cách trộn v; -1 nếu v có nhiều cỡ.

    >>> co_rieng((0, 7, 0)), co_rieng((1, 7, 0))
    (1, -1)
    """
    co = [i for i, n in enumerate(v) if n]
    return co[0] if len(co) == 1 else -1


def lap_day(don: dict[str, Any], time_s: float = 60.0, moi_lan: float = 20.0, threads: int = 0, seed: int = 1,
            nest: str | None = None, extra: list[str] | None = None) -> dict[str, Any]:
    """Bản vẽ phủ L nhiều nhất tìm được, thêm khóa `bo`, `phu_L` (diện tích / (max_L x W)) và `nhat_ky`."""
    L, W = don.get("max_L"), don["W"]
    if not L or L <= 0:
        raise ValueError("cần max_L > 0")
    het = time.monotonic() + time_s
    ten, tran = [c["size"] for c in don["sizes"]], [c["sets"] for c in don["sizes"]]
    dt = [dien_tich_bo(c) for c in don["sizes"]]
    cac = cach_tron(dt, tran, L * W)
    tot: dict[str, Any] | None = None
    lo, hi, muc, nk = 0.0, L * W, 0.82 * L * W, []
    da_thu: set[tuple[int, ...]] = set()
    rieng = set(range(len(dt)))  # các cỡ chưa thử xếp riêng
    while het - time.monotonic() > 1.0:
        con = [c for c in cac if lo < c[0] < hi and c[1] not in da_thu]
        if not con:
            break
        # Có mốc độ phủ rồi thì thử cỡ xếp riêng nào sẽ hơn bản đang có và nằm sát mức đạt được.
        mot = [c for c in con if lo and c[0] <= 1.004 * muc and co_rieng(c[1]) in rieng]
        s, v = max(mot) if mot else min(con, key=lambda c: (abs(c[0] - muc), c[1]))
        rieng.discard(co_rieng(v))
        da_thu.add(v)
        thu = {**don, "sizes": [{**c, "sets": n} for c, n in zip(don["sizes"], v) if n]}
        kq = giai(thu, min(moi_lan, het - time.monotonic()), threads, seed + len(nk), extra, nest)
        nk.append({"bo": dict(zip(ten, v)), "dai": kq["length"], "lot": kq["length"] <= L})
        if kq["length"] <= L:
            lo, tot = s, {**kq, "bo": dict(zip(ten, v)), "phu_L": s / (L * W)}
        elif not mot:  # một cỡ không lọt không nói gì về cách trộn khác cùng diện tích
            hi = s
        # Độ phủ vừa đạt cho biết L chứa được khoảng bao nhiêu; ra ngoài (lo, hi) thì lấy điểm giữa.
        # Chưa có bản nào lọt thì lùi thêm 2% sau mỗi lần hụt, để không hụt mãi sát mép L.
        muc = kq["density"] * L * W * (1.0 if tot else 0.98 ** len(nk))
        if not lo < muc < hi:
            muc = (lo + hi) / 2 if lo else 0.97 * hi
    if tot is None:
        raise RuntimeError("chưa xếp lọt cách nào trong thời gian cho phép")
    return {**tot, "nhat_ky": nk}


def main() -> int:
    """Đọc đơn, lấp đầy L, ghi kết quả."""
    ap = argparse.ArgumentParser(description="Chọn số bộ từng cỡ để phủ đầy chiều dài L cố định")
    ap.add_argument("don")
    ap.add_argument("ra")
    ap.add_argument("--time", type=float, default=60.0)
    ap.add_argument("--moi-lan", type=float, default=20.0, help="giây cho mỗi lần xếp thử")
    ap.add_argument("--threads", type=int, default=0)
    a = ap.parse_args()
    kq = lap_day(json.loads(Path(a.don).read_text(encoding="utf-8-sig")), a.time, a.moi_lan, a.threads)
    Path(a.ra).write_text(json.dumps(kq, ensure_ascii=False), encoding="utf-8")
    print(f"{kq['bo']}: dài {kq['length']:.0f} mm, phủ {100 * kq['phu_L']:.2f}% của L, {len(kq['nhat_ky'])} lần xếp")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
