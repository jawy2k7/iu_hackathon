"""Danh sách nút, ô nhập và khung của trang web, đọc thẳng từ `web/static/index.html`.

Đội ghi chú cho từng phần bằng thuộc tính `data-chu-thich`; trợ lý dùng chính các ghi chú đó. Thêm tính năng mới có ghi chú là trợ lý biết,
không phải soạn lại phần kiến thức.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from web.app import STATIC_DIR

_RONG = {"input", "br", "img", "meta", "link", "hr", "col", "path", "line", "circle", "rect", "polyline", "polygon"}  # không có thẻ đóng riêng
_DE, _DXF = "chỉ khi chọn thẻ Đề chung kết (JSON)", "chỉ khi chọn thẻ Rập DXF của xưởng"
# Từ chung chung, khớp vào thì không nói lên điều gì
_BO_QUA = set("la gi the nao cach lam sao cho cua va hay voi trong tren mot cac nhung co khong duoc de nut chuc nang tinh phan mem dung su o ở tôi toi muon hoi ve thi ma".split())


def _khong_dau(x: str) -> str:
    """>>> _khong_dau("Điểm nối vải")
    'diem noi vai'
    """
    return unicodedata.normalize("NFD", x.lower().replace("đ", "d")).encode("ascii", "ignore").decode()


class _Doc(HTMLParser):
    """Gom (tên, ghi chú, mục, phạm vi) của mọi phần tử có ghi chú."""

    def __init__(self) -> None:
        super().__init__()
        self.ngan: list[dict[str, Any]] = []  # các thẻ đang mở
        self.ra: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _RONG:
            return
        a, tren = dict(attrs), self.ngan[-1] if self.ngan else {"pv": "", "khung": {}}
        lop = (a.get("class") or "").split()
        pv = _DE if a.get("data-nguon") == "de" or "chi-de" in lop else _DXF if a.get("data-nguon") == "dxf" or "an-khi-de" in lop else tren["pv"]
        # "khung" là khối có tiêu đề riêng; mọi thứ bên trong thuộc mục mang tiêu đề đó
        khung = {"tren": tren["khung"]} if tag in ("section", "details") or "modal" in lop else tren["khung"]
        dong = None
        if gc := a.get("data-chu-thich"):
            dong = {"ten": a.get("aria-label") or "", "ghi_chu": gc.replace("\n", " "), "khung": khung, "pham_vi": pv, "chon": []}
            self.ra.append(dong)
        self.ngan.append({"tag": tag, "pv": pv, "chu": [], "khung": khung, "dong": dong})

    def handle_endtag(self, tag: str) -> None:
        if tag in _RONG or not any(m["tag"] == tag for m in self.ngan):
            return
        while True:
            m = self.ngan.pop()
            chu = [c for c in m["chu"] if re.search(r"\w", c)]
            if m["tag"] in ("h2", "h3", "summary") and chu:
                m["khung"].setdefault("ten", re.sub(r"^\d+ ", "", " ".join(chu)))
            if (d := m["dong"]) and not d["ten"]:
                d["ten"] = m["khung"].get("ten", "") if m["tag"] == "section" else chu[0] if m["tag"] == "div" and chu else " ".join(chu)
            if m["tag"] == tag:
                return

    def handle_data(self, data: str) -> None:
        t, trong = re.sub(r"\s+", " ", data).strip(), self.ngan[-1]["tag"] if self.ngan else ""
        if not t or trong in ("script", "style"):
            return
        if trong == "option":  # lựa chọn của một danh sách, không phải tên của nó
            if d := next((m["dong"] for m in reversed(self.ngan) if m["dong"]), None):
                d["chon"].append(t)
            return
        for m in self.ngan:
            m["chu"].append(t)


def _doc(tep: Path) -> list[dict[str, Any]]:
    p = _Doc()
    p.feed(tep.read_text(encoding="utf-8"))
    ra = []
    for d in p.ra:
        k = d["khung"]
        while k and "ten" not in k:
            k = k["tren"]
        ten = re.sub(r"^\d+ |\s*[:(—]*$", "", d["ten"])[:80] or re.split(r"[.,;(]", d["ghi_chu"])[0].strip()[:80]  # nút chỉ có ký hiệu thì gọi theo ghi chú
        if ten:
            ra.append({"ten": ten, "ghi_chu": d["ghi_chu"], "muc": k.get("ten") or "đầu trang hoặc cuối cột trái", "pham_vi": d["pham_vi"], "chon": d["chon"]})
    return ra


@lru_cache(maxsize=1)
def danh_sach() -> list[dict[str, Any]]:
    """Mọi phần có ghi chú trên trang; rỗng nếu bản web chưa có ghi chú."""
    return _doc(STATIC_DIR / "index.html")


def tim(tu_khoa: str, toi_da: int = 8) -> dict[str, Any]:
    """Các nút, ô, khung khớp với `tu_khoa` (bỏ dấu, không phân biệt hoa thường); luôn kèm tên mọi mục để chọn mục gần nghĩa."""
    tu = [t for t in re.findall(r"[a-z0-9]+", _khong_dau(tu_khoa)) if t not in _BO_QUA]
    diem = []
    for i, d in enumerate(danh_sach()):
        ten, gc = (set(re.findall(r"[a-z0-9]+", _khong_dau(d[k]))) for k in ("ten", "ghi_chu"))
        s = sum(3 * (t in ten) + (t in gc) for t in tu) + 4 * (bool(tu) and " ".join(tu) in _khong_dau(d["ten"]))
        if s >= 3:
            diem.append((-s, i, d))
    khop = [{"tên trên trang": d["ten"], "công dụng": d["ghi_chu"], "nằm ở": d["muc"], **({"các lựa chọn": d["chon"][:12]} if d["chon"] else {}), **({"chỉ hiện": d["pham_vi"]} if d["pham_vi"] else {})} for _, _, d in sorted(diem, key=lambda x: x[:2])[:toi_da]]
    ra: dict[str, Any] = {"khớp": khop} if khop else {"khớp": "không có mục nào khớp chữ; hãy xem tên các mục dưới đây có mục nào gần nghĩa không"}
    theo: dict[str, list[str]] = {}
    for d in danh_sach():
        theo.setdefault(d["muc"], []).append(d["ten"])
    return {**ra, "mọi mục trên trang": {k: list(dict.fromkeys(v)) for k, v in theo.items()}}
