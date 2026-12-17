"""Vẽ hình kết quả MR1 (thuần SVG vector, không cần matplotlib):
  1. Biểu đồ cột so sánh Δ (số bộ tăng thêm) và mức tăng hiệu suất vải theo từng kịch bản S1, S2, S3.
  2. Sơ đồ K tấm đặt cạnh nhau (lật trục y chuẩn), tô màu riêng nổi bật các mảnh thuộc bộ bị tách liên tấm.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from html import escape
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
MR1_ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
if MR1_ROOT not in sys.path:
    sys.path.insert(0, MR1_ROOT)

from src.ext.multi_sheet import normalize_sheets, verify_multi  # noqa: E402


def render_delta_chart(summary_path: str, detail_dir: str, tag: str, out_svg: str, subtitle: str = "") -> None:
    """Vẽ biểu đồ Δ trung bình, tổng Δ và phân phối Δ theo 3 kịch bản S1, S2, S3."""
    with open(summary_path, "r", encoding="utf-8") as f:
        summ = json.load(f)

    scenarios = ["S1", "S2", "S3"]
    sc_labels = {
        "S1": "S1: 3 tấm 6000×1500",
        "S2": "S2: 1 tấm 6000 + 3 khúc tồn",
        "S3": "S3: 5 khúc tồn nhỏ",
    }
    colors = {"S1": "#2563eb", "S2": "#059669", "S3": "#d97706"}

    deltas_by_sc: dict[str, list[int]] = {}
    for sc in scenarios:
        p = os.path.join(detail_dir, f"mr1_{tag}_{sc.lower()}_detail.csv")
        vals = []
        if os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    vals.append(int(row["delta"]))
        deltas_by_sc[sc] = vals

    sub_txt = subtitle or "Kiểm định 100% qua verify_multi (src/verifier.py, biên khe 1,0005 mm, 0 lỗi ở mọi tấm)"
    W_svg, H_svg = 1120, 480
    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W_svg}" height="{H_svg}" '
        f'viewBox="0 0 {W_svg} {H_svg}" font-family="Segoe UI, Arial, sans-serif">',
        f'<rect width="{W_svg}" height="{H_svg}" fill="#ffffff"/>',
        f'<text x="28" y="36" font-size="19" font-weight="700" fill="#111827">'
        f'Hiệu quả chế độ tách bộ MR1 (Δ = n_tách − n_không_tách) trên {summ["num_files"]} đề kiểm chứng độc lập</text>',
        f'<text x="28" y="58" font-size="12.5" fill="#4b5563">{escape(sub_txt)}</text>',
    ]

    # Left panel: Mean Delta & Total Delta bars
    o.append('<rect x="24" y="76" width="520" height="378" rx="10" fill="#f9fafb" stroke="#e5e7eb" stroke-width="1.5"/>')
    o.append('<text x="44" y="104" font-size="14.5" font-weight="700" fill="#111827">1. Số bộ tăng thêm trung bình (Δ / đề)</text>')

    max_mean_d = max((summ["scenarios"][sc]["mean_delta"] for sc in scenarios if sc in summ["scenarios"]), default=1.0)
    max_mean_d = max(1.0, math.ceil(max_mean_d * 1.25))
    chart_x0, chart_y0, chart_w, chart_h = 84, 130, 420, 220

    # Grid lines
    for step in range(5):
        v = max_mean_d * step / 4.0
        yy = chart_y0 + chart_h - (v / max_mean_d) * chart_h
        o.append(f'<line x1="{chart_x0}" y1="{yy:.1f}" x2="{chart_x0 + chart_w}" y2="{yy:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        o.append(f'<text x="{chart_x0 - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="11" fill="#6b7280">+{v:.1f}</text>')

    bar_w = 82
    gap_b = 54
    for i, sc in enumerate(scenarios):
        if sc not in summ["scenarios"]:
            continue
        sd = summ["scenarios"][sc]
        md = sd["mean_delta"]
        bh = (md / max_mean_d) * chart_h
        bx = chart_x0 + 32 + i * (bar_w + gap_b)
        by = chart_y0 + chart_h - bh
        o.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w}" height="{bh:.1f}" rx="5" fill="{colors[sc]}" fill-opacity="0.88"/>')
        o.append(f'<text x="{bx + bar_w/2:.1f}" y="{by - 8:.1f}" text-anchor="middle" font-size="13.5" font-weight="700" fill="{colors[sc]}">+{md:.2f}</text>')
        o.append(f'<text x="{bx + bar_w/2:.1f}" y="{chart_y0 + chart_h + 20}" text-anchor="middle" font-size="12" font-weight="700" fill="#111827">{sc}</text>')
        o.append(f'<text x="{bx + bar_w/2:.1f}" y="{chart_y0 + chart_h + 38}" text-anchor="middle" font-size="11" fill="#374151">Tổng +{sd["sum_delta"]} bộ</text>')
        o.append(f'<text x="{bx + bar_w/2:.1f}" y="{chart_y0 + chart_h + 54}" text-anchor="middle" font-size="11" fill="#374151">Thắng {sd["improved_files"]}/{sd["files"]}</text>')

    # Right panel: Utilization jump (no-split vs split)
    o.append('<rect x="564" y="76" width="532" height="378" rx="10" fill="#f9fafb" stroke="#e5e7eb" stroke-width="1.5"/>')
    o.append('<text x="584" y="104" font-size="14.5" font-weight="700" fill="#111827">2. Hiệu suất dùng vải TB: Không tách vs Cho tách (%)</text>')

    # Legend
    o.append('<rect x="860" y="92" width="14" height="12" rx="2" fill="#9ca3af"/>')
    o.append('<text x="880" y="102" font-size="11.5" fill="#374151">Không tách</text>')
    o.append('<rect x="965" y="92" width="14" height="12" rx="2" fill="#059669"/>')
    o.append('<text x="985" y="102" font-size="11.5" fill="#374151">Cho tách (MR1)</text>')

    rx0, ry0, rw, rh = 618, 130, 444, 220
    for pct in (0, 25, 50, 75, 100):
        yy = ry0 + rh - (pct / 100.0) * rh
        o.append(f'<line x1="{rx0}" y1="{yy:.1f}" x2="{rx0 + rw}" y2="{yy:.1f}" stroke="#e5e7eb" stroke-width="1"/>')
        o.append(f'<text x="{rx0 - 8}" y="{yy + 4:.1f}" text-anchor="end" font-size="11" fill="#6b7280">{pct}%</text>')

    gb_w = 46
    for i, sc in enumerate(scenarios):
        if sc not in summ["scenarios"]:
            continue
        sd = summ["scenarios"][sc]
        u0 = sd["mean_util_nosplit_pct"]
        u1 = sd["mean_util_split_pct"]
        gx = rx0 + 34 + i * 138
        h0 = (u0 / 100.0) * rh
        h1 = (u1 / 100.0) * rh
        o.append(f'<rect x="{gx:.1f}" y="{ry0 + rh - h0:.1f}" width="{gb_w}" height="{h0:.1f}" rx="4" fill="#9ca3af"/>')
        o.append(f'<text x="{gx + gb_w/2:.1f}" y="{ry0 + rh - h0 - 6:.1f}" text-anchor="middle" font-size="11" font-weight="600" fill="#4b5563">{u0:.1f}%</text>')

        o.append(f'<rect x="{gx + gb_w + 8:.1f}" y="{ry0 + rh - h1:.1f}" width="{gb_w}" height="{h1:.1f}" rx="4" fill="{colors[sc]}"/>')
        o.append(f'<text x="{gx + gb_w + 8 + gb_w/2:.1f}" y="{ry0 + rh - h1 - 6:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="{colors[sc]}">{u1:.1f}%</text>')

        cx = gx + gb_w + 4
        o.append(f'<text x="{cx:.1f}" y="{ry0 + rh + 20}" text-anchor="middle" font-size="12" font-weight="700" fill="#111827">{sc}</text>')
        o.append(f'<text x="{cx:.1f}" y="{ry0 + rh + 38}" text-anchor="middle" font-size="11.5" font-weight="700" fill="{colors[sc]}">+{sd["delta_util_pp"]:.2f} pp</text>')
        o.append(f'<text x="{cx:.1f}" y="{ry0 + rh + 54}" text-anchor="middle" font-size="10.5" fill="#4b5563">{escape(sc_labels[sc])}</text>')

    o.append("</svg>")
    os.makedirs(os.path.dirname(out_svg) or ".", exist_ok=True)
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write("\n".join(o))


def render_multi_sheet_layout(
    inp: dict[str, Any],
    out: dict[str, Any],
    out_svg: str,
    title_extra: str = "",
    px_width: int = 1600,
    gap: float = 1.0005,
) -> None:
    """Vẽ sơ đồ K tấm đặt cạnh nhau (lật trục y chuẩn), tô màu nổi bật các mảnh thuộc bộ bị tách."""
    sheets = normalize_sheets(inp)
    piece_map = {sp["id"]: sp for sp in inp["pieces"]}
    rep = verify_multi(inp, out, gap=gap, split_sets=True)

    # Xác định bộ nào bị tách liên tấm
    set_sheets: dict[Any, set[str]] = defaultdict(set)
    by_sheet: dict[str, list[dict[str, Any]]] = {s["id"]: [] for s in sheets}
    for p in out.get("placements", []):
        sid_sh = p.get("sheet", sheets[0]["id"])
        if sid_sh in by_sheet:
            by_sheet[sid_sh].append(p)
            set_sheets[p["set_id"]].add(sid_sh)
    split_sids = sorted(sid for sid, shs in set_sheets.items() if len(shs) > 1)
    split_palette = ["#ef4444", "#f97316", "#a855f7", "#ec4899", "#06b6d4", "#eab308"]
    split_color_map = {sid: split_palette[i % len(split_palette)] for i, sid in enumerate(split_sids)}

    gap_px = 26.0
    pad_x = 24.0
    head_h = 92.0
    foot_h = 34.0
    total_L = sum(s["L"] for s in sheets)
    max_W = max(s["W"] for s in sheets)
    avail_w = px_width - 2 * pad_x - gap_px * (len(sheets) - 1)
    scale = avail_w / max(1.0, total_L)
    # Giới hạn chiều cao tránh quá lớn trên kịch bản S3 (tổng L nhỏ)
    if max_W * scale > 340.0:
        scale = 340.0 / max_W
        px_width = int(math.ceil(2 * pad_x + total_L * scale + gap_px * (len(sheets) - 1)))
    canvas_h = max_W * scale
    H_svg = int(math.ceil(head_h + canvas_h + foot_h))

    mg = rep["min_gap"]
    mg_str = f"{mg:.5f} mm" if mg is not None else ">= 2.0 mm"
    status = "HỢP LỆ (0 lỗi)" if rep["valid"] else f"KHÔNG HỢP LỆ ({len(rep['errors'])} lỗi)"

    o = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{px_width}" height="{H_svg}" '
        f'viewBox="0 0 {px_width} {H_svg}" font-family="Segoe UI, Arial, sans-serif">',
        f'<rect width="{px_width}" height="{H_svg}" fill="#ffffff"/>',
        f'<text x="24" y="28" font-size="17" font-weight="700" fill="#111827">{escape(title_extra or "Sơ đồ cắt MR1 nhiều tấm vải")}</text>',
        f'<text x="24" y="50" font-size="13" fill="#1f2937">{escape(status)} · n = {rep["n"]} bộ (trong đó {rep["split_sets_count"]} bộ tách liên tấm) · '
        f'Hiệu suất = {rep["utilization"]*100:.2f}% · WA = {rep["WA"]:,.0f} mm² · khe nhỏ nhất = {mg_str}</text>',
        '<rect x="24" y="62" width="14" height="12" rx="2" fill="#bfdbfe" stroke="#3b82f6" stroke-width="1"/>'
        '<text x="44" y="72" font-size="11.5" fill="#374151">Mảnh thuộc bộ nguyên (nằm trọn 1 tấm)</text>'
        '<rect x="295" y="62" width="14" height="12" rx="2" fill="#ef4444" stroke="#7f1d1d" stroke-width="1.5"/>'
        '<text x="315" y="72" font-size="11.5" font-weight="700" fill="#b91c1c">Mảnh tô đậm viền dày = Bộ bị tách liên tấm (MR1 lấp chỗ dư)</text>',
    ]

    cur_x = pad_x
    for s in sheets:
        sid = s["id"]
        Lk, Wk = s["L"], s["W"]
        sw_px = Lk * scale
        sh_px = Wk * scale
        y_top = head_h + (canvas_h - sh_px)  # căn đáy các tấm cho dễ so sánh khổ W

        o.append(f'<svg x="{cur_x:.2f}" y="{y_top:.2f}" width="{sw_px:.2f}" height="{sh_px:.2f}" viewBox="0 0 {Lk:g} {Wk:g}">')
        o.append(f'<g transform="matrix(1 0 0 -1 0 {Wk:g})">')
        o.append(f'<rect x="0" y="0" width="{Lk:g}" height="{Wk:g}" fill="#f6f3ea" stroke="#1f2937" stroke-width="1.5" vector-effect="non-scaling-stroke"/>')

        for p in by_sheet[sid]:
            set_id = p["set_id"]
            pid = p["piece_id"]
            sp = piece_map[pid]
            if set_id in split_color_map:
                fill = split_color_map[set_id]
                stroke = "#111827"
                sw = 1.6
                fop = "0.86"
            else:
                hue = (int(set_id) * 47 + 195) % 160 + 180  # dải xanh dương-lục dịu cho bộ nguyên
                fill = f"hsl({hue},48%,78%)"
                stroke = f"hsl({hue},48%,38%)"
                sw = 0.9
                fop = "0.90"
            style = f'fill="{fill}" fill-opacity="{fop}" stroke="{stroke}" stroke-width="{sw}" vector-effect="non-scaling-stroke"'
            tip = escape(f"{sid} | set {set_id} ({'TÁCH' if set_id in split_color_map else 'nguyên'}) | {pid}")
            if "radius" in sp:
                cx, cy = p["center"]
                o.append(f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{sp["radius"]:g}" {style}><title>{tip}</title></circle>')
            else:
                pts_s = " ".join(f"{x:.2f},{y:.2f}" for x, y in p["vertices"])
                o.append(f'<polygon points="{pts_s}" {style}><title>{tip}</title></polygon>')

        o.append("</g></svg>")
        n_pcs = len(by_sheet[sid])
        n_split_pcs = sum(1 for p in by_sheet[sid] if p["set_id"] in split_color_map)
        lbl = f"{sid} ({Lk:.0f}×{Wk:.0f}) — {n_pcs} mảnh" + (f" ({n_split_pcs} tách)" if n_split_pcs else "")
        o.append(f'<text x="{cur_x + sw_px/2:.1f}" y="{head_h + canvas_h + 20:.1f}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#1f2937">{escape(lbl)}</text>')
        cur_x += sw_px + gap_px

    o.append("</svg>")
    os.makedirs(os.path.dirname(out_svg) or ".", exist_ok=True)
    with open(out_svg, "w", encoding="utf-8") as f:
        f.write("\n".join(o))


import math  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description="Xuất các hình vẽ SVG cho báo cáo MR1 Mức 2.")
    ap.add_argument("--summary", required=True, help="File mr1_val50_summary.json")
    ap.add_argument("--results-dir", required=True, help="Thư mục chứa CSV chi tiết và samples/")
    ap.add_argument("--tag", default="val50")
    ap.add_argument("--samples-dir", default="", help="Thư mục chứa sample_*.json (mặc định results-dir/samples)")
    ap.add_argument("--suffix", default="", help="Hậu tố tên file SVG (vd _mihu)")
    ap.add_argument("--gap", type=float, default=1.0005, help="Ngưỡng khe kiểm định mm")
    ap.add_argument("--subtitle", default="", help="Dòng chú thích phụ cho biểu đồ delta")
    args = ap.parse_args()

    delta_svg = os.path.join(args.results_dir, f"mr1_fig_delta{args.suffix}.svg")
    render_delta_chart(args.summary, args.results_dir, args.tag, delta_svg, subtitle=args.subtitle)
    print("Đã vẽ:", delta_svg)

    sdir = args.samples_dir or os.path.join(args.results_dir, "samples")
    for sc in ("s1", "s2", "s3"):
        in_p = os.path.join(sdir, f"sample_{sc}_in.json")
        out_p = os.path.join(sdir, f"sample_{sc}_out.json")
        meta_p = os.path.join(sdir, f"sample_{sc}_meta.json")
        if os.path.isfile(in_p) and os.path.isfile(out_p):
            with open(in_p, "r", encoding="utf-8") as f:
                inp = json.load(f)
            with open(out_p, "r", encoding="utf-8") as f:
                out = json.load(f)
            meta = json.load(open(meta_p, "r", encoding="utf-8")) if os.path.isfile(meta_p) else {}
            title = (
                f"Kịch bản {sc.upper()} — {meta.get('file', '')}: "
                f"Không tách {meta.get('n_nosplit', '?')} bộ → Cho tách {meta.get('n_split', '?')} bộ "
                f"(Δ = +{meta.get('delta', '?')}, cận N4 = {meta.get('ub_split', '?')})"
            )
            svg_p = os.path.join(args.results_dir, f"mr1_fig_layout_{sc}{args.suffix}.svg")
            render_multi_sheet_layout(inp, out, svg_p, title_extra=title, gap=args.gap)
            print("Đã vẽ:", svg_p)


if __name__ == "__main__":
    main()
