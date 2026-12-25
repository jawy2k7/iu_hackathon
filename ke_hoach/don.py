"""Đọc và kiểm đơn cắt: rập, số lượng từng cỡ, cài đặt vải và bàn; bù độ co."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, NamedTuple

from src.verifier import check_input

GOC = Path(__file__).resolve().parent.parent
THU_MUC_MAU = GOC / "tests" / "stress"
MAU = {"r01_quan_jean": "Quần jean", "r02_quan_jean_nho": "Quần jean nhỏ", "r03_quan_short": "Quần short"}

MAC_DINH: dict[str, Any] = {
    "kho_mm": 1500, "dai_ban_mm": 10000, "max_lop": 80, "min_lop": 1, "max_bo": 60, "max_lan_cat": 6,
    "dau_ban_mm": 40, "huong": "moi_bo", "co_doc": 0, "co_ngang": 0, "lop_chan": False, "cat_du": 0, "giay": 300, "gia_cat_m": 8, "giu_m": 10}
GIOI_HAN: dict[str, tuple[float, float]] = {
    "kho_mm": (300, 4000), "dai_ban_mm": (500, 30000), "max_lop": (1, 500), "min_lop": (1, 500), "max_bo": (1, 200),
    "max_lan_cat": (1, 60), "dau_ban_mm": (0, 1000), "co_doc": (0, 20), "co_ngang": (0, 20), "cat_du": (0, 20), "gia_cat_m": (0, 200), "giu_m": (0, 200),
    "giay": (15, 300), "so_luong": (1, 20000), "so_co": (1, 12)}
PHU_THUC = 0.75  # độ phủ dè dặt, để ước số lần cắt thực sự cần
DU_LAN_CAT = 3   # số lần cắt dư ra ngoài mức ước, cho bộ chọn có chỗ xoay
SO_NGUYEN = {"max_lop", "min_lop", "max_bo", "max_lan_cat"}
TEN_O = {"kho_mm": "Khổ vải", "dai_ban_mm": "Chiều dài bàn", "max_lop": "Số lớp tối đa", "min_lop": "Số lớp tối thiểu",
         "max_bo": "Số bộ tối đa mỗi sơ đồ", "max_lan_cat": "Số lần cắt tối đa", "dau_ban_mm": "Thừa hai đầu",
         "co_doc": "Co dọc", "co_ngang": "Co ngang", "cat_du": "Cho cắt dư", "giay": "Thời gian tính",
         "gia_cat_m": "Tiền một lần cắt (tính bằng mét vải)", "giu_m": "Đầu cuộn còn dùng được"}
HUONG = [
    {"id": "mot_chieu", "ten": "Tất cả một chiều", "mo_ta": "Mọi mảnh giữ đúng một hướng. Đều màu nhất, tốn vải nhất."},
    {"id": "moi_bo", "ten": "Mỗi bộ một chiều", "mo_ta": "Các mảnh của một sản phẩm cùng hướng; hai sản phẩm có thể ngược đầu nhau."},
    {"id": "manh_180", "ten": "Từng mảnh 0° hoặc 180°", "mo_ta": "Mỗi mảnh tự chọn xuôi hoặc ngược."},
    {"id": "tu_do", "ten": "Tự do", "mo_ta": "Xoay góc bất kỳ. Ít vải nhất, chỉ hợp vải không kén chiều."}]
# (dài, ngang) so với cỡ M, dùng khi chỉ có rập một cỡ: ước lượng, không thay được rập nhảy cỡ thật
TI_LE_CO = {"XS": (0.94, 0.90), "S": (0.97, 0.95), "M": (1.0, 1.0), "L": (1.03, 1.05), "XL": (1.06, 1.10), "XXL": (1.09, 1.15)}
BO_NHO_NHAT = 5e4  # mm²: rập cả bộ nhỏ hơn 5 dm² thì nhiều khả năng nhập nhầm đơn vị
# Số ví dụ để điền nhanh, KHÔNG phải số đo; mỗi loại vải phải thử co thật
WASH = [{"id": "khong", "ten": "Không bù", "co_doc": 0, "co_ngang": 0},
        {"id": "nhe", "ten": "Wash nhẹ (số ví dụ)", "co_doc": 2, "co_ngang": 1},
        {"id": "vua", "ten": "Wash vừa (số ví dụ)", "co_doc": 3, "co_ngang": 2},
        {"id": "manh", "ten": "Wash mạnh (số ví dụ)", "co_doc": 5, "co_ngang": 2.5},
        {"id": "rat_manh", "ten": "Wash rất mạnh (số ví dụ)", "co_doc": 8, "co_ngang": 4}]


class LoiDon(ValueError):
    """Đơn sai; thông báo viết cho người dùng đọc."""


def _so(v: Any, ten: str, nguyen: bool = False) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) < 1e15:  # NaN cũng rơi vào đây
        raise LoiDon(f"{ten} phải là một số hợp lệ")
    if nguyen and v != int(v):
        raise LoiDon(f"{ten} phải là số nguyên")
    return int(v) if nguyen else float(v)


def doc_cai_dat(vao: Any) -> dict[str, Any]:
    """Ghép với mặc định và kiểm từng ô."""
    if not isinstance(vao, dict):
        raise LoiDon("Phần cài đặt không đúng dạng")
    la = set(vao) - set(MAC_DINH)
    if la:
        raise LoiDon(f"Cài đặt lạ: {', '.join(sorted(map(str, la)))}")
    cd = {**MAC_DINH, **vao}
    if cd["max_lan_cat"] is None:  # để trống = tự tính, `doc_don` sẽ điền theo đơn
        cd["max_lan_cat"] = MAC_DINH["max_lan_cat"]
    for k, ten in TEN_O.items():
        cd[k] = _so(cd[k], ten, k in SO_NGUYEN)
        a, b = GIOI_HAN[k]
        if not a <= cd[k] <= b:
            raise LoiDon(f"{ten} phải từ {a:g} đến {b:g}")
    if not isinstance(cd["huong"], str) or cd["huong"] not in {h["id"] for h in HUONG}:
        raise LoiDon("Hướng mảnh không hợp lệ")
    if not isinstance(cd["lop_chan"], bool):
        raise LoiDon("Ô số lớp chẵn phải là có hoặc không")
    if cd["min_lop"] > cd["max_lop"]:
        raise LoiDon("Số lớp tối thiểu đang lớn hơn số lớp tối đa")
    if cd["lop_chan"] and cd["max_lop"] < 2:
        raise LoiDon("Muốn số lớp chẵn thì số lớp tối đa phải từ 2")
    if cd["dai_ban_mm"] - cd["dau_ban_mm"] < 100:
        raise LoiDon("Bàn quá ngắn so với phần thừa hai đầu")
    if cd["huong"] == "tu_do" and cd["co_doc"] != cd["co_ngang"]:
        raise LoiDon("Hướng tự do chỉ bù được khi co dọc bằng co ngang, vì mảnh đã xoay thì không còn đúng canh vải")
    return cd


def _dien_tich_dau(v: list[list[float]]) -> float:
    return sum(v[i - 1][0] * v[i][1] - v[i][0] * v[i - 1][1] for i in range(len(v))) / 2


def dien_tich_bo(pieces: list[dict[str, Any]]) -> float:
    """Diện tích rập của một bộ (mm²)."""
    return sum(p["quantity"] * (math.pi * p["radius"] ** 2 if "radius" in p else abs(_dien_tich_dau(p["vertices"]))) for p in pieces)


def _phu(vao: Any, noi: str) -> dict[str, list[Any]]:
    """Dấu và đường đi kèm mảnh (từ DXF): bam, dui là các điểm; noi_bo, may là các đường. Không dùng khi xếp, chỉ để xuất."""
    if not isinstance(vao, dict) or set(vao) - {"bam", "dui", "noi_bo", "may"}:
        raise LoiDon(f"{noi}: phần dấu và đường phụ không đúng dạng")

    def diem(ds: Any) -> list[list[float]]:
        if not isinstance(ds, list) or not all(isinstance(q, (list, tuple)) and len(q) == 2 for q in ds) or len(ds) > 5000:
            raise LoiDon(f"{noi}: dấu hoặc đường phụ không đúng dạng")
        return [[round(_so(x, f"{noi}: tọa độ dấu"), 6) for x in q] for q in ds]

    ra: dict[str, list[Any]] = {k: diem(vao.get(k, [])) for k in ("bam", "dui")}
    for k in ("noi_bo", "may"):
        if not isinstance(vao.get(k, []), list) or len(vao.get(k, [])) > 200:
            raise LoiDon(f"{noi}: đường phụ không đúng dạng")
        ra[k] = [diem(d) for d in vao.get(k, [])]
    return ra


def _manh(ds: Any, noi: str) -> list[dict[str, Any]]:
    """Kiểm một bộ rập và đưa về dạng chuẩn (đỉnh ngược chiều kim đồng hồ, bỏ đỉnh trùng liền nhau)."""
    if not isinstance(ds, list) or not ds:
        raise LoiDon(f"{noi}: không có mảnh rập nào")
    if len(ds) > 100:
        raise LoiDon(f"{noi}: quá 100 loại mảnh")
    ra, thay = [], set()
    for i, p in enumerate(ds, 1):
        if not isinstance(p, dict) or not str(p.get("id", "")).strip():
            raise LoiDon(f"{noi}: mảnh thứ {i} thiếu tên (id)")
        ten = str(p["id"]).strip()[:80]
        if ten in thay:
            raise LoiDon(f"{noi}: trùng tên mảnh {ten}")
        thay.add(ten)
        sl = _so(p.get("quantity", 1), f"{noi}, mảnh {ten}: số lượng", True)
        if not 1 <= sl <= 100:
            raise LoiDon(f"{noi}, mảnh {ten}: số lượng phải từ 1 đến 100")
        if "vertices" in p:
            v = p["vertices"]
            if not isinstance(v, list) or not all(isinstance(q, (list, tuple)) and len(q) == 2 for q in v):
                raise LoiDon(f"{noi}, mảnh {ten}: tọa độ không đúng dạng")
            v = [[round(_so(x, f"{noi}, mảnh {ten}: tọa độ"), 6) for x in q] for q in v]
            v = [q for j, q in enumerate(v) if q != v[j - 1]]
            if not 3 <= len(v) <= 256:
                raise LoiDon(f"{noi}, mảnh {ten}: phải có từ 3 đến 256 đỉnh")
            if any(abs(x) > 1e6 for q in v for x in q):
                raise LoiDon(f"{noi}, mảnh {ten}: tọa độ quá lớn, đơn vị phải là mm")
            if _dien_tich_dau(v) < 0:
                v.reverse()
            if _dien_tich_dau(v) < 1:
                raise LoiDon(f"{noi}, mảnh {ten}: đường viền tự cắt, hoặc diện tích gần bằng 0")
            if check_input({"L": 6000, "W": 1500, "pieces": [{"id": "m", "quantity": 1, "vertices": v}]}):
                raise LoiDon(f"{noi}, mảnh {ten}: đường viền tự cắt hoặc gập lại")
            ra.append({"id": ten, "quantity": sl, "vertices": v,
                       **({"phu": _phu(p["phu"], f"{noi}, mảnh {ten}")} if p.get("phu") else {})})
        elif "radius" in p:
            r = _so(p["radius"], f"{noi}, mảnh {ten}: bán kính")
            if not 0.5 <= r <= 5000:
                raise LoiDon(f"{noi}, mảnh {ten}: bán kính không hợp lệ")
            ra.append({"id": ten, "quantity": sl, "radius": r})
        else:
            raise LoiDon(f"{noi}, mảnh {ten}: thiếu tọa độ (vertices) hoặc bán kính (radius)")
    return ra


def phong(pieces: list[dict[str, Any]], a: float, b: float) -> list[dict[str, Any]]:
    """Phóng rập a lần theo x (chiều dài vải), b lần theo y. Hình tròn phóng lệch thành đa giác bao ngoài."""
    if a == b == 1:
        return pieces
    ra = []
    for p in pieces:
        q = {"id": p["id"], "quantity": p["quantity"]}
        if "vertices" in p:
            keo = lambda ds: [[round(x * a, 6), round(y * b, 6)] for x, y in ds]
            q["vertices"] = keo(p["vertices"])
            if "phu" in p:
                q["phu"] = {k: keo(v) if k in ("bam", "dui") else [keo(d) for d in v] for k, v in p["phu"].items()}
        elif abs(a - b) < 1e-12:
            q["radius"] = p["radius"] * a
        else:
            n = 48
            r = p["radius"] / math.cos(math.pi / n)
            q["vertices"] = [[round(r * a * math.cos(2 * math.pi * i / n), 6), round(r * b * math.sin(2 * math.pi * i / n), 6)]
                             for i in range(n)]
        ra.append(q)
    return ra


class Cuon(NamedTuple):
    """Một cuộn vải: tên, số mét, khổ cắt được (mm)."""

    ten: str
    met: float
    kho_mm: float


def doc_cuon_kho(vao: Any, kho_mac_dinh: float) -> list[Cuon]:
    """Kiểm danh sách cuộn: [{"ten", "met", "kho_mm"}]; thiếu khổ thì dùng khổ của đơn."""
    if not isinstance(vao, list) or not 1 <= len(vao) <= 200:
        raise LoiDon("Nhập từ 1 đến 200 cuộn vải")
    ra: list[Cuon] = []
    for i, c in enumerate(vao, 1):
        if not isinstance(c, dict):
            raise LoiDon(f"Cuộn thứ {i} không đúng dạng")
        ten = str(c.get("ten") or f"Cuộn {i}").strip()[:30] or f"Cuộn {i}"
        kho = c.get("kho_mm")
        met, kho = _so(c.get("met"), f"{ten}: số mét"), kho_mac_dinh if kho is None else _so(kho, f"{ten}: khổ")
        if not 0.5 <= met <= 2000:
            raise LoiDon(f"{ten}: chiều dài phải từ 0,5 đến 2.000 m")
        if not GIOI_HAN["kho_mm"][0] <= kho <= GIOI_HAN["kho_mm"][1]:
            raise LoiDon(f"{ten}: khổ phải từ {GIOI_HAN['kho_mm'][0] / 10:g} đến {GIOI_HAN['kho_mm'][1] / 10:g} cm")
        if any(ten == x.ten for x in ra):
            raise LoiDon(f"Có hai cuộn cùng tên {ten}")
        ra.append(Cuon(ten, met, kho))
    return ra


def doc_mau(ma: str) -> dict[str, Any]:
    """Rập mẫu trong repo."""
    if ma not in MAU:
        raise LoiDon("Không có mẫu rập này")
    return {"ten": MAU[ma], "pieces": json.loads((THU_MUC_MAU / f"{ma}.json").read_text(encoding="utf-8"))["pieces"]}


def doc_don(vao: Any, kiem_kho: bool = True) -> dict[str, Any]:
    """Thân yêu cầu (xem API.md) -> đơn sẵn sàng để tính: {ten, sizes, cai_dat, canh_bao, cuon}. Sai thì ném LoiDon.

    `kiem_kho=False`: giữ khổ của đơn dù cuộn hẹp hơn (khi chỉ chọn lại từ các sơ đồ đã xếp).
    """
    if not isinstance(vao, dict):
        raise LoiDon("Đơn không đúng dạng")
    cd = doc_cai_dat(vao.get("cai_dat") or {})
    cuon = doc_cuon_kho(vao["cuon"], cd["kho_mm"]) if vao.get("cuon") else []
    if cuon and kiem_kho:
        cd["kho_mm"] = min(c.kho_mm for c in cuon)
    co = vao.get("co")
    if not isinstance(co, list) or not co:
        raise LoiDon("Đơn chưa có cỡ nào")
    if len(co) > GIOI_HAN["so_co"][1]:
        raise LoiDon(f"Tối đa {GIOI_HAN['so_co'][1]:g} cỡ mỗi đơn")
    rap = vao.get("rap")
    if not isinstance(rap, dict):
        raise LoiDon("Chưa chọn rập")
    tung_co, goc = None, None
    if "sizes" in rap:
        if not isinstance(rap["sizes"], list) or not all(isinstance(s, dict) for s in rap["sizes"]):
            raise LoiDon("File rập nhiều cỡ không đúng dạng")
        tung_co = {str(s.get("size", "")).strip()[:20]: _manh(s.get("pieces"), f"Cỡ {str(s.get('size'))[:20]}") for s in rap["sizes"][:50]}
    elif "pieces" in rap:
        goc = _manh(rap["pieces"], "Rập")
    elif "mau" in rap:
        goc = _manh(doc_mau(str(rap["mau"]))["pieces"], "Rập mẫu")
    else:
        raise LoiDon("Chưa chọn rập")
    sizes, canh_bao, co_la = [], [], []
    for c in co:
        if not isinstance(c, dict) or not str(c.get("ten", "")).strip():
            raise LoiDon("Có cỡ chưa đặt tên")
        ten = str(c["ten"]).strip()[:20]
        if any(s["size"] == ten for s in sizes):
            raise LoiDon(f"Trùng cỡ {ten}")
        sl = _so(c.get("so_luong"), f"Số lượng cỡ {ten}", True)
        a, b = GIOI_HAN["so_luong"]
        if not a <= sl <= b:
            raise LoiDon(f"Số lượng cỡ {ten} phải từ {a:g} đến {b:g}")
        rap_co = str(c.get("rap_co") or ten).strip()[:20]
        if tung_co is not None:
            if rap_co not in tung_co:
                raise LoiDon(f"File rập không có cỡ {rap_co}")
            manh = tung_co[rap_co]
        else:
            tl = c.get("ti_le") or TI_LE_CO.get(rap_co.upper())
            if tl is None:
                tl = (1.0, 1.0)
                co_la.append(ten)
            if not isinstance(tl, (list, tuple)) or len(tl) != 2:
                raise LoiDon(f"Tỉ lệ cỡ {ten} phải gồm hai số")
            tl = [_so(x, f"Tỉ lệ cỡ {ten}") for x in tl]
            if not all(0.3 <= x <= 3 for x in tl):
                raise LoiDon(f"Tỉ lệ cỡ {ten} phải từ 30% đến 300%")
            manh = phong(goc, *tl)
        co_rieng = {}
        for k in ("co_doc", "co_ngang"):  # mỗi dòng cỡ có thể đi một mức wash riêng, vẫn nằm chung sơ đồ
            co_rieng[k] = _so(c.get(k, cd[k]), f"{TEN_O[k]} cỡ {ten}")
            if not GIOI_HAN[k][0] <= co_rieng[k] <= GIOI_HAN[k][1]:
                raise LoiDon(f"{TEN_O[k]} cỡ {ten} phải từ {GIOI_HAN[k][0]:g} đến {GIOI_HAN[k][1]:g}")
        if cd["huong"] == "tu_do" and co_rieng["co_doc"] != co_rieng["co_ngang"]:
            raise LoiDon(f"Cỡ {ten}: hướng tự do chỉ bù được khi co dọc bằng co ngang")
        manh = phong(manh, *(1 / (1 - co_rieng[k] / 100) for k in ("co_doc", "co_ngang")))
        for p in manh:
            if cd["huong"] != "tu_do" and "vertices" in p:
                ys = [y for _, y in p["vertices"]]
                xs = [x for x, _ in p["vertices"]]
                if max(ys) - min(ys) > cd["kho_mm"]:
                    raise LoiDon(f"Cỡ {ten}, mảnh {p['id']} rộng {(max(ys) - min(ys)) / 10:.4g} cm, không lọt khổ vải {cd['kho_mm'] / 10:g} cm")
                if max(xs) - min(xs) > cd["dai_ban_mm"] - cd["dau_ban_mm"]:
                    raise LoiDon(f"Cỡ {ten}, mảnh {p['id']} dài {(max(xs) - min(xs)) / 1000:.4g} m, không vừa bàn {cd['dai_ban_mm'] / 1000:g} m "
                                 f"sau khi trừ {cd['dau_ban_mm'] / 10:g} cm thừa hai đầu")
            if "radius" in p and 2 * p["radius"] > min(cd["kho_mm"], cd["dai_ban_mm"]):
                raise LoiDon(f"Cỡ {ten}, mảnh {p['id']} không lọt khổ vải")
        sizes.append({"size": ten, "sets": sl, "pieces": manh})
    if cd["lop_chan"] and any(s["sets"] % 2 and math.floor(s["sets"] * (1 + cd["cat_du"] / 100) + 1e-9) == s["sets"] for s in sizes):
        canh_bao.append("Số lớp chẵn không cắt ra đúng số lượng lẻ, nên các cỡ có số lượng lẻ được cắt dư 1 bộ.")
    if min(dien_tich_bo(s["pieces"]) for s in sizes) < BO_NHO_NHAT:
        canh_bao.append("Rập của cả bộ rất nhỏ. Hãy kiểm lại đơn vị: tọa độ trong file phải là mm, không phải cm hay inch.")
    if co_la and len(sizes) > 1:
        canh_bao.append(f"Chưa có tỉ lệ cho cỡ {', '.join(co_la)} nên đang dùng y nguyên rập gốc. Hãy nhập tỉ lệ hoặc tải rập từng cỡ.")
    lop_it = cd["min_lop"] + cd["min_lop"] % 2 if cd["lop_chan"] else cd["min_lop"]
    for s in sizes:  # mỗi sơ đồ có cỡ này đều trải ít nhất min_lop lớp, nên cắt ít nhất chừng ấy bộ
        if tran_cat(s["sets"], cd) < lop_it:
            raise LoiDon(f"Cỡ {s['size']} đặt {s['sets']} bộ, ít hơn số lớp tối thiểu {lop_it}, nên không cắt đúng số lượng được. "
                         f"Hãy giảm số lớp tối thiểu xuống không quá {tran_cat(s['sets'], cd)}.")
    can, nen = lan_cat_it_nhat(sizes, cd), goi_y_lan_cat(sizes, cd)
    if (vao.get("cai_dat") or {}).get("max_lan_cat") is None:  # người dùng không nhập: tự tính
        if can > GIOI_HAN["max_lan_cat"][1]:
            raise LoiDon(_loi_lan_cat(sizes, cd, can, nen))
        cd["max_lan_cat"] = nen
    elif can > cd["max_lan_cat"]:
        raise LoiDon(_loi_lan_cat(sizes, cd, can, nen))
    elif cd["max_lan_cat"] < min(lan_cat_it_nhat(sizes, cd, PHU_THUC), GIOI_HAN["max_lan_cat"][1]):
        canh_bao.append(f"Số lần cắt tối đa {cd['max_lan_cat']} khá sát với đơn này. Nếu không ra kế hoạch, hãy tăng lên {nen} "
                        "hoặc để trống ô đó.")
    if tung_co is None and len(sizes) > 1:
        canh_bao.append("Các cỡ đang được phóng từ một rập, chỉ là ước lượng. Muốn số chắc thì tải rập thật của từng cỡ.")
    ghep = vao.get("ghep")  # đơn do `gop.py` tạo: nói rõ chữ nào là đơn nào
    if isinstance(ghep, dict) and isinstance(ghep.get("don"), list):
        canh_bao.append("Đơn ghép: " + ", ".join(f"{c} = {str(t)[:80]}" for c, t in zip("ABCDEF", ghep["don"]))
                        + ". Phần mềm không biết loại vải và màu: chỉ cắt chung khi cùng loại vải, cùng màu, cùng cây vải.")
        canh_bao += [str(x)[:300] for x in (ghep.get("canh_bao") or [])[:20]]
    return {"ten": (str(vao.get("ten") or "").strip() or "Đơn cắt")[:80], "sizes": sizes, "cai_dat": cd, "canh_bao": canh_bao, "cuon": cuon}


def _loi_lan_cat(sizes: list[dict[str, Any]], cd: dict[str, Any], can: int, nen: int) -> str:
    """Câu báo thiếu số lần cắt: nói rõ tăng ô nào lên bao nhiêu."""
    k, tran = cd["max_lan_cat"], int(GIOI_HAN["max_lan_cat"][1])
    cach = []
    if can <= tran:
        cach.append(f"tăng số lần cắt tối đa lên {nen} (ít nhất {can}), hoặc để trống ô đó cho công cụ tự tính")
        k_dich = k
    else:
        k_dich = tran  # vượt cả giới hạn của công cụ: chỉ còn cách đổi bàn hoặc lớp
    lop = next((n for n in range(cd["max_lop"] + 1, int(GIOI_HAN["max_lop"][1]) + 1)
                if lan_cat_it_nhat(sizes, {**cd, "max_lop": n}) <= k_dich), None)
    if lop:
        cach.append(f"tăng số lớp tối đa lên ít nhất {lop}")
    ban = next((b for b in range(int(cd["dai_ban_mm"]) // 500 * 500 + 500, int(GIOI_HAN["dai_ban_mm"][1]) + 1, 500)
                if lan_cat_it_nhat(sizes, {**cd, "dai_ban_mm": b}) <= k_dich), None)
    if ban:
        cach.append(f"tăng chiều dài bàn lên ít nhất {ban / 1000:g} m".replace(".", ","))
    dang = f"trong khi đang cho tối đa {k}" if can <= tran else f"mà công cụ chỉ lập tối đa {tran}"
    return (f"Đơn này cần ít nhất {can} lần cắt với bàn {cd['dai_ban_mm'] / 1000:g} m và {cd['max_lop']} lớp, {dang}. "
            + (f"Hãy {'; hoặc '.join(cach)}." if cach else "Hãy chia đơn thành nhiều đơn nhỏ hơn."))


def goi_y_lan_cat(sizes: list[dict[str, Any]], cd: dict[str, Any]) -> int:
    """Số lần cắt tối đa nên để: mức mặc định; đơn lớn thì theo số lần cần ở độ phủ dè dặt cộng vài lần dư, hoặc số cỡ."""
    it = lan_cat_it_nhat(sizes, cd, PHU_THUC)
    # nhiều cỡ thì cần ít nhất chừng ấy lần cắt mới dễ ra đúng số lượng (đơn 12 cỡ: 6 lần không ra, 9 lần ra)
    return int(min(GIOI_HAN["max_lan_cat"][1], max(MAC_DINH["max_lan_cat"], it + DU_LAN_CAT, len(sizes))))


def goi_y_don(vao: Any) -> dict[str, int]:
    """Cho trang web: số lần cắt ít nhất và số nên để của một đơn (bỏ qua số người dùng đã nhập)."""
    if not isinstance(vao, dict) or not isinstance(vao.get("cai_dat") or {}, dict):
        raise LoiDon("Đơn không đúng dạng")
    cd = {k: v for k, v in (vao.get("cai_dat") or {}).items() if k != "max_lan_cat"}
    don = doc_don({**vao, "cai_dat": cd})
    return {"it_nhat": lan_cat_it_nhat(don["sizes"], don["cai_dat"]), "goi_y": don["cai_dat"]["max_lan_cat"]}


def lan_cat_it_nhat(sizes: list[dict[str, Any]], cd: dict[str, Any], phu: float = 1.0) -> int:
    """Số lần cắt ít nhất nếu phủ được `phu` mặt bàn; phu = 1 là cận dưới chắc chắn."""
    lop = cd["max_lop"] // 2 * 2 if cd["lop_chan"] else cd["max_lop"]
    mot_lan = min(phu * cd["kho_mm"] * (cd["dai_ban_mm"] - cd["dau_ban_mm"]) / min(dien_tich_bo(s["pieces"]) for s in sizes), cd["max_bo"]) * lop
    dt = sum(s["sets"] * dien_tich_bo(s["pieces"]) for s in sizes)
    return max(1, math.ceil(dt / (phu * cd["kho_mm"] * (cd["dai_ban_mm"] - cd["dau_ban_mm"]) * lop) - 1e-9),
               math.ceil(sum(s["sets"] for s in sizes) / max(mot_lan, 1e-9) - 1e-9))


def tran_cat(sl: int, cd: dict[str, Any]) -> int:
    """Số bộ nhiều nhất được cắt cho một cỡ đặt `sl` bộ."""
    t = math.floor(sl * (1 + cd["cat_du"] / 100) + 1e-9)
    return t + 1 if cd["lop_chan"] and sl % 2 and t == sl else t
