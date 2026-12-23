"""Đọc file rập DXF kiểu AAMA/ASTM thành rập từng cỡ.

Mỗi chi tiết của mỗi cỡ là một block: đường cắt ở lớp 1, canh sợi ở lớp 7, dấu bấm lớp 4, đường bên trong lớp 8, dấu dùi
lớp 13, đường may lớp 14; các dòng chữ "Piece Name:", "Size:", "Quantity:" cho biết tên, cỡ, số mảnh.
Cách đọc lấy từ `giac_so_do/giac/doc_rap.py` (nhánh giac-so-do của jawy2k7), đổi ở bốn chỗ: tự lấy mọi cỡ có trong file,
tự nhận đơn vị, đơn giản hóa đường có quá 256 đỉnh, và không lật đầu mảnh khi canh sợi vẽ từ trên xuống.
"""
from __future__ import annotations

import io
import math
import re
from typing import Any, Callable

from ke_hoach.don import LoiDon, _dien_tich_dau, _manh

LOP_CAT, LOP_BAM, LOP_CANH_SOI, LOP_NOI_BO, LOP_DUI, LOP_MAY = "1", "4", "7", "8", "13", "14"
DUONG = ("LINE", "ARC", "LWPOLYLINE", "POLYLINE", "SPLINE", "ELLIPSE", "CIRCLE")
DON_VI = {"mm": 1.0, "cm": 10.0, "inch": 25.4}
MA_DON_VI = {1: "inch", 4: "mm", 5: "cm"}  # $INSUNITS; số khác thì không tin, đoán theo kích thước
SAI_SO = (0.05, 0.1, 0.25, 0.5)  # mm, sai số khi đổi đường cong thành đoạn thẳng
MAX_DINH = 256
CO_LY = (100.0, 4000.0)  # mm: cạnh dài nhất của rập phải nằm trong khoảng này
Diem = tuple[float, float]


def _gon(v: list[Diem]) -> list[Diem]:
    """Bỏ điểm trùng liền nhau và điểm cuối trùng điểm đầu."""
    ra: list[Diem] = []
    for p in v:
        if not ra or math.dist(p, ra[-1]) > 1e-9:
            ra.append(p)
    while len(ra) > 1 and math.dist(ra[0], ra[-1]) <= 1e-9:
        ra.pop()
    return ra


def _bot_dinh(v: list[Diem], eps: float) -> list[Diem]:
    """Douglas–Peucker cho đường kín: mọi đỉnh bỏ đi cách đường mới không quá eps."""
    def cach(p: Diem, a: Diem, b: Diem) -> float:
        dx, dy = b[0] - a[0], b[1] - a[1]
        d2 = dx * dx + dy * dy
        t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
        return math.dist(p, (a[0] + t * dx, a[1] + t * dy))

    xa = max(range(len(v)), key=lambda i: math.dist(v[0], v[i]))
    vong = v + [v[0]]
    giu = {0, xa, len(v)}
    cho = [(0, xa), (xa, len(v))]
    while cho:
        i, j = cho.pop()
        if j - i < 2:
            continue
        k = max(range(i + 1, j), key=lambda m: cach(vong[m], vong[i], vong[j]))
        if cach(vong[k], vong[i], vong[j]) > eps:
            giu.add(k)
            cho += [(i, k), (k, j)]
    return [vong[i] for i in sorted(giu) if i < len(v)]


def _vong_cat(khoi: Any, sai_so: float) -> list[list[Diem]]:
    """Các vòng kín trên lớp đường cắt; đường cắt vẽ bằng nhiều đoạn rời thì nối lại."""
    from ezdxf import edgeminer, edgesmith
    from ezdxf import path as dxfpath

    duong, roi = [], []
    for e in khoi:
        if e.dxf.layer != LOP_CAT or e.dxftype() not in DUONG:
            continue
        if e.dxftype() == "CIRCLE" or (e.dxftype() in ("LWPOLYLINE", "POLYLINE") and e.is_closed):
            duong.append(dxfpath.make_path(e))
        else:
            roi.append(e)
    if roi:
        kho = edgeminer.Deposit(list(edgesmith.edges_from_entities_2d(roi, gap_tol=1e-3)), gap_tol=1e-3)
        try:
            duong += [edgesmith.path2d_from_chain(c) for c in edgeminer.find_all_loops(kho, timeout=10)]
        except edgeminer.TimeoutError:
            raise LoiDon(f"Mảnh {khoi.name}: đường cắt gồm quá nhiều đoạn rời, không nối lại được") from None
    ra = [_gon([(p.x, p.y) for p in d.flattening(sai_so)]) for d in duong]
    return [v for v in ra if len(v) >= 3]


