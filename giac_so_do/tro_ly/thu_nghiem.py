"""Số liệu thử nghiệm của phần mềm, cho trợ lý trả lời và cho trang `/ket-qua`: đọc `so_do_thu.csv` rồi tính sẵn trung bình, chênh lệch.

Mỗi dòng là một lượt chạy bộ lập kế hoạch cả đơn, cùng lõi với web. Luôn tách theo chế độ hướng, vì ba chế độ khó dễ khác nhau.
"""
from __future__ import annotations

import csv
from html import escape
from pathlib import Path
from statistics import fmean
from typing import Any, Mapping, Sequence

from .so_lieu import TEN_HUONG

TEP = Path(__file__).with_name("so_do_thu.csv")
MUC = (("60", "32"), ("600", "4"), ("600", "32"))  # (giây cả đơn, số luồng máy); mức cuối là mức chính
MAY_DO = "máy 32 luồng: AMD Ryzen 9 9950X và các máy cùng hạng (dòng 7950X, 7945HX, Threadripper 9970X)"
Dong = Mapping[str, str]


def doc(tep: Path = TEP) -> list[dict[str, str]]:
    """Các lượt đo; rỗng nếu chưa có file."""
    if not tep.exists():
        return []
    with tep.open(newline="") as f:
        return list(csv.DictReader(f))


def _ten_muc(muc: tuple[str, str]) -> str:
    """
    >>> _ten_muc(("600", "4"))
    'tính 10 phút cho cả đơn, máy 4 luồng'
    """
    return f"tính {int(muc[0]) // 60} phút cho cả đơn, máy {muc[1]} luồng"


def _theo_huong(dong: Sequence[Dong], muc: tuple[str, str]) -> dict[str, list[tuple[float, str]]]:
    """Hiệu suất và tên đơn của các lượt đạt kiểm ở một mức, theo từng chế độ hướng, thấp trước cao sau."""
    ra = {h: sorted((float(d["hieu_suat_pct"]), d["de"]) for d in dong if (d["giay"], d["luong"]) == muc and d["huong"] == h and d["dat"] == "1") for h in TEN_HUONG}
    return {h: v for h, v in ra.items() if v}


def tong_hop(dong: Sequence[Dong], ten_de: str | None = None) -> dict[str, Any]:
    """Bảng tóm tắt các lượt thử; `ten_de` (tên file, có hoặc không có .json) thì chỉ xem một đơn."""
    if ten_de:
        ten = ten_de.strip().removesuffix(".json").upper()
        loc = [d for d in dong if d["de"].upper() == ten]
        if not loc:
            return {"loi": "Chưa thử đơn này. Các đơn đã thử: " + ", ".join(dict.fromkeys(d["de"] for d in dong))}
        return {"đơn": loc[0]["de"], "các lượt": [{"mức tính": _ten_muc((d["giay"], d["luong"])), "chế độ hướng": TEN_HUONG[d["huong"]], **(
            {"hiệu suất (%)": float(d["hieu_suat_pct"]), "tổng vải (m)": round(float(d["tong_vai_m"]), 1), "số sơ đồ": int(d["so_so_do"])} if d["dat"] == "1" else {"kết quả": "không đạt kiểm định"})} for d in loc]}
    ra: dict[str, Any] = {
        "cách đo": f"{len({d['de'] for d in dong})} đơn của ban tổ chức, đủ ba chế độ hướng, tổng {len(dong)} lượt; mỗi lượt chạy bộ lập kế hoạch cho cả đơn, cùng lõi với trang này. Bấm Chạy trên trang ở mức điền sẵn chỉ tính khoảng 1 phút rưỡi",
        "máy đo": f"Các mức ghi máy 32 luồng chạy trên {MAY_DO}. Mức máy 4 luồng chạy trên máy chủ GitHub Actions",
        "số lượt đạt kiểm định và cắt đúng số lượng": f"{sum(d['dat'] == '1' for d in dong)} trên {len(dong)}",
        "chưa đo": "độ lệch khi chạy lại cùng một đơn: mỗi đơn ở mỗi mức mới chạy một lần"}
    for muc in MUC:
        if theo := _theo_huong(dong, muc):
            ra[_ten_muc(muc)] = {TEN_HUONG[h]: {"số đơn": len(v), "hiệu suất trung bình (%)": round(fmean(x for x, _ in v), 1), "thấp nhất": f"{v[0][0]}% ở đơn {v[0][1]}", "cao nhất": f"{v[-1][0]}% ở đơn {v[-1][1]}"} for h, v in theo.items()}
    ngan, dai = _theo_huong(dong, MUC[0]), _theo_huong(dong, MUC[-1])
    tang = {TEN_HUONG[h]: round(fmean({de: x for x, de in dai[h]}[de] - x for x, de in ngan[h]), 2) for h in ngan if h in dai and {de for _, de in ngan[h]} == {de for _, de in dai[h]}}
    if tang:
        ra["tính 10 phút thay vì 1 phút, cùng máy 32 luồng, hiệu suất tăng trung bình (điểm phần trăm)"] = tang
    return ra


def bang(dong: Sequence[Dong]) -> list[dict[str, Any]]:
    """Mỗi chế độ hướng một bảng cho trang `/ket-qua`: đơn, hiệu suất ở mức 1 phút và 10 phút trên máy 32 luồng, dòng trung bình."""
    ra = []
    for h, ten in TEN_HUONG.items():
        ngan, dai = ({de: x for x, de in _theo_huong(dong, muc).get(h, [])} for muc in (MUC[0], MUC[-1]))
        ds = [(de, ngan[de], dai[de]) for de in sorted(ngan.keys() & dai.keys(), key=str.upper)]
        if ds:
            ra.append({"huong": ten, "dong": ds, "tb": (fmean(d[1] for d in ds), fmean(d[2] for d in ds))})
    return ra


def trang(mau: str) -> str:
    """Điền các bảng vào trang `/ket-qua`."""
    def hang(ten: str, *so: float) -> str:
        return f"<tr><th>{escape(ten)}</th>" + "".join(f"<td>{x:.2f}</td>".replace(".", ",") for x in so) + "</tr>"
    return mau.replace("<!-- MAY -->", MAY_DO).replace("<!-- BANG -->", "".join(
        f'<section><h2>{escape(b["huong"])}</h2><table><thead><tr><th>Đơn</th><th>Tính 1 phút</th><th>Tính 10 phút</th></tr></thead>'
        f'<tbody>{"".join(hang(*d) for d in b["dong"])}</tbody><tfoot>{hang("Trung bình", *b["tb"])}</tfoot></table></section>' for b in bang(doc())))
