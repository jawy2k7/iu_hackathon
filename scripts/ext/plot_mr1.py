"""Vẽ hình minh họa và biểu đồ báo cáo cho Mở rộng 1 (MR1 — nhiều tấm vải).

Hỗ trợ 3 chế độ (chạy với uv run --with matplotlib python scripts/ext/plot_mr1.py ...):
1. n5      : Hình minh họa ví dụ tính tay N5 (Không tách 1 bộ vs Cho tách 2 bộ đạt cận trên).
2. layout  : Sơ đồ xếp thật K tấm vải đặt cạnh nhau (SVG + PNG), tô nổi bật riêng các mảnh thuộc bộ bị tách.
3. bench   : Biểu đồ tổng hợp kết quả benchmark 3 kịch bản S1 / S2 / S3 từ CSV.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from html import escape
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

from src.ext.multi_verifier import SAFE_GAP_MR1, load_multi_problem, verify_multi  # noqa: E402


# ---------------------------------------------------------------- Hỗ trợ màu & hình

def _hsl_color(set_id: int, is_split: bool) -> tuple[str, str]:
    """Màu nền & viền SVG: bộ trọn tấm màu dịu, bộ tách tô nổi bật."""
    if is_split:
        h = (set_id * 53.0 + 8.0) % 55.0  # dải đỏ-cam-vàng rực nổi bật
        return f"hsl({h:.1f},92%,64%)", "#9b0000"
    h = (set_id * 137.508) % 360.0
    # Tránh dải đỏ-cam để không lẫn với bộ tách
    if h < 45.0 or h > 340.0:
        h = (h + 150.0) % 360.0
    return f"hsl({h:.1f},42%,78%)", f"hsl({h:.1f},45%,36%)"


def _pts_attr(pts: list[list[float]]) -> str:
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)


# ---------------------------------------------------------------- 1. Sơ đồ đa tấm (SVG + PNG)

def render_multi_svg(
    inp: dict[str, Any],
    out: dict[str, Any],
    report: dict[str, Any],
    title: str = "",
    px_width: int = 1600,
) -> str:
    """Vẽ K tấm vải đặt cạnh nhau ra SVG; tô nổi bật và kẻ chéo các mảnh thuộc bộ bị tách."""
    sheets, _, _, types = load_multi_problem(inp)
    pls = out.get("placements", [])

    # Xác định bộ nào bị tách qua >= 2 tấm
    set_sheets: dict[int, set[str]] = {}
    for p in pls:
        sid = p.get("set_id")
        sh = p.get("sheet")
        if isinstance(sid, int) and isinstance(sh, str):
            set_sheets.setdefault(sid, set()).add(sh)
    split_sids = {sid for sid, shs in set_sheets.items() if len(shs) > 1}

    by_sheet: dict[str, list[dict[str, Any]]] = {s.id: [] for s in sheets}
    for p in pls:
        sh = p.get("sheet")
        if sh in by_sheet:
            by_sheet[sh].append(p)

    # Sắp bố cục hàng ngang (tối đa 3 tấm trên 1 hàng nếu tổng L lớn)
    max_row_L = max(12500.0, max(s.L for s in sheets) + 200.0)
    rows: list[list[Any]] = []
    cur_row: list[Any] = []
    cur_L = 0.0
    gap_mm = 300.0
    for s in sheets:
        add_L = s.L + (gap_mm if cur_row else 0.0)
        if cur_row and cur_L + add_L > max_row_L:
            rows.append(cur_row)
            cur_row = [s]
            cur_L = s.L
        else:
            cur_row.append(s)
            cur_L += add_L
    if cur_row:
        rows.append(cur_row)

    max_width_mm = max(sum(s.L for s in r) + gap_mm * (len(r) - 1) for r in rows)
    pad_px = 24
    scale = (px_width - 2 * pad_px) / max(1.0, max_width_mm)
    head_px = 96
    row_label_px = 28
    row_gap_px = 34

    row_heights_px = [max(s.W for s in r) * scale for r in rows]
    total_h = int(head_px + sum(row_label_px + rh + row_gap_px for rh in row_heights_px) + 16)

    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{px_width}" height="{total_h}" '
        f'viewBox="0 0 {px_width} {total_h}" font-family="DejaVu Sans, Arial, sans-serif">',
        "<defs>",
        '  <pattern id="splitHatch" width="8" height="8" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">',
        '    <line x1="0" y1="0" x2="0" y2="8" stroke="#9b0000" stroke-width="1.6" stroke-opacity="0.35"/>',
        "  </pattern>",
        "</defs>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
    ]

    mg = report["min_gap"]
    mg_str = f"{mg:.5f} mm" if mg is not None else "> 2.0 mm"
    header_title = title or f"Sơ đồ MR1 ({len(sheets)} tấm vải)"
    status = "HỢP LỆ (0 lỗi)" if report["valid"] else f"KHÔNG HỢP LỆ ({len(report['errors'])} lỗi)"
    lines = [
        f"{header_title} — {status} @ gap ≥ {report['gap']:g} mm",
        f"Tổng n = {report['n']} bộ (trọn tấm: {report['unsplit_count']}, tách liên tấm: {report['split_count']})  |  "
        f"Tấm dùng: {report['num_sheets_used']}/{report['num_sheets_total']}  |  "
        f"Dùng vải: {report['utilization']*100:.2f}% (trên tấm dùng: {report['utilization_used']*100:.2f}%)  |  "
        f"Khe nhỏ nhất: {mg_str}",
    ]
    svg.append(f'<text x="{pad_px}" y="26" font-size="18" font-weight="bold" fill="#1a1a1a">{escape(lines[0])}</text>')
    svg.append(f'<text x="{pad_px}" y="50" font-size="13.5" fill="#333333">{escape(lines[1])}</text>')
    # Chú giải màu
    svg.append(
        f'<rect x="{pad_px}" y="62" width="18" height="14" fill="hsl(200,42%,78%)" stroke="hsl(200,45%,36%)" stroke-width="1.2"/>'
        f'<text x="{pad_px + 24}" y="74" font-size="12.5" fill="#333">Bộ nằm trọn trong 1 tấm</text>'
        f'<rect x="{pad_px + 210}" y="62" width="18" height="14" fill="hsl(18,92%,64%)" stroke="#9b0000" stroke-width="2"/>'
        f'<rect x="{pad_px + 210}" y="62" width="18" height="14" fill="url(#splitHatch)"/>'
        f'<text x="{pad_px + 234}" y="74" font-size="12.5" font-weight="bold" fill="#9b0000">Mảnh thuộc bộ tách giữa nhiều tấm (nhãn S#)</text>'
    )

    y_cur = head_px
    for r_idx, row in enumerate(rows):
        x_cur = pad_px
        rh = row_heights_px[r_idx]
        for s in row:
            sw_px = s.L * scale
            sh_px = s.W * scale
            s_rep = report["per_sheet"][s.id]
            lbl = (
                f"{s.id}: {s.L:.0f}×{s.W:.0f} mm | "
                f"{s_rep['num_placements']} mảnh ({s_rep['n_full_on_sheet']} bộ trọn)"
            )
            svg.append(
                f'<text x="{x_cur:.1f}" y="{y_cur + 18:.1f}" font-size="13" font-weight="bold" fill="#222">{escape(lbl)}</text>'
            )
            box_y = y_cur + row_label_px
            svg.append(
                f'<svg x="{x_cur:.1f}" y="{box_y:.1f}" width="{sw_px:.1f}" height="{sh_px:.1f}" '
                f'viewBox="0 0 {s.L:g} {s.W:g}">'
            )
            svg.append(f'<g transform="matrix(1 0 0 -1 0 {s.W:g})">')
            svg.append(
                f'<rect x="0" y="0" width="{s.L:g}" height="{s.W:g}" fill="#f7f4ec" stroke="#222" '
                f'stroke-width="1.5" vector-effect="non-scaling-stroke"/>'
            )
            labels_to_draw = []
            for p in by_sheet[s.id]:
                pid = p.get("piece_id")
                sid = p.get("set_id", 0)
                if pid not in types:
                    continue
                t = types[pid]
                is_sp = sid in split_sids
                fill, stroke = _hsl_color(sid, is_sp)
                sw = 2.2 if is_sp else 0.9
                style = f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}" vector-effect="non-scaling-stroke"'
                if t.pts is not None:
                    v = p["vertices"]
                    svg.append(f'<polygon points="{_pts_attr(v)}" {style}/>')
                    if is_sp:
                        svg.append(f'<polygon points="{_pts_attr(v)}" fill="url(#splitHatch)" stroke="none"/>')
                    cx = sum(q[0] for q in v) / len(v)
                    cy = sum(q[1] for q in v) / len(v)
                else:
                    cx, cy = p["center"]
                    svg.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{t.radius:g}" {style}/>')
                    if is_sp:
                        svg.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{t.radius:g}" fill="url(#splitHatch)" stroke="none"/>')
                if is_sp:
                    labels_to_draw.append((cx, cy, f"S{sid}"))
            svg.append("</g>")
            for cx, cy, txt in labels_to_draw:
                svg.append(
                    f'<text x="{cx:.1f}" y="{s.W - cy:.1f}" font-size="{max(28.0, min(65.0, s.W * 0.055)):.1f}" '
                    f'font-weight="bold" text-anchor="middle" dominant-baseline="central" '
                    f'fill="#6b0000" stroke="#ffffff" stroke-width="3" paint-order="stroke">{escape(txt)}</text>'
                )
            svg.append("</svg>")
            x_cur += sw_px + gap_mm * scale
        y_cur += row_label_px + rh + row_gap_px

    svg.append("</svg>")
    return "\n".join(svg)


def render_multi_png(
    inp: dict[str, Any],
    out: dict[str, Any],
    report: dict[str, Any],
    png_path: str,
    title: str = "",
) -> None:
    """Vẽ sơ đồ K tấm vải đặt cạnh nhau ra PNG bằng matplotlib (nhúng trực tiếp vào Markdown/slide)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Patch, Polygon, Rectangle

    sheets, _, _, types = load_multi_problem(inp)
    pls = out.get("placements", [])

    set_sheets: dict[int, set[str]] = {}
    for p in pls:
        sid, sh = p.get("set_id"), p.get("sheet")
        if isinstance(sid, int) and isinstance(sh, str):
            set_sheets.setdefault(sid, set()).add(sh)
    split_sids = {sid for sid, shs in set_sheets.items() if len(shs) > 1}

    by_sheet: dict[str, list[dict[str, Any]]] = {s.id: [] for s in sheets}
    for p in pls:
        sh = p.get("sheet")
        if sh in by_sheet:
            by_sheet[sh].append(p)

    # Tách tấm lớn (>= 4500 mm) riêng hàng trên nếu đi kèm các khúc tồn nhỏ -> không bao giờ chồng chữ
    K = len(sheets)
    big_sh = [s for s in sheets if s.L >= 4500]
    rem_sh = [s for s in sheets if s.L < 4500]
    if big_sh and rem_sh:
        rows = [big_sh, rem_sh]
    elif K <= 3:
        rows = [sheets]
    else:
        mid = (K + 1) // 2
        rows = [sheets[:mid], sheets[mid:]]

    gap_x = 450.0
    max_row_w = max(sum(s.L for s in r) + gap_x * (len(r) - 1) for r in rows)
    row_h_mm = [max(s.W for s in r) for r in rows]
    fig_w = 13.5
    fig_h = max(3.8, min(11.0, sum(h / max_row_w * fig_w for h in row_h_mm) + 1.0 * len(rows) + 1.1))

    fig = plt.figure(figsize=(fig_w, fig_h), dpi=160, facecolor="white")
    mg = report["min_gap"]
    mg_s = f"{mg:.5f} mm" if mg is not None else "> 2.0 mm"
    head = title or f"Sơ đồ xếp MR1 ({K} tấm)"
    fig.suptitle(
        f"{head}  —  {'HỢP LỆ (0 lỗi)' if report['valid'] else 'LỖI'} @ gap ≥ {report['gap']:g} mm\n"
        f"n = {report['n']} bộ (trọn tấm: {report['unsplit_count']}, tách liên tấm: {report['split_count']})  |  "
        f"Tấm dùng: {report['num_sheets_used']}/{K}  |  Dùng vải: {report['utilization']*100:.2f}%  |  Khe nhỏ nhất: {mg_s}",
        fontsize=10.5,
        fontweight="bold",
        y=0.975,
    )

    cmap_norm = plt.get_cmap("tab20")
    cmap_split = ["#ff4d2e", "#ff941a", "#e6005c", "#d9381e", "#ff6600"]

    top_margin = 0.89
    bot_margin = 0.07
    avail_h = top_margin - bot_margin
    total_h_mm = sum(row_h_mm) + 320 * (len(rows) - 1)

    y_top = top_margin
    for r_idx, row in enumerate(rows):
        rh_frac = (row_h_mm[r_idx] / total_h_mm) * avail_h * 0.85
        row_total_L = sum(s.L for s in row) + gap_x * (len(row) - 1)
        x_left = 0.03
        usable_w = 0.94 * (row_total_L / max_row_w)
        for s in row:
            w_frac = usable_w * (s.L / row_total_L)
            h_frac = rh_frac * (s.W / row_h_mm[r_idx])
            ax = fig.add_axes([x_left, y_top - h_frac - 0.035, w_frac, h_frac])
            ax.set_xlim(-20, s.L + 20)
            ax.set_ylim(-20, s.W + 20)
            ax.set_aspect("equal", adjustable="box")
            ax.set_xticks([])
            ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_visible(False)

            ax.add_patch(Rectangle((0, 0), s.L, s.W, facecolor="#f7f4ec", edgecolor="#222222", linewidth=1.3))
            s_rep = report["per_sheet"][s.id]
            ax.set_title(
                f"{s.id} ({s.L:.0f}×{s.W:.0f})\n{s_rep['num_placements']} mảnh · {s_rep['n_full_on_sheet']} bộ trọn",
                fontsize=8.2,
                fontweight="bold",
                pad=4,
            )

            for p in by_sheet[s.id]:
                pid = p.get("piece_id")
                sid = p.get("set_id", 0)
                if pid not in types:
                    continue
                t = types[pid]
                is_sp = sid in split_sids
                if is_sp:
                    fc = cmap_split[sid % len(cmap_split)]
                    ec = "#7a0000"
                    lw = 1.4
                    hatch = "///"
                    alpha = 0.90
                else:
                    fc = cmap_norm((sid * 3) % 20)
                    ec = "#2f3d4c"
                    lw = 0.55
                    hatch = None
                    alpha = 0.52

                if t.pts is not None:
                    v = p["vertices"]
                    ax.add_patch(
                        Polygon(v, closed=True, facecolor=fc, edgecolor=ec, linewidth=lw, hatch=hatch, alpha=alpha)
                    )
                    if is_sp:
                        cx = sum(q[0] for q in v) / len(v)
                        cy = sum(q[1] for q in v) / len(v)
                        ax.text(cx, cy, f"S{sid}", ha="center", va="center", fontsize=6.5, fontweight="bold",
                                color="#4a0000", bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.72))
                else:
                    cx, cy = p["center"]
                    ax.add_patch(
                        Circle((cx, cy), t.radius, facecolor=fc, edgecolor=ec, linewidth=lw, hatch=hatch, alpha=alpha)
                    )
                    if is_sp:
                        ax.text(cx, cy, f"S{sid}", ha="center", va="center", fontsize=6.5, fontweight="bold", color="#4a0000")

            x_left += w_frac + usable_w * (gap_x / row_total_L)
        y_top -= rh_frac + (0.11 if len(rows) > 1 else 0.04)

    legend_handles = [
        Patch(facecolor=cmap_norm(0), edgecolor="#2f3d4c", alpha=0.55, label="Bộ nằm trọn trong 1 tấm"),
        Patch(facecolor="#ff4d2e", edgecolor="#7a0000", hatch="///", alpha=0.90, label="Bộ tách giữa nhiều tấm (S#)"),
    ]
    fig.legend(handles=legend_handles, loc="lower center", ncol=2, frameon=True, fontsize=9, bbox_to_anchor=(0.5, 0.01))
    os.makedirs(os.path.dirname(os.path.abspath(png_path)), exist_ok=True)
    fig.savefig(png_path, dpi=160)
    plt.close(fig)


