"""Bước 10: ước tính hiệu suất (và chiều dài) của tỷ lệ chưa giác bằng hồi quy Ridge trên các sơ đồ đã giác.

Công thức cũ cho MỌI tỷ lệ chưa giác "hiệu suất tốt nhất + 1 điểm %", nên tỷ lệ chưa giác luôn trông rẻ hơn và
vòng lặp chạy tới hết lượt. Ở đây mỗi tỷ lệ có dự đoán riêng, cộng một biên lạc quan nhỏ dần khi dự đoán đã đúng.
"""
from __future__ import annotations

import math
from typing import Callable, Mapping, Sequence

import numpy as np

from .cau_hinh import CauHinh
from .doc_rap import ChiTiet
from .giac import SoDo
from .ty_le import TyLe, dien_tich

HamChieuDai = Callable[[Sequence[TyLe]], np.ndarray]  # nhiều tỷ lệ -> chiều dài ước tính (mm)


class UocTinhHieuSuat:
    """Hồi quy Ridge trên đặc trưng đã chuẩn hóa. `lam`: độ mạnh co hệ số về 0 (về hiệu suất trung bình)."""

    MAU_TOI_THIEU = 3

    def __init__(self, lam: float = 1.0) -> None:
        self.lam = lam

    def mo_hinh(self, rap: Mapping[str, Sequence[ChiTiet]], da_giac: Mapping[TyLe, SoDo], cfg: CauHinh,
                mau_kho_khac: Sequence[tuple[float, Mapping[TyLe, SoDo]]] = ()) -> HamChieuDai:
        """Khớp trên `da_giac` (bỏ sơ đồ không xếp vừa), trả về hàm ước tính chiều dài trên khổ `cfg.kho_vai`.

        `da_giac` phải giác đúng trên khổ `cfg.kho_vai`. Sơ đồ của khổ khác đưa vào `mau_kho_khac` dạng
        (khổ, {tỷ lệ: sơ đồ}): khi đó khổ vải thành một đặc trưng, nên khổ mới chưa có mẫu vẫn học được từ khổ
        đã giác mà không lẫn chiều dài. Để trống thì kết quả y như trước.
        """
        so_size = len(cfg.sizes)
        dt = np.array([dien_tich(rap, tuple(int(i == k) for i in range(so_size)), cfg) for k in range(so_size)])
        so_ct = np.array([sum(ct.so_luong for ct in rap[s]) for s in cfg.sizes])
        lon_nhat = int(dt.argmax())

        def dac_trung(ds: Sequence[TyLe], kho: float | np.ndarray = cfg.kho_vai) -> np.ndarray:
            r = np.asarray(ds, dtype=float)
            ao, chi_tiet, dt_r = r.sum(1), r @ so_ct, r @ dt
            cot = [ao, np.log1p(ao), (r > 0).sum(1), r[:, lon_nhat] / ao, chi_tiet,
                   dt_r / chi_tiet, dt_r / (kho * cfg.dai_toi_da)]
            return np.column_stack(cot + [np.broadcast_to(kho, ao.shape)] if mau_kho_khac else cot)

        co_kho = [(kho, sd) for kho, ds in ((cfg.kho_vai, da_giac), *mau_kho_khac) for sd in ds.values()
                  if math.isfinite(sd.dai) and sd.hieu_suat > 0]
        mau = [sd for _, sd in co_kho]
        tot_nhat = max((sd.hieu_suat for sd in mau), default=0.0)
        if len(mau) < self.MAU_TOI_THIEU:
            hs = min(0.96, max(0.50, tot_nhat + 0.01))
            return lambda ds: np.asarray(ds, dtype=float) @ dt / (cfg.kho_vai * hs)

        x = dac_trung([sd.ty_le for sd in mau], np.array([float(kho) for kho, _ in co_kho]))
        y = np.array([sd.hieu_suat for sd in mau])
        tam, do_lech = x.mean(0), x.std(0)
        do_lech = np.where(do_lech > 1e-9 * (1 + abs(tam)), do_lech, np.inf)  # đặc trưng không đổi: bỏ qua
        z = (x - tam) / do_lech
        nghich = np.linalg.solve(z.T @ z + self.lam * np.eye(z.shape[1]), z.T)
        he_so = nghich @ (y - y.mean())
        # Sai số bỏ-một-mẫu, tính thẳng từ ma trận mũ (không phải khớp lại từng lần)
        mu = 1 / len(y) + np.einsum("ij,ji->i", z, nghich)
        loo = (y - y.mean() - z @ he_so) / (1 - mu)
        bien = float(np.clip(0.6 * math.sqrt(float(np.mean(loo ** 2))), 0.002, 0.015))
        tran = min(0.98, tot_nhat + 0.01)  # không bao giờ lạc quan hơn công thức cũ

        def chieu_dai(ds: Sequence[TyLe]) -> np.ndarray:
            hs = y.mean() + (dac_trung(ds) - tam) / do_lech @ he_so + bien
            return np.asarray(ds, dtype=float) @ dt / (cfg.kho_vai * np.clip(hs, 0.50, tran))

        return chieu_dai

    def du_doan_chieu_dai(self, rap: Mapping[str, Sequence[ChiTiet]], ung_vien: Sequence[TyLe],
                          da_giac: Mapping[TyLe, SoDo], cfg: CauHinh,
                          mau_kho_khac: Sequence[tuple[float, Mapping[TyLe, SoDo]]] = ()) -> dict[TyLe, float]:
        """{tỷ lệ: chiều dài ước tính (mm)}; tỷ lệ đã giác thì trả chiều dài thật.

        >>> rap = {"S": [ChiTiet("A", "S", ((0.0, 0.0), (100.0, 0.0), (100.0, 50.0), (0.0, 50.0)), 2)]}
        >>> cfg = CauHinh(don_hang={"S": 10}, kho_vai=1000.0)
        >>> da = {(1,): SoDo((1,), 12.5, 0.80, ())}
        >>> {r: round(d, 3) for r, d in UocTinhHieuSuat().du_doan_chieu_dai(rap, [(1,), (2,)], da, cfg).items()}
        {(1,): 12.5, (2,): 24.691}
        """
        if not ung_vien:
            return {}
        dai = self.mo_hinh(rap, da_giac, cfg, mau_kho_khac)(ung_vien)
        return {r: da_giac[r].dai if r in da_giac else float(d) for r, d in zip(ung_vien, dai)}


BoUocTinh = UocTinhHieuSuat  # tên dùng trong hợp đồng giao diện PPJ Wave 1
