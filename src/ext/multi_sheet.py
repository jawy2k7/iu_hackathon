"""Bộ giải Mở rộng 1 (MR1): Xếp nhiều tấm vải cùng một bộ rập.

Kiến trúc 4 bước kế thừa lõi hiện có (C++ solver_cpp/bin/nest + Python/Numba Packer):
- Chuẩn hóa hướng tấm: nếu W > L thì giải trên (W, L) rồi xoay cứng +90° (det = +1, không lật).
- Bước A (mốc không tách): giải từng tấm (gộp tấm giống cỡ theo N3, phân bổ thời gian thích nghi Q2),
  hỗ trợ cả backend C++ (--gap 1.0005 để qua verifier 1.0005 mm) và backend Python.
- Cầu nạp C++ -> Packer & dùng chung hình học: chỉ rút gọn/phân rã lồi/nới khe 1 lần cho mọi cỡ tấm;
  trích xuất (theta, tx, ty) chính xác bằng fit_rigid cho mảnh từ C++ và nạp sẵn vào Packer bền.
- Bước B (lấp chỗ dư có điều phối): khử quét trùng trên các tấm cùng trạng thái (tăng tốc 3× ở S1),
  rollback giao dịch O(K) và chạy đa chiến lược (area+most_free ưu tiên, rồi scarcity+best_fit, used_first).
- Bước D (xếp lại toàn cục đa tấm + mở đuôi phải):
  + D1 (tập trung khúc tồn): giữ nguyên các tấm lớn đã xếp dày bằng C++ (vẫn cho phép nhét vào hốc/đuôi),
    xóa trắng và xếp lại toàn cục các khúc tồn nhỏ bằng leo dần N = best_n + 1, +2, ... (phá bẫy N5!).
  + D2 (mở dải đuôi phải trên tấm lớn): gỡ ~1–2 bộ ở rìa phải các tấm lớn để tạo khoảng rộng tái sắp xếp
    liên tấm cho bộ bổ sung.
- Bước C (gán set_id tối ưu): đạt đúng cận dưới lý thuyết số bộ bị tách n - Σ n_k, bỏ sạch mảnh lẻ.
- Chế độ đơn hàng D bộ (Q3): chọn tập con tấm có tổng diện tích nhỏ nhất đủ D bộ để trả tấm dư về kho.
- Hậu kiểm bắt buộc: mọi đầu ra đều qua verify_multi(..., gap=1.0005 mm).
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import tempfile
import time
from dataclasses import dataclass
from typing import Any

from src import geometry as G
from src.ext.multi_bounds import MultiBounds, multi_upper_bounds
from src.ext.multi_verifier import (
    SAFE_GAP_MR1,
    SheetSpec,
    load_multi_problem,
    verify_multi,
)
from src.placer import (
    BIG_TYPE_RATIO,
    COARSE_MIN_GAIN,
    COARSE_TOL,
    MAX_PARTS,
    Arrays,
    Packer,
    Shape,
    angle_set,
    cap_mbr,
    portfolio_from_names,
    solve_layout,
    warmup,
)
from src.timer import Deadline
from src.verifier import PieceType, fit_rigid, verify

MR1_PACKER_GAP = 1.001  # khe nội bộ cho Packer (dư +0.0005 mm trên biên kiểm định 1.0005 mm)


@dataclass(frozen=True)
class PlacedPiece:
    """Một mảnh đã đặt trong hệ tọa độ chuẩn hóa của tấm (L_norm >= W_norm)."""

    type_idx: int
    theta: float
    tx: float
    ty: float


@dataclass(frozen=True)
class _NormSheet:
    """Tấm vải sau khi chuẩn hóa chiều dài L >= W."""

    index: int
    spec: SheetSpec
    L: float
    W: float
    transposed: bool  # True nếu W_orig > L_orig (đã đổi chỗ khi giải, cần xoay +90° khi xuất)

    @property
    def id(self) -> str:
        return self.spec.id

    @property
    def area(self) -> float:
        return self.spec.area


def _normalize_sheet(index: int, sh: SheetSpec) -> _NormSheet:
    if sh.W > sh.L:
        return _NormSheet(index=index, spec=sh, L=sh.W, W=sh.L, transposed=True)
    return _NormSheet(index=index, spec=sh, L=sh.L, W=sh.W, transposed=False)


def _to_original_pose(ns: _NormSheet, p: PlacedPiece) -> tuple[float, float, float]:
    """Đổi (theta, tx, ty) từ hệ chuẩn hóa về hệ tọa độ gốc của tấm (xoay cứng +90° nếu W > L)."""
    if not ns.transposed:
        return p.theta, p.tx, p.ty
    # Ánh xạ (x', y') -> (L_orig - y', x') là phép xoay cứng +90° + tịnh tiến (L_orig, 0), det = +1
    return p.theta + math.pi / 2.0, ns.spec.L - p.ty, p.tx


def _piece_to_dict(ns: _NormSheet, types: list[PieceType], set_id: int, p: PlacedPiece) -> dict[str, Any]:
    """Chuyển PlacedPiece sang dict JSON chuẩn MR1 (tính từ đỉnh gốc float64)."""
    pt = types[p.type_idx]
    th, tx, ty = _to_original_pose(ns, p)
    if pt.pts is None:
        return {"set_id": set_id, "piece_id": pt.id, "sheet": ns.id, "center": [tx, ty]}
    verts = G.place_vertices(pt.pts, th, tx, ty)
    return {
        "set_id": set_id,
        "piece_id": pt.id,
        "sheet": ns.id,
        "vertices": [[x, y] for x, y in verts],
    }


def _extract_placed_from_json(
    placements: list[dict[str, Any]],
    types: list[PieceType],
) -> list[PlacedPiece]:
    """Trích xuất (type_idx, theta, tx, ty) chính xác từ JSON placements của một tấm chuẩn hóa."""
    id_to_idx = {t.id: idx for idx, t in enumerate(types)}
    out: list[PlacedPiece] = []
    for pl in placements:
        pid = pl.get("piece_id")
        if pid not in id_to_idx:
            continue
        ti = id_to_idx[pid]
        pt = types[ti]
        if pt.pts is None:
            c = pl["center"]
            out.append(PlacedPiece(ti, 0.0, float(c[0]), float(c[1])))
        else:
            q = [(float(x), float(y)) for x, y in pl["vertices"]]
            fitted, _, th = fit_rigid(pt, q)
            rot = G.rotate(pt.pts, th)
            tx = fitted[0][0] - rot[0][0]
            ty = fitted[0][1] - rot[0][1]
            out.append(PlacedPiece(ti, th, tx, ty))
    return out


# ---------------------------------------------------------------- Bước A: giải từng tấm (C++ / Python)

def _goc_mbr_to_angles(goc_mbr: str, rich: bool = False) -> str:
    if goc_mbr == "duoi5":
        return "mbr5"
    if goc_mbr == "tatca":
        return "goc+mbr" if rich else "mbr"
    return cap_mbr("goc+mbr" if rich else "mbr")


def _solve_sheet_cpp(
    L: float,
    W: float,
    raw_pieces: list[dict[str, Any]],
    types: list[PieceType],
    cpp_bin: str,
    budget_s: float,
    threads: int,
    goc_mbr: str,
    n_ub: int,
    gap: float,
    seed: int = 1,
    log=None,
) -> tuple[int, list[PlacedPiece]]:
    """Chạy solver C++ (solver_cpp/bin/nest) trên một tấm chuẩn hóa với --gap chuẩn MR1."""
    if n_ub <= 0 or budget_s < 0.20:
        return 0, []
    sheet_inp = {"L": L, "W": W, "pieces": raw_pieces}
    with tempfile.TemporaryDirectory(prefix="mr1_cpp_") as td:
        in_path = os.path.join(td, "in.json")
        out_path = os.path.join(td, "out.json")
        with open(in_path, "w", encoding="utf-8") as f:
            json.dump(sheet_inp, f)

        cmd = [
            cpp_bin,
            in_path,
            out_path,
            "--time",
            f"{max(0.25, budget_s):.2f}",
            "--threads",
            str(max(1, threads)),
            "--seed",
            str(seed),
            "--gap",
            f"{gap:.6f}",
            "--n-ub",
            str(n_ub),
            "--quiet",
        ]
        if goc_mbr == "duoi8":
            cmd += ["--max-tilt", "8"]
        elif goc_mbr == "duoi5":
            cmd += ["--max-tilt-strict", "5"]

        try:
            subprocess.run(cmd, timeout=max(5.0, budget_s + 10.0), check=False, capture_output=True)
        except Exception as e:
            if log:
                log(f"MR1 C++ lỗi ({type(e).__name__}: {e})")
            return 0, []

        if not os.path.isfile(out_path):
            return 0, []
        try:
            with open(out_path, encoding="utf-8") as f:
                out_obj = json.load(f)
        except Exception:
            return 0, []

    pls = out_obj.get("placements", []) if isinstance(out_obj, dict) else []
    rep = verify(sheet_inp, {"placements": pls}, gap=gap)
    while not rep["valid"]:
        bad = set(rep["bad_sets"])
        if not bad:
            pls = []
        else:
            pls = [p for p in pls if p.get("set_id") not in bad]
        rep = verify(sheet_inp, {"placements": pls}, gap=gap)
    return int(rep["n"]), _extract_placed_from_json(pls, types)


def _solve_sheet_py(
    L: float,
    W: float,
    raw_pieces: list[dict[str, Any]],
    types: list[PieceType],
    budget_s: float,
    goc_mbr: str,
    n_ub: int,
    gap: float,
    log=None,
) -> tuple[int, list[PlacedPiece]]:
    """Chạy solver Python+Numba trên một tấm chuẩn hóa và kiểm chứng ở biên `gap`."""
    if n_ub <= 0 or budget_s < 0.08:
        return 0, []
    warmup()
    sheet_inp = {"L": L, "W": W, "pieces": raw_pieces}
    dl = Deadline(budget_s)
    pf = portfolio_from_names("=xk_mbr")
    if goc_mbr == "duoi5":
        pf = tuple(
            type(c)(**{**c.__dict__, "angles": "mbr5" if c.angles == "mbr" else c.angles})
            for c in pf
        )
    elif goc_mbr == "duoi8":
        pf = tuple(
            type(c)(**{**c.__dict__, "angles": cap_mbr(c.angles)})
            for c in pf
        )
    gls_gan = min(budget_s * 0.25, 10.0) if budget_s >= 4.0 else 0.0
    _, layout = solve_layout(
        L,
        W,
        types,
        dl,
        portfolio=pf,
        proven_ub=n_ub,
        use_gls=False,
        retry="moi",
        gls_gan=gls_gan,
        log=log,
    )
    placed = [PlacedPiece(t, th, tx, ty) for t, th, tx, ty in layout]
    dummy_ns = _NormSheet(0, SheetSpec("tmp", L, W), L, W, False)
    count = [0] * len(types)
    pls = []
    for p in placed:
        sid = count[p.type_idx] // types[p.type_idx].quantity + 1
        count[p.type_idx] += 1
        d = _piece_to_dict(dummy_ns, types, sid, p)
        d.pop("sheet", None)
        pls.append(d)
    rep = verify(sheet_inp, {"placements": pls}, gap=gap)
    while not rep["valid"]:
        bad = set(rep["bad_sets"])
        if not bad:
            pls = []
        else:
            pls = [p for p in pls if p.get("set_id") not in bad]
        rep = verify(sheet_inp, {"placements": pls}, gap=gap)
    return int(rep["n"]), _extract_placed_from_json(pls, types)


# ---------------------------------------------------------------- Dùng chung hình học & Packer bền

def _inflated_parts_for_type(
    t: PieceType,
    gap: float,
    tol: float = 0.2,
    max_parts: int = 8,
) -> list[list[G.Point]]:
    """Tạo danh sách phần lồi đã nới r = gap/2 cho một loại mảnh (chỉ tính 1 lần cho mọi cỡ tấm).

    Mọi rút gọn đều phình ra ngoài (outer-conservative) nên vẫn bảo đảm tuyệt đối khe >= gap.
    Giới hạn số phần lồi <= max_parts giúp tăng tốc phép quét Minkowski của Bước B/D gấp 5–8 lần.
    """
    r = gap / 2.0
    if t.pts is None:
        R = float(t.radius)
        return [G.circle_polygon(R, R, R + r)]
    cparts = None
    for tl in (tol, 0.5, 1.0, 2.0, 3.0):
        cparts = G.convex_parts(G.simplify_outer(t.pts, tl))
        if len(cparts) <= max_parts:
            break
    assert cparts is not None
    return [G.inflate_convex(p, r) for p in cparts]


def _make_shape_from_parts(
    ti: int,
    t: PieceType,
    theta: float,
    base_parts: list[list[G.Point]],
) -> Shape:
    """Dựng một Shape từ phần lồi đã nới sẵn tại góc xoay theta bất kỳ."""
    if t.pts is None:
        R = float(t.radius)
        return Shape(ti, 0.0, -R, -R, 2.0 * R, 2.0 * R, base_parts)
    rot = G.rotate(t.pts, theta)
    ox = min(x for x, _ in rot)
    oy = min(y for _, y in rot)
    w = max(x for x, _ in rot) - ox
    h = max(y for _, y in rot) - oy
    rp = [[(x - ox, y - oy) for x, y in G.rotate(p, theta)] for p in base_parts]
    return Shape(ti, theta, ox, oy, w, h, rp)


def _build_candidates_from_cache(
    L: float,
    W: float,
    types: list[PieceType],
    base_parts_cache: list[list[list[G.Point]]],
    angles_mode: str,
) -> tuple[list[Shape], list[list[int]]]:
    """Dựng danh sách Shape ứng viên cho cỡ tấm (L, W) tái sử dụng hoàn toàn base_parts_cache."""
    shapes: list[Shape] = []
    groups: list[list[int]] = []
    max_area = max((t.area for t in types if t.pts is not None), default=0.0)
    for ti, t in enumerate(types):
        g: list[int] = []
        if t.pts is None:
            sh = _make_shape_from_parts(ti, t, 0.0, base_parts_cache[ti])
            if sh.w <= L + 1e-7 and sh.h <= W + 1e-7:
                idx = len(shapes)
                sh.members = [(idx, 0.0, 0.0)]
                shapes.append(sh)
                g.append(idx)
        else:
            big = t.area >= BIG_TYPE_RATIO * max_area
            for th in angle_set(t.pts, L, W, angles_mode, big):
                sh = _make_shape_from_parts(ti, t, th, base_parts_cache[ti])
                if sh.w <= L + 1e-7 and sh.h <= W + 1e-7:
                    idx = len(shapes)
                    sh.members = [(idx, 0.0, 0.0)]
                    shapes.append(sh)
                    g.append(idx)
        groups.append(g)
    return shapes, groups


class _SheetPacker:
    """Packer bền cho một tấm chuẩn hóa: nạp sẵn mảnh Bước A (kể cả góc C++) & hỗ trợ rollback O(1)."""

    def __init__(
        self,
        ns: _NormSheet,
        types: list[PieceType],
        base_shapes: list[Shape],
        base_groups: list[list[int]],
        preloaded: list[PlacedPiece],
        base_parts_cache: list[list[list[G.Point]]],
        step: float,
        t_end: float,
        extra_cap: int = 256,
    ) -> None:
        self.ns = ns
        self.types = types
        self.step = step
        self.t_end = t_end

        shapes: list[Shape] = list(base_shapes)
        self.fit_groups: list[list[int]] = [list(g) for g in base_groups]
        self.can_fit_any = any(bool(g) for g in self.fit_groups)

        # Ánh xạ (type_idx, góc) -> chỉ số shape để ghép mảnh Bước A từ C++ mà không nhân đôi vô ích
        key_to_s: dict[tuple[int, int], int] = {}
        for s_idx, sh in enumerate(shapes):
            th_key = int(round((sh.theta % (2.0 * math.pi)) * 1e6))
            key_to_s.setdefault((sh.type_idx, th_key), s_idx)

        preload_tuples: list[tuple[int, int, float, float]] = []
        for p in preloaded:
            t = types[p.type_idx]
            th_key = 0 if t.pts is None else int(round((p.theta % (2.0 * math.pi)) * 1e6))
            k = (p.type_idx, th_key)
            s_idx = key_to_s.get(k)
            if s_idx is None:
                sh = _make_shape_from_parts(p.type_idx, t, p.theta, base_parts_cache[p.type_idx])
                s_idx = len(shapes)
                sh.members = [(s_idx, 0.0, 0.0)]
                shapes.append(sh)
                key_to_s[k] = s_idx
            sh = shapes[s_idx]
            x = p.tx + sh.ox
            y = p.ty + sh.oy
            preload_tuples.append((p.type_idx, s_idx, x, y))

        self.shapes = shapes
        self.preloaded_pieces: list[PlacedPiece] = list(preloaded)
        self.preload_tuples = preload_tuples
        self.placed: list[PlacedPiece] = list(preloaded)
        self.used_piece_area: float = sum(types[p.type_idx].area for p in preloaded)
        # Nhận diện trạng thái để bỏ qua quét lặp trên các tấm giống hệt nhau (ví dụ 3 tấm S1 sau Bước A)
        self._base_sig = (round(ns.L, 2), round(ns.W, 2), len(preload_tuples), round(self.used_piece_area, 1))
        self._is_base_state = True

        if shapes:
            arr = Arrays(shapes)
            cap = max(len(preload_tuples) + extra_cap, 64)
            self.packer: Packer | None = Packer(shapes, arr, ns.L, ns.W, step, cap, t_end=t_end)
            if preload_tuples:
                self.packer.preload(preload_tuples)
        else:
            self.packer = None

    def state_sig(self) -> tuple:
        """Khóa trạng thái dùng cho khử quét trùng trên các tấm giống hệt nhau."""
        if self._is_base_state:
            return ("base", self._base_sig)
        if not self.placed:
            return ("empty", round(self.ns.L, 2), round(self.ns.W, 2))
        return ("mod", self.ns.index, len(self.placed), round(self.used_piece_area, 1))

    def set_deadline(self, t_end: float) -> None:
        self.t_end = t_end
        if self.packer is not None:
            self.packer.t_end = t_end

    def free_area(self) -> float:
        return max(0.0, self.ns.area - self.used_piece_area)

    def can_fit_type(self, ti: int) -> bool:
        return self.packer is not None and bool(self.fit_groups[ti])

    def reset_to_preloaded(self) -> None:
        """Khôi phục trạng thái ngay sau Bước A (giữ nguyên bộ đệm Packer)."""
        self.placed = list(self.preloaded_pieces)
        self.used_piece_area = sum(self.types[p.type_idx].area for p in self.placed)
        self._is_base_state = True
        if self.packer is not None:
            self.packer.nq = 0
            if self.preload_tuples:
                self.packer.preload(self.preload_tuples)
            self.packer.ptr = [0.0] * len(self.shapes)

    def reset_to_subset(self, keep_indices: list[int]) -> None:
        """Chỉ giữ lại tập con các mảnh Bước A (ví dụ giữ 85% bên trái, mở dải đuôi phải)."""
        self.placed = [self.preloaded_pieces[i] for i in keep_indices]
        sub_tuples = [self.preload_tuples[i] for i in keep_indices]
        self.used_piece_area = sum(self.types[p.type_idx].area for p in self.placed)
        self._is_base_state = False
        if self.packer is not None:
            self.packer.nq = 0
            if sub_tuples:
                self.packer.preload(sub_tuples)
            self.packer.ptr = [0.0] * len(self.shapes)

    def reset_empty(self) -> None:
        """Xóa trắng tấm (dùng cho Bước D xếp lại toàn cục)."""
        self.placed = []
        self.used_piece_area = 0.0
        self._is_base_state = False
        if self.packer is not None:
            self.packer.nq = 0
            self.packer.ptr = [0.0] * len(self.shapes)

    def snapshot(self) -> tuple[int, int, float, bool]:
        nq = self.packer.nq if self.packer is not None else 0
        return nq, len(self.placed), self.used_piece_area, self._is_base_state

    def restore(self, snap: tuple[int, int, float, bool]) -> None:
        nq, n_pl, area, is_base = snap
        if self.packer is not None:
            self.packer.nq = nq
            self.packer.ptr = [0.0] * len(self.shapes)
        del self.placed[n_pl:]
        self.used_piece_area = area
        self._is_base_state = is_base

    def reset_ptrs(self) -> None:
        if self.packer is not None:
            self.packer.ptr = [0.0] * len(self.shapes)

    def try_place(self, ti: int) -> bool:
        """Thử đặt 1 mảnh loại ti lên tấm này. Trả True nếu đặt được."""
        if self.packer is None or not self.fit_groups[ti]:
            return False
        if self.packer.nq + 2 >= len(self.packer.Q_s):
            import numpy as np

            new_cap = len(self.packer.Q_s) * 2
            for attr in ("Q_s", "Q_x", "Q_y"):
                old = getattr(self.packer, attr)
                new_arr = np.zeros(new_cap, dtype=old.dtype)
                new_arr[: len(old)] = old
                setattr(self.packer, attr, new_arr)
        s = self.packer.place(self.fit_groups[ti])
        if s is None:
            return False
        k = self.packer.nq - 1
        x = float(self.packer.Q_x[k])
        y = float(self.packer.Q_y[k])
        sh = self.shapes[s]
        self.placed.append(PlacedPiece(ti, sh.theta, x - sh.ox, y - sh.oy))
        self.used_piece_area += self.types[ti].area
        self._is_base_state = False
        return True


# ---------------------------------------------------------------- Bước C: gán set_id tối ưu

def assign_set_ids_optimal(
    norm_sheets: list[_NormSheet],
    per_sheet_pieces: list[list[PlacedPiece]],
    types: list[PieceType],
    allow_split: bool = True,
    target_sets: int | None = None,
) -> tuple[list[dict[str, Any]], int, int, float]:
    """Bước C: gán set_id đạt đúng cận dưới lý thuyết số bộ bị tách (n - Σ n_k), bỏ sạch mảnh lẻ."""
    m = len(types)
    K = len(norm_sheets)
    buckets: list[list[list[PlacedPiece]]] = [[[] for _ in range(m)] for _ in range(K)]
    for k in range(K):
        for p in per_sheet_pieces[k]:
            buckets[k][p.type_idx].append(p)

    unsplit_per_sheet = [
        min(len(buckets[k][t]) // types[t].quantity for t in range(m)) for k in range(K)
    ]
    total_counts = [sum(len(buckets[k][t]) for k in range(K)) for t in range(m)]

    n_max = (
        min(total_counts[t] // types[t].quantity for t in range(m))
        if allow_split
        else sum(unsplit_per_sheet)
    )
    n_target = n_max if target_sets is None else min(n_max, target_sets)
    if n_target <= 0:
        return [], 0, 0, 0.0

    out: list[dict[str, Any]] = []
    used_sheets: set[int] = set()
    next_sid = 1

    # 1. Ghép toàn bộ bộ trọn trong từng tấm trước (đạt cận dưới lý thuyết số bộ bị tách)
    sheet_order_unsplit = sorted(
        range(K),
        key=lambda k: (-unsplit_per_sheet[k], norm_sheets[k].area),
    )
    unsplit_assigned = 0
    for k in sheet_order_unsplit:
        take = min(unsplit_per_sheet[k], n_target - unsplit_assigned)
        for _ in range(take):
            for t in range(m):
                for _ in range(types[t].quantity):
                    p = buckets[k][t].pop()
                    out.append(_piece_to_dict(norm_sheets[k], types, next_sid, p))
            used_sheets.add(k)
            next_sid += 1
            unsplit_assigned += 1
        if unsplit_assigned >= n_target:
            break

    # 2. Ghép các bộ liên tấm từ mảnh dư, ưu tiên rút mảnh từ ít tấm nhất
    split_assigned = 0
    if allow_split and unsplit_assigned < n_target:
        need_split = n_target - unsplit_assigned
        for _ in range(need_split):
            set_sheets_touched: set[int] = set()
            for t in range(m):
                for _ in range(types[t].quantity):
                    cand = [k for k in range(K) if buckets[k][t]]
                    cand.sort(
                        key=lambda k: (
                            0 if k in set_sheets_touched else 1,
                            0 if k in used_sheets else 1,
                            norm_sheets[k].area,
                        )
                    )
                    k_pick = cand[0]
                    p = buckets[k_pick][t].pop()
                    out.append(_piece_to_dict(norm_sheets[k_pick], types, next_sid, p))
                    set_sheets_touched.add(k_pick)
                    used_sheets.add(k_pick)
            if len(set_sheets_touched) > 1:
                split_assigned += 1
            next_sid += 1

    used_area = sum(norm_sheets[k].area for k in used_sheets)
    return out, n_target, split_assigned, used_area


def _eval_candidate_key(
    norm_sheets: list[_NormSheet],
    per_sheet_pieces: list[list[PlacedPiece]],
    types: list[PieceType],
    allow_split: bool,
    target_sets: int | None,
) -> tuple[int, float, int]:
    """Khóa so sánh ứng viên (lớn hơn là tốt hơn): (n_sets, -used_sheet_area, -split_count)."""
    _, n, split_cnt, used_area = assign_set_ids_optimal(
        norm_sheets, per_sheet_pieces, types, allow_split=allow_split, target_sets=target_sets
    )
    return (n, -used_area, -split_cnt)


# ---------------------------------------------------------------- Bước B: lấp chỗ dư có điều phối

def _run_step_b_policy(
    packers: list[_SheetPacker],
    types: list[PieceType],
    ub_split: int,
    piece_mode: str,
    sheet_mode: str,
    deadline: Deadline,
    target_sets: int | None = None,
) -> list[list[PlacedPiece]]:
    """Chạy Bước B trên trạng thái Bước A với chiến lược (piece_mode, sheet_mode) và khử quét trùng."""
    for pk in packers:
        pk.reset_to_preloaded()
        pk.set_deadline(deadline.end)

    m = len(types)
    K = len(packers)
    cap_n = ub_split if target_sets is None else min(ub_split, target_sets)

    fit_counts = [sum(1 for pk in packers if pk.can_fit_type(t)) for t in range(m)]
    if piece_mode == "scarcity":
        type_ord = sorted(range(m), key=lambda t: (fit_counts[t], -types[t].area))
    else:
        type_ord = sorted(range(m), key=lambda t: -types[t].area)

    cur_total = [0] * m
    for pk in packers:
        for p in pk.placed:
            cur_total[p.type_idx] += 1
    cur_n = min(cur_total[t] // types[t].quantity for t in range(m))

    while cur_n < cap_n and not deadline.expired():
        next_n = cur_n + 1
        need = [max(0, next_n * types[t].quantity - cur_total[t]) for t in range(m)]
        snaps = [pk.snapshot() for pk in packers]
        ok_set = True

        for pk in packers:
            pk.reset_ptrs()

        for t in type_ord:
            while need[t] > 0:
                if deadline.expired():
                    ok_set = False
                    break
                cands = [k for k in range(K) if packers[k].can_fit_type(t)]
                if sheet_mode == "most_free":
                    cands.sort(key=lambda k: -packers[k].free_area())
                elif sheet_mode == "best_fit":
                    p_area = types[t].area
                    cands.sort(
                        key=lambda k: (
                            0 if packers[k].free_area() >= p_area else 1,
                            packers[k].free_area(),
                            packers[k].ns.area,
                        )
                    )
                elif sheet_mode == "used_first":
                    p_area = types[t].area
                    cands.sort(
                        key=lambda k: (
                            0 if len(packers[k].placed) > 0 else 1,
                            0 if packers[k].free_area() >= p_area else 1,
                            packers[k].free_area(),
                            packers[k].ns.area,
                        )
                    )

                placed_ok = False
                failed_sigs: set[tuple] = set()
                for k in cands:
                    sig = packers[k].state_sig()
                    if sig in failed_sigs:
                        continue
                    if packers[k].try_place(t):
                        placed_ok = True
                        need[t] -= 1
                        break
                    failed_sigs.add(sig)
                if not placed_ok:
                    ok_set = False
                    break
            if not ok_set:
                break

        if ok_set:
            cur_n = next_n
            for t in range(m):
                cur_total[t] = max(cur_total[t], cur_n * types[t].quantity)
        else:
            for pk, snap in zip(packers, snaps):
                pk.restore(snap)
            break

    return [list(pk.placed) for pk in packers]


# ---------------------------------------------------------------- Bước D: xếp lại toàn cục + mở đuôi phải

def _pack_global_with_frozen(
    packers: list[_SheetPacker],
    types: list[PieceType],
    target_n: int,
    frozen_mask: list[bool],
    strategy: str,
    deadline: Deadline,
    tail_keep: dict[int, list[int]] | None = None,
) -> list[list[PlacedPiece]] | None:
    """Xếp đủ `target_n` bộ trên K tấm: tấm frozen giữ nguyên Bước A (hoặc phần trái tail_keep), tấm khác xóa trắng."""
    if target_n <= 0:
        return [[] for _ in packers]

    m = len(types)
    K = len(packers)
    existing = [0] * m

    for k, pk in enumerate(packers):
        pk.set_deadline(deadline.end)
        if tail_keep is not None and k in tail_keep:
            pk.reset_to_subset(tail_keep[k])
        elif frozen_mask[k]:
            pk.reset_to_preloaded()
        else:
            pk.reset_empty()
        for p in pk.placed:
            existing[p.type_idx] += 1

    need = [max(0, target_n * types[t].quantity - existing[t]) for t in range(m)]
    fit_counts = [sum(1 for pk in packers if pk.can_fit_type(t)) for t in range(m)]
    if any(need[t] > 0 and fit_counts[t] == 0 for t in range(m)):
        return None

    type_ord = sorted(range(m), key=lambda t: (fit_counts[t], -types[t].area))

    def choose_sheets(ti: int, prefer_small_fit: bool) -> list[int]:
        cands = [k for k in range(K) if packers[k].can_fit_type(ti)]
        p_area = types[ti].area
        if prefer_small_fit:
            cands.sort(
                key=lambda k: (
                    0 if not frozen_mask[k] else 1,
                    0 if packers[k].free_area() >= p_area else 1,
                    packers[k].free_area(),
                    packers[k].ns.area,
                )
            )
        else:
            # Đổ đầy các tấm mở (khúc tồn lớn -> nhỏ) trước, rồi mới tận dụng hốc/đuôi trên tấm lớn đã khóa
            cands.sort(
                key=lambda k: (
                    0 if not frozen_mask[k] else 1,
                    -packers[k].ns.area,
                    -packers[k].free_area(),
                )
            )
        return cands

    if strategy in ("type_first_large", "type_first_bestfit"):
        prefer_small = strategy == "type_first_bestfit"
        for t in type_ord:
            copies = need[t]
            for _ in range(copies):
                if deadline.expired():
                    return None
                ok = False
                failed_sigs: set[tuple] = set()
                for k in choose_sheets(t, prefer_small_fit=prefer_small):
                    sig = packers[k].state_sig()
                    if sig in failed_sigs:
                        continue
                    if packers[k].try_place(t):
                        ok = True
                        break
                    failed_sigs.add(sig)
                if not ok:
                    return None
        return [list(pk.placed) for pk in packers]

    # strategy == "interleaved_bestfit": đặt xen kẽ từng bộ còn thiếu
    rem_need = list(need)
    while any(x > 0 for x in rem_need):
        for pk in packers:
            pk.reset_ptrs()
        for t in type_ord:
            take = min(rem_need[t], types[t].quantity)
            for _ in range(take):
                if deadline.expired():
                    return None
                ok = False
                failed_sigs: set[tuple] = set()
                for k in choose_sheets(t, prefer_small_fit=True):
                    sig = packers[k].state_sig()
                    if sig in failed_sigs:
                        continue
                    if packers[k].try_place(t):
                        ok = True
                        rem_need[t] -= 1
                        break
                    failed_sigs.add(sig)
                if not ok:
                    return None
    return [list(pk.placed) for pk in packers]


def _run_step_d_global(
    norm_sheets: list[_NormSheet],
    packers: list[_SheetPacker],
    per_sheet_n_a: list[int],
    types: list[PieceType],
    best_pieces: list[list[PlacedPiece]],
    best_key: tuple[int, float, int],
    ub_split: int,
    deadline: Deadline,
    target_sets: int | None = None,
) -> tuple[list[list[PlacedPiece]], tuple[int, float, int], bool]:
    """Bước D cải tiến:
    - D1 (Remnant-Focused): khóa các tấm lớn (n_a >= 6, giữ mật độ tuần hoàn của C++), xếp lại toàn cục
      các khúc tồn nhỏ bằng leo dần N = best_n + 1, +2, ... (giải quyết triệt để bẫy khúc tồn N5 ở S2 & S3).
    - D2 (Right-Tail Unfreeze): trên các tấm lớn, gỡ dải rìa phải (~1,5 bộ) và tái xếp phối hợp liên tấm
      để mở rộng không gian đuôi cho bộ bổ sung.
    """
    cap_n = ub_split if target_sets is None else min(ub_split, target_sets)
    if best_key[0] >= cap_n or deadline.expired():
        return best_pieces, best_key, False

    improved = False
    K = len(packers)
    # Tấm lớn có >= 6 bộ C++ giữ khóa (vẫn nhận thêm mảnh ở đuôi/hốc); khúc nhỏ (< 6 bộ) mở hoàn toàn
    frozen_mask = [per_sheet_n_a[k] >= 6 for k in range(K)]
    has_unfrozen = any(not f for f in frozen_mask)

    strategies = ("type_first_large", "type_first_bestfit", "interleaved_bestfit")

    # ---- D1: Xếp lại toàn cục các khúc tồn (leo dần best_n + 1, +2, ...) ----
    if has_unfrozen:
        while best_key[0] < cap_n and not deadline.expired():
            next_n = best_key[0] + 1
            hit: list[list[PlacedPiece]] | None = None
            for strat in strategies:
                if deadline.expired():
                    break
                cand = _pack_global_with_frozen(packers, types, next_n, frozen_mask, strat, deadline)
                if cand is not None:
                    hit = cand
                    break
            if hit is None:
                break
            cand_key = _eval_candidate_key(norm_sheets, hit, types, True, target_sets)
            if cand_key > best_key:
                best_pieces = hit
                best_key = cand_key
                improved = True
            else:
                break

    # ---- D2: Mở dải đuôi phải trên tấm lớn (áp dụng cho S1/S2 khi còn giờ & chưa đạt cận) ----
    if best_key[0] < cap_n and any(frozen_mask) and not deadline.expired():
        set_area = sum(t.quantity * t.area for t in types)
        tail_keep: dict[int, list[int]] = {}
        any_opened = False
        for k, pk in enumerate(packers):
            if not frozen_mask[k] or not pk.preload_tuples:
                continue
            # Ước lượng bề rộng dải tương ứng ~1,6 bộ trên tấm k
            strip_per_set = set_area / max(1.0, pk.ns.W * 0.80)
            cut_x = max(0.0, pk.ns.L - max(1.6 * strip_per_set, 550.0))
            keep_idx = []
            for idx_p, (_, s_idx, x, _) in enumerate(pk.preload_tuples):
                if x + pk.shapes[s_idx].w <= cut_x:
                    keep_idx.append(idx_p)
            if len(keep_idx) < len(pk.preload_tuples):
                tail_keep[k] = keep_idx
                any_opened = True

        if any_opened:
            next_n = best_key[0] + 1
            for strat in ("type_first_large", "interleaved_bestfit"):
                if deadline.expired():
                    break
                cand = _pack_global_with_frozen(
                    packers,
                    types,
                    next_n,
                    [False] * K,
                    strat,
                    deadline,
                    tail_keep=tail_keep,
                )
                if cand is not None:
                    cand_key = _eval_candidate_key(norm_sheets, cand, types, True, target_sets)
                    if cand_key > best_key:
                        best_pieces = cand
                        best_key = cand_key
                        improved = True
                        break

    return best_pieces, best_key, improved


# ---------------------------------------------------------------- Chế độ đơn hàng D bộ (Q3)

def _candidate_sheet_subsets(
    sheets: list[SheetSpec],
    types: list[PieceType],
    target_sets: int,
    allow_split: bool,
    max_candidates: int = 6,
) -> list[list[int]]:
    """Chọn các tập con tấm có tổng diện tích nhỏ nhất mà cận trên >= target_sets."""
    K = len(sheets)
    if target_sets <= 0 or K <= 1:
        return [list(range(K))]

    if K <= 12:
        from src.bounds import GAP, REL_SLACK, piece_offset_area_lb

        r = GAP / 2.0
        per_set_off = sum(t.quantity * piece_offset_area_lb(t, r) for t in types)
        sheet_x = [
            (sh.L * sh.W + 2.0 * r * (sh.L + sh.W) + math.pi * r * r) / per_set_off
            if per_set_off > 0
            else 0.0
            for sh in sheets
        ]
        raw_subs: list[tuple[float, int, list[int]]] = []
        for mask in range(1, (1 << K) - 1):
            idxs = [i for i in range(K) if (mask >> i) & 1]
            if allow_split:
                if math.floor(sum(sheet_x[i] for i in idxs) * (1.0 + REL_SLACK)) < target_sets:
                    continue
            else:
                if sum(math.floor(sheet_x[i] * (1.0 + REL_SLACK)) for i in idxs) < target_sets:
                    continue
            raw_subs.append((sum(sheets[i].area for i in idxs), len(idxs), idxs))
        raw_subs.sort()

        # Ưu tiên các tập con có biên mật độ thực tế (target_sets <= 0.80 * ub) để tránh tốn giờ vào tập quá chật
        realistic: list[list[int]] = []
        tight: list[list[int]] = []
        for _, _, idxs in raw_subs:
            b = multi_upper_bounds([sheets[i] for i in idxs], types)
            ub = b.ub_split if allow_split else b.ub_nosplit
            if ub < target_sets:
                continue
            if target_sets <= 0.80 * ub + 1e-9:
                realistic.append(idxs)
            else:
                tight.append(idxs)
            if len(realistic) >= max_candidates:
                break
        good = (realistic + tight)[:max_candidates]
        good.append(list(range(K)))
        return good

    out: list[list[int]] = []
    for order in (
        sorted(range(K), key=lambda i: sheets[i].area),
        sorted(range(K), key=lambda i: -sheets[i].area),
    ):
        acc: list[int] = []
        for idx in order:
            acc.append(idx)
            b = multi_upper_bounds([sheets[i] for i in acc], types)
            if (b.ub_split if allow_split else b.ub_nosplit) >= target_sets:
                cand = sorted(acc)
                if cand not in out:
                    out.append(cand)
                break
    full = list(range(K))
    if full not in out:
        out.append(full)
    return out


# ---------------------------------------------------------------- Điểm vào chính MR1

def _solve_multi_core(
    inp: dict[str, Any],
    sheets: list[SheetSpec],
    types: list[PieceType],
    allow_split: bool,
    target_sets: int | None,
    deadline: Deadline,
    backend: str,
    goc_mbr: str,
    threads: int,
    gap: float,
    step_b_mode: str,
    use_step_d: bool,
    step_grid: float | None,
    log=None,
    step_a_cache: dict[tuple[float, float], tuple[int, list[PlacedPiece]]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Lõi chạy MR1 trên một danh sách tấm cụ thể (Bước A -> Bước B -> Bước D -> Bước C -> Verifier)."""
    t0 = time.monotonic()
    raw_pieces = inp["pieces"]
    norm_sheets = [_normalize_sheet(i, sh) for i, sh in enumerate(sheets)]
    bounds: MultiBounds = multi_upper_bounds(sheets, types)
    ub_active = bounds.ub_split if allow_split else bounds.ub_nosplit

    meta: dict[str, Any] = {
        "bounds": bounds,
        "n_step_a": 0,
        "n_step_b": 0,
        "n_step_d": 0,
        "step_d_used": False,
        "backend_used": backend,
        "t_step_a": 0.0,
        "t_step_b": 0.0,
        "t_step_d": 0.0,
    }

    if ub_active <= 0 or (target_sets is not None and target_sets <= 0):
        rep = verify_multi(inp, {"placements": []}, gap=gap, split_sets=allow_split)
        return [], rep, meta

    cpp_bin: str | None = None
    if backend in ("auto", "cpp"):
        from src.ghep_cpp import tim_hoac_build_cpp

        cpp_bin = tim_hoac_build_cpp(log=log)
        if cpp_bin is None and backend == "cpp" and log:
            log("MR1: không có binary C++, tự động lùi về Python")
    meta["backend_used"] = "cpp" if cpp_bin is not None else "py"

    # ---- BƯỚC A: mốc "không tách" (gộp các tấm cùng cỡ chuẩn hóa theo N3) ----
    ta0 = time.monotonic()
    size_groups: dict[tuple[float, float], list[int]] = {}
    for ns in norm_sheets:
        size_groups.setdefault((ns.L, ns.W), []).append(ns.index)

    rem_total = max(0.0, deadline.left())
    unique_solvable = [
        (sz, idxs) for sz, idxs in size_groups.items() if bounds.per_sheet_ub[idxs[0]] > 0
    ]

    # Phân bổ ngân sách Bước A thích nghi: nhờ rút gọn lồi <= 8 phần, Bước B+D chỉ cần 1,5..3,5 s
    if not allow_split:
        step_a_budget = rem_total * 0.96
    elif not unique_solvable:
        step_a_budget = 0.0
    else:
        total_area = sum(ns.area for ns in norm_sheets) or 1.0
        small_area = sum(ns.area for ns in norm_sheets if bounds.per_sheet_ub[ns.index] <= 1)
        max_sh_ub = max(bounds.per_sheet_ub)
        if small_area == 0.0 and max_sh_ub >= 6 and len(size_groups) == 1:
            # S1 (các tấm lớn giống hệt nhau): chỉ cần chừa tối đa 2,5 s (hoặc 25%) cho Bước B+D
            reserve_bd = min(2.5, rem_total * 0.25)
            step_a_budget = max(0.3, rem_total - reserve_bd)
        elif small_area / total_area >= 0.35 or max_sh_ub <= 4:
            # S3 (nhiều khúc tồn nhỏ): dành ~55% cho Bước B + Bước D toàn cục
            step_a_budget = rem_total * 0.45
        else:
            # S2 (hỗn hợp tấm lớn + khúc tồn): chừa tối đa 2,5 s (hoặc 28%) cho Bước B + D để không làm hụt Bước A
            reserve_bd = min(2.5, rem_total * 0.28)
            step_a_budget = max(0.3, rem_total - reserve_bd)

    per_sheet_a: list[list[PlacedPiece]] = [[] for _ in norm_sheets]
    per_sheet_n_a: list[int] = [0] * len(norm_sheets)

    unique_to_solve = [
        (sz, idxs)
        for sz, idxs in unique_solvable
        if step_a_cache is None or sz not in step_a_cache
    ]
    unique_area_sum = sum(sz[0] * sz[1] for sz, _ in unique_to_solve) or 1.0

    for (L, W), idxs in unique_solvable:
        if step_a_cache is not None and (L, W) in step_a_cache:
            n_sh, placed_sh = step_a_cache[(L, W)]
        else:
            if deadline.expired():
                break
            sh_ub = bounds.per_sheet_ub[idxs[0]]
            eff_ub = sh_ub if target_sets is None else min(sh_ub, target_sets)
            share_s = min(max(0.0, deadline.left()), step_a_budget * ((L * W) / unique_area_sum))
            if share_s < 0.05:
                continue

            n_sh, placed_sh = 0, []
            if cpp_bin is not None:
                n_sh, placed_sh = _solve_sheet_cpp(
                    L, W, raw_pieces, types, cpp_bin, share_s, threads, goc_mbr, eff_ub, gap, log=log
                )
                if n_sh == 0 and backend == "auto" and not deadline.expired():
                    n_sh, placed_sh = _solve_sheet_py(
                        L, W, raw_pieces, types, min(share_s, max(0.0, deadline.left())), goc_mbr, eff_ub, gap, log=log
                    )
            else:
                n_sh, placed_sh = _solve_sheet_py(
                    L, W, raw_pieces, types, share_s, goc_mbr, eff_ub, gap, log=log
                )
            if step_a_cache is not None:
                step_a_cache[(L, W)] = (n_sh, list(placed_sh))

        for idx in idxs:
            per_sheet_a[idx] = list(placed_sh)
            per_sheet_n_a[idx] = n_sh

    meta["t_step_a"] = time.monotonic() - ta0
    best_pieces = [list(pl) for pl in per_sheet_a]
    best_key = _eval_candidate_key(norm_sheets, best_pieces, types, allow_split, target_sets)
    meta["n_step_a"] = best_key[0]

    if log:
        log(f"MR1 Bước A (không tách): n={best_key[0]} / ub_nosplit={bounds.ub_nosplit} ({meta['t_step_a']:.2f}s)")

    cap_goal = ub_active if target_sets is None else min(ub_active, target_sets)
    if allow_split and best_key[0] < cap_goal and not deadline.expired():
        warmup()
        tb0 = time.monotonic()
        # Tính hình học nới khe 1 lần duy nhất (<= 8 phần lồi -> nhanh 5×) và giữ 4 góc MBR gọn
        angles_mode = _goc_mbr_to_angles(goc_mbr, rich=False)
        max_parts_mr1 = 16 if step_b_mode == "basic" else 8
        base_parts_cache = [
            _inflated_parts_for_type(t, MR1_PACKER_GAP, tol=0.2, max_parts=max_parts_mr1)
            for t in types
        ]

        cand_cache: dict[tuple[float, float], tuple[list[Shape], list[list[int]]]] = {}
        for L, W in size_groups:
            cand_cache[(L, W)] = _build_candidates_from_cache(L, W, types, base_parts_cache, angles_mode)

        packers: list[_SheetPacker] = []
        for ns in norm_sheets:
            pre = per_sheet_a[ns.index]
            if step_grid is not None:
                st = step_grid
            elif len(pre) > 150:
                st = 16.0
            elif len(pre) > 60:
                st = 12.0
            else:
                st = 10.0 if step_b_mode != "basic" else 8.0
            b_shapes, b_groups = cand_cache[(ns.L, ns.W)]
            pk = _SheetPacker(
                ns=ns,
                types=types,
                base_shapes=b_shapes,
                base_groups=b_groups,
                preloaded=pre,
                base_parts_cache=base_parts_cache,
                step=st,
                t_end=deadline.end,
            )
            packers.append(pk)

        # ---- BƯỚC B: luôn chạy chiến lược chính trước (không bị Bước D cướp giờ!) ----
        if step_b_mode == "basic":
            policies = [("area", "most_free")]
        else:
            policies = [
                ("area", "most_free"),
                ("scarcity", "best_fit"),
                ("scarcity", "used_first"),
            ]

        rem_after_prep = max(0.0, deadline.left())
        # Chiến lược 1 dùng tối đa 65% phần còn lại nếu còn Bước D, nhưng kết thúc sớm ngay khi hết chỗ
        for p_idx, (p_mode, s_mode) in enumerate(policies):
            if deadline.expired():
                break
            rem_now = max(0.0, deadline.left())
            if use_step_d and p_idx > 0 and rem_now < rem_after_prep * 0.45:
                # Đã có kết quả Bước B chính; nhường phần giờ cuối cho Bước D
                break
            dl_pol = Deadline(rem_now if not use_step_d else min(rem_now, rem_after_prep * (0.60 if p_idx == 0 else 0.25)))
            cand = _run_step_b_policy(
                packers, types, bounds.ub_split, p_mode, s_mode, dl_pol, target_sets=target_sets
            )
            cand_key = _eval_candidate_key(norm_sheets, cand, types, True, target_sets)
            if cand_key > best_key:
                best_pieces = cand
                best_key = cand_key
            if best_key[0] >= cap_goal and best_key[1] == -min(ns.area for ns in norm_sheets):
                break

        meta["t_step_b"] = time.monotonic() - tb0
        meta["n_step_b"] = best_key[0]
        if log:
            log(f"MR1 Bước B (lấp dư): n={best_key[0]} / ub_split={bounds.ub_split} ({meta['t_step_b']:.2f}s)")

        # ---- BƯỚC D: xếp lại toàn cục khúc tồn + mở dải đuôi phải ----
        if use_step_d and best_key[0] < cap_goal and not deadline.expired():
            td0 = time.monotonic()
            dl_d = Deadline(max(0.0, deadline.left()))
            best_pieces, best_key, d_imp = _run_step_d_global(
                norm_sheets,
                packers,
                per_sheet_n_a,
                types,
                best_pieces,
                best_key,
                bounds.ub_split,
                dl_d,
                target_sets=target_sets,
            )
            meta["t_step_d"] = time.monotonic() - td0
            meta["n_step_d"] = best_key[0]
            meta["step_d_used"] = d_imp
            if log:
                log(
                    f"MR1 Bước D (toàn cục): n={best_key[0]} "
                    f"({'cải thiện' if d_imp else 'giữ Bước B'}, {meta['t_step_d']:.2f}s)"
                )

    # ---- BƯỚC C: gán set_id tối ưu & Hậu kiểm độc lập ở biên 1.0005 mm ----
    placements, _, _, _ = assign_set_ids_optimal(
        norm_sheets, best_pieces, types, allow_split=allow_split, target_sets=target_sets
    )
    sub_inp = {
        "sheets": [{"id": s.id, "L": s.L, "W": s.W} for s in sheets],
        "split_sets": allow_split,
        "pieces": raw_pieces,
    }
    if target_sets is not None:
        sub_inp["target_sets"] = target_sets
    rep = verify_multi(sub_inp, {"placements": placements}, gap=gap, split_sets=allow_split)

    while not rep["valid"]:
        bad = set(rep["bad_sets"])
        if not bad:
            placements = []
        else:
            placements = [p for p in placements if p.get("set_id") not in bad]
        rep = verify_multi(sub_inp, {"placements": placements}, gap=gap, split_sets=allow_split)

    if rep["n"] < meta["n_step_a"]:
        pls_a, _, _, _ = assign_set_ids_optimal(
            norm_sheets, per_sheet_a, types, allow_split=allow_split, target_sets=target_sets
        )
        rep_a = verify_multi(sub_inp, {"placements": pls_a}, gap=gap, split_sets=allow_split)
        if rep_a["valid"] and rep_a["n"] >= rep["n"]:
            placements, rep = pls_a, rep_a

    meta["elapsed_s"] = time.monotonic() - t0
    return placements, rep, meta


