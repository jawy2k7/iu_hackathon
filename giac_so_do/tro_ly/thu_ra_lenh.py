"""Thử xem mô hình có đổi được lời nói đời thường thành lệnh điền biểu mẫu không. Chỉ ghi nhận lệnh, không đổi gì trên web.

    uv run python -m tro_ly.thu_ra_lenh
Đáp án của từng câu viết sẵn trước khi chạy; mỗi câu là một cuộc trò chuyện mới.
"""
from __future__ import annotations

import json
import time
from typing import Any, Callable

from . import khung

CO = ("S", "M", "L", "XL")
DANG_CO: dict[str, Any] = {"số lượng từng cỡ": {"S": 20, "M": 40, "L": 40, "XL": 20}, "khổ vải (mm)": 1500, "giá vải (đồng/mét)": None, "số lớp tối đa": None, "chiều dài bàn cắt (mm)": None, "hướng xếp": "moi_bo"}
_SO = {"type": "number"}
CONG_CU = [
    khung._cc("dat_so_luong", "Đặt số cái cần cắt của từng cỡ. Chỉ gửi các cỡ cần đổi; bỏ một cỡ thì gửi 0.", {c: {"type": "integer"} for c in CO}),
    khung._cc("chia_tong", "Dùng khi người dùng cho TỔNG số cái và cách chia cho các cỡ. Gửi tổng và số phần của từng cỡ (cỡ không làm thì 0), phần mềm tự chia. Không tự nhẩm.",
              {"tong": {"type": "integer"}, "so_phan": {"type": "object", "properties": {c: _SO for c in CO}, "required": list(CO)}}, ["tong", "so_phan"]),
    khung._cc("dat_vai", "Đặt khổ vải và giá vải. Đơn vị: mm và đồng mỗi mét. Cách nói tắt thường gặp: khổ 'mét hai' là 1200 mm; giá 'trăm hai' là 120000 đồng, 'sáu lăm' là 65000 đồng.", {"kho_vai_mm": _SO, "gia_vai_dong_moi_met": _SO}),
    khung._cc("dat_gioi_han", "Đặt giới hạn của xưởng: số lớp vải chồng tối đa, chiều dài bàn cắt tính bằng mm.", {"so_lop_toi_da": {"type": "integer"}, "dai_ban_mm": _SO}),
    khung._cc("dat_huong", "Chọn hướng xếp theo loại vải. tat_ca: vải có lông hoặc hình in một chiều. moi_bo: mỗi cái một chiều. tu_do: vải trơn, xoay chi tiết nào cũng được.",
              {"huong": {"type": "string", "enum": ["tat_ca", "moi_bo", "tu_do"]}}, ["huong"]),
    khung._cc("chay_tinh", "Bắt đầu tính số vải cần dùng với các ô đang điền.", {}),
    khung._cc("tinh_gia_ban", "Tính giá bán mỗi cái từ tiền vải đã tính, tiền công mỗi cái (đồng) và phần trăm lời.", {"tien_cong_dong_moi_cai": _SO, "phan_tram_loi": _SO}),
    khung._cc("hoi_lai", "Hỏi lại người dùng khi câu nói thiếu số hoặc hiểu được nhiều cách. Không tự đoán số.", {"cau_hoi": {"type": "string"}}, ["cau_hoi"]),
]
HE = ("Bạn giúp người bán hàng nhỏ dùng phần mềm tính vải và báo giá. Họ có sẵn rập và số lượng, nhưng không rành thuật ngữ. Đổi lời họ nói thành lệnh gọi công cụ để điền biểu mẫu. "
      "Người dùng sẽ xem lại và bấm đồng ý trước khi thay đổi có hiệu lực. Chỉ điền điều họ nói ra, tuyệt đối không bịa số. Thiếu số hoặc câu có nhiều cách hiểu thì gọi hoi_lai. "
      "Họ chỉ hỏi nghĩa thì trả lời ngắn, không gọi công cụ. Làm đủ mọi việc trong câu rồi mới trả lời một câu ngắn bằng tiếng Việt.\n\nBIỂU MẪU ĐANG CÓ:\n")
Lenh = dict[str, dict[str, Any]]


def _la(**mong: dict[str, Any]) -> Callable[[Lenh], bool]:
    """Đúng khi các lệnh đã gọi khớp hẳn: không thiếu, không thừa, đúng từng số."""
    return lambda l: {k: {a: b for a, b in v.items() if b is not None} for k, v in l.items()} == mong


