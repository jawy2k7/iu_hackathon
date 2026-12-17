"""MR1: Xếp nhiều tấm vải khác cỡ cho cùng một bộ rập (không sửa src/verifier.py).

Cài đặt đầy đủ:
  - area_bound_multi: cận trên N4 có tính khe cắt g cho cả chế độ tách và không tách.
  - verify_multi: hàm bọc kiểm định đa tấm (mục 2.7), gọi trực tiếp src/verifier.py
    từng tấm + kiểm đủ bộ toàn cục (không sửa src/verifier.py).
  - Bước A: mốc không tách, gom nhóm tấm cùng cỡ (N3), xử lý bẫy W > L, chia giờ theo diện tích (Q2).
  - Bước B: lấp chỗ dư có điều phối (ResidualPacker vector chính xác với preload, biên 1.0005 mm).
  - Bước C: gán set_id tối thiểu số bộ bị tách và loại bỏ mảnh thừa không đủ bộ.
"""
from __future__ import annotations

import copy
import json
import math
import os
import platform
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Any

import numpy as np
from shapely import contains_xy as _shp_contains_xy, dwithin as _shp_dwithin, prepare as _shp_prepare
from shapely.geometry import Point, Polygon

GAP_DEFAULT = 1.0
GAP_INTERNAL = 1.00065  # biên nội bộ cho mảnh Bước B/D (dư cả 1.0005 mm, tuyệt đối 0 lỗi làm tròn)
EPS_DEFAULT = 1e-6


def _verify_single_fallback(
    inp: dict[str, Any],
    out: dict[str, Any],
    gap: float = GAP_DEFAULT,
    eps: float = EPS_DEFAULT,
) -> dict[str, Any]:
    """Verifier dự phòng độc lập (Shapely + Procrustes) khi chạy tách rời ngoài repo chứa src/verifier.py."""
    L = float(inp["L"])
    W = float(inp["W"])
    spec_map = {sp["id"]: sp for sp in inp["pieces"]}
    placements = out.get("placements", [])
    errors: list[dict[str, Any]] = []
    geoms: list[tuple[bool, Polygon | None, float, float, float, tuple[float, float, float, float], int]] = []

    for idx, p in enumerate(placements):
        pid = p.get("piece_id")
        if pid not in spec_map:
            errors.append({"code": "unknown_piece", "message": f"placement {idx}: piece_id '{pid}' không tồn tại"})
            continue
        sp = spec_map[pid]
        if "radius" in sp:
            c = p.get("center")
            if not isinstance(c, list) or len(c) != 2:
                errors.append({"code": "format", "message": f"placement {idx}: thiếu center"})
                continue
            cx, cy = float(c[0]), float(c[1])
            r = float(sp["radius"])
            bb = (cx - r, cy - r, cx + r, cy + r)
            if bb[0] < -eps or bb[1] < -eps or bb[2] > L + eps or bb[3] > W + eps:
                errors.append({"code": "outside", "message": f"placement {idx}: ra ngoài biên vải"})
            geoms.append((True, None, cx, cy, r, bb, idx))
        else:
            v = p.get("vertices")
            orig = sp["vertices"]
            if not isinstance(v, list) or len(v) != len(orig):
                errors.append({"code": "vertex_count", "message": f"placement {idx}: sai số đỉnh"})
                continue
            # Khớp cứng Procrustes (chỉ xoay + dời, không lật)
            m = len(orig)
            ox = sum(float(q[0]) for q in orig) / m
            oy = sum(float(q[1]) for q in orig) / m
            vx = sum(float(q[0]) for q in v) / m
            vy = sum(float(q[1]) for q in v) / m
            re_s = sum((float(a[0]) - ox) * (float(b[0]) - vx) + (float(a[1]) - oy) * (float(b[1]) - vy) for a, b in zip(orig, v))
            im_s = sum((float(a[0]) - ox) * (float(b[1]) - vy) - (float(a[1]) - oy) * (float(b[0]) - vx) for a, b in zip(orig, v))
            th = 0.0 if (abs(re_s) + abs(im_s) < 1e-18) else math.atan2(im_s, re_s)
            ct, st = math.cos(th), math.sin(th)
            max_dev = 0.0
            fitted = []
            for a, b in zip(orig, v):
                px, py = float(a[0]) - ox, float(a[1]) - oy
                fx, fy = vx + ct * px - st * py, vy + st * px + ct * py
                fitted.append((fx, fy))
                d = math.hypot(float(b[0]) - fx, float(b[1]) - fy)
                if d > max_dev:
                    max_dev = d
            if max_dev > eps:
                errors.append({"code": "shape", "message": f"placement {idx}: lệch Procrustes {max_dev:.3g} > {eps:g}"})
                continue
            poly = Polygon(fitted)
            bb = poly.bounds
            if bb[0] < -eps or bb[1] < -eps or bb[2] > L + eps or bb[3] > W + eps:
                errors.append({"code": "outside", "message": f"placement {idx}: ra ngoài biên vải"})
            geoms.append((False, poly, 0.0, 0.0, 0.0, bb, idx))

    cap = gap + 1.0
    limit = gap - eps
    min_gap: float | None = None
    geoms.sort(key=lambda g: g[5][0])
    for i, a in enumerate(geoms):
        for b in geoms[i + 1 :]:
            if b[5][0] > a[5][2] + cap:
                break
            if b[5][1] > a[5][3] + cap or a[5][1] > b[5][3] + cap:
                continue
            if a[0] and b[0]:
                d = math.hypot(a[2] - b[2], a[3] - b[3]) - a[4] - b[4]
            elif a[0]:
                d = Point(a[2], a[3]).distance(b[1]) - a[4]
            elif b[0]:
                d = Point(b[2], b[3]).distance(a[1]) - b[4]
            else:
                d = a[1].distance(b[1])  # type: ignore[union-attr]
            if d < cap and (min_gap is None or d < min_gap):
                min_gap = d
            if d < limit:
                errors.append({"code": "gap", "message": f"placement {a[6]} và {b[6]}: cách {d:.6f} < {gap:g} mm"})

    return {"valid": len(errors) == 0, "min_gap": min_gap, "errors": errors}


def _import_team_verifier():
    """Ưu tiên nạp trực tiếp src/verifier.py của team (không sửa file gốc); dự phòng khi chạy độc lập."""
    try:
        from src.verifier import verify  # type: ignore
        return verify
    except ImportError:
        import importlib.util

        here = os.path.dirname(os.path.abspath(__file__))
        candidates = [
            os.path.abspath(os.path.join(here, "..", "verifier.py")),
            os.path.abspath(os.path.join(here, "..", "..", "src", "verifier.py")),
            os.path.abspath(os.path.join(here, "..", "..", "..", "..", "iu_hackathon", "src", "verifier.py")),
        ]
        for vpath in candidates:
            try:
                if os.path.isfile(vpath):
                    spec = importlib.util.spec_from_file_location("_team_verifier", vpath)
                    if spec is not None and spec.loader is not None:
                        mod = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(mod)
                        return mod.verify
            except (PermissionError, OSError):
                continue
        return _verify_single_fallback


_verify_single = _import_team_verifier()


# ---------------------------------------------------------------- chuẩn hóa input & cận trên N4

def normalize_sheets(inp: dict[str, Any]) -> list[dict[str, Any]]:
    """Chuẩn hóa danh sách tấm; nếu không có 'sheets' thì coi như đề gốc 1 tấm."""
    if "sheets" in inp and inp["sheets"]:
        out = []
        for idx, s in enumerate(inp["sheets"]):
            out.append({
                "id": str(s.get("id", f"S{idx + 1}")),
                "L": float(s["L"]),
                "W": float(s["W"]),
            })
        return out
    return [{"id": "S1", "L": float(inp.get("L", 6000.0)), "W": float(inp.get("W", 1500.0))}]


def piece_area(sp: dict[str, Any]) -> float:
    """Diện tích thực của 1 mảnh (hình tròn hoặc đa giác)."""
    if "radius" in sp:
        r = float(sp["radius"])
        return math.pi * r * r
    pts = sp["vertices"]
    s = 0.0
    m = len(pts)
    for i in range(m):
        x1, y1 = float(pts[i][0]), float(pts[i][1])
        x2, y2 = float(pts[(i + 1) % m][0]), float(pts[(i + 1) % m][1])
        s += x1 * y2 - x2 * y1
    return 0.5 * abs(s)


