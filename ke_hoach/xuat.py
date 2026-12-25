"""Xuất kế hoạch và sơ đồ: CSV, SVG, DXF, PLT."""
from __future__ import annotations

import csv
import io
import math
import unicodedata
from html import escape
from typing import Any

MAU_CO = ["#4e79a7", "#f28e2b", "#59a14f", "#b07aa1", "#edc948", "#76b7b2", "#e15759", "#9c755f",
          "#a0cbe8", "#ffbe7d", "#8cd17d", "#d4a6c8"]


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
    if kc := pa.get("kho_cuon"):  # phiếu trải và tình trạng từng cuộn
        kho = {x["stt"]: x["kho_mm"] for x in pa["so_do"]}
        w.writerows([[], ["Lần cắt", "Sơ đồ", "Khổ sơ đồ (cm)", "Cuộn", "Số lớp", "Ghi chú"]])
        w.writerows([f"Lần {i}", f"Sơ đồ {x['so_do']}", so(kho[x["so_do"]] / 10, 1), _chu(c["cuon"]), c["lop"], "phần còn lại của cuộn đã mở" if c.get("mo_do") else ""]
                    for i, x in enumerate(kc["phieu"], 1) for c in x["cuon"])
        viec = {"khong_dung": "không mở", "tra_kho": "cất lại kho", "bo": "mẩu bỏ"}
        w.writerows([[], ["Cuộn", "Dài (m)", "Khổ (cm)", "Còn lại (m)", "Việc cần làm"]])
        w.writerows([_chu(c["ten"]), so(c["met"], 1), so(c["kho_mm"] / 10, 1), so(c["con_m"], 2), viec[c["viec"]]] for c in kc["cuon"])
    return ("\ufeff" + f.getvalue()).encode("utf-8")


def them_phu(sd: dict[str, Any], sizes: list[dict[str, Any]]) -> dict[str, Any]:
    """Sơ đồ có thêm dấu bấm, dấu dùi, đường bên trong, đường may, đặt theo đúng chỗ của từng mảnh."""
    goc = {(s["size"], p["id"]): p for s in sizes for p in s["pieces"] if p.get("phu")}
    manh = []
    for m in sd["manh"]:
        p = goc.get((m["co"], m["id"]))
        if p and "dinh" in m:
            a, d = p["vertices"], m["dinh"]
            j = max(range(len(a)), key=lambda i: math.dist(a[0], a[i]))  # cặp đỉnh xa nhau nhất để góc xoay chính xác
            g = math.atan2(d[j][1] - d[0][1], d[j][0] - d[0][0]) - math.atan2(a[j][1] - a[0][1], a[j][0] - a[0][0])
            c, s = math.cos(g), math.sin(g)
            dat = lambda ds: [[d[0][0] + c * (x - a[0][0]) - s * (y - a[0][1]), d[0][1] + s * (x - a[0][0]) + c * (y - a[0][1])] for x, y in ds]
            m = {**m, "phu": {k: dat(v) if k in ("bam", "dui") else [dat(x) for x in v] for k, v in p["phu"].items()}}
        manh.append(m)
    return {**sd, "manh": manh}