def _so_luong(**dung: int) -> Callable[[Lenh], bool]:
    """Đúng khi số lượng sau lệnh bằng `dung` ở mọi cỡ, dù mô hình gửi đủ cỡ hay chỉ gửi cỡ đổi."""
    return lambda l: set(l) == {"dat_so_luong"} and {**DANG_CO["số lượng từng cỡ"], **l["dat_so_luong"]} == dung


CAU: list[tuple[str, Callable[[Lenh], bool]]] = [
    ("mình làm 50 cái size S với 30 cái size M thôi, mấy size kia bỏ", _so_luong(S=50, M=30, L=0, XL=0)),
    ("size L tăng gấp đôi giùm mình", _so_luong(S=20, M=40, L=80, XL=20)),
    ("tổng 100 cái chia đều 4 size nha", _so_luong(S=25, M=25, L=25, XL=25)),
    ("làm 120 cái, M với L mỗi size nhiều gấp đôi S, XL bằng S", _so_luong(S=20, M=40, L=40, XL=20)),
    ("vải mình mua khổ 1m6, 85 ngàn một mét", _la(dat_vai={"kho_vai_mm": 1600, "gia_vai_dong_moi_met": 85000})),
    ("vải khổ mét tư, trăm hai một mét", _la(dat_vai={"kho_vai_mm": 1400, "gia_vai_dong_moi_met": 120000})),
    ("bàn cắt nhà mình dài có 4 mét rưỡi thôi", _la(dat_gioi_han={"dai_ban_mm": 4500})),
    ("mình cắt tay nên chồng được chừng 20 lớp là cùng", _la(dat_gioi_han={"so_lop_toi_da": 20})),
    ("vải nhung có lông, vuốt xuôi một chiều", _la(dat_huong={"huong": "tat_ca"})),
    ("vải trơn hai đầu giống nhau, xoay miếng nào cũng được", _la(dat_huong={"huong": "tu_do"})),
    ("công may 25k một cái, muốn lời 30% thì bán bao nhiêu", lambda l: l.get("tinh_gia_ban") == {"tien_cong_dong_moi_cai": 25000, "phan_tram_loi": 30} and not set(l) - {"tinh_gia_ban", "chay_tinh", "hoi_lai"}),
    ("tính giùm mình hết bao nhiêu tiền vải", lambda l: bool(l) and not set(l) - {"hoi_lai", "chay_tinh"}),
    ("làm cho mình một ít size nhỏ thôi", lambda l: set(l) == {"hoi_lai"}),
    ("vải mắc quá, đổi loại rẻ hơn đi", lambda l: set(l) == {"hoi_lai"}),
    ("khổ vải là gì vậy", lambda l: not l),
    ("50 S, 80 M, 60 L, 10 XL, vải mét rưỡi giá 70k, cắt tay 15 lớp, bàn 6 mét, tính luôn giúp mình",
     _la(dat_so_luong={"S": 50, "M": 80, "L": 60, "XL": 10}, dat_vai={"kho_vai_mm": 1500, "gia_vai_dong_moi_met": 70000}, dat_gioi_han={"so_lop_toi_da": 15, "dai_ban_mm": 6000}, chay_tinh={})),
]


CAU_MOI: list[tuple[str, Callable[[Lenh], bool]]] = [  # viết sau khi sửa công cụ, để không chấm trên chính các câu đã dùng để sửa
    ("tổng 150 cái, S với XL mỗi size một phần, M với L mỗi size hai phần", _so_luong(S=25, M=50, L=50, XL=25)),
    ("300 cái theo tỷ lệ 1 2 2 1", _so_luong(S=50, M=100, L=100, XL=50)),
    ("khách đặt 90 cái, chỉ làm S M L thôi, số lượng bằng nhau", _so_luong(S=30, M=30, L=30, XL=0)),
    ("thêm 10 cái size XL nữa", _so_luong(S=20, M=40, L=40, XL=30)),
    ("bớt size M còn phân nửa", _so_luong(S=20, M=20, L=40, XL=20)),
    ("vải kaki khổ mét rưỡi, trăm rưỡi một mét", _la(dat_vai={"kho_vai_mm": 1500, "gia_vai_dong_moi_met": 150000})),
    ("giá vải chín chục ngàn một mét", _la(dat_vai={"gia_vai_dong_moi_met": 90000})),
    ("trải được hai chục lớp, bàn dài 3 mét 2", _la(dat_gioi_han={"so_lop_toi_da": 20, "dai_ban_mm": 3200})),
    ("vải in hình con hươu đứng, lộn ngược là hư", _la(dat_huong={"huong": "tat_ca"})),
    ("đợt này khách đặt nhiều hơn lần trước", lambda l: set(l) == {"hoi_lai"}),
    ("chồng nhiều lớp thì có lợi gì", lambda l: not l),
    ("S 30 M 45, hai size kia khỏi làm, vải khổ mét sáu giá sáu chục, tính liền nha",
     _la(dat_so_luong={"S": 30, "M": 45, "L": 0, "XL": 0}, dat_vai={"kho_vai_mm": 1600, "gia_vai_dong_moi_met": 60000}, chay_tinh={})),
]


