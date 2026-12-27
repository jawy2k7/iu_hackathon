"""Trợ lý điền hộ: đổi lời nói đời thường thành đề nghị điền biểu mẫu báo giá.

Mô hình chỉ hiểu lời nói và gọi công cụ. Mọi con số do phần mềm chia, kiểm khoảng và so cũ/mới; trang chỉ đổi khi người dùng bấm Đồng ý.
"""
from __future__ import annotations

import ast
import copy
import json
import math
import operator
import re
from typing import Any, Callable, Mapping

from . import bao_gia, khung

SO_VONG = 8
KIEU = ["chi_lay", "dat_bang", "them", "bot"]  # cách hiểu số lượng trong lệnh dat_so_luong
CO_MAC_DINH = ["S", "M", "L", "XL"]
O_SO = ("so_ngay",)
GHI_CHU_DAI = 300
TIN_DAI = 1500  # ký tự, cho tin nhắn của khách mà xưởng dán vào
HE = """Bạn là trợ lý trên trang đặt may dành cho khách: chủ shop nhỏ, người đặt may cho nhà mình hay cho nhóm. Họ chọn mẫu, số cái, loại vải; không rành thuật ngữ. Bạn đổi lời họ nói thành lệnh gọi công cụ để điền biểu mẫu. Xưng "mình", gọi người dùng là "bạn", trả lời gọn trong 1 đến 3 câu.
- Người dùng xem lại và bấm Đồng ý thì thay đổi mới có hiệu lực. Đừng nói là đã làm xong.
- Chỉ điền điều họ nói ra, tuyệt đối không bịa số. Thiếu số hoặc câu có nhiều cách hiểu thì gọi hoi_lai với một câu hỏi ngắn.
- Họ gọi tên một loại vải hay một mẫu: gọi chon_vai, chon_rap. Họ chưa biết chọn, hỏi loại nào hợp, muốn rẻ hơn hoặc ấm, mát hơn: gọi dua_lua_chon với 2 đến 4 loại hợp nhất trong danh sách để họ tự bấm chọn. Cần rẻ thì đưa các loại giá thấp nhất, trừ khi họ vừa nói cần ấm hay dày.
- Một câu thường có nhiều điều. Có điều phải đưa lựa chọn hay hỏi lại thì vẫn gọi công cụ ghi đủ các điều đã rõ khác: số lượng, hạn giao, lời dặn.
- Mỗi yêu cầu chỉ có một mẫu. Họ muốn may hai mẫu trở lên trong một câu: gọi chon_rap và dat_so_luong cho mẫu nhắc tới đầu tiên, rồi gọi de_don_sau với mỗi mẫu còn lại; không cộng số của hai mẫu vào một đơn. Đổi từ mẫu này sang mẫu khác thì chỉ là một mẫu, gọi chon_rap.
- GIÁ DO XƯỞNG ĐẶT. Khách không sửa được giá vải, tiền công, phụ liệu hay tiền lời, trang này không có các ô đó. Họ đưa ra một mức giá, muốn trả giá, có sẵn vải, hay dặn in, thêu, gắn nhãn, đóng gói: gọi dan_xuong để ghi thành lời dặn cho xưởng, giữ nguyên số họ nói, đừng ghi thêm điều họ không nói. Họ nói tên loại vải đang có sẵn thì gọi thêm chon_vai cho loại đó.
- Trang mới tính được tiền vải. Hỏi tiền công, giá trọn gói, tổng hết bao nhiêu: nói tiền vải đang có, rồi nói phần công và phụ liệu do xưởng báo sau khi họ gửi yêu cầu. Không đoán tiền công.
- Giá vải là giá xưởng niêm yết; loại nào ghi "giá mẫu" thì mới là giá để ước lượng. Bị hỏi giá ở đâu ra thì nói đúng như vậy.
- Muốn biết hết bao nhiêu vải, bao nhiêu tiền thì gọi xem_bao_gia sau khi điền xong các ô họ nhắc tới.
- Hỏi kiểu "nếu" (làm gấp đôi, thêm bớt số cái, đổi vải thì tiền hay số mét còn bao nhiêu): gọi công cụ điền các ô theo giả định đó rồi gọi xem_bao_gia luôn, đừng bảo họ tự điền.
- Chỉ hỏi nghĩa hoặc hỏi về kết quả đang có thì trả lời ngắn, dễ hiểu bằng tiếng Việt, không gọi công cụ, chỉ dùng số có trong dữ liệu dưới đây.
- Đã gọi đủ công cụ cho mọi điều họ nói thì chỉ trả lời một chữ "xong", phần mềm tự hiện các ô thay đổi.
- Câu hỏi cần cộng trừ nhân chia (đủ vải không, mấy đợt, một năm, trung bình mỗi cái): gọi tinh rồi dùng đúng kết quả đó để trả lời, đừng tự nhẩm.
- Hỏi về tiền vải, số mét, số cái: lấy từ KẾT QUẢ ĐANG HIỆN mà trả lời; chưa có thì chỉ ô còn thiếu.
- Hai chuyện sau phần mềm không có số liệu: người bao nhiêu ký mặc cỡ nào (hỏi người làm rập), vải co bao nhiêu khi giặt (hỏi xưởng). Gặp thì nói thật là chưa biết, chỉ người để hỏi, không đoán số.
- Hỏi file hay ảnh nào dùng được (Corel, Illustrator, PDF, Excel, ảnh chụp), tải rập, gửi xưởng, các nút: đây là việc của bạn, trả lời theo CÁCH DÙNG TRANG.
- Chỉ từ chối câu không dính gì tới may mặc và trang này, như làm thơ, thời tiết, bóng đá: nói mình chỉ giúp phần đặt may.

CÁCH DÙNG TRANG (nhắc đúng tên ô, nút khi chỉ dẫn):
- Bước 1 chọn mẫu có sẵn, hoặc bấm "Tải rập của bạn". Chỉ nhận file .dxf hoặc .json xuất từ phần mềm rập. Ảnh chụp, PDF, file Corel hay Illustrator chưa dùng được, cần nhờ người làm rập xuất ra .dxf. Trang chưa có ảnh chụp vải hay áo mẫu.
- Bước 2 số cái từng cỡ, cần xong trong mấy ngày. Bước 3 loại vải. Bước 4 "Dặn thêm xưởng".
- Bắt buộc chỉ có ba thứ: mẫu, số cái từng cỡ, loại vải. Hạn giao và lời dặn không bắt buộc.
- Đủ ba thứ là trang hiện ngay tiền vải tạm tính, lấy diện tích các miếng rập chia cho phần vải thường dùng được. Nút "Xếp thử lên vải" thì xếp thật các miếng rập lên khổ vải để ra số mét chính xác hơn. Làm nhiều thì thường xếp khít hơn chút ít.
- Muốn biết giá trọn gói: điền mục "Hỏi giá xưởng may" rồi bấm "Gửi cho các xưởng"; người dùng tự bấm, trợ lý không gửi thay được. Xưởng trả giá ở mục "Yêu cầu đã gửi" cuối trang, khách chọn xưởng nào thì xưởng đó mới thấy tên và số điện thoại. Đây là bản thử, chưa có xưởng thật."""
HE_NHAP = """

LƯỢT NÀY LÀ XƯỞNG NHẬP ĐƠN GIÙM KHÁCH: người gõ là nhân viên xưởng, chữ họ gửi thường là tin nhắn của khách chép nguyên hoặc ghi vội khi nghe điện thoại.
- Bỏ qua lời chào, hỏi thăm, tên, địa chỉ. Lấy đủ: mẫu, số cái từng cỡ, vải, cần trong mấy ngày, lời dặn. Khách nói số cái của từng cỡ thì đó là cả đơn, dùng kieu 'chi_lay'.
- Khách hỏi giá, hỏi bao lâu xong: không phải lời dặn, bỏ qua, xưởng tự báo sau.
- Điều gì khách không nói thì để nguyên, đừng đoán. Đừng bảo họ gửi cho các xưởng; điền xong thì họ bấm "Lưu đơn" rồi báo giá ở trang Xưởng may."""
Goi = Callable[..., dict[str, Any]]


