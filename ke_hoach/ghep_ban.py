"""Ghép xuất phát (KH_GHEP): dựng bản xếp thô của sơ đồ mới từ các bản đã xếp, cho lõi ép tiếp bằng --load-start.

File thô của lõi: "số lần lặp, chiều dài", rồi mỗi mảnh một dòng "loại góc x y". "Loại" là số thứ tự kiểu mảnh trong
đề của riêng sơ đồ đó (cỡ có mặt, rồi mảnh; moi_bo thì mảnh không tròn chiếm hai loại: xuôi, ngược), nên ở đây đổi
thành (cỡ, mảnh, ngược) rồi mới ghép.
"""
from __future__ import annotations

from typing import Any

Vec = tuple[int, ...]
Ban = tuple[float, list[tuple[int, int, int, str, float, str]]]  # (chiều dài, [(cỡ, mảnh, ngược, góc, x, y)])
KHE_TIM = 1.00015  # khe lõi dùng khi tìm kiếm (layout.hpp: kGap)


def bang_loai(v: Vec, sizes: list[dict[str, Any]], huong: str) -> list[tuple[int, int, int]]:
    """Loại thứ i trong đề của sơ đồ v là (cỡ, mảnh, ngược) nào; theo đúng thứ tự của load_order trong so_do.cpp."""
    ra: list[tuple[int, int, int]] = []
    for s, (co, n) in enumerate(zip(sizes, v)):
        if n:
            for j, p in enumerate(co["pieces"]):
                ra.append((s, j, 0))
                if huong == "moi_bo" and "radius" not in p:
                    ra.append((s, j, 1))
    return ra


def doc(chu: str, loai: list[tuple[int, int, int]]) -> Ban:
    """Đọc file thô của lõi."""
    dong = chu.split("\n")
    manh = []
    for d in dong[1:]:
        if d:
            t, th, x, y = d.split()
            manh.append((*loai[int(t)], th, float(x), y))
    return float(dong[0].split()[1]), manh


def viet(ban: Ban, loai: list[tuple[int, int, int]]) -> str:
    """Ghi lại thành file thô theo số loại của đề mới."""
    so = {k: i for i, k in enumerate(loai)}
    return f"1 {ban[0]!r}\n" + "".join(f"{so[s, j, n]} {th} {x!r} {y}\n" for s, j, n, th, x, y in ban[1])


def noi(cac: list[Ban]) -> Ban:
    """Nối đuôi các bản, cách nhau đúng khe tìm kiếm."""
    manh, dau = [], 0.0
    for dai, ds in cac:
        manh += [(s, j, n, th, x + dau, y) for s, j, n, th, x, y in ds]
        dau += dai + KHE_TIM
    return dau - KHE_TIM, manh


def bot_bo(ban: Ban, s: int, pieces: list[dict[str, Any]]) -> Ban:
    """Bỏ một bộ cỡ s: mỗi mảnh lấy đúng số lượng, cùng một chiều (chiều đang nhiều bộ hơn), ưu tiên mảnh bên phải."""
    dem = [sum(1 for m in ban[1] if m[0] == s and m[1] == 0 and m[2] == n) for n in (0, 1)]
    nguoc = int(dem[1] > dem[0])
    con = {j: int(p["quantity"]) for j, p in enumerate(pieces)}
    bo = set()
    for i in sorted(range(len(ban[1])), key=lambda i: -ban[1][i][4]):
        c, j, n = ban[1][i][:3]
        if c == s and con[j] and (n == nguoc or "radius" in pieces[j]):
            bo.add(i)
            con[j] -= 1
    if any(con.values()):
        raise ValueError("không bỏ được trọn một bộ")
    return ban[0], [m for i, m in enumerate(ban[1]) if i not in bo]


def ghep_tot_nhat(v: Vec, kho: dict[Vec, Ban], sizes: list[dict[str, Any]]) -> Ban | None:
    """Bản xuất phát ngắn nhất cho sơ đồ v: nối 2–3 bản đã có, hoặc bản hơn đúng một bộ rồi bỏ bộ đó."""
    def tru(a: Vec, b: Vec) -> Vec | None:
        r = tuple(x - y for x, y in zip(a, b))
        return r if min(r) >= 0 else None

    hai: dict[Vec, tuple[float, list[Vec]]] = {u: (b[0], [u]) for u, b in kho.items() if tru(v, u)}
    tot: tuple[float, list[Vec]] | None = None
    for a, (da, _) in list(hai.items()):
        con = tru(v, a)
        if not any(con):
            continue
        if con in kho:
            d = da + KHE_TIM + kho[con][0]
            if tot is None or d < tot[0]:
                tot = d, [a, con]
        for b, (db, _) in hai.items():
            c = tru(con, b)
            if c and any(c) and c in kho:
                d = da + db + kho[c][0] + 2 * KHE_TIM
                if tot is None or d < tot[0]:
                    tot = d, [a, b, c]
    hon: tuple[float, Vec, int] | None = None
    for s in range(len(v)):
        u = tuple(n + (i == s) for i, n in enumerate(v))
        if v[s] and u in kho and (hon is None or kho[u][0] < hon[0]):
            hon = kho[u][0], u, s
    if hon and (tot is None or hon[0] <= tot[0]):
        return bot_bo(kho[hon[1]], hon[2], sizes[hon[2]]["pieces"])
    return noi([kho[u] for u in tot[1]]) if tot else None
