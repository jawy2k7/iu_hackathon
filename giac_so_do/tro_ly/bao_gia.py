"""Báo giá nhanh cho khách đặt may: danh mục rập và vải, số mét vải tính bằng chính hàm của nút Chạy, và tiền vải.

Khách chỉ chọn mẫu, số cái, loại vải. Giá và khổ vải lấy từ bảng giá do xưởng giữ, không nhận từ trang của khách.
Giá trong `loai_vai.csv` là giá mẫu để thử cho tới khi xưởng sửa; tên trong `rap_co_san.csv` do đội đặt theo hình chi tiết.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import json
import math
import os
import re
import secrets
import tempfile
import threading
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

from giac.cau_hinh import CauHinh
from ortools.sat.python import cp_model

from giac.doc_de import LoiDe, doc_de
from giac.hinh_hoc import dien_tich
from web import app as web_app

THU_MUC = Path(__file__).resolve().parent
LoiYeuCau = web_app.LoiYeuCau
KHO_GIA = Path(os.environ.get("BAN_LE_GIA") or Path(tempfile.gettempdir()) / "bang_gia_ban_le.json")  # giá vải xưởng đã sửa
# Khoảng nhận của từng ô: (thấp nhất, cao nhất). Ngoài khoảng này gần như chắc chắn là gõ nhầm đơn vị.
KHOANG = {"so_luong": (0, 5000), "kho_vai_mm": (500, 3200), "gia_vai": (1000, 5_000_000), "so_ngay": (1, 365)}
ANH_TOI_DA, VAI_TOI_DA = 400_000, 40  # byte mỗi ảnh vải, số loại vải trong bảng
DU_PCT = 3  # mua dư 3% để bù đầu cây và chỗ lỗi
GIAY_DUNG = 1.5  # lúc báo giá, bộ giải không tìm ra cách rẻ hơn trong chừng này giây thì thôi
_khoa = threading.Lock()
_luong = threading.local()  # .bao_gia = True khi luồng này đang xếp để báo giá
_cho = threading.Semaphore(max(2, min(4, (os.cpu_count() or 1) // 6)))  # số lượt xếp cùng lúc, mỗi lượt dùng nhiều nhân
_nho: OrderedDict[str, dict[str, Any]] = OrderedDict()  # kết quả đã tính, theo dữ liệu đầu vào
_dang: dict[str, threading.Event] = {}  # lượt đang tính, để người hỏi cùng một đơn chờ chung thay vì tính lại
_rap_rieng: OrderedDict[str, dict[str, Any]] = OrderedDict()  # rập khách tải lên, chỉ giữ trong bộ nhớ


def _da_sua() -> dict[str, dict[str, Any]]:
    return json.loads(KHO_GIA.read_text(encoding="utf-8")) if KHO_GIA.exists() else {}


def loai_vai(tat_ca: bool = False) -> list[dict[str, Any]]:
    """Các loại vải xưởng đang bán, kèm giá xưởng đặt (chưa đặt thì giá mẫu). `tat_ca`: gồm cả loại xưởng đã tắt, cho trang xưởng."""
    with open(THU_MUC / "loai_vai.csv", encoding="utf-8") as f:
        goc = {d["ma"]: {**d, "kho_vai_mm": int(d["kho_vai_mm"]), "gia_vai": int(d["gia_vai"]), "co_chieu": d["co_chieu"] == "1", "hop_voi": d["hop_voi"].split("|"), "kieu": d["ma"], "rieng": False} for d in csv.DictReader(f)}
    sua, ra = _da_sua(), []
    for ma in [*goc, *(m for m in sua if m not in goc)]:
        x = sua.get(ma, {})
        # Vải xưởng tự thêm thì lấy hình minh họa, mẫu hợp và chiều xếp theo loại gần giống nhất
        nen = goc.get(ma) or {**goc[x["kieu"]], "ma": ma, "rieng": True, "do_day": "", "co_gian": "", "chat": ""}
        v = {**nen, "ban": True, **x, "gia_mau": "gia_vai" not in x, "anh": f"/api/ban-le/anh-vai/{ma}?v={x['anh']}" if x.get("anh") else None}
        if v["ban"] or tat_ca:
            ra.append(v)
    return ra


def _chu_vai(x: Mapping[str, Any], khoa: str, nhan: str, dai: int, can: bool) -> str:
    v = " ".join(str(x.get(khoa) or "").split())
    if can and not v:
        raise LoiYeuCau(f"Loại vải mới còn thiếu {nhan}")
    if len(v) > dai:
        raise LoiYeuCau(f"{nhan[:1].upper()}{nhan[1:]} dài quá {dai} ký tự")
    return v


def _anh_jpeg(x: Any) -> bytes:
    """Ảnh vải trang xưởng gửi lên, đã được trình duyệt thu nhỏ và đổi sang JPEG."""
    try:
        b = base64.b64decode(str(x), validate=True)
    except ValueError:
        b = b""
    if not b.startswith(b"\xff\xd8\xff") or len(b) > ANH_TOI_DA:
        raise LoiYeuCau("Không đọc được ảnh vải này, bạn chọn ảnh khác")
    return b


def doi_gia_vai(d: Mapping[str, Any]) -> dict[str, Any]:
    """Xưởng sửa bảng vải: {"vai": {mã: {ô đổi: giá trị}}}. Sai một ô thì không đổi gì.

    Ô nhận: gia_vai, kho_vai_mm, ban (có bán không), anh (JPEG base64, None là bỏ ảnh). Mã "moi..." là thêm loại mới, cần thêm ten và kieu
    (mã loại có sẵn gần giống nhất), mo_ta tùy ý. Giá trị None thay cho cả nhóm ô là xóa loại xưởng tự thêm.
    """
    if not isinstance(d.get("vai"), dict) or not d["vai"]:
        raise LoiYeuCau("Bảng giá không đúng dạng")
    with _khoa:
        cu, sua, anh = {v["ma"]: v for v in loai_vai(tat_ca=True)}, _da_sua(), {}
        for ma, x in d["vai"].items():
            if x is None and cu.get(ma, {}).get("rieng"):
                del sua[ma]
                _tep_anh(ma).unlink(missing_ok=True)
                continue
            them = ma.startswith("moi") and ma not in cu
            if not isinstance(x, dict) or not (them or ma in cu):
                raise LoiYeuCau("Bảng giá không đúng dạng")
            o: dict[str, Any] = {}
            if them:
                ma = "x" + secrets.token_hex(4)
                if x.get("kieu") not in cu or cu[x["kieu"]]["rieng"]:
                    raise LoiYeuCau("Bạn chọn loại vải gần giống nhất")
                o = {"ten": _chu_vai(x, "ten", "tên vải", 40, True), "mo_ta": _chu_vai(x, "mo_ta", "mô tả", 80, False), "kieu": x["kieu"]}
            for k in ("gia_vai", "kho_vai_mm"):
                if k in x or them:
                    if (n := so(x, k)) is None:
                        raise LoiYeuCau(f"{o.get('ten') or cu[ma]['ten']} còn thiếu giá hoặc khổ vải")
                    o[k] = round(n)
            if "ban" in x:
                if not isinstance(x["ban"], bool):
                    raise LoiYeuCau("Bảng giá không đúng dạng")
                o["ban"] = x["ban"]
            if "anh" in x:
                anh[ma] = _anh_jpeg(x["anh"]) if x["anh"] else None
                o["anh"] = hashlib.sha256(anh[ma]).hexdigest()[:8] if anh[ma] else None
            sua[ma] = {**sua.get(ma, {}), **o}
        if len(sua) > VAI_TOI_DA:
            raise LoiYeuCau(f"Bảng vải nhận nhiều nhất {VAI_TOI_DA} loại")
        if not any(sua.get(m, {}).get("ban", True) for m in {**{m: 0 for m, v in cu.items() if not v["rieng"]}, **sua}):
            raise LoiYeuCau("Cần bật ít nhất một loại vải để khách chọn được")
        for ma, b in anh.items():
            if b:
                _tep_anh(ma).parent.mkdir(exist_ok=True)
                _tep_anh(ma).write_bytes(b)
        tam = KHO_GIA.with_suffix(".tam")
        tam.write_text(json.dumps(sua, ensure_ascii=False), encoding="utf-8")
        tam.replace(KHO_GIA)
    return {"vai": loai_vai(tat_ca=True)}


def _tep_anh(ma: str) -> Path:
    return KHO_GIA.with_suffix(".anh") / f"{ma}.jpg"


def anh_vai(ma: str) -> bytes | None:
    """Ảnh thật xưởng chụp của một loại vải; None nếu chưa có."""
    return _tep_anh(ma).read_bytes() if any(v["ma"] == ma and v["anh"] for v in loai_vai(tat_ca=True)) else None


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


def _thong_tin_rap(ma: str, ten: str, loai: str, de: Mapping[str, Any], che_pct: float = 82) -> dict[str, Any]:
    """`che_pct`: rập thường che bao nhiêu phần trăm mặt vải, để trang tạm tính số mét ngay mà không phải xếp."""
    mot_cai = {c: round(sum(p.get("quantity", 1) * abs(dien_tich(p["vertices"])) for p in de["pieces"] if p["size"] == c)) for c in de["order"]}
    dem = {c: sum(p.get("quantity", 1) for p in de["pieces"] if p["size"] == c) for c in de["order"]}
    return {"ma": ma, "ten": ten, "loai": loai, "co": list(de["order"]), "so_chi_tiet": max(dem.values()), "hinh": hinh_rap(de), "mot_cai_mm2": mot_cai, "che_pct": che_pct}


def rap_co_san() -> list[dict[str, Any]]:
    """Các bộ rập có sẵn (lấy từ thư mục file đề của web), bỏ qua mã không có file. Đọc một lần rồi nhớ."""
    return _rap_co_san(str(web_app.DE_CO_SAN_DIR))


@lru_cache(maxsize=4)
def _rap_co_san(_thu_muc: str) -> list[dict[str, Any]]:
    with open(THU_MUC / "rap_co_san.csv", encoding="utf-8") as f:
        ds = [d for d in csv.DictReader(f) if (web_app.DE_CO_SAN_DIR / f"{d['ma']}.json").is_file()]
    return [_thong_tin_rap(d["ma"], d["ten"], d["loai"], _doc_de(d["ma"]), float(d["che_pct"])) for d in ds]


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
    de = {"W": de.get("W") or 1500, "order": {c: 1 for c in sach.rap}, "pieces": [
        {"id": ct.ten, "size": c, "quantity": ct.so_luong, "vertices": [[float(x), float(y)] for x, y in ct.hinh]} for c, ds in sach.rap.items() for ct in ds]}
    tt = _thong_tin_rap("", ten.rsplit(".", 1)[0], "rieng", de)  # dựng hình trước, rập hỏng thì không cất
    ma = "rieng-" + hashlib.sha256(json.dumps(de, sort_keys=True).encode()).hexdigest()[:12]
    with _khoa:
        _rap_rieng[ma] = de
        while len(_rap_rieng) > 40:
            _rap_rieng.popitem(last=False)
    return {**tt, "ma": ma, "luu_y": thieu}


def _de_tu_dxf(b64: str) -> dict[str, Any]:
    """Đổi rập DXF kiểu AAMA thành dạng file đề. Nhiều mã vải thì chỉ lấy vải chính."""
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
NHAN = {"so_luong": ("Số lượng", " cái", 1), "kho_vai_mm": ("Khổ vải", " cm", 10), "gia_vai": ("Giá vải", " đ/m", 1), "so_ngay": ("Cần xong trong", " ngày", 1)}


def viet(khoa: str, x: float) -> str:
    """Giá trị của một ô viết cho người dùng đọc.

    >>> viet("gia_vai", 85000), viet("kho_vai_mm", 1525)
    ('85.000 đ/m', '152,5 cm')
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


