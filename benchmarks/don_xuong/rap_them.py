"""Họ rập thêm cho dệt kim và denim (legging, jogger thun, ba lỗ, bra thể thao, áo khoác / short / váy denim).

Cùng kiểu `Manh` và hàm dựng của `benchmarks.train_v1.mau_rap` (chỉ đọc, không sửa file đó): hình nằm trong hộp [0,1]^2,
y là chiều dọc người mặc; `w`, `h` là rộng/cao thật (mm) ở cỡ giữa. Mảnh trái/phải là hai mảnh soi gương riêng.
Số đo là tự đặt theo cỡ người lớn thông thường, không phải rập của nhà máy nào.
"""
from __future__ import annotations

import sys
from typing import Any


def _hinh(mr: Any) -> dict[str, Any]:
    """Các hình mới; `mr` là module mau_rap (lấy hàm vẽ đường cong `duong`)."""
    d = mr.duong

    def legging_ong(r, **_):
        """Ống legging một đường may (chỉ may giàng): đũng trước bên trái, đũng sau nhô dài hơn bên phải."""
        y = r.uniform(0.71, 0.74)
        return d((0.32, 0.0), ("c", (0.31, 0.12), (0.24, 0.22), (0.25, 0.33)), ("c", (0.24, 0.48), (0.10, 0.62), (0.0, y)),
                 ("c", (0.11, y + 0.01), (0.15, y + 0.11), (0.15, 0.965)), ("c", (0.35, 0.96), (0.6, 0.975), (0.80, 1.0)),
                 ("c", (0.81, 0.87), (0.87, y + 0.02), (1.0, y + 0.01)), ("c", (0.86, 0.62), (0.73, 0.47), (0.73, 0.32)),
                 ("c", (0.74, 0.22), (0.67, 0.12), (0.66, 0.0)), n=8)

    def dung_quan(r, **_):
        """Miếng lót đũng hình thoi cạnh cong."""
        return d((0.5, 0.0), ("c", (0.62, 0.25), (0.8, 0.42), (1.0, 0.5)), ("c", (0.8, 0.58), (0.62, 0.75), (0.5, 1.0)),
                 ("c", (0.38, 0.75), (0.2, 0.58), (0.0, 0.5)), ("c", (0.2, 0.42), (0.38, 0.25), (0.5, 0.0)), n=5)

    def ao_day(r, co_sau: float = 0.28, **_):
        """Thân áo ba lỗ đối xứng: nách khoét sâu, hai dây vai, cổ tròn sâu `co_sau`."""
        a = r.uniform(0.55, 0.6)
        day = 1 - co_sau
        return d((0.0, 0.0), ("l", (1.0, 0.0)), ("c", (0.97, 0.2), (0.97, 0.4), (0.99, a)),
                 ("c", (0.82, a + 0.02), (0.75, 0.78), (0.78, 1.0)), ("l", (0.66, 1.0)),
                 ("c", (0.65, day + co_sau * 0.35), (0.61, day), (0.5, day)),
                 ("c", (0.39, day), (0.35, day + co_sau * 0.35), (0.34, 1.0)), ("l", (0.22, 1.0)),
                 ("c", (0.25, 0.78), (0.18, a + 0.02), (0.01, a)), ("c", (0.03, 0.4), (0.03, 0.2), (0.0, 0.0)), n=7)

    def bra_truoc(r, **_):
        return d((0.02, 0.0), ("l", (0.98, 0.0)), ("l", (1.0, 0.42)), ("c", (0.84, 0.48), (0.77, 0.72), (0.80, 1.0)),
                 ("l", (0.68, 1.0)), ("c", (0.67, 0.68), (0.61, 0.5), (0.5, 0.5)), ("c", (0.39, 0.5), (0.33, 0.68), (0.32, 1.0)),
                 ("l", (0.20, 1.0)), ("c", (0.23, 0.72), (0.16, 0.48), (0.0, 0.42)), n=7)

    def bra_sau(r, **_):
        """Lưng kiểu racerback: nách khoét vào sâu, hai dây chụm về giữa."""
        return d((0.02, 0.0), ("l", (0.98, 0.0)), ("l", (1.0, 0.40)), ("c", (0.78, 0.42), (0.63, 0.66), (0.67, 1.0)),
                 ("l", (0.57, 1.0)), ("c", (0.55, 0.78), (0.45, 0.78), (0.43, 1.0)), ("l", (0.33, 1.0)),
                 ("c", (0.37, 0.66), (0.22, 0.42), (0.0, 0.40)), n=7)

    def jk_cau_vai_truoc(r, **_):
        """Cầu vai trước áo khoác: nẹp giữa bên trái, cổ khoét góc trên trái, vai xuôi, nách bên phải."""
        return d((0.0, 0.0), ("l", (1.0, 0.0)), ("c", (0.91, 0.2), (0.89, 0.45), (0.92, 0.68)), ("l", (0.36, 1.0)),
                 ("c", (0.33, 0.7), (0.2, 0.52), (0.0, 0.5)), n=6)

    def jk_truoc_giua(r, **_):
        x = r.uniform(0.68, 0.78)
        return d((0.0, 0.0), ("l", (x, 0.0)), ("c", (x + 0.08, 0.35), (0.93, 0.7), (1.0, 1.0)), ("l", (0.0, 1.0)), n=6)

    def jk_hong(r, **_):
        """Mảnh sườn (trước hoặc sau): cạnh may chéo bên trái, nách cong ở góc trên phải."""
        a = r.uniform(0.62, 0.68)
        return d((0.25, 0.0), ("l", (1.0, 0.0)), ("c", (0.95, 0.2), (0.95, 0.45), (0.98, a)),
                 ("c", (0.72, a + 0.04), (0.55, 0.82), (0.55, 1.0)), ("l", (0.0, 1.0)), n=7)

    def jk_cau_vai_sau(r, **_):
        return d((0.0, 0.0), ("c", (0.3, 0.04), (0.7, 0.04), (1.0, 0.0)), ("c", (0.97, 0.25), (0.96, 0.45), (0.97, 0.65)),
                 ("l", (0.67, 1.0)), ("c", (0.6, 0.83), (0.4, 0.83), (0.33, 1.0)), ("l", (0.03, 0.65)),
                 ("c", (0.04, 0.45), (0.03, 0.25), (0.0, 0.0)), n=6)

    def jk_sau_giua(r, **_):
        x = r.uniform(0.08, 0.13)
        return [(x, 0.0), (1 - x, 0.0), (1.0, 1.0), (0.0, 1.0)]

    def jk_tay_to(r, **_):
        """Mang tay lớn: nắp tay vòm, gập nhẹ ở khuỷu."""
        return d((0.20, 0.0), ("l", (0.66, 0.0)), ("c", (0.74, 0.3), (1.0, 0.55), (0.98, 0.82)),
                 ("c", (0.84, 0.94), (0.67, 1.0), (0.5, 1.0)), ("c", (0.3, 1.0), (0.12, 0.9), (0.0, 0.79)),
                 ("c", (0.03, 0.55), (0.20, 0.35), (0.20, 0.0)), n=8)

    def jk_tay_nho(r, **_):
        return d((0.22, 0.0), ("l", (0.72, 0.0)), ("c", (0.78, 0.35), (1.0, 0.6), (1.0, 1.0)),
                 ("c", (0.7, 0.87), (0.3, 0.86), (0.0, 0.95)), ("c", (0.04, 0.6), (0.22, 0.35), (0.22, 0.0)), n=8)

    def vay_than(r, **_):
        """Nửa thân chân váy jean: giữa thân bên trái (thẳng), lai cong nhẹ, sườn nở hông rồi thu về eo."""
        eo = r.uniform(0.73, 0.79)
        return d((0.0, 0.0), ("c", (0.35, 0.0), (0.7, 0.01), (0.98, 0.04)), ("c", (0.99, 0.25), (1.0, 0.45), (0.97, 0.62)),
                 ("c", (0.93, 0.78), (eo + 0.05, 0.88), (eo, 1.0)), ("c", (0.5, 0.965), (0.2, 0.955), (0.0, 0.955)), n=7)

    ds = (legging_ong, dung_quan, ao_day, bra_truoc, bra_sau, jk_cau_vai_truoc, jk_truoc_giua, jk_hong, jk_cau_vai_sau,
          jk_sau_giua, jk_tay_to, jk_tay_nho, vay_than)
    return {f.__name__: f for f in ds}


