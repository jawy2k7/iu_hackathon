"""Số liệu thử nghiệm của phần mềm cho trợ lý trả lời: đọc `so_do_web.csv` (do `do_web.py` đo) và tính sẵn trung bình, chênh lệch.
`so_do_lau.csv` là các lượt chạy thẳng bộ lập kế hoạch trong 1 hoặc 10 phút, cùng lõi với web.

Luôn tách theo chế độ hướng, vì ba chế độ khó dễ khác nhau. Mức điền sẵn trên trang: `MAC_DINH`.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from statistics import fmean
from typing import Any, Mapping, Sequence

from .so_lieu import TEN_HUONG

TEP = Path(__file__).with_name("so_do_web.csv")
TEP_LAU = Path(__file__).with_name("so_do_lau.csv")
MAC_DINH, LAU = ("6", "18"), ("15", "18")  # (giây mỗi sơ đồ, số lượt tính)
CHAY_LAU = (("60", "32"), ("600", "4"), ("600", "32"))  # (giây cả đơn, số luồng máy)
IT_NHAT = 8  # chưa đo đủ chừng này đơn thì chưa nói trung bình
Dong = Mapping[str, str]


def doc(tep: Path = TEP) -> list[dict[str, str]]:
    """Các lượt đo; rỗng nếu chưa có file."""
    if not tep.exists():
        return []
    with tep.open(newline="") as f:
        return list(csv.DictReader(f))


def _dat(d: Dong) -> bool:
    return d["hop_le"] == "1" and d["dung_so_luong"] == "1"


def _hs(ds: Sequence[Dong]) -> dict[str, Any]:
    """Trung bình, thấp nhất, cao nhất của hiệu suất, kèm đơn nào."""
    x = sorted(((float(d["hieu_suat_pct"]), d["de"]) for d in ds))
    return {"số đơn": len(x), "hiệu suất trung bình (%)": round(fmean(v for v, _ in x), 1), "thấp nhất": f"{x[0][0]}% ở đơn {x[0][1]}", "cao nhất": f"{x[-1][0]}% ở đơn {x[-1][1]}",
            "số bàn trung bình": round(fmean(int(d["so_ban"]) for d in ds), 1), "thời gian tính trung bình (giây)": round(fmean(float(d["giay_chay"]) for d in ds))}


def _muc_lau(giay: str, luong: str) -> str:
    """
    >>> _muc_lau("600", "4")
    'tính 10 phút cho cả đơn, máy 4 luồng'
    """
    return f"tính {int(giay) // 60} phút cho cả đơn, máy {luong} luồng"


def chay_lau(dong: Sequence[Dong], ten: str = "") -> dict[str, Any]:
    """Hiệu suất khi cho tính lâu, theo từng mức giờ và chế độ hướng; có `ten` (chữ hoa) thì chỉ lấy đơn đó."""
    ra: dict[str, Any] = {}
    for giay, luong in CHAY_LAU:
        ds = [d for d in dong if (d["giay"], d["luong"]) == (giay, luong) and d["dat"] == "1" and ten in ("", d["de"].upper())]
        if o := {TEN_HUONG[h]: round(fmean(x), 1) for h in TEN_HUONG if (x := [float(d["hieu_suat_pct"]) for d in ds if d["huong"] == h])}:
            ra[_muc_lau(giay, luong)] = o
    return ra


def tong_hop(dong: Sequence[Dong], ten_de: str | None = None, lau_dai: Sequence[Dong] = ()) -> dict[str, Any]:
    """Bảng tóm tắt các lượt thử; `ten_de` (tên file, có hoặc không có .json) thì chỉ xem một đơn."""
    if ten_de:
        ten = ten_de.strip().removesuffix(".json").upper()
        loc = [d for d in dong if d["de"].upper() == ten]
        if not loc:
            return {"loi": "Chưa thử đơn này. Các đơn đã thử: " + ", ".join(dict.fromkeys(d["de"] for d in dong))}
        return {"đơn": loc[0]["de"], "các lượt": [
            {"chế độ hướng": TEN_HUONG[d["huong"]], "giây mỗi sơ đồ": int(d["giay_moi_so_do"]), "số lượt tính": int(d["so_lan"]), "lần chạy lại thứ": int(d["seed"]),
             **({"tổng vải (m)": round(float(d["tong_vai_m"]), 1), "hiệu suất (%)": float(d["hieu_suat_pct"]), "số bàn": int(d["so_ban"])} if _dat(d) else {"kết quả": "không ra được kế hoạch"})}
            for d in loc], **({"hiệu suất khi cho tính lâu (%)": x} if (x := chay_lau(lau_dai, ten)) else {})}
    dat = [d for d in dong if _dat(d)]
    muc = lambda d: (d["giay_moi_so_do"], d["so_lan"])  # noqa: E731
    ra: dict[str, Any] = {"cách đo": f"{len({d['de'] for d in dong})} đơn của ban tổ chức, đủ ba chế độ hướng, tổng {len(dong)} lượt chạy trên máy 32 luồng, gọi đúng hàm của nút Chạy chia đơn & giác, mỗi lượt dùng 8 luồng",
                          "số lượt ra kết quả đạt kiểm định và cắt đúng số lượng": f"{len(dat)} trên {len(dong)}"}
    if hong := len(dong) - len(dat):
        ra["lượt không ra kết quả"] = f"{hong} lượt; phần mềm báo lỗi chứ không đưa ra sơ đồ sai"
    nen = {(d["de"], d["huong"]): d for d in dat if d["seed"] == "1" and muc(d) == MAC_DINH}
    chung = [de for de in dict.fromkeys(d["de"] for d in dong) if all((de, h) in nen for h in TEN_HUONG)]  # ba chế độ phải so trên cùng các đơn
    if chung:
        ra[f"theo chế độ hướng, ở mức điền sẵn ({MAC_DINH[0]} giây mỗi sơ đồ, {MAC_DINH[1]} lượt tính)"] = {ten: _hs([nen[de, h] for de in chung]) for h, ten in TEN_HUONG.items()}
        if thieu := sorted({de for de, _ in nen} - set(chung)):
            ra["không tính vào trung bình"] = f"đơn {', '.join(thieu)}, vì chưa có đủ kết quả của cả ba chế độ"
    theo = defaultdict(dict)
    for d in dat:
        theo[d["de"], d["huong"]][muc(d), d["seed"]] = float(d["hieu_suat_pct"])
    lau = {h: [v[LAU, "1"] - v[MAC_DINH, "1"] for (_, k), v in theo.items() if k == h and (LAU, "1") in v and (MAC_DINH, "1") in v] for h in TEN_HUONG}
    lau = {h: v for h, v in lau.items() if len(v) >= IT_NHAT}
    if lau:
        ra[f"tính lâu hơn ({LAU[0]} giây mỗi sơ đồ, {LAU[1]} lượt tính) thì hiệu suất tăng trung bình (điểm phần trăm)"] = {TEN_HUONG[h]: round(fmean(v), 2) for h, v in lau.items()}
        ra["trong đó"] = {TEN_HUONG[h]: f"{sum(x > 0.005 for x in v)} trên {len(v)} đơn khít hơn, đơn tăng nhiều nhất {round(max(v), 2)} điểm" for h, v in lau.items()}
    lech = {h: [max(x) - min(x) for (_, k), v in theo.items() if k == h and len(x := [e for (m, _), e in v.items() if m == MAC_DINH]) >= 3] for h in TEN_HUONG}
    lech = {h: v for h, v in lech.items() if len(v) >= IT_NHAT}
    if lech:
        ra["chạy lại 3 lần cùng đơn, hiệu suất lần cao và lần thấp chênh trung bình (điểm phần trăm)"] = {TEN_HUONG[h]: round(fmean(v), 2) for h, v in lech.items()}
        ra["chênh nhiều nhất giữa ba lần chạy (điểm phần trăm)"] = round(max(x for v in lech.values() for x in v), 2)
    if x := chay_lau(lau_dai):
        ra["cho tính lâu hơn hẳn thì hiệu suất trung bình các đơn (%), đo bằng bộ lập kế hoạch chạy riêng, cùng lõi với trang này"] = x
        ra["số lượt tính lâu đạt bộ kiểm"] = f"{sum(d['dat'] == '1' for d in lau_dai)} trên {len(lau_dai)}"
    cao = max([*dat, *(d for d in lau_dai if d["dat"] == "1")], key=lambda d: float(d["hieu_suat_pct"]))
    ra["hiệu suất cao nhất từng đạt"] = f"{cao['hieu_suat_pct']}% ở đơn {cao['de']}, chế độ {TEN_HUONG[cao['huong']]}" + (f", {_muc_lau(cao['giay'], cao['luong'])}" if "giay" in cao else "")
    return ra