def chon_vai(d: Mapping[str, Any]) -> dict[str, Any]:
    """Loại vải khách chọn. Giá, khổ và chiều lấy từ bảng giá; khách chỉ báo thêm được là hình in theo một chiều."""
    v = next((v for v in loai_vai() if v["ma"] == d.get("vai")), None)
    if v is None:
        raise LoiYeuCau("Bạn chọn một loại vải trong danh sách")
    return {**v, "co_chieu": v["co_chieu"] or d.get("co_chieu") is True}


def de_theo_don(d: Mapping[str, Any]) -> dict[str, Any]:
    """Ghép rập, số lượng và khổ vải của khách thành một file đề, mở được bằng công cụ xếp chính."""
    de = _doc_de(str(d.get("rap") or ""))
    sl = doc_so_luong(d.get("so_luong"), list(de["order"]))
    return {"W": chon_vai(d)["kho_vai_mm"], "order": sl, "pieces": [p for p in de["pieces"] if p["size"] in sl]}


def tinh_vai(d: Mapping[str, Any]) -> dict[str, Any]:
    """Xếp thật một đơn của khách rồi tính tiền vải theo bảng giá."""
    v = chon_vai(d)
    kq = xep(de_theo_don(d), v["co_chieu"])
    return {**kq, **tien_vai(kq["met"], kq["so_cai"], v["gia_vai"])}


