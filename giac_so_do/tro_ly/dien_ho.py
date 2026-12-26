"""Trợ lý điền hộ: đổi lời nói đời thường thành đề nghị điền biểu mẫu báo giá.

Mô hình chỉ hiểu lời nói và gọi công cụ. Mọi con số do phần mềm chia, kiểm khoảng và so cũ/mới; trang chỉ đổi khi người dùng bấm Đồng ý.
"""
from __future__ import annotations

import copy
import json
from typing import Any, Callable, Mapping

from . import bao_gia, khung

SO_VONG = 8
CO_MAC_DINH = ["S", "M", "L", "XL"]
O_SO = ("kho_vai_mm", "gia_vai", "tien_cong", "phu_lieu", "gia_ban", "loi_pct", "du_pct", "so_lop", "dai_ban_mm")
HE = """Bạn là trợ lý trên trang báo giá nhanh cho người bán hàng nhỏ. Họ có rập hoặc chọn rập có sẵn, không rành thuật ngữ. Bạn đổi lời họ nói thành lệnh gọi công cụ để điền biểu mẫu.
- Người dùng xem lại và bấm Đồng ý thì thay đổi mới có hiệu lực. Đừng nói là đã làm xong.
- Chỉ điền điều họ nói ra, tuyệt đối không bịa số. Thiếu số hoặc câu có nhiều cách hiểu thì gọi hoi_lai với một câu hỏi ngắn.
- Họ chưa biết chọn vải hay chưa có giá: chọn trong DANH SÁCH VẢI loại hợp nhất với mẫu và điều họ cần, gọi chon_vai. Giá trong danh sách là giá mẫu, chưa phải báo giá của nhà cung cấp.
- Muốn biết hết bao nhiêu tiền, bao nhiêu vải thì gọi xem_bao_gia sau khi điền xong các ô họ nhắc tới.
- Chỉ hỏi nghĩa hoặc hỏi về kết quả đang có thì trả lời ngắn, dễ hiểu bằng tiếng Việt, không gọi công cụ, chỉ dùng số có trong dữ liệu dưới đây. Chồng nhiều lớp chỉ giúp cắt nhanh hơn, không làm bớt vải.
- Đã gọi đủ công cụ cho mọi điều họ nói thì chỉ trả lời một chữ "xong", phần mềm tự hiện các ô thay đổi.
- Ngoài việc báo giá, vải và rập thì nói bạn không giúp được phần đó."""
Goi = Callable[..., dict[str, Any]]


