"""Khe tùy chỉnh (≥ 1 mm) cho mọi solver mà không cần sửa solver.

Cách làm: với khe g, đặt d = (g − 1) / 2.
1. Phình mỗi đa giác ra ngoài d (dời từng cạnh ra ngoài d, đỉnh mới = giao hai cạnh đã dời, nên giữ
   nguyên số đỉnh và thứ tự đỉnh); hình tròn tăng bán kính d. Tấm vải nới thành (L + 2d) × (W + 2d).
2. Solver xếp bài đã phình với khe 1 mm như bình thường.
3. Lấy phép xoay + dời của từng mảnh phình, áp lên đỉnh gốc, rồi dời (−d, −d) về tấm vải thật.

Vì mảnh phình chứa trọn mọi điểm cách mảnh gốc ≤ d, hai mảnh gốc cách nhau ≥ 1 + 2d = g và mảnh gốc nằm
trong [0, L] × [0, W]. Kết quả cuối vẫn được verifier kiểm lại ở khe g (xem analyze.py).

Chạy thử: uv run python web/khe.py
"""
from __future__ import annotations

import copy
import math
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.verifier import PieceType, fit_rigid  # noqa: E402

MITER_MAX = 100.0  # đỉnh nhọn gần 0°: giới hạn độ dài đẩy ra (lần d) để khỏi tràn số


def phinh_da_giac(pts: list[list[float]], d: float) -> list[list[float]]:
    """Phình đa giác ra ngoài d mm, giữ nguyên số đỉnh và thứ tự đỉnh."""
    n = len(pts)
    a2 = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    s = 1.0 if a2 > 0 else -1.0  # ngược chiều kim đồng hồ: pháp tuyến ngoài của cạnh (dx, dy) là (dy, −dx)
    normals: list[tuple[float, float] | None] = []
    for i in range(n):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        normals.append((s * dy / ln, -s * dx / ln) if ln > 1e-12 else None)
    if all(v is None for v in normals):
        return [list(map(float, p)) for p in pts]
    for i in range(n):  # cạnh dài 0: mượn pháp tuyến của cạnh khác 0 liền trước
        j = i
        while normals[j] is None:
            j = (j - 1) % n
        normals[i] = normals[j]
    out = []
    for i in range(n):
        n1, n2 = normals[i - 1], normals[i]  # cạnh đi vào và cạnh đi ra khỏi đỉnh i
        c = 1.0 + n1[0] * n2[0] + n1[1] * n2[1]
        if c * MITER_MAX * MITER_MAX < 2.0:  # gần quay đầu 180°: đẩy theo hướng cạnh đi vào
            (x0, y0), (x1, y1) = pts[i - 1], pts[i]
            ln = math.hypot(x1 - x0, y1 - y0) or 1.0
            mx, my = (x1 - x0) / ln * d * MITER_MAX, (y1 - y0) / ln * d * MITER_MAX
        else:
            mx, my = (n1[0] + n2[0]) / c * d, (n1[1] + n2[1]) / c * d
        out.append([pts[i][0] + mx, pts[i][1] + my])
    return out


def phinh_de(inp: dict[str, Any], d: float) -> dict[str, Any]:
    """Trả về bản sao của đề với mọi mảnh phình thêm d mm và tấm vải nới thêm 2d mỗi chiều."""
    out = copy.deepcopy(inp)
    out["L"] = float(inp["L"]) + 2 * d
    out["W"] = float(inp["W"]) + 2 * d
    for p in out["pieces"]:
        if "vertices" in p:
            p["vertices"] = phinh_da_giac(p["vertices"], d)
        else:
            p["radius"] = float(p["radius"]) + d
    return out


def doi_nguoc(inp_goc: dict[str, Any], inp_phinh: dict[str, Any], out_phinh: dict[str, Any],
              d: float) -> dict[str, Any]:
    """Đổi lời giải của đề đã phình về lời giải của đề gốc (đỉnh gốc, tọa độ trên tấm vải thật)."""
    goc = {p["id"]: p for p in inp_goc["pieces"]}
    phinh = {p["id"]: PieceType(p["id"], p["quantity"], pts=[(float(x), float(y)) for x, y in p["vertices"]])
             for p in inp_phinh["pieces"] if "vertices" in p}
    res = []
    for pl in out_phinh.get("placements", []):
        pid = pl["piece_id"]
        item = {"set_id": pl["set_id"], "piece_id": pid}
        if "center" in pl:
            item["center"] = [float(pl["center"][0]) - d, float(pl["center"][1]) - d]
        else:
            t = phinh[pid]
            q = [(float(x), float(y)) for x, y in pl["vertices"]]
            _, _, ang = fit_rigid(t, q)
            c, s = math.cos(ang), math.sin(ang)
            qmx, qmy = sum(x for x, _ in q) / len(q), sum(y for _, y in q) / len(q)
            mx, my = t.mean
            tx, ty = qmx - (c * mx - s * my) - d, qmy - (s * mx + c * my) - d
            item["vertices"] = [[c * x - s * y + tx, s * x + c * y + ty] for x, y in goc[pid]["vertices"]]
        res.append(item)
    return {"placements": res}


if __name__ == "__main__":
    from src.verifier import point_seg_d2

    # hình vuông ngược chiều kim đồng hồ: góc (1, 0) phình 0,5 -> (1,5; −0,5)
    print(phinh_da_giac([[0, 0], [1, 0], [1, 1], [0, 1]], 0.5))
    # chữ L (có đỉnh lõm), viết theo chiều kim đồng hồ: mọi đỉnh mới cách đa giác gốc ≥ d
    L_shape = [[0, 0], [0, 30], [10, 30], [10, 10], [30, 10], [30, 0]]
    big = phinh_da_giac(L_shape, 2.0)
    dmin = min(math.sqrt(min(point_seg_d2(x, y, *L_shape[i], *L_shape[(i + 1) % 6]) for i in range(6)))
               for x, y in big)
    print(big, f"khoảng cách nhỏ nhất tới đa giác gốc = {dmin:.6f} (phải ≥ 2)")
