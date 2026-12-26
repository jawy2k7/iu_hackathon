"""Ví dụ gọi lại từng chức năng của phần tái lập ShapeShifter, và cũng là bước thử nhanh sau khi chép sang repo mới.

    giac_so_do/.venv/bin/python scripts/vi_du_dung_lai.py [thư mục ra] [--chi bao_gia,kho_cuon]

Thử một bản đã chép: đặt biến môi trường `CO_SAN=<repo mới>/co_san`. Mỗi hàm là một việc. Chạy hết khoảng 1 phút (lần đầu 2 phút), in ĐẠT hoặc HỎNG cho từng việc.
Rập và kho cuộn đều là dữ liệu giả lập do code sinh ra.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

GOC = Path(os.environ.get("CO_SAN") or Path(__file__).parents[1]).resolve()  # thư mục chứa giac_so_do/, ke_hoach/, src/, solver_cpp/
sys.path[:0] = [str(GOC / "giac_so_do"), str(GOC)]

from giac.cau_hinh import CauHinh, CuonVai  # noqa: E402
from giac.doc_rap import doc_rap, tach_rap_theo_ma_vai  # noqa: E402
from giac.erp import chay_pre_costing, doi_chung_shadow_mode  # noqa: E402
from giac.giac import dinh_dat, hinh_theo_ma  # noqa: E402
from giac.kiem_tra import kiem_so_do, kiem_tra, kiem_tra_da_cuon  # noqa: E402
from giac.phan_tich import giac_phan_con_lai, nen_chat_so_do, tinh_vung_noi_vai  # noqa: E402
from giac.quy_tac import giac_co_quy_tac  # noqa: E402
from giac.rap_mau import tao_rap_mau, tao_rap_mau_san_xuat  # noqa: E402
from giac.vong_lap import toi_uu, toi_uu_da_cuon, toi_uu_da_ma_vai  # noqa: E402
from giac.xuat import xuat, xuat_iso_cut  # noqa: E402
from ke_hoach.chay import lap_ke_hoach  # noqa: E402
from ke_hoach.dxf import doc_dxf  # noqa: E402
from ke_hoach.gop import gop_don  # noqa: E402
from ke_hoach.xuat import csv_ke_hoach, dxf_so_do, plt_so_do, svg_so_do  # noqa: E402

IM = lambda _s: None  # noqa: E731  không in nhật ký của vòng lặp
CFG = CauHinh(don_hang={"S": 100, "M": 200, "L": 100}, kho_vai=1750, giay_moi_so_do=2, so_lan_giac=8, giay_chon=5)
DON = {"ten": "Đơn thử", "rap": {"mau": "r01_quan_jean"}, "co": [{"ten": "S", "so_luong": 20}, {"ten": "M", "so_luong": 30}],
       "cai_dat": {"giay": 15, "dai_ban_mm": 6000, "max_lop": 20, "gia_cat_m": 8}}


def rap(ra: Path, sizes: list[str]) -> dict:
    """Đọc rập DXF kiểu AAMA: {size: [ChiTiet]}. File thật của xưởng cũng đọc bằng `doc_rap`."""
    f = ra / "rap.dxf"
    tao_rap_mau(str(f), sizes)
    return doc_rap(str(f), sizes)


def doc_file_cad(ra: Path) -> str:
    """Đọc cùng một file DXF bằng hai bộ đọc: `giac` (đủ dấu bấm, mã vải) và `ke_hoach` (đơn vị tự đoán)."""
    f = ra / "san_xuat.dxf"
    tao_rap_mau_san_xuat(str(f), ["S", "M", "L"])
    vai = tach_rap_theo_ma_vai(doc_rap(str(f), ["S", "M", "L"]))
    kh = doc_dxf(f.read_bytes())
    assert set(vai) == {"CHINH", "LOT", "KEO"} and len(kh["sizes"]) == 3
    return f"mã vải {sorted(vai)}, {len(kh['sizes'])} cỡ, đơn vị {kh['don_vi']}"


def bao_gia(ra: Path) -> str:
    """Báo giá nhanh: định mức mét vải mỗi áo, so hai khổ vải, rồi đối chứng với số của xưởng."""
    kq = chay_pre_costing(rap(ra, CFG.sizes), CFG, ngan_sach_giay=15, kho_vai_so_sanh=[1600, 1750])
    assert kq["hop_le"], kq["loi"]
    dc = doi_chung_shadow_mode(kq["erp"], tong_vai_xuong_m=kq["tong_vai_m"] * 1.05, cfg=CFG)  # 1.05: số xưởng giả định
    (ra / "doi_chung.json").write_text(json.dumps(dc, ensure_ascii=False, default=str), encoding="utf-8")
    return f"{kq['tong_vai_m']:.1f} m, {kq['dinh_muc_m_moi_ao']:.3f} m/áo, hiệu suất {kq['hieu_suat_tb_pct']:.1f}%"


def giac_mot_so_do(ra: Path) -> str:
    """Một sơ đồ theo tỷ lệ cỡ cho sẵn, có quy tắc vải; kiểm hình học rồi xuất DXF, SVG, PLT, .cut."""
    cfg = dataclasses.replace(CFG, che_do_canh_soi="cung_chieu_ao", nghieng_toi_da=1.0)
    r = rap(ra, cfg.sizes)
    sd = giac_co_quy_tac(r, (1, 2, 1), cfg)
    assert not kiem_so_do(r, sd, cfg)
    xuat(sd, r, cfg, ra / "so_do")
    _, cnc = xuat_iso_cut(sd, r, cfg, ra / "so_do.cut")
    assert all((ra / f"so_do.{d}").stat().st_size for d in ("dxf", "svg", "plt", "cut"))
    return f"{sd.dai / 1000:.3f} m, {sd.hieu_suat:.1%}, chạy dao không tải giảm {cnc['giam_air_travel_pct']:.0f}%"


def soc_va_loi_vai(ra: Path) -> str:
    """Canh sọc và né vùng lỗi vải. Hai việc này vẫn do lõi cũ `nest_giac` làm, `giac` tự chuyển lõi."""
    cfg = dataclasses.replace(CFG, vung_loi_vai=((500.0, 300.0, 620.0, 420.0),),
                              chu_ky_soc_x=40.0, nhom_canh_soc=(("THAN_TRUOC", "THAN_SAU"),))
    r = rap(ra, cfg.sizes)
    sd = giac_co_quy_tac(r, (1, 1, 1), cfg)
    assert not kiem_so_do(r, sd, cfg)
    return f"sọc 40 mm, né một vùng lỗi 120 x 120 mm: {sd.dai / 1000:.3f} m, {sd.hieu_suat:.1%}"


def sua_so_do(ra: Path) -> str:
    """Khóa vài mảnh rồi giác lại phần còn lại; nén chặt sơ đồ đang có; gợi ý chỗ nối vải."""
    r, tl = rap(ra, CFG.sizes), (1, 1, 1)
    sd = giac_co_quy_tac(r, tl, CFG)
    lai = giac_phan_con_lai(r, tl, sd.vi_tri, [0, 1], CFG, giay=2)
    nen = nen_chat_so_do(r, tl, sd.vi_tri, CFG, giay=2)
    assert not kiem_so_do(r, lai, CFG) and not kiem_so_do(r, nen, CFG) and nen.dai <= sd.dai + 1e-6
    hinh = hinh_theo_ma(r)
    noi = tinh_vung_noi_vai([(v.ma, dinh_dat(hinh[v.ma], v)) for v in nen.vi_tri], nen.dai, CFG.kho_vai)
    return f"gốc {sd.dai:.0f} mm, khóa 2 mảnh {lai.dai:.0f} mm, nén {nen.dai:.0f} mm, {len(noi)} mục nối vải"


def chia_don(ra: Path) -> str:
    """Chia đơn nhiều cỡ thành vài sơ đồ (kiểu một bàn nhiều lớp), rồi kiểm cả kế hoạch."""
    r = rap(ra, CFG.sizes)
    kh, da_giac, _ = toi_uu(r, CFG, "re_nhat", in_ra=IM)
    assert kh and not kiem_tra(r, kh, da_giac, CFG)
    return "; ".join(f"{t} x {lop} lớp, {ban} bàn" for t, (lop, ban) in kh.items())


def nhieu_ma_vai(ra: Path) -> str:
    """Vải chính, lót, keo của cùng một mã hàng."""
    f = ra / "san_xuat.dxf"
    tao_rap_mau_san_xuat(str(f), CFG.sizes)
    kq = toi_uu_da_ma_vai(doc_rap(str(f), CFG.sizes), dataclasses.replace(CFG, so_lan_giac=4, giay_moi_so_do=1),
                          {"LOT": {"kho_vai": 1500}}, in_ra=IM)
    assert kq["hop_le"], kq["loi"]
    return f"{len(kq['theo_ma_vai'])} mã vải, {kq['tong_vai_m']:.1f} m, {kq['tong_so_ban']} bàn"


def nhieu_cuon(ra: Path) -> str:
    """Nhiều khổ và nhiều lô màu theo tồn kho, cách của `giac` (gom nhóm khổ + lô)."""
    cuon = [CuonVai(f"C{i}", 1750 if i % 2 else 1700, 60, "L1" if i < 6 else "L2") for i in range(12)]
    cfg = dataclasses.replace(CFG, giay_moi_so_do=1)
    r = rap(ra, cfg.sizes)
    kq = toi_uu_da_cuon(r, cuon, cfg, in_ra=IM)
    assert not kiem_tra_da_cuon(r, kq, cuon, cfg)
    return f"{len(cuon)} cuộn, {len(kq['nhom'])} nhóm khổ + lô, {kq['tong_vai_m']:.1f} m, dư đầu cây {kq['tong_dau_cay_du_m']:.1f} m"


def kho_cuon(ra: Path) -> str:
    """Kế hoạch cắt theo từng cuộn vải thật (dài, khổ): phiếu trải, đầu cuộn, mốc so sánh. Xuất CSV, SVG, DXF, PLT."""
    don = {**DON, "cuon": [{"ten": "A1", "met": 32, "kho_mm": 1500}, {"ten": "A2", "met": 28.5, "kho_mm": 1520},
                           {"ten": "A3", "met": 30, "kho_mm": 1510}]}
    kq = lap_ke_hoach(don, ra / "kho", 4)
    pa = next(p for p in kq["phuong_an"] if p["id"] == "kho")
    (ra / "kho.csv").write_bytes(csv_ke_hoach(pa, [c["ten"] for c in don["co"]]))
    sd = json.loads((ra / "kho" / "so-do" / f"{pa['so_do'][0]['id']}.json").read_text(encoding="utf-8"))
    (ra / "kho.svg").write_text(svg_so_do(sd), encoding="utf-8")
    (ra / "kho.dxf").write_bytes(dxf_so_do(sd))
    (ra / "kho.plt").write_bytes(plt_so_do(sd))
    k = pa["kho_cuon"]
    assert not k["thieu"] and k["chi_phi_m"] <= k["moc"]["lan_luot"]["chi_phi_m"] + 1e-6
    return f"{k['lan_cat']} lần cắt, trải {k['trai_m']} m, bỏ {k['bo_m']} m, chi phí {k['chi_phi_m']} m"


def gop_don_nho(ra: Path) -> str:
    """Ghép hai đơn nhỏ cùng loại vải thành một đơn, rồi lập kế hoạch như đơn thường."""
    ghep = gop_don([DON, {**DON, "ten": "Đơn hai", "co": [{"ten": "L", "so_luong": 16}]}], "Đơn ghép")
    kq = lap_ke_hoach(ghep, ra / "ghep", 4)
    p = min(kq["phuong_an"], key=lambda p: p["tong_vai_m"] + 8 * p["so_lan_cat"])
    return f"{len(ghep['co'])} dòng cỡ, {p['so_lan_cat']} lần cắt, {p['tong_vai_m']:.1f} m"


VIEC = [doc_file_cad, bao_gia, giac_mot_so_do, soc_va_loi_vai, sua_so_do, chia_don, nhieu_ma_vai, nhieu_cuon, kho_cuon, gop_don_nho]


def main() -> int:
    """Chạy các việc được chọn; mã thoát 1 nếu có việc hỏng."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ra", nargs="?", type=Path, help="nơi ghi file; bỏ trống thì dùng thư mục tạm")
    ap.add_argument("--chi", default="", help="chỉ chạy các việc này, cách nhau bằng dấu phẩy: " + ", ".join(f.__name__ for f in VIEC))
    a = ap.parse_args()
    chon = [f for f in VIEC if not a.chi or f.__name__ in a.chi.split(",")]
    hong = 0
    with tempfile.TemporaryDirectory() as tam:
        for f in chon:
            ra, t = (a.ra or Path(tam)) / f.__name__, time.monotonic()
            ra.mkdir(parents=True, exist_ok=True)
            try:
                kq = "ĐẠT   " + f(ra)
            except Exception:  # một việc hỏng không được chặn các việc còn lại
                kq, hong = "HỎNG  " + traceback.format_exc(), hong + 1
            print(f"{f.__name__:15s} {time.monotonic() - t:5.1f} s  {kq}", flush=True)
    print(f"{len(chon) - hong}/{len(chon)} việc đạt")
    return 1 if hong else 0


if __name__ == "__main__":
    sys.exit(main())