def cong_cu(co: list[str], rap: list[str], vai: list[str]) -> list[dict[str, Any]]:
    """Danh sách công cụ, theo cỡ của mẫu đang chọn."""
    so, nguyen = {"type": "number"}, {"type": "integer"}
    return [
        khung._cc("chon_rap", "Chọn mẫu trong DANH SÁCH MẪU theo mã.", {"ma": {"type": "string", "enum": rap}}, ["ma"]),
        khung._cc("dat_so_luong", "Sửa số cái của từng cỡ, chỉ gửi các cỡ họ nhắc tới. kieu: "
                  "'chi_lay' khi họ chỉ lấy đúng các cỡ vừa nói (chỉ, thôi, toàn, đơn mới, 'may 40 áo size M'), các cỡ khác thành 0; "
                  "'dat_bang' khi đổi riêng vài cỡ thành số mới, các cỡ khác giữ nguyên, bỏ một cỡ thì gửi 0; "
                  "'them' khi cộng thêm và 'bot' khi bớt đi: gửi đúng số thêm hay bớt, phần mềm tự cộng trừ vào số đang có. Một câu vừa thêm cỡ này vừa bỏ cỡ kia thì gọi hai lần, mỗi lần một kieu.",
                  {**{c: nguyen for c in co}, "kieu": {"type": "string", "enum": KIEU}}, ["kieu"]),
        khung._cc("chia_tong", "Dùng khi người dùng cho TỔNG số cái và cách chia cho các cỡ. Gửi tổng và số phần của từng cỡ (cỡ không làm thì 0), phần mềm tự chia. Không tự nhẩm.",
                  {"tong": nguyen, "so_phan": {"type": "object", "properties": {c: so for c in co}, "required": co}}, ["tong", "so_phan"]),
        khung._cc("chon_vai", "Chọn loại vải trong DANH SÁCH VẢI theo mã; giá, khổ và chiều vải theo bảng giá của xưởng.", {"ma": {"type": "string", "enum": vai}}, ["ma"]),
        khung._cc("dua_lua_chon", "Đưa vài mẫu hoặc vài loại vải để người dùng bấm chọn, hợp nhất đứng trước.", {"loai": {"type": "string", "enum": ["mau", "vai"]}, "ma": {"type": "array", "items": {"type": "string"}}}, ["loai", "ma"]),
        khung._cc("dat_chieu_vai", "co_chieu: true khi vải in hình hoặc có lông chỉ xếp được một chiều; false khi vải trơn, xoay đầu nào cũng được.", {"co_chieu": {"type": "boolean"}}, ["co_chieu"]),
        khung._cc("tinh", "Máy tính. Gửi phép tính chỉ gồm số và + - * / ( ), ví dụ '3*50-118.4'.", {"phep_tinh": {"type": "string"}}, ["phep_tinh"]),
        khung._cc("dan_xuong", "Ghi một lời dặn hoặc đề nghị của khách để xưởng đọc: mức giá mong muốn, có sẵn vải, in, thêu, nhãn, đóng gói. Viết ngắn, đủ ý, giữ nguyên số khách nói.", {"noi_dung": {"type": "string"}}, ["noi_dung"]),
        khung._cc("dat_han_giao", "Đặt số ngày cần có hàng, tính từ hôm nay. 'hai tuần' là 14, 'một tháng' là 30.", {"so_ngay": nguyen}, ["so_ngay"]),
        khung._cc("xem_bao_gia", "Xếp thử lên vải để tính số mét và tiền vải với các ô đang điền.", {}),
        khung._cc("hoi_lai", "Hỏi lại khi thiếu số hoặc câu có nhiều cách hiểu. Không tự đoán số.", {"cau_hoi": {"type": "string"}}, ["cau_hoi"]),
        khung._cc("de_don_sau", "Để mẫu khác lại làm yêu cầu sau. Mỗi mẫu còn lại là một câu ngắn đủ tên mẫu, số cái, cỡ, ví dụ 'Đổi sang túi có dây, chỉ lấy 40 cái size M'.", {"cau": {"type": "array", "items": {"type": "string"}}}, ["cau"]),
    ]


