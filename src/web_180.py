"""Tránh lỗi "song song" của trang chấm thử: hai mảnh xoay lệch đúng 180° nằm cạnh nhau bị báo chạm oan.

Khi hai cạnh song song, trang chấm không đo khoảng cách mà chỉ xem chúng có nằm chung một khung chữ nhật
không (xem document/KET_QUA_THU_WEB_CHECKER.md của nhánh phuong-an-moi). Một lỗi là cả bài còn 0 bộ.
Cách tránh: xoay thêm một góc cực nhỏ (đỉnh dời vài phần trăm nghìn mm) cho một mảnh trong cặp, khe thật
vẫn trên 1 mm. Ý tưởng lấy từ `fix_web_parallel_edges` của nhánh mr2-improve; ở đây làm trên tọa độ sắp
ghi ra file nên áp dụng cho cả nghiệm C++ lẫn Python.
"""
from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

GAP_SAU = 1.00003      # khe tối thiểu sau khi xoay thêm (đề: 1 mm, sai số checker 1e-6)
GAP_KIEM = 1.00002     # khe dùng khi verifier của đội kiểm lại lần cuối
DOI = (2.5e-5, 4e-5, 6e-5, 1e-4)  # đỉnh xa nhất dời bao nhiêu mm
KEO = 1e-5             # lệch dưới mức này thì web kéo mảnh về đúng 0/90/180/270° (hàm `rs` của trang)
GIAY = 1.5             # hết giờ này thì dừng, giữ những gì đã sửa


