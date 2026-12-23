"""Bước 5: giác một sơ đồ bằng `nest` của đội (chế độ dải, canh sợi, khe `bien_khe`).

Cả tỷ lệ size được đưa vào nest như "1 bộ": mỗi chi tiết có quantity = số áo × số lượng trong một áo.
Bên trong chỉ lưu (góc, tx, ty) cho mỗi chi tiết; tọa độ đỉnh luôn tính lại từ hình gốc (`dinh_dat`).
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

from .cau_hinh import CHE_DO_CANH_SOI, NEST, CauHinh
from .doc_rap import ChiTiet
from .hinh_hoc import DaGiac, doi, xoay
from .ty_le import TyLe, dien_tich


@dataclass(frozen=True)
class ViTri:
    """Chi tiết `ma` = hình gốc xoay `goc` độ quanh (0, 0), rồi dời (tx, ty). Góc do quy tắc canh sợi quyết định."""
    ma: str
    goc: float
    tx: float
    ty: float


@dataclass(frozen=True)
class SoDo:
    """Kết quả giác một tỷ lệ size. `dai` = inf khi không xếp vừa dai_toi_da."""
    ty_le: TyLe
    dai: float
    hieu_suat: float
    vi_tri: tuple[ViTri, ...]


def _goc_chi_tiet(ten: str, cfg: CauHinh) -> tuple[float, ...]:
    """`quy_tac.goc_cho_phep_chi_tiet`; import tại chỗ vì `quy_tac` đã import module này."""
    from .quy_tac import goc_cho_phep_chi_tiet
    return goc_cho_phep_chi_tiet(ten, cfg)


def gop_nhom_canh_soc(nhom: Sequence[Sequence[str]]) -> dict[str, int]:
    """{tên chi tiết: số thứ tự nhóm} sau khi gộp các nhóm có tên chung (Union-Find), đánh số theo lần gặp đầu.

    >>> gop_nhom_canh_soc([("A", "B"), ("C", "D"), ("B", "E")])
    {'A': 0, 'B': 0, 'C': 1, 'D': 1, 'E': 0}
    """
    cha: dict[str, str] = {}

    def goc(t: str) -> str:
        while cha[t] != t:
            cha[t] = cha[cha[t]]
            t = cha[t]
        return t

    for ds in nhom:
        for t in ds:
            cha.setdefault(t, t)
            cha[goc(t)] = goc(ds[0])
    so: dict[str, int] = {}
    return {t: so.setdefault(goc(t), len(so)) for t in cha}


def co_canh_soc(cfg: CauHinh) -> bool:
    """Có bật canh sọc / caro không: vừa có chu kỳ sọc vừa có nhóm chi tiết phải khớp sọc."""
    return bool((cfg.chu_ky_soc_x > 0 or cfg.chu_ky_soc_y > 0) and cfg.nhom_canh_soc)


def bai_toan(rap: Mapping[str, Sequence[ChiTiet]], ty_le: TyLe, cfg: CauHinh) -> dict:
    """Đề JSON cho nest (cũng dùng để kiểm tra lại bằng verifier).

    Trường chỉ ghi khi quy tắc tương ứng bật, nên đề không dùng quy tắc giữ nguyên như trước:
    `goc_chi_tiet` → `allowed_angles` (độ) ở mỗi chi tiết; `vung_loi_vai` → `defects`;
    canh sọc → `pattern_repeat` và `match_group` = "G<nhóm>|<size>" ở chi tiết thuộc nhóm.
    """
    nhom = gop_nhom_canh_soc(cfg.nhom_canh_soc) if co_canh_soc(cfg) else {}
    pieces = [{"id": ct.ma, "quantity": n * ct.so_luong, "vertices": [list(p) for p in ct.hinh],
               **({"allowed_angles": list(_goc_chi_tiet(ct.ten, cfg))} if cfg.goc_chi_tiet else {}),
               **({"match_group": f"G{nhom[ct.ten]}|{ct.size}"} if ct.ten in nhom else {})}
              for s, n in zip(cfg.sizes, ty_le) if n for ct in rap[s]]
    de = {"L": cfg.dai_toi_da, "W": cfg.kho_vai, "objective": "min_length", "demands": {"sets": 1},
          "pieces": pieces}
    if cfg.vung_loi_vai:
        de["defects"] = [[float(v) for v in o] for o in cfg.vung_loi_vai]
    if nhom:
        de["pattern_repeat"] = {"x": float(cfg.chu_ky_soc_x), "y": float(cfg.chu_ky_soc_y),
                                "tol": float(cfg.dung_sai_soc)}
    return de


def hinh_theo_ma(rap: Mapping[str, Sequence[ChiTiet]]) -> dict[str, DaGiac]:
    """{mã chi tiết: hình gốc}."""
    return {ct.ma: ct.hinh for ds in rap.values() for ct in ds}


def dinh_dat(hinh: DaGiac, vt: ViTri) -> DaGiac:
    """Tọa độ đỉnh của chi tiết đã đặt, tính từ hình gốc bằng float64, giữ thứ tự đỉnh gốc."""
    return doi(xoay(hinh, vt.goc), vt.tx, vt.ty)


def tu_dinh(ma: str, hinh: DaGiac, dinh: Sequence[Sequence[float]], tol: float = 1e-6,
            goc_cho_phep: Sequence[float] = (0.0, 180.0), nghieng: float = 0.0) -> ViTri:
    """Suy ra (góc, tx, ty) từ đỉnh nest trả về; góc phải là một trong `goc_cho_phep`, lệch tối đa `nghieng` độ.

    >>> tu_dinh("A", ((0, 0), (2, 0), (2, 1)), [(5, 5), (3, 5), (3, 4)])
    ViTri(ma='A', goc=180.0, tx=5.0, ty=5.0)
    """
    n = len(hinh)
    if len(dinh) != n:
        raise ValueError(f"{ma}: nest trả {len(dinh)} đỉnh, hình gốc có {n}")
    # Góc khớp tốt nhất trên mọi đỉnh (bình phương tối thiểu): không phụ thuộc cạnh đầu tiên dài hay ngắn
    (px, py), (qx, qy) = ((sum(x for x, _ in ds) / n, sum(y for _, y in ds) / n) for ds in (hinh, dinh))
    cap = [(x - px, y - py, u - qx, v - qy) for (x, y), (u, v) in zip(hinh, dinh)]
    goc = math.degrees(math.atan2(sum(x * v - y * u for x, y, u, v in cap),
                                  sum(x * u + y * v for x, y, u, v in cap)))
    lech_goc, moc = min((((goc - g + 180.0) % 360.0 - 180.0, g) for g in goc_cho_phep), key=lambda t: abs(t[0]))
    if abs(lech_goc) <= 1e-4:
        goc = moc  # đúng góc cho phép (gồm cả góc nghiêng rời rạc): bỏ sai số làm tròn
    elif nghieng <= 0 or abs(lech_goc) > nghieng + 1e-4:
        cho = " hoặc ".join(f"{g:g}°" for g in goc_cho_phep) + (f" ± {nghieng:g}°" if nghieng > 0 else "")
        raise ValueError(f"{ma}: nest xoay {goc % 360.0:.6f}°, không phải {cho}")
    goc %= 360.0
    xoay_xong = xoay(hinh, goc)
    tx = sum(q[0] - p[0] for p, q in zip(xoay_xong, dinh)) / n
    ty = sum(q[1] - p[1] for p, q in zip(xoay_xong, dinh)) / n
    vt = ViTri(ma, goc, tx, ty)
    lech = max(math.dist(p, q) for p, q in zip(dinh_dat(hinh, vt), dinh))
    if lech > tol:
        raise ValueError(f"{ma}: đỉnh nest lệch {lech:.2e} mm so với phép xoay + dời")
    return vt


def _quy_tac_goc(cfg: CauHinh) -> tuple[list[str], tuple[float, ...], float]:
    """(cờ canh sợi cho nest, các góc rời rạc cho phép, độ nghiêng cho phép) theo `che_do_canh_soi`.

    >>> _quy_tac_goc(CauHinh(che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0))
    (['--grain', '--tilt', '2.0'], (0.0, 2.0, 178.0, 180.0, 182.0, 358.0), 2.0)
    """
    if cfg.che_do_canh_soi not in CHE_DO_CANH_SOI:
        raise ValueError(f"che_do_canh_soi '{cfg.che_do_canh_soi}' không thuộc {CHE_DO_CANH_SOI}")
    if cfg.che_do_canh_soi == "cung_chieu_ao":
        raise ValueError("nest không biết chi tiết nào thuộc áo nào: dùng giac_co_quy_tac / giac_cung_chieu_ao")
    if cfg.che_do_canh_soi == "mot_chieu":
        return ["--one-way"], (0.0,), 0.0
    if cfg.che_do_canh_soi == "nghieng_nhe":
        t = float(cfg.nghieng_toi_da)
        if not (math.isfinite(t) and 0.0 <= t <= 15.0):
            raise ValueError(f"nghieng_toi_da = {t}, phải trong [0, 15.0] độ")
        if t > 0.0:
            return ["--grain", "--tilt", repr(t)], (0.0, t, 180.0 - t, 180.0, 180.0 + t, 360.0 - t), t
    return ["--grain"], (0.0, 180.0), 0.0


def giac(rap: Mapping[str, Sequence[ChiTiet]], ty_le: TyLe, cfg: CauHinh,
         giay: float | None = None) -> SoDo:
    """Gọi nest giác tỷ lệ `ty_le` trong `giay` giây (mặc định cfg.giay_moi_so_do).

    Không xếp vừa, hoặc nest treo quá giờ: trả sơ đồ có `dai` = inf để vòng lặp bỏ qua tỷ lệ này.
    """
    if not NEST.exists():
        raise FileNotFoundError(f"Chưa có {NEST}. Chạy: sh solver_cpp/build.sh")
    de = bai_toan(rap, ty_le, cfg)
    giay = cfg.giay_moi_so_do if giay is None else giay
    co_canh_soi, goc_cho_phep, nghieng = _quy_tac_goc(cfg)
    khong_vua = SoDo(ty_le, math.inf, 0.0, ())
    with tempfile.TemporaryDirectory() as tmp:
        vao, ra, bc = (Path(tmp) / t for t in ("de.json", "ra.json", "bao_cao.json"))
        vao.write_text(json.dumps(de), encoding="utf-8")
        lenh = [str(NEST), str(vao), str(ra), "--sets", "1", *co_canh_soi, "--gap", repr(cfg.bien_khe),
                "--time", str(giay), "--threads", str(cfg.luong), "--seed", str(cfg.seed),
                "--quiet", "--report", str(bc)]
        try:
            kq = subprocess.run(lenh, capture_output=True, text=True, timeout=giay + 60)
        except subprocess.TimeoutExpired:
            return khong_vua
        if kq.returncode not in (0, 3) or not bc.exists():  # mã 3: không xếp vừa, báo cáo vẫn được ghi
            raise RuntimeError(f"nest lỗi (mã {kq.returncode}) với tỷ lệ {ty_le}: {kq.stderr[-500:]}")
        if json.loads(bc.read_text(encoding="utf-8"))["status"] != "ok":
            return khong_vua
        dat = json.loads(ra.read_text(encoding="utf-8"))["placements"]
    hinh = hinh_theo_ma(rap)
    # Chi tiết có góc riêng: đúng tập góc của nó, không cộng thêm độ nghiêng chung
    rieng = {ct.ma: (_goc_chi_tiet(ct.ten, cfg), 0.0) for ds in rap.values() for ct in ds if ct.ten in cfg.goc_chi_tiet}
    vi_tri = []
    for p in dat:
        ma = p["piece_id"]
        goc, lech = rieng.get(ma, (goc_cho_phep, nghieng))
        vi_tri.append(tu_dinh(ma, hinh[ma], p["vertices"], goc_cho_phep=goc, nghieng=lech))
    vi_tri = tuple(vi_tri)
    # Chiều dài = mép phải xa nhất, tính từ đỉnh thật; "length" trong báo cáo chỉ in 4 chữ số thập phân
    dai = max(x for vt in vi_tri for x, _ in dinh_dat(hinh[vt.ma], vt))
    return SoDo(ty_le, dai, dien_tich(rap, ty_le, cfg) / (dai * cfg.kho_vai), vi_tri)
