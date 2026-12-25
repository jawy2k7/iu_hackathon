"""Chạy cả quy trình: đọc rập, chia đơn + giác, kiểm tra, xuất file.

    uv run python -m giac                          # rập áo thun mẫu (Bước 2)
    uv run python -m giac rap_xuong.dxf --ra ket_qua/xuong --uu-tien it_vai
Thoát mã 0 khi có kế hoạch hợp lệ, 1 khi kiểm tra báo lỗi, 2 khi không tìm được kế hoạch.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sys
import time
from pathlib import Path

from .cau_hinh import CHE_DO_CANH_SOI, DONG_CO_HOP_LE, CauHinh
from .doc_rap import doc_rap, doc_rap_kem_rul, tach_rap_theo_ma_vai
from .erp import chay_pre_costing, doc_quy_tac_mo_rong, tach_quy_tac_theo_cau_hinh
from .kiem_tra import kiem_tra
from .ke_hoach import UU_TIEN
from .quy_tac import ap_dung_do_co
from .rap_mau import tao_rap_mau
from .vong_lap import toi_uu
from .xuat import luu_vet_ke_hoach, xuat, xuat_iso_cut


def _doc_goc_chi_tiet_cli(raw: str) -> dict[str, tuple[float, ...]]:
    """Đọc `--goc-chi-tiet` từ chuỗi JSON hoặc đường dẫn file JSON và kiểm định hợp lệ."""
    s = raw.strip()
    p = Path(s)
    if p.is_file():
        du_lieu = json.loads(p.read_text(encoding="utf-8"))
    else:
        du_lieu = json.loads(s)
    return doc_quy_tac_mo_rong({"goc_chi_tiet": du_lieu})["goc_chi_tiet"]


def main(argv: list[str] | None = None) -> int:
    """Điểm vào dòng lệnh."""
    ap = argparse.ArgumentParser(description="Chia đơn hàng và giác sơ đồ tự động (lõi nest)")
    ap.add_argument("rap", nargs="?", help="file rập DXF; bỏ trống thì dùng rập áo thun mẫu")
    ap.add_argument("--ra", default="ket_qua/rap_mau", help="thư mục ghi kết quả")
    ap.add_argument("--uu-tien", choices=UU_TIEN, default="re_nhat")
    ap.add_argument("--ti-le", type=float, default=1.0, help="25.4 nếu file DXF dùng inch")
    ap.add_argument("--cau-hinh", type=Path, help="file JSON ghi đè tham số CauHinh (don_hang, kho_vai, quy tắc...)")
    ap.add_argument("--giay", type=float, help="giây giác mỗi sơ đồ")
    ap.add_argument("--so-lan-giac", type=int, help="số sơ đồ giác thật tối đa")
    ap.add_argument("--luong", type=int, help="số luồng của nest")
    ap.add_argument("--canh-soi", choices=CHE_DO_CANH_SOI, help="chế độ canh sợi (Bước 9)")
    ap.add_argument("--nghieng", type=float, help="độ nghiêng canh sợi tối đa (độ)")
    ap.add_argument("--do-co-x", type=float, help="tỷ lệ co vải theo chiều dài (vd 0.02)")
    ap.add_argument("--do-co-y", type=float, help="tỷ lệ co vải theo khổ vải (vd 0.02)")
    ap.add_argument("--ep-keo", help="tên chi tiết gom khối ép keo, cách nhau bằng dấu phẩy")
    ap.add_argument("--chong-lech-mau", action="store_true", help="chia sơ đồ theo đoạn chống lệch màu")
    ap.add_argument("--ao-moi-doan", type=int, help="số áo tối đa mỗi đoạn khi chống lệch màu")
    ap.add_argument("--cache", help="thư mục lưu cache SQLite giữa các lần chạy")
    ap.add_argument("--song-song", type=int, help="số sơ đồ giác song song cùng lúc")
    ap.add_argument("--giay-nhanh", type=float, help="chế độ 2 pha: giây giác nhanh ở pha lọc kế hoạch")
    ap.add_argument("--uoc-tinh-thong-minh", action="store_true", help="dùng hồi quy ước tính hiệu suất thay cho +1%%")
    ap.add_argument("--tu-sua-tu-cat", action="store_true",
                    help="tự sửa đường cắt tự cắt nhau theo hướng phình ra ngoài khi đọc DXF")
    ap.add_argument("--rul", type=Path, help="file bảng nhảy size .rul (AAMA/ASTM) đi kèm DXF mẫu")
    ap.add_argument("--ma-vai", help="lọc chi tiết theo mã vải (vd CHINH, LOT, KEO)")
    ap.add_argument("--xuat-cut", action="store_true", help="xuất thêm file cắt CNC ISO .cut cho mỗi sơ đồ")
    ap.add_argument("--pre-costing", action="store_true", help="chạy chế độ báo giá nhanh dưới 60 giây")
    ap.add_argument("--goc-chi-tiet", help="bảng góc riêng từng chi tiết dạng JSON hoặc đường dẫn file JSON")
    ap.add_argument("--dong-co", choices=DONG_CO_HOP_LE,
                    help="động cơ xếp lõi: wave6 | nfp | tu_dong | song_song | nfp_ep")
    a = ap.parse_args(argv)

    cfg = CauHinh()
    hop_le_truong = {f.name for f in dataclasses.fields(CauHinh)}
    quy_tac_bo_sung_chua_ap: dict[str, object] = {}
    if a.cau_hinh:
        raw_cfg = json.loads(a.cau_hinh.read_text(encoding="utf-8"))
        if "nhom_ep_keo" in raw_cfg and isinstance(raw_cfg["nhom_ep_keo"], list):
            raw_cfg["nhom_ep_keo"] = tuple(raw_cfg["nhom_ep_keo"])
        mo_rong_cfg = doc_quy_tac_mo_rong(raw_cfg)
        gan_duoc, cho_merge = tach_quy_tac_theo_cau_hinh(mo_rong_cfg)
        quy_tac_bo_sung_chua_ap.update(cho_merge)
        raw_sach = {k: v for k, v in raw_cfg.items() if k in hop_le_truong}
        raw_sach.update(gan_duoc)
        cfg = dataclasses.replace(cfg, **raw_sach)
    doi: dict[str, object] = {
        "giay_moi_so_do": a.giay,
        "so_lan_giac": a.so_lan_giac,
        "luong": a.luong,
        "che_do_canh_soi": a.canh_soi,
        "nghieng_toi_da": a.nghieng,
        "do_co_x": a.do_co_x,
        "do_co_y": a.do_co_y,
        "nhom_ep_keo": tuple(x.strip() for x in a.ep_keo.split(",") if x.strip()) if a.ep_keo else None,
        "chong_lech_mau": True if a.chong_lech_mau else None,
        "ao_moi_doan": a.ao_moi_doan,
        "thu_muc_cache": a.cache,
        "song_song_so_do": a.song_song,
        "giay_nhanh": a.giay_nhanh,
        "dung_uoc_tinh_thong_minh": True if a.uoc_tinh_thong_minh else None,
        "dong_co": a.dong_co,
    }
    if a.goc_chi_tiet:
        goc_rieng = _doc_goc_chi_tiet_cli(a.goc_chi_tiet)
        if "goc_chi_tiet" in hop_le_truong:
            doi["goc_chi_tiet"] = goc_rieng
        else:
            quy_tac_bo_sung_chua_ap["goc_chi_tiet"] = {k: list(v) for k, v in goc_rieng.items()}
    cfg = dataclasses.replace(cfg, **{k: v for k, v in doi.items() if v is not None})
    thu_muc = Path(a.ra)
    thu_muc.mkdir(parents=True, exist_ok=True)
    file_rap = a.rap
    if file_rap is None:
        if a.rul:
            print("Lỗi: cờ --rul cần truyền kèm file DXF size mẫu.")
            return 2
        file_rap = str(thu_muc / "rap_mau.dxf")
        tao_rap_mau(file_rap, cfg.sizes)
    if a.rul:
        rap = doc_rap_kem_rul(
            file_rap,
            str(a.rul),
            cfg.sizes,
            ti_le=a.ti_le,
            dung_sai=cfg.dung_sai_cong,
            tu_sua_tu_cat=a.tu_sua_tu_cat,
        )
    else:
        rap = doc_rap(
            file_rap,
            cfg.sizes,
            ti_le=a.ti_le,
            dung_sai=cfg.dung_sai_cong,
            tu_sua_tu_cat=a.tu_sua_tu_cat,
        )
    if a.ma_vai:
        ma_can = a.ma_vai.strip().upper()
        theo_vai = tach_rap_theo_ma_vai(rap)
        if ma_can not in theo_vai:
            print(f"Không tìm thấy mã vải '{ma_can}' trong rập (hiện có: {sorted(theo_vai)}).")
            return 2
        rap_loc = theo_vai[ma_can]
        thieu_size = [s for s in cfg.sizes if not rap_loc.get(s)]
        if thieu_size:
            print(f"Mã vải '{ma_can}' thiếu chi tiết cho size {thieu_size}.")
            return 2
        rap = rap_loc

    if a.pre_costing:
        kq_pc = chay_pre_costing(rap, cfg, a.uu_tien, in_ra=print)
        print(
            f"\nBáo giá nhanh ({kq_pc['thoi_gian_giay']:.1f} s): "
            f"tổng vải {kq_pc['tong_vai_m']:.2f} m, định mức {kq_pc['dinh_muc_m_moi_ao']:.3f} m/áo, "
            f"hiệu suất {kq_pc['hieu_suat_tb_pct']:.2f}%, {kq_pc['so_ban']} bàn, "
            f"chi phí {kq_pc['tong_chi_phi_dong']:,.0f} đ ({kq_pc['chi_phi_moi_ao_dong']:,.0f} đ/áo)"
        )
        print("Kiểm tra: " + ("ĐẠT" if kq_pc["hop_le"] else f"{len(kq_pc['loi'])} LỖI"))
        for e in kq_pc["loi"][:20]:
            print("  " + e)
        (thu_muc / "pre_costing.json").write_text(
            json.dumps(kq_pc, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        return 0 if kq_pc["hop_le"] else 1

    # Áp bù độ co một lần ở đầu quy trình để vòng lặp, kiểm tra và xuất file dùng đúng cùng bộ rập
    rap_cat = ap_dung_do_co(rap, cfg) if (cfg.do_co_x or cfg.do_co_y) else rap
    cfg_chay = dataclasses.replace(cfg, do_co_x=0.0, do_co_y=0.0) if (cfg.do_co_x or cfg.do_co_y) else cfg

    bat_dau = time.monotonic()
    ke_hoach, da_giac, xong = toi_uu(rap_cat, cfg_chay, a.uu_tien)
    giay = time.monotonic() - bat_dau
    if not ke_hoach:
        print("Không tìm được kế hoạch. Hãy cho cắt dư, giảm buoc_lop, tăng ban_toi_da hoặc so_lan_giac.")
        return 2
    loi = kiem_tra(rap_cat, ke_hoach, da_giac, cfg_chay)

    tong_vai = sum(lop * (da_giac[r].dai + cfg.dau_ban) / 1000 for r, (lop, _) in ke_hoach.items())
    so_ban = sum(b for _, b in ke_hoach.values())
    chi_phi = tong_vai * cfg.gia_vai + so_ban * cfg.chi_phi_ban
    print(f"\nĐã giác {len(da_giac)} sơ đồ trong {giay:.0f} s, dừng tự nhiên: {xong}")
    so_do = []
    for i, (r, (lop, ban)) in enumerate(ke_hoach.items(), 1):
        sd = da_giac[r]
        ten_size = " ".join(f"{n}{s}" for s, n in zip(cfg.sizes, r) if n)
        print(f"Sơ đồ {i}: {ten_size} x {lop} lớp, {ban} bàn, {sd.dai / 1000:.3f} m, {sd.hieu_suat:.1%}")
        xuat(sd, rap_cat, cfg, thu_muc / f"so_do_{i}")
        muc_sd: dict[str, object] = {
            "ty_le": dict(zip(cfg.sizes, r)),
            "lop": lop,
            "ban": ban,
            "dai_mm": sd.dai,
            "hieu_suat": sd.hieu_suat,
            "file": f"so_do_{i}.dxf",
            "file_plt": f"so_do_{i}.plt",
        }
        if a.xuat_cut:
            _, tk_cnc = xuat_iso_cut(sd, rap_cat, cfg, thu_muc / f"so_do_{i}.cut")
            muc_sd["file_cut"] = f"so_do_{i}.cut"
            muc_sd["thong_ke_cnc"] = tk_cnc
            print(f"  ISO .cut: giảm {tk_cnc['giam_air_travel_pct']:.1f}% chạy không tải "
                  f"({tk_cnc['air_travel_truoc_mm']:.0f} -> {tk_cnc['air_travel_sau_mm']:.0f} mm)")
        so_do.append(muc_sd)
    print(f"Tổng vải: {tong_vai:.1f} m, {so_ban} bàn, chi phí {chi_phi:,.0f} đồng")
    print("Kiểm tra: " + ("ĐẠT" if not loi else f"{len(loi)} LỖI"))
    for e in loi[:20]:
        print("  " + e)

    tom_tat = {"rap": file_rap, "uu_tien": a.uu_tien, "dung_tu_nhien": xong, "so_lan_giac": len(da_giac),
               "giay": round(giay, 1), "tong_vai_m": tong_vai, "so_ban": so_ban, "chi_phi_dong": chi_phi,
               "hop_le": not loi, "loi": loi, "so_do": so_do,
               "da_giac": [{"ty_le": dict(zip(cfg.sizes, r)),
                            "dai_mm": sd.dai if math.isfinite(sd.dai) else None, "hieu_suat": sd.hieu_suat}
                           for r, sd in da_giac.items()],
               "cau_hinh": {k: v for k, v in dataclasses.asdict(cfg).items()},
               "luu_vet": luu_vet_ke_hoach(file_rap, cfg)}
    if a.ma_vai:
        tom_tat["ma_vai"] = a.ma_vai.strip().upper()
    if quy_tac_bo_sung_chua_ap:
        tom_tat["quy_tac_cho_merge"] = quy_tac_bo_sung_chua_ap
    (thu_muc / "ke_hoach.json").write_text(json.dumps(tom_tat, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if not loi else 1


if __name__ == "__main__":
    sys.exit(main())
