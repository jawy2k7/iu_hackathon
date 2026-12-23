"""Lập kế hoạch cắt cho cả đơn: xếp rập bằng lõi C++ (`nest so-do`), chọn kế hoạch, kiểm lại rồi ghi kết quả.

Có OR-Tools thì chạy cách trộn cỡ (`Lap._chay_tron`):
1. Xếp nhanh vài khối ngắn của từng cỡ, để luôn có sẵn một kế hoạch dùng được.
2. Lặp: `tron_co.py` chọn kế hoạch rẻ nhất theo mô hình chiều dài, xếp thật các sơ đồ mới của nó, học lại, chọn lại.
3. Hơn nửa thời gian còn lại dành cho các sơ đồ của kế hoạch rẻ nhất: xếp mới xen kẽ với ép tiếp bản đang có.
Không có OR-Tools, hoặc cách trên không ra kế hoạch, thì dùng cách nối khối:
1. Xếp khít vài khối ngắn cho từng cỡ (mỗi khối một cỡ).
2. Chọn kế hoạch cho từng số lần cắt bằng `chon.py`; kế hoạch nào cần khối chưa xếp mà hứa hẹn thì xếp thêm khối đó.
3. Xếp liền cả những sơ đồ được chọn, kể cả của cách "mỗi cỡ cắt riêng" để so sánh cho công bằng; giữ bản ngắn hơn
   giữa xếp liền và nối khối.
4. Giờ còn lại: xếp lại khối tốn vải nhất với cách khởi đầu khác.
Mỗi sơ đồ đều qua `src.so_do.kiem_tra` (mã độc lập với lõi) trước khi được ghi ra.

Chạy: python -m ke_hoach.chay don.json thu_muc_ra      (don.json: thân POST /api/jobs trong API.md)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from ke_hoach import chon as C
from ke_hoach import ghep_ban as G
from ke_hoach import tron_co as T
from ke_hoach.don import LoiDon, dien_tich_bo, doc_don, tran_cat
from src.ghep_cpp import tim_hoac_build_cpp
from src.so_do import giai, kiem_tra

Vec = tuple[int, ...]
Xep = Callable[..., dict[str, Any] | None]  # (số bộ từng cỡ, giây, phần luồng, seed[, tiep=True: ép tiếp bản đang có])
TOI_THIEU = 3.0      # giây ít nhất cho một lần xếp
KHOI_DAI = 2600.0    # khối một cỡ dài hơn mức này thì để bước xếp liền lo
QUY_DOI_RIENG = 1000.0  # cách cắt riêng: một lần cắt tính như 1 m vải
BOT_IT_NHAT = 5e-4   # phương án thêm lần cắt phải bớt ít nhất 0,05% vải mới đáng hiện


def kieu_cot() -> str:
    """KH_COT: "0" tắt; "do" bài chủ chỉ trên cột đã xếp; giá trị khác thêm cột ghép. Muốn đổi mặc định chỉ sửa ở đây."""
    return os.environ.get("KH_COT") or "do"


def ghi_json(duong_dan: Path, du_lieu: Any) -> None:
    """Ghi rồi đổi tên, để người đọc không bao giờ thấy file dở dang."""
    tam = duong_dan.with_name(duong_dan.name + ".tam")
    tam.write_text(json.dumps(du_lieu, ensure_ascii=False), encoding="utf-8")
    for lan in range(20):
        try:
            os.replace(tam, duong_dan)
            return
        except PermissionError:  # Windows: file đích đang được đọc
            if lan == 19:
                raise
            time.sleep(0.05)


class Lap:
    """Trạng thái của một lần lập kế hoạch. `xep(số bộ từng cỡ, giây, phần luồng, seed)` trả về bản vẽ hoặc None."""

    def __init__(self, xep: Xep, Q: list[int], A: list[float], cd: dict[str, Any], quy: float,
                 bao: Callable[[str], None] = lambda s: None, tam: Callable[["Lap"], None] = lambda s: None,
                 dong_ho: Callable[[], float] = time.monotonic, luong: int = 0, tron: bool | None = None) -> None:
        self.xep, self.Q, self.A, self.cd, self.quy = xep, Q, A, cd, quy
        self.bao, self.tam, self.dong_ho = bao, tam, dong_ho
        self.t0 = dong_ho()
        self.S, self.K, self.D = len(Q), cd["max_lan_cat"], cd["dai_ban_mm"] - cd["dau_ban_mm"]
        self.tren = [tran_cat(q, cd) for q in Q]
        self.tran = [min(cd["max_bo"], t) for t in self.tren]
        self.so_do: dict[Vec, dict[str, Any]] = {}
        self.noi: list[dict[int, tuple[float, list[int]]]] = [{} for _ in Q]
        self.kho: list[C.KeHoach] = []       # mọi kế hoạch từng được chọn
        self.kho_rieng: list[C.KeHoach] = []
        self.luot_rieng = True
        self.luong, self.tron = luong, (T.co_san() and os.environ.get("KH_TRON") != "0") if tron is None else tron
        self.gia_cat = 1000.0 * cd.get("gia_cat_m", 8.0)  # mét vải bằng tiền một lần cắt
        self.da_thu: set[Vec] = set()
        self.cam: dict[Vec, float] = {}      # sơ đồ đã xếp mà dài quá bàn
        self.gio_manh = os.environ.get("KH_GIO", "0") != "0"  # chia giờ theo số mảnh
        self.da_giay: dict[Vec, float] = {}  # số giây đã xếp cho từng sơ đồ
        self.han = max(0.3, min(2.0, 0.012 * quy)) * (1 if self.S <= 5 else 2)
        self.cot = kieu_cot() != "0"  # bài chủ tuyến tính trên các sơ đồ đã xếp và cột ghép
        self.bo_cot = 0                        # số lần bài chủ cột cho kế hoạch rẻ hơn
        self.cho_ep: set[Vec] = set()          # sơ đồ ghép chưa được ép lần nào
        self.dat_ghep: Callable[[Vec, list[Vec]], None] = lambda v, phan: None  # ghi bản thô để ép tiếp

    # ------------------------------------------------------------ tiện ích
    def con(self) -> float:
        """Số giây còn lại."""
        return self.quy - (self.dong_ho() - self.t0)

    def so_manh(self, v: Vec) -> int:
        """Số mảnh của sơ đồ v (thiếu `manh_bo` thì coi mỗi bộ một mảnh). Ví dụ: 7 và 15 mảnh một bộ, (2, 1) -> 29."""
        return sum(n * m for n, m in zip(v, self.cd.get("manh_bo") or [1] * self.S))

    def he_so_manh(self, v: Vec) -> float:
        """KH_GIO: sơ đồ nhiều mảnh được thêm giờ, ít mảnh bớt giờ; tắt thì luôn là 1."""
        return min(1.8, max(0.7, math.sqrt(self.so_manh(v) / 150))) if self.gio_manh else 1.0

    def vec(self, s: int, n: int) -> Vec:
        return tuple(n if i == s else 0 for i in range(self.S))

    def nhan(self, v: Vec, k: dict[str, Any] | None) -> bool:
        if k and k["length"] <= self.D and (v not in self.so_do or k["length"] < self.so_do[v]["length"]):
            self.so_do[v] = k
            return True
        return False

    def tinh_noi(self) -> None:
        """Bảng chiều dài nối đuôi của từng cỡ, từ các khối đã xếp."""
        for s in range(self.S):
            d = {v[s]: k["length"] for v, k in self.so_do.items() if v[s] and sum(v) == v[s]}
            self.noi[s] = C.noi_duoi(d, self.tran[s]) if d else {}

    def lan_cat(self, p: int) -> list[int]:
        return C.chia_lop(p, self.cd["max_lop"], self.cd["min_lop"], self.cd["lop_chan"]) or []

    def dai_noi(self, v: Vec) -> float:
        return sum(self.noi[s][n][0] + C.KHE if n in self.noi[s] else math.inf for s, n in enumerate(v) if n) - C.KHE

    def dai(self, v: Vec) -> float:
        return min(self.dai_noi(v), self.so_do[v]["length"] if v in self.so_do else math.inf)

    def khoi(self, v: Vec) -> list[Vec]:
        """Các khối nối đuôi thành sơ đồ v, theo cách ngắn nhất hiện có."""
        if v in self.so_do and self.so_do[v]["length"] <= self.dai_noi(v):
            return [v]
        return [self.vec(s, k) for s, n in enumerate(v) if n for k in self.noi[s][n][1]]

    def vai(self, kh: C.KeHoach) -> float:
        return sum(p * (self.dai(v) + self.cd["dau_ban_mm"]) for v, p in kh)

    def so_lan(self, kh: C.KeHoach) -> int:
        return sum(len(self.lan_cat(p)) for _, p in kh)

    # ------------------------------------------------------------ chọn kế hoạch
    def _chon(self, F: list[dict[int, float]], co: list[int], K: int) -> list[C.KeHoach]:
        cd = self.cd
        r = C.chon([F[s] for s in co], [self.Q[s] for s in co], [self.tren[s] for s in co], self.D, cd["max_lop"],
                   cd["dau_ban_mm"], K, cd["max_bo"], cd["min_lop"], cd["lop_chan"], self.han)
        ra: list[C.KeHoach] = []
        for x in r:
            if x:
                kh = [(tuple(dict(zip(co, v)).get(s, 0) for s in range(self.S)), p) for v, p in x[1]]
                if kh not in ra:
                    ra.append(kh)
        return ra

    def chon_lai(self) -> None:
        """Chọn lại kế hoạch từ các khối hiện có, thêm vào kho."""
        F = [{n: d for n, (d, _) in x.items()} for x in self.noi]
        self.kho += [k for k in self._chon(F, list(range(self.S)), self.K) if k not in self.kho]
        rieng: C.KeHoach = []
        for s in range(self.S):
            r = self._chon(F, [s], max(self.K, 4))
            if not r:
                return
            rieng += min(r, key=lambda k: self.vai(k) + QUY_DOI_RIENG * self.so_lan(k))
        if rieng not in self.kho_rieng:
            self.kho_rieng.append(rieng)

    def phuong_an(self) -> list[C.KeHoach]:
        """Các kế hoạch đáng xem: thêm lần cắt thì phải bớt vải."""
        ung = self.kho + [k for k in self.kho_rieng if self.so_lan(k) <= self.K]
        ra: list[C.KeHoach] = []
        for kh in sorted(ung, key=lambda k: (self.so_lan(k), self.vai(k))):
            if not ra or self.vai(kh) < self.vai(ra[-1]) * (1 - BOT_IT_NHAT):
                ra.append(kh)
        return ra

    def chi_phi(self, kh: C.KeHoach) -> float:
        """Vải cộng tiền cắt, tính bằng mm vải."""
        return self.vai(kh) + self.gia_cat * self.so_lan(kh)

    def re_nhat(self) -> C.KeHoach | None:
        """Kế hoạch rẻ nhất đang có."""
        return min(self.phuong_an(), key=self.chi_phi, default=None)

    def rieng(self) -> C.KeHoach | None:
        """Cách thường: mỗi cỡ một sơ đồ riêng."""
        return min(self.kho_rieng, key=lambda k: self.vai(k) + QUY_DOI_RIENG * self.so_lan(k), default=None)

    # ------------------------------------------------------------ các bước
    def ten(self, v: Vec) -> str:
        co = self.cd.get("ten_co") or [f"cỡ {i + 1}" for i in range(self.S)]
        return ", ".join(f"{n} {t}" for n, t in zip(v, co) if n)

    def _khoi_dau(self) -> None:
        W = self.cd["kho_mm"]
        viec: list[Vec] = []
        for s in range(self.S):
            n0, n1, n2 = (max(1, round(m * 0.78 * W / self.A[s])) for m in (700, 1300, 2000))
            # n0 và n0 + 1 để ghép được mọi số bộ đủ lớn; khối 1 bộ (xếp thưa) để số nào cũng ghép được
            viec += [self.vec(s, n) for n in sorted({min(self.tran[s], n) for n in (1, n0, n0 + 1, n1, n2)})]
        nho = [v for v in viec if sum(v) <= 1 + max(1, round(700 * 0.78 * W / min(self.A)))]
        if self.quy >= 100:  # lượt nhanh để có ngay một phương án tạm cho người dùng xem
            self._xep_nhieu(nho, 0.05 * self.quy, "Đang tìm nhanh một phương án đầu tiên", 1)
            self._chon_va_ghi()
            self._xep_nhieu(viec, 0.33 * self.quy, f"Đang xếp kỹ {len(viec)} khối nhỏ của từng cỡ", 2)
        else:
            if 0.8 * self.quy / len(viec) < 1.0:  # ít giờ, nhiều cỡ: chỉ giữ các khối bắt buộc
                viec = nho
            self._xep_nhieu(viec, 0.4 * self.quy, f"Đang xếp thử {len(viec)} khối nhỏ của từng cỡ", 1)
        self.da_thu |= set(viec)

    def _xep_nhieu(self, viec: list[Vec], giay: float, chu: str, seed: int) -> None:
        """Xếp nhiều khối, hai khối một lúc, tổng cộng khoảng `giay` giây."""
        self.bao(chu)
        nang = [sum(v) + 2 for v in viec]
        with ThreadPoolExecutor(2) as ex:
            kq = ex.map(lambda x: self.xep(x[0], 2 * giay * x[1] / sum(nang), 0.5, seed), list(zip(viec, nang)))
            for v, k in zip(viec, kq):
                self.nhan(v, k)
        self.tinh_noi()

    def _chon_va_ghi(self) -> None:
        if all(self.noi):
            self.chon_lai()
            if self.phuong_an():
                self.tam(self)

    def _them_khoi(self) -> bool:
        """Xếp thêm khối chưa có mà kế hoạch theo ước lượng muốn dùng. False nếu không còn khối nào đáng thử."""
        W = self.cd["kho_mm"]
        that = [{n: d for n, (d, _) in x.items()} for x in self.noi]
        F = []
        for s in range(self.S):
            mau = {v[s]: k["length"] for v, k in self.so_do.items() if v[s] and sum(v) == v[s]}
            g = C.uoc_luong(mau, self.A[s], W)
            F.append({**that[s], **{n: min(that[s].get(n, math.inf), g(n)) for n in range(1, self.tran[s] + 1)
                                    if self.vec(s, n) not in self.da_thu and g(n) <= min(KHOI_DAI, self.D)}})
        moi: dict[Vec, float] = {}
        for kh in self._chon(F, list(range(self.S)), self.K):
            for v, p in kh:
                for s, n in enumerate(v):
                    if n and F[s][n] < that[s].get(n, math.inf) - 1e-9:
                        moi[self.vec(s, n)] = moi.get(self.vec(s, n), 0) + p * n * self.A[s]
        if not moi:
            return False
        v = max(moi, key=moi.get)
        self.da_thu.add(v)
        self.bao(f"Đang xếp thử khối {self.ten(v)}")
        self.nhan(v, self.xep(v, max(TOI_THIEU, min(0.12, 0.05 * max(1.0, self._A(v) / (2000 * W * 0.78))) * self.quy), 1.0, 1))
        self.tinh_noi()
        return True

    def _A(self, v: Vec) -> float:
        return sum(n * a for n, a in zip(v, self.A))

    def _cai_thien(self, lan: dict[Vec, int]) -> None:
        """Một lần xếp thêm: ưu tiên xếp liền sơ đồ đang dùng, hết thì xếp lại khối tốn vải nhất."""
        rieng = self.rieng()
        ds = self.phuong_an() + ([rieng] if rieng else [])
        lien_chinh: dict[Vec, float] = {}
        lien_rieng: dict[Vec, float] = {}
        dung: dict[Vec, float] = {}
        for kh in ds:
            for v, p in kh:
                if v not in self.da_thu:
                    lien = lien_rieng if kh is rieng else lien_chinh
                    lien[v] = lien.get(v, 0.0) + p * self._A(v)
                for k in self.khoi(v):
                    dung[k] = dung.get(k, 0.0) + p * self.so_do[k]["length"]
        con = self.con()
        # xen kẽ hai bên để cách cắt riêng cũng được xếp kỹ như phương án của mình, so sánh mới công bằng
        self.luot_rieng = not self.luot_rieng
        lien = (lien_rieng or lien_chinh) if self.luot_rieng else (lien_chinh or lien_rieng)
        if lien:
            v = max(lien, key=lien.get)
            self.da_thu.add(v)
            self.bao(f"Đang xếp liền sơ đồ {self.ten(v)}")
            moi = self.nhan(v, self.xep(v, min(con, max(TOI_THIEU, min(0.35 * con, 0.13 * self.quy))), 1.0, 1))
        else:
            v = max(dung, key=lambda k: dung[k] / (1 + lan.get(k, 0)))
            lan[v] = lan.get(v, 0) + 1
            self.bao(f"Đang xếp lại {self.ten(v)} cho khít hơn")
            moi = self.nhan(v, self.xep(v, min(con, max(TOI_THIEU, min(0.4 * con, 0.13 * self.quy))), 1.0, 1 + lan[v]))
        if moi:
            if sum(n > 0 for n in v) == 1:  # khối một cỡ ngắn đi thì mọi sơ đồ có cỡ đó đều có thể đổi
                self.tinh_noi()
                self.chon_lai()
            self.tam(self)

    def _chon_cot(self) -> None:
        """KH_COT: chọn lại chính xác trên mọi sơ đồ đã xếp và các bản nối đuôi của chúng (chiều dài biết chắc)."""
        re = self.re_nhat()
        if not re:
            return
        bo = T.BoChon(self.Q, self.tren, self.cd, self.gia_cat, self.luong)
        giay = max(0.6, 0.017 * self.quy)
        do = {v: k["length"] for v, k in self.so_do.items()}
        do.update({v: self.dai(v) for v, _ in re})
        kh = bo.chon_cot(do, giay, goi_y=re)
        ten = self.cd.get("ten_co")
        goc = {v: k["length"] for v, k in self.so_do.items()}
        gh = T.cot_ghep(goc, self.cd["max_bo"], self.tren, self.A, self.D, C.KHE) if ten and kieu_cot() != "do" else {}  # "do": chỉ cột đã xếp, không ghép
        if gh:
            dau = kh if kh and bo.chi_phi(kh, do.__getitem__) < self.chi_phi(re) else re
            cot = T.loc_cot({**do, **{v: d for v, (d, _) in gh.items()}}, self.A, giu=[v for v, _ in dau])
            kh2 = bo.chon_cot(cot, giay, goi_y=dau)
            if kh2 and (not kh or bo.chi_phi(kh2, cot.__getitem__) < bo.chi_phi(kh, do.__getitem__)):
                kh = kh2
                for v, _ in kh:
                    if v in gh and gh[v][0] < self.dai(v):
                        phan = gh[v][1]
                        self.so_do[v] = {"length": gh[v][0], "placements": ghep(phan, self.so_do, ten)}
                        self.dat_ghep(v, phan)
                        self.cho_ep.add(v)
                        self.cam.pop(v, None)
                self.tinh_noi()
        if kh and all(self.dai(v) <= self.D for v, _ in kh) and self.chi_phi(kh) < self.chi_phi(re):
            self.bo_cot += 1
            self._them(kh)

    # ------------------------------------------------------------ cách trộn cỡ
    def _xep_moi(self, viec: list[Vec], giay: float) -> None:
        """Xếp nhanh các sơ đồ chưa có, hai sơ đồ một lúc. Dài quá bàn chút ít thì ép tiếp một lần rồi mới bỏ."""
        def lam(v: Vec) -> dict[str, Any] | None:
            nang = min(2.5, max(0.6, self._A(v) / (4000 * self.cd["kho_mm"]))) * self.he_so_manh(v)
            self.da_giay[v] = self.da_giay.get(v, 0.0) + giay * nang
            k = self.xep(v, giay * nang, 0.5, 1)
            if k and self.D < k["length"] <= 1.012 * self.D:
                k2 = self.xep(v, 2 * giay * nang, 0.5, 2, tiep=True)
                k = k2 if k2 and k2["length"] < k["length"] else k
            return k

        with ThreadPoolExecutor(2) as ex:
            for v, k in zip(viec, ex.map(lam, viec)):
                self.da_thu.add(v)
                if not self.nhan(v, k) and v not in self.so_do:
                    self.cam[v] = k["length"] if k else math.inf
        self.tinh_noi()

    def _vong_tron(self, den: float) -> None:
        """Chọn kế hoạch, xếp thật các sơ đồ mới, chọn lại; dừng khi không còn gì mới hoặc chỉ còn `den` giây."""
        bo = T.BoChon(self.Q, self.tren, self.cd, self.gia_cat, self.luong)
        giay_xep, giay_chon = max(1.2, 0.018 * self.quy), max(0.6, min(2.5, 0.009 * self.quy))
        dung, yen = [], 0
        he_so, dung_im, tot = 1.0, 0, math.inf
        for vong in range(200):
            if self.con() <= den or dung_im >= 3:
                break
            mau = {**self.so_do, **{v: {"length": d} for v, d in self.cam.items() if d < math.inf}}
            mh = T.MoHinhDai({v: k["length"] for v, k in mau.items()}, self.A, self.cd["kho_mm"])
            re = self.re_nhat()
            kh = bo.chon(mh, {v: k["length"] for v, k in self.so_do.items()}, set(self.cam),
                         giay_chon * (2 if vong == 0 or yen else 1), lac_quan=mh.lech * (0.6 if yen == 0 else 1.2), goi_y=re, uu_tien=dung)
            moi = [v for v, _ in kh or [] if v not in self.so_do]
            if not moi and yen >= 1 and re:  # mô hình hết ý: đo thử các sơ đồ hơn kém một bộ quanh kế hoạch đang có
                ke = self._lan_can(re, mh)
                if not ke:
                    break
                self.bao("Đang thử các sơ đồ hơn kém một bộ")
                self._xep_moi(ke, giay_xep)
                gia = self.chi_phi(re)
                dung_im = 0 if gia < tot * (1 - 1e-3) else dung_im + 1
                tot = min(tot, gia)
            elif not moi:
                yen += 1
            else:
                yen = 0
                self.bao(f"Đang thử kế hoạch thứ {vong + 1}: " + " + ".join(self.ten(v) for v, _ in kh)[:80])
                self._xep_moi(moi, giay_xep)
            if kh:
                dung = [v for v, _ in kh if v in self.so_do] + [v for v in dung if v not in dict(kh)]
                self._them(kh)
        self._phuong_an_khac(bo, den - 0.06 * self.quy, giay_xep, giay_chon)
        # chốt: chỉ chọn trong các sơ đồ đã có, mỗi số lần cắt một kế hoạch
        mh = T.MoHinhDai({v: k["length"] for v, k in self.so_do.items()}, self.A, self.cd["kho_mm"])
        re = self.re_nhat()
        if re:
            for K in {self.so_lan(re), self.so_lan(re) - 1} - {0}:
                kh = bo.chon(mh, {v: k["length"] for v, k in self.so_do.items()}, set(self.cam), giay_chon, K=K,
                             lac_quan=-0.03, uu_tien=dung, goi_y=re if K == self.so_lan(re) else None)
                if kh:
                    self._them(kh)

    def _lan_can(self, kh: C.KeHoach, mh: T.MoHinhDai, nhieu: int = 4) -> list[Vec]:
        """Các sơ đồ chưa đo, hơn kém một bộ (hoặc đổi một bộ sang cỡ khác) so với sơ đồ đang phí vải nhất của kế hoạch.

        Chiều dài thật có bậc thang (thêm một bộ có khi không dài thêm, có khi sang hẳn một cột mới), mô hình đường thẳng không thấy.
        """
        W = self.cd["kho_mm"]
        phu = max(self._A(v) / (W * k["length"]) for v, k in self.so_do.items())
        phi = sorted(kh, key=lambda x: -x[1] * (self.dai(x[0]) - self._A(x[0]) / (W * phu)))
        ra: list[Vec] = []
        for v, _ in phi[:3]:
            gan = []
            for s in range(self.S):
                for t in range(-1, self.S):  # t = -1: chỉ thêm hoặc bớt cỡ s
                    if t == s:
                        continue
                    for d in ((1, -1) if t < 0 else (1,)):
                        u = tuple(n + (d if i == s else -1 if i == t else 0) for i, n in enumerate(v))
                        if (u not in self.so_do and u not in self.cam and u not in gan and min(u) >= 0 and 0 < sum(u) <= self.cd["max_bo"]
                                and all(n <= c for n, c in zip(u, self.tren)) and mh(u) * (1 - mh.lech) <= self.D):
                            gan.append(u)
            gan.sort(key=lambda u: abs(sum(u) - sum(v)) == 0)  # thêm, bớt trước rồi mới tới đổi cỡ
            ra += [u for u in gan[:nhieu if not ra else 2] if u not in ra]
        return ra[:nhieu]

    def _phuong_an_khac(self, bo: T.BoChon, den: float, giay_xep: float, giay_chon: float) -> None:
        """Tìm thêm phương án bớt một lần cắt và thêm một lần cắt, để người dùng có cái mà chọn."""
        re = self.re_nhat()
        n = self.so_lan(re) if re else 0
        for K, gia in ((n - 1, None), (n + 1, 500.0)):
            if not 0 < K <= self.K:
                continue
            for _ in range(3):
                if self.con() <= den:
                    return
                mau = {**{v: k["length"] for v, k in self.so_do.items()}, **{v: d for v, d in self.cam.items() if d < math.inf}}
                mh = T.MoHinhDai(mau, self.A, self.cd["kho_mm"])
                kh = bo.chon(mh, {v: k["length"] for v, k in self.so_do.items()}, set(self.cam), giay_chon, K=K,
                             lac_quan=0.5 * mh.lech, gia_cat=gia)
                if not kh:
                    break
                moi = [v for v, _ in kh if v not in self.so_do]
                if moi:
                    self.bao(f"Đang thử phương án {K} lần cắt")
                    self._xep_moi(moi, giay_xep)
                self._them(kh)
                if not moi:
                    break

    def _them(self, kh: C.KeHoach) -> None:
        """Đưa kế hoạch vào kho nếu mọi sơ đồ đều có bản xếp hoặc nối được từ các khối."""
        if kh not in self.kho and all(self.dai(v) <= self.D for v, _ in kh):
            cu = self.re_nhat()
            self.kho.append(kh)
            if self.re_nhat() != cu:
                self.tam(self)

    def _ep(self, gio: dict[Vec, float], lan: dict[Vec, int], phan: dict[str, float]) -> None:
        """Dành một lượt xếp kỹ cho một sơ đồ: 78% thời gian cho kế hoạch rẻ nhất, còn lại cho các phương án khác."""
        re, rieng = self.re_nhat(), self.rieng() if self.S > 1 else None
        phu = (0.07, 0.03) if self.gio_manh else (0.12, 0.10)
        nhom = {"re": (1 - sum(phu), [re]), "khac": (phu[0], [k for k in self.phuong_an() if k != re]),
                "rieng": (phu[1], [rieng] if rieng else [])}
        co = {t: x for t, x in nhom.items() if x[1]}
        t = min(co, key=lambda t: phan.get(t, 0.0) / co[t][0])
        nang: dict[Vec, float] = {}
        for kh in co[t][1]:
            for v, p in kh:
                nang[v] = nang.get(v, 0.0) + p * self.dai(v)
        tong = sum(x ** 0.7 for x in nang.values())
        con = self.con()
        if self.gio_manh:
            # độ phí còn lại ~ T / (T + giây đã bỏ), T tỉ lệ căn số mảnh (đo trên 8 sơ đồ thật); lấy tốc độ giảm × vải
            def loi(u: Vec) -> float:
                T0 = 0.5 * math.sqrt(self.so_manh(u))
                return nang[u] * T0 / (T0 + self.da_giay.get(u, 0.0)) ** 2
            v = max(nang, key=loi)
        else:
            v = max(nang, key=lambda v: nang[v] ** 0.7 / (gio.get(v, 0.0) + 0.02 * self.quy))
        giay = min(con, max(TOI_THIEU, 0.014 * self.quy, 0.33 * con * co[t][0] * nang[v] ** 0.7 / tong * self.he_so_manh(v)))
        if con - giay < TOI_THIEU:
            giay = con
        n = lan.get(v, 0)
        tiep = (n % 2 == 1 or v in self.cho_ep) and v in self.so_do
        self.cho_ep.discard(v)
        self.bao(f"Đang {'ép tiếp' if tiep else 'xếp kỹ'} sơ đồ {self.ten(v)}")
        k = self.xep(v, giay, 1.0, 10 + n, **({"tiep": True} if tiep else {}))
        lan[v] = n + 1
        gio[v] = gio.get(v, 0.0) + giay
        self.da_giay[v] = self.da_giay.get(v, 0.0) + giay
        phan[t] = phan.get(t, 0.0) + giay
        self.da_thu.add(v)
        if self.nhan(v, k):
            if sum(n > 0 for n in v) == 1:
                self.tinh_noi()
            self.tam(self)

    def _chay_tron(self) -> bool:
        """Cách trộn cỡ. False nếu không ra kế hoạch nào."""
        W = self.cd["kho_mm"]
        viec = []
        for s in range(self.S):
            n0 = max(1, round(900 * 0.78 * W / self.A[s]))
            viec += [self.vec(s, n) for n in sorted({min(self.tran[s], n) for n in (1, n0, n0 + 1)})]
        self._xep_nhieu(viec, 0.10 * self.quy, "Đang tìm nhanh một phương án đầu tiên", 1)
        self.da_thu = set(viec)
        self._chon_va_ghi()
        self._vong_tron(float(os.environ.get("KH_DEN", 0.55)) * self.quy)  # KH_DEN: chỉ dùng khi đo thử
        if not self.phuong_an():
            return False
        gio: dict[Vec, float] = {}
        lan: dict[Vec, int] = {}
        phan: dict[str, float] = {}
        moc = [0.45 * self.quy, 0.25 * self.quy, 0.08 * self.quy] if self.cot else []
        while self.con() >= TOI_THIEU:
            if moc and self.con() <= moc[0]:
                moc.pop(0)
                self._chon_cot()
                continue
            self._ep(gio, lan, phan)
        if self.cot:  # chốt: các sơ đồ đã ngắn đi, chọn lại lần cuối
            self._chon_cot()
        return True

    def chay(self) -> bool:
        """Chạy đến hết giờ. False nếu không có kế hoạch nào thỏa giới hạn."""
        if self.tron and self._chay_tron():
            return True
        self._khoi_dau()
        if not all(self.noi):
            return False
        self._chon_va_ghi()
        while self.con() > 0.5 * self.quy and self._them_khoi():
            self._chon_va_ghi()
        if not self.phuong_an():  # giờ còn nhiều thì cho bộ chọn nghĩ lâu hơn một lần
            self.han = max(self.han, min(20.0, 0.5 * self.con()))
            self._chon_va_ghi()
        if not self.phuong_an():
            return False
        lan: dict[Vec, int] = {}
        while self.con() >= TOI_THIEU:
            self._cai_thien(lan)
        return True


def ghep(khoi: list[Vec], so_do: dict[Vec, dict[str, Any]], ten: list[str]) -> list[dict[str, Any]]:
    """Nối đuôi các khối thành một sơ đồ, đánh số bộ từ 1 riêng cho từng cỡ."""
    ra, x, dem = [], 0.0, dict.fromkeys(ten, 0)
    for v in khoi:
        for p in so_do[v]["placements"]:
            q = {"size": p["size"], "set_id": p["set_id"] + dem[p["size"]], "piece_id": p["piece_id"]}
            if "vertices" in p:
                q["vertices"] = [[a + x, b] for a, b in p["vertices"]]
            else:
                q["center"] = [p["center"][0] + x, p["center"][1]]
            ra.append(q)
        x += so_do[v]["length"] + C.KHE
        for t, n in zip(ten, v):
            dem[t] += n
    return ra


class Xuat:
    """Kiểm từng sơ đồ, ghi so-do/<mã>.json và ket_qua.json."""

    def __init__(self, don: dict[str, Any], ra: Path) -> None:
        self.don, self.ra = don, ra
        self.ten = [s["size"] for s in don["sizes"]]
        self.goc = {(s["size"], p["id"]): p for s in don["sizes"] for p in s["pieces"]}
        self.so_do: dict[Any, dict[str, Any] | None] = {}
        (ra / "so-do").mkdir(parents=True, exist_ok=True)

    def mot_so_do(self, lap: Lap, v: Vec) -> dict[str, Any] | None:
        khoi = lap.khoi(v)
        khoa = (v, tuple((k, round(lap.so_do[k]["length"], 6)) for k in khoi))
        if khoa in self.so_do:
            return self.so_do[khoa]
        cd = self.don["cai_dat"]
        dat = ghep(khoi, lap.so_do, self.ten)
        b = kiem_tra({"W": cd["kho_mm"], "huong": cd["huong"],
                      "sizes": [{**s, "sets": n} for s, n in zip(self.don["sizes"], v) if n]}, {"placements": dat})
        if not b["valid"] or b["length"] > cd["dai_ban_mm"] - cd["dau_ban_mm"] + 1e-6:
            print(f"bỏ sơ đồ {v}: {b['errors'][:3]}", file=sys.stderr, flush=True)
            self.so_do[khoa] = None
            return None
        ma = f"s{len(self.so_do) + 1}"
        bo = {t: n for t, n in zip(self.ten, v) if n}
        manh = []
        for p in dat:
            m = {"co": p["size"], "bo": p["set_id"], "id": p["piece_id"], "nguoc": False}
            if "vertices" in p:
                a, d = self.goc[p["size"], p["piece_id"]]["vertices"], p["vertices"]
                m["nguoc"] = (a[1][0] - a[0][0]) * (d[1][0] - d[0][0]) + (a[1][1] - a[0][1]) * (d[1][1] - d[0][1]) < 0
                m["dinh"] = [[round(x, 9), round(y, 9)] for x, y in d]  # đủ chữ số để kiểm lại được khi sửa tay
            else:
                m["tam"], m["r"] = p["center"], self.goc[p["size"], p["piece_id"]]["radius"]
            manh.append(m)
        ghi_json(self.ra / "so-do" / f"{ma}.json", {"id": ma, "W": cd["kho_mm"], "dai_mm": b["length"], "bo": bo, "manh": manh})
        self.so_do[khoa] = {"id": ma, "bo": bo, "so_bo": sum(v), "dai_mm": b["length"], "do_phu": b["density"]}
        return self.so_do[khoa]

    def phuong_an(self, lap: Lap, kh: C.KeHoach, ma: str, nhan: list[str]) -> dict[str, Any] | None:
        cd, ds = self.don["cai_dat"], []
        for v, p in sorted(kh, key=lambda x: -x[1] * sum(x[0])):
            s = self.mot_so_do(lap, v)
            if s is None:
                return None
            ds.append({**s, "stt": len(ds) + 1, "dai_mm": round(s["dai_mm"], 1), "do_phu": round(s["do_phu"], 4), "tong_lop": p,
                       "lop_tung_lan": lap.lan_cat(p), "vai_m": round(p * (s["dai_mm"] + cd["dau_ban_mm"]) / 1000, 3)})
        cat = [sum(v[s] * p for v, p in kh) for s in range(lap.S)]
        if any(not q <= c <= t for q, c, t in zip(lap.Q, cat, lap.tren)):
            raise RuntimeError(f"kế hoạch sai số lượng: đặt {lap.Q}, cắt {cat}")
        vai = sum(x["vai_m"] for x in ds)
        return {"id": ma, "so_lan_cat": sum(len(x["lop_tung_lan"]) for x in ds), "tong_vai_m": round(vai, 3),
                "do_phu": round(sum(c * a for c, a in zip(cat, lap.A)) / (vai * 1000 * cd["kho_mm"]), 4), "nhan": nhan,
                "cat_du": {t: c - q for t, c, q in zip(self.ten, cat, lap.Q)}, "so_do": ds}

    def ghi(self, lap: Lap, tam: bool) -> dict[str, Any] | None:
        pa = [x for i, kh in enumerate(lap.phuong_an()) if (x := self.phuong_an(lap, kh, f"k{lap.so_lan(kh)}", []))]
        if not pa:
            return None
        pa[0]["nhan"].append("it_lan_cat")
        pa[-1]["nhan"].append("it_vai")
        kq: dict[str, Any] = {"phuong_an": pa, "cat_rieng": None, "ban_tam": tam}
        rieng = lap.rieng()
        r = self.phuong_an(lap, rieng, "rieng", ["cat_rieng"]) if rieng and lap.S > 1 else None
        if r:
            r["vuot_lan_cat"] = r["so_lan_cat"] > lap.K
            pa.append(r)
            kq["cat_rieng"] = "rieng"
        ghi_json(self.ra / "ket_qua.json", kq)
        return kq


def lap_ke_hoach(vao: Any, ra: Path, luong: int = 0) -> dict[str, Any]:
    """Đọc đơn, tính đến hết giờ, ghi vào `ra`. Ném LoiDon với câu cho người dùng nếu không làm được."""
    t0 = time.monotonic()
    ra.mkdir(parents=True, exist_ok=True)
    don = doc_don(vao)
    cd = don["cai_dat"]
    luong = luong or os.cpu_count() or 4
    bat_dau = {"buoc": "Đang chuẩn bị", "canh_bao": don["canh_bao"], "giay_toi_da": cd["giay"]}
    ghi_json(ra / "tien_do.json", bat_dau)
    nest = tim_hoac_build_cpp()
    if not nest:
        raise LoiDon("Chưa có lõi xếp rập. Chạy: sh solver_cpp/build.sh")
    Q = [s["sets"] for s in don["sizes"]]
    A = [dien_tich_bo(s["pieces"]) for s in don["sizes"]]
    W = cd["kho_mm"]
    hong: list[str] = []

    tho = tempfile.TemporaryDirectory(prefix="ke_hoach_")  # bản xếp thô ngắn nhất của từng sơ đồ, để ép tiếp
    ngan: dict[Vec, float] = {}

    # KH_GHEP (mặc định tắt): sơ đồ mới bắt đầu từ bản ghép các bản đã có (ghep_ban.py), chỉ khi bản ghép dài hơn
    # mức của sơ đồ khít nhất đã xếp không quá KH_GHEP (ví dụ 0.04 = 4%).
    nguong = float(os.environ.get("KH_GHEP") or 0)
    ban: dict[Vec, G.Ban] = {}  # bản thô ngắn nhất của từng sơ đồ, theo (cỡ, mảnh, ngược)
    giu_ban = nguong > 0 or kieu_cot() not in ("0", "do")  # "do" không ghép nên không cần giữ bản thô

    def dat_ghep(v: Vec, phan: list[Vec]) -> None:
        """KH_COT: ghi bản nối đuôi làm bản thô của sơ đồ v, để lượt xếp sau ép tiếp từ đó."""
        cu = Path(tho.name) / ("_".join(map(str, v)) + ".txt")
        if all(u in ban for u in phan):
            g = G.noi([ban[u] for u in phan])
            cu.write_text(G.viet(g, G.bang_loai(v, don["sizes"], cd["huong"])), encoding="utf-8")
            ban[v], ngan[v] = g, g[0]
        else:  # thiếu bản thô thì xếp từ đầu; bản cũ (dài hơn) không dùng nữa
            cu.unlink(missing_ok=True)

    def xuat_phat(v: Vec) -> G.Ban | None:
        co, phu = dict(ban), lambda u, d: sum(n * a for n, a in zip(u, A)) / (W * d)
        if not co or sum(v) < 3:
            return None
        g = G.ghep_tot_nhat(v, co, don["sizes"])
        return g if g and phu(v, g[0]) * (1 + nguong) >= max(phu(u, b[0]) for u, b in co.items()) else None

    def xep(v: Vec, giay: float, phan: float, seed: int, tiep: bool = False) -> dict[str, Any] | None:
        d = {"W": W, "huong": cd["huong"], "sizes": [{**s, "sets": n} for s, n in zip(don["sizes"], v) if n]}
        cu = Path(tho.name) / ("_".join(map(str, v)) + ".txt")
        moi = cu.with_suffix(f".{seed}.{tiep}")
        them = ["--save-best", str(moi)]

        def chay(them_nua: list[str]) -> dict[str, Any]:
            return giai(d, max(0.4, giay), max(1, int(luong * phan)), seed, them + them_nua, nest=nest)

        try:
            k = None
            loai = G.bang_loai(v, don["sizes"], cd["huong"]) if giu_ban else []
            if tiep and cu.exists():
                k = chay(["--load-start", str(cu)])
            elif nguong > 0 and v not in ngan:
                try:
                    g = xuat_phat(v)
                    if g:
                        dau = cu.with_suffix(".dau")
                        dau.write_text(G.viet(g, loai), encoding="utf-8")
                        k = chay(["--load-start", str(dau)])
                except Exception as e:  # xuất phát hỏng thì xếp từ đầu như cũ
                    print(f"khối {v} không ghép xuất phát được: {e}", file=sys.stderr, flush=True)
            k = k or chay([])
            if k["length"] < ngan.get(v, math.inf) and moi.exists():
                ngan[v] = k["length"]
                os.replace(moi, cu)
                if giu_ban:
                    ban[v] = G.doc(cu.read_text(encoding="utf-8"), loai)
            return k
        except Exception as e:  # một khối hỏng thì bỏ khối đó, các khối khác vẫn dùng được
            hong.append(str(e))
            print(f"khối {v} hỏng: {e}", file=sys.stderr, flush=True)
            return None

    xuat = Xuat(don, ra)
    quy = 0.96 * cd["giay"] - 2 - (time.monotonic() - t0)
    manh_bo = [sum(p["quantity"] for p in s["pieces"]) for s in don["sizes"]]
    lap = Lap(xep, Q, A, {**cd, "ten_co": xuat.ten, "manh_bo": manh_bo}, quy,
              bao=lambda s: ghi_json(ra / "tien_do.json", {**bat_dau, "buoc": s}), tam=lambda x: xuat.ghi(x, True), luong=luong)
    lap.dat_ghep = dat_ghep
    if not lap.chay():
        ly_do = "Rập không xếp được lên khổ vải và bàn này." if not all(lap.noi) else (
            "Không có kế hoạch nào thỏa các giới hạn. Hãy thử tăng số lần cắt tối đa, giảm số lớp tối thiểu, "
            "hoặc cho cắt dư vài phần trăm.")
        raise LoiDon(ly_do + (f" (Lõi báo: {hong[-1][:200]})" if hong and not all(lap.noi) else ""))
    kq = xuat.ghi(lap, False)
    if not kq:
        raise LoiDon("Các sơ đồ tìm được không qua được bước kiểm tra, nên không xuất kết quả.")
    ghi_json(ra / "tien_do.json", {**bat_dau, "buoc": "Xong", "giay": round(time.monotonic() - t0, 1)})
    return kq


def _theo_cha() -> None:
    """Máy chủ giữ đầu kia của stdin; nó tắt (kể cả bị giết) thì tự dừng cùng lõi xếp rập, không để tiến trình mồ côi."""
    while os.read(0, 4096):  # đọc thẳng: sys.stdin.buffer giữ khóa, làm Python hỏng lúc thoát
        pass
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(os.getpid())], capture_output=True)
    else:
        os.killpg(0, signal.SIGKILL)


def main() -> int:
    """Dòng lệnh; mã thoát 2 khi đơn sai hoặc không có kế hoạch."""
    ap = argparse.ArgumentParser(description="Lập kế hoạch cắt cho đơn nhiều cỡ")
    ap.add_argument("don")
    ap.add_argument("ra")
    ap.add_argument("--luong", type=int, default=0, help="số luồng, 0 = mọi nhân")
    ap.add_argument("--theo-cha", action="store_true", help="dừng khi stdin đóng (máy chủ dùng)")
    a = ap.parse_args()
    if a.theo_cha:
        threading.Thread(target=_theo_cha, daemon=True).start()
    for f in (sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    ra = Path(a.ra)
    try:
        kq = lap_ke_hoach(json.loads(Path(a.don).read_text(encoding="utf-8-sig")), ra, a.luong)
    except (LoiDon, json.JSONDecodeError) as e:
        ra.mkdir(parents=True, exist_ok=True)
        ghi_json(ra / "loi.json", {"loi": str(e)})
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    for p in kq["phuong_an"]:
        print(f"{p['id']:6s} {p['so_lan_cat']:2d} lần cắt  {p['tong_vai_m']:9.2f} m  phủ {100 * p['do_phu']:.1f}%  "
              + " + ".join("/".join(f"{n}{t}" for t, n in s["bo"].items()) + f" ×{s['tong_lop']}" for s in p["so_do"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