def cong_cu(co: list[str], rap: list[str], vai: list[str]) -> list[dict[str, Any]]:
    """Danh sách công cụ, theo cỡ của mẫu đang chọn."""
    so, nguyen = {"type": "number"}, {"type": "integer"}
    return [
        khung._cc("chon_rap", "Chọn mẫu trong DANH SÁCH MẪU theo mã.", {"ma": {"type": "string", "enum": rap}}, ["ma"]),
        khung._cc("dat_so_luong", "Đặt số cái của từng cỡ. Chỉ gửi các cỡ cần đổi; bỏ một cỡ thì gửi 0.", {c: nguyen for c in co}),
        khung._cc("chia_tong", "Dùng khi người dùng cho TỔNG số cái và cách chia cho các cỡ. Gửi tổng và số phần của từng cỡ (cỡ không làm thì 0), phần mềm tự chia. Không tự nhẩm.",
                  {"tong": nguyen, "so_phan": {"type": "object", "properties": {c: so for c in co}, "required": co}}, ["tong", "so_phan"]),
        khung._cc("chon_vai", "Chọn loại vải trong DANH SÁCH VẢI theo mã; khổ, giá mẫu và chiều vải được điền theo.", {"ma": {"type": "string", "enum": vai}}, ["ma"]),
        khung._cc("dat_vai", "Đặt khổ vải và giá vải người dùng tự nói. Đơn vị: mm và đồng mỗi mét. Cách nói tắt thường gặp: khổ 'mét hai' là 1200 mm; giá 'trăm hai' là 120000 đồng, 'sáu lăm' là 65000 đồng. "
                  "co_chieu: true nếu vải có lông, tuyết hoặc hình in chỉ được xếp một chiều; false nếu vải trơn.", {"kho_vai_mm": so, "gia_vai": so, "co_chieu": {"type": "boolean"}}),
        khung._cc("dat_tien", "Đặt tiền công may mỗi cái, tiền phụ liệu mỗi cái (đồng), phần trăm lời trên giá vốn, phần trăm vải mua dư. gia_ban: chỉ khi người dùng đã định sẵn giá bán mỗi cái (đồng), phần mềm tính ngược ra lời.",
                  {"tien_cong": so, "phu_lieu": so, "loi_pct": so, "du_pct": so, "gia_ban": so}),
        khung._cc("dat_xuong", "Đặt điều kiện cắt: số lớp vải chồng tối đa, chiều dài bàn cắt tính bằng mm.", {"so_lop": nguyen, "dai_ban_mm": so}),
        khung._cc("xem_bao_gia", "Tính số mét vải và báo giá với các ô đang điền.", {}),
        khung._cc("hoi_lai", "Hỏi lại khi thiếu số hoặc câu có nhiều cách hiểu. Không tự đoán số.", {"cau_hoi": {"type": "string"}}, ["cau_hoi"]),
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
    return ra


def _lam(ten: str, a: dict[str, Any], o: dict[str, Any], rap: Mapping[str, dict[str, Any]], vai: Mapping[str, dict[str, Any]]) -> dict[str, Any]:
    """Thực hiện một lệnh trên bản nháp `o`. Trả về kết quả cho mô hình đọc."""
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
        if la := set(a) - set(o["so_luong"]):
            raise bao_gia.LoiYeuCau(f"Mẫu này không có cỡ {', '.join(sorted(la))}")
        o["so_luong"] |= {c: int(bao_gia.so({"so_luong": n}, "so_luong", 0) or 0) for c, n in a.items() if n is not None}
        return {"số lượng": o["so_luong"], "tổng": sum(o["so_luong"].values())}
    if ten == "chon_vai":
        v = vai[a["ma"]]
        o |= {"vai": v["ma"], **{k: v[k] for k in ("kho_vai_mm", "gia_vai", "co_chieu")}}
        return {"vải": v["ten"], "khổ (mm)": v["kho_vai_mm"], "giá mẫu (đ/m)": v["gia_vai"]}
    if ten in ("dat_vai", "dat_tien", "dat_xuong"):
        moi = {k: bao_gia.so(a, k) for k in a if k in O_SO and a[k] is not None}
        if not moi and "co_chieu" not in a:
            raise bao_gia.LoiYeuCau("Chưa có số nào để điền")
        if "loi_pct" in moi and "gia_ban" not in moi:
            o["gia_ban"] = None  # đổi sang tính theo phần trăm lời
        o |= moi
        if isinstance(a.get("co_chieu"), bool):
            o["co_chieu"] = a["co_chieu"]
        return {"đã điền": moi}
    if ten not in ("xem_bao_gia", "hoi_lai"):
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
    them("vai", "Loại vải", cu["vai"], moi["vai"], lambda m: vai[m]["ten"] if m in vai else "Vải của bạn")
    for k in O_SO:
        them(k, bao_gia.NHAN[k][0], cu[k], moi[k], lambda x, k=k: bao_gia.viet(k, x))
    them("co_chieu", "Chiều vải", cu["co_chieu"], moi["co_chieu"], lambda b: "xếp một chiều" if b else "xoay được hai đầu")
    return ra


def de_nghi(cau: str, dang_co: Any, luot: Any = None, ket_qua: Any = None, goi: Goi = khung.goi_mo_hinh) -> dict[str, Any]:
    """Một câu nói -> {"thay_doi": [...], "xem_gia": bool, "hoi": str|None, "tra_loi": str}. Không đổi gì trên trang."""
    o = sach_o(dang_co)
    rap = {r["ma"]: r for r in bao_gia.rap_co_san()}
    vai = {v["ma"]: v for v in bao_gia.loai_vai()}
    o["so_luong"] = o["so_luong"] or {c: 0 for c in CO_MAC_DINH}
    cu = copy.deepcopy(o)
    nen = {"DANH SÁCH MẪU": [{"ma": r["ma"], "tên": r["ten"], "cỡ": r["co"]} for r in rap.values()],
           "DANH SÁCH VẢI": [{"ma": v["ma"], "tên": v["ten"], "khổ (mm)": v["kho_vai_mm"], "giá mẫu (đ/m)": v["gia_vai"], "mô tả": v["mo_ta"], "hợp với": v["hop_voi"]} for v in vai.values()],
           "BIỂU MẪU ĐANG CÓ": o, "KẾT QUẢ BÁO GIÁ ĐANG HIỆN": ket_qua if isinstance(ket_qua, dict) and len(json.dumps(ket_qua)) < 1500 else "chưa có"}  # phần hay đổi để cuối, máy chủ mô hình khỏi đọc lại phần đầu
    tin: list[dict[str, Any]] = [{"role": "system", "content": HE + "\n\n" + json.dumps(nen, ensure_ascii=False)}]
    for h, d in [x for x in (luot if isinstance(luot, list) else [])[-3:] if isinstance(x, list) and len(x) == 2 and all(isinstance(y, str) for y in x)]:
        tin += [{"role": "user", "content": h[:500]}, {"role": "assistant", "content": d[:600]}]
    tin.append({"role": "user", "content": cau})
    xem, hoi, chu = False, None, ""
    for _ in range(SO_VONG):
        m = goi(tin, cong_cu(list(o["so_luong"]), list(rap), list(vai)))
        if not (tc := m.get("tool_calls")):
            chu = (m.get("content") or "").strip()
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
                kq: dict[str, Any] = {"trạng thái": "đã ghi vào đề nghị, chờ người dùng bấm Đồng ý", **_lam(ten, a, o, rap, vai)}
            except bao_gia.LoiYeuCau as e:
                kq = {"loi": f"{e.thong_bao}. Gọi hoi_lai nếu cần người dùng nói rõ."}
            except (ValueError, KeyError, TypeError, AttributeError):
                kq = {"loi": "Lệnh gọi sai cách. Kiểm lại tên công cụ và tham số."}
            tin.append({"role": "tool", "tool_call_id": c.get("id", ""), "name": ten, "content": json.dumps(kq, ensure_ascii=False)})
        if hoi:
            break
    doi = _so_sanh(cu, o, rap, vai)
    co_can_cu = khung.so_trong(nen) | khung.so_trong(cau) | {100.0}
    if hoi and khung.so_la(hoi, co_can_cu):  # câu hỏi lại cũng không được chứa số tự nghĩ ra
        hoi = "Bạn cho mình con số cụ thể hơn được không?"
    if doi or xem or hoi:  # đã có thẻ đề nghị do phần mềm viết, không cần lời của mô hình
        chu = ""
    elif chu.lower().strip(" .!") in ("", "xong") or khung.so_la(chu, co_can_cu):
        chu = "Mình chưa hiểu chắc câu này. Bạn nói rõ hơn giúp, ví dụ: “Làm 50 cái size M, vải kaki”."
    return {"thay_doi": doi, "xem_gia": xem, "hoi": hoi, "tra_loi": chu}