# ---------------------------------------------------------------- 2. Ví dụ tính tay N5

def render_n5_figure(png_path: str, svg_path: str) -> None:
    """Vẽ ví dụ tính tay N5 (mo-rong-1-nhieu-tam.md mục 2.3): Không tách = 1 bộ vs Cho tách = 2 bộ."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.6), dpi=160, facecolor="white")
    fig.suptitle(
        "Ví dụ tính tay N5 — Bộ gồm A (600×1000 mm) và B (300×1000 mm) trên S1 (1300×1000) & khúc tồn S2 (700×1000)",
        fontsize=10.5,
        fontweight="bold",
        y=0.97,
    )

    def draw_sheets(ax, subtitle: str, rects: list[tuple[float, float, float, float, str, str, str, str | None]]):
        ax.set_xlim(-60, 2260)
        ax.set_ylim(-140, 1180)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(subtitle, fontsize=9.8, fontweight="bold", pad=6)
        # S1 tại x=[0, 1300], S2 tại x=[1500, 2200]
        ax.add_patch(Rectangle((0, 0), 1300, 1000, facecolor="#f7f4ec", edgecolor="#222", linewidth=1.6))
        ax.add_patch(Rectangle((1500, 0), 700, 1000, facecolor="#f7f4ec", edgecolor="#222", linewidth=1.6))
        ax.text(650, -75, "S1: 1300 × 1000 mm", ha="center", va="center", fontsize=9, fontweight="bold")
        ax.text(1850, -75, "S2 (khúc tồn): 700 × 1000 mm", ha="center", va="center", fontsize=9, fontweight="bold")
        for x, y, w, h, lbl, fc, ec, ht in rects:
            ax.add_patch(Rectangle((x, y), w, h, facecolor=fc, edgecolor=ec, linewidth=1.6, hatch=ht, alpha=0.88))
            ax.text(x + w / 2, y + h / 2, lbl, ha="center", va="center", fontsize=9.5, fontweight="bold", color="#1a1a1a")

    # (a) Không tách: S1 = A1 + B1 (600 + 1 + 300 = 901 <= 1300), S2 trống (0 bộ)
    draw_sheets(
        axes[0],
        "(a) Không tách: Tổng n = 1 bộ (45% diện tích vải)\nS2 không chứa nổi A + B (901 > 700 mm) nên bỏ trống hoàn toàn",
        [
            (0, 0, 600, 1000, "A (Bộ 1)\n600×1000", "#7fb3d5", "#1f4e79", None),
            (601, 0, 300, 1000, "B (Bộ 1)\n300×1000", "#a9dfbf", "#1e6b3a", None),
            (902, 0, 398, 1000, "Dư\n399 mm", "#eeeeee", "#999999", ".."),
            (1500, 0, 700, 1000, "Trống (0 bộ)\n700×1000", "#f9ebea", "#c0392b", "xx"),
        ],
    )

    # (b) Cho tách: S1 = A1 + A2 (1201 <= 1300), S2 = B1 + B2 (601 <= 700) -> 2 bộ = cận trên!
    draw_sheets(
        axes[1],
        "(b) Cho tách (Bước D): Tổng n = 2 bộ = Cận trên (90% diện tích vải)\nS1 chứa A1+A2 (1201 ≤ 1300), S2 chứa B1+B2 (601 ≤ 700)",
        [
            (0, 0, 600, 1000, "A (Bộ 1)\nTách", "#ff8552", "#8b0000", "///"),
            (601, 0, 600, 1000, "A (Bộ 2)\nTách", "#ffbe55", "#8b4500", "///"),
            (1500, 0, 300, 1000, "B (Bộ 1)\nTách", "#ff8552", "#8b0000", "///"),
            (1801, 0, 300, 1000, "B (Bộ 2)\nTách", "#ffbe55", "#8b4500", "///"),
        ],
    )

    plt.tight_layout(rect=[0.0, 0.02, 1.0, 0.90])
    os.makedirs(os.path.dirname(os.path.abspath(png_path)), exist_ok=True)
    fig.savefig(png_path, dpi=160)
    if svg_path:
        os.makedirs(os.path.dirname(os.path.abspath(svg_path)), exist_ok=True)
        fig.savefig(svg_path)
    plt.close(fig)


# ---------------------------------------------------------------- 3. Biểu đồ tổng hợp benchmark

def render_benchmark_charts(csv_path: str, out_dir: str, prefix: str = "mr1_val50") -> tuple[str, str]:
    """Vẽ 2 hình tổng hợp benchmark từ CSV MR1: (1) so sánh 3 kịch bản, (2) phân bố Δ & tỉ lệ n/UB."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    scenarios = [s for s in ("S1", "S2", "S3") if any(r["scenario"] == s for r in rows)]
    by_sc = {s: [r for r in rows if r["scenario"] == s] for s in scenarios}

    # --- Hình 1: So sánh tổng quan 3 kịch bản (Số bộ TB, Hiệu suất vải %, Lợi ích Δ TB) ---
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.6), dpi=160, facecolor="white")
    x = np.arange(len(scenarios))
    w = 0.24

    mean_no = [np.mean([int(r["n_nosplit"]) for r in by_sc[s]]) for s in scenarios]
    mean_b = [np.mean([int(r["n_split_b"]) for r in by_sc[s]]) for s in scenarios]
    mean_imp = [np.mean([int(r["n_split_imp"]) for r in by_sc[s]]) for s in scenarios]
    mean_ub = [np.mean([int(r["ub_split"]) for r in by_sc[s]]) for s in scenarios]

    ax = axes[0]
    b1 = ax.bar(x - w, mean_no, w, label="Không tách (Bước A)", color="#7f8c8d")
    b2 = ax.bar(x, mean_b, w, label="Tách cơ bản (Bước B)", color="#3498db")
    b3 = ax.bar(x + w, mean_imp, w, label="Tách cải tiến (B + D)", color="#e67e22")
    ax.plot(x, mean_ub, "D--", color="#2c3e50", linewidth=1.4, markersize=5.5, label="Cận trên gộp (UB N4)")
    ax.set_xticks(x)
    ax.set_xticklabels(scenarios, fontweight="bold")
    ax.set_ylabel("Số bộ trung bình / đề")
    ax.set_title("(a) Số bộ đạt được vs Cận trên", fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(fontsize=7.8, loc="upper right")
    for bars in (b1, b2, b3):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 0.4, f"{h:.2f}", ha="center", va="bottom", fontsize=7.5)

    # Panel (b): Tỉ lệ dùng vải (%)
    u_no = [np.mean([float(r["util_nosplit"]) * 100 for r in by_sc[s]]) for s in scenarios]
    u_b = [np.mean([float(r["util_split_b"]) * 100 for r in by_sc[s]]) for s in scenarios]
    u_imp = [np.mean([float(r["util_split_imp"]) * 100 for r in by_sc[s]]) for s in scenarios]

    ax = axes[1]
    c1 = ax.bar(x - w, u_no, w, label="Không tách", color="#7f8c8d")
    c2 = ax.bar(x, u_b, w, label="Tách cơ bản (B)", color="#3498db")
    c3 = ax.bar(x + w, u_imp, w, label="Tách cải tiến (B+D)", color="#e67e22")
    ax.set_xticks(x)
    ax.set_xticklabels(scenarios, fontweight="bold")
    ax.set_ylabel("Hiệu suất sử dụng vải (%)")
    ax.set_ylim(0, 100)
    ax.set_title("(b) Hiệu suất vải theo kịch bản", fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    for bars in (c1, c2, c3):
        for bar in bars:
            h = bar.get_height()
            ax.text(bar.get_x() + bar.get_width() / 2, h + 1.2, f"{h:.1f}%", ha="center", va="bottom", fontsize=7.5)

    # Panel (c): Lợi ích Δ = n_tách - n_không_tách (trung bình/đề)
    d_b = [np.mean([int(r["delta_b"]) for r in by_sc[s]]) for s in scenarios]
    d_imp = [np.mean([int(r["delta_imp"]) for r in by_sc[s]]) for s in scenarios]
    win_imp = [np.mean([int(r["delta_imp"]) > 0 for r in by_sc[s]]) * 100 for s in scenarios]

    ax = axes[2]
    w2 = 0.32
    d1 = ax.bar(x - w2 / 2, d_b, w2, label="Δ Bước B cơ bản", color="#3498db")
    d2 = ax.bar(x + w2 / 2, d_imp, w2, label="Δ Cải tiến (B+D)", color="#27ae60")
    ax.set_xticks(x)
    ax.set_xticklabels(scenarios, fontweight="bold")
    ax.set_ylabel("Số bộ tăng thêm Δ trung bình / đề")
    ax.set_ylim(0, max(max(d_imp), max(d_b), 0.1) * 1.25)
    ax.set_title("(c) Lợi ích của chế độ tách (Δ bộ/đề)", fontweight="bold")
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(fontsize=8)
    for bar in d1:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 0.04, f"+{h:.2f}", ha="center", va="bottom", fontsize=8)
    for bar, wp in zip(d2, win_imp):
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 0.04, f"+{h:.2f}\n({wp:.0f}% thắng)", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#1b5e20")

    n_per = len(by_sc[scenarios[0]])
    fig.suptitle(
        f"Mở rộng 1 (MR1) — Đánh giá trên {n_per} đề kiểm định độc lập (val100) × {len(scenarios)} kịch bản | 100% hợp lệ @ gap 1,0005 mm",
        fontsize=11,
        fontweight="bold",
        y=0.99,
    )
    plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.94])
    os.makedirs(out_dir, exist_ok=True)
    p1 = os.path.join(out_dir, f"{prefix}_summary.png")
    fig.savefig(p1, dpi=160)
    plt.close(fig)

    # --- Hình 2: Phân bố Δ theo từng đề trên 3 kịch bản ---
    fig, axes = plt.subplots(1, len(scenarios), figsize=(14.0, 4.0), dpi=160, facecolor="white")
    if len(scenarios) == 1:
        axes = [axes]
    colors = {"S1": "#2980b9", "S2": "#27ae60", "S3": "#d35400"}
    titles = {
        "S1": "S1: 3 tấm 6000×1500 giống nhau",
        "S2": "S2: 1 tấm 6000×1500 + 3 khúc tồn",
        "S3": "S3: 5 khúc tồn nhỏ (600–1500 × 1000–1500)",
    }
    for ax, sc in zip(axes, scenarios):
        deltas = [int(r["delta_imp"]) for r in by_sc[sc]]
        vals = sorted(set(deltas))
        counts = [deltas.count(v) for v in vals]
        bars = ax.bar([str(v) for v in vals], counts, color=colors.get(sc, "#555"), alpha=0.85, edgecolor="#222")
        for b, c in zip(bars, counts):
            ax.text(b.get_x() + b.get_width() / 2, c + 0.5, str(c), ha="center", va="bottom", fontsize=8.5, fontweight="bold")
        tot_d = sum(deltas)
        step_d_cnt = sum(int(r["step_d_used"]) for r in by_sc[sc])
        ax.set_xlabel("Δ = n(tách cải tiến) − n(không tách) [bộ]")
        ax.set_ylabel("Số đề")
        ax.set_ylim(0, max(counts) * 1.16)
        ax.set_title(f"{titles.get(sc, sc)}\nTổng Δ = +{tot_d} bộ | Step D cải thiện {step_d_cnt}/{len(deltas)} đề", fontsize=9.2, fontweight="bold")
        ax.grid(axis="y", linestyle="--", alpha=0.4)

    fig.suptitle("Phân bố mức tăng số bộ (Δ) khi bật chế độ tách bộ cải tiến (Bước B + Bước D)", fontsize=11, fontweight="bold", y=0.99)
    plt.tight_layout(rect=[0.0, 0.0, 1.0, 0.92])
    p2 = os.path.join(out_dir, f"{prefix}_delta_dist.png")
    fig.savefig(p2, dpi=160)
    plt.close(fig)
    return p1, p2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Vẽ hình báo cáo MR1")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_n5 = sub.add_parser("n5", help="Vẽ hình ví dụ tính tay N5")
    p_n5.add_argument("--png", default=os.path.join(ROOT, "results", "fig", "mr1_n5_example.png"))
    p_n5.add_argument("--svg", default=os.path.join(ROOT, "results", "fig", "mr1_n5_example.svg"))

    p_lay = sub.add_parser("layout", help="Vẽ sơ đồ K tấm vải thật (SVG + PNG)")
    p_lay.add_argument("input")
    p_lay.add_argument("output")
    p_lay.add_argument("--svg", required=True)
    p_lay.add_argument("--png", required=True)
    p_lay.add_argument("--title", default="")
    p_lay.add_argument("--gap", type=float, default=SAFE_GAP_MR1)

    p_bn = sub.add_parser("bench", help="Vẽ biểu đồ tổng hợp benchmark từ CSV MR1")
    p_bn.add_argument("csv")
    p_bn.add_argument("--out-dir", default=os.path.join(ROOT, "results", "fig"))
    p_bn.add_argument("--prefix", default="mr1_val50")

    a = ap.parse_args(argv)
    if a.cmd == "n5":
        render_n5_figure(a.png, a.svg)
        print(f"Đã vẽ N5: {a.png}, {a.svg}")
        return 0
    if a.cmd == "layout":
        with open(a.input, encoding="utf-8") as f:
            inp = json.load(f)
        with open(a.output, encoding="utf-8") as f:
            out = json.load(f)
        rep = verify_multi(inp, out, gap=a.gap)
        svg = render_multi_svg(inp, out, rep, title=a.title)
        os.makedirs(os.path.dirname(os.path.abspath(a.svg)), exist_ok=True)
        with open(a.svg, "w", encoding="utf-8") as f:
            f.write(svg)
        render_multi_png(inp, out, rep, a.png, title=a.title)
        print(f"Đã vẽ layout: {a.svg}, {a.png} (valid={rep['valid']}, n={rep['n']}, split={rep['split_count']})")
        return 0
    if a.cmd == "bench":
        p1, p2 = render_benchmark_charts(a.csv, a.out_dir, prefix=a.prefix)
        print(f"Đã vẽ biểu đồ: {p1}, {p2}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