def chia_tong(tong: int, so_phan: Mapping[str, float]) -> dict[str, int]:
    """Chia tổng theo số phần. Không chẵn thì làm tròn xuống rồi cộng phần còn lại cho cỡ bị cắt nhiều nhất, để tổng luôn đúng.

    >>> chia_tong(120, {"S": 1, "M": 2, "L": 2, "XL": 1})
    {'S': 20, 'M': 40, 'L': 40, 'XL': 20}
    >>> chia_tong(100, {"S": 1, "M": 1, "L": 1})
    {'S': 34, 'M': 33, 'L': 33}
    """
    ca = sum(so_phan.values())
    dung = {c: tong * p / ca for c, p in so_phan.items()}
    ra = {c: int(n + 1e-9) for c, n in dung.items()}
    for c in sorted(dung, key=lambda c: ra[c] - dung[c])[:tong - sum(ra.values())]:
        ra[c] += 1
    return ra


def sach_o(d: Any) -> dict[str, Any]:
    """Đọc lại các ô trang gửi lên, chỉ giữ ô biết tên và đúng kiểu."""
    d = d if isinstance(d, dict) else {}
    ra: dict[str, Any] = {"rap": d.get("rap") if isinstance(d.get("rap"), str) else None, "vai": d.get("vai") if isinstance(d.get("vai"), str) else None, "co_chieu": d.get("co_chieu") is True}
    sl = d.get("so_luong") if isinstance(d.get("so_luong"), dict) else {}
    ra["so_luong"] = {str(c)[:12]: int(n) for c, n in list(sl.items())[:12] if isinstance(n, (int, float)) and not isinstance(n, bool) and 0 <= n <= bao_gia.KHOANG["so_luong"][1]}
    for k in O_SO:
        try:
            ra[k] = bao_gia.so(d, k)
        except bao_gia.LoiYeuCau:
            ra[k] = None
    ra["ghi_chu"] = d["ghi_chu"].strip()[:GHI_CHU_DAI] if isinstance(d.get("ghi_chu"), str) else ""
    return ra