def _khong_dau(chu: str) -> str:
    """Chữ cho máy cắt, máy vẽ: bỏ dấu tiếng Việt, chỉ giữ ký tự in được."""
    s = unicodedata.normalize("NFKD", chu.replace("·", "-").replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    return "".join(c for c in s if 32 <= ord(c) <= 126)


def _tam_chu(m: dict[str, Any]) -> tuple[float, float]:
    v = m.get("dinh") or [m["tam"]]
    return sum(x for x, _ in v) / len(v), sum(y for _, y in v) / len(v)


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
        phu = m.get("phu", {})
        for v in phu.get("noi_bo", []) + phu.get("may", []):
            ra.append(f'<polyline points="{" ".join(f"{x:.3f},{W - y:.3f}" for x, y in v)}" fill="none" stroke="#222" stroke-width="0.6" stroke-dasharray="6 4"/>')
        for x, y in phu.get("bam", []) + phu.get("dui", []):
            ra.append(f'<circle cx="{x:.3f}" cy="{W - y:.3f}" r="2.5" fill="#222"/>')
    return "\n".join(ra + ["</svg>"])


def dxf_so_do(sd: dict[str, Any]) -> bytes:
    """DXF R12, đơn vị mm. Lớp CAT: đường cắt; KHO: viền vải; TEN: tên mảnh, không dấu.
    Rập từ DXF có thêm BAM: dấu bấm; DUI: dấu dùi; NOI_BO: đường bên trong; MAY: đường may."""
    ra: list[str] = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4", "0", "ENDSEC",
                     "0", "SECTION", "2", "ENTITIES"]

    def da_giac(lop: str, v: list[list[float]], kin: int = 1) -> None:
        ra.extend(["0", "POLYLINE", "8", lop, "66", "1", "10", "0.0", "20", "0.0", "30", "0.0", "70", str(kin)])
        for x, y in v:
            ra.extend(["0", "VERTEX", "8", lop, "10", f"{x:.6f}", "20", f"{y:.6f}", "30", "0.0"])
        ra.extend(["0", "SEQEND", "8", lop])

    L, W = sd["dai_mm"], sd["W"]
    da_giac("KHO", [[0, 0], [L, 0], [L, W], [0, W]])
    for m in sd["manh"]:
        cx, cy = _tam_chu(m)
        if "dinh" in m:
            da_giac("CAT", m["dinh"])
        else:
            ra.extend(["0", "CIRCLE", "8", "CAT", "10", f"{cx:.6f}", "20", f"{cy:.6f}", "30", "0.0", "40", f"{m['r']:.6f}"])
        phu = m.get("phu", {})
        for x, y in phu.get("bam", []):
            ra.extend(["0", "POINT", "8", "BAM", "10", f"{x:.6f}", "20", f"{y:.6f}", "30", "0.0"])
        for x, y in phu.get("dui", []):
            ra.extend(["0", "CIRCLE", "8", "DUI", "10", f"{x:.6f}", "20", f"{y:.6f}", "30", "0.0", "40", "1.5"])
        for lop, ds in (("NOI_BO", phu.get("noi_bo", [])), ("MAY", phu.get("may", []))):
            for v in ds:
                da_giac(lop, v, 0)
        chu = _khong_dau(f"{m['id']} {m['co']} #{m['bo']}")
        ra.extend(["0", "TEXT", "8", "TEN", "10", f"{cx:.3f}", "20", f"{cy:.3f}", "30", "0.0", "40", "12.0", "1", chu])
    ra.extend(["0", "ENDSEC", "0", "EOF"])
    return ("\r\n".join(ra) + "\r\n").encode("ascii")


def plt_so_do(sd: dict[str, Any]) -> bytes:
    """HPGL cho máy vẽ, máy cắt: 40 đơn vị = 1 mm. Bút 1: khung vải và đường cắt; bút 2: đường phụ, dấu bấm, dấu dùi, tên mảnh.

    Cách viết lấy từ `giac_so_do/giac/xuat.py` (nhánh giac-so-do của jawy2k7). Tọa độ làm tròn 0,025 mm theo chuẩn HPGL.
    """
    xy = lambda p: f"{round(p[0] * 40)},{round(p[1] * 40)}"

    def ve(v: list[list[float]], kin: bool = True) -> str:
        return f"PU{xy(v[0])};PD{','.join(map(xy, v[1:] + v[:1] if kin else v[1:]))};PU;"

    L, W = sd["dai_mm"], sd["W"]
    ra = ["IN;SP1;", ve([[0, 0], [L, 0], [L, W], [0, W]])]
    for m in sd["manh"]:
        ra.append(ve(m["dinh"]) if "dinh" in m else f"PU{xy(m['tam'])};CI{round(m['r'] * 40)},5;PU;")
    ra.append("SP2;SI0.4,0.6;")
    for m in sd["manh"]:
        phu = m.get("phu", {})
        ra += [ve(v, False) for v in phu.get("noi_bo", []) + phu.get("may", []) if len(v) > 1]
        for x, y in phu.get("bam", []):  # dấu cộng 6 mm
            ra += [ve([[x - 3, y], [x + 3, y]], False), ve([[x, y - 3], [x, y + 3]], False)]
        ra += [ve([[x + 2, y], [x, y + 2], [x - 2, y], [x, y - 2]]) for x, y in phu.get("dui", [])]  # hình thoi 4 mm
        ten = _khong_dau(f"{m['id']} {m['co']} #{m['bo']}")
        ra.append(f"PU{xy(_tam_chu(m))};LB{ten}\x03;")
    return ("\n".join(ra + ["SP0;PG;"]) + "\n").encode("ascii")
