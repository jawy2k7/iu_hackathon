"""Bước 6: chọn kế hoạch cắt bằng quy hoạch nguyên (CP-SAT của OR-Tools, Apache-2.0).

Mỗi tỷ lệ size r có hai ẩn: tổng số lớp (theo bước `buoc_lop`) và số bàn cắt.
Ràng buộc: mỗi size đủ số lượng và không vượt mức cắt dư; mỗi bàn <= lop_toi_da lớp; tổng bàn <= ban_toi_da.

Đơn nhiều size (`chon_ke_hoach_lon`): không liệt kê hết tỷ lệ được (10 size, tối đa 6 áo: `itertools.product`
phải duyệt 7^10 = 282 triệu bộ), nên chỉ sinh những tỷ lệ (cột) đáng xét:
1. Sinh cột: LP nới lỏng (GLOP) cho giá đối ngẫu từng size, bài toán cái túi tìm tỷ lệ có chi phí rút gọn âm.
2. Ghép bàn: LP được dùng số bàn lẻ nên các cột của nó thường không ghép nguyên được với vài bàn. Vì vậy thêm
   một mô hình CP-SAT chọn cùng lúc số lớp và tỷ lệ của từng bàn, để luôn có cột ghép thành kế hoạch thật.
3. Giải bài toán nguyên bằng `chon_ke_hoach` trên các cột đã sinh.
"""
from __future__ import annotations

import dataclasses
import heapq
import math
import time
from collections import defaultdict
from typing import Callable, Mapping, Sequence

from ortools.linear_solver import pywraplp
from ortools.sat.python import cp_model

from .cau_hinh import CauHinh
from .doc_rap import ChiTiet
from .ty_le import TyLe, dien_tich

UU_TIEN = ("re_nhat", "it_vai", "it_ban")
KeHoach = dict[TyLe, tuple[int, int]]  # {tỷ lệ: (tổng số lớp, số bàn)}


def chon_ke_hoach(chieu_dai: Mapping[TyLe, float], cfg: CauHinh, uu_tien: str = "re_nhat") -> KeHoach | None:
    """chieu_dai: {tỷ lệ: mm}. Trả về kế hoạch, hoặc None nếu không có kế hoạch nào thỏa ràng buộc.

    Ví dụ: đơn 20S + 20M. Sơ đồ (1,1) dài 1000 mm, sơ đồ (2,0) và (0,2) dài 900 mm.
    >>> cfg = CauHinh(don_hang={"S": 20, "M": 20})
    >>> dai = {(1, 1): 1000.0, (2, 0): 900.0, (0, 2): 900.0}
    >>> chon_ke_hoach(dai, cfg, "it_vai") == {(2, 0): (10, 1), (0, 2): (10, 1)}
    True
    >>> chon_ke_hoach(dai, cfg, "re_nhat")
    {(1, 1): (20, 1)}
    """
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải là một trong {UU_TIEN}")
    m = cp_model.CpModel()
    muc = cfg.lop_toi_da // cfg.buoc_lop
    lop = {r: m.new_int_var(0, muc * cfg.ban_toi_da, f"lop{r}") for r in chieu_dai}
    ban = {r: m.new_int_var(0, cfg.ban_toi_da, f"ban{r}") for r in chieu_dai}
    for k, s in enumerate(cfg.sizes):
        tong = sum(cfg.buoc_lop * r[k] * lop[r] for r in chieu_dai)
        m.add(tong >= cfg.don_hang[s])
        m.add(tong <= math.floor(cfg.don_hang[s] * (1 + cfg.cat_du)))
    for r in chieu_dai:
        m.add(lop[r] <= muc * ban[r])
        m.add(ban[r] <= lop[r])
    m.add(sum(ban.values()) <= cfg.ban_toi_da)

    vai = sum(round(cfg.buoc_lop * (d + cfg.dau_ban)) * lop[r] for r, d in chieu_dai.items())  # mm
    so_ban = sum(ban.values())
    m.minimize({"re_nhat": cfg.gia_vai * vai + 1000 * cfg.chi_phi_ban * so_ban,  # đơn vị: đồng/1000
                "it_vai": 1000 * vai + so_ban,
                "it_ban": 10**9 * so_ban + vai}[uu_tien])
    giai = cp_model.CpSolver()
    giai.parameters.max_time_in_seconds = cfg.giay_chon
    kq = giai.solve(m)
    if kq == cp_model.UNKNOWN:
        raise TimeoutError("Bộ giải hết giờ. Hãy tăng buoc_lop, cat_du hoặc giay_chon")
    if kq not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    return {r: (cfg.buoc_lop * giai.value(lop[r]), giai.value(ban[r])) for r in chieu_dai if giai.value(lop[r])}