def tien_vai(met: float, so_cai: int, gia_vai: float) -> dict[str, Any]:
    """Tiền vải của cả đơn và của mỗi cái, đã gồm phần mua dư. Số mét làm tròn lên 0,1 m.

    >>> tien_vai(40, 100, 80000)
    {'met_mua': 41.2, 'tien_vai': 3296000, 'vai_moi_cai': 32960}
    """
    mua = math.ceil(round(met * (100 + DU_PCT) / 10, 6)) / 10
    return {"met_mua": mua, "tien_vai": round(mua * gia_vai), "vai_moi_cai": round(mua * gia_vai / so_cai)}


class _DungSom(cp_model.CpSolverSolutionCallback):
    """Cho bộ giải dừng khi `GIAY_DUNG` giây liền không có lời giải tốt hơn."""

    def __init__(self) -> None:
        super().__init__()
        self.hen: threading.Timer | None = None

    def on_solution_callback(self) -> None:
        self.huy()
        self.hen = threading.Timer(GIAY_DUNG, self.stop_search)
        self.hen.daemon = True
        self.hen.start()

    def huy(self) -> None:
        if self.hen:
            self.hen.cancel()


def giam_tai(luong: int) -> None:
    """Gọi một lần lúc mở máy chủ, để nhiều người dùng cùng lúc không tranh hết máy. Không sửa file nào của web:
    - bộ giải mặc định mở một luồng cho mỗi nhân của cả máy, nay tối đa `luong`; chỗ nào web tự đặt thì theo web;
    - riêng lúc báo giá thì dừng sớm và không ghép thêm phương án, vì trang của khách chỉ cần một con số. Trang Chạy của xưởng giữ nguyên."""
    tao, giai, them = cp_model.CpSolver.__init__, cp_model.CpSolver.solve, getattr(web_app, "chon_phuong_an", None)

    def tao_moi(s: Any, *a: Any, **k: Any) -> None:
        tao(s, *a, **k)
        s.parameters.num_workers = luong

    def giai_moi(s: Any, m: Any, goi_lai: Any = None) -> Any:
        if goi_lai is not None or not dang_bao_gia():
            return giai(s, m, goi_lai)
        d = _DungSom()
        try:
            return giai(s, m, d)
        finally:
            d.huy()

    cp_model.CpSolver.__init__, cp_model.CpSolver.solve = tao_moi, giai_moi
    if them:
        web_app.chon_phuong_an = lambda *a, **k: [] if dang_bao_gia() else them(*a, **k)


