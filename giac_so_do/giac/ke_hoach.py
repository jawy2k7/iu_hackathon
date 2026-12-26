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
from typing import Any, Callable, Mapping, Sequence

from ortools.linear_solver import pywraplp
from ortools.sat.python import cp_model

from .cau_hinh import CauHinh, CuonVai
from .doc_rap import ChiTiet
from .giac import SoDo
from .ty_le import TyLe, dien_tich

UU_TIEN = ("re_nhat", "it_vai", "it_ban")
KeHoach = dict[TyLe, tuple[int, int]]  # {tỷ lệ: (tổng số lớp, số bàn)}


def chon_ke_hoach(chieu_dai: Mapping[TyLe, float], cfg: CauHinh, uu_tien: str = "re_nhat",
                  khac: Sequence[KeHoach] = (), bot_so_do: bool = False) -> KeHoach | None:
    """chieu_dai: {tỷ lệ: mm}. Trả về kế hoạch, hoặc None nếu không có kế hoạch nào thỏa ràng buộc.

    `khac`: kế hoạch trả về phải dùng tập sơ đồ khác từng kế hoạch này; `bot_so_do` đòi chặt hơn, phải bỏ ít nhất một
    sơ đồ của mỗi kế hoạch đó chứ không chỉ thêm sơ đồ mới vào.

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
    if khac:
        dung = {r: m.new_bool_var(f"dung{r}") for r in chieu_dai}
        for r, d in dung.items():
            m.add(ban[r] >= d)
            m.add(ban[r] <= cfg.ban_toi_da * d)
        for kh in khac:
            m.add_bool_or([~d for r, d in dung.items() if r in kh] +
                          ([] if bot_so_do else [d for r, d in dung.items() if r not in kh]))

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


def cac_ke_hoach(chieu_dai: Mapping[TyLe, float], cfg: CauHinh, dau: KeHoach, so: int = 4) -> list[KeHoach]:
    """Tối đa `so` kế hoạch khác nhau ghép từ các sơ đồ đã giác, gồm cả `dau`, ít vải nhất đứng đầu; vải
    chênh nhau dưới 1 cm thì coi như bằng, ít bàn hơn đứng trước.

    Xen kẽ kế hoạch ít vải kế tiếp và kế hoạch ít bàn nhất để người dùng có cái mà cân nhắc. Không đủ thì mới nhận kế
    hoạch chỉ thêm sơ đồ, rồi mới cho dùng nhiều bàn hơn `cfg.ban_toi_da`.

    >>> cfg = CauHinh(don_hang={"S": 20, "M": 20}, lop_toi_da=20, buoc_lop=1, dau_ban=0.0)
    >>> dai = {(1, 1): 1000.0, (2, 0): 990.0, (0, 2): 990.0, (1, 0): 600.0, (0, 1): 600.0}
    >>> for kh in cac_ke_hoach(dai, cfg, {(2, 0): (10, 1), (0, 2): (10, 1)}, 3):
    ...     print(kh)
    {(2, 0): (10, 1), (0, 2): (10, 1)}
    {(1, 1): (20, 1)}
    {(2, 0): (10, 1), (0, 1): (20, 1)}
    """
    cfg = dataclasses.replace(cfg, giay_chon=min(cfg.giay_chon, 2.0))
    # Đủ bàn để trải riêng từng cỡ, cộng cho mỗi sơ đồ một bàn
    nhieu_ban = dataclasses.replace(cfg, ban_toi_da=max(cfg.ban_toi_da, sum(
        math.ceil(n / cfg.lop_toi_da) for n in cfg.don_hang.values()) + len(chieu_dai)))
    ds = [dau]
    for c, bot in ((cfg, True), (cfg, False), (nhieu_ban, False)):
        for uu_tien in ("it_vai", "it_ban", "it_vai"):
            if len(ds) >= so:
                break
            try:
                kh = chon_ke_hoach(chieu_dai, c, uu_tien, khac=ds, bot_so_do=bot)
            except TimeoutError:
                break
            if kh is None:
                break
            ds.append(kh)
    return sorted(ds, key=lambda kh: (round(sum(lop * (chieu_dai[r] + cfg.dau_ban) for r, (lop, _) in kh.items()) / 10),
                                      sum(ban for _, ban in kh.values())))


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


def _thang_pha_hoa(he_vai: int, he_ban: int, max_moi: int) -> int:
    """Hệ số nhân mục tiêu gốc để phạt phá hòa `sum(dung_moi)` (<= max_moi) không bao giờ lấn át `vai`/`so_ban`."""
    if max_moi <= 0:
        return 1
    buoc_nho = math.gcd(he_vai, he_ban) or 1
    can = max_moi + 1
    return 1 if buoc_nho >= can else math.ceil(can / buoc_nho)


def _chon_tu_cot(chieu_dai: Mapping[TyLe, float], cot_cu: set[TyLe], so_moi_toi_da: int | None,
                 cfg: CauHinh, uu_tien: str) -> KeHoach | None:
    """Như `chon_ke_hoach`, nhưng giới hạn số tỷ lệ MỚI (ngoài `cot_cu`) không vượt `so_moi_toi_da`."""
    if so_moi_toi_da is None:
        return chon_ke_hoach(chieu_dai, cfg, uu_tien)
    if so_moi_toi_da <= 0:
        cu = {r: d for r, d in chieu_dai.items() if r in cot_cu}
        return chon_ke_hoach(cu, cfg, uu_tien) if cu else None
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải là một trong {UU_TIEN}")
    m = cp_model.CpModel()
    muc = cfg.lop_toi_da // cfg.buoc_lop
    lop = {r: m.new_int_var(0, muc * cfg.ban_toi_da, f"lop{r}") for r in chieu_dai}
    ban = {r: m.new_int_var(0, cfg.ban_toi_da, f"ban{r}") for r in chieu_dai}
    dung_moi: dict[TyLe, cp_model.IntVar] = {}
    for k, s in enumerate(cfg.sizes):
        tong = sum(cfg.buoc_lop * r[k] * lop[r] for r in chieu_dai)
        m.add(tong >= cfg.don_hang[s])
        m.add(tong <= math.floor(cfg.don_hang[s] * (1 + cfg.cat_du)))
    for r in chieu_dai:
        m.add(lop[r] <= muc * ban[r])
        m.add(ban[r] <= lop[r])
        if r not in cot_cu:
            dm = dung_moi[r] = m.new_bool_var(f"moi{r}")
            m.add(ban[r] <= cfg.ban_toi_da * dm)
            m.add(ban[r] >= dm)
    m.add(sum(ban.values()) <= cfg.ban_toi_da)
    if dung_moi:
        m.add(sum(dung_moi.values()) <= so_moi_toi_da)

    he_vai, he_ban = _he_so(cfg, uu_tien)
    vai = sum(round(cfg.buoc_lop * (d + cfg.dau_ban)) * lop[r] for r, d in chieu_dai.items())
    so_ban = sum(ban.values())
    # Phạt phá hòa thuần từ điển theo số sơ đồ mới: tổng phạt luôn < 1 đơn vị mục tiêu gốc ở mọi chế độ
    max_moi = min(len(dung_moi), so_moi_toi_da, cfg.ban_toi_da)
    thang = _thang_pha_hoa(he_vai, he_ban, max_moi)
    phat_moi = sum(dung_moi.values()) if dung_moi else 0
    m.minimize(thang * (he_vai * vai + he_ban * so_ban) + phat_moi)
    giai = cp_model.CpSolver()
    giai.parameters.max_time_in_seconds = cfg.giay_chon
    kq = giai.solve(m)
    if kq == cp_model.UNKNOWN:
        raise TimeoutError("Bộ giải hết giờ. Hãy tăng buoc_lop, cat_du hoặc giay_chon")
    if kq not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    return {r: (cfg.buoc_lop * giai.value(lop[r]), giai.value(ban[r])) for r in chieu_dai if giai.value(lop[r])}


def _ghep_ban(dai: Mapping[TyLe, float], cam: set[TyLe], dai_ao: Sequence[float], dai_ao_loc: Sequence[float],
              cfg: CauHinh, uu_tien: str, giay: float, *,
              cot_cu: Mapping[TyLe, float] | None = None,
              so_khe: int | None = None) -> tuple[KeHoach | None, bool]:
    """Chọn kế hoạch theo mô hình khe sơ đồ (marker-slot): tái dùng `cot_cu` cộng tối đa `so_khe` khe mới.

    Mỗi khe mới đại diện cho một tỷ lệ sơ đồ có thể dùng lặp lại trên nhiều bàn cắt (`ban_j`, `lop_j`),
    giúp giảm mạnh số ràng buộc nhân phi tuyến khi `ban_toi_da` lớn. Tỷ lệ trong `cam` bị loại; tỷ lệ trong
    `cot_cu` được mô hình hóa tuyến tính với đúng chiều dài đã giác và không được chọn lại ở khe mới.
    Trả về (kế hoạch, đã chứng minh tối ưu hoặc vô nghiệm).
    """
    m = cp_model.CpModel()
    muc = cfg.lop_toi_da // cfg.buoc_lop
    gioi_han = _gioi_han(cfg)
    tran = _tran_ao(cfg)
    he_vai, he_ban = _he_so(cfg, uu_tien)
    mm = [round(cfg.buoc_lop * d) for d in dai_ao]
    mm_loc = [math.floor(cfg.buoc_lop * d) for d in dai_ao_loc]
    dau_ban_buoc = round(cfg.buoc_lop * cfg.dau_ban)
    dai_loc_max = math.floor(cfg.buoc_lop * cfg.dai_toi_da) + cfg.ao_toi_da
    max_lop_don = max((nhieu // cfg.buoc_lop for _, nhieu in gioi_han), default=0)

    cot_da_giac: dict[TyLe, float] = dict(cot_cu) if cot_cu else {}
    so_khe_dung = cfg.ban_toi_da if so_khe is None else max(0, min(cfg.ban_toi_da, so_khe))
    # Khi không có cột cũ và đủ khe cho mỗi bàn riêng lẻ, mỗi khe chỉ cần tối đa 1 bàn (miền nhỏ -> chứng minh nhanh)
    mot_ban_moi_khe = (so_khe_dung == cfg.ban_toi_da) and not cot_da_giac
    ban_slot_max = 1 if mot_ban_moi_khe else min(cfg.ban_toi_da, max_lop_don)
    lop_slot_max = min(muc * ban_slot_max, max_lop_don)

    vai: cp_model.LinearExprT = 0
    so_ban: cp_model.LinearExprT = 0
    so_khe_moi: cp_model.LinearExprT = 0
    cat: list[cp_model.LinearExprT] = [0] * len(tran)

    # 1. Các cột đã giác hợp lệ: biến tuyến tính hoàn toàn, dùng đúng chiều dài thật
    ban_cu_vars: list[tuple[TyLe, cp_model.IntVar, cp_model.IntVar]] = []
    for idx, (r, d) in enumerate(cot_da_giac.items()):
        lop_r_max = min(
            [muc * cfg.ban_toi_da]
            + [(nhieu // cfg.buoc_lop) // n for (_, nhieu), n in zip(gioi_han, r) if n > 0]
        )
        if lop_r_max <= 0:
            continue
        ban_r_max = min(cfg.ban_toi_da, lop_r_max)
        lop_r = m.new_int_var(0, lop_r_max, f"lop_cu{idx}")
        ban_r = m.new_int_var(0, ban_r_max, f"ban_cu{idx}")
        m.add(lop_r <= muc * ban_r)
        m.add(ban_r <= lop_r)
        for k, n in enumerate(r):
            if n:
                cat[k] += n * lop_r
        vai += round(cfg.buoc_lop * (d + cfg.dau_ban)) * lop_r
        so_ban += ban_r
        ban_cu_vars.append((r, lop_r, ban_r))

    # 2. Các khe sơ đồ mới: mỗi khe mang một tỷ lệ mới, dùng được cho nhiều bàn cắt
    bi_cam = list(dict.fromkeys(
        r for r in (*cam, *cot_da_giac)
        if any(r) and all(n <= t for n, t in zip(r, tran))
    ))
    # Khi ít bàn và không có cột cũ, giữ chỉnh chênh lệch cho cột ước tính phi tuyến (nếu số cột gọn)
    chenh_uoc: dict[TyLe, int] = {}
    if mot_ban_moi_khe and cfg.ban_toi_da <= 6:
        for r, d in dai.items():
            if r not in cam and r not in cot_da_giac and any(r) and all(n <= t for n, t in zip(r, tran)):
                c = round(cfg.buoc_lop * d) - sum(n * cm for n, cm in zip(r, mm))
                if abs(c) > cfg.ao_toi_da:
                    chenh_uoc[r] = c
    rieng_uoc = list(chenh_uoc)

    khe: list[tuple[cp_model.IntVar, cp_model.IntVar, cp_model.IntVar, list[cp_model.IntVar]]] = []
    if ban_slot_max > 0 and lop_slot_max > 0:
        for j in range(so_khe_dung):
            dung = m.new_bool_var(f"dung{j}")
            if mot_ban_moi_khe:
                ban_j = dung
            else:
                ban_j = m.new_int_var(0, ban_slot_max, f"ban{j}")
                m.add(ban_j <= ban_slot_max * dung)
                m.add(ban_j >= dung)
            lop_j = m.new_int_var(0, lop_slot_max, f"lop{j}")
            ao = [m.new_int_var(0, t, f"ao{j}_{k}") for k, t in enumerate(tran)]
            m.add(lop_j <= muc * ban_j)
            m.add(ban_j <= lop_j)
            m.add(sum(ao) <= cfg.ao_toi_da * dung)
            m.add(sum(ao) >= dung)
            m.add(sum(c * a for c, a in zip(mm_loc, ao)) <= dai_loc_max)
            if khe:
                m.add(dung <= khe[-1][0])
                m.add(lop_j <= khe[-1][2])  # phá đối xứng giữa các khe như nhau
            khe.append((dung, ban_j, lop_j, ao))

            tich_ds = []
            for k, a in enumerate(ao):
                t_max = min(lop_slot_max * tran[k], gioi_han[k][1] // cfg.buoc_lop)
                tich = m.new_int_var(0, t_max, f"cat{j}_{k}")
                m.add_multiplication_equality(tich, [lop_j, a])
                tich_ds.append(tich)
                cat[k] += tich
                vai += mm[k] * tich
            # Cắt tuyến tính RLT siết chặt nới lỏng LP của tích lop_j * ao
            m.add(sum(tich_ds) <= cfg.ao_toi_da * lop_j)
            m.add(sum(tich_ds) >= lop_j)
            m.add(sum(c * t for c, t in zip(mm_loc, tich_ds)) <= dai_loc_max * lop_j)

            vai += dau_ban_buoc * lop_j
            so_ban += ban_j
            so_khe_moi += dung

            if bi_cam or rieng_uoc:
                co: dict[tuple[int, int], cp_model.IntVar] = {}
                for r in (*bi_cam, *rieng_uoc):
                    for k, n in enumerate(r):
                        if (k, n) not in co:
                            b = co[k, n] = m.new_bool_var("")
                            m.add(ao[k] == n).only_enforce_if(b)
                            m.add(ao[k] != n).only_enforce_if(~b)
                    khac = [~co[k, n] for k, n in enumerate(r)]
                    if r not in chenh_uoc:
                        m.add_bool_or(khac)
                        continue
                    la_r = m.new_bool_var("")
                    m.add_bool_or([la_r, *khac])
                    for k, n in enumerate(r):
                        m.add_implication(la_r, co[k, n])
                    lop_r_uoc = m.new_int_var(0, lop_slot_max, "")
                    m.add(lop_r_uoc == lop_j).only_enforce_if(la_r)
                    m.add(lop_r_uoc == 0).only_enforce_if(~la_r)
                    vai += chenh_uoc[r] * lop_r_uoc

    m.add(so_ban <= cfg.ban_toi_da)
    for tong, (it, nhieu) in zip(cat, gioi_han):
        m.add(cfg.buoc_lop * tong >= it)
        m.add(cfg.buoc_lop * tong <= nhieu)
    # Phạt phá hòa thuần từ điển theo số khe mới: không bao giờ lấn át `vai` hay `so_ban` ở mọi chế độ
    thang = _thang_pha_hoa(he_vai, he_ban, len(khe))
    m.minimize(thang * (he_vai * vai + he_ban * so_ban) + so_khe_moi)

    giai = cp_model.CpSolver()
    giai.parameters.max_time_in_seconds = giay
    kq = giai.solve(m)
    if kq not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None, kq == cp_model.INFEASIBLE
    kh: KeHoach = {}
    for r, lop_r, ban_r in ban_cu_vars:
        v_lop = giai.value(lop_r)
        if v_lop:
            lop_truoc, ban_truoc = kh.get(r, (0, 0))
            kh[r] = (lop_truoc + cfg.buoc_lop * v_lop, ban_truoc + giai.value(ban_r))
    for _, ban_j, lop_j, ao in khe:
        v_lop = giai.value(lop_j)
        if v_lop:
            r = tuple(giai.value(a) for a in ao)
            lop_truoc, ban_truoc = kh.get(r, (0, 0))
            kh[r] = (lop_truoc + cfg.buoc_lop * v_lop, ban_truoc + giai.value(ban_j))
    return kh, kq == cp_model.OPTIMAL


def _ds_so_khe(cfg: CauHinh, k_tran: int, co_cot_cu: bool) -> list[int]:
    """Lộ trình số khe sơ đồ mới: thử gọn trước để tránh bùng biến phi tuyến, mở rộng dần nếu vô nghiệm."""
    if k_tran <= 0:
        return [0]
    if cfg.ban_toi_da <= 6 and k_tran == cfg.ban_toi_da and not co_cot_cu:
        return [k_tran]
    if k_tran <= 5:
        return [k_tran]
    k_nho = min(k_tran, max(4, min(6, (len(cfg.sizes) + 1) // 2 + 1)))
    muc = [k_nho]
    if k_nho < k_tran:
        k_vua = min(k_tran, max(k_nho + 2, 8))
        if k_vua not in muc:
            muc.append(k_vua)
        if k_tran > 12 and 12 not in muc and 12 > k_vua:
            muc.append(12)
        if k_tran not in muc:
            muc.append(k_tran)
    return muc


def chon_ke_hoach_lon(rap: Mapping[str, Sequence[ChiTiet]], dai_da_giac: Mapping[TyLe, float],
                      uoc_tinh_dai: Callable[[TyLe], float], cfg: CauHinh, uu_tien: str = "re_nhat",
                      so_moi_toi_da: int | None = None,
                      ) -> tuple[KeHoach | None, list[TyLe]]:
    """Như `chon_ke_hoach` nhưng tự sinh tỷ lệ, dùng cho đơn nhiều size. Trả về (kế hoạch, các cột đã sinh).

    dai_da_giac: {tỷ lệ: mm} đã giác thật; dài quá dai_toi_da (kể cả inf) nghĩa là cấm dùng tỷ lệ đó.
    uoc_tinh_dai: hàm ước tính chiều dài (mm) của một tỷ lệ chưa giác.
    so_moi_toi_da: giới hạn số tỷ lệ MỚI (chưa có trong `dai_da_giac` hợp lệ) trong kế hoạch trả về.

    Ví dụ: 6 size, mỗi size 50 áo, mỗi áo dài 600 mm: rẻ nhất là một bàn 50 lớp, mỗi lớp đủ 6 size.
    >>> hinh = ((0.0, 0.0), (600.0, 0.0), (600.0, 1000.0), (0.0, 1000.0))
    >>> cfg = CauHinh(don_hang=dict.fromkeys("ABCDEF", 50))
    >>> chon_ke_hoach_lon({s: [ChiTiet("T", s, hinh, 1)] for s in "ABCDEF"}, {}, lambda r: 600.0 * sum(r), cfg)[0]
    {(1, 1, 1, 1, 1, 1): (50, 1)}
    """
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải là một trong {UU_TIEN}")
    cot_cu = {r: d for r, d in dai_da_giac.items() if d <= cfg.dai_toi_da}
    dai = dict(cot_cu)
    cam = set(dai_da_giac) - set(cot_cu)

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

    k_tran = cfg.ban_toi_da if so_moi_toi_da is None else max(0, min(cfg.ban_toi_da, so_moi_toi_da))
    ds_khe = _ds_so_khe(cfg, k_tran, bool(cot_cu))

    def lap_ghep_ban(ngan_sach: float) -> tuple[list[KeHoach], bool, bool]:
        """Lặp ghép bàn trong `ngan_sach` giây. Trả về (danh sách kế hoạch, chứng minh vô nghiệm, hết giờ)."""
        if k_tran <= 0:
            return [], True, False
        het_gio = time.perf_counter() + ngan_sach
        kq_ds: list[KeHoach] = []
        vo_ng = False
        het = False
        for idx, k_hien_tai in enumerate(ds_khe):
            con_tong = het_gio - time.perf_counter()
            if con_tong <= 0.02:
                het = not kq_ds
                break
            han_k = con_tong if idx == len(ds_khe) - 1 else max(0.05, con_tong / max(1, len(ds_khe) - idx))
            het_k = min(het_gio, time.perf_counter() + han_k)
            while (con := het_k - time.perf_counter()) > 0.02:
                kh, xong = _ghep_ban(
                    dai, cam, dai_ao, dai_ao_loc, cfg, uu_tien, con,
                    cot_cu=cot_cu, so_khe=k_hien_tai,
                )
                if kh is None:
                    if xong and k_hien_tai == k_tran:
                        vo_ng = not kq_ds
                    elif not xong:
                        het = not kq_ds
                    break
                moi = [r for r in kh if r not in dai]
                hop_le = all([them(r) for r in kh])
                if hop_le:
                    kq_ds.append(kh)
                    # Nếu mô hình có chỉnh chênh lệch ước tính và vừa thêm cột mới, lặp thêm một nhịp
                    if not (k_hien_tai == cfg.ban_toi_da and cfg.ban_toi_da <= 6 and not cot_cu and moi):
                        break
                elif not moi:
                    break
            if kq_ds or vo_ng:
                break
        if not kq_ds and not vo_ng:
            het = True
        return kq_ds, vo_ng, het

    ds_kh, vo_nghiem, _ = lap_ghep_ban(GIAY_GHEP)

    try:
        kh = _chon_tu_cot(
            dai, set(cot_cu), so_moi_toi_da,
            dataclasses.replace(cfg, giay_chon=min(cfg.giay_chon, GIAY_NGUYEN)), uu_tien,
        )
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


# --- PPJ Wave 1: nhiều khổ vải, nhiều lô màu, nhiều cuộn ---

DON_VI = 100          # 1 mm = 100 đơn vị nguyên trong các mô hình tính vải theo cuộn
GIAI_PHAN_BO = 3.0    # giới hạn công sức (thời gian tất định của CP-SAT) cho mỗi lượt phân bổ cuộn


def kho_lam_tron(kho_vai: float) -> float:
    """Khổ dùng để giác: làm tròn XUỐNG mm, để sơ đồ không bao giờ rộng hơn cuộn vải thật.

    >>> kho_lam_tron(1499.6), kho_lam_tron(1500.0)
    (1499.0, 1500.0)
    """
    return float(math.floor(kho_vai + 1e-6))


def _dai_lop(dai: float, cfg: CauHinh) -> int:
    """Vải của một lớp (sơ đồ + đầu bàn), làm tròn lên theo DON_VI để kế hoạch luôn trải được thật."""
    return max(1, math.ceil((dai + cfg.dau_ban) * DON_VI - 1e-6))


def _dai_cuon(dai_m: float) -> int:
    """Chiều dài vải trong kho theo DON_VI, làm tròn xuống."""
    return math.floor(dai_m * 1000 * DON_VI + 1e-6)


def chon_ke_hoach_da_kho(chieu_dai_theo_nhom: Mapping[str, Mapping[TyLe, float]],
                         ton_kho_m_theo_nhom: Mapping[str, float], cfg: CauHinh, uu_tien: str = "re_nhat",
                         gia_vai_theo_nhom: Mapping[str, float | None] | None = None, *,
                         cuon_m_theo_nhom: Mapping[str, Sequence[float]] | None = None,
                         ) -> dict[str, KeHoach] | None:
    """Chọn kế hoạch trên nhiều nhóm vải (khổ, lô màu, độ co). None nếu không có kế hoạch nào thỏa ràng buộc.

    Mỗi bàn thuộc đúng một nhóm, nên không bao giờ trộn khổ hay lô màu. Đơn hàng và số bàn tính chung cả PO,
    còn vải (kể cả đầu bàn) tính riêng theo tồn kho từng nhóm. Kết quả có đủ mọi nhóm; nhóm không dùng là {}.
    cuon_m_theo_nhom: chiều dài từng cuộn của nhóm cần ràng buộc chặt hơn: mỗi lớp phải nằm trọn trong một cuộn.

    Ví dụ: khổ rộng cho sơ đồ ngắn hơn nhưng chỉ còn đủ vải cho 10 lớp, phần còn lại sang khổ hẹp.
    >>> cfg = CauHinh(don_hang={"S": 20}, dau_ban=0.0)
    >>> dai = {"L1|1480": {(1,): 1100.0}, "L1|1520": {(1,): 1000.0}}
    >>> chon_ke_hoach_da_kho(dai, {"L1|1480": 50.0, "L1|1520": 15.0}, cfg, "it_vai")
    {'L1|1480': {(1,): (10, 1)}, 'L1|1520': {(1,): (10, 1)}}
    >>> chon_ke_hoach_da_kho(dai, {"L1|1480": 5.0, "L1|1520": 15.0}, cfg) is None
    True
    """
    if uu_tien not in UU_TIEN:
        raise ValueError(f"uu_tien phải là một trong {UU_TIEN}")
    dai = {(g, r): d for g, ds in chieu_dai_theo_nhom.items() for r, d in ds.items() if d <= cfg.dai_toi_da}
    m = cp_model.CpModel()
    muc = cfg.lop_toi_da // cfg.buoc_lop
    lop = {k: m.new_int_var(0, muc * cfg.ban_toi_da, f"lop{k}") for k in dai}
    ban = {k: m.new_int_var(0, cfg.ban_toi_da, f"ban{k}") for k in dai}
    for k, (it, nhieu) in enumerate(_gioi_han(cfg)):
        tong = sum(cfg.buoc_lop * r[k] * lop[g, r] for g, r in dai)
        m.add(tong >= it)
        m.add(tong <= nhieu)
    for k in dai:
        m.add(lop[k] <= muc * ban[k])
        m.add(ban[k] <= lop[k])
    m.add(sum(ban.values()) <= cfg.ban_toi_da)

    chi_phi = []
    for g in chieu_dai_theo_nhom:
        cot = [r for h, r in dai if h == g]
        m.add(sum(cfg.buoc_lop * _dai_lop(dai[g, r], cfg) * lop[g, r] for r in cot) <= _dai_cuon(ton_kho_m_theo_nhom[g]))
        if cuon_m_theo_nhom and g in cuon_m_theo_nhom:
            cuon = [_dai_cuon(c) for c in cuon_m_theo_nhom[g]]
            lop_tran = cfg.buoc_lop * muc * cfg.ban_toi_da
            x = {
                (r, c): m.new_int_var(0, min(lop_tran, suc // max(1, _dai_lop(dai[g, r], cfg))), "")
                for r in cot for c, suc in enumerate(cuon)
            }
            for r in cot:
                m.add(sum(x[r, c] for c in range(len(cuon))) == cfg.buoc_lop * lop[g, r])
            for c, suc in enumerate(cuon):
                m.add(sum(_dai_lop(dai[g, r], cfg) * x[r, c] for r in cot) <= suc)
        gia = (gia_vai_theo_nhom or {}).get(g)
        he_vai = {"re_nhat": round(cfg.gia_vai if gia is None else gia), "it_vai": 1000, "it_ban": 1}[uu_tien]
        chi_phi += [he_vai * round(cfg.buoc_lop * (dai[g, r] + cfg.dau_ban)) * lop[g, r] for r in cot]
    m.minimize(sum(chi_phi) + _he_so(cfg, uu_tien)[1] * sum(ban.values()))
    giai = cp_model.CpSolver()
    giai.parameters.max_time_in_seconds = cfg.giay_chon
    kq = giai.solve(m)
    if kq == cp_model.UNKNOWN:
        raise TimeoutError("Bộ giải hết giờ. Hãy tăng buoc_lop, cat_du hoặc giay_chon")
    if kq not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return None
    ra: dict[str, KeHoach] = {g: {} for g in chieu_dai_theo_nhom}
    for (g, r), bien in lop.items():
        if giai.value(bien):
            ra[g][r] = (cfg.buoc_lop * giai.value(bien), giai.value(ban[g, r]))
    return ra


def _phan_bo_tham(can: Sequence[tuple[int, int]], cuon: Sequence[int]) -> list[list[int]]:
    """Best-Fit Decreasing: lớp dài trước, mỗi lớp vào cuộn còn ít vải nhất mà vẫn đủ. Trả về lớp[sơ đồ][cuộn].

    >>> _phan_bo_tham([(40, 2), (30, 2)], [100, 80])
    [[0, 2], [2, 0]]
    """
    con = list(cuon)
    x = [[0] * len(cuon) for _ in can]
    for i in sorted(range(len(can)), key=lambda i: -can[i][0]):
        dai, so_lop = max(1, can[i][0]), can[i][1]
        while so_lop and (vua := [c for c in range(len(con)) if con[c] >= dai]):
            c = min(vua, key=lambda c: (con[c], c))
            n = min(so_lop, con[c] // dai)
            x[i][c] += n
            con[c] -= n * dai
            so_lop -= n
    return x


def _phan_bo_nguyen(can: Sequence[tuple[int, int]], cuon: Sequence[int], goi_y: list[list[int]]) -> list[list[int]]:
    """Cải thiện `goi_y` bằng CP-SAT: ít vải thiếu nhất, rồi ít đầu cây nhất, rồi mở ít cuộn nhất.

    `can` là [(dài một lớp, số lớp)]; mọi cuộn đều trải được ít nhất một lớp ngắn nhất.
    """
    ngan_nhat = min(max(1, d) for d, _ in can)
    m = cp_model.CpModel()
    x = [[m.new_int_var(0, min(n, suc // max(1, d)), "") for suc in cuon] for d, n in can]
    for (_, n), hang in zip(can, x):
        m.add(sum(hang) <= n)
    thieu = sum(d * n for d, n in can) - sum(d * v for (d, _), hang in zip(can, x) for v in hang)
    dau_cay, mo = [], []
    for c, suc in enumerate(cuon):
        con = suc - sum(d * hang[c] for (d, _), hang in zip(can, x))
        m.add(con >= 0)
        cut, dc, dung = m.new_bool_var(""), m.new_int_var(0, ngan_nhat, ""), m.new_bool_var("")
        m.add(con >= ngan_nhat * (1 - cut))  # phần còn lại không đủ một lớp ngắn nhất thì là đầu cây
        m.add(dc >= con - suc * (1 - cut))
        m.add(con >= suc * (1 - dung))
        dau_cay.append(dc)
        mo.append(dung)
    giai = cp_model.CpSolver()
    giai.parameters.num_workers = 1  # một luồng và giới hạn tất định: chạy lại ra đúng kết quả cũ
    giai.parameters.max_deterministic_time = GIAI_PHAN_BO
    for muc_tieu in (thieu, (len(cuon) + 1) * sum(dau_cay) + sum(mo)):
        m.clear_hints()
        for hang, gy in zip(x, goi_y):
            for v, n in zip(hang, gy):
                m.add_hint(v, n)
        thieu_goi_y = sum(d * (n - sum(gy)) for (d, n), gy in zip(can, goi_y))
        if muc_tieu is thieu and thieu_goi_y == 0:
            m.add(thieu == 0)
            continue
        m.minimize(muc_tieu)
        if giai.solve(m) in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            moi = [[giai.value(v) for v in hang] for hang in x]
            thieu_moi = sum(d * (n - sum(gy)) for (d, n), gy in zip(can, moi))
            if thieu_moi <= thieu_goi_y:
                goi_y, thieu_goi_y = moi, thieu_moi
        if muc_tieu is thieu:
            m.add(thieu <= thieu_goi_y)
    return goi_y


def phan_bo_cuon_vai(ke_hoach_nhom: KeHoach, da_giac_nhom: Mapping[TyLe, SoDo], cuon_nhom: Sequence[CuonVai],
                     cfg: CauHinh) -> dict[str, Any]:
    """Chia từng lớp vải của các bàn trong một nhóm vào từng cuộn, sao cho ít vải đầu cây nhất.

    Mỗi lớp trải trọn trong một cuộn, không nối. Đầu cây là phần còn lại của cuộn đã dùng mà ngắn hơn lớp ngắn nhất
    của nhóm; phần còn lại dài hơn vẫn là vải tồn dùng được nên không tính. Thiếu vải thì `du_ton_kho` = False,
    `thieu_m` là số mét của các lớp chưa có cuộn, và bàn thiếu ghi ít lớp hơn `lop`.
    """
    if len({(c.lo_mau, kho_lam_tron(c.kho_vai)) for c in cuon_nhom}) > 1:
        raise ValueError("cuon_nhom có nhiều lô màu hoặc nhiều khổ vải: phải phân bổ riêng từng nhóm")
    ds_r = list(ke_hoach_nhom)
    can = [(_dai_lop(da_giac_nhom[r].dai, cfg), ke_hoach_nhom[r][0]) for r in ds_r]
    ngan_nhat = min((d for d, _ in can), default=0)
    cuon = [c for c in cuon_nhom if can and _dai_cuon(c.dai_m) >= ngan_nhat]
    suc = [_dai_cuon(c.dai_m) for c in cuon]
    x = _phan_bo_tham(can, suc)
    if cuon:
        x = _phan_bo_nguyen(can, suc, x)

    phan_bo_ban = []
    con_m = [c.dai_m for c in cuon]
    vai_dung = thieu = 0.0
    for r, hang in zip(ds_r, x):
        tong_lop, so_ban = ke_hoach_nhom[r]
        dai_lop = da_giac_nhom[r].dai + cfg.dau_ban
        nguon = sorted(([n, c] for c, n in enumerate(hang) if n), reverse=True)  # cuộn góp nhiều lớp trải trước
        thieu += (tong_lop - sum(hang)) * dai_lop / 1000
        for b in range(so_ban):  # chia đều số bước lớp cho các bàn
            buoc = tong_lop // cfg.buoc_lop
            lop = cfg.buoc_lop * (buoc // so_ban + (b < buoc % so_ban))
            dung, con_thieu = [], lop
            while con_thieu and nguon:
                n = min(con_thieu, nguon[0][0])
                c = nguon[0][1]
                dung.append({"ma_cuon": cuon[c].ma_cuon, "so_lop": n, "dai_m": n * dai_lop / 1000})
                con_m[c] -= n * dai_lop / 1000
                con_thieu -= n
                nguon[0][0] -= n
                if not nguon[0][0]:
                    nguon.pop(0)
            vai_dung += sum(d["dai_m"] for d in dung)
            phan_bo_ban.append({"ty_le": r, "lop": lop, "dai_lop_mm": dai_lop, "cuon_su_dung": dung})
    dau_cay = sum(max(0.0, con) for c, con in enumerate(con_m)
                  if any(hang[c] for hang in x) and _dai_cuon(con) < ngan_nhat)
    return {"phan_bo_ban": phan_bo_ban, "vai_dung_m": vai_dung, "dau_cay_du_m": dau_cay,
            "du_ton_kho": thieu == 0.0, "thieu_m": thieu}
