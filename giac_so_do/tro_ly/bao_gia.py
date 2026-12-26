"""Báo giá nhanh cho người bán hàng nhỏ: danh mục rập và vải, tính số mét vải bằng chính hàm của nút Chạy, rồi tính tiền.

Giá trong `loai_vai.csv` là giá mẫu để thử, không phải báo giá của nhà cung cấp; tên trong `rap_co_san.csv` do đội đặt theo hình chi tiết. Sửa hai tệp này là trang đổi theo.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any, Mapping

from giac.cau_hinh import CauHinh
from giac.doc_de import LoiDe, doc_de
from web import app as web_app

THU_MUC = Path(__file__).resolve().parent
LoiYeuCau = web_app.LoiYeuCau
# Khoảng nhận của từng ô: (thấp nhất, cao nhất). Ngoài khoảng này gần như chắc chắn là gõ nhầm đơn vị.
KHOANG = {"so_luong": (0, 5000), "kho_vai_mm": (500, 3200), "gia_vai": (1000, 5_000_000), "tien_cong": (0, 5_000_000), "phu_lieu": (0, 5_000_000), "gia_ban": (1000, 50_000_000),
          "loi_pct": (0, 500), "du_pct": (0, 30), "so_lop": (1, 200), "so_ngay": (1, 365), "dai_ban_mm": (1000, 30_000)}
_khoa, _cho = threading.Lock(), threading.Semaphore(2)  # tối đa hai lượt xếp cùng lúc
_nho: OrderedDict[str, dict[str, Any]] = OrderedDict()  # kết quả đã tính, theo dữ liệu đầu vào
_rap_rieng: OrderedDict[str, dict[str, Any]] = OrderedDict()  # rập khách tải lên, chỉ giữ trong bộ nhớ


def loai_vai() -> list[dict[str, Any]]:
    """Các loại vải gợi ý, kèm giá mẫu."""
    with open(THU_MUC / "loai_vai.csv", encoding="utf-8") as f:
        return [{**d, "kho_vai_mm": int(d["kho_vai_mm"]), "gia_vai": int(d["gia_vai"]), "co_chieu": d["co_chieu"] == "1", "hop_voi": d["hop_voi"].split("|")} for d in csv.DictReader(f)]


def _duong(diem: list[list[float]], dx: float = 0, dy: float = 0) -> str:
    return "M" + "L".join(f"{round(x + dx)} {round(y + dy)}" for x, y in diem) + "Z"


def hinh_rap(de: Mapping[str, Any]) -> dict[str, Any]:
    """Hình nhỏ của một bộ rập: các chi tiết của cỡ giữa bày thành hàng, chi tiết to trước."""
    co = list(de["order"])[min(1, len(de["order"]) - 1)]
    o = [(min(x for x, _ in p["vertices"]), min(y for _, y in p["vertices"]), max(x for x, _ in p["vertices"]), max(y for _, y in p["vertices"]), p["vertices"]) for p in de["pieces"] if p["size"] == co]
    o.sort(key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
    rong = max(1.7 * math.sqrt(sum((b[2] - b[0]) * (b[3] - b[1]) for b in o)), max(b[2] - b[0] for b in o))
    x = y = cao = xa = 0.0
    d = []
    for x0, y0, x1, y1, v in o:
        if x and x + x1 - x0 > rong:
            x, y, cao = 0.0, y + cao + 40, 0.0
        d.append(_duong(v, x - x0, y - y0))
        x, cao = x + x1 - x0 + 40, max(cao, y1 - y0)
        xa = max(xa, x - 40)
    return {"khung": [round(xa), round(y + cao)], "d": d}


def _thong_tin_rap(ma: str, ten: str, loai: str, de: Mapping[str, Any]) -> dict[str, Any]:
    dem = {c: sum(p.get("quantity", 1) for p in de["pieces"] if p["size"] == c) for c in de["order"]}
    return {"ma": ma, "ten": ten, "loai": loai, "co": list(de["order"]), "so_chi_tiet": max(dem.values()), "hinh": hinh_rap(de)}


def rap_co_san() -> list[dict[str, Any]]:
    """Các bộ rập có sẵn (lấy từ thư mục file đề của web), bỏ qua mã không có file."""
    with open(THU_MUC / "rap_co_san.csv", encoding="utf-8") as f:
        ds = [d for d in csv.DictReader(f) if (web_app.DE_CO_SAN_DIR / f"{d['ma']}.json").is_file()]
    return [_thong_tin_rap(d["ma"], d["ten"], d["loai"], _doc_de(d["ma"])) for d in ds]


def _doc_de(ma: str) -> dict[str, Any]:
    """File đề của một mã rập: có sẵn, hoặc khách vừa tải lên."""
    with _khoa:
        if ma in _rap_rieng:
            return _rap_rieng[ma]
    tep = web_app.DE_CO_SAN_DIR / f"{ma}.json"
    if not re.fullmatch(r"[\w.-]{1,60}", ma) or not tep.is_file():
        raise LoiYeuCau("Không còn giữ bộ rập này. Bạn chọn lại mẫu hoặc tải file lên lần nữa")
    return json.loads(tep.read_text(encoding="utf-8"))


def nhan_rap(d: Mapping[str, Any]) -> dict[str, Any]:
    """Nhận rập khách tải lên: file .json theo mẫu đề, hoặc .dxf (đọc cỡ từ nhãn Size trong file)."""
    ten = str(d.get("ten_file") or "Rập của bạn")[:80]
    if isinstance(d.get("de"), dict):
        de = d["de"]
        if not {"order", "pieces"} <= de.keys():
            raise LoiYeuCau("File .json này không có hình rập bên trong. Bạn chọn file rập .dxf, hoặc file .json theo mẫu của đề")
    elif isinstance(d.get("dxf_base64"), str):
        de = _de_tu_dxf(d["dxf_base64"])
    else:
        raise LoiYeuCau("Chỉ nhận file .json hoặc .dxf")
    try:
        sach = doc_de({**de, "W": de.get("W") or 1500})
    except LoiDe as e:
        raise LoiYeuCau(str(e)) from e
    thieu = [f"Cỡ {c} thiếu chi tiết {', '.join(ds)}" for c, ds in sach.thieu.items()]
    de = {"W": de.get("W") or 1500, "order": {c: 1 for c in sach.rap}, "pieces": de["pieces"]}
    ma = "rieng-" + hashlib.sha256(json.dumps(de, sort_keys=True).encode()).hexdigest()[:12]
    with _khoa:
        _rap_rieng[ma] = de
        while len(_rap_rieng) > 40:
            _rap_rieng.popitem(last=False)
    return {**_thong_tin_rap(ma, ten.rsplit(".", 1)[0], "rieng", de), "luu_y": thieu}


def _de_tu_dxf(b64: str) -> dict[str, Any]:
    """Đổi rập DXF kiểu AAMA thành dạng file đề. Nhiều mã vải thì chỉ lấy vải chính."""
    import base64
    import tempfile

    with tempfile.TemporaryDirectory() as t:
        tep = Path(t) / "rap.dxf"
        try:
            tep.write_bytes(base64.b64decode(b64, validate=True))
        except ValueError as e:
            raise LoiYeuCau("File DXF bị hỏng, bạn xuất lại từ phần mềm rập") from e
        co = web_app._quet_sizes_dxf(tep)
    if not co:
        raise LoiYeuCau("Không thấy tên cỡ (Size) trong file DXF. Bạn xuất rập theo chuẩn AAMA, hoặc nhờ người vẽ rập ghi cỡ vào file")
    rap, _ = web_app._doc_rap_tu_yeu_cau({"dxf_base64": b64}, CauHinh(don_hang={c: 1 for c in co}))
    vai = {ct.ma_vai for ds in rap.values() for ct in ds}
    chinh = "CHINH" if "CHINH" in vai else sorted(vai)[0]
    return {"W": 1500, "order": {c: 1 for c in co}, "pieces": [{"id": ct.ten, "size": c, "quantity": ct.so_luong, "vertices": [[float(x), float(y)] for x, y in ct.hinh]}
                                                                for c, ds in rap.items() for ct in ds if ct.ma_vai == chinh]}


def so(d: Mapping[str, Any], khoa: str, mac_dinh: float | None = None) -> float | None:
    """Đọc một ô số và kiểm khoảng. None nếu ô trống và không có mặc định."""
    v = d.get(khoa)
    if v is None or v == "":
        return mac_dinh
    thap, cao = KHOANG[khoa]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not thap <= v <= cao:
        raise LoiYeuCau(f"{NHAN[khoa][0]} phải từ {viet(khoa, thap)} đến {viet(khoa, cao)}")
    return float(v)


# Tên ô, đơn vị hiện cho người dùng, và số đơn vị máy trong một đơn vị hiện
NHAN = {"so_luong": ("Số lượng", " cái", 1), "kho_vai_mm": ("Khổ vải", " cm", 10), "gia_vai": ("Giá vải", " đ/m", 1), "tien_cong": ("Công may mỗi cái", " đ", 1), "phu_lieu": ("Phụ liệu mỗi cái", " đ", 1), "gia_ban": ("Giá bán bạn định", " đ", 1),
        "loi_pct": ("Tiền lời", "%", 1), "du_pct": ("Mua dư vải", "%", 1), "so_lop": ("Số lớp vải tối đa", " lớp", 1), "so_ngay": ("Cần xong trong", " ngày", 1), "dai_ban_mm": ("Bàn cắt dài", " m", 1000)}


def viet(khoa: str, x: float) -> str:
    """Giá trị của một ô viết cho người dùng đọc.

    >>> viet("gia_vai", 85000), viet("kho_vai_mm", 1525), viet("dai_ban_mm", 4500)
    ('85.000 đ/m', '152,5 cm', '4,5 m')
    """
    _, don_vi, chia = NHAN[khoa]
    return f"{x / chia:,.2f}".rstrip("0").rstrip(".").translate(str.maketrans(",.", ".,")) + don_vi


def doc_so_luong(d: Any, co: list[str]) -> dict[str, int]:
    """Số lượng từng cỡ, chỉ giữ cỡ có trong rập và lớn hơn 0."""
    if not isinstance(d, dict):
        raise LoiYeuCau("Bạn chưa nhập số lượng")
    ra = {c: int(n) for c in co if (n := so({"so_luong": d.get(c)}, "so_luong", 0))}
    if not ra:
        raise LoiYeuCau("Bạn nhập số lượng cho ít nhất một cỡ")
    return ra


def de_theo_don(d: Mapping[str, Any]) -> dict[str, Any]:
    """Ghép rập, số lượng và khổ vải của khách thành một file đề, mở được bằng công cụ xếp chính."""
    de = _doc_de(str(d.get("rap") or ""))
    sl = doc_so_luong(d.get("so_luong"), list(de["order"]))
    return {"W": so(d, "kho_vai_mm") or de["W"], "order": sl, "pieces": [p for p in de["pieces"] if p["size"] in sl]}


def tinh_vai(d: Mapping[str, Any]) -> dict[str, Any]:
    """Tính số mét vải cho một đơn. Cùng dữ liệu thì trả lại kết quả đã tính."""
    de = de_theo_don(d)
    lop, ban = so(d, "so_lop"), so(d, "dai_ban_mm")
    goi = {"de": de, "ten_file": "bao_gia_nhanh.json", "huong": "mot_chieu" if d.get("co_chieu") is True else "moi_bo", "lop_toi_da": int(lop) if lop else None, "dai_toi_da": ban,
           "ao_toi_da": None, "seed": 1, "giay_moi_so_do": 1.5, "so_lan_giac": 6, "song_song_so_do": 2, "dung_uoc_tinh_thong_minh": True}
    khoa = hashlib.sha256(json.dumps(goi, sort_keys=True).encode()).hexdigest()[:20]
    with _khoa:
        if khoa in _nho:
            _nho.move_to_end(khoa)
            return _nho[khoa]
    if not _cho.acquire(timeout=60):
        raise LoiYeuCau("Đang có nhiều người tính cùng lúc, bạn thử lại sau ít phút", 503)
    try:
        phien, erp, _, _, giay = web_app._xu_ly_chay_ke_hoach(goi)
    finally:
        _cho.release()
    if not erp["hop_le"]:
        raise LoiYeuCau("Kết quả xếp chưa đạt kiểm tra nên chưa báo giá được. Bạn thử lại giúp")
    so_do = []  # "lop" là tổng số lớp của sơ đồ, "ban" là số lần trải để đủ chừng đó lớp
    for i, (r, (l, b)) in enumerate(phien.ke_hoach.items()):
        g = web_app._dong_goi_so_do(i, r, l, b, phien.da_giac[r], phien.rap_cat, phien.cfg_chay)
        so_do.append({"dai_mm": g["dai_mm"], "kho_mm": g["kho_vai"], "lop": l, "ban": b, "bo": {c: n for c, n in g["ty_le"].items() if n}, "hinh": [[c["size"], _duong(c["vertices"])] for c in g["chi_tiet"]]})
    so_do.sort(key=lambda s: -s["dai_mm"] * s["lop"])
    kq = {"ma": khoa, "met": round(erp["tong_vai_m"], 2), "so_cai": sum(de["order"].values()), "hieu_suat_pct": erp["hieu_suat_tb_pct"], "so_ban": erp["so_ban"], "giay": round(giay, 1), "so_do": so_do}
    with _khoa:
        _nho[khoa] = kq
        while len(_nho) > 200:
            _nho.popitem(last=False)
    return kq


def tinh_tien(d: Mapping[str, Any]) -> dict[str, Any]:
    """Từ số mét vải ra tiền vải, giá vốn và giá bán mỗi cái. Lời tính trên giá vốn, giá bán làm tròn lên 1.000 đ.

    Người bán đã định sẵn giá bán (`gia_ban`) thì giữ giá đó và tính ngược ra phần trăm lời, có thể âm.

    >>> k = tinh_tien({"met": 40, "so_cai": 100, "gia_vai": 80000, "tien_cong": 25000, "phu_lieu": 5000, "loi_pct": 30, "du_pct": 5})
    >>> k["met_mua"], k["tien_vai"], k["gia_von"], k["gia_ban"], k["loi_ca_don"]
    (42.0, 3360000, 63600, 83000, 1940000)
    >>> k = tinh_tien({"met": 40, "so_cai": 100, "gia_vai": 80000, "du_pct": 5, "loi_pct": 30, "gia_ban": 30000})
    >>> k["gia_ban"], k["loi_pct"], k["loi_ca_don"]
    (30000, -10.7, -360000)
    """
    met, n = d.get("met"), d.get("so_cai")
    if isinstance(met, bool) or not isinstance(met, (int, float)) or not 0 < met < 1e6 or isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise LoiYeuCau("Chưa có số mét vải để tính tiền")
    gia = so(d, "gia_vai")
    if gia is None:
        raise LoiYeuCau("Bạn nhập giá vải, hoặc chọn một loại vải gợi ý")
    met_mua = math.ceil(round(met * (1 + (so(d, "du_pct", 0) or 0) / 100) * 10, 6)) / 10
    vai = met_mua * gia
    von = vai / n + (so(d, "tien_cong", 0) or 0) + (so(d, "phu_lieu", 0) or 0)
    ban = round(so(d, "gia_ban") or math.ceil(round(von * (1 + (so(d, "loi_pct", 0) or 0) / 100) / 1000, 6)) * 1000)
    return {"met_mua": met_mua, "tien_vai": round(vai), "vai_moi_cai": round(vai / n), "gia_von": round(von), "gia_ban": ban, "loi_pct": round((ban - von) / von * 100, 1), "von_ca_don": round(von * n), "loi_ca_don": round((ban - von) * n)}
