"""Hình vẽ sơ đồ (SVG) và báo cáo Cutting Plan (HTML một file, in ra PDF được) theo mục 1.2 và 3.2 của đề."""
from __future__ import annotations

from colorsys import hls_to_rgb
from html import escape

from .check import MODE_NAMES
from .model import Problem
from .nest import Marker, Settings
from .plan import Limits, Plan
from .report import metrics, proposed

COLORS = {"S": "#8ecae6", "M": "#ffd166", "L": "#95d5b2", "XL": "#f4a3a8"}


def palette(problem: Problem) -> dict[str, str]:
    """Màu theo cỡ. Đơn S đến XL giữ 4 màu cũ; đơn khác sinh màu nhạt (chữ đen đọc được) theo thứ tự cỡ."""
    if set(problem.sizes) <= set(COLORS):
        return {s: COLORS[s] for s in problem.sizes}
    out = {}
    for i, s in enumerate(problem.sizes):  # bước tỷ lệ vàng để hai cỡ liền nhau khác hẳn màu
        rgb = hls_to_rgb(i * 0.618034 % 1, (0.80, 0.74, 0.86)[i % 3], 0.65)
        out[s] = "#" + "".join(f"{round(c * 255):02x}" for c in rgb)
    return out


def _path(points, closed: bool = True) -> str:
    return "M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in points) + ("Z" if closed else "")


def marker_svg(problem: Problem, m: Marker, px_width: int = 1100, margin: float = 0.0) -> str:
    """Vị trí và chiều của mọi chi tiết. Mũi tên chỉ hướng gốc của rập: sang phải là 0°, sang trái là 180°.

    margin: biên chừa ở bốn cạnh, vẽ thành dải màu có khung nét đứt.
    """
    L, W = m.length + margin, problem.W
    colors = palette(problem)
    k = L / px_width  # mm trên một điểm ảnh, để chữ và nét không đổi cỡ theo độ dài sơ đồ
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-4 * k:.2f} {-4 * k:.2f} {L + 8 * k:.2f} {W + 8 * k:.2f}"',
        f' width="100%" font-family="sans-serif" font-size="{11 * k:.2f}" stroke="#333" stroke-width="{0.7 * k:.2f}">',
        f'<rect width="{L:.2f}" height="{W:.2f}" fill="{'#f1e4c8' if margin else '#fff'}"/>',
    ]
    if margin:
        out.append(f'<rect x="{margin:.2f}" y="{margin:.2f}" width="{L - 2 * margin:.2f}" height="{W - 2 * margin:.2f}" fill="#fff" stroke-dasharray="{5 * k:.2f}"/>')
    for it in m.items:
        p = problem.pieces[it.piece]
        v = [(x, W - y) for x, y in it.vertices(problem)]  # trục y của đề hướng lên, của SVG hướng xuống
        xs, ys = [q[0] for q in v], [q[1] for q in v]
        cx, cy, wide, high = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)
        tip = min(wide, 60 * k) * 0.3 * (-1 if it.rot == 180 else 1)
        head = [(cx + 0.65 * tip, cy - 0.25 * abs(tip)), (cx + tip, cy), (cx + 0.65 * tip, cy + 0.25 * abs(tip))]
        hint = f"{escape(p.id)} cỡ {escape(p.size)}, bộ {it.set_id}, {it.rot}°"
        out.append(f'<path d="{_path(v)}" fill="{colors[p.size]}"><title>{hint}</title></path>')
        out.append(f'<path d="{_path([(cx - tip, cy), (cx + tip, cy)], False)}{_path(head, False)}" fill="none"/>')
        if wide > 40 * k and high > 26 * k:
            dot = "·" if p.size[-1:].isdigit() else ""  # cỡ số: 34·1, không viết dính thành 341
            out.append(f'<text x="{cx:.2f}" y="{cy - 5 * k:.2f}" text-anchor="middle" stroke="none">{escape(p.id)} {escape(p.size)}{dot}{it.set_id}</text>')
    return "".join(out) + "</svg>"


def _num(x: float, digits: int = 2) -> str:
    return f"{x:,.{digits}f}".replace(",", " ").replace(".", ",")


def _table(rows: list[list], head: list | None = None, kind: str = "") -> str:
    top = "<tr>" + "".join(f"<th>{c}</th>" for c in head) + "</tr>" if head else ""
    first = "td" if head else "th"
    body = "".join(f"<tr><{first}>{r[0]}</{first}>" + "".join(f"<td>{c}</td>" for c in r[1:]) + "</tr>" for r in rows)
    return f'<table class="{kind}">{top}{body}</table>'


CSS = """
body{font:14px/1.5 system-ui,sans-serif;color:#222;max-width:1160px;margin:24px auto;padding:0 16px}
table{border-collapse:collapse;width:100%;margin:8px 0 20px} th,td{border:1px solid #bbb;padding:5px 8px;text-align:right}
th{background:#f1f3f5} .info td,.info th{text-align:left} h1{font-size:22px;margin:0} h2{font-size:17px;margin:22px 0 4px}
h3{font-size:14px;margin:14px 0 4px} section{break-inside:avoid} @page{size:A4 landscape;margin:12mm}
.scroll{overflow-x:auto} .scroll table{font-size:12px} .scroll th,.scroll td{padding:3px 4px}
@media print{.scroll{overflow:visible} .scroll table{font-size:8px} .scroll th,.scroll td{padding:1px 2px}}
"""


