"""Bước 8 (kiểm tra): số lượng, giới hạn bàn/lớp/chiều dài, và hình học từng sơ đồ.

Hình học kiểm bằng `src/verifier.py` của đội: viết độc lập với nest (Python thuần), kiểm đúng hình
(không lật, không đổi cỡ), nằm trong vải [0, dài] × [0, khổ], đủ chi tiết, và khe >= `bien_khe`.
Thay cho hàm của tài liệu (chỉ chặn chồng nhau > 1 mm² và cho lố mép 0,5 mm, không kiểm khe).
Trả về danh sách lỗi thay vì assert, để `python -O` không bỏ qua bước kiểm.

PPJ Wave 1: góc riêng từng chi tiết, vùng lỗi vải, canh sọc/caro (`kiem_so_do`) và kế hoạch nhiều cuộn
(`kiem_tra_da_cuon`). Tất cả đều là hình học vector.
"""
from __future__ import annotations

import dataclasses
import itertools
import math
import sys
from typing import Any, Iterable, Mapping, Sequence

from ortools.sat.python import cp_model

from .cau_hinh import GOC_REPO, CauHinh, CuonVai
from .doc_rap import ChiTiet
from .giac import SoDo, ViTri, bai_toan, dinh_dat, hinh_theo_ma
from .ke_hoach import KeHoach
from .quy_tac import ap_dung_do_co, chieu_ao, goc_cho_phep_chi_tiet, ten_tu_ma

if str(GOC_REPO) not in sys.path:
    sys.path.insert(0, str(GOC_REPO))
from src.verifier import Shape, shape_distance, verify  # noqa: E402  (verifier của đội, chỉ dùng thư viện chuẩn)

CHAM = 1e-9        # mm: gần hơn mức này coi như chạm nhau
SAI_SO_M = 1e-6    # m: sai số làm tròn khi cộng chiều dài vải