def tinh(phep: str) -> float:
    """Tính một biểu thức chỉ có số và bốn phép cộng trừ nhân chia.

    >>> tinh("3*50 - 118.4"), tinh("9472000*12")
    (31.6, 113664000)
    """
    phep_toan = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}

    def di(n: ast.AST) -> float:
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in phep_toan:
            return phep_toan[type(n.op)](di(n.left), di(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -di(n.operand)
        raise ValueError("phép tính không dùng được")
    try:
        x = di(ast.parse(phep.strip()[:200], mode="eval").body)
    except (SyntaxError, ZeroDivisionError, OverflowError, RecursionError) as e:
        raise ValueError("phép tính không dùng được") from e
    if not math.isfinite(x) or abs(x) > 1e13:
        raise ValueError("kết quả quá lớn")
    return round(x, 4)


def bo_so_la(chu: str, nguon: set[float]) -> str:
    """Bỏ các câu có số không truy được về dữ liệu, giữ phần còn lại. Không còn gì dùng được thì trả chuỗi rỗng.

    >>> bo_so_la("Khổ vải là bề ngang của cây vải. Thường là 90 hoặc 115 cm. Khổ của bạn là 150 cm.", {150.0})
    'Khổ vải là bề ngang của cây vải. Khổ của bạn là 150 cm.'
    """
    la = khung.so_la(chu, nguon)
    if not la:
        return chu
    dong = [" ".join(c for c in re.split(r"(?<=[.!?:])\s+", d) if not any(re.search(rf"(?<![\d.,]){re.escape(x)}(?![\d]|[.,]\d)", c) for x in la)) for d in chu.split("\n")]
    con = re.sub(r"\n{3,}", "\n\n", "\n".join(dong)).strip()
    return con if len(con) >= 20 and not con.endswith(":") and not khung.so_la(con, nguon) else ""


def _lam(ten: str, a: dict[str, Any], o: dict[str, Any], rap: Mapping[str, dict[str, Any]], vai: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    """Thực hiện một lệnh trên bản nháp `o`. Trả về kết quả cho mô hình đọc."""
    if ten == "tinh":
        return {"kết quả": tinh(str(a["phep_tinh"]))}
    if ten == "chon_rap":
        r = rap[a["ma"]]
        o["rap"], o["so_luong"] = r["ma"], {c: o["so_luong"].get(c, 0) for c in r["co"]}
        return {"mẫu": r["ten"], "các cỡ": r["co"]}
    if ten in ("dat_so_luong", "chia_tong"):
        if ten == "chia_tong":
            phan = {c: float(p) for c, p in a["so_phan"].items() if c in o["so_luong"]}
            if min(phan.values(), default=0) < 0 or sum(phan.values()) <= 0 or not 0 < a["tong"] <= 20_000:
                raise bao_gia.LoiYeuCau("Tổng hoặc số phần không dùng được")
            a = chia_tong(int(a["tong"]), {c: phan.get(c, 0.0) for c in o["so_luong"]})
        kieu = a.pop("kieu", "dat_bang")
        if kieu not in KIEU:
            raise ValueError(kieu)
        if la := set(a) - set(o["so_luong"]):
            raise bao_gia.LoiYeuCau(f"Mẫu này không có cỡ {', '.join(sorted(la))}")
        a = {c: int(bao_gia.so({"so_luong": n}, "so_luong", 0) or 0) for c, n in a.items() if n is not None}
        if kieu in ("them", "bot"):
            a = {c: int(bao_gia.so({"so_luong": max(0, o["so_luong"][c] + (n if kieu == "them" else -n))}, "so_luong", 0) or 0) for c, n in a.items()}
        if kieu == "chi_lay" and any(a.values()):
            o["so_luong"] = dict.fromkeys(o["so_luong"], 0)
        o["so_luong"] |= a
        return {"số lượng": o["so_luong"], "tổng": sum(o["so_luong"].values())}
    if ten == "chon_vai":
        v = vai[a["ma"]]
        o |= {"vai": v["ma"], "co_chieu": v["co_chieu"]}
        return {"vải": v["ten"], "khổ (cm)": v["kho_vai_mm"] / 10, "giá (đ/m)": v["gia_vai"]}
    if ten == "dat_han_giao":
        if (n := bao_gia.so(a, "so_ngay")) is None:
            raise bao_gia.LoiYeuCau("Chưa có số ngày để điền")
        o["so_ngay"] = n
        return {"cần xong trong (ngày)": n}
    if ten == "dat_chieu_vai":
        if not isinstance(a["co_chieu"], bool):
            raise ValueError("co_chieu")
        o["co_chieu"] = a["co_chieu"]
        return {"xếp một chiều": a["co_chieu"]}
    if ten == "dan_xuong":
        moi = " ".join(str(a["noi_dung"]).split()).rstrip(".")
        if not moi:
            raise bao_gia.LoiYeuCau("Lời dặn đang trống")
        if moi.lower() not in o["ghi_chu"].lower():
            o["ghi_chu"] = ". ".join(x for x in (o["ghi_chu"].rstrip(". "), moi) if x)[:GHI_CHU_DAI]
        return {"lời dặn xưởng": o["ghi_chu"]}
    if ten not in ("xem_bao_gia", "hoi_lai", "dua_lua_chon", "de_don_sau"):  # các lệnh này xử lý ở `de_nghi`
        raise ValueError(ten)
    return {}


def _so_sanh(cu: dict[str, Any], moi: dict[str, Any], rap: Mapping[str, dict[str, Any]], vai: Mapping[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Các ô thay đổi, kèm chữ để hiện cũ và mới cho người dùng xem."""
    ra = []

    def them(khoa: str, nhan: str, a: Any, b: Any, chu: Callable[[Any], str]) -> None:
        if a != b:
            ra.append({"khoa": khoa, "nhan": nhan, "cu": "chưa có" if a in (None, "") else chu(a), "moi": "bỏ trống" if b is None else chu(b), "gia_tri": b})

    them("rap", "Mẫu", cu["rap"], moi["rap"], lambda m: rap[m]["ten"] if m in rap else "Rập của bạn")
    for c in {**moi["so_luong"], **cu["so_luong"]}:  # cỡ mẫu mới không có thì hiện là về 0
        them(f"so_luong.{c}", f"Cỡ {c}", cu["so_luong"].get(c, 0), moi["so_luong"].get(c, 0), lambda n: bao_gia.viet("so_luong", n))
    them("vai", "Loại vải", cu["vai"], moi["vai"], lambda m: vai[m]["ten"] if m in vai else "chưa rõ")
    for k in O_SO:
        them(k, bao_gia.NHAN[k][0], cu[k], moi[k], lambda x, k=k: bao_gia.viet(k, x))
    them("ghi_chu", "Dặn thêm xưởng", cu["ghi_chu"], moi["ghi_chu"], str)
    them("co_chieu", "Chiều vải", cu["co_chieu"], moi["co_chieu"], lambda b: "xếp một chiều" if b else "xoay được hai đầu")
    return ra


def _doc_cho_may(o: dict[str, Any], rap: Mapping[str, dict[str, Any]], vai: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    """Biểu mẫu viết bằng tên ô và đơn vị trên trang, để mô hình trả lời đúng thứ người dùng đang nhìn thấy."""
    ten = lambda kho, m, rieng: kho[m]["ten"] if m in kho else rieng if m else "chưa chọn"  # noqa: E731
    return {"mẫu": ten(rap, o["rap"], "rập khách tải lên"), "số cái từng cỡ": o["so_luong"], "loại vải": ten(vai, o["vai"], "chưa rõ"),
            "vải chỉ xếp một chiều": "có" if o["co_chieu"] else "không", **{bao_gia.NHAN[k][0].lower(): "để trống" if o[k] is None else bao_gia.viet(k, o[k]) for k in O_SO}, "lời dặn xưởng": o["ghi_chu"] or "để trống"}


def _lua_chon(loai: str, x: Mapping[str, Any]) -> dict[str, Any]:
    if loai == "mau":
        return {"khoa": "rap", "gia_tri": x["ma"], "ten": x["ten"], "mo_ta": f"cỡ {' '.join(x['co'])}"}
    return {"khoa": "vai", "gia_tri": x["ma"], "ten": x["ten"], "mo_ta": f"{x['mo_ta']}. {'Giá mẫu' if x['gia_mau'] else 'Giá'} {bao_gia.viet('gia_vai', x['gia_vai'])}"}


def noi_da_lam(chu: str) -> bool:
    """Câu trả lời có khoe là đã sửa biểu mẫu không.

    >>> noi_da_lam("Mình đã tăng gấp đôi cỡ L lên 160 cái."), noi_da_lam("Mình chưa đổi được giá vải."), noi_da_lam("Bạn đã chọn vải kaki.")
    (True, False, False)
    >>> noi_da_lam("Đề nghị: Cỡ L: 80 cái")  # nhại lại lượt trước, chưa gọi công cụ
    True
    """
    return chu.strip().lower().startswith("đề nghị:") or bool(re.search(r"(?:\bmình|^|[.!?]\s*)\s*(?:đã|vừa)\s+(?:tăng|giảm|đổi|chuyển|điền|chọn|thêm|bớt|đặt|ghi|cập nhật|bỏ|sửa|chia|nhân|gửi)\b", chu.strip().lower()))


def de_nghi(cau: str, dang_co: Any, luot: Any = None, ket_qua: Any = None, goi: Goi = khung.goi_mo_hinh, nhap_giup: bool = False) -> dict[str, Any]:
    """Một câu nói -> {"thay_doi": [...], "xem_gia": bool, "hoi": str|None, "lua_chon": [...], "don_sau": [câu cho mẫu khác], "tra_loi": str}. Không đổi gì trên trang."""
    o = sach_o(dang_co)
    rap = {r["ma"]: r for r in bao_gia.rap_co_san()}
    vai = {v["ma"]: v for v in bao_gia.loai_vai()}
    o["so_luong"] = o["so_luong"] or {c: 0 for c in CO_MAC_DINH}
    cu = copy.deepcopy(o)
    nen = {"DANH SÁCH MẪU": [{"ma": r["ma"], "tên": r["ten"], "cỡ": r["co"]} for r in rap.values()],
           "DANH SÁCH VẢI": [{"ma": v["ma"], "tên": v["ten"], "khổ (cm)": v["kho_vai_mm"] / 10, "giá mẫu (đ/m)" if v["gia_mau"] else "giá (đ/m)": v["gia_vai"], "mô tả": v["mo_ta"], **({"chất liệu": f"{v['do_day']}, {v['co_gian'].lower()}. {v['chat']}"} if v["chat"] else {}), "hợp với": v["hop_voi"]} for v in vai.values()],
           "BIỂU MẪU ĐANG CÓ": _doc_cho_may(o, rap, vai), "KẾT QUẢ ĐANG HIỆN": ket_qua if isinstance(ket_qua, dict) and len(json.dumps(ket_qua)) < 1500 else "chưa có"}  # phần hay đổi để cuối, máy chủ mô hình khỏi đọc lại phần đầu
    tin: list[dict[str, Any]] = [{"role": "system", "content": HE + (HE_NHAP if nhap_giup else "") + "\n\n" + json.dumps(nen, ensure_ascii=False)}]
    for h, d in [x for x in (luot if isinstance(luot, list) else [])[-3:] if isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x)]:
        tin += [{"role": "user", "content": h[:500]}, {"role": "assistant", "content": d[:600]}]
    tin.append({"role": "user", "content": cau})
    xem, hoi, chu, lua, sau, viet_lai, nhac = False, None, "", [], [], 1, True
    co_can_cu = khung.so_trong(nen) | khung.so_trong(HE) | khung.so_trong(cau) | {100.0}
    for _ in range(SO_VONG):
        m = goi(tin, cong_cu(list(o["so_luong"]), list(rap), list(vai)))
        if not (tc := m.get("tool_calls")):
            chu = (m.get("content") or "").strip()
            la = khung.so_la(chu, co_can_cu)
            if la and viet_lai and not (cu != o or xem or lua):  # câu trả lời có số không căn cứ: cho viết lại một lần
                viet_lai -= 1
                tin += [{"role": "assistant", "content": chu}, {"role": "user", "content": f"(Phần mềm kiểm: các số {', '.join(la[:5])} không có trong dữ liệu và chưa tính bằng công cụ tinh. "
                         "Cần tính thì gọi tinh; không có căn cứ thì trả lời lại mà không nêu số đó.)"}]
                continue
            if nhac and not (cu != o or xem or lua or sau) and noi_da_lam(chu):  # nói đã sửa mà chưa gọi công cụ nào: nhắc làm thật
                nhac = False
                tin += [{"role": "assistant", "content": chu}, {"role": "user", "content": "(Phần mềm kiểm: chưa có ô nào đổi vì bạn chưa gọi công cụ. "
                         "Gọi công cụ cho đúng điều người dùng muốn; chưa rõ thì gọi hoi_lai. Đừng nói là đã làm.)"}]
                continue
            break
        tin.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": tc})
        for c in tc:
            ten = c["function"]["name"]
            try:
                a = json.loads(c["function"].get("arguments") or "{}")
                if ten == "hoi_lai":
                    hoi = str(a["cau_hoi"]).strip()[:300]
                elif ten == "xem_bao_gia":
                    xem = True
                elif ten == "de_don_sau":
                    sau = [c for c in (str(x).strip()[:200] for x in a["cau"]) if c and not khung.so_la(c, khung.so_trong(cau))][:3]
                elif ten == "dua_lua_chon":
                    kho = {"mau": rap, "vai": vai}[a["loai"]]
                    lua = [_lua_chon(a["loai"], kho[m]) for m in dict.fromkeys(a["ma"]) if m in kho][:4]
                    if not lua:
                        raise bao_gia.LoiYeuCau("Không có mã nào trong danh sách")
                kq: dict[str, Any] = {"trạng thái": "đã ghi vào đề nghị, chờ người dùng bấm Đồng ý", **_lam(ten, a, o, rap, vai)}
                if ten == "tinh":
                    kq = {"kết quả": kq["kết quả"]}
                    co_can_cu |= khung.so_trong(kq)
            except bao_gia.LoiYeuCau as e:
                kq = {"loi": f"{e.thong_bao}. Gọi hoi_lai nếu cần người dùng nói rõ."}
            except (ValueError, KeyError, TypeError, AttributeError):
                kq = {"loi": "Lệnh gọi sai cách. Kiểm lại tên công cụ và tham số."}
            tin.append({"role": "tool", "tool_call_id": c.get("id", ""), "name": ten, "content": json.dumps(kq, ensure_ascii=False)})
        if hoi:
            if nhac and cu == o and not (xem or lua or sau) and re.search(r"\d", cau):  # câu có số mà chỉ hỏi lại: nhắc ghi luôn phần đã rõ
                nhac = False
                tin.append({"role": "user", "content": "(Phần mềm kiểm: câu hỏi lại đã được ghi. Trong câu trên còn điều nào đã rõ, như số cái của một cỡ hay hạn giao, "
                            "thì gọi công cụ ghi luôn; không có thì trả lời xong.)"})
                continue
            break
    doi = _so_sanh(cu, o, rap, vai)
    if hoi and khung.so_la(hoi, co_can_cu):  # câu hỏi lại cũng không được chứa số tự nghĩ ra
        hoi = "Bạn cho mình con số cụ thể hơn được không?"
    if doi or xem or hoi or lua or sau:  # đã có thẻ đề nghị do phần mềm viết, không cần lời của mô hình
        chu = ""
    elif noi_da_lam(chu):
        chu = "Mình chưa đổi ô nào cả. Bạn nói rõ muốn đổi gì giúp mình, ví dụ: “Cỡ L thành 160 cái”."
    elif (chu := bo_so_la(chu, co_can_cu)).lower().strip(" .!") in ("", "xong"):
        chu = "Mình chưa hiểu chắc câu này. Bạn nói rõ hơn giúp, ví dụ: “Làm 50 cái size M, vải kaki”."
    return {"thay_doi": doi, "xem_gia": xem, "hoi": hoi, "lua_chon": lua, "don_sau": sau, "tra_loi": khung.viet_so(chu, co_can_cu)}