def area_bound_multi(inp: dict[str, Any], gap: float = 1.0) -> dict[str, Any]:
    """Tính cận trên N4 có tính khe cắt (mở rộng area_bound cho K tấm)."""
    sheets = normalize_sheets(inp)
    half_g = 0.5 * gap
    set_area = 0.0
    set_area_off = 0.0
    for sp in inp["pieces"]:
        q = int(sp["quantity"])
        set_area += q * piece_area(sp)
        if "radius" in sp:
            r = float(sp["radius"]) + half_g
            a_off = math.pi * r * r
        else:
            a_off = float(Polygon(sp["vertices"]).buffer(half_g, join_style=1, quad_segs=32).area)
        set_area_off += q * a_off

    if set_area_off <= 0.0:
        per_x = [0.0 for _ in sheets]
    else:
        per_x = [((s["L"] + gap) * (s["W"] + gap)) / set_area_off for s in sheets]

    return {
        "ub_split": int(math.floor(sum(per_x))),
        "ub_nosplit": sum(int(math.floor(x)) for x in per_x),
        "per_sheet_x": per_x,
        "set_area": set_area,
        "set_area_off": set_area_off,
        "total_sheet_area": sum(s["L"] * s["W"] for s in sheets),
    }


# ---------------------------------------------------------------- hàm bọc verifier đa tấm (mục 2.7)

def verify_multi(
    inp: dict[str, Any],
    out: dict[str, Any],
    gap: float = GAP_DEFAULT,
    eps: float = EPS_DEFAULT,
    split_sets: bool | None = None,
) -> dict[str, Any]:
    """Kiểm định lời giải đa tấm bằng cách bọc src/verifier.py (không sửa verifier gốc)."""
    sheets = normalize_sheets(inp)
    sheet_map = {s["id"]: s for s in sheets}
    if split_sets is None:
        split_sets = bool(inp.get("split_sets", True))

    placements = out.get("placements", []) if isinstance(out, dict) else []
    errors: list[dict[str, Any]] = []
    by_sheet: dict[str, list[dict[str, Any]]] = {s["id"]: [] for s in sheets}
    set_counts: dict[Any, Counter[str]] = defaultdict(Counter)
    set_sheets: dict[Any, set[str]] = defaultdict(set)

    piece_qty = {sp["id"]: int(sp["quantity"]) for sp in inp["pieces"]}
    set_area = sum(int(sp["quantity"]) * piece_area(sp) for sp in inp["pieces"])

    for idx, p in enumerate(placements):
        if not isinstance(p, dict):
            errors.append({"code": "format", "sheet": None, "message": f"placement {idx} không phải dict"})
            continue
        sid_sheet = p.get("sheet", sheets[0]["id"] if len(sheets) == 1 else None)
        if sid_sheet not in sheet_map:
            errors.append({"code": "unknown_sheet", "sheet": sid_sheet,
                           "message": f"placement {idx}: sheet '{sid_sheet}' không tồn tại"})
            continue
        by_sheet[sid_sheet].append(p)
        set_id = p.get("set_id")
        pid = p.get("piece_id")
        if set_id is not None and pid in piece_qty:
            set_counts[set_id][pid] += 1
            set_sheets[set_id].add(sid_sheet)

    min_gap: float | None = None
    per_sheet_reports: dict[str, dict[str, Any]] = {}
    for s in sheets:
        sid = s["id"]
        inp_k = {"L": s["L"], "W": s["W"], "pieces": inp["pieces"]}
        out_k = {"placements": by_sheet[sid]}
        rep_k = _verify_single(inp_k, out_k, gap=gap, eps=eps)
        per_sheet_reports[sid] = rep_k
        mg = rep_k.get("min_gap")
        if mg is not None and (min_gap is None or mg < min_gap):
            min_gap = mg
        for e in rep_k.get("errors", []):
            # Ở chế độ tách bộ, từng tấm riêng lẻ có thể không đủ bộ -> chỉ kiểm tra đủ bộ toàn cục
            if e.get("code") == "incomplete_set":
                continue
            errors.append({"code": e["code"], "sheet": sid, "message": f"[{sid}] {e['message']}"})

    bad_sets: set[Any] = set()
    for set_id, counts in sorted(set_counts.items(), key=lambda kv: str(kv[0])):
        wrong = [f"{pid}:{counts.get(pid, 0)}/{q}" for pid, q in piece_qty.items() if counts.get(pid, 0) != q]
        if wrong:
            bad_sets.add(set_id)
            errors.append({"code": "incomplete_set", "sheet": None,
                           "message": f"set {set_id}: thiếu/thừa mảnh toàn cục ({', '.join(wrong[:5])})"})
        if not split_sets and len(set_sheets[set_id]) > 1:
            bad_sets.add(set_id)
            errors.append({"code": "split_forbidden", "sheet": None,
                           "message": f"set {set_id}: bị tách trên {sorted(set_sheets[set_id])} khi split_sets=False"})

    valid = len(errors) == 0
    n_sets = len(set_counts) if valid else 0
    split_count = sum(1 for sid, shs in set_sheets.items() if sid not in bad_sets and len(shs) > 1)
    sheets_used = [s["id"] for s in sheets if len(by_sheet[s["id"]]) > 0]
    total_area = sum(s["L"] * s["W"] for s in sheets)
    area_used = sum(sheet_map[sid]["L"] * sheet_map[sid]["W"] for sid in sheets_used)

    return {
        "valid": valid,
        "n": n_sets,
        "n_strict": n_sets if valid else 0,
        "WA": total_area - n_sets * set_area,
        "utilization": (n_sets * set_area / total_area) if total_area > 0 else 0.0,
        "set_area": set_area,
        "total_area": total_area,
        "area_used": area_used,
        "sheets_used": sheets_used,
        "split_sets_count": split_count,
        "num_placements": len(placements),
        "min_gap": min_gap,
        "gap": gap,
        "errors": errors,
        "per_sheet_counts": {sid: len(by_sheet[sid]) for sid in by_sheet},
    }


# ---------------------------------------------------------------- hình học xoay + bẫy W > L

def _rotate_points(pts: list[list[float]], theta: float) -> list[tuple[float, float]]:
    c = math.cos(theta)
    s = math.sin(theta)
    return [(float(x) * c - float(y) * s, float(x) * s + float(y) * c) for x, y in pts]


def _rotate_layout_ccw90_from_swapped(placements: list[dict[str, Any]], orig_L: float) -> list[dict[str, Any]]:
    """Đưa lời giải trên tấm hoán đổi (W, L) về tấm gốc (L, W) bằng phép quay cứng +90° (det = +1).

    Ánh xạ (x, y) -> (orig_L - y, x) biến [0, W] x [0, L] thành [0, L] x [0, W] mà không lật gương.
    """
    rotated: list[dict[str, Any]] = []
    for p in placements:
        q = copy.deepcopy(p)
        if "vertices" in q and q["vertices"] is not None:
            q["vertices"] = [[round(orig_L - float(y), 10), round(float(x), 10)] for x, y in q["vertices"]]
        elif "center" in q and q["center"] is not None:
            cx, cy = float(q["center"][0]), float(q["center"][1])
            q["center"] = [round(orig_L - cy, 10), round(cx, 10)]
        rotated.append(q)
    return rotated


