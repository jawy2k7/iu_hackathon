"""Rập các loại đồ denim thường gặp, dựng theo số đo thật (mm), để thử solver ngoài quần dài.

Trục x là canh sợi. Đây là rập tự dựng cho gần thực tế, không phải rập của nhà máy nào.

Chạy:
    python scripts/gen_denim.py                      # ghi vào tests/denim/
    python scripts/tao_don.py tests/denim/short_nam.json don.json --sets S=2,M=4,L=2 --huong moi_bo
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.gen_stress import Point, poly, problem, quan_jean, rect  # noqa: E402
from src.verifier import check_input  # noqa: E402

Manh = dict[str, Any]


def cong(p0: Point, p1: Point, p2: Point, n: int = 8) -> list[Point]:
    """n điểm trên đường cong Bezier bậc 2 từ p0 tới p2 (bỏ p2), p1 là điểm kéo."""
    return [((1 - t) ** 2 * p0[0] + 2 * t * (1 - t) * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * t * (1 - t) * p1[1] + t * t * p2[1]) for t in (k / n for k in range(n))]


def doi(ten: str, pts: list[Point], q: int = 1) -> list[Manh]:
    """Mảnh trái và mảnh phải (ảnh gương). Là hai loại riêng vì solver không được lật."""
    return [poly(ten + "Trai", q, pts), poly(ten + "Phai", q, [(x, -y) for x, y in pts])]


def than_quan(dai: float, day: float, ong: float, mong: float, dung: float) -> list[Point]:
    """Thân quần: dài tổng, sâu đáy, rộng ống, rộng mông, độ nhô của đũng. Ống ở x = 0, cạp ở x = dai."""
    x_day = dai - day
    return [(0, 0), *cong((0, ong), (0.6 * x_day, ong + 2), (x_day, mong + dung), 6),
            *cong((x_day, mong + dung), (x_day + 0.35 * day, mong + 4), (x_day + 0.5 * day, mong), 7),
            (dai, mong - 0.06 * mong), (dai - 12, 0.5 * mong), *cong((dai - 6, 14), (x_day + 0.5 * day, -4), (x_day, 0), 5)]


def phu_quan(vong: float, s: float = 1.0) -> list[Manh]:
    """Mảnh phụ của quần: cạp (dài theo vòng bụng), đề cúp, túi sau, lót túi, ba ghết, túi đồng hồ, dây passant."""
    return [poly("Cap", 2, rect(vong / 2 + 40, 84)), *doi("DeCup", [(0, 0), (232 * s, -18), (246 * s, 34), (120 * s, 62), (8, 92)]),
            poly("TuiSau", 2, [(0, 0), (150 * s, 0), (156 * s, 128 * s), (78 * s, 160 * s), (-6, 128 * s)]),
            *doi("LotTui", [(0, 0), (170 * s, 0), *cong((170 * s, 110 * s), (60 * s, 120 * s), (30 * s, 64 * s), 7)]),
            poly("BaGet", 2, [(0, 0), (190 * s, 0), (190 * s, 42), *cong((60 * s, 44), (10 * s, 40), (4, 14), 6)]),
            poly("TuiDongHo", 1, rect(84 * s, 92 * s)), poly("DayPassant", 1, rect(520, 32))]


def quan(dai: float, day: float, ong: tuple[float, float], mong: tuple[float, float], vong: float, s: float = 1.0) -> list[Manh]:
    """Một quần: thân trước và thân sau (ong, mong là cặp trước/sau) cùng mảnh phụ."""
    return [*doi("ThanTruoc", than_quan(dai, day, ong[0], mong[0], 0.2 * mong[0])),
            *doi("ThanSau", than_quan(dai, day + 25, ong[1], mong[1], 0.36 * mong[1])), *phu_quan(vong, s)]


def vay_chu_a() -> list[Manh]:
    """Chân váy chữ A cài nút: 4 thân, cạp, nẹp, túi."""
    def than(eo: float, lai: float) -> list[Point]:
        return [(0, 0), *cong((-14, lai / 2), (-10, lai * 0.8), (12, lai), 6)[0:], *cong((12, lai), (300, eo + 40), (470, eo), 7), (462, 0)]
    return [*doi("ThanTruoc", than(190, 290)), *doi("ThanSau", than(200, 300)), poly("Cap", 2, rect(400, 80)),
            poly("Nep", 2, rect(480, 60)), poly("Tui", 2, [(0, 0), (150, 0), (150, 130), (75, 155), (0, 130)]), poly("DayPassant", 1, rect(400, 32))]


def tay_ao(dai: float, nach: float, cua: float, dinh: float) -> list[Point]:
    """Tay áo một mang: cửa tay ở x = 0, đỉnh tay ở x = dai + dinh."""
    a, b = (dai, (nach - cua) / -2), (dai, (nach + cua) / 2)
    dinh_tay = (dai + dinh, cua / 2)
    return [(0, 0), (0, cua), *cong(b, (dai + 0.9 * dinh, cua / 2 + nach * 0.28), dinh_tay, 8),
            *cong(dinh_tay, (dai + 0.9 * dinh, cua / 2 - nach * 0.28), a, 8), a]


def ao_khoac() -> list[Manh]:
    """Áo khoác jean (trucker): thân ghép nhiều mảnh, tay hai mang, cổ, măng sét, nắp túi, đai áo."""
    sau_giua = [(0, 30), (400, 0), (400, 260), (0, 230)]
    sau_ben = [(0, 0), (400, -10), *cong((400, 100), (330, 110), (290, 150), 6), (0, 130)]
    truoc_giua = [(0, 0), (380, -14), (380, 120), (0, 96)]
    truoc_ben = [(0, 0), (380, 0), *cong((380, 70), (310, 80), (270, 140), 6), (0, 118)]
    cau_vai_sau = [(0, 0), (150, 6), *cong((195, 150), (170, 235), (195, 320), 6), (150, 464), (0, 470)]
    cau_vai_truoc = [(0, 0), *cong((150, 0), (140, 90), (215, 100), 6), (170, 235), (0, 225)]
    mang_to = [(0, 0), (520, -30), *cong((520, -30), (690, 60), (560, 190), 9), (0, 140)]
    mang_nho = [(0, 0), (500, -14), *cong((500, -14), (440, 70), (530, 130), 7), (0, 100)]
    co = [(0, 0), (470, 0), (500, 90), *cong((500, 90), (235, 70), (-30, 90), 7), (-30, 90)]
    return [poly("SauGiua", 1, sau_giua), *doi("SauBen", sau_ben), *doi("TruocGiua", truoc_giua), *doi("TruocBen", truoc_ben),
            poly("CauVaiSau", 1, cau_vai_sau), *doi("CauVaiTruoc", cau_vai_truoc), *doi("TayTo", mang_to), *doi("TayNho", mang_nho),
            poly("Co", 2, co), poly("MangSet", 4, rect(270, 70)), poly("NapTui", 4, [(0, 0), (130, 0), (130, 45), (65, 70), (0, 45)]),
            poly("DaiAo", 2, rect(520, 60)), poly("NepAo", 2, rect(560, 60))]


def so_mi() -> list[Manh]:
    """Áo sơ mi denim: thân, cầu vai, tay một mang, cổ, chân cổ, măng sét, túi."""
    sau = [(0, 40), *cong((0, 40), (-50, 275), (0, 510), 8), (430, 500), *cong((430, 500), (500, 450), (640, 455), 7), (650, 95), *cong((640, 95), (500, 100), (430, 50), 7)]
    truoc = [(0, 0), *cong((0, 0), (-40, 160), (10, 285), 6), (440, 280), *cong((440, 280), (510, 235), (650, 240), 7), (690, 100), *cong((690, 100), (610, 80), (600, 0), 6)]
    return [poly("ThanSau", 1, sau), *doi("ThanTruoc", truoc), poly("CauVai", 2, [(0, 0), (90, 0), *cong((120, 170), (95, 240), (120, 310), 6), (90, 480), (0, 480)]),
            poly("Tay", 2, tay_ao(440, 460, 260, 130)), poly("LaCo", 2, [(0, 0), (430, 0), (450, 75), (215, 60), (-20, 75)]),
            poly("ChanCo", 2, [(0, 0), (450, 0), *cong((450, 38), (225, 30), (0, 38), 6)]), poly("MangSet", 4, rect(250, 70)),
            poly("Tui", 2, [(0, 0), (130, 0), (155, 65), (130, 130), (0, 130)]), poly("NepTay", 4, rect(170, 30))]


def yem() -> list[Manh]:
    """Quần yếm: quần dài thêm yếm trước, yếm sau, dây vai và túi yếm."""
    truoc = [(0, 0), (0, 330), *cong((0, 330), (150, 300), (290, 250), 7), (290, 80), *cong((290, 80), (150, 30), (0, 0), 7)]
    sau = [(0, 0), (0, 380), *cong((0, 380), (180, 270), (340, 230), 7), (340, 150), *cong((340, 150), (180, 110), (0, 0), 7)]
    return [*quan(1000, 260, (225, 265), (250, 285), 860), poly("YemTruoc", 1, truoc), poly("YemSau", 1, sau),
            poly("DayVai", 2, rect(620, 70)), poly("TuiYem", 1, [(0, 0), (170, 0), (170, 200), (20, 200), (0, 180)])]


def ghi_le() -> list[Manh]:
    """Áo ghi lê: thân, cầu vai, đai áo, nắp túi."""
    truoc = [(0, 0), (0, 230), (250, 235), *cong((250, 235), (320, 165), (500, 170), 7), (520, 70), *cong((520, 70), (420, 20), (380, 0), 6)]
    sau = [(0, 0), (0, 470), (250, 475), *cong((250, 475), (310, 420), (420, 420), 7), (420, 50), *cong((420, 50), (310, 50), (250, -5), 7)]
    return [*doi("ThanTruoc", truoc), poly("ThanSau", 1, sau), poly("CauVai", 1, [(0, 0), (110, 10), (110, 360), (0, 370)]),
            poly("DaiAo", 2, rect(480, 60)), poly("NapTui", 4, [(0, 0), (130, 0), (130, 45), (65, 70), (0, 45)]), poly("NepAo", 2, rect(400, 55))]


DO_DENIM: dict[str, tuple[str, Any]] = {
    "short_nam": ("Quần short nam ngang gối", lambda: quan(520, 270, (290, 330), (270, 300), 880)),
    "short_nu": ("Quần short nữ ngắn", lambda: quan(330, 260, (270, 330), (240, 280), 740, 0.85)),
    "ong_rong": ("Quần jean ống rộng", lambda: quan(1050, 290, (290, 330), (270, 305), 800)),
    "tre_em": ("Quần jean trẻ em", lambda: quan_jean(0.6)),
    "vay_chu_a": ("Chân váy chữ A", vay_chu_a),
    "ao_khoac": ("Áo khoác jean", ao_khoac),
    "so_mi": ("Áo sơ mi denim", so_mi),
    "yem": ("Quần yếm", yem),
    "ghi_le": ("Áo ghi lê denim", ghi_le),
}


def main() -> int:
    """Ghi mỗi loại đồ thành một đề, có kiểm tra định dạng."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "tests" / "denim"))
    ra = Path(ap.parse_args().out)
    ra.mkdir(parents=True, exist_ok=True)
    for ten, (mo_ta, f) in DO_DENIM.items():
        de = problem(f())
        loi = check_input(de)
        print(f"{ten}: {mo_ta}, {len(de['pieces'])} loại mảnh, {sum(p['quantity'] for p in de['pieces'])} mảnh/bộ", loi or "ok")
        if loi:
            return 1
        (ra / f"{ten}.json").write_text(json.dumps(de), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