def dang_bao_gia() -> bool:
    """Luồng này đang tính báo giá nhanh, không phải lượt Chạy của trang /ke-hoach."""
    return getattr(_luong, "bao_gia", False)


def xep(de: Mapping[str, Any], co_chieu: bool) -> dict[str, Any]:
    """Xếp một file đề để biết số mét vải. Cùng dữ liệu thì trả lại kết quả đã tính, hoặc chờ chung lượt đang tính."""
    goi = {"de": de, "ten_file": "bao_gia_nhanh.json", "huong": "mot_chieu" if co_chieu else "moi_bo", "lop_toi_da": None, "dai_toi_da": None,
           "ao_toi_da": None, "seed": 1, "giay_moi_so_do": 1.5, "so_lan_giac": 6, "song_song_so_do": 2, "dung_uoc_tinh_thong_minh": True}
    khoa = hashlib.sha256(json.dumps(goi, sort_keys=True).encode()).hexdigest()[:20]
    dong = LoiYeuCau("Đang có nhiều người tính cùng lúc, bạn thử lại sau ít phút", 503)
    with _khoa:
        if khoa in _nho:
            _nho.move_to_end(khoa)
            return _nho[khoa]
        cho = _dang.get(khoa)
        if cho is None:
            _dang[khoa] = threading.Event()
    if cho is not None:
        cho.wait(90)
        with _khoa:
            if khoa in _nho:
                return _nho[khoa]
        raise dong
    try:
        if not _cho.acquire(timeout=60):
            raise dong
        _luong.bao_gia = True
        try:
            phien, erp, _, _, giay = web_app._xu_ly_chay_ke_hoach(goi)
        finally:
            _luong.bao_gia = False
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
    finally:
        with _khoa:
            _dang.pop(khoa).set()
