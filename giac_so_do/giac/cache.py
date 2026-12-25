"""Bước 10: cache sơ đồ đã giác trên đĩa (SQLite, thư viện chuẩn).

Khóa gồm mọi thứ ảnh hưởng tới sơ đồ (rập, tỷ lệ, khổ vải, quy tắc vải, giây, seed) và KHÔNG gồm số lượng
đơn hàng: đổi đơn mà cùng rập thì dùng lại được hết.
Khóa không gồm phiên bản nest: dựng lại nest mạnh hơn thì nên xóa thư mục cache để giác lại.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from .cau_hinh import CauHinh
from .doc_rap import ChiTiet
from .giac import SoDo, ViTri
from .quy_tac import goc_cho_phep_chi_tiet
from .ty_le import TyLe

PHIEN_BAN = 1  # tăng khi đổi cách tính khóa hoặc cách lưu, để bản ghi cũ tự hết hiệu lực


def _truong_ppj(cfg: CauHinh) -> dict[str, Any]:
    """Các trường PPJ Wave 1 khác mặc định, ở dạng chuẩn (không phụ thuộc thứ tự khai báo).

    >>> _truong_ppj(CauHinh()), _truong_ppj(CauHinh(chu_ky_soc_x=30))
    ({}, {'chu_ky_soc_x': 30.0})
    """
    chuan = {
        "goc_chi_tiet": {ten: goc_cho_phep_chi_tiet(ten, cfg) for ten in sorted(cfg.goc_chi_tiet)},
        "chu_ky_soc_x": float(cfg.chu_ky_soc_x), "chu_ky_soc_y": float(cfg.chu_ky_soc_y),
        "nhom_canh_soc": sorted(sorted(n) for n in cfg.nhom_canh_soc),
        "vung_loi_vai": sorted([float(t) for t in v] for v in cfg.vung_loi_vai),
    }
    ra = {ten: gt for ten, gt in chuan.items() if gt}
    if cfg.dung_sai_soc != 1.0:
        ra["dung_sai_soc"] = float(cfg.dung_sai_soc)
    return ra


def tao_khoa(rap: Mapping[str, Sequence[ChiTiet]], ty_le: TyLe, cfg: CauHinh, giay: float | None = None) -> str:
    """Khóa SHA-256 của một lượt giác; `giay` mặc định là cfg.giay_moi_so_do.

    >>> a, b = CauHinh(don_hang={"S": 100}), CauHinh(don_hang={"S": 900})
    >>> rap = {"S": [ChiTiet("A", "S", ((0.0, 0.0), (9.0, 0.0), (9.0, 5.0)), 2)]}
    >>> tao_khoa(rap, (2,), a) == tao_khoa(rap, (2,), b)
    True
    >>> tao_khoa(rap, (2,), a) == tao_khoa(rap, (1,), a)
    False
    """
    # Không dời hình về gốc: (tx, ty) lưu trong cache tính theo đúng tọa độ gốc của rập
    chi_tiet = [[s, n, sorted([ct.ten, ct.so_luong, [[round(x, 6) + 0.0, round(y, 6) + 0.0] for x, y in ct.hinh]]
                              for ct in rap[s])]
                for s, n in zip(cfg.sizes, ty_le) if n]
    noi_dung = {
        "phien_ban": PHIEN_BAN, "ty_le": list(ty_le), "chi_tiet": chi_tiet,
        "vai": [float(v) for v in (cfg.kho_vai, cfg.dai_toi_da, cfg.bien_khe)],
        "quy_tac": [cfg.che_do_canh_soi, float(cfg.nghieng_toi_da), float(cfg.do_co_x), float(cfg.do_co_y),
                    sorted((k, float(v)) for k, v in cfg.khe_rieng.items()), sorted(cfg.nhom_ep_keo),
                    cfg.chong_lech_mau, cfg.ao_moi_doan],
        "giay": float(cfg.giay_moi_so_do if giay is None else giay), "seed": cfg.seed,
    }
    ppj = _truong_ppj(cfg)
    if ppj:  # mọi trường đều mặc định thì khóa y như trước, bản ghi cũ vẫn dùng được
        noi_dung["ppj"] = ppj
    if cfg.vung_loi_vai or cfg.nhom_canh_soc:
        noi_dung["wave"] = 2  # trước Wave 2 nest bỏ qua vùng lỗi / sọc: không dùng lại bản ghi cũ
    if cfg.nghieng_toi_da > 0 and cfg.che_do_canh_soi in ("hai_chieu", "mot_chieu", "cung_chieu_ao"):
        noi_dung["wave"] = 3  # trước Wave 3 các chế độ này bỏ qua độ nghiêng: không dùng lại bản ghi cũ
    if cfg.dong_co != "wave6":
        noi_dung["dong_co"] = cfg.dong_co
        noi_dung["loi_nfp"] = "96e7f9a"  # bản lõi so-do; đổi lõi thì đổi chuỗi này để không dùng lại sơ đồ cũ
    return hashlib.sha256(json.dumps(noi_dung, sort_keys=True).encode()).hexdigest()


class KhoCache:
    """Kho {khóa: SoDo} trong `thu_muc/so_do.sqlite3`. Dùng chung được giữa nhiều luồng và nhiều tiến trình."""

    def __init__(self, thu_muc: str | Path) -> None:
        thu_muc = Path(thu_muc)
        thu_muc.mkdir(parents=True, exist_ok=True)
        self._khoa_luong = threading.Lock()  # một kết nối dùng chung cho mọi luồng
        self._hit = self._miss = 0
        self._db = sqlite3.connect(thu_muc / "so_do.sqlite3", check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA busy_timeout=5000")
        self._bat_wal()
        self._db.execute("CREATE TABLE IF NOT EXISTS so_do (khoa TEXT PRIMARY KEY, ty_le TEXT NOT NULL, "
                         "dai REAL NOT NULL, hieu_suat REAL NOT NULL, vi_tri TEXT NOT NULL)")

    def _bat_wal(self, giay: float = 5.0) -> None:
        """Chuyển kho sang WAL. Riêng lệnh này SQLite có thể báo "database is locked" ngay, không chờ
        busy_timeout, khi nhiều tiến trình cùng tạo kho; nên phải tự thử lại."""
        het_gio = time.monotonic() + giay
        while True:
            try:
                self._db.execute("PRAGMA journal_mode=WAL")
                return
            except sqlite3.OperationalError as loi:
                if "locked" not in str(loi) or time.monotonic() > het_gio:
                    raise
                time.sleep(0.01)

    def lay(self, khoa: str) -> SoDo | None:
        """Sơ đồ đã lưu, hoặc None nếu chưa có."""
        with self._khoa_luong:
            dong = self._db.execute("SELECT ty_le, dai, hieu_suat, vi_tri FROM so_do WHERE khoa = ?",
                                    (khoa,)).fetchone()
            if dong is None:
                self._miss += 1
                return None
            self._hit += 1
        ty_le, dai, hieu_suat, vi_tri = dong
        return SoDo(tuple(json.loads(ty_le)), dai, hieu_suat, tuple(ViTri(*v) for v in json.loads(vi_tri)))

    def luu(self, khoa: str, sd: SoDo) -> None:
        """Ghi (hoặc ghi đè) một sơ đồ. json và REAL đều giữ nguyên từng bit của float64."""
        vi_tri = json.dumps([[v.ma, v.goc, v.tx, v.ty] for v in sd.vi_tri])
        with self._khoa_luong:
            self._db.execute("INSERT OR REPLACE INTO so_do VALUES (?, ?, ?, ?, ?)",
                             (khoa, json.dumps(list(sd.ty_le)), sd.dai, sd.hieu_suat, vi_tri))

    def thong_ke(self) -> dict[str, int]:
        """{"hit", "miss"}: đếm từ lúc mở kho; "tong": số bản ghi trên đĩa."""
        with self._khoa_luong:
            tong = self._db.execute("SELECT COUNT(*) FROM so_do").fetchone()[0]
            return {"hit": self._hit, "miss": self._miss, "tong": tong}

    def dong(self) -> None:
        """Đóng kết nối."""
        self._db.close()

    def __enter__(self) -> KhoCache:
        return self

    def __exit__(self, *_: object) -> None:
        self.dong()
