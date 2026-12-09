"""Vẽ input và kết quả ra SVG.

Chạy:
    python scripts/draw_svg.py input.json                      # vẽ các loại mảnh của bộ
    python scripts/draw_svg.py input.json output.json          # vẽ sơ đồ cắt trên tấm vải
    python scripts/draw_svg.py input.json output.json -o a.svg --labels

Mặc định ghi vào thư mục results/. Trên sơ đồ cắt, mỗi bộ một màu; mảnh có lỗi
hoặc thuộc bộ bị loại (theo src/verifier.py) viền đỏ, mảnh vi phạm khe hoặc chồng lấn tô đỏ.
Trục y của đề hướng lên, của SVG hướng xuống: hình được lật bằng transform,
riêng chữ được tính lại tọa độ để không bị lộn ngược.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from html import escape
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.verifier import load_problem, verify  # noqa: E402


def _color(set_id: Any) -> tuple[str, str]:
    """Màu nền và màu viền cho một bộ (mỗi bộ một màu khác nhau)."""
    h = (set_id * 137.508) % 360 if isinstance(set_id, int) else 0
    return f"hsl({h:.1f},55%,72%)", f"hsl({h:.1f},55%,32%)"


def _pts_attr(pts: list) -> str:
    """Chuyển danh sách đỉnh thành chuỗi points của SVG."""
    return " ".join(f"{x:.3f},{y:.3f}" for x, y in pts)


def render_layout(inp: dict, out: dict, report: dict[str, Any],
                  labels: bool = False, px_width: int = 1800) -> str:
    """Vẽ sơ đồ cắt trên tấm vải; tô đỏ mảnh lỗi theo báo cáo của verifier."""
    L, W, types = load_problem(inp)
    scale = px_width / L
    head = 78
    h = W * scale
    bad = set(report["bad_placements"])
    bad_sets = set(report["bad_sets"])
    gap_bad = {i for e in report["errors"] if e["code"] == "gap" for i in e["placements"]}

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{px_width}" height="{head + h + 2:.0f}" '
         f'viewBox="0 0 {px_width} {head + h + 2:.0f}" font-family="sans-serif">',
         '<rect width="100%" height="100%" fill="white"/>']
    mg = report["min_gap"]
    lines = [
        f"{'HỢP LỆ' if report['valid'] else 'KHÔNG HỢP LỆ'} - {len(report['errors'])} lỗi - "
        f"{report['num_placements']} mảnh",
        f"n = {report['n']} (trừ bộ lỗi), n = {report['n_strict']} (1 lỗi = 0)   "
        f"WA = {report['WA']:.2f} mm²   tỉ lệ dùng vải = {report['utilization'] * 100:.3f}%",
        f"khe nhỏ nhất = {mg:.6f} mm" if mg is not None else "khe nhỏ nhất > 2 mm",
    ]
    for k, t in enumerate(lines):
        color = "#b00020" if k == 0 and not report["valid"] else "#222"
        o.append(f'<text x="8" y="{22 + 22 * k}" font-size="16" fill="{color}">{escape(t)}</text>')

    o.append(f'<svg x="0" y="{head}" width="{px_width}" height="{h:.2f}" viewBox="0 0 {L:g} {W:g}">')
    o.append(f'<g transform="matrix(1 0 0 -1 0 {W:g})">')
    o.append(f'<rect x="0" y="0" width="{L:g}" height="{W:g}" fill="#f6f3ea" stroke="#333" '
             f'stroke-width="1" vector-effect="non-scaling-stroke"/>')
    label_items = []
    for i, p in enumerate(out.get("placements", [])):
        if not isinstance(p, dict) or p.get("piece_id") not in types:
            continue
        t = types[p["piece_id"]]
        fill, stroke = _color(p.get("set_id"))
        sw = 1
        if i in gap_bad:
            fill, stroke, sw = "#ff5a5a", "#b00020", 2
        elif i in bad or p.get("set_id") in bad_sets:
            stroke, sw = "#d00000", 2
        style = (f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}" '
                 f'vector-effect="non-scaling-stroke"')
        tip = escape(f"#{i} set {p.get('set_id')} {t.id}")
        if t.pts is not None:
            v = p.get("vertices")
            if not isinstance(v, list) or len(v) < 3:
                continue
            o.append(f'<polygon points="{_pts_attr(v)}" {style}><title>{tip}</title></polygon>')
            cx = sum(q[0] for q in v) / len(v)
            cy = sum(q[1] for q in v) / len(v)
        else:
            c = p.get("center")
            if not isinstance(c, list) or len(c) != 2:
                continue
            cx, cy = c
            o.append(f'<circle cx="{cx:.3f}" cy="{cy:.3f}" r="{t.radius:g}" {style}>'
                     f'<title>{tip}</title></circle>')
        label_items.append((cx, cy, p.get("set_id")))
    o.append("</g>")
    if labels:
        for cx, cy, sid in label_items:
            o.append(f'<text x="{cx:.1f}" y="{W - cy:.1f}" font-size="18" text-anchor="middle" '
                     f'dominant-baseline="middle" fill="#222">{escape(str(sid))}</text>')
    o.append("</svg></svg>")
    return "\n".join(o)


def render_pieces(inp: dict, px_width: int = 1400) -> str:
    """Vẽ từng loại mảnh của bộ, cùng tỉ lệ, kèm id × số lượng và số đỉnh."""
    L, W, types = load_problem(inp)
    items = []
    for t in types.values():
        if t.pts is not None:
            xs = [x for x, _ in t.pts]
            ys = [y for _, y in t.pts]
            items.append((t, min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)))
        else:
            items.append((t, -t.radius, -t.radius, 2 * t.radius, 2 * t.radius))
    row_w = max(1500.0, max(w for *_, w, _ in items))
    pad, label_h = 40.0, 50.0
    rows, cur, x, row_h = [], [], 0.0, 0.0
    for it in items:
        w, h = it[3], it[4]
        if cur and x + w > row_w:
            rows.append((cur, row_h))
            cur, x, row_h = [], 0.0, 0.0
        cur.append((it, x))
        x += w + pad
        row_h = max(row_h, h)
    rows.append((cur, row_h))
    total_w = row_w
    total_h = sum(rh + label_h + pad for _, rh in rows)
    scale = px_width / total_w
    area = sum(t.quantity * t.area for t in types.values())
    nub = int(L * W // area) if area > 0 else 0
    head = 52
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{px_width + 20}" '
         f'height="{head + total_h * scale + 20:.0f}" font-family="sans-serif">',
         '<rect width="100%" height="100%" fill="white"/>',
         f'<text x="10" y="22" font-size="16">{len(types)} loại mảnh, '
         f'{sum(t.quantity for t in types.values())} mảnh/bộ, diện tích bộ {area / 1e6:.4f} m², '
         f'cận trên theo diện tích n ≤ {nub}</text>',
         f'<text x="10" y="42" font-size="13" fill="#555">vải {L:g} × {W:g} mm - mọi mảnh cùng tỉ lệ</text>',
         f'<g transform="translate(10,{head}) scale({scale:.6f})">']
    y = 0.0
    for cur, rh in rows:
        for (t, mx, my, w, h), x in cur:
            base = y + rh  # đáy hàng, lật y trong từng mảnh
            if t.pts is not None:
                pts = [(x + px - mx, base - (py - my)) for px, py in t.pts]
                o.append(f'<polygon points="{_pts_attr(pts)}" fill="#cfe3f5" stroke="#1d4f7a" '
                         f'stroke-width="1" vector-effect="non-scaling-stroke"/>')
                info = f"{t.id} ×{t.quantity} ({len(t.pts)} đỉnh)"
            else:
                o.append(f'<circle cx="{x + t.radius:.3f}" cy="{base - t.radius:.3f}" r="{t.radius:g}" '
                         f'fill="#f5e1cf" stroke="#7a451d" stroke-width="1" vector-effect="non-scaling-stroke"/>')
                info = f"{t.id} ×{t.quantity} (r={t.radius:g})"
            o.append(f'<text x="{x:.1f}" y="{base + 28:.1f}" font-size="{14 / scale:.1f}">{escape(info)}</text>')
        y += rh + label_h + pad
    o.append("</g></svg>")
    return "\n".join(o)


def main(argv: list[str] | None = None) -> int:
    """Chạy từ dòng lệnh; in đường dẫn file SVG đã ghi."""
    ap = argparse.ArgumentParser(description="Vẽ input/kết quả ra SVG.")
    ap.add_argument("input")
    ap.add_argument("output", nargs="?", help="file lời giải; bỏ trống để vẽ các loại mảnh")
    ap.add_argument("-o", "--out", help="đường dẫn file SVG")
    ap.add_argument("--labels", action="store_true", help="ghi set_id lên từng mảnh")
    ap.add_argument("--gap", type=float, default=1.0)
    ap.add_argument("--width", type=int, default=1800, help="chiều rộng ảnh (px)")
    args = ap.parse_args(argv)

    with open(args.input, encoding="utf-8") as f:
        inp = json.load(f)
    if args.output:
        with open(args.output, encoding="utf-8") as f:
            out = json.load(f)
        report = verify(inp, out, gap=args.gap)
        svg = render_layout(inp, out, report, labels=args.labels, px_width=args.width)
        stem = os.path.splitext(os.path.basename(args.output))[0]
    else:
        svg = render_pieces(inp, px_width=args.width)
        stem = os.path.splitext(os.path.basename(args.input))[0] + "_pieces"
    path = args.out or os.path.join(ROOT, "results", stem + ".svg")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