def _dau(khoi: Any, lop: str) -> list[Diem]:
    """Dấu trên một lớp: điểm, tâm hình tròn, hoặc điểm giữa đoạn thẳng."""
    ra = []
    for e in khoi:
        if e.dxf.layer != lop:
            continue
        p = {"POINT": lambda: e.dxf.location, "CIRCLE": lambda: e.ocs().to_wcs(e.dxf.center),
             "LINE": lambda: (e.dxf.start + e.dxf.end) / 2}.get(e.dxftype(), lambda: None)()
        if p is not None:
            ra.append((p.x, p.y))
    return ra


def _duong(khoi: Any, lop: str, sai_so: float) -> list[list[Diem]]:
    from ezdxf import path as dxfpath

    ra = [[(p.x, p.y) for p in dxfpath.make_path(e).flattening(sai_so)] for e in khoi
          if e.dxf.layer == lop and e.dxftype() in DUONG]
    return [d for d in ra if len(d) >= 2]


def _chu(khoi: Any) -> dict[str, str]:
    """Các dòng "Khóa: giá trị" trong block, khóa viết thường."""
    chu = [e.dxf.text for e in khoi.query("TEXT")] + [e.plain_text() for e in khoi.query("MTEXT")]
    return {k.strip().lower(): v.strip() for k, v in re.findall(r"([^:\n]+):([^\n]*)", "\n".join(chu))}


def _don_vi(doc: Any, canh: float, chon: str) -> tuple[str, str | None]:
    """(đơn vị, lời nhắc). `canh` là cạnh dài nhất của rập theo đơn vị trong file."""
    if chon != "tu_dong":
        return chon, None
    hop = lambda dv: CO_LY[0] <= canh * DON_VI[dv] <= CO_LY[1]
    khai = MA_DON_VI.get(doc.header.get("$INSUNITS", 0))
    if khai and hop(khai):
        return khai, None
    if hop("mm"):
        return "mm", "File không ghi rõ đơn vị, đang hiểu là mm. Hãy so kích thước mảnh bên dưới với rập thật."
    raise LoiDon("File không ghi rõ đơn vị và kích thước không giống mm. Hãy chọn cm hoặc inch ở ô đơn vị.")


