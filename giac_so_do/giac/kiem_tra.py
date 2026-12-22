"""Bước 8 (kiểm tra): số lượng, giới hạn bàn/lớp/chiều dài, và hình học từng sơ đồ.

Hình học kiểm bằng `src/verifier.py` của đội: viết độc lập với nest (Python thuần), kiểm đúng hình
(không lật, không đổi cỡ), nằm trong vải [0, dài] × [0, khổ], đủ chi tiết, và khe >= `bien_khe`.
Thay cho hàm của tài liệu (chỉ chặn chồng nhau > 1 mm² và cho lố mép 0,5 mm, không kiểm khe).
Trả về danh sách lỗi thay vì assert, để `python -O` không bỏ qua bước kiểm.
"""
from __future__ import annotations

import math
import sys
from typing import Mapping, Sequence

from .cau_hinh import GOC_REPO, CauHinh
from .doc_rap import ChiTiet
from .giac import SoDo, bai_toan, dinh_dat, hinh_theo_ma
from .ke_hoach import KeHoach
from .quy_tac import goc_cho_phep

if str(GOC_REPO) not in sys.path:
    sys.path.insert(0, str(GOC_REPO))
from src.verifier import Shape, shape_distance, verify  # noqa: E402  (verifier của đội, chỉ dùng thư viện chuẩn)