def _compute_piece_min_dim(sp: dict[str, Any]) -> tuple[float, float]:
    """Ước lượng nhanh (min_dim, max_dim) theo 4 góc trục để lọc tấm quá nhỏ."""
    if "radius" in sp:
        d = 2.0 * float(sp["radius"])
        return d, d
    pts = sp["vertices"]
    xs = [float(p[0]) for p in pts]
    ys = [float(p[1]) for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    return min(w, h), max(w, h)


# ---------------------------------------------------------------- ResidualPacker vector chính xác (Bước B)

@dataclass
class _RotTemplate:
    theta: float
    pts_zero: list[tuple[float, float]] | None  # đỉnh sau xoay đã tịnh tiến về minx=0, miny=0
    bw: float
    bh: float
    shift_x: float
    shift_y: float
    probes: list[tuple[float, float]]  # các điểm nằm hẳn bên trong đa giác để lọc neo nhanh (0 loại nhầm)


@dataclass
class _PlacedGeom:
    piece_id: str
    is_circle: bool
    poly: Polygon | None
    cx: float
    cy: float
    r: float
    minx: float
    miny: float
    maxx: float
    maxy: float
    placement: dict[str, Any]


class ResidualPacker:
    """Bộ đóng gói hình học vector chính xác hỗ trợ preload cho Bước B (biên >= gap_safe)."""

    def __init__(self, L: float, W: float, gap_safe: float = GAP_INTERNAL) -> None:
        self.L = float(L)
        self.W = float(W)
        self.gap = float(gap_safe)
        self.items: list[_PlacedGeom] = []
        self.used_area: float = 0.0
        self._cell = 20.0
        self._nx = max(1, int(math.ceil(self.L / self._cell)))
        self._ny = max(1, int(math.ceil(self.W / self._cell)))
        # Lưới chiếm dụng CHỈ làm gợi ý tìm điểm neo, KHÔNG dùng để quyết định va chạm
        self._occ = bytearray(self._nx * self._ny)

    def _mark_occ(self, pg: _PlacedGeom) -> None:
        # Đánh dấu CHỈ các ô 20x20 mm nằm trọn trong mảnh (co vào > 14.2 mm -> không bao giờ loại nhầm vị trí hợp lệ)
        rad_cell = 0.72 * self._cell  # > 0.5*sqrt(2)*cell = 14.14 mm
        if pg.is_circle:
            r_in = pg.r - rad_cell
            if r_in <= 0.0:
                return
            r2 = r_in * r_in
            gx0 = max(0, int((pg.cx - r_in) // self._cell))
            gx1 = min(self._nx - 1, int((pg.cx + r_in) // self._cell))
            gy0 = max(0, int((pg.cy - r_in) // self._cell))
            gy1 = min(self._ny - 1, int((pg.cy + r_in) // self._cell))
            for gx in range(gx0, gx1 + 1):
                dx = (gx + 0.5) * self._cell - pg.cx
                base = gx * self._ny
                for gy in range(gy0, gy1 + 1):
                    dy = (gy + 0.5) * self._cell - pg.cy
                    if dx * dx + dy * dy <= r2:
                        self._occ[base + gy] = 1
            return

        if pg.poly is None or (pg.maxx - pg.minx) <= 2.0 * rad_cell or (pg.maxy - pg.miny) <= 2.0 * rad_cell:
            return
        eroded = pg.poly.buffer(-rad_cell, quad_segs=2)
        if eroded.is_empty:
            return
        ex0, ey0, ex1, ey1 = eroded.bounds
        gx0 = max(0, int(ex0 // self._cell))
        gx1 = min(self._nx - 1, int(ex1 // self._cell))
        gy0 = max(0, int(ey0 // self._cell))
        gy1 = min(self._ny - 1, int(ey1 // self._cell))
        if gx0 > gx1 or gy0 > gy1:
            return
        gxs = np.arange(gx0, gx1 + 1, dtype=np.int32)
        gys = np.arange(gy0, gy1 + 1, dtype=np.int32)
        xx, yy = np.meshgrid((gxs + 0.5) * self._cell, (gys + 0.5) * self._cell, indexing="ij")
        mask = _shp_contains_xy(eroded, xx, yy)
        for ix, iy in np.argwhere(mask):
            self._occ[(gx0 + int(ix)) * self._ny + (gy0 + int(iy))] = 1

    def _rebuild_occ(self) -> None:
        self._occ = bytearray(self._nx * self._ny)
        for it in self.items:
            self._mark_occ(it)

    def preload(self, placements: list[dict[str, Any]], piece_map: dict[str, dict[str, Any]]) -> None:
        """Nạp toàn bộ các mảnh đã đặt sẵn trên tấm từ Bước A."""
        self.items.clear()
        self.used_area = 0.0
        for p in placements:
            pid = p["piece_id"]
            sp = piece_map[pid]
            if "radius" in sp:
                cx, cy = float(p["center"][0]), float(p["center"][1])
                r = float(sp["radius"])
                pg = _PlacedGeom(pid, True, None, cx, cy, r, cx - r, cy - r, cx + r, cy + r, copy.deepcopy(p))
            else:
                pts = [(float(x), float(y)) for x, y in p["vertices"]]
                poly = Polygon(pts)
                _shp_prepare(poly)
                minx, miny, maxx, maxy = poly.bounds
                pg = _PlacedGeom(pid, False, poly, 0.0, 0.0, 0.0, minx, miny, maxx, maxy, copy.deepcopy(p))
            self.items.append(pg)
            self.used_area += piece_area(sp)
        self._rebuild_occ()

    def checkpoint(self) -> int:
        return len(self.items)

    def rollback(self, count: int, piece_map: dict[str, dict[str, Any]]) -> None:
        if count < len(self.items):
            for it in self.items[count:]:
                self.used_area -= piece_area(piece_map[it.piece_id])
            del self.items[count:]
            self._rebuild_occ()

    @property
    def free_area(self) -> float:
        return max(0.0, self.L * self.W - self.used_area)

    def _feasible_circle(self, cx: float, cy: float, r: float) -> bool:
        if cx - r < 0.0 or cy - r < 0.0 or cx + r > self.L or cy + r > self.W:
            return False
        g = self.gap
        minx, miny, maxx, maxy = cx - r, cy - r, cx + r, cy + r
        pt = None
        for it in self.items:
            if it.maxx + g < minx or it.minx > maxx + g or it.maxy + g < miny or it.miny > maxy + g:
                continue
            if it.is_circle:
                if math.hypot(cx - it.cx, cy - it.cy) < r + it.r + g:
                    return False
            else:
                if pt is None:
                    pt = Point(cx, cy)
                if _shp_dwithin(it.poly, pt, r + g):
                    return False
        return True

    def _feasible_poly(self, pts_zero: list[tuple[float, float]], x: float, y: float, bw: float, bh: float) -> Polygon | None:
        if x < 0.0 or y < 0.0 or x + bw > self.L or y + bh > self.W:
            return None
        g = self.gap
        maxx = x + bw
        maxy = y + bh
        near = []
        for it in self.items:
            if it.maxx + g < x or it.minx > maxx + g or it.maxy + g < y or it.miny > maxy + g:
                continue
            near.append(it)
        poly = Polygon([(px + x, py + y) for px, py in pts_zero])
        for it in near:
            if it.is_circle:
                if _shp_dwithin(poly, Point(it.cx, it.cy), it.r + g):
                    return None
            else:
                if _shp_dwithin(it.poly, poly, g):
                    return None
        return poly

    def _candidate_anchors(
        self, bw: float, bh: float, probes: list[tuple[float, float]] | None = None
    ) -> list[tuple[float, float]]:
        """Sinh tập điểm neo ứng viên theo trục x tăng dần (đuôi phải + khoảng trống bên trong)."""
        max_x = self.L - bw
        max_y = self.W - bh
        if max_x < -1e-9 or max_y < -1e-9:
            return []
        max_x = max(0.0, max_x)
        max_y = max(0.0, max_y)

        step_x = 45.0 if self.L >= 3000.0 else 22.0
        step_y = 30.0 if self.W >= 1200.0 else 20.0

        xs_set: set[int] = {0, int(round(max_x))}
        for it in self.items:
            rx = it.maxx + self.gap
            if 0.0 <= rx <= max_x:
                xs_set.add(int(round(rx)))
        x_cur = 0.0
        while x_cur <= max_x:
            xs_set.add(int(round(x_cur)))
            x_cur += step_x

        ys_set: set[int] = {0, int(round(max_y))}
        for it in self.items:
            ry = it.maxy + self.gap
            if 0.0 <= ry <= max_y:
                ys_set.add(int(round(ry)))
            ly = it.miny - bh - self.gap
            if 0.0 <= ly <= max_y:
                ys_set.add(int(round(ly)))
        y_cur = 0.0
        while y_cur <= max_y:
            ys_set.add(int(round(y_cur)))
            y_cur += step_y

        xs = sorted(min(max_x, float(v)) for v in xs_set)
        ys = sorted(min(max_y, float(v)) for v in ys_set)

        def dedup(vals: list[float], min_d: float) -> list[float]:
            out: list[float] = []
            for v in vals:
                if not out or v - out[-1] >= min_d or abs(v - vals[-1]) < 1e-6:
                    out.append(v)
            return out

        xs = dedup(xs, 32.0 if self.L >= 3000.0 else 18.0)
        ys = dedup(ys, 24.0 if self.W >= 1200.0 else 16.0)

        pr = probes if probes else [(0.5 * bw, 0.5 * bh)]
        inv_cell = 1.0 / self._cell
        nx_m1 = self._nx - 1
        ny = self._ny
        ny_m1 = ny - 1
        occ = self._occ

        anchors: list[tuple[float, float]] = []
        for x in xs:
            for y in ys:
                hit = False
                for px, py in pr:
                    gx = int((x + px) * inv_cell)
                    if gx > nx_m1:
                        gx = nx_m1
                    gy = int((y + py) * inv_cell)
                    if gy > ny_m1:
                        gy = ny_m1
                    if occ[gx * ny + gy]:
                        hit = True
                        break
                if not hit:
                    anchors.append((x, y))
        return anchors

    def try_place_piece(
        self,
        sp: dict[str, Any],
        rot_templates: list[_RotTemplate],
        sheet_id: str,
        deadline: float | None = None,
    ) -> bool:
        """Thử đặt 1 mảnh loại sp vào tấm hiện tại; trượt nhị phân trái-dưới để ép sát biên."""
        pid = sp["id"]
        is_circle = "radius" in sp
        if is_circle:
            r = float(sp["radius"])
            bw = bh = 2.0 * r
            anchors = self._candidate_anchors(bw, bh)
            best_pos: tuple[float, float] | None = None
            for x, y in anchors:
                if deadline is not None and time.perf_counter() >= deadline:
                    return False
                if self._feasible_circle(x + r, y + r, r):
                    best_pos = (x, y)
                    break
            if best_pos is None:
                return False
            x, y = best_pos
            # Trượt nhị phân sang trái rồi xuống dưới
            lo, hi = 0.0, x
            for _ in range(9):
                mid = 0.5 * (lo + hi)
                if self._feasible_circle(mid + r, y + r, r):
                    hi = mid
                else:
                    lo = mid
            x = hi
            lo, hi = 0.0, y
            for _ in range(9):
                mid = 0.5 * (lo + hi)
                if self._feasible_circle(x + r, mid + r, r):
                    hi = mid
                else:
                    lo = mid
            y = hi
            cx = round(x + r, 10)
            cy = round(y + r, 10)
            if not self._feasible_circle(cx, cy, r):
                cx = min(self.L - r, max(r, x + r))
                cy = min(self.W - r, max(r, y + r))
            pl = {"set_id": 0, "piece_id": pid, "sheet": sheet_id, "center": [cx, cy]}
            pg = _PlacedGeom(pid, True, None, cx, cy, r, cx - r, cy - r, cx + r, cy + r, pl)
            self.items.append(pg)
            self.used_area += piece_area(sp)
            self._mark_occ(pg)
            return True

        # Đa giác: thử các góc xoay hợp lệ, chọn phương án có mép phải nhỏ nhất
        best_cand: tuple[float, float, float, _RotTemplate] | None = None  # (right_edge, y, x, rt)
        for rt in rot_templates:
            if rt.bw > self.L + 1e-9 or rt.bh > self.W + 1e-9:
                continue
            anchors = self._candidate_anchors(rt.bw, rt.bh, rt.probes)
            for x, y in anchors:
                if deadline is not None and time.perf_counter() >= deadline:
                    break
                right_edge = x + rt.bw
                if best_cand is not None and right_edge >= best_cand[0] - 1.0:
                    break
                if self._feasible_poly(rt.pts_zero, x, y, rt.bw, rt.bh) is not None:  # type: ignore[arg-type]
                    best_cand = (right_edge, y, x, rt)
                    break

        if best_cand is None:
            return False

        _, y, x, rt = best_cand
        pts_zero = rt.pts_zero
        assert pts_zero is not None

        # Trượt nhị phân trái -> dưới -> trái để ép khít hốc/vách
        for _pass in range(2):
            lo, hi = 0.0, x
            for _ in range(9):
                mid = 0.5 * (lo + hi)
                if self._feasible_poly(pts_zero, mid, y, rt.bw, rt.bh) is not None:
                    hi = mid
                else:
                    lo = mid
            x = hi
            lo, hi = 0.0, y
            for _ in range(9):
                mid = 0.5 * (lo + hi)
                if self._feasible_poly(pts_zero, x, mid, rt.bw, rt.bh) is not None:
                    hi = mid
                else:
                    lo = mid
            y = hi

        # Tính tọa độ từ đỉnh gốc bằng float64 (in 10 chữ số thập phân)
        c = math.cos(rt.theta)
        s = math.sin(rt.theta)
        tx = x + rt.shift_x
        ty = y + rt.shift_y
        verts_out = [
            [round(float(ox) * c - float(oy) * s + tx, 10), round(float(ox) * s + float(oy) * c + ty, 10)]
            for ox, oy in sp["vertices"]
        ]
        # Kiểm tra làm tròn 10 chữ số vẫn giữ nguyên biên [0, L] x [0, W]
        minx = min(v[0] for v in verts_out)
        miny = min(v[1] for v in verts_out)
        maxx = max(v[0] for v in verts_out)
        maxy = max(v[1] for v in verts_out)
        if minx < 0.0 or miny < 0.0 or maxx > self.L or maxy > self.W:
            dx = max(0.0, -minx) - max(0.0, maxx - self.L)
            dy = max(0.0, -miny) - max(0.0, maxy - self.W)
            verts_out = [[round(v[0] + dx, 10), round(v[1] + dy, 10)] for v in verts_out]

        poly = Polygon(verts_out)
        _shp_prepare(poly)
        minx, miny, maxx, maxy = poly.bounds
        # Chốt an toàn khoảng cách lần cuối với tọa độ đã làm tròn
        for it in self.items:
            if it.maxx + self.gap < minx or it.minx > maxx + self.gap or it.maxy + self.gap < miny or it.miny > maxy + self.gap:
                continue
            d = Point(it.cx, it.cy).distance(poly) - it.r if it.is_circle else poly.distance(it.poly)
            if d < self.gap - 1e-4:
                return False

        pl = {"set_id": 0, "piece_id": pid, "sheet": sheet_id, "vertices": verts_out}
        pg = _PlacedGeom(pid, False, poly, 0.0, 0.0, 0.0, minx, miny, maxx, maxy, pl)
        self.items.append(pg)
        self.used_area += piece_area(sp)
        self._mark_occ(pg)
        return True


def _build_rot_templates(sp: dict[str, Any], L: float, W: float) -> list[_RotTemplate]:
    """Chuẩn bị mẫu xoay cho một mảnh trên cỡ tấm (L, W); dò thêm góc xiên nếu 4 góc trục không vừa."""
    if "radius" in sp:
        d = 2.0 * float(sp["radius"])
        return [_RotTemplate(0.0, None, d, d, 0.0, 0.0, [(0.5 * d, 0.5 * d)])] if (d <= L + 1e-9 and d <= W + 1e-9) else []

    raw_pts = sp["vertices"]
    angles = [0.0, 0.5 * math.pi, math.pi, 1.5 * math.pi]
    out: list[_RotTemplate] = []
    seen_dims: set[tuple[int, int, int]] = set()

    def make_rt(th: float) -> _RotTemplate:
        rpts = _rotate_points(raw_pts, th)
        minx = min(p[0] for p in rpts)
        miny = min(p[1] for p in rpts)
        maxx = max(p[0] for p in rpts)
        maxy = max(p[1] for p in rpts)
        zero_pts = [(px - minx, py - miny) for px, py in rpts]
        bw, bh = maxx - minx, maxy - miny
        zpoly = Polygon(zero_pts)
        _shp_prepare(zpoly)
        rp = zpoly.representative_point()
        probes: list[tuple[float, float]] = [(rp.x, rp.y)]
        for fx, fy in ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75), (0.5, 0.2), (0.5, 0.8), (0.2, 0.5), (0.8, 0.5)):
            px, py = fx * bw, fy * bh
            if zpoly.contains(Point(px, py)):
                probes.append((px, py))
                if len(probes) >= 5:
                    break
        return _RotTemplate(th, zero_pts, bw, bh, -minx, -miny, probes)

    for th in angles:
        rt = make_rt(th)
        if rt.bw <= L + 1e-9 and rt.bh <= W + 1e-9:
            out.append(rt)

    # Nếu 4 góc trục không lọt (vd thanh chéo s06_diagonal_only), quét lưới góc xiên 2°
    if not out:
        for deg in range(2, 180, 2):
            th = math.radians(deg)
            rt = make_rt(th)
            if rt.bw <= L + 1e-9 and rt.bh <= W + 1e-9:
                key = (int(round(rt.bw)), int(round(rt.bh)), deg // 10)
                if key not in seen_dims:
                    seen_dims.add(key)
                    out.append(rt)
                    if len(out) >= 6:
                        break
    return out


# ---------------------------------------------------------------- Bộ giải đơn tấm cho Bước A

def _find_gate3_bin() -> str | None:
    exe = "gate3_compactor.exe" if platform.system() == "Windows" else "gate3_compactor"
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [
        os.path.abspath(exe),
        os.path.abspath(os.path.join(here, "..", "..", "..", exe)),
        os.path.abspath(os.path.join(here, "..", "..", exe)),
    ]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def _find_nest_bin() -> str | None:
    exe = "nest.exe" if platform.system() == "Windows" else "nest"
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [
        os.path.abspath(os.path.join(here, "..", "..", "bin", exe)),
        os.path.abspath(os.path.join(here, "..", "..", "solver_cpp", "bin", exe)),
        os.path.abspath(os.path.join(here, "..", "..", "..", "..", "iu_hackathon", "solver_cpp", "bin", exe)),
    ]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


def solve_single_sheet(
    L: float,
    W: float,
    pieces: list[dict[str, Any]],
    time_limit: float = 3.0,
    threads: int = 4,
    seed: int = 2026,
    backend: str = "auto",
    gap_safe: float = GAP_DEFAULT,
) -> list[dict[str, Any]]:
    """Giải một tấm đơn (L, W); tự xử lý bẫy W > L bằng phép quay cứng +90° (det=+1)."""
    # Lọc sớm theo N4: cận trên < 1 thì chắc chắn 0 bộ ở chế độ không tách
    ub_info = area_bound_multi({"L": L, "W": W, "pieces": pieces}, gap=1.0)
    if ub_info["ub_nosplit"] < 1:
        return []

    swapped = W > L + 1e-9
    L_eff, W_eff = (W, L) if swapped else (L, W)

    chosen = backend
    gate3_bin = _find_gate3_bin()
    nest_bin = _find_nest_bin()
    if chosen == "auto":
        # nest (nhánh mihu) dùng kGap=1.0001 mm; nếu đòi biên gap_safe > 1.0001 thì ưu tiên gate3 (1.0005 mm)
        if nest_bin is not None and (gap_safe <= 1.0001 or gate3_bin is None):
            chosen = "nest"
        elif gate3_bin is not None:
            chosen = "gate3"
        elif nest_bin is not None:
            chosen = "nest"
        else:
            chosen = "python"

    placements: list[dict[str, Any]] = []
    if chosen in ("gate3", "nest"):
        with tempfile.TemporaryDirectory(prefix="mr1_") as td:
            in_p = os.path.join(td, "in.json")
            out_p = os.path.join(td, "out.json")
            with open(in_p, "w", encoding="utf-8") as f:
                json.dump({"L": L_eff, "W": W_eff, "pieces": pieces}, f)

            env = os.environ.copy()
            if platform.system() == "Windows" and os.path.isdir(r"C:\msys64\ucrt64\bin"):
                env["PATH"] = env.get("PATH", "") + r";C:\msys64\ucrt64\bin"

            if chosen == "gate3" and gate3_bin:
                cmd = [
                    gate3_bin, "--input", in_p, "--output", out_p,
                    "--mode", "gls", "--out-format", "official",
                    "--time-limit", f"{max(0.6, time_limit):.2f}",
                    "--threads", str(max(1, threads)), "--seed", str(seed),
                    "--ub-exact", str(ub_info["ub_nosplit"]),
                ]
            elif chosen == "nest" and nest_bin:
                cmd = [
                    nest_bin, in_p, out_p,
                    "--time", f"{max(0.6, time_limit):.2f}",
                    "--threads", str(max(1, threads)), "--seed", str(seed), "--quiet",
                ]
            else:
                cmd = []

            if cmd:
                proc = subprocess.run(cmd, capture_output=True, text=True, env=env)
                if proc.returncode == 0 and os.path.isfile(out_p):
                    with open(out_p, "r", encoding="utf-8") as f:
                        placements = json.load(f).get("placements", [])

    # Fallback / backend python (hoặc khi C++ chưa đặt được bộ nào trên tấm nhỏ cực đoan)
    if chosen == "python" or (not placements and ub_info["ub_nosplit"] >= 1 and time_limit >= 0.4):
        piece_map = {sp["id"]: sp for sp in pieces}
        packer = ResidualPacker(L_eff, W_eff, gap_safe=max(GAP_INTERNAL, gap_safe + 1e-4))
        rot_cache = {sp["id"]: _build_rot_templates(sp, L_eff, W_eff) for sp in pieces}
        order = sorted(pieces, key=lambda sp: piece_area(sp), reverse=True)
        dl = time.perf_counter() + min(1.5, max(0.3, time_limit))
        while time.perf_counter() < dl:
            cp = packer.checkpoint()
            ok_set = True
            for sp in order:
                for _ in range(int(sp["quantity"])):
                    if not packer.try_place_piece(sp, rot_cache[sp["id"]], "S1", deadline=dl):
                        ok_set = False
                        break
                if not ok_set:
                    break
            if not ok_set:
                packer.rollback(cp, piece_map)
                break
        if packer.items:
            placements = [it.placement for it in packer.items]

    if swapped and placements:
        placements = _rotate_layout_ccw90_from_swapped(placements, orig_L=L)

    # Kiểm tra an toàn nội bộ siêu tốc (Shapely C-backed); cổng chốt cuối vẫn gọi thẳng src/verifier.py qua verify_multi
    if placements:
        placements = _assign_single_sheet_sets(placements, pieces, "S1")
        rep = _verify_single_fallback({"L": L, "W": W, "pieces": pieces}, {"placements": placements}, gap=gap_safe)
        if not rep["valid"]:
            return []
    return placements


def _assign_single_sheet_sets(
    placements: list[dict[str, Any]],
    pieces: list[dict[str, Any]],
    sheet_id: str,
) -> list[dict[str, Any]]:
    by_pid: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in placements:
        by_pid[p["piece_id"]].append(p)
    n_k = min(len(by_pid[sp["id"]]) // int(sp["quantity"]) for sp in pieces) if pieces else 0
    out: list[dict[str, Any]] = []
    for s_idx in range(1, n_k + 1):
        for sp in pieces:
            pid = sp["id"]
            q = int(sp["quantity"])
            for p in by_pid[pid][(s_idx - 1) * q : s_idx * q]:
                item = copy.deepcopy(p)
                item["set_id"] = s_idx
                item["sheet"] = sheet_id
                out.append(item)
    return out


# ---------------------------------------------------------------- Bước C: gán set_id ít bộ tách nhất

def assign_set_ids_min_split(
    placed_by_sheet: dict[str, list[dict[str, Any]]],
    sheets: list[dict[str, Any]],
    pieces: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int, int]:
    """Bước C: ghép các bộ nằm trọn từng tấm trước rồi mới ghép bộ liên tấm; bỏ mảnh dư.

    Trả về (danh_sách_placements, tổng_số_bộ_n, số_bộ_bị_tách).
    """
    qty_map = {sp["id"]: int(sp["quantity"]) for sp in pieces}
    rem_by_sheet_pid: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for s in sheets:
        sid = s["id"]
        d: dict[str, list[dict[str, Any]]] = {pid: [] for pid in qty_map}
        for p in placed_by_sheet.get(sid, []):
            if p["piece_id"] in d:
                d[p["piece_id"]].append(p)
        rem_by_sheet_pid[sid] = d

    out: list[dict[str, Any]] = []
    next_sid = 1

    # 1. Rút toàn bộ các bộ hoàn chỉnh nằm trọn trong từng tấm trước
    for s in sheets:
        sid = s["id"]
        d = rem_by_sheet_pid[sid]
        n_local = min(len(d[pid]) // q for pid, q in qty_map.items()) if qty_map else 0
        for _ in range(n_local):
            for pid, q in qty_map.items():
                for _ in range(q):
                    item = copy.deepcopy(d[pid].pop(0))
                    item["set_id"] = next_sid
                    item["sheet"] = sid
                    out.append(item)
            next_sid += 1

    # 2. Phần mảnh dư giữa các tấm ghép thành bộ liên tấm
    pool_pid: dict[str, list[tuple[str, dict[str, Any]]]] = {pid: [] for pid in qty_map}
    for s in sheets:
        sid = s["id"]
        for pid in qty_map:
            for p in rem_by_sheet_pid[sid][pid]:
                pool_pid[pid].append((sid, p))

    n_cross = min(len(pool_pid[pid]) // q for pid, q in qty_map.items()) if qty_map else 0
    split_count = 0
    for _ in range(n_cross):
        used_sheets: set[str] = set()
        for pid, q in qty_map.items():
            for _ in range(q):
                sid, p = pool_pid[pid].pop(0)
                used_sheets.add(sid)
                item = copy.deepcopy(p)
                item["set_id"] = next_sid
                item["sheet"] = sid
                out.append(item)
        if len(used_sheets) > 1:
            split_count += 1
        next_sid += 1

    return out, next_sid - 1, split_count


# ---------------------------------------------------------------- Bước B: lấp chỗ dư có điều phối

def coordinated_residual_fill(
    sheets: list[dict[str, Any]],
    pieces: list[dict[str, Any]],
    base_by_sheet: dict[str, list[dict[str, Any]]],
    gap_safe: float = GAP_DEFAULT,
    time_budget: float = 15.0,
) -> dict[str, list[dict[str, Any]]]:
    """Bước B: preload bố cục Bước A rồi lặp lấp chỗ dư có điều phối giữa K tấm."""
    t_end = time.perf_counter() + max(0.2, time_budget)
    piece_map = {sp["id"]: sp for sp in pieces}
    order_pieces = sorted(pieces, key=lambda sp: piece_area(sp), reverse=True)
    gap_int = max(GAP_INTERNAL, gap_safe + 1.5e-4)

    packers: dict[str, ResidualPacker] = {}
    rot_cache_by_dim: dict[tuple[float, float], dict[str, list[_RotTemplate]]] = {}

    for s in sheets:
        sid = s["id"]
        pk = ResidualPacker(s["L"], s["W"], gap_safe=gap_int)
        pk.preload(base_by_sheet.get(sid, []), piece_map)
        packers[sid] = pk
        dim_key = (round(s["L"], 3), round(s["W"], 3))
        if dim_key not in rot_cache_by_dim:
            rot_cache_by_dim[dim_key] = {sp["id"]: _build_rot_templates(sp, s["L"], s["W"]) for sp in pieces}

    # Kiểm tra nhanh N5: nếu có loại mảnh không lọt bất kỳ tấm nào thì không thể thêm bộ
    for sp in order_pieces:
        pid = sp["id"]
        if not any(rot_cache_by_dim[(round(s["L"], 3), round(s["W"], 3))][pid] for s in sheets):
            return {s["id"]: [it.placement for it in packers[s["id"]].items] for s in sheets}

    # Vòng lặp cốt lõi Bước B (kèm cache cặp (sheet, piece) chắc chắn không lọt để không quét lặp)
    cant_fit: set[tuple[str, str]] = set()
    while time.perf_counter() < t_end:
        checkpoints = {s["id"]: packers[s["id"]].checkpoint() for s in sheets}
        need = {sp["id"]: int(sp["quantity"]) for sp in order_pieces}
        failed = False

        while any(v > 0 for v in need.values()):
            if time.perf_counter() >= t_end:
                failed = True
                break
            # Chọn loại còn thiếu có diện tích lớn nhất (khó nhét nhất đặt trước)
            target_sp = next(sp for sp in order_pieces if need[sp["id"]] > 0)
            pid = target_sp["id"]
            p_area = piece_area(target_sp)

            # Ưu tiên tấm có tỉ lệ diện tích trống cao nhất (khúc tồn còn rộng trước tấm 6000 đã bão hòa)
            cand_sheets = sorted(
                sheets,
                key=lambda s: (packers[s["id"]].free_area / max(1.0, s["L"] * s["W"]), packers[s["id"]].free_area),
                reverse=True,
            )
            placed_ok = False
            for s in cand_sheets:
                sid = s["id"]
                if (sid, pid) in cant_fit:
                    continue
                pk = packers[sid]
                if pk.free_area + 1e-6 < p_area:
                    cant_fit.add((sid, pid))
                    continue
                dim_key = (round(s["L"], 3), round(s["W"], 3))
                rots = rot_cache_by_dim[dim_key][pid]
                if not rots:
                    cant_fit.add((sid, pid))
                    continue
                if pk.try_place_piece(target_sp, rots, sid, deadline=t_end):
                    need[pid] -= 1
                    placed_ok = True
                    break
                if time.perf_counter() < t_end:
                    cant_fit.add((sid, pid))

            if not placed_ok:
                failed = True
                break

        if failed:
            for s in sheets:
                packers[s["id"]].rollback(checkpoints[s["id"]], piece_map)
            break

    return {s["id"]: [it.placement for it in packers[s["id"]].items] for s in sheets}


# ---------------------------------------------------------------- Bước D: xếp toàn cục qua K tấm (không khóa Bước A)

def _try_pack_global_n(
    sheets: list[dict[str, Any]],
    order_pieces: list[dict[str, Any]],
    rot_cache_by_dim: dict[tuple[float, float], dict[str, list[_RotTemplate]]],
    target_n: int,
    gap_int: float,
    strategy: str,
    deadline: float,
) -> dict[str, list[dict[str, Any]]] | None:
    """Thử xếp toàn cục target_n bộ lên K tấm theo thứ tự mảnh lớn trước (Boulders-First)."""
    packers = {s["id"]: ResidualPacker(s["L"], s["W"], gap_safe=gap_int) for s in sheets}
    cant_fit: set[tuple[str, str]] = set()

    if strategy == "ffd_desc":
        fixed_order = sorted(sheets, key=lambda s: s["L"] * s["W"], reverse=True)
    elif strategy == "ffd_asc":
        fixed_order = sorted(sheets, key=lambda s: s["L"] * s["W"])
    else:
        fixed_order = None

    for sp in order_pieces:
        pid = sp["id"]
        p_area = piece_area(sp)
        total_need = target_n * int(sp["quantity"])
        for _ in range(total_need):
            if time.perf_counter() >= deadline:
                return None
            if fixed_order is not None:
                cand_sheets = fixed_order
            else:
                cand_sheets = sorted(
                    sheets,
                    key=lambda s: (packers[s["id"]].free_area / max(1.0, s["L"] * s["W"]), packers[s["id"]].free_area),
                    reverse=True,
                )
            placed_ok = False
            for s in cand_sheets:
                sid = s["id"]
                if (sid, pid) in cant_fit:
                    continue
                pk = packers[sid]
                if pk.free_area + 1e-6 < p_area:
                    cant_fit.add((sid, pid))
                    continue
                rots = rot_cache_by_dim[(round(s["L"], 3), round(s["W"], 3))][pid]
                if not rots:
                    cant_fit.add((sid, pid))
                    continue
                if pk.try_place_piece(sp, rots, sid, deadline=deadline):
                    placed_ok = True
                    break
                if time.perf_counter() < deadline:
                    cant_fit.add((sid, pid))
            if not placed_ok:
                return None

    return {s["id"]: [it.placement for it in packers[s["id"]].items] for s in sheets}


def global_multi_sheet_pack(
    sheets: list[dict[str, Any]],
    pieces: list[dict[str, Any]],
    min_target_n: int,
    ub_split: int,
    gap_safe: float = GAP_DEFAULT,
    time_budget: float = 4.0,
) -> tuple[dict[str, list[dict[str, Any]]] | None, int]:
    """Bước D: xếp lại từ đầu qua K tấm (không giữ bố cục Bước A), tìm N tăng dần > min_target_n - 1."""
    if len(sheets) < 2 or min_target_n > ub_split or time_budget <= 0.25:
        return None, 0
    pcs_per_set = sum(int(sp["quantity"]) for sp in pieces)
    # Chỉ kích hoạt trên bài cỡ nhỏ/khúc tồn (<= 140 mảnh) nơi Boulders-First Python hoàn tất nhanh không lẹm ngân sách
    if min_target_n * pcs_per_set > 140:
        return None, 0

    t_end = time.perf_counter() + time_budget
    order_pieces = sorted(pieces, key=lambda sp: piece_area(sp), reverse=True)
    gap_int = max(GAP_INTERNAL, gap_safe + 1.5e-4)

    rot_cache_by_dim: dict[tuple[float, float], dict[str, list[_RotTemplate]]] = {}
    for s in sheets:
        dim_key = (round(s["L"], 3), round(s["W"], 3))
        if dim_key not in rot_cache_by_dim:
            rot_cache_by_dim[dim_key] = {sp["id"]: _build_rot_templates(sp, s["L"], s["W"]) for sp in pieces}

    for sp in order_pieces:
        pid = sp["id"]
        if not any(rot_cache_by_dim[(round(s["L"], 3), round(s["W"], 3))][pid] for s in sheets):
            return None, 0

    best_layout: dict[str, list[dict[str, Any]]] | None = None
    best_n = 0
    strategies = ("ffd_desc", "ffd_asc", "free_ratio")

    target_n = min_target_n
    while target_n <= ub_split and time.perf_counter() < t_end:
        if target_n * pcs_per_set > 500:
            break
        found: dict[str, list[dict[str, Any]]] | None = None
        for strat in strategies:
            rem = t_end - time.perf_counter()
            if rem <= 0.05:
                break
            found = _try_pack_global_n(
                sheets, order_pieces, rot_cache_by_dim, target_n, gap_int, strat, t_end
            )
            if found is not None:
                break
        if found is None:
            break
        best_layout = found
        best_n = target_n
        target_n += 1

    return best_layout, best_n


# ---------------------------------------------------------------- Chế độ Q3: đơn hàng cố định D bộ (tối thiểu diện tích tấm)

def _trim_to_d_sets(placements: list[dict[str, Any]], d_sets: int) -> list[dict[str, Any]]:
    """Giữ đúng D bộ đầu tiên (Bước C luôn xếp các bộ nguyên trong 1 tấm trước -> ít bộ tách nhất)."""
    return [copy.deepcopy(p) for p in placements if int(p["set_id"]) <= d_sets]


def solve_order_sets(
    inp: dict[str, Any],
    order_sets: int,
    time_limit: float = 12.0,
    threads: int = 4,
    seed: int = 2026,
    backend: str = "auto",
    gap_safe: float = GAP_DEFAULT,
    enable_step_d: bool = True,
) -> dict[str, Any]:
    """Chế độ Q3: chọn tập con tấm có tổng diện tích nhỏ nhất đủ order_sets bộ (trả tấm dư về kho)."""
    t0 = time.perf_counter()
    deadline = t0 + max(1.0, time_limit)
    sheets = normalize_sheets(inp)
    pieces = inp["pieces"]
    split_sets = bool(inp.get("split_sets", True))
    ub_full = area_bound_multi(inp, gap=1.0)
    per_x = ub_full["per_sheet_x"]

    # Liệt kê tập con tấm đủ cận trên N4 >= order_sets, sắp theo (tổng diện tích, số tấm) tăng dần
    k = len(sheets)
    cand_subsets: list[tuple[float, int, list[int]]] = []
    if k <= 12:
        for mask in range(1, 1 << k):
            idxs = [i for i in range(k) if (mask >> i) & 1]
            ub_sub = int(math.floor(sum(per_x[i] for i in idxs))) if split_sets else sum(int(math.floor(per_x[i])) for i in idxs)
            if ub_sub >= order_sets:
                area_sub = sum(sheets[i]["L"] * sheets[i]["W"] for i in idxs)
                cand_subsets.append((area_sub, len(idxs), idxs))
        cand_subsets.sort(key=lambda t: (t[0], t[1]))
    else:
        # Fallback tham lam khi K > 12: gom tấm lớn dần cho tới khi đủ cận trên
        order_idx = sorted(range(k), key=lambda i: sheets[i]["L"] * sheets[i]["W"], reverse=True)
        chosen_idx: list[int] = []
        for i in order_idx:
            chosen_idx.append(i)
            ub_sub = int(math.floor(sum(per_x[j] for j in chosen_idx))) if split_sets else sum(int(math.floor(per_x[j])) for j in chosen_idx)
            if ub_sub >= order_sets:
                cand_subsets.append((sum(sheets[j]["L"] * sheets[j]["W"] for j in chosen_idx), len(chosen_idx), list(chosen_idx)))
                break

    # Chạy trước Bước A theo từng kích thước duy nhất để tái sử dụng cho mọi tập con
    unique_dims: dict[tuple[float, float], list[dict[str, Any]]] = defaultdict(list)
    for s in sheets:
        unique_dims[(round(s["L"], 3), round(s["W"], 3))].append(s)
    step_a_cache: dict[tuple[float, float], list[dict[str, Any]]] = {}
    solvable_dims = {
        dk: grp[0]["L"] * grp[0]["W"]
        for dk, grp in unique_dims.items()
        if area_bound_multi({"L": grp[0]["L"], "W": grp[0]["W"], "pieces": pieces}, gap=1.0)["ub_nosplit"] >= 1
    }
    total_solv_area = sum(solvable_dims.values())
    step_a_budget = min(time_limit * 0.45, max(1.0, time_limit - 2.0))
    for dk, grp in unique_dims.items():
        if dk not in solvable_dims or total_solv_area <= 0.0:
            step_a_cache[dk] = []
            continue
        t_share = max(0.5, step_a_budget * (solvable_dims[dk] / total_solv_area))
        step_a_cache[dk] = solve_single_sheet(
            grp[0]["L"], grp[0]["W"], pieces,
            time_limit=t_share, threads=threads, seed=seed, backend=backend, gap_safe=gap_safe,
        )

    for _area_sub, _cnt, idxs in cand_subsets:
        rem = deadline - time.perf_counter()
        if rem <= 0.3:
            break
        sub_sheets = [sheets[i] for i in idxs]
        sub_inp = {**inp, "sheets": sub_sheets}
        sub_inp.pop("order_sets", None)
        pre_a = {s["id"]: step_a_cache[(round(s["L"], 3), round(s["W"], 3))] for s in sub_sheets}
        res_sub = solve_multi_sheet(
            sub_inp,
            time_limit=min(rem, max(1.5, rem * 0.5)),
            threads=threads, seed=seed, backend=backend, gap_safe=gap_safe,
            precomputed_step_a=pre_a, enable_step_d=enable_step_d,
        )
        if res_sub["verify"]["valid"] and res_sub["n_split"] >= order_sets:
            trimmed = {"placements": _trim_to_d_sets(res_sub["output"]["placements"], order_sets)}
            ver_full = verify_multi(inp, trimmed, gap=gap_safe, split_sets=split_sets)
            if ver_full["valid"] and ver_full["n"] == order_sets:
                return {
                    "output": trimmed,
                    "verify": ver_full,
                    "n_nosplit": min(res_sub["n_nosplit"], order_sets),
                    "n_split": order_sets,
                    "delta": order_sets - min(res_sub["n_nosplit"], order_sets),
                    "order_sets": order_sets,
                    "order_fulfilled": True,
                    "selected_sheets": [s["id"] for s in sub_sheets],
                    "selected_area": sum(s["L"] * s["W"] for s in sub_sheets),
                    "saved_area": ub_full["total_sheet_area"] - sum(s["L"] * s["W"] for s in sub_sheets),
                    "ub": ub_full,
                    "time_s": time.perf_counter() - t0,
                    "step_d_used": res_sub.get("step_d_used", False),
                }

    # Không đạt đủ order_sets -> trả về phương án tối đa trên toàn bộ K tấm
    full_inp = {k_i: v_i for k_i, v_i in inp.items() if k_i != "order_sets"}
    pre_all = {s["id"]: step_a_cache[(round(s["L"], 3), round(s["W"], 3))] for s in sheets}
    res_all = solve_multi_sheet(
        full_inp, time_limit=max(1.0, deadline - time.perf_counter()),
        threads=threads, seed=seed, backend=backend, gap_safe=gap_safe,
        precomputed_step_a=pre_all, enable_step_d=enable_step_d,
    )
    res_all["order_sets"] = order_sets
    res_all["order_fulfilled"] = res_all["n_split"] >= order_sets
    res_all["selected_sheets"] = res_all["verify"]["sheets_used"]
    res_all["selected_area"] = res_all["verify"]["area_used"]
    res_all["saved_area"] = ub_full["total_sheet_area"] - res_all["verify"]["area_used"]
    res_all["time_s"] = time.perf_counter() - t0
    return res_all


# ---------------------------------------------------------------- API tổng hợp MR1

def solve_multi_sheet(
    inp: dict[str, Any],
    time_limit: float = 12.0,
    threads: int = 4,
    seed: int = 2026,
    backend: str = "auto",
    gap_safe: float = GAP_DEFAULT,
    precomputed_step_a: dict[str, list[dict[str, Any]]] | None = None,
    enable_step_d: bool = True,
) -> dict[str, Any]:
    """Giải bài toán MR1 hoàn chỉnh (Bước A -> Bước B -> Bước D nếu còn dư địa -> Bước C -> verify_multi)."""
    order_sets = inp.get("order_sets")
    if order_sets is not None and int(order_sets) >= 1:
        return solve_order_sets(
            inp, int(order_sets), time_limit=time_limit, threads=threads, seed=seed,
            backend=backend, gap_safe=gap_safe, enable_step_d=enable_step_d,
        )

    t0 = time.perf_counter()
    deadline = t0 + max(1.0, time_limit)
    sheets = normalize_sheets(inp)
    pieces = inp["pieces"]
    split_sets = bool(inp.get("split_sets", True))
    ub = area_bound_multi(inp, gap=1.0)

    # Bước A: giải từng kích thước tấm duy nhất rồi chép (N3), chia thời gian theo diện tích (Q2)
    step_a_by_sheet: dict[str, list[dict[str, Any]]] = {}
    pre_map = precomputed_step_a or {}
    sheets_need_a = [s for s in sheets if s["id"] not in pre_map]
    for s in sheets:
        if s["id"] in pre_map:
            step_a_by_sheet[s["id"]] = copy.deepcopy(pre_map[s["id"]])

    if sheets_need_a:
        step_a_budget = time_limit * (0.55 if split_sets else 0.94)
        unique_dims: dict[tuple[float, float], list[dict[str, Any]]] = defaultdict(list)
        for s in sheets_need_a:
            unique_dims[(round(s["L"], 3), round(s["W"], 3))].append(s)

        solvable_dims = {}
        for dim_key, group in unique_dims.items():
            L_d, W_d = group[0]["L"], group[0]["W"]
            if area_bound_multi({"L": L_d, "W": W_d, "pieces": pieces}, gap=1.0)["ub_nosplit"] >= 1:
                solvable_dims[dim_key] = L_d * W_d
        total_solv_area = sum(solvable_dims.values())

        solved_cache: dict[tuple[float, float], list[dict[str, Any]]] = {}
        for dim_key, group in unique_dims.items():
            if dim_key not in solvable_dims or total_solv_area <= 0.0:
                solved_cache[dim_key] = []
                continue
            L_d, W_d = group[0]["L"], group[0]["W"]
            t_share = max(0.6, step_a_budget * (solvable_dims[dim_key] / total_solv_area))
            solved_cache[dim_key] = solve_single_sheet(
                L_d, W_d, pieces,
                time_limit=t_share, threads=threads, seed=seed, backend=backend, gap_safe=gap_safe,
            )

        for s in sheets_need_a:
            dim_key = (round(s["L"], 3), round(s["W"], 3))
            step_a_by_sheet[s["id"]] = copy.deepcopy(solved_cache[dim_key])

    # Đóng gói mốc Không tách (Bước A + Bước C)
    nosplit_placements, n_nosplit, _ = assign_set_ids_min_split(step_a_by_sheet, sheets, pieces)
    nosplit_out = {"placements": nosplit_placements}
    nosplit_ver = verify_multi(inp, nosplit_out, gap=gap_safe, split_sets=False)
    if not nosplit_ver["valid"]:
        nosplit_out = {"placements": []}
        nosplit_ver = verify_multi(inp, nosplit_out, gap=gap_safe, split_sets=False)
        n_nosplit = 0

    if not split_sets:
        elapsed = time.perf_counter() - t0
        return {
            "output": nosplit_out,
            "verify": nosplit_ver,
            "n_nosplit": n_nosplit,
            "n_split": n_nosplit,
            "delta": 0,
            "ub": ub,
            "time_s": elapsed,
            "step_a_by_sheet": step_a_by_sheet,
            "step_d_used": False,
        }

    # Bước B: lấp chỗ dư có điều phối — cấp toàn bộ ngân sách còn lại (Bước B tự dừng ngay khi bão hòa, không cắt đói Bước B)
    rem_after_a = max(3.0, deadline - time.perf_counter())
    step_b_by_sheet = coordinated_residual_fill(
        sheets, pieces, step_a_by_sheet, gap_safe=gap_safe, time_budget=rem_after_a
    )

    # Bước C: gán set_id ít bộ tách nhất & kiểm định chặt bằng verify_multi (chỉ gọi lại verifier nếu Bước B thêm được bộ)
    split_placements, n_split, _ = assign_set_ids_min_split(step_b_by_sheet, sheets, pieces)
    if n_split <= nosplit_ver["n"]:
        split_out = nosplit_out
        split_ver = verify_multi(inp, split_out, gap=gap_safe, split_sets=True) if not nosplit_ver["valid"] else {**nosplit_ver}
        n_split = split_ver["n"]
    else:
        split_out = {"placements": split_placements}
        split_ver = verify_multi(inp, split_out, gap=gap_safe, split_sets=True)
        # Phòng thủ tuyệt đối: nếu vì bất kỳ lý do gì split lỗi hoặc thua nosplit -> lùi về nosplit (N2)
        if (not split_ver["valid"]) or (split_ver["n"] < nosplit_ver["n"]):
            split_out = nosplit_out
            split_ver = {**nosplit_ver}
            n_split = split_ver["n"]

    # Bước D (Mức 3): chỉ chạy trên thời gian DƯ sau khi Bước B đã bão hòa xong (0 ảnh hưởng Bước A/B)
    step_d_used = False
    if enable_step_d and split_ver["n"] < ub["ub_split"]:
        rem_d = deadline - time.perf_counter()
        if rem_d > 0.45:
            d_by_sheet, n_d = global_multi_sheet_pack(
                sheets, pieces, min_target_n=split_ver["n"] + 1, ub_split=ub["ub_split"],
                gap_safe=gap_safe, time_budget=rem_d,
            )
            if d_by_sheet is not None and n_d > split_ver["n"]:
                d_placements, _, _ = assign_set_ids_min_split(d_by_sheet, sheets, pieces)
                d_out = {"placements": d_placements}
                d_ver = verify_multi(inp, d_out, gap=gap_safe, split_sets=True)
                if d_ver["valid"] and d_ver["n"] > split_ver["n"]:
                    split_out = d_out
                    split_ver = d_ver
                    n_split = d_ver["n"]
                    step_d_used = True

    elapsed = time.perf_counter() - t0
    return {
        "output": split_out,
        "verify": split_ver,
        "nosplit_output": nosplit_out,
        "nosplit_verify": nosplit_ver,
        "n_nosplit": nosplit_ver["n"],
        "n_split": split_ver["n"],
        "delta": split_ver["n"] - nosplit_ver["n"],
        "ub": ub,
        "time_s": elapsed,
        "step_a_by_sheet": step_a_by_sheet,
        "step_d_used": step_d_used,
    }