def _canh(p: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return p, np.roll(p, -1, axis=0)


def cap_loi(a: np.ndarray, b: np.ndarray) -> bool:
    """True nếu trang chấm báo oan cặp đa giác (a, b): có hai cạnh song song dính chung khung chữ nhật."""
    a0, a1 = _canh(a)
    b0, b1 = _canh(b)
    lo_a, hi_a, lo_b, hi_b = np.minimum(a0, a1), np.maximum(a0, a1), np.minimum(b0, b1), np.maximum(b0, b1)
    ka = ((hi_a >= lo_b.min(0) - 2e-5) & (lo_a <= hi_b.max(0) + 2e-5)).all(1)
    kb = ((hi_b >= lo_a.min(0) - 2e-5) & (lo_b <= hi_a.max(0) + 2e-5)).all(1)
    if not ka.any() or not kb.any():
        return False
    a0, a1, lo_a, hi_a = a0[ka, None], a1[ka, None], lo_a[ka, None], hi_a[ka, None]
    b0, b1, lo_b, hi_b = b0[None, kb], b1[None, kb], lo_b[None, kb], hi_b[None, kb]
    da, db = a1 - a0, b1 - b0
    # web dùng ngưỡng 1e-12 trên đỉnh dựng lại từ góc xoay; đỉnh ghi ra đã làm tròn 1e-10 nên phải chừa theo độ dài cạnh
    ngang = np.abs(da[..., 0] * db[..., 1] - da[..., 1] * db[..., 0])
    song_song = ngang <= 1e-9 + 4e-10 * (np.abs(da).sum(-1) + np.abs(db).sum(-1))
    if not song_song.any():
        return False
    lo, hi = np.maximum(lo_a, lo_b) - 2e-9, np.minimum(hi_a, hi_b) + 2e-9
    chung = np.zeros(song_song.shape, bool)
    for q in (a0, a1, b0, b1):
        chung |= ((q >= lo) & (q <= hi)).all(-1)
    return bool((song_song & chung).any())


def _diem_doan(p: np.ndarray, q: np.ndarray) -> float:
    """Khoảng cách nhỏ nhất từ các đỉnh p tới các cạnh của đa giác q."""
    q0, q1 = _canh(q)
    d = q1 - q0
    w = p[:, None] - q0[None]
    t = np.clip((w * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-300), 0.0, 1.0)
    r = w - t[..., None] * d
    return math.sqrt(float((r * r).sum(-1).min()))


def _khe(a: np.ndarray, b: np.ndarray, ra: float, rb: float) -> float:
    """Khe giữa hai mảnh vốn đã rời nhau; hình tròn cho bằng tâm (1 điểm) và bán kính."""
    if len(a) == 1 and len(b) == 1:
        return math.dist(a[0], b[0]) - ra - rb
    if len(a) == 1:
        return _diem_doan(a, b) - ra
    if len(b) == 1:
        return _diem_doan(b, a) - rb
    return min(_diem_doan(a, b), _diem_doan(b, a))


def _web_thay(goc: np.ndarray, q: np.ndarray) -> tuple[np.ndarray, float]:
    """(Đa giác như web nhìn thấy, độ lệch so với hướng trục gần nhất). Lệch dưới KEO thì web dùng hướng trục."""
    v = goc - goc[0]
    lech, gan = math.inf, q
    for x, y in ((v[:, 0], v[:, 1]), (-v[:, 1], v[:, 0]), (-v[:, 0], -v[:, 1]), (v[:, 1], -v[:, 0])):
        t = np.column_stack((x, y)) + q[0]
        d = float(np.abs(t - q).max())
        if d < lech:
            lech, gan = d, t
    return (gan if lech < 1.1 * KEO else q), lech


def _goc(inp: dict[str, Any], placements: list[dict[str, Any]]) -> list[np.ndarray | None]:
    g = {str(p["id"]): np.array(p["vertices"], float) for p in inp["pieces"] if "vertices" in p}
    return [g.get(str(p["piece_id"])) for p in placements]


def _nap(inp: dict[str, Any], placements: list[dict[str, Any]]) -> tuple[list[np.ndarray], np.ndarray, np.ndarray, np.ndarray]:
    ban_kinh = {str(p["id"]): float(p.get("radius") or (p.get("diameter") or 0.0) / 2) for p in inp["pieces"]}
    pts = [np.array(p["vertices"] if "vertices" in p else [p["center"]], float) for p in placements]
    r = np.array([ban_kinh[str(p["piece_id"])] if "vertices" not in p else 0.0 for p in placements])
    lo = np.array([q.min(0) for q in pts]).reshape(-1, 2) - r[:, None]
    hi = np.array([q.max(0) for q in pts]).reshape(-1, 2) + r[:, None]
    return pts, r, lo, hi


def dem_loi(inp: dict[str, Any], placements: list[dict[str, Any]]) -> int:
    """Số cặp mảnh sẽ bị trang chấm báo oan."""
    pts, _, lo, hi = _nap(inp, placements)
    pts = [p if g is None else _web_thay(g, p)[0] for g, p in zip(_goc(inp, placements), pts)]
    n = 0
    for i in range(len(pts)):
        if len(pts[i]) > 1:
            gan = np.flatnonzero(((lo[i + 1:] <= hi[i] + 1e-4) & (hi[i + 1:] >= lo[i] - 1e-4)).all(1)) + i + 1
            n += sum(len(pts[j]) > 1 and cap_loi(pts[i], pts[j]) for j in gan)
    return n


def sua(inp: dict[str, Any], placements: list[dict[str, Any]], giay: float = GIAY) -> tuple[list[dict[str, Any]], int, int]:
    """Trả về (placements mới, số mảnh đã xoay thêm, số mảnh chưa sửa được). Không đổi danh sách đầu vào."""
    het = time.monotonic() + giay
    L, W = float(inp.get("L", 6000)), float(inp.get("W", 1500))
    if not placements:
        return placements, 0, 0
    pts, r, lo, hi = _nap(inp, placements)
    goc = _goc(inp, placements)
    web = [p if g is None else _web_thay(g, p)[0] for g, p in zip(goc, pts)]
    out, da_sua, con = list(placements), 0, 0

    def gan(i: int, khe: float) -> np.ndarray:
        k = np.flatnonzero(((lo <= hi[i] + khe) & (hi >= lo[i] - khe)).all(1))
        return k[k != i]

    def dinh_loi(q: np.ndarray, ke: np.ndarray) -> bool:
        return any(goc[j] is not None and cap_loi(q, web[j]) for j in ke)

    for i in range(len(pts)):
        if goc[i] is None or not dinh_loi(web[i], gan(i, 1e-4)):
            continue
        if time.monotonic() > het:
            con += 1
            continue
        ke = gan(i, 1.01)
        tam = (lo[i] + hi[i]) / 2
        v = pts[i] - tam
        R = float(np.hypot(v[:, 0], v[:, 1]).max())
        for d in (s * k / R for k in DOI for s in (1, -1)):
            c, s = math.cos(d), math.sin(d)
            q = np.column_stack((v[:, 0] * c - v[:, 1] * s, v[:, 0] * s + v[:, 1] * c)) + tam
            q += np.maximum(0.0, -q.min(0)) - np.maximum(0.0, q.max(0) - (L, W))  # thò ra mép thì dời vào
            q = np.round(q, 10)
            if (q.min(0) < 0).any() or (q.max(0) > (L, W)).any() or _web_thay(goc[i], q)[1] < 1.2 * KEO or dinh_loi(q, ke):
                continue
            if all(_khe(q, pts[j], 0.0, r[j]) >= GAP_SAU for j in ke):
                pts[i], web[i], lo[i], hi[i] = q, q, q.min(0), q.max(0)
                out[i] = {**placements[i], "vertices": q.tolist()}
                da_sua += 1
                break
        else:
            con += 1
    return out, da_sua, con