def solve_multi(
    inp: dict[str, Any],
    time_budget: float = 105.0,
    split_sets: bool | None = None,
    target_sets: int | None = None,
    backend: str = "auto",
    goc_mbr: str = "duoi8",
    threads: int = 4,
    gap: float = SAFE_GAP_MR1,
    step_b_mode: str = "improved",
    use_step_d: bool = True,
    step_grid: float | None = None,
    log=None,
) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Điểm vào chính giải bài toán MR1 (nhiều tấm vải)."""
    t_start = time.monotonic()
    sheets, inp_split, inp_target, types_dict = load_multi_problem(inp)
    types = list(types_dict.values())
    allow_split = inp_split if split_sets is None else split_sets
    goal_d = inp_target if target_sets is None else target_sets

    eff_budget = max(0.5, time_budget - min(3.0, time_budget * 0.08))
    overall_dl = Deadline(eff_budget, start=t_start)

    if goal_d is None or len(sheets) <= 1:
        pls, rep, meta = _solve_multi_core(
            inp,
            sheets,
            types,
            allow_split,
            goal_d,
            overall_dl,
            backend,
            goc_mbr,
            threads,
            gap,
            step_b_mode,
            use_step_d,
            step_grid,
            log=log,
        )
        full_rep = verify_multi(inp, {"placements": pls}, gap=gap, split_sets=allow_split)
        return pls, full_rep, meta

    # ---- CHẾ ĐỘ ĐƠN HÀNG D BỘ (Q3): cache Bước A theo cỡ tấm & ưu tiên tập con tổng diện tích nhỏ nhất ----
    subsets = _candidate_sheet_subsets(sheets, types, goal_d, allow_split, max_candidates=5)
    best_pls: list[dict[str, Any]] = []
    best_rep: dict[str, Any] = verify_multi(inp, {"placements": []}, gap=gap, split_sets=allow_split)
    best_meta: dict[str, Any] = {"order_mode": True, "subsets_tried": 0}
    step_a_cache: dict[tuple[float, float], tuple[int, list[PlacedPiece]]] = {}

    for idx_sub, sub_idxs in enumerate(subsets):
        if overall_dl.expired():
            break
        rem = max(0.0, overall_dl.left())
        left_cnt = len(subsets) - idx_sub
        sub_budget = rem if idx_sub == len(subsets) - 1 else min(rem, max(1.5, rem / max(2, left_cnt)))
        sub_sheets = [sheets[i] for i in sub_idxs]
        pls, _, meta = _solve_multi_core(
            inp,
            sub_sheets,
            types,
            allow_split,
            goal_d,
            Deadline(sub_budget),
            backend,
            goc_mbr,
            threads,
            gap,
            step_b_mode,
            use_step_d,
            step_grid,
            log=log,
            step_a_cache=step_a_cache,
        )
        full_rep = verify_multi(inp, {"placements": pls}, gap=gap, split_sets=allow_split)
        best_meta["subsets_tried"] = idx_sub + 1

        cand_score = (full_rep["n"], -full_rep["used_sheet_area"], -full_rep["split_count"])
        best_score = (best_rep["n"], -best_rep["used_sheet_area"], -best_rep["split_count"])
        if full_rep["valid"] and cand_score > best_score:
            best_pls, best_rep = pls, full_rep
            best_meta.update(meta)
            best_meta["selected_sheets"] = [sheets[i].id for i in sub_idxs]
        if full_rep["valid"] and full_rep["n"] >= goal_d:
            break

    best_meta["elapsed_s"] = time.monotonic() - t_start
    return best_pls, best_rep, best_meta