VONG_SINH_COT = 25    # số vòng định giá tối đa
COT_MOI_VONG = 10     # số cột thêm tối đa mỗi vòng
GIAY_GHEP = 0.6       # tổng thời gian bước ghép bàn
GIAY_NGUYEN = 0.6     # thời gian giải bài toán nguyên trên các cột đã sinh


def _gioi_han(cfg: CauHinh) -> list[tuple[int, int]]:
    """[(số áo ít nhất, số áo nhiều nhất được cắt)] của từng size, cùng công thức với `chon_ke_hoach`."""
    return [(d, math.floor(d * (1 + cfg.cat_du))) for d in cfg.don_hang.values()]


def _tran_ao(cfg: CauHinh) -> list[int]:
    """Số áo tối đa của từng size trong một sơ đồ: một bàn ít nhất `buoc_lop` lớp nên nhiều hơn là cắt dư."""
    return [min(cfg.ao_toi_da, nhieu // cfg.buoc_lop) for _, nhieu in _gioi_han(cfg)]


def _he_so(cfg: CauHinh, uu_tien: str) -> tuple[int, int]:
    """(chi phí 1 mm vải, chi phí 1 bàn), cùng đơn vị với hàm mục tiêu của `chon_ke_hoach`."""
    return {"re_nhat": (cfg.gia_vai, 1000 * cfg.chi_phi_ban), "it_vai": (1000, 1), "it_ban": (1, 10**9)}[uu_tien]


def _chi_phi(kh: KeHoach, dai: Mapping[TyLe, float], cfg: CauHinh, uu_tien: str) -> float:
    """Chi phí của kế hoạch theo hàm mục tiêu `uu_tien`."""
    he_vai, he_ban = _he_so(cfg, uu_tien)
    return sum(he_vai * lop * (dai[r] + cfg.dau_ban) + he_ban * ban for r, (lop, ban) in kh.items())


def ty_le_can_bang(so_ao: int, cfg: CauHinh) -> TyLe:
    """Chia `so_ao` áo cho các size theo tỷ trọng đơn hàng (cách chia ghế Sainte-Laguë).

    >>> ty_le_can_bang(6, CauHinh(don_hang={"S": 100, "M": 250, "L": 200, "XL": 50}))
    (1, 3, 2, 0)
    """
    r, tran, don = [0] * len(cfg.sizes), _tran_ao(cfg), list(cfg.don_hang.values())
    for _ in range(so_ao):
        con = [k for k in range(len(r)) if r[k] < tran[k]]
        if not con:
            break
        r[max(con, key=lambda k: don[k] / (2 * r[k] + 1))] += 1
    return tuple(r)


def _dinh_gia(gia_ao: Sequence[float], dai_ao: Sequence[float], cfg: CauHinh, giu: int = 15) -> list[TyLe]:
    """Bài toán cái túi: các tỷ lệ có tổng `gia_ao` nhỏ nhất mà tổng `dai_ao` không quá dai_toi_da.

    Quy hoạch động theo (size, số áo). Mỗi ô giữ `giu` phương án rẻ nhất vì cột rẻ nhất có thể đã có sẵn.
    """
    o: dict[int, list[tuple[float, float, TyLe]]] = {0: [(0.0, 0.0, ())]}
    for gia, dai, tran in zip(gia_ao, dai_ao, _tran_ao(cfg)):
        moi = defaultdict(list)
        for n, ds in o.items():
            for g, d, r in ds:
                for x in range(min(tran, cfg.ao_toi_da - n) + 1):
                    if d + x * dai <= cfg.dai_toi_da:
                        moi[n + x].append((g + x * gia, d + x * dai, r + (x,)))
        o = {n: heapq.nsmallest(giu, ds) for n, ds in moi.items()}
    return [r for n, ds in o.items() if n for _, _, r in ds]


def _sinh_cot(dai: dict[TyLe, float], uoc: Callable[[TyLe], float], dai_ao: Sequence[float],
              dai_ao_loc: Sequence[float], cfg: CauHinh, uu_tien: str) -> None:
    """Sinh cột: thêm vào `dai` những tỷ lệ còn làm giảm được chi phí của LP nới lỏng."""
    he_vai, he_ban = _he_so(cfg, uu_tien)
    muc = cfg.lop_toi_da // cfg.buoc_lop
    # LP tính bằng mét vải. Chặn chi phí bàn để "it_ban" (10^9 mm mỗi bàn) không làm LP mất chính xác
    gia_ban = min(he_ban / he_vai / 1000, 1e4) / muc

    def chi_phi(d: float) -> float:
        """Chi phí của một bước lớp (buoc_lop lớp) với sơ đồ dài d mm."""
        return cfg.buoc_lop * (d + cfg.dau_ban) / 1000 + gia_ban

    lp = pywraplp.Solver.CreateSolver("GLOP")
    phat = 100 * chi_phi(cfg.dai_toi_da)  # phạt mỗi áo còn thiếu, để LP luôn có nghiệm
    rb_size = []
    for it, nhieu in _gioi_han(cfg):
        rb = lp.Constraint(it, nhieu)
        thieu = lp.NumVar(0, lp.infinity(), "")
        rb.SetCoefficient(thieu, 1)
        lp.Objective().SetCoefficient(thieu, phat)
        rb_size.append(rb)
    rb_ban = lp.Constraint(-lp.infinity(), cfg.ban_toi_da)
    lp.Objective().SetMinimization()

    da_them = 0
    for _ in range(VONG_SINH_COT):
        for r in list(dai)[da_them:]:
            lop = lp.NumVar(0, lp.infinity(), "")
            for rb, n in zip(rb_size, r):
                rb.SetCoefficient(lop, cfg.buoc_lop * n)
            rb_ban.SetCoefficient(lop, 1 / muc)
            lp.Objective().SetCoefficient(lop, chi_phi(dai[r]))
        da_them = len(dai)
        if lp.Solve() != lp.OPTIMAL:
            return
        pi, pi_ban = [rb.dual_value() for rb in rb_size], rb_ban.dual_value() / muc
        gia_ao = [cfg.buoc_lop * (d / 1000 - p) for d, p in zip(dai_ao, pi)]
        rut_gon = []
        for r in _dinh_gia(gia_ao, dai_ao_loc, cfg):
            if r not in dai and (d := uoc(r)) <= cfg.dai_toi_da:
                c = chi_phi(d) - cfg.buoc_lop * sum(n * p for n, p in zip(r, pi)) - pi_ban
                if c < -1e-4:
                    rut_gon.append((c, r, d))
        if not rut_gon:
            return
        dai.update((r, d) for _, r, d in heapq.nsmallest(COT_MOI_VONG, rut_gon))


def _ghep_ban(dai: Mapping[TyLe, float], cam: set[TyLe], dai_ao: Sequence[float], dai_ao_loc: Sequence[float],
              cfg: CauHinh, uu_tien: str, giay: float) -> tuple[KeHoach | None, bool]:
    """Chọn cùng lúc số lớp và tỷ lệ của từng bàn. Trả về (kế hoạch, đã chứng minh tối ưu hoặc vô nghiệm).

    Tỷ lệ chưa có trong `dai` tính chiều dài tuyến tính theo `dai_ao` (mm cho mỗi áo của từng size); tỷ lệ đã
    có thì bù phần chênh lệch để dùng đúng `dai[r]`. Ràng buộc chiều dài dùng cận dưới lạc quan `dai_ao_loc`
    để không cắt oan tỷ lệ khả thi. Tỷ lệ trong `cam` bị loại.
    """
    m = cp_model.CpModel()
    muc, tran = cfg.lop_toi_da // cfg.buoc_lop, _tran_ao(cfg)
    he_vai, he_ban = _he_so(cfg, uu_tien)
    mm = [round(cfg.buoc_lop * d) for d in dai_ao]
    mm_loc = [math.floor(cfg.buoc_lop * d) for d in dai_ao_loc]
    chenh = {r: round(cfg.buoc_lop * d) - sum(n * c for n, c in zip(r, mm)) for r, d in dai.items()}
    # Chỉ cần xét riêng tỷ lệ bị cấm và tỷ lệ có chênh lệch thật (không phải do làm tròn)
    rieng = [r for r in (*(r for r, c in chenh.items() if abs(c) > cfg.ao_toi_da), *cam)
             if all(n <= t for n, t in zip(r, tran))]

    vai, so_ban, cat, ban = 0, 0, [0] * len(tran), []
    for j in range(cfg.ban_toi_da):
        dung = m.new_bool_var(f"dung{j}")
        lop = m.new_int_var(0, muc, f"lop{j}")
        ao = [m.new_int_var(0, t, f"ao{j}_{k}") for k, t in enumerate(tran)]
        m.add(lop <= muc * dung)
        m.add(lop >= dung)
        m.add(sum(ao) <= cfg.ao_toi_da * dung)
        m.add(sum(ao) >= dung)
        m.add(sum(c * a for c, a in zip(mm_loc, ao)) <= math.floor(cfg.buoc_lop * cfg.dai_toi_da) + cfg.ao_toi_da)
        if ban:
            m.add(lop <= ban[-1][0])  # các bàn như nhau: xếp theo số lớp giảm dần để khỏi thử hoán vị
        ban.append((lop, ao))
        for k, a in enumerate(ao):
            tich = m.new_int_var(0, muc * tran[k], f"cat{j}_{k}")
            m.add_multiplication_equality(tich, [lop, a])
            cat[k] += tich
            vai += mm[k] * tich
        vai += round(cfg.buoc_lop * cfg.dau_ban) * lop
        so_ban += dung

        co: dict[tuple[int, int], cp_model.IntVar] = {}  # co[k, n]: bàn j có đúng n áo size k
        for r in rieng:
            for k, n in enumerate(r):
                if (k, n) not in co:
                    b = co[k, n] = m.new_bool_var("")
                    m.add(ao[k] == n).only_enforce_if(b)
                    m.add(ao[k] != n).only_enforce_if(~b)
            khac = [~co[k, n] for k, n in enumerate(r)]
            if r in cam:
                m.add_bool_or(khac)
                continue
            la_r = m.new_bool_var("")  # bàn j dùng đúng tỷ lệ r
            m.add_bool_or([la_r, *khac])
            for k, n in enumerate(r):
                m.add_implication(la_r, co[k, n])
            lop_r = m.new_int_var(0, muc, "")  # số lớp của bàn j nếu dùng tỷ lệ r, ngược lại là 0
            m.add(lop_r == lop).only_enforce_if(la_r)
            m.add(lop_r == 0).only_enforce_if(~la_r)
            vai += chenh[r] * lop_r
    for tong, (it, nhieu) in zip(cat, _gioi_han(cfg)):
        m.add(cfg.buoc_lop * tong >= it)
        m.add(cfg.buoc_lop * tong <= nhieu)
    m.minimize(he_vai * vai + he_ban * so_ban)

    giai = cp_model.CpSolver()
    giai.parameters.max_time_in_seconds = giay
    kq = giai.solve(m)
    if kq not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, kq == cp_model.INFEASIBLE
    kh: KeHoach = {}
    for lop, ao in ban:
        if giai.value(lop):
            r = tuple(giai.value(a) for a in ao)
            lop_cu, ban_cu = kh.get(r, (0, 0))
            kh[r] = (lop_cu + cfg.buoc_lop * giai.value(lop), ban_cu + 1)
    return kh, kq == cp_model.OPTIMAL


def chon_ke_hoach_lon(rap: Mapping[str, Sequence[ChiTiet]], dai_da_giac: Mapping[TyLe, float],
                      uoc_tinh_dai: Callable[[TyLe], float], cfg: CauHinh, uu_tien: str = "re_nhat",
                      ) -> tuple[KeHoach | None, list[TyLe]]:
    """Như `chon_ke_hoach` nhưng tự sinh tỷ lệ, dùng cho đơn nhiều size. Trả về (kế hoạch, các cột đã sinh).

    dai_da_giac: {tỷ lệ: mm} đã giác thật; dài quá dai_toi_da (kể cả inf) nghĩa là cấm dùng tỷ lệ đó.
    uoc_tinh_dai: hàm ước tính chiều dài (mm) của một tỷ lệ chưa giác.

    Ví dụ: 6 size, mỗi size 50 áo, mỗi áo dài 600 mm: rẻ nhất là một bàn 50 lớp, mỗi lớp đủ 6 size.
    >>> hinh = ((0.0, 0.0), (600.0, 0.0), (600.0, 1000.0), (0.0, 1000.0))
    >>> cfg = CauHinh(don_hang=dict.fromkeys("ABCDEF", 50))
    >>> chon_ke_hoach_lon({s: [ChiTiet("T", s, hinh, 1)] for s in "ABCDEF"}, {}, lambda r: 600.0 * sum(r), cfg)[0]
    {(1, 1, 1, 1, 1, 1): (50, 1)}
    """
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải là một trong {UU_TIEN}")
    dai = {r: d for r, d in dai_da_giac.items() if d <= cfg.dai_toi_da}
    cam = set(dai_da_giac) - set(dai)

    def uoc(r: TyLe) -> float:
        return math.inf if r in cam else float(uoc_tinh_dai(r))

    def them(r: TyLe) -> bool:
        """Đưa tỷ lệ r vào tập cột; nếu ước tính dài quá thì cấm luôn và trả về False."""
        if r not in dai:
            if (d := uoc(r)) <= cfg.dai_toi_da:
                dai[r] = d
            else:
                cam.add(r)
        return r in dai

    # Cột khởi tạo: mỗi size một mình (nhiều áo nhất còn vừa) và các tỷ lệ cân bằng theo đơn hàng
    don_vi = [tuple(int(i == k) for i in range(len(cfg.sizes))) for k in range(len(cfg.sizes))]
    for e, tran in zip(don_vi, _tran_ao(cfg)):
        any(them(tuple(n * v for v in e)) for n in range(tran, 0, -1))
    can_bang = [r for n in range(cfg.ao_toi_da, 0, -1) if any(r := ty_le_can_bang(n, cfg)) and them(r)]
    if not dai:
        return None, []
    # mm vải cho một áo mỗi size: `dai_ao` dùng cho hàm mục tiêu; `dai_ao_loc` là cận dưới lạc quan để không cắt oan
    moc = can_bang[0] if can_bang else next(iter(dai))
    dt_e = [dien_tich(rap, e, cfg) for e in don_vi]
    mm_moi_dt = dai[moc] / dien_tich(rap, moc, cfg)
    mm_moi_dt_min = min([d / dien_tich(rap, r, cfg) for r, d in dai.items()] + [1.0 / (cfg.kho_vai * 0.98)])
    dai_ao = [mm_moi_dt * dt for dt in dt_e]
    dai_ao_loc = [mm_moi_dt_min * dt for dt in dt_e]

    _sinh_cot(dai, uoc, dai_ao, dai_ao_loc, cfg, uu_tien)

    def lap_ghep_ban(ngan_sach: float) -> tuple[list[KeHoach], bool, bool]:
        """Lặp ghép bàn trong `ngan_sach` giây. Trả về (danh sách kế hoạch, chứng minh vô nghiệm, hết giờ)."""
        het_gio = time.perf_counter() + ngan_sach
        kq_ds: list[KeHoach] = []
        vo_ng = False
        het = False
        while (con := het_gio - time.perf_counter()) > 0.02:
            kh, xong = _ghep_ban(dai, cam, dai_ao, dai_ao_loc, cfg, uu_tien, con)
            if kh is None:
                vo_ng = xong and not kq_ds
                het = (not xong) and not kq_ds
                break
            moi = [r for r in kh if r not in dai]
            if all([them(r) for r in kh]):
                kq_ds.append(kh)
            if not moi:
                break
        return kq_ds, vo_ng, het

    ds_kh, vo_nghiem, _ = lap_ghep_ban(GIAY_GHEP)

    try:
        kh = chon_ke_hoach(dai, dataclasses.replace(cfg, giay_chon=min(cfg.giay_chon, GIAY_NGUYEN)), uu_tien)
        if kh is not None:
            ds_kh.append(kh)
    except TimeoutError:
        pass  # vẫn còn kế hoạch của bước ghép bàn
    if not ds_kh and not vo_nghiem:  # đơn khó: lặp ghép bàn với trọn ngân sách cfg.giay_chon
        them_ds, vo_nghiem, het = lap_ghep_ban(cfg.giay_chon)
        ds_kh.extend(them_ds)
        if not ds_kh and not vo_nghiem and het:
            raise TimeoutError("Bộ giải hết giờ. Hãy tăng buoc_lop, cat_du hoặc giay_chon")
    return min(ds_kh, key=lambda k: _chi_phi(k, dai, cfg, uu_tien), default=None), list(dai)