def kiem_quy_tac_bo_sung(
    rap: Mapping[str, Sequence[ChiTiet]],
    sd: SoDo,
    cfg: CauHinh,
    ds_dinh: Sequence[Sequence[tuple[float, float]]],
) -> tuple[list[str], set[int]]:
    """Kiểm bổ sung 2 quy tắc Bước 9 sau đặt/sửa tay: `cung_chieu_ao` và `khe_rieng`."""
    loi: list[str] = []
    bad: set[int] = set()

    if cfg.che_do_canh_soi == "cung_chieu_ao":
        # Nhóm theo (size, ten_chi_tiet): mỗi chi tiết của cùng size phải chia chẵn theo số áo quay 0° và 180°
        dem_0: dict[tuple[str, str], int] = {}
        idx_size: dict[str, list[int]] = {}
        for i, vt in enumerate(sd.vi_tri):
            ten, size = vt.ma.split("|", 1) if "|" in vt.ma else (vt.ma, "")
            idx_size.setdefault(size, []).append(i)
            if abs((vt.goc + 180.0) % 360.0 - 180.0) <= 1e-4:
                dem_0[(size, ten)] = dem_0.get((size, ten), 0) + 1
        for s, n_ao in zip(cfg.sizes, sd.ty_le):
            if n_ao <= 0:
                continue
            so_ao_0: set[int] = set()
            vi_pham = False
            for ct in rap[s]:
                c0 = dem_0.get((s, ct.ten), 0)
                if c0 % ct.so_luong != 0:
                    vi_pham = True
                else:
                    so_ao_0.add(c0 // ct.so_luong)
            if vi_pham or len(so_ao_0) > 1:
                loi.append(f"{sd.ty_le}: size {s} vi phạm quy tắc cung_chieu_ao (chi tiết của cùng 1 áo quay trái chiều)")
                bad.update(idx_size.get(s, ()))

    if cfg.khe_rieng and len(ds_dinh) >= 2:
        extras = [float(cfg.khe_rieng.get(vt.ma.split("|", 1)[0], 0.0)) for vt in sd.vi_tri]
        if any(e > 0.0 for e in extras):
            shapes = [Shape(i, pts=[(float(x), float(y)) for x, y in pts]) for i, pts in enumerate(ds_dinh)]
            for i in range(len(shapes)):
                for j in range(i + 1, len(shapes)):
                    them = (extras[i] + extras[j]) / 2.0
                    if them <= 0.0:
                        continue
                    yeu_cau = cfg.bien_khe + them
                    a, b = shapes[i], shapes[j]
                    if (b.minx - a.maxx >= yeu_cau or a.minx - b.maxx >= yeu_cau
                            or b.miny - a.maxy >= yeu_cau or a.miny - b.maxy >= yeu_cau):
                        continue
                    d = shape_distance(a, b, yeu_cau)
                    if d < yeu_cau - 1e-6:
                        loi.append(
                            f"{sd.ty_le}: khe riêng giữa {sd.vi_tri[i].ma} và {sd.vi_tri[j].ma} "
                            f"chỉ đạt {d:.4f} mm < {yeu_cau:.4f} mm"
                        )
                        bad.add(i)
                        bad.add(j)

    return loi, bad


def kiem_so_do(rap: Mapping[str, Sequence[ChiTiet]], sd: SoDo, cfg: CauHinh) -> list[str]:
    """Lỗi hình học của một sơ đồ (rỗng nếu hợp lệ)."""
    if not sd.vi_tri or not math.isfinite(sd.dai):
        return [f"{sd.ty_le}: sơ đồ rỗng hoặc không vừa {cfg.dai_toi_da} mm"]
    cho_phep = goc_cho_phep(cfg)
    loi = [f"{sd.ty_le}: {vt.ma} xoay {vt.goc}° (canh sợi {cfg.che_do_canh_soi} chỉ cho {cho_phep})"
           for vt in sd.vi_tri
           if min(abs((vt.goc - g + 180.0) % 360.0 - 180.0) for g in cho_phep) > 1e-4]
    de = bai_toan(rap, sd.ty_le, cfg)
    de["L"] = sd.dai  # kiểm trong đúng chiều dài sơ đồ, không phải dai_toi_da
    hinh = hinh_theo_ma(rap)
    ds_dinh = [dinh_dat(hinh[vt.ma], vt) for vt in sd.vi_tri]
    ra = {"placements": [{"set_id": 0, "piece_id": vt.ma, "vertices": [list(p) for p in pts]}
                         for vt, pts in zip(sd.vi_tri, ds_dinh)]}
    bc = verify(de, ra, gap=cfg.bien_khe)
    loi += [f"{sd.ty_le}: {e['message']}" for e in bc["errors"]]
    loi_bo_sung, _ = kiem_quy_tac_bo_sung(rap, sd, cfg, ds_dinh)
    loi += loi_bo_sung
    return loi


def kiem_tra(rap: Mapping[str, Sequence[ChiTiet]], ke_hoach: KeHoach, da_giac: Mapping, cfg: CauHinh) -> list[str]:
    """Mọi lỗi của kế hoạch: số lượng từng size, giới hạn, và hình học các sơ đồ dùng tới."""
    loi = []
    for k, s in enumerate(cfg.sizes):
        cat = sum(r[k] * lop for r, (lop, _) in ke_hoach.items())
        tran = math.floor(cfg.don_hang[s] * (1 + cfg.cat_du))
        if not cfg.don_hang[s] <= cat <= tran:
            loi.append(f"Size {s}: cắt {cat} áo, đơn cần {cfg.don_hang[s]} (tối đa {tran})")
    tong_ban = sum(b for _, b in ke_hoach.values())
    if tong_ban > cfg.ban_toi_da:
        loi.append(f"Dùng {tong_ban} bàn, tối đa {cfg.ban_toi_da}")
    for r, (lop, ban) in ke_hoach.items():
        sd: SoDo | None = da_giac.get(r)
        if sd is None:
            loi.append(f"{r}: chưa giác thật")
            continue
        if lop % cfg.buoc_lop or lop > ban * cfg.lop_toi_da:
            loi.append(f"{r}: {lop} lớp trên {ban} bàn (bước {cfg.buoc_lop}, tối đa {cfg.lop_toi_da} lớp/bàn)")
        if sd.dai > cfg.dai_toi_da + 1e-6:
            loi.append(f"{r}: dài {sd.dai:.1f} mm, tối đa {cfg.dai_toi_da}")
        loi += kiem_so_do(rap, sd, cfg)
    return loi