def chia_tong(tong: int, so_phan: dict[str, float]) -> dict[str, int] | None:
    """Chia tổng theo số phần. None nếu chia không chẵn.

    >>> chia_tong(120, {"S": 1, "M": 2, "L": 2, "XL": 1})
    {'S': 20, 'M': 40, 'L': 40, 'XL': 20}
    """
    ca = sum(so_phan.values())
    ra = {c: tong * p / ca for c, p in so_phan.items()} if ca > 0 else {}
    return {c: round(n) for c, n in ra.items()} if ra and all(abs(n - round(n)) < 1e-9 for n in ra.values()) else None


def ra_lenh(cau: str, goi: Callable[..., dict[str, Any]] = khung.goi_mo_hinh) -> tuple[Lenh, str]:
    """Đưa một câu cho mô hình. Trả về (các lệnh gộp theo tên công cụ, câu trả lời cuối)."""
    tin: list[dict[str, Any]] = [{"role": "system", "content": HE + json.dumps(DANG_CO, ensure_ascii=False)}, {"role": "user", "content": cau}]
    lenh: Lenh = {}
    for _ in range(8):
        m = goi(tin, CONG_CU)
        if not (tc := m.get("tool_calls")):
            return lenh, (m.get("content") or "").strip()
        tin.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": tc})
        for c in tc:
            ten, a = c["function"]["name"], json.loads(c["function"].get("arguments") or "{}")
            kq: dict[str, Any] = {"trạng thái": "đã ghi nhận, chờ người dùng bấm đồng ý"}
            if ten == "chia_tong":
                ten_ghi, a = "dat_so_luong", chia_tong(int(a["tong"]), {c: float(a["so_phan"].get(c, 0)) for c in CO})
                kq = {"loi": "Chia không chẵn. Gọi hoi_lai để người dùng chọn cách làm tròn."} if a is None else {**kq, "số lượng": a}
            else:
                ten_ghi = ten
            if a is not None:
                lenh.setdefault(ten_ghi, {}).update(a)
            tin.append({"role": "tool", "tool_call_id": c.get("id", ""), "name": ten, "content": json.dumps(kq, ensure_ascii=False)})
        if "hoi_lai" in lenh:
            return lenh, lenh["hoi_lai"].get("cau_hoi", "")
    return lenh, "(quá số vòng)"


def main() -> None:
    for ten, bo in (("CU", CAU), ("MOI", CAU_MOI)):
        chay_bo(ten, bo)


def chay_bo(ten: str, bo: list[tuple[str, Callable[[Lenh], bool]]]) -> None:
    """Chạy một bộ câu, in từng câu đạt hay trượt."""
    dat = 0
    for cau, dung in bo:
        t = time.time()
        try:
            lenh, chu = ra_lenh(cau)
            ok = dung(lenh)
        except Exception as e:  # noqa: BLE001 - một câu hỏng không được làm dừng cả bài thử
            lenh, chu, ok = {}, f"lỗi {e}", False
        dat += ok
        print(f"RA LENH {ten} {'DAT' if ok else 'TRUOT'} {time.time() - t:.1f} s | {cau} | {json.dumps(lenh, ensure_ascii=False)} | {chu[:200]!r}", flush=True)
    print(f"RA LENH {ten} XONG {dat}/{len(bo)}", flush=True)


if __name__ == "__main__":
    main()