def report_html(problem: Problem, plan: Plan, st: Settings, limits: Limits, seconds: float) -> str:
    m, chosen, sizes = metrics(problem, plan, seconds), proposed(plan, limits, st.margin), [escape(s) for s in problem.sizes]
    markers = m["markers"]

    def each(key: str, digits: int, unit: str) -> str:
        return "; ".join(f"SĐ{r['marker_id']}: {_num(r[key], digits)}{unit}" for r in markers)

    def limit(key: str, unit: str) -> str:
        return f"{_num(chosen[key]['value'], 0)} {unit} ({'phần mềm đề xuất' if chosen[key]['auto'] else 'người dùng nhập'})"

    order = ", ".join(f"{s} {n}" for s, n in zip(sizes, (problem.order[s] for s in problem.sizes)))
    plan_table = _table(
        [[r["marker_id"], *(r["ratio"].get(s, 0) for s in problem.sizes), len(r["spreads"]), " + ".join(map(str, r["spreads"])),
          _num(r["length_m"], 3), _num(r["efficiency"]), _num(r["fabric_m"])] for r in markers],
        ["Sơ đồ", *sizes, "Số bàn trải", "Số lớp từng bàn", "Dài (m)", "Hiệu suất (%)", "Vải (m)"])
    metric_table = _table([
        ["1. Số lượng sơ đồ", f"{m['marker_count']} sơ đồ"],
        ["2. Số bàn trải", f"{m['spread_count']} bàn"],
        ["3. Chiều dài từng sơ đồ", each("length_m", 3, " m")],
        ["4. Hiệu suất giác sơ đồ", f"{each('efficiency', 2, '%')}<br><b>Toàn đơn hàng: {_num(m['efficiency'], 3)}%</b>"],
        ["5. Tổng lượng vải sử dụng", f"{_num(m['fabric_m'], 3)} m"],
        ["6. Định mức (m/sản phẩm)", f"Bình quân {_num(m['avg_m'], 4)}; " + "; ".join(f"{escape(s)}: {_num(x, 4)}" for s, x in m["per_size_m"].items())],
        ["7. Lượng vải thừa", f"{_num(m['waste_m'], 3)} m"],
        ["8. Thời gian xử lý", f"{_num(m['minutes'])} phút"],
    ], kind="info")
    if len(sizes) > 6:  # nhiều cột cỡ: cuộn ngang trên màn hình, chữ nhỏ lại khi in
        plan_table = f'<div class="scroll">{plan_table}</div>'
    times = "×" if any(s[:1].isdigit() for s in problem.sizes) else ""  # 2×34, không viết dính thành 234
    limit_table = _table([
        ["Số lớp tối đa trên một bàn trải", limit("max_plies", "lớp")],
        ["Số bộ tối đa trên một sơ đồ", limit("max_sets", "bộ")],
        ["Chiều dài bàn cắt", limit("table_mm", "mm")],
    ], kind="info")
    figures = "".join(
        f"<section><h3>Sơ đồ {r['marker_id']}: {' + '.join(f'{n}{times}{escape(s)}' for s, n in r['ratio'].items())}, dài {_num(r['length_m'], 3)} m, "
        f"hiệu suất {_num(r['efficiency'])}%, trải {' + '.join(map(str, r['spreads']))} lớp</h3>{marker_svg(problem, row.marker, margin=st.margin)}</section>"
        for r, row in zip(markers, plan.rows))
    layers = sum(r["plies"] for r in markers)
    edge = (f" Chừa biên {_num(st.margin, 1)} mm ở cả bốn cạnh sơ đồ (dải màu nâu nhạt). Chiều dài sơ đồ tính theo đề, từ mép vải đến điểm xa nhất"
            f" của các chi tiết, nên đã gồm biên đầu; biên cuối cần thêm {_num(st.margin * layers / 1000, 3)} m vải cho cả đơn." if st.margin else "")
    return f"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><title>Cutting Plan {escape(problem.name)}</title><style>{CSS}</style></head><body>
<h1>Báo cáo Cutting Plan {escape(problem.name)}</h1>
<p>Khổ vải {_num(problem.W, 0)} mm. Đơn hàng {problem.total} sản phẩm: {order}.
Chiều hướng giác: {MODE_NAMES[st.mode]}. Phương án: {escape(plan.title)}.{edge}</p>
<h2>Kế hoạch cắt</h2>{plan_table}
<h2>Bảng chỉ tiêu</h2>{metric_table}
<h2>Ba giới hạn</h2>{limit_table}
<h2>Hình vẽ từng sơ đồ</h2><p>Mũi tên sang phải là chi tiết ở 0°, sang trái là 180°. Màu theo cỡ.</p>{figures}
</body></html>"""
