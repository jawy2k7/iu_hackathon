"""Xuất kế hoạch và sơ đồ: CSV, SVG, DXF."""
from __future__ import annotations

import csv
import io
from html import escape
from typing import Any

MAU_CO = ["#4e79a7", "#f28e2b", "#59a14f", "#b07aa1", "#edc948", "#76b7b2", "#e15759", "#9c755f"]


def _chu(v: Any) -> str:
    """Chặn công thức khi mở bằng Excel: chữ bắt đầu bằng = + - @ thì thêm dấu nháy."""
    s = str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def csv_ke_hoach(pa: dict[str, Any], co: list[str]) -> bytes:
    """Bảng kế hoạch, dấu chấm phẩy và UTF-8 có BOM để Excel tiếng Việt mở đúng."""
    f = io.StringIO()
    w = csv.writer(f, delimiter=";", lineterminator="\r\n")
    so = lambda x, n: f"{x:.{n}f}".replace(".", ",")
    w.writerow(["Sơ đồ", *(_chu(f"Bộ cỡ {t}") for t in co), "Tổng bộ mỗi lớp", "Tổng lớp", "Lớp từng lần trải", "Dài sơ đồ (m)",
                "Độ phủ (%)", "Vải (m)"])
    for s in pa["so_do"]:
        w.writerow([f"Sơ đồ {s['stt']}", *(s["bo"].get(t, 0) for t in co), s["so_bo"], s["tong_lop"], " + ".join(map(str, s["lop_tung_lan"])),
                    so(s["dai_mm"] / 1000, 3), so(100 * s["do_phu"], 1), so(s["vai_m"], 2)])
    w.writerow(["Tổng cắt", *(sum(s["bo"].get(t, 0) * s["tong_lop"] for s in pa["so_do"]) for t in co), "",
                sum(s["tong_lop"] for s in pa["so_do"]), f"{pa['so_lan_cat']} lần cắt", "", so(100 * pa["do_phu"], 1),
                so(pa["tong_vai_m"], 2)])
    return ("\ufeff" + f.getvalue()).encode("utf-8")


def svg_so_do(sd: dict[str, Any]) -> str:
    """Sơ đồ tỉ lệ thật (1 đơn vị = 1 mm), gốc tọa độ ở góc dưới trái, tô theo cỡ."""
    L, W = sd["dai_mm"], sd["W"]
    mau = {t: MAU_CO[i % len(MAU_CO)] for i, t in enumerate(sd["bo"])}
    ra = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{L:.3f}mm" height="{W:.3f}mm" viewBox="0 0 {L:.3f} {W:.3f}">',
          f'<rect width="{L:.3f}" height="{W:.3f}" fill="#fff" stroke="#333" stroke-width="2"/>']
    for m in sd["manh"]:
        ten = escape(f"{m['id']}, cỡ {m['co']}, bộ {m['bo']}")
        kieu = f'fill="{mau[m["co"]]}" fill-opacity="{0.6 if m["nguoc"] else 0.9}" stroke="#222" stroke-width="1"'
        if "dinh" in m:
            d = " ".join(f"{x:.3f},{W - y:.3f}" for x, y in m["dinh"])
            ra.append(f'<polygon points="{d}" {kieu}><title>{ten}</title></polygon>')
        else:
            ra.append(f'<circle cx="{m["tam"][0]:.3f}" cy="{W - m["tam"][1]:.3f}" r="{m["r"]:.3f}" {kieu}><title>{ten}</title></circle>')
    return "\n".join(ra + ["</svg>"])


def dxf_so_do(sd: dict[str, Any]) -> bytes:
    """DXF R12, đơn vị mm. Lớp CAT: đường cắt; KHO: viền vải; TEN: tên mảnh (không dấu ngoài ASCII)."""
    ra: list[str] = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4", "0", "ENDSEC",
                     "0", "SECTION", "2", "ENTITIES"]

    def da_giac(lop: str, v: list[list[float]]) -> None:
        ra.extend(["0", "POLYLINE", "8", lop, "66", "1", "10", "0.0", "20", "0.0", "30", "0.0", "70", "1"])
        for x, y in v:
            ra.extend(["0", "VERTEX", "8", lop, "10", f"{x:.6f}", "20", f"{y:.6f}", "30", "0.0"])
        ra.extend(["0", "SEQEND", "8", lop])

    L, W = sd["dai_mm"], sd["W"]
    da_giac("KHO", [[0, 0], [L, 0], [L, W], [0, W]])
    for m in sd["manh"]:
        if "dinh" in m:
            v = m["dinh"]
            da_giac("CAT", v)
            cx, cy = sum(x for x, _ in v) / len(v), sum(y for _, y in v) / len(v)
        else:
            cx, cy = m["tam"]
            ra.extend(["0", "CIRCLE", "8", "CAT", "10", f"{cx:.6f}", "20", f"{cy:.6f}", "30", "0.0", "40", f"{m['r']:.6f}"])
        chu = f"{m['id']} {m['co']} #{m['bo']}".encode("ascii", "replace").decode().replace("\n", " ").replace("\r", " ")
        ra.extend(["0", "TEXT", "8", "TEN", "10", f"{cx:.3f}", "20", f"{cy:.3f}", "30", "0.0", "40", "12.0", "1", chu])
    ra.extend(["0", "ENDSEC", "0", "EOF"])
    return ("\r\n".join(ra) + "\r\n").encode("ascii")