def san_pham(st: Any) -> dict[str, dict[str, Any]]:
    """Đăng ký hình mới vào mau_rap và trả về danh mục họ mới, cùng dạng `sinh_train.SAN_PHAM`."""
    mr = sys.modules["benchmarks.train_v1.mau_rap"]
    mr.HINH.update(_hinh(mr))
    M, lr, ao, quan, vay = st.Manh, st._lr, st.AO_SIZE, st.QUAN_SIZE, st.VAY_SIZE
    ngan = (("dung", 0.42), ("lai", 0.80))
    ong_bo = (("lai", 0.38),)

    def sp(sizes, vai, manh):
        return {"sizes": sizes, "goc": 2, "vai": (vai,), "manh": manh}

    return {
        "legging": sp(ao, "knit", [
            *lr("ong", "legging_ong", 500, 1000, gw=0.05, gh=0.012),
            M("cap", 2, "dai", 680, 110, gw=0.05, gh=0.0), M("dung", 1, "dung_quan", 100, 190, gw=0.03, gh=0.02),
            M("tui", 2, "tui_d", 140, 190, gw=0.02, gh=0.01, nhom="tui")]),
        "jogger_thun": sp(ao, "knit", [
            *lr("truoc", "ong_truoc", 360, 990, gw=0.045, gh=0.015, tham_so=ong_bo),
            *lr("sau", "ong_sau", 400, 1010, gw=0.045, gh=0.015, tham_so=ong_bo),
            M("cap", 1, "chu_nhat", 760, 110, gw=0.05, gh=0.0, nhom="vien"),
            M("bo_ong", 2, "chu_nhat", 230, 140, gw=0.03, gh=0.0, nhom="vien"),
            M("tui_lot", 4, "tui_d", 180, 280, gw=0.02, gh=0.01, nhom="tui"),
            M("tui_sau", 1, "tui_nhon", 150, 160, gw=0.01, gh=0.01, nhom="tui")]),
        "ba_lo": sp(ao, "knit", [
            M("truoc", 1, "ao_day", 480, 680, gw=0.05, gh=0.022, tham_so=(("co_sau", 0.27),)),
            M("sau", 1, "ao_day", 480, 690, gw=0.05, gh=0.022, tham_so=(("co_sau", 0.12),)),
            M("vien_co", 1, "dai", 620, 40, gw=0.03, gh=0.0, nhom="vien"),
            M("vien_nach", 2, "dai", 540, 40, gw=0.04, gh=0.0, nhom="vien")]),
        "bra_the_thao": sp(ao, "knit", [
            M("truoc", 2, "bra_truoc", 380, 310, gw=0.06, gh=0.035), M("sau", 2, "bra_sau", 340, 320, gw=0.06, gh=0.035),
            M("chun_chan", 1, "dai", 690, 70, gw=0.06, gh=0.0, nhom="vien"),
            M("vien_co", 1, "dai", 520, 35, gw=0.04, gh=0.0, nhom="vien"),
            M("vien_nach", 2, "dai", 460, 35, gw=0.04, gh=0.0, nhom="vien")]),
        "short_denim": sp(quan, "denim", [
            *lr("truoc", "ong_truoc", 340, 500, gw=0.035, gh=0.01, tham_so=ngan),
            *lr("sau", "ong_sau", 370, 520, gw=0.035, gh=0.01, tham_so=ngan),
            M("yoke", 2, "yoke", 260, 100, gw=0.035), M("cap", 2, "dai", 880, 75, gw=0.035, gh=0.0),
            M("tui_lot", 2, "tui_d", 190, 220, nhom="tui"), M("tui_sau", 2, "tui_nhon", 145, 160, gw=0.01, gh=0.01),
            M("tui_xu", 1, "tui_nhon", 70, 80, gw=0.0, gh=0.0), M("nep_khoa", 2, "chu_nhat", 45, 180, gw=0.0, gh=0.01),
            M("passant", 5, "chu_nhat", 16, 85, gw=0.0, gh=0.0),
            M("keo_cap", 2, "dai", 870, 65, gw=0.035, gh=0.0, nhom="keo")]),
        "ao_khoac_denim": sp(ao, "denim", [
            *lr("cv_truoc", "jk_cau_vai_truoc", 250, 190, gw=0.035, gh=0.015),
            *lr("truoc_giua", "jk_truoc_giua", 140, 420, gw=0.035, gh=0.018),
            *lr("truoc_hong", "jk_hong", 170, 430, gw=0.045, gh=0.018),
            M("cv_sau", 1, "jk_cau_vai_sau", 520, 180, gw=0.04, gh=0.015), M("sau_giua", 1, "jk_sau_giua", 300, 440, gw=0.04, gh=0.018),
            *lr("sau_hong", "jk_hong", 165, 440, gw=0.045, gh=0.018),
            *lr("tay_to", "jk_tay_to", 300, 640, gw=0.035, gh=0.015), *lr("tay_nho", "jk_tay_nho", 185, 580, gw=0.035, gh=0.015),
            M("co", 2, "co_ao", 480, 110, gw=0.025, gh=0.0), M("dai_ao", 2, "dai", 580, 70, gw=0.05, gh=0.0),
            M("mang_set", 4, "chu_nhat", 270, 70, gw=0.025, gh=0.0), M("nep", 2, "chu_nhat", 45, 600, gw=0.0, gh=0.018),
            M("nap_tui", 4, "nap_tui", 135, 65, gw=0.01, gh=0.0), M("tui_lot", 2, "tui_d", 160, 200, nhom="tui", gw=0.01, gh=0.01)]),
        "vay_denim": sp(vay, "denim", [
            *lr("truoc", "vay_than", 270, 460, gw=0.035, gh=0.012), *lr("sau", "vay_than", 280, 390, gw=0.035, gh=0.012),
            M("yoke", 2, "yoke", 260, 110, gw=0.035), M("cap", 2, "dai", 790, 75, gw=0.04, gh=0.0),
            M("tui_sau", 2, "tui_nhon", 140, 155, gw=0.01, gh=0.01), M("tui_lot", 2, "tui_d", 180, 210, nhom="tui"),
            M("nep", 2, "chu_nhat", 45, 440, gw=0.0, gh=0.012), M("passant", 5, "chu_nhat", 16, 80, gw=0.0, gh=0.0),
            M("keo_cap", 2, "dai", 780, 65, gw=0.04, gh=0.0, nhom="keo")]),
    }
