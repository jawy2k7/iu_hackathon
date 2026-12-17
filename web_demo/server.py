#!/usr/bin/env python3
"""NestFlow Studio — Interactive Algorithm Visualizer & Demo Server for IT Hackathon 2026.

Zero external web dependencies (pure Python stdlib ThreadingHTTPServer).
Connects directly to the real C++17 solver (solver_cpp/bin/nest.exe --viz-dump --stats --trace),
independent official checker (solver_cpp/tools/checker.py), and MR1 multi-sheet solver (src/ext/multi_sheet.py).

Usage:
    python web_demo/server.py [--port 8765] [--host 127.0.0.1]
    python web_demo/server.py --precompute
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import nearest_points

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = Path(__file__).resolve().parent
CACHE_DIR = WEB_DIR / "presets_cache"
NEST_BIN = ROOT / "solver_cpp" / "bin" / ("nest.exe" if os.name == "nt" else "nest")

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "solver_cpp" / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "solver_cpp" / "tools"))

import checker as official_checker  # noqa: E402
from src.ext.multi_sheet import area_bound_multi, solve_multi_sheet  # noqa: E402


# ---------------------------------------------------------------- Curated Presets

PRESETS: list[dict[str, Any]] = [
    {
        "id": "set_000339",
        "name": "set_000339 — Dải cong chữ C (Spoon-Stacking v2)",
        "tag": "Spoon v2 + Tuần hoàn ±P",
        "badge": "HERO",
        "desc": "14 mảnh/bộ chứa dải cạp cong lõm sâu (conv ≈ 0.42). Minh họa rõ nhất Spoon-Stacking đẩy box_fill từ 31.6% lên >70% + 5 bản sao tuần hoàn ±P.",
        "path": "dataset/train/set_000339.json",
        "default_time": 8.0,
        "recommended_ab": "no_spoon",
    },
    {
        "id": "set_000125",
        "name": "set_000125 — Rập quần áo chuẩn (Keyhole ±8°)",
        "tag": "Keyhole ±8° + LightGBM",
        "badge": "TRAIN",
        "desc": "Bộ rập quần áo công nghiệp mật độ cao, minh họa ghép cặp Keyhole nghiêng vi mô ±8°, tiên nghiệm góc xoay LightGBM và lắp ghép Knapsack tuần hoàn.",
        "path": "dataset/train/set_000125.json",
        "default_time": 8.0,
        "recommended_ab": "no_periodic",
    },
    {
        "id": "set_000902",
        "name": "set_000902 — Dải cong mật độ cao",
        "tag": "Spoon v2 + Cài răng lược",
        "badge": "TRAIN",
        "desc": "Bộ rập nhiều dải cong song song, thể hiện rõ chuyển tiếp Stage A (ghép thìa) → Stage B (co tuần hoàn ±P) → Phase 2 GLS.",
        "path": "dataset/train/set_000902.json",
        "default_time": 8.0,
        "recommended_ab": "no_spoon",
    },
    {
        "id": "s08_poly256",
        "name": "s08_poly256 — Đa giác lõm 256 đỉnh (Stress Test)",
        "tag": "Đơn giản hóa ngoài + 24 Cực",
        "badge": "STRESS",
        "desc": "Đa giác lõm 256 đỉnh phức tạp. Minh họa ấn tượng phép đơn giản hóa bao ngoài bảo toàn 100% + xấp xỉ 24 cực nội tiếp tăng tốc va chạm.",
        "path": "tests/stress/s08_poly256.json",
        "default_time": 6.0,
        "recommended_ab": "no_periodic",
    },
    {
        "id": "s01_circles_only",
        "name": "s01_circles_only — Mảnh hình tròn giải tích",
        "tag": "Hình tròn chính xác",
        "badge": "STRESS",
        "desc": "Kiểm thử hình học tròn thuần túy (lưu tọa độ tâm + bán kính chính xác, không xấp xỉ đa giác).",
        "path": "tests/stress/s01_circles_only.json",
        "default_time": 5.0,
        "recommended_ab": "no_periodic",
    },
    {
        "id": "s10_concave_LTU_star",
        "name": "s10_concave_LTU_star — Lõm chữ L/T/U/Sao",
        "tag": "Lồng hốc lõm (Cavity Fill)",
        "badge": "STRESS",
        "desc": "Các mảnh lõm hình học cực đoan (L, T, U, sao), phô diễn phép lồng mảnh nhỏ vào hốc lõm và kiểm định khe cắt 1.0001 mm.",
        "path": "tests/stress/s10_concave_LTU_star.json",
        "default_time": 6.0,
        "recommended_ab": "no_pairs",
    },
]

MR1_PRESETS: list[dict[str, Any]] = [
    {
        "id": "mr1_s3_082",
        "name": "S3 — 5 tấm vụn dư xưởng (set_000082)",
        "badge": "Δ=+2 BỘ (+19 pp)",
        "desc": "5 tấm vải vụn khác kích thước. Không tách chỉ đạt 5 bộ (47.9% util); bật MR1 tách bộ + Bước B/C nhảy lên 7 bộ (67.0% util, tiết kiệm ~1.0 m²).",
        "garment_path": "dataset/train/set_000082.json",
        "sheets": [
            {"id": "tam_1", "L": 765, "W": 1454},
            {"id": "tam_2", "L": 800, "W": 1343},
            {"id": "tam_3", "L": 1085, "W": 1172},
            {"id": "tam_4", "L": 851, "W": 1241},
            {"id": "tam_5", "L": 698, "W": 1014},
        ],
        "default_time": 6.0,
        "default_order_sets": None,
    },
    {
        "id": "mr1_s2_086",
        "name": "S2 — 1 tấm chuẩn + 3 tấm dư (set_000086)",
        "badge": "Q3 TIẾT KIỆM 5.6 m²",
        "desc": "Kịch bản nhà máy thực tế: 1 cuộn chuẩn 6000×1500 kèm 3 tấm đầu cây. Nhập order_sets = 10 để xem Q3 tự chọn đúng 2 tấm vừa đủ và bảo toàn nguyên 2 tấm dư (~5.62 m²).",
        "garment_path": "dataset/train/set_000086.json",
        "sheets": [
            {"id": "tam_chuan", "L": 6000, "W": 1500},
            {"id": "du_1", "L": 1583, "W": 1500},
            {"id": "du_2", "L": 1458, "W": 1500},
            {"id": "du_3", "L": 2162, "W": 1500},
        ],
        "default_time": 7.0,
        "default_order_sets": None,
    },
    {
        "id": "mr1_s1_012",
        "name": "S1 — 3 tấm chuẩn 6000×1500 (set_000012)",
        "badge": "N3 COPY + Δ=+2",
        "desc": "3 tấm giống hệt nhau: kích hoạt gom cỡ N3 (giải 1 lần, nhân bản 3 tấm) rồi Bước B ghép phần đuôi dư 3 tấm tạo thêm +2 bộ hoàn chỉnh.",
        "garment_path": "dataset/train/set_000012.json",
        "sheets": [
            {"id": "cuon_1", "L": 6000, "W": 1500},
            {"id": "cuon_2", "L": 6000, "W": 1500},
            {"id": "cuon_3", "L": 6000, "W": 1500},
        ],
        "default_time": 6.0,
        "default_order_sets": None,
    },
    {
        "id": "mr1_step_d_trap",
        "name": "Bẫy Step D — 2 tấm vừa khít tổng diện tích",
        "badge": "STEP D MỨC 3",
        "desc": "Ca minh họa kinh điển: Bước A tham lam mỗi tấm giữ 1 bộ nên kẹt ở 1 bộ; Bước D (Boulders-First đa tấm) phá bẫy mở khóa 2/2 bộ (100% UB).",
        "garment_inline": {
            "L": 6000,
            "W": 1500,
            "pieces": [
                {"id": "than_lon", "quantity": 1, "vertices": [[0, 0], [340, 0], [340, 340], [0, 340]]},
                {"id": "tay_trai", "quantity": 1, "vertices": [[0, 0], [220, 0], [220, 220], [0, 220]]},
                {"id": "tay_phai", "quantity": 1, "vertices": [[0, 0], [220, 0], [220, 220], [0, 220]]},
            ],
        },
        "sheets": [
            {"id": "tam_A", "L": 700, "W": 360},
            {"id": "tam_B", "L": 500, "W": 500},
        ],
        "default_time": 4.0,
        "default_order_sets": None,
    },
]


# ---------------------------------------------------------------- Stderr Telemetry Parser

RE_CONFIG = re.compile(r"^config\s+(\S+)\s+\(predicted gain\s+([+-]?[0-9.]+)\)")
RE_TYPE = re.compile(
    r"^type\s+(\S+)\s+x(\d+):\s+(\d+)\s*->\s*(\d+)\s+vertices,\s+(\d+)\s+poles,\s+size\s+([0-9.]+),\s+area\s+\+([0-9.]+)%,\s+P\(along\)\s+([0-9.]+)"
)
RE_COMP = re.compile(r"^\[\s*([0-9.]+)s\]\s+(\d+)\s+nesting composite\(s\),\s+(\d+)\s+with more than 2 pieces")
RE_SHRINK = re.compile(
    r"^\s*shrink:\s+strip\s+([0-9.]+)\s*->\s*([0-9.]+)\s+(ok|FAIL),\s+now\s+([0-9.]+)\s+\(([0-9.]+)s,\s+(\d+)\s+items\)"
)
RE_STAGE_A = re.compile(r"^stage A:\s+tile k=(\d+)(\s+\(pairs\))?:\s+length\s+([0-9.]+)")
RE_TILE = re.compile(
    r"^\[\s*([0-9.]+)s\]\s+tile k=(\d+)(\s+periodic)?(\s+\(pairs\))?:\s+length\s+([0-9.]+),\s+density\s+([0-9.]+)"
)
RE_ASM = re.compile(r"^\[\s*([0-9.]+)s\]\s+assembled\s+(\d+)\s+periodic cop")
RE_N_EVENT = re.compile(r"^\[\s*([0-9.]+)s\]\s+n=(\d+)\s+\(([^)]+)\)")
RE_WORKER = re.compile(
    r"^worker\s+(\d+):\s+n=(\d+)\s+evals=(\d+)\s+moves=(\d+)\s+separations=(\d+)\s+ok=(\d+)\s+attempts=(\d+)\s+ok=(\d+)"
)
RE_DONE = re.compile(r"^done:\s+n=(\d+)")


def classify_stderr_line(line: str, elapsed_s: float) -> dict[str, Any] | None:
    s = line.strip()
    if not s:
        return None
    m = RE_CONFIG.match(s)
    if m:
        return {"kind": "config", "phase": "prep", "t": round(elapsed_s, 3), "config": m.group(1), "gain": float(m.group(2)), "text": s}
    m = RE_TYPE.match(s)
    if m:
        return {
            "kind": "type",
            "phase": "prep",
            "t": round(elapsed_s, 3),
            "id": m.group(1),
            "qty": int(m.group(2)),
            "v_orig": int(m.group(3)),
            "v_search": int(m.group(4)),
            "poles": int(m.group(5)),
            "size": float(m.group(6)),
            "area_pct": float(m.group(7)),
            "p_along": float(m.group(8)),
            "text": s,
        }
    m = RE_COMP.match(s)
    if m:
        return {"kind": "composites", "phase": "composites", "t": float(m.group(1)), "total": int(m.group(2)), "multi": int(m.group(3)), "text": s}
    m = RE_SHRINK.match(s)
    if m:
        return {
            "kind": "shrink",
            "phase": "tiling",
            "t": round(elapsed_s, 3),
            "from": float(m.group(1)),
            "to": float(m.group(2)),
            "ok": m.group(3) == "ok",
            "now": float(m.group(4)),
            "dt": float(m.group(5)),
            "items": int(m.group(6)),
            "text": s,
        }
    m = RE_STAGE_A.match(s)
    if m:
        return {"kind": "stage_a", "phase": "tiling", "t": round(elapsed_s, 3), "k": int(m.group(1)), "paired": bool(m.group(2)), "len": float(m.group(3)), "text": s}
    m = RE_TILE.match(s)
    if m:
        return {
            "kind": "tile",
            "phase": "tiling",
            "t": float(m.group(1)),
            "k": int(m.group(2)),
            "periodic": bool(m.group(3)),
            "paired": bool(m.group(4)),
            "len": float(m.group(5)),
            "density": float(m.group(6)),
            "text": s,
        }
    m = RE_ASM.match(s)
    if m:
        return {"kind": "assemble", "phase": "assemble", "t": float(m.group(1)), "periodic_copies": int(m.group(2)), "text": s}
    m = RE_N_EVENT.match(s)
    if m:
        src = m.group(3)
        return {"kind": "n_update", "phase": "assemble" if src == "tiles" else "global", "t": float(m.group(1)), "n": int(m.group(2)), "source": src, "text": s}
    m = RE_WORKER.match(s)
    if m:
        return {
            "kind": "worker",
            "phase": "global",
            "t": round(elapsed_s, 3),
            "id": int(m.group(1)),
            "n": int(m.group(2)),
            "evals": int(m.group(3)),
            "moves": int(m.group(4)),
            "seps": int(m.group(5)),
            "sep_ok": int(m.group(6)),
            "attempts": int(m.group(7)),
            "attempt_ok": int(m.group(8)),
            "text": s,
        }
    if RE_DONE.match(s):
        return {"kind": "done", "phase": "audit", "t": round(elapsed_s, 3), "text": s}
    return {"kind": "raw", "phase": "prep", "t": round(elapsed_s, 3), "text": s}


# ---------------------------------------------------------------- Audit & Magnifying Loupe Finder

def audit_solution(inst: dict[str, Any], sol: dict[str, Any], max_tilt_cap: float | None = 8.0) -> dict[str, Any]:
    """Run independent official checker + exact Procrustes error + Top-6 tightest gap witness segments."""
    tilt_limit = max_tilt_cap if (max_tilt_cap is not None and 0.0 <= max_tilt_cap < 45.0) else None
    chk = official_checker.check(inst, sol, max_tilt=tilt_limit)

    types = {p["id"]: p for p in inst["pieces"]}
    L, W = float(inst["L"]), float(inst["W"])
    placements = sol.get("placements", [])

    # Compute exact max Procrustes rigid-fit error + exact Shapely geometries for nearest-point witness search
    max_proc_err = 0.0
    min_wall_gap = float("inf")
    geoms: list[tuple[Any, tuple[float, float, float, float], dict[str, Any]]] = []
    for idx, pl in enumerate(placements):
        pid = pl.get("piece_id")
        if pid not in types:
            continue
        t = types[pid]
        if "radius" in t:
            cx, cy = float(pl["center"][0]), float(pl["center"][1])
            r = float(t["radius"])
            g = Point(cx, cy).buffer(r, quad_segs=64)
            bb = (cx - r, cy - r, cx + r, cy + r)
            min_wall_gap = min(min_wall_gap, bb[0], bb[1], L - bb[2], W - bb[3])
            geoms.append((g, bb, {"idx": idx, "piece_id": pid, "set_id": pl.get("set_id", 0), "circle": True, "center": [cx, cy], "radius": r}))
        else:
            V = np.asarray(pl["vertices"], dtype=float)
            P = np.asarray(t["vertices"], dtype=float)
            if V.shape == P.shape:
                _, err, _ = official_checker.rigid_fit(P, V)
                if err > max_proc_err:
                    max_proc_err = err
            g = Polygon(pl["vertices"])
            bb = g.bounds
            min_wall_gap = min(min_wall_gap, bb[0], bb[1], L - bb[2], W - bb[3])
            geoms.append((g, bb, {"idx": idx, "piece_id": pid, "set_id": pl.get("set_id", 0), "circle": False, "vertices": pl["vertices"]}))

    # Exact Kerf UB via Shapely buffer(0.5)
    kerf_set_area = 0.0
    for p in inst["pieces"]:
        if "radius" in p:
            kerf_set_area += p["quantity"] * math.pi * (float(p["radius"]) + 0.5) ** 2
        else:
            kerf_set_area += p["quantity"] * Polygon(p["vertices"]).buffer(0.5, join_style=1, quad_segs=16).area
    n_ub_shapely = int(math.floor(((L + 1.0) * (W + 1.0)) / kerf_set_area)) if kerf_set_area > 0 else 0

    # Sweep-and-prune by x0 to find the exact tightest pairs + exact witness segment (p1, p2)
    order = sorted(range(len(geoms)), key=lambda i: geoms[i][1][0])
    cand_gaps: list[dict[str, Any]] = []
    # Adaptive search window: first tight (<= 3.5mm), widen if layout is sparse
    for margin in (3.5, 25.0, 200.0):
        cand_gaps.clear()
        for a_pos in range(len(order)):
            ia = order[a_pos]
            ga, bba, ma = geoms[ia]
            for b_pos in range(a_pos + 1, len(order)):
                ib = order[b_pos]
                gb, bbb, mb = geoms[ib]
                if bbb[0] > bba[2] + margin:
                    break
                if bbb[1] > bba[3] + margin or bba[1] > bbb[3] + margin:
                    continue
                if ma["circle"] and mb["circle"]:
                    dx = mb["center"][0] - ma["center"][0]
                    dy = mb["center"][1] - ma["center"][1]
                    dist = math.hypot(dx, dy)
                    d = max(0.0, dist - ma["radius"] - mb["radius"])
                    if d <= margin:
                        ux, uy = (dx / dist, dy / dist) if dist > 1e-12 else (1.0, 0.0)
                        p1 = [ma["center"][0] + ux * ma["radius"], ma["center"][1] + uy * ma["radius"]]
                        p2 = [mb["center"][0] - ux * mb["radius"], mb["center"][1] - uy * mb["radius"]]
                        cand_gaps.append({
                            "gap_mm": round(d, 5),
                            "idx_a": ma["idx"], "idx_b": mb["idx"],
                            "piece_a": ma["piece_id"], "piece_b": mb["piece_id"],
                            "set_a": ma["set_id"], "set_b": mb["set_id"],
                            "p1": [round(p1[0], 4), round(p1[1], 4)],
                            "p2": [round(p2[0], 4), round(p2[1], 4)],
                        })
                else:
                    d = ga.distance(gb)
                    if d <= margin:
                        q1, q2 = nearest_points(ga, gb)
                        cand_gaps.append({
                            "gap_mm": round(float(d), 5),
                            "idx_a": ma["idx"], "idx_b": mb["idx"],
                            "piece_a": ma["piece_id"], "piece_b": mb["piece_id"],
                            "set_a": ma["set_id"], "set_b": mb["set_id"],
                            "p1": [round(float(q1.x), 4), round(float(q1.y), 4)],
                            "p2": [round(float(q2.x), 4), round(float(q2.y), 4)],
                        })
        if len(cand_gaps) >= 6 or len(geoms) < 2:
            break

    cand_gaps.sort(key=lambda g: g["gap_mm"])
    top_gaps = cand_gaps[:8]
    min_gap_exact = top_gaps[0]["gap_mm"] if top_gaps else None

    return {
        "valid": bool(chk["valid"]),
        "errors": chk.get("errors", [])[:20],
        "n": int(chk["n"]),
        "utilization": round(float(chk["utilization"]), 6),
        "wa_mm2": round(float(chk["WA"]), 2),
        "wa_m2": round(float(chk["WA"]) / 1e6, 4),
        "used_m2": round((L * W - float(chk["WA"])) / 1e6, 4),
        "sheet_m2": round(L * W / 1e6, 4),
        "max_tilt_deg": round(float(chk.get("max_tilt_deg", 0.0)), 3),
        "max_procrustes_err": float(f"{max_proc_err:.3e}"),
        "min_gap_mm": min_gap_exact,
        "min_wall_gap_mm": round(min_wall_gap, 4) if math.isfinite(min_wall_gap) else None,
        "n_ub_shapely": n_ub_shapely,
        "top_gaps": top_gaps,
    }


# ---------------------------------------------------------------- Solver Execution

def load_preset_instance(preset_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    for p in PRESETS:
        if p["id"] == preset_id:
            fpath = ROOT / p["path"]
            return json.loads(fpath.read_text(encoding="utf-8")), p
    raise KeyError(f"Unknown preset: {preset_id}")


def run_solver_core(
    inst: dict[str, Any],
    opts: dict[str, Any],
    on_event: Any = None,
) -> dict[str, Any]:
    """Run solver_cpp/bin/nest.exe with --viz-dump --stats --trace, stream parsed events, and audit."""
    if not NEST_BIN.exists():
        raise RuntimeError(f"Missing binary: {NEST_BIN}")

    time_s = max(1.5, min(60.0, float(opts.get("time", 8.0))))
    threads = max(1, min(8, int(opts.get("threads", 4))))
    seed = int(opts.get("seed", 2026))
    max_tilt = float(opts.get("max_tilt", 8.0))
    use_spoon = bool(opts.get("spoon", True))
    use_periodic = bool(opts.get("periodic", True))
    use_pairs = bool(opts.get("pairs", True))
    use_ml = bool(opts.get("ml", True))

    with tempfile.TemporaryDirectory(prefix="nestflow_") as td:
        in_path = Path(td) / "in.json"
        out_path = Path(td) / "out.json"
        viz_path = Path(td) / "viz.json"
        in_path.write_text(json.dumps(inst), encoding="utf-8")

        cmd = [
            str(NEST_BIN),
            str(in_path),
            str(out_path),
            "--time", f"{time_s:.2f}",
            "--threads", str(threads),
            "--seed", str(seed),
            "--max-tilt", f"{max_tilt:.2f}",
            "--stats",
            "--trace",
            "--viz-dump", str(viz_path),
        ]
        if not use_spoon:
            cmd.append("--no-spoon")
        if not use_periodic:
            cmd.append("--no-periodic")
        if not use_pairs:
            cmd.append("--no-pairs")
        if not use_ml:
            cmd.append("--no-ml")

        t0 = time.perf_counter()
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )

        shrink_events: list[dict[str, Any]] = []
        n_timeline: list[dict[str, Any]] = []
        workers: list[dict[str, Any]] = []
        log_lines: list[dict[str, Any]] = []

        assert proc.stderr is not None
        for raw_line in proc.stderr:
            ev = classify_stderr_line(raw_line, time.perf_counter() - t0)
            if not ev:
                continue
            if ev["kind"] == "shrink":
                shrink_events.append(ev)
                # Throttle streamed shrink events to keep UI smooth
                if on_event and (len(shrink_events) <= 40 or len(shrink_events) % 3 == 0 or not ev["ok"]):
                    on_event({"event": "trace", "data": ev})
            else:
                if ev["kind"] == "n_update":
                    n_timeline.append(ev)
                elif ev["kind"] == "worker":
                    workers.append(ev)
                log_lines.append(ev)
                if on_event:
                    on_event({"event": "log", "data": ev})

        proc.wait()
        wall_s = time.perf_counter() - t0
        if proc.returncode != 0 or not out_path.exists() or not viz_path.exists():
            raise RuntimeError(f"nest.exe exited with code {proc.returncode}")

        sol = json.loads(out_path.read_text(encoding="utf-8"))
        viz = json.loads(viz_path.read_text(encoding="utf-8"))
        audit = audit_solution(inst, sol, max_tilt_cap=max_tilt)

        # Downsample shrink_events if > 240 points while keeping all key milestones
        if len(shrink_events) > 240:
            step = max(1, len(shrink_events) // 220)
            shrink_compact = [e for i, e in enumerate(shrink_events) if i % step == 0 or i == len(shrink_events) - 1]
        else:
            shrink_compact = shrink_events

        # Enrich piece types with convexity (area / convex_hull.area) for Stage 1 insights
        for pt in viz.get("types", []):
            if pt["circle"] or len(pt.get("orig_local", [])) < 3:
                pt["convexity"] = 1.0
                pt["box_fill"] = round(math.pi / 4.0, 4) if pt["circle"] else 1.0
            else:
                poly = Polygon(pt["orig_local"])
                hull_a = poly.convex_hull.area
                pt["convexity"] = round(float(poly.area / hull_a), 4) if hull_a > 1e-9 else 1.0
                minx, miny, maxx, maxy = poly.bounds
                ba = max(1e-9, (maxx - minx) * (maxy - miny))
                pt["box_fill"] = round(float(poly.area / ba), 4)

        total_evals = sum(w["evals"] for w in workers)
        total_moves = sum(w["moves"] for w in workers)

        return {
            "opts": {
                "time": time_s,
                "threads": threads,
                "seed": seed,
                "max_tilt": max_tilt,
                "spoon": use_spoon,
                "periodic": use_periodic,
                "pairs": use_pairs,
                "ml": use_ml,
            },
            "wall_s": round(wall_s, 3),
            "viz": viz,
            "audit": audit,
            "trace": {
                "shrink": shrink_compact,
                "shrink_total": len(shrink_events),
                "n_timeline": n_timeline,
                "workers": workers,
                "total_evals": total_evals,
                "total_moves": total_moves,
                "logs": log_lines[-80:],
            },
            "solution": sol,
        }


# ---------------------------------------------------------------- MR1 Execution

def load_mr1_preset(preset_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    for p in MR1_PRESETS:
        if p["id"] == preset_id:
            if "garment_inline" in p:
                base = p["garment_inline"]
            else:
                base = json.loads((ROOT / p["garment_path"]).read_text(encoding="utf-8"))
            inp = {"sheets": p["sheets"], "pieces": base["pieces"], "split_sets": True}
            return inp, p
    raise KeyError(f"Unknown MR1 preset: {preset_id}")


def analyze_mr1_result(inp: dict[str, Any], res: dict[str, Any]) -> dict[str, Any]:
    """Enrich solve_multi_sheet output with per-sheet breakdowns and split-set cross-sheet graph."""
    sheets = inp["sheets"]
    sheet_map = {s["id"]: s for s in sheets}
    out_split = res["output"]
    out_nosplit = res.get("nosplit_output", out_split)

    def summarize_layout(out_dict: dict[str, Any]) -> dict[str, Any]:
        by_sheet: dict[str, list[dict[str, Any]]] = {s["id"]: [] for s in sheets}
        set_sheets: dict[int, set[str]] = {}
        for pl in out_dict.get("placements", []):
            sid = pl.get("sheet", sheets[0]["id"])
            by_sheet.setdefault(sid, []).append(pl)
            set_sheets.setdefault(int(pl["set_id"]), set()).add(sid)
        split_sets = [
            {"set_id": sid, "sheets": sorted(list(shs))}
            for sid, shs in sorted(set_sheets.items())
            if len(shs) > 1
        ]
        # Compute per-sheet utilization
        piece_area = {}
        for p in inp["pieces"]:
            if "radius" in p:
                piece_area[p["id"]] = math.pi * float(p["radius"]) ** 2
            else:
                piece_area[p["id"]] = Polygon(p["vertices"]).area
        sheet_stats = []
        for s in sheets:
            pls = by_sheet.get(s["id"], [])
            used_a = sum(piece_area.get(pl["piece_id"], 0.0) for pl in pls)
            tot_a = float(s["L"]) * float(s["W"])
            sids = sorted({int(pl["set_id"]) for pl in pls})
            sheet_stats.append({
                "id": s["id"],
                "L": s["L"],
                "W": s["W"],
                "area_m2": round(tot_a / 1e6, 4),
                "n_placements": len(pls),
                "util": round(used_a / tot_a, 4) if tot_a > 0 else 0.0,
                "set_ids": sids,
                "used": len(pls) > 0,
            })
        return {
            "placements": out_dict.get("placements", []),
            "sheet_stats": sheet_stats,
            "split_sets": split_sets,
            "n_split_sets": len(split_sets),
        }

    split_summary = summarize_layout(out_split)
    nosplit_summary = summarize_layout(out_nosplit)
    ver = res["verify"]
    ver_no = res.get("nosplit_verify", ver)

    return {
        "sheets": sheets,
        "pieces": inp["pieces"],
        "ub": res["ub"],
        "n_nosplit": int(res["n_nosplit"]),
        "n_split": int(res["n_split"]),
        "delta": int(res["delta"]),
        "time_s": round(float(res["time_s"]), 3),
        "step_d_used": bool(res.get("step_d_used", False)),
        "split_sets_enabled": bool(inp.get("split_sets", True)),
        "order_sets": res.get("order_sets"),
        "order_fulfilled": res.get("order_fulfilled"),
        "selected_sheets": res.get("selected_sheets"),
        "saved_area_m2": round(float(res.get("saved_area", 0.0)) / 1e6, 4) if res.get("saved_area") is not None else None,
        "verify_split": {
            "valid": bool(ver["valid"]),
            "n": int(ver["n"]),
            "utilization": round(float(ver["utilization"]), 4),
            "wa_m2": round(float(ver["WA"]) / 1e6, 4),
            "min_gap_mm": round(float(ver.get("min_gap", 0.0)), 5) if ver.get("min_gap") is not None else None,
            "errors": ver.get("errors", [])[:10],
        },
        "verify_nosplit": {
            "valid": bool(ver_no["valid"]),
            "n": int(ver_no["n"]),
            "utilization": round(float(ver_no["utilization"]), 4),
            "wa_m2": round(float(ver_no["WA"]) / 1e6, 4),
        },
        "layout_split": split_summary,
        "layout_nosplit": nosplit_summary,
    }


def run_mr1_core(inp: dict[str, Any], opts: dict[str, Any]) -> dict[str, Any]:
    time_s = max(2.0, min(40.0, float(opts.get("time", 6.0))))
    threads = max(1, min(8, int(opts.get("threads", 4))))
    seed = int(opts.get("seed", 2026))
    work_inp = {
        "sheets": inp["sheets"],
        "pieces": inp["pieces"],
        "split_sets": bool(opts.get("split_sets", inp.get("split_sets", True))),
    }
    order_sets = opts.get("order_sets")
    if order_sets is not None and str(order_sets).strip() != "":
        d_val = int(order_sets)
        if d_val >= 1:
            work_inp["order_sets"] = d_val
    res = solve_multi_sheet(work_inp, time_limit=time_s, threads=threads, seed=seed, backend="auto", gap_safe=1.0)
    return analyze_mr1_result(work_inp, res)


# ---------------------------------------------------------------- Precompute Cache

def precompute_showcase_cache() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    targets = [
        ("set_000339", 8.0),
        ("s08_poly256", 5.0),
        ("set_000125", 7.0),
        ("s01_circles_only", 4.0),
    ]
    for pid, t_lim in targets:
        print(f"[precompute] Solving {pid} ({t_lim}s)...")
        inst, meta = load_preset_instance(pid)
        payload = run_solver_core(inst, {"time": t_lim, "threads": 4, "seed": 2026, "max_tilt": 8.0})
        payload["preset_id"] = pid
        payload["preset_name"] = meta["name"]
        out_f = CACHE_DIR / f"main_{pid}.json"
        out_f.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        print(
            f"  -> n={payload['audit']['n']}/{payload['viz']['meta']['n_ub']} "
            f"util={payload['audit']['utilization']*100:.2f}% valid={payload['audit']['valid']} "
            f"min_gap={payload['audit']['min_gap_mm']}mm ({out_f.stat().st_size//1024} KB)"
        )

    # Precompute A/B comparison for Hero set_000339 (SPOON ON vs NO-SPOON)
    print("[precompute] Solving A/B set_000339 (--no-spoon baseline)...")
    inst339, _ = load_preset_instance("set_000339")
    base339 = run_solver_core(inst339, {"time": 8.0, "threads": 4, "seed": 2026, "max_tilt": 8.0, "spoon": False})
    (CACHE_DIR / "ab_set_000339_no_spoon.json").write_text(json.dumps(base339, separators=(",", ":")), encoding="utf-8")
    print(f"  -> NO_SPOON n={base339['audit']['n']} util={base339['audit']['utilization']*100:.2f}%")

    # Precompute MR1 S3 and Step D trap
    for mpid in ("mr1_s3_082", "mr1_s2_086", "mr1_step_d_trap"):
        print(f"[precompute] Solving MR1 {mpid}...")
        inp_m, meta_m = load_mr1_preset(mpid)
        mres = run_mr1_core(inp_m, {"time": meta_m["default_time"], "threads": 4, "seed": 2026, "split_sets": True})
        mres["preset_id"] = mpid
        mres["preset_name"] = meta_m["name"]
        mf = CACHE_DIR / f"mr1_{mpid}.json"
        mf.write_text(json.dumps(mres, separators=(",", ":")), encoding="utf-8")
        print(
            f"  -> nosplit={mres['n_nosplit']} -> split={mres['n_split']} (Delta=+{mres['delta']}) "
            f"valid={mres['verify_split']['valid']} ({mf.stat().st_size//1024} KB)"
        )

    # Write static manifest for GitHub Pages (zero-backend showcase mode)
    manifest = {
        "main": [
            {**{k: v for k, v in p.items() if k != "path"}, "cached": (CACHE_DIR / f"main_{p['id']}.json").exists()}
            for p in PRESETS
            if (CACHE_DIR / f"main_{p['id']}.json").exists()
        ],
        "mr1": [
            {**{k: v for k, v in p.items() if k not in ("garment_path", "garment_inline")}, "cached": (CACHE_DIR / f"mr1_{p['id']}.json").exists()}
            for p in MR1_PRESETS
            if (CACHE_DIR / f"mr1_{p['id']}.json").exists()
        ],
        "ab_cached": {"set_000339": ["no_spoon"]} if (CACHE_DIR / "ab_set_000339_no_spoon.json").exists() else {},
    }
    (CACHE_DIR / "index.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print("[precompute] Wrote presets_cache/index.json for GitHub Pages static mode.")


# ---------------------------------------------------------------- HTTP Server

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


class DemoHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write(f"[http] {self.address_string()} {fmt % args}\n")

    def _send_bytes(self, status: int, data: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, obj: Any) -> None:
        raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send_bytes(status, raw, "application/json; charset=utf-8")

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        if length > 25 * 1024 * 1024:
            raise ValueError("Payload too large (>25 MB)")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        try:
            parsed = urlparse(self.path)
            path = parsed.path
            if path in ("/", "/index.html"):
                return self._serve_static("index.html")
            if path in ("/styles.css", "/app.js"):
                return self._serve_static(path.lstrip("/"))
            if path.startswith("/presets_cache/"):
                rel = path.split("/presets_cache/", 1)[1].strip("/")
                if "/" not in rel and ".." not in rel and rel.endswith(".json"):
                    cf = CACHE_DIR / rel
                    if cf.exists():
                        return self._send_bytes(200, cf.read_bytes(), "application/json; charset=utf-8")
                return self._send_json(404, {"error": f"Not found: {path}"})
            if path == "/api/health":
                return self._send_json(200, {"ok": True, "nest_bin": NEST_BIN.exists(), "cache_files": len(list(CACHE_DIR.glob("*.json"))) if CACHE_DIR.exists() else 0})
            if path == "/api/presets":
                main_list = [
                    {**{k: v for k, v in p.items() if k != "path"}, "cached": (CACHE_DIR / f"main_{p['id']}.json").exists()}
                    for p in PRESETS
                ]
                mr1_list = [
                    {**{k: v for k, v in p.items() if k not in ("garment_path", "garment_inline")}, "cached": (CACHE_DIR / f"mr1_{p['id']}.json").exists()}
                    for p in MR1_PRESETS
                ]
                return self._send_json(200, {"main": main_list, "mr1": mr1_list})
            if path.startswith("/api/preset/"):
                pid = path.split("/api/preset/", 1)[1].strip("/")
                cache_f = CACHE_DIR / f"main_{pid}.json"
                if cache_f.exists():
                    return self._send_bytes(200, cache_f.read_bytes(), "application/json; charset=utf-8")
                inst, meta = load_preset_instance(pid)
                payload = run_solver_core(inst, {"time": meta["default_time"], "threads": 4, "seed": 2026, "max_tilt": 8.0})
                payload["preset_id"] = pid
                payload["preset_name"] = meta["name"]
                return self._send_json(200, payload)
            if path.startswith("/api/mr1/preset/"):
                mpid = path.split("/api/mr1/preset/", 1)[1].strip("/")
                cache_f = CACHE_DIR / f"mr1_{mpid}.json"
                if cache_f.exists():
                    return self._send_bytes(200, cache_f.read_bytes(), "application/json; charset=utf-8")
                inp_m, meta_m = load_mr1_preset(mpid)
                mres = run_mr1_core(inp_m, {"time": meta_m["default_time"], "threads": 4, "seed": 2026, "split_sets": True})
                mres["preset_id"] = mpid
                mres["preset_name"] = meta_m["name"]
                return self._send_json(200, mres)
            self._send_json(404, {"error": f"Not found: {path}"})
        except Exception as exc:
            traceback.print_exc()
            self._send_json(500, {"error": str(exc)})

    def do_POST(self) -> None:
        try:
            path = urlparse(self.path).path
            body = self._read_json()

            if path == "/api/solve":
                inst = body.get("instance")
                if inst is None:
                    inst, _ = load_preset_instance(body.get("preset_id", "set_000339"))
                payload = run_solver_core(inst, body.get("opts", {}))
                return self._send_json(200, payload)

            if path == "/api/solve_stream":
                inst = body.get("instance")
                if inst is None:
                    inst, _ = load_preset_instance(body.get("preset_id", "set_000339"))
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()

                def emit(obj: dict[str, Any]) -> None:
                    line = (json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
                    self.wfile.write(line)
                    self.wfile.flush()

                try:
                    payload = run_solver_core(inst, body.get("opts", {}), on_event=emit)
                    emit({"event": "result", "data": payload})
                except Exception as exc:
                    emit({"event": "error", "error": str(exc)})
                return

            if path == "/api/ab_compare":
                preset_id = body.get("preset_id", "set_000339")
                mode = body.get("mode", "no_spoon")  # no_spoon | no_periodic | no_pairs | no_ml | tilt_0
                inst = body.get("instance")
                if inst is None:
                    inst, _ = load_preset_instance(preset_id)
                base_opts = {
                    "time": float(body.get("time", 6.0)),
                    "threads": int(body.get("threads", 4)),
                    "seed": int(body.get("seed", 2026)),
                    "max_tilt": 8.0,
                    "spoon": True,
                    "periodic": True,
                    "pairs": True,
                    "ml": True,
                }
                # Fast path for cached Hero Spoon A/B when using default 8s
                if body.get("instance") is None and preset_id == "set_000339" and mode == "no_spoon" and body.get("use_cache", True):
                    cf_full = CACHE_DIR / "main_set_000339.json"
                    cf_base = CACHE_DIR / "ab_set_000339_no_spoon.json"
                    if cf_full.exists() and cf_base.exists():
                        return self._send_json(200, {
                            "mode": mode,
                            "label_a": "Bản tắt Spoon (--no-spoon)",
                            "label_b": "Bản Full (mihu + Spoon v2)",
                            "a": json.loads(cf_base.read_text(encoding="utf-8")),
                            "b": json.loads(cf_full.read_text(encoding="utf-8")),
                        })

                opts_a = dict(base_opts)
                label_a = "Baseline"
                if mode == "no_spoon":
                    opts_a["spoon"] = False
                    label_a = "Tắt Spoon-Stacking (--no-spoon)"
                elif mode == "no_periodic":
                    opts_a["periodic"] = False
                    label_a = "Tắt Xếp Tuần Hoàn (--no-periodic)"
                elif mode == "no_pairs":
                    opts_a["pairs"] = False
                    label_a = "Tắt Ghép Cặp & Thìa (--no-pairs)"
                elif mode == "no_ml":
                    opts_a["ml"] = False
                    label_a = "Tắt LightGBM Prior (--no-ml)"
                elif mode == "tilt_0":
                    opts_a["max_tilt"] = 0.0
                    label_a = "Khóa cứng 0°/90° (--max-tilt 0)"

                res_a = run_solver_core(inst, opts_a)
                res_b = run_solver_core(inst, base_opts)
                return self._send_json(200, {
                    "mode": mode,
                    "label_a": label_a,
                    "label_b": "Bản Full (mihu C++17 + Spoon v2 + ±P + 8°)",
                    "a": res_a,
                    "b": res_b,
                })

            if path == "/api/mr1/solve":
                if "instance" in body and body["instance"]:
                    inp_m = body["instance"]
                else:
                    inp_m, _ = load_mr1_preset(body.get("preset_id", "mr1_s3_082"))
                    if body.get("sheets"):
                        inp_m = {**inp_m, "sheets": body["sheets"]}
                mres = run_mr1_core(inp_m, body.get("opts", {}))
                return self._send_json(200, mres)

            self._send_json(404, {"error": f"Not found: {path}"})
        except Exception as exc:
            traceback.print_exc()
            self._send_json(500, {"error": str(exc)})

    def _serve_static(self, filename: str) -> None:
        fpath = WEB_DIR / filename
        if not fpath.exists():
            return self._send_json(404, {"error": f"Missing file: {filename}"})
        ctype = CONTENT_TYPES.get(fpath.suffix, "application/octet-stream")
        self._send_bytes(200, fpath.read_bytes(), ctype)


def main() -> None:
    ap = argparse.ArgumentParser(description="NestFlow Studio Demo Server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--precompute", action="store_true", help="Precompute showcase cache and exit")
    args = ap.parse_args()

    if args.precompute:
        precompute_showcase_cache()
        return

    srv = ThreadingHTTPServer((args.host, args.port), DemoHandler)
    print(f"NestFlow Studio ready at http://{args.host}:{args.port} (nest={NEST_BIN.name})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down NestFlow Studio...")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
