"""Chia lớp vải cho từng cuộn: cuộn nào trải sơ đồ nào mấy lớp, để đầu cuộn thừa ít nhất.

Mỗi lớp lấy trọn từ một cuộn (không nối vải), nên một bộ luôn cùng tông màu. Đầu cuộn đủ dài cho một sơ đồ ngắn thì gợi ý luôn
sơ đồ đó, vì phần này còn cắt được hàng tái đơn hoặc hàng thay lỗi.
"""
from __future__ import annotations

from typing import Any, Sequence

from ke_hoach.don import LoiDon

try:
    from ortools.sat.python import cp_model
except ImportError:  # không có OR-Tools thì dùng cách xếp lần lượt
    cp_model = None

CM = 10  # tính bằng cm cho gọn số nguyên; chiều dài sơ đồ làm tròn lên, cuộn làm tròn xuống


def _lan_luot(dai: Sequence[int], lop: Sequence[int], cuon: Sequence[int]) -> list[list[int]] | None:
    """Sơ đồ dài trước, cuộn nào vừa khít nhất thì dùng. None nếu không đủ vải."""
    con, x = list(cuon), [[0] * len(dai) for _ in cuon]
    for j in sorted(range(len(dai)), key=lambda j: -dai[j]):
        for _ in range(lop[j]):
            vua = [r for r in range(len(con)) if con[r] >= dai[j]]
            if not vua:
                return None
            r = min(vua, key=lambda r: (con[r] == cuon[r], con[r]))
            con[r] -= dai[j]
            x[r][j] += 1
    return x


def chia(so_do: Sequence[dict[str, Any]], cuon_m: Sequence[tuple[str, float]], ngan: Sequence[tuple[str, float]] = (),
         dau_ban_mm: float = 0.0, giay: float = 8.0) -> dict[str, Any]:
    """`so_do`: [{stt, dai_mm, tong_lop}]; `cuon_m`: [(tên cuộn, mét)]; `ngan`: [(tên sơ đồ ngắn, mm)] để gợi ý cho đầu cuộn.

    Mục tiêu: dùng ít mét cuộn nhất (cuộn chưa mở trả lại kho nguyên), rồi dồn phần thừa vào ít cuộn nhất.
    """
    dai = [int(-(-(s["dai_mm"] + dau_ban_mm) // CM)) for s in so_do]
    lop = [int(s["tong_lop"]) for s in so_do]
    cuon = [int(m * 1000 // CM) for _, m in cuon_m]
    can = sum(d * p for d, p in zip(dai, lop))
    if sum(cuon) < can:
        raise LoiDon(f"Tổng các cuộn chỉ có {sum(cuon) / 100:.1f} m, kế hoạch cần {can / 100:.1f} m.".replace(".", ",", 2))
    x = _lan_luot(dai, lop, cuon)
    toi_uu = False
    if cp_model:
        m = cp_model.CpModel()
        n, k = len(cuon), len(dai)
        v = [[m.new_int_var(0, min(lop[j], cuon[r] // dai[j]), "") for j in range(k)] for r in range(n)]
        mo = [m.new_bool_var("") for _ in range(n)]
        for j in range(k):
            m.add(sum(v[r][j] for r in range(n)) == lop[j])
        for r in range(n):
            m.add(sum(dai[j] * v[r][j] for j in range(k)) <= cuon[r] * mo[r])
            if x:
                m.add_hint(mo[r], any(x[r]))
                for j in range(k):
                    m.add_hint(v[r][j], x[r][j])
        # phần thừa của cuộn đã mở = mét cuộn đã mở − mét cần (hằng số); thêm số sơ đồ khác nhau trên một cuộn cho dễ trải
        khac = [[m.new_bool_var("") for _ in range(k)] for _ in range(n)]
        for r in range(n):
            for j in range(k):
                m.add(v[r][j] <= lop[j] * khac[r][j])
        m.minimize(sum(c * 10 * o for c, o in zip(cuon, mo)) + 50 * sum(sum(q) for q in khac))
        s = cp_model.CpSolver()
        s.parameters.max_time_in_seconds = giay
        tt = s.solve(m)
        if tt in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            x, toi_uu = [[s.value(v[r][j]) for j in range(k)] for r in range(n)], tt == cp_model.OPTIMAL
        elif tt == cp_model.INFEASIBLE:
            x = None
    if x is None:
        raise LoiDon("Tổng số mét đủ nhưng không chia được trọn lớp cho các cuộn này. Thử thêm một cuộn, hoặc giảm chiều dài bàn để sơ đồ ngắn hơn.")
    ra, thua = [], 0
    for (ten, met), c, d in zip(cuon_m, cuon, x):
        con = c - sum(a * b for a, b in zip(dai, d))
        if any(d):
            thua += con
        hop = max(((t, mm) for t, mm in ngan if mm + dau_ban_mm <= con * CM), key=lambda q: q[1], default=None) if any(d) else None
        ra.append({"ten": ten, "met": met, "dung": any(d), "lop": {str(s["stt"]): n for s, n in zip(so_do, d) if n},
                   "con_m": round(con / 100, 2), "goi_y": hop[0] if hop else None})
    return {"cuon": ra, "dau_cuon_m": round(thua / 100, 2), "mo": sum(c["dung"] for c in ra), "can_m": round(can / 100, 2), "toi_uu": toi_uu}


def doc_cuon(vao: Any) -> list[tuple[str, float]]:
    """Kiểm danh sách cuộn từ trang web: [{"ten", "met"}]."""
    if not isinstance(vao, list) or not 1 <= len(vao) <= 200:
        raise LoiDon("Nhập từ 1 đến 200 cuộn vải")
    ra = []
    for i, c in enumerate(vao, 1):
        met = c.get("met") if isinstance(c, dict) else None
        if isinstance(met, bool) or not isinstance(met, (int, float)) or not 0.5 <= met <= 2000:
            raise LoiDon(f"Cuộn thứ {i}: chiều dài phải từ 0,5 đến 2.000 m")
        ra.append((str(c.get("ten") or f"Cuộn {i}")[:30], float(met)))
    return ra