def doc_dxf(du_lieu: bytes, don_vi: str = "tu_dong") -> dict[str, Any]:
    """{"sizes": [{"size", "pieces"}], "don_vi", "canh_bao"}; mảnh có thêm `phu` là các dấu và đường đi kèm. Sai thì LoiDon."""
    try:
        import ezdxf
        from ezdxf import recover
    except ImportError:
        raise LoiDon("Máy này chưa cài thư viện đọc DXF. Hãy chạy: uv sync") from None
    if don_vi != "tu_dong" and don_vi not in DON_VI:
        raise LoiDon("Đơn vị không hợp lệ")
    try:
        doc, _ = recover.read(io.BytesIO(du_lieu))
    except (OSError, ezdxf.DXFError, ValueError):
        raise LoiDon("File này không phải DXF, hoặc đã hỏng") from None

    khoi_rap, bo_qua = [], []
    for khoi in doc.blocks:
        if khoi.name.startswith("*") or not any(e.dxf.layer == LOP_CAT and e.dxftype() in DUONG for e in khoi):
            continue
        tt = _chu(khoi)
        if tt.get("size"):
            khoi_rap.append((khoi, tt))
        else:
            bo_qua.append(khoi.name)
    if not khoi_rap:
        raise LoiDon("Không thấy mảnh rập kiểu AAMA trong file DXF này: mỗi mảnh phải là một block có đường cắt ở lớp 1 và dòng chữ \"Size:\"")

    tho = {k.name: _vong_cat(k, SAI_SO[0]) for k, _ in khoi_rap}
    canh = max((max(max(c) - min(c) for c in zip(*v)) for ds in tho.values() for v in ds), default=0.0)
    if not canh:
        raise LoiDon("Đường cắt (lớp 1) trong file không khép kín")
    dv, nhac = _don_vi(doc, canh, don_vi)
    k = DON_VI[dv]
    canh_bao = [nhac] if nhac else []
    if bo_qua:
        canh_bao.append(f"Bỏ qua {len(bo_qua)} mảnh không ghi cỡ: {', '.join(bo_qua[:5])}{'…' if len(bo_qua) > 5 else ''}.")

    rap: dict[str, list[dict[str, Any]]] = {}
    bot, chieu = [], set()
    for khoi, tt in khoi_rap:
        noi = f"Mảnh {khoi.name}"
        canh_soi = [e for e in khoi if e.dxf.layer == LOP_CANH_SOI and e.dxftype() == "LINE"]
        dai_nhat = max(canh_soi, key=lambda e: e.dxf.start.distance(e.dxf.end), default=None)
        if not tho[khoi.name]:
            raise LoiDon(f"{noi}: đường cắt (lớp 1) không khép kín")
        if dai_nhat is None or dai_nhat.dxf.start.distance(dai_nhat.dxf.end) < 1e-6:
            raise LoiDon(f"{noi}: thiếu canh sợi (đoạn thẳng ở lớp 7)")
        d = dai_nhat.dxf.end - dai_nhat.dxf.start
        huong = math.degrees(math.atan2(d.y, d.x))
        # Đoạn canh sợi vẽ xuôi hay ngược là tùy phần mềm. Đưa về (-45°, 135°] để các mảnh giữ đúng chiều tương đối như trong file.
        goc = huong if -45 < huong <= 135 else huong + 180 if huong <= -45 else huong - 180
        chieu.add(goc == huong)

        hinh: list[Diem] = []
        for s in SAI_SO:
            v = max(_vong_cat(khoi, s / k), key=lambda x: abs(_dien_tich_dau(x)))
            hinh = v if len(v) <= MAX_DINH else _bot_dinh(v, s / k)
            if len(hinh) <= MAX_DINH:
                if s > SAI_SO[0] or hinh is not v:
                    bot.append(khoi.name)
                break
        else:
            raise LoiDon(f"{noi}: đường cắt có quá nhiều đỉnh ({len(hinh)}), tối đa {MAX_DINH}")

        c, s_ = math.cos(math.radians(-goc)), math.sin(math.radians(-goc))
        xoay = lambda p: ((c * p[0] - s_ * p[1]) * k, (s_ * p[0] + c * p[1]) * k)
        xs, ys = zip(*map(xoay, hinh))
        x0, y0, y1 = min(xs), min(ys), max(ys)
        thuong: Callable[[Diem], list[float]] = lambda p: [round(xoay(p)[0] - x0, 6), round(xoay(p)[1] - y0, 6)]
        guong: Callable[[Diem], list[float]] = lambda p: [round(xoay(p)[0] - x0, 6), round(y1 - xoay(p)[1], 6)]
        so = [int(x) for x in re.findall(r"\d+", tt.get("quantity", "1"))] or [1]  # "1,1": một mảnh thường, một mảnh lật gương
        ten, ds = tt.get("piece name") or khoi.name, rap.setdefault(tt["size"], [])
        for ten_m, sl, f in ((ten, so[0], thuong), (f"{ten} (lật)", so[1] if len(so) > 1 else 0, guong)):
            if sl <= 0:
                continue
            if any(p["id"] == ten_m for p in ds):
                raise LoiDon(f"Cỡ {tt['size']}: mảnh {ten_m} xuất hiện hai lần")
            phu = {"bam": [f(p) for p in _dau(khoi, LOP_BAM)], "dui": [f(p) for p in _dau(khoi, LOP_DUI)],
                   "noi_bo": [[f(p) for p in x] for x in _duong(khoi, LOP_NOI_BO, SAI_SO[0] / k)],
                   "may": [[f(p) for p in x] for x in _duong(khoi, LOP_MAY, SAI_SO[0] / k)]}
            ds.append({"id": ten_m, "quantity": sl, "vertices": [f(p) for p in hinh],
                       **({"phu": phu} if any(phu.values()) else {})})
    if bot:
        canh_bao.append(f"{len(bot)} mảnh có đường viền quá nhiều đỉnh nên đã được đơn giản hóa, lệch không quá 0,5 mm.")
    if len(chieu) > 1:
        canh_bao.append("Canh sợi trong file có đoạn vẽ xuôi, đoạn vẽ ngược. Công cụ giữ chiều các mảnh như hình vẽ trong file; hãy nhìn lại hình bên dưới.")
    bo = {t: sorted((p["id"], p["quantity"]) for p in ds) for t, ds in rap.items()}
    if len(set(map(str, bo.values()))) > 1:
        canh_bao.append("Các cỡ trong file không có cùng danh sách mảnh. Hãy kiểm lại xem có cỡ nào thiếu mảnh không.")
    return {"sizes": [{"size": t, "pieces": _manh(ds, f"Cỡ {t}")} for t, ds in rap.items()], "don_vi": dv, "canh_bao": canh_bao}