def kiem_vung_loi_vai(sd: SoDo, ds_dinh: Sequence[Sequence[tuple[float, float]]],
                      vung_loi_vai: Iterable[tuple[float, float, float, float]]) -> tuple[list[str], set[int]]:
    """Chi tiết nào cắt, chạm, nằm trong hoặc trùm lên vùng lỗi vải. Trả về (lỗi, chỉ số chi tiết vi phạm)."""
    loi: list[str] = []
    bad: set[int] = set()
    vung = [Shape(-1 - k, pts=[(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
            for k, (x0, y0, x1, y1) in enumerate(vung_loi_vai)]
    if not vung:
        return loi, bad
    for i, (vt, dinh) in enumerate(zip(sd.vi_tri, ds_dinh)):
        ct = Shape(i, pts=[(float(x), float(y)) for x, y in dinh])
        for v in vung:
            if shape_distance(ct, v, 1.0) <= CHAM:
                loi.append(f"{sd.ty_le}: {vt.ma} chạm vùng lỗi vải "
                           f"({v.minx:g}, {v.miny:g}, {v.maxx:g}, {v.maxy:g})")
                bad.add(i)
    return loi, bad


def _lech_pha(a: float, b: float, chu_ky: float) -> float:
    """Độ lệch pha trên vòng tròn chu vi `chu_ky`.

    >>> round(_lech_pha(0.2, 29.8, 30.0), 9), _lech_pha(5.0, 95.0, 30.0)
    (0.4, 0.0)
    """
    d = abs(a - b) % chu_ky
    return min(d, chu_ky - d)


def _chia_duoc_ao(ten: Sequence[str], xung_khac: Iterable[tuple[int, int]], so_ao: int) -> bool:
    """Có cách chia các chi tiết vào `so_ao` áo (mỗi áo đủ như nhau) để không áo nào chứa cặp xung khắc?"""
    m = cp_model.CpModel()
    x = [[m.new_bool_var("") for _ in range(so_ao)] for _ in ten]
    for hang in x:
        m.add_exactly_one(hang)
    for t in sorted(set(ten)):
        cua_t = [i for i, u in enumerate(ten) if u == t]
        for g in range(so_ao):
            m.add(so_ao * sum(x[i][g] for i in cua_t) == len(cua_t))
    for i, j in xung_khac:
        for g in range(so_ao):
            m.add_at_most_one(x[i][g], x[j][g])
    giai = cp_model.CpSolver()
    giai.parameters.num_workers = 1
    giai.parameters.max_time_in_seconds = 10.0
    return giai.solve(m) in (cp_model.OPTIMAL, cp_model.FEASIBLE)  # hết giờ thì báo lỗi, không cho qua


def kiem_canh_soc(sd: SoDo, cfg: CauHinh) -> tuple[list[str], set[int]]:
    """Các chi tiết cùng nhóm `nhom_canh_soc` trong một áo phải trùng pha sọc. Trả về (lỗi, chỉ số vi phạm).

    Pha đo tại gốc tọa độ rập của chi tiết, tức `tx mod chu_ky_soc_x` và `ty mod chu_ky_soc_y`, nên rập cần đặt gốc
    tại dấu canh sọc. Sơ đồ không ghi chi tiết nào thuộc áo nào: size có nhiều áo thì chỉ cần TỒN TẠI
    một cách chia chi tiết về từng áo mà áo nào cũng trùng pha.
    """
    truc = [(ten, p) for ten, p in (("tx", cfg.chu_ky_soc_x), ("ty", cfg.chu_ky_soc_y)) if p > 0]
    loi: list[str] = []
    bad: set[int] = set()
    if not truc:
        return loi, bad
    so_ao = dict(zip(cfg.sizes, sd.ty_le))

    def lech(a: ViTri, b: ViTri) -> float:
        return max(_lech_pha(getattr(a, t), getattr(b, t), p) for t, p in truc)

    for nhom in cfg.nhom_canh_soc:
        theo_size: dict[str, list[int]] = {}
        for i, vt in enumerate(sd.vi_tri):
            if ten_tu_ma(vt.ma) in nhom:
                theo_size.setdefault(vt.ma.rpartition("|")[2] if "|" in vt.ma else "", []).append(i)
        for size, idx in theo_size.items():
            xau = {(a, b): d for a, b in itertools.combinations(range(len(idx)), 2)
                   if (d := lech(sd.vi_tri[idx[a]], sd.vi_tri[idx[b]])) > cfg.dung_sai_soc + 1e-9}
            n = max(1, so_ao.get(size, 1))
            if not xau:
                continue
            if n == 1:
                for (a, b), d in xau.items():
                    loi.append(f"{sd.ty_le}: sọc lệch {d:.3f} mm > {cfg.dung_sai_soc:g} mm giữa "
                               f"{sd.vi_tri[idx[a]].ma} và {sd.vi_tri[idx[b]].ma}")
                    bad.update((idx[a], idx[b]))
            elif not _chia_duoc_ao([ten_tu_ma(sd.vi_tri[i].ma) for i in idx], xau, n):
                loi.append(f"{sd.ty_le}: size {size}, nhóm sọc {tuple(nhom)}: không chia được chi tiết về {n} áo "
                           f"để mỗi áo lệch sọc <= {cfg.dung_sai_soc:g} mm")
                bad.update(idx)
    return loi, bad


def kiem_quy_tac_bo_sung(
    rap: Mapping[str, Sequence[ChiTiet]],
    sd: SoDo,
    cfg: CauHinh,
    ds_dinh: Sequence[Sequence[tuple[float, float]]],
) -> tuple[list[str], set[int]]:
    """Kiểm bổ sung sau đặt/sửa tay: `cung_chieu_ao`, `khe_rieng`, vùng lỗi vải và canh sọc."""
    loi: list[str] = []
    bad: set[int] = set()

    if cfg.che_do_canh_soi == "cung_chieu_ao":
        # Nhóm theo (size, ten_chi_tiet): mỗi chi tiết của cùng size phải chia chẵn theo số áo quay 0° và 180°
        dem_0: dict[tuple[str, str], int] = {}
        idx_size: dict[str, list[int]] = {}
        for i, vt in enumerate(sd.vi_tri):
            ten, size = vt.ma.split("|", 1) if "|" in vt.ma else (vt.ma, "")
            idx_size.setdefault(size, []).append(i)
            xuoi = (chieu_ao(vt.goc) == 0 if ten in cfg.goc_chi_tiet
                    else abs((vt.goc + 180.0) % 360.0 - 180.0) <= 1e-4)
            if xuoi:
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

    for loi_them, bad_them in (kiem_vung_loi_vai(sd, ds_dinh, cfg.vung_loi_vai), kiem_canh_soc(sd, cfg)):
        loi += loi_them
        bad |= bad_them
    return loi, bad


def _ten_la(rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh) -> list[str]:
    """Tên chi tiết trong cấu hình Wave 1 mà rập không có: gõ sai thì quy tắc bị bỏ qua, nên phải báo."""
    co = {ct.ten for ds in rap.values() for ct in ds}
    return sorted(set(cfg.goc_chi_tiet).union(*cfg.nhom_canh_soc) - co)


def kiem_so_do(rap: Mapping[str, Sequence[ChiTiet]], sd: SoDo, cfg: CauHinh) -> list[str]:
    """Lỗi hình học của một sơ đồ (rỗng nếu hợp lệ)."""
    if not sd.vi_tri or not math.isfinite(sd.dai):
        return [f"{sd.ty_le}: sơ đồ rỗng hoặc không vừa {cfg.dai_toi_da} mm"]
    loi = [f"{sd.ty_le}: rập không có chi tiết '{t}' khai trong goc_chi_tiet/nhom_canh_soc" for t in _ten_la(rap, cfg)]
    for vt in sd.vi_tri:
        cho_phep = goc_cho_phep_chi_tiet(ten_tu_ma(vt.ma), cfg)
        if min(abs((vt.goc - g + 180.0) % 360.0 - 180.0) for g in cho_phep) > 1e-4:
            loi.append(f"{sd.ty_le}: {vt.ma} xoay {vt.goc}° (canh sợi {cfg.che_do_canh_soi} chỉ cho {cho_phep})")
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


# --- PPJ Wave 1: kế hoạch nhiều khổ vải, nhiều lô màu, nhiều cuộn ---

def _kiem_ban(nh: Mapping[str, Any], cuon: Mapping[str, CuonVai], da_dung: dict[str, float], cfg: CauHinh,
              nguong_gom_co: float) -> list[str]:
    """Lỗi của các bàn cắt trong một nhóm; cộng số mét đã lấy ở từng cuộn vào `da_dung`."""
    loi: list[str] = []
    ten, ke_hoach, da_giac = nh["nhom_id"], nh["ke_hoach"], nh["da_giac"]
    lop_theo_r: dict[tuple[int, ...], list[int]] = {}
    vai_m = tien_vai = 0.0
    for so, ban in enumerate(nh["phan_bo_cuon"]["phan_bo_ban"], 1):
        r, lop, dai_lop = tuple(ban["ty_le"]), ban["lop"], ban["dai_lop_mm"]
        o = f"Nhóm {ten}, bàn {so}"
        lop_theo_r.setdefault(r, []).append(lop)
        if not 0 < lop <= cfg.lop_toi_da or lop % cfg.buoc_lop:
            loi.append(f"{o}: {lop} lớp (bước {cfg.buoc_lop}, tối đa {cfg.lop_toi_da})")
        sd = da_giac.get(r)
        if sd is not None and abs(dai_lop - sd.dai - cfg.dau_ban) > 1e-6:
            loi.append(f"{o}: một lớp ghi {dai_lop:.3f} mm, sơ đồ + đầu bàn là {sd.dai + cfg.dau_ban:.3f} mm")
        if sum(c["so_lop"] for c in ban["cuon_su_dung"]) != lop:
            loi.append(f"{o}: số lớp lấy từ các cuộn không bằng {lop} lớp của bàn")
        for c in ban["cuon_su_dung"]:
            ma, met = c["ma_cuon"], c["so_lop"] * dai_lop / 1000.0
            vai_m += met
            if c["so_lop"] <= 0 or int(c["so_lop"]) != c["so_lop"]:
                loi.append(f"{o}: cuộn {ma} trải {c['so_lop']} lớp")
            if abs(c["dai_m"] - met) > SAI_SO_M:
                loi.append(f"{o}: cuộn {ma} ghi {c['dai_m']:.6f} m, {c['so_lop']} lớp cần {met:.6f} m")
            cv = cuon.get(ma)
            if cv is None:
                loi.append(f"{o}: cuộn {ma} không có trong kho")
                continue
            da_dung[ma] = da_dung.get(ma, 0.0) + met
            tien_vai += met * (cfg.gia_vai if cv.gia_vai is None else cv.gia_vai)
            if cv.lo_mau != nh["lo_mau"]:
                loi.append(f"{o}: cuộn {ma} thuộc lô {cv.lo_mau}, nhóm dùng lô {nh['lo_mau']}")
            if not -1e-6 <= cv.kho_vai - nh["kho_vai"] < 1.0:
                loi.append(f"{o}: cuộn {ma} khổ {cv.kho_vai:g} mm, nhóm giác khổ {nh['kho_vai']:g} mm")
            if max(abs(cv.do_co_x - nh["do_co_x"]), abs(cv.do_co_y - nh["do_co_y"])) > nguong_gom_co + 1e-9:
                loi.append(f"{o}: cuộn {ma} co ({cv.do_co_x:g}, {cv.do_co_y:g}), lệch nhóm quá {nguong_gom_co:g}")
    if {r: (sum(ds), len(ds)) for r, ds in lop_theo_r.items()} != {tuple(r): tuple(v) for r, v in ke_hoach.items()}:
        loi.append(f"Nhóm {ten}: các bàn đã phân cuộn không khớp ke_hoach")
    if nh["so_ban"] != sum(b for _, b in ke_hoach.values()):
        loi.append(f"Nhóm {ten}: so_ban = {nh['so_ban']} không khớp ke_hoach")
    if abs(nh["vai_dung_m"] - vai_m) > SAI_SO_M:
        loi.append(f"Nhóm {ten}: ghi dùng {nh['vai_dung_m']:.6f} m, cộng các bàn được {vai_m:.6f} m")
    if vai_m > nh["ton_kho_m"] + SAI_SO_M:
        loi.append(f"Nhóm {ten}: dùng {vai_m:.3f} m, tồn kho {nh['ton_kho_m']:.3f} m")
    if not nh["phan_bo_cuon"]["du_ton_kho"]:
        loi.append(f"Nhóm {ten}: các cuộn thiếu {nh['phan_bo_cuon']['thieu_m']:.3f} m")
    if abs(nh["chi_phi_dong"] - tien_vai - nh["so_ban"] * cfg.chi_phi_ban) > 1.0:
        loi.append(f"Nhóm {ten}: chi phí {nh['chi_phi_dong']} đồng không khớp vải và bàn đã dùng")
    return loi


def kiem_tra_da_cuon(rap: Mapping[str, Sequence[ChiTiet]], ket_qua_da_cuon: Mapping[str, Any],
                     cuon_vai: Sequence[CuonVai], cfg: CauHinh, nguong_gom_co: float = 0.005) -> list[str]:
    """Mọi lỗi của kết quả `vong_lap.toi_uu_da_cuon`, tính lại từ rập gốc và danh sách cuộn (rỗng nếu hợp lệ).

    `rap` là rập chưa bù độ co. `nguong_gom_co` phải bằng giá trị đã đưa vào `toi_uu_da_cuon`.
    """
    loi: list[str] = []
    cuon = {c.ma_cuon: c for c in cuon_vai}
    if len(cuon) != len(cuon_vai):
        loi.append("Danh sách cuộn vải có mã trùng nhau")
    ds_nhom = ket_qua_da_cuon["nhom"]
    if len({nh["nhom_id"] for nh in ds_nhom}) != len(ds_nhom):
        loi.append("Kết quả có nhom_id trùng nhau")

    cat = [0] * len(cfg.sizes)
    da_dung: dict[str, float] = {}
    da_kiem: set[tuple[float, float, float, int]] = set()  # sơ đồ dùng chung giữa các lô màu chỉ kiểm một lần
    for nh in ds_nhom:
        loi += _kiem_ban(nh, cuon, da_dung, cfg, nguong_gom_co)
        rap_bu = ap_dung_do_co(rap, dataclasses.replace(cfg, do_co_x=nh["do_co_x"], do_co_y=nh["do_co_y"]))
        cfg_nhom = dataclasses.replace(cfg, kho_vai=nh["kho_vai"], do_co_x=0.0, do_co_y=0.0)
        for r, (lop, _) in nh["ke_hoach"].items():
            cat = [c + n * lop for c, n in zip(cat, r)]
            sd: SoDo | None = nh["da_giac"].get(r)
            if sd is None or tuple(sd.ty_le) != tuple(r):
                loi.append(f"Nhóm {nh['nhom_id']}, {r}: chưa giác thật")
                continue
            if sd.dai > cfg.dai_toi_da + 1e-6:
                loi.append(f"Nhóm {nh['nhom_id']}, {r}: dài {sd.dai:.1f} mm, tối đa {cfg.dai_toi_da}")
            khoa = (nh["kho_vai"], nh["do_co_x"], nh["do_co_y"], id(sd))
            if khoa not in da_kiem:
                da_kiem.add(khoa)
                loi += [f"Nhóm {nh['nhom_id']}, {e}" for e in kiem_so_do(rap_bu, sd, cfg_nhom)]

    for s, da_cat in zip(cfg.sizes, cat):
        dat, tran = cfg.don_hang[s], math.floor(cfg.don_hang[s] * (1 + cfg.cat_du))
        if not dat <= da_cat <= tran:
            loi.append(f"Size {s}: cắt {da_cat} áo, đơn cần {dat} (tối đa {tran})")
    for ma, met in da_dung.items():
        if met > cuon[ma].dai_m + SAI_SO_M:
            loi.append(f"Cuộn {ma}: lấy {met:.3f} m, chỉ còn {cuon[ma].dai_m:.3f} m")
    tong_ban = sum(nh["so_ban"] for nh in ds_nhom)
    if tong_ban > cfg.ban_toi_da:
        loi.append(f"Dùng {tong_ban} bàn, tối đa {cfg.ban_toi_da}")
    for khoa_tong, dung, sai_so in (
            ("tong_ao_dat", sum(cfg.don_hang.values()), 0), ("tong_ao_cat", sum(cat), 0), ("tong_so_ban", tong_ban, 0),
            ("tong_vai_m", sum(nh["vai_dung_m"] for nh in ds_nhom), SAI_SO_M),
            ("tong_dau_cay_du_m", sum(nh["dau_cay_du_m"] for nh in ds_nhom), SAI_SO_M),
            ("tong_chi_phi_dong", sum(nh["chi_phi_dong"] for nh in ds_nhom), 1.0)):
        if abs(ket_qua_da_cuon[khoa_tong] - dung) > sai_so:
            loi.append(f"{khoa_tong} = {ket_qua_da_cuon[khoa_tong]}, cộng các nhóm được {dung}")
    return loi
