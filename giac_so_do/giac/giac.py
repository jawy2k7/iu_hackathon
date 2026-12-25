"""Bước 5: giác một sơ đồ bằng `nest` của đội (chế độ dải, canh sợi, khe `bien_khe`).

Cả tỷ lệ size được đưa vào nest như "1 bộ": mỗi chi tiết có quantity = số áo × số lượng trong một áo.
Bên trong chỉ lưu (góc, tx, ty) cho mỗi chi tiết; tọa độ đỉnh luôn tính lại từ hình gốc (`dinh_dat`).
"""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Mapping, Sequence

from .cau_hinh import NEST, NEST_NFP, CauHinh
from .doc_rap import ChiTiet
from .hinh_hoc import DaGiac, doi, noi_da_giac, xoay
from .ty_le import TyLe, dien_tich

KHE_NFP = 1.00015  # khớp constexpr double kGap = 1.0 + 1.5e-4 trong solver_cpp/src/layout.hpp
CO_NFP = ("--hang", "1", "--hang-lon", "0.12", "--hang-phan", "0.5")
NGUONG_SONG_SONG_S = 12.0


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
    `bon_chieu` luôn ghi `allowed_angles`: mặc định của nest là 4 góc theo cạnh dài nhất, có thể lệch khỏi bội 90°.
    `tu_do` kèm góc riêng hoặc canh sọc: nest có thể tắt xoay tự do, nên chi tiết còn lại dùng bội 90°.
    """
    nhom = gop_nhom_canh_soc(cfg.nhom_canh_soc) if co_canh_soc(cfg) else {}
    ghi_goc = cfg.goc_chi_tiet or cfg.che_do_canh_soi == "bon_chieu" or (cfg.che_do_canh_soi == "tu_do" and nhom)
    pieces = [{"id": ct.ma, "quantity": n * ct.so_luong, "vertices": [list(p) for p in ct.hinh],
               **({"allowed_angles": list(_goc_chi_tiet(ct.ten, cfg))} if ghi_goc else {}),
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
            goc_cho_phep: Sequence[float] | None = (0.0, 180.0), nghieng: float = 0.0) -> ViTri:
    """Suy ra (góc, tx, ty) từ đỉnh nest trả về; góc phải là một trong `goc_cho_phep`, lệch tối đa `nghieng` độ.

    `goc_cho_phep` = None (chế độ `tu_do`): nhận mọi góc trong [0, 360), vẫn kiểm từng đỉnh khớp phép xoay + dời.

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
    if goc_cho_phep is not None:
        lech_goc, moc = min((((goc - g + 180.0) % 360.0 - 180.0, g) for g in goc_cho_phep), key=lambda t: abs(t[0]))
        if abs(lech_goc) <= 1e-4:
            goc = moc  # đúng góc cho phép (gồm cả góc nghiêng rời rạc): bỏ sai số làm tròn
        elif nghieng <= 0 or abs(lech_goc) > nghieng + 1e-4:
            cho = " hoặc ".join(f"{g:g}°" for g in goc_cho_phep) + (f" ± {nghieng:g}°" if nghieng > 0 else "")
            raise ValueError(f"{ma}: nest xoay {goc % 360.0:.6f}°, không phải {cho}")
    goc %= 360.0
    if goc >= 360.0:  # số âm rất nhỏ % 360 làm tròn thành đúng 360
        goc = 0.0
    xoay_xong = xoay(hinh, goc)
    tx = sum(q[0] - p[0] for p, q in zip(xoay_xong, dinh)) / n
    ty = sum(q[1] - p[1] for p, q in zip(xoay_xong, dinh)) / n
    vt = ViTri(ma, goc, tx, ty)
    lech = max(math.dist(p, q) for p, q in zip(dinh_dat(hinh, vt), dinh))
    if lech > tol:
        raise ValueError(f"{ma}: đỉnh nest lệch {lech:.2e} mm so với phép xoay + dời")
    return vt


def _quy_tac_goc(cfg: CauHinh) -> tuple[list[str], tuple[float, ...] | None, float]:
    """(cờ canh sợi cho nest, các góc cho phép hoặc None nếu góc bất kỳ, độ nghiêng cho phép) theo `che_do_canh_soi`.

    `bon_chieu` không cần cờ (góc nằm trong `allowed_angles` của đề); cả nó và `tu_do` bỏ qua `nghieng_toi_da`.
    >>> _quy_tac_goc(CauHinh(che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0))
    (['--grain', '--tilt', '2.0'], (0.0, 2.0, 178.0, 180.0, 182.0, 358.0), 2.0)
    >>> _quy_tac_goc(CauHinh(che_do_canh_soi="mot_chieu", nghieng_toi_da=2.0))
    (['--one-way', '--tilt', '2.0'], (0.0, 2.0, 358.0), 2.0)
    """
    from .quy_tac import goc_cho_phep  # tại chỗ, vì `quy_tac` đã import module này
    goc = goc_cho_phep(cfg)
    if cfg.che_do_canh_soi == "cung_chieu_ao":
        raise ValueError("nest không biết chi tiết nào thuộc áo nào: dùng giac_co_quy_tac / giac_cung_chieu_ao")
    if cfg.che_do_canh_soi == "tu_do":
        return ["--free"], None, 0.0
    if cfg.che_do_canh_soi == "bon_chieu":
        return [], goc, 0.0
    t = float(cfg.nghieng_toi_da)
    co = ["--one-way" if cfg.che_do_canh_soi == "mot_chieu" else "--grain"]
    return co + (["--tilt", repr(t)] if t > 0 else []), goc, t


def goi_nest(de: Mapping[str, Any], co: Sequence[str], cfg: CauHinh, giay: float | None = None,
             khoi_tao: Sequence[Mapping[str, Any]] | None = None) -> list[dict[str, Any]] | None:
    """Chạy nest trên đề `de` với cờ canh sợi `co`; trả danh sách `placements`, None nếu không xếp vừa hoặc quá giờ.

    `khoi_tao`: sơ đồ ban đầu (cùng dạng `placements`) để nén tiếp qua `--init`; nest từ chối nó thì RuntimeError.
    """
    if not NEST.exists():
        raise FileNotFoundError(f"Chưa có {NEST}. Chạy: sh solver_cpp/build.sh")
    giay = cfg.giay_moi_so_do if giay is None else giay
    with tempfile.TemporaryDirectory() as tmp:
        vao, ra, bc = (Path(tmp) / t for t in ("de.json", "ra.json", "bao_cao.json"))
        vao.write_text(json.dumps(de), encoding="utf-8")
        lenh = [str(NEST), str(vao), str(ra), "--sets", "1", *co, "--gap", repr(cfg.bien_khe),
                "--time", str(giay), "--threads", str(cfg.luong), "--seed", str(cfg.seed),
                "--quiet", "--report", str(bc)]
        if khoi_tao is not None:
            dau = Path(tmp) / "khoi_tao.json"
            dau.write_text(json.dumps({"placements": list(khoi_tao)}), encoding="utf-8")
            lenh += ["--init", str(dau)]
        try:
            kq = subprocess.run(lenh, capture_output=True, text=True, timeout=giay + 60)
        except subprocess.TimeoutExpired:
            return None
        if kq.returncode not in (0, 3) or not bc.exists():  # mã 3: không xếp vừa, báo cáo vẫn được ghi
            raise RuntimeError(f"nest lỗi (mã {kq.returncode}): {kq.stderr[-500:]}")
        if json.loads(bc.read_text(encoding="utf-8"))["status"] != "ok":
            return None
        return json.loads(ra.read_text(encoding="utf-8"))["placements"]


def doc_vi_tri(dat: Sequence[Mapping[str, Any]], rap: Mapping[str, Sequence[ChiTiet]], cfg: CauHinh,
               goc_chung: Sequence[float] | None, nghieng: float) -> tuple[ViTri, ...]:
    """Đổi `placements` của nest thành ViTri; `goc_chung` và `nghieng` dùng cho chi tiết không có góc riêng."""
    hinh = hinh_theo_ma(rap)
    # Chi tiết có góc riêng: đúng tập góc của nó, không cộng thêm độ nghiêng chung
    rieng = {ct.ma: (_goc_chi_tiet(ct.ten, cfg), 0.0) for ds in rap.values() for ct in ds if ct.ten in cfg.goc_chi_tiet}
    vi_tri = []
    for p in dat:
        ma = p["piece_id"]
        goc, lech = rieng.get(ma, (goc_chung, nghieng))
        vi_tri.append(tu_dinh(ma, hinh[ma], p["vertices"], goc_cho_phep=goc, nghieng=lech))
    return tuple(vi_tri)


def co_the_dung_nfp(cfg: CauHinh, khoi_tao: Sequence[Mapping[str, Any]] | None = None) -> bool:
    """True nếu cấu hình hiện tại có thể giao trực tiếp cho lõi NFP/AVX2 (`nest so-do`)."""
    return (
        NEST_NFP.exists()
        and khoi_tao is None
        and cfg.che_do_canh_soi in ("hai_chieu", "mot_chieu", "cung_chieu_ao", "tu_do")
        and cfg.nghieng_toi_da == 0.0
        and not cfg.goc_chi_tiet
        and not cfg.vung_loi_vai
        and not co_canh_soc(cfg)
        and 0.0 <= cfg.bien_khe <= 2.0
    )


def goi_nest_nfp(rap: Mapping[str, Sequence[ChiTiet]], ty_le: TyLe, cfg: CauHinh,
                 giay: float | None = None) -> SoDo:
    """Chạy `nest so-do` (NFP + AVX2 + hang + nen_xoay); tự nới đa giác để đạt `cfg.bien_khe` và kiểm lại bằng vector.

    Trả `SoDo(ty_le, inf, 0.0, ())` nếu thiếu binary, quá giờ, lỗi hình học hoặc không qua `kiem_so_do`.
    """
    if not NEST_NFP.exists() or sum(ty_le) == 0:
        return SoDo(ty_le, math.inf, 0.0, ())
    giay_chay = float(cfg.giay_moi_so_do if giay is None else giay)
    hinh_goc = hinh_theo_ma(rap)
    pad = (cfg.bien_khe - KHE_NFP) / 2.0 + 1e-5 if cfg.bien_khe > KHE_NFP else 0.0
    hinh_gui: dict[str, DaGiac] = {}
    for s, n in zip(cfg.sizes, ty_le):
        if not n:
            continue
        for ct in rap[s]:
            if pad > 0.0:
                try:
                    hinh_gui[ct.ma] = noi_da_giac(ct.hinh, pad)
                except ValueError:
                    return SoDo(ty_le, math.inf, 0.0, ())
            else:
                hinh_gui[ct.ma] = ct.hinh

    if cfg.che_do_canh_soi == "hai_chieu":
        huong_nfp = "moi_bo"
        sizes = [
            {"size": ct.ma, "sets": n * ct.so_luong,
             "pieces": [{"id": ct.ma, "quantity": 1, "vertices": [list(p) for p in hinh_gui[ct.ma]]}]}
            for s, n in zip(cfg.sizes, ty_le) if n for ct in rap[s]
        ]
        goc_chung: tuple[float, ...] | None = (0.0, 180.0)
    elif cfg.che_do_canh_soi == "mot_chieu":
        huong_nfp = "mot_chieu"
        sizes = [
            {"size": s, "sets": n,
             "pieces": [{"id": ct.ma, "quantity": ct.so_luong, "vertices": [list(p) for p in hinh_gui[ct.ma]]}
                        for ct in rap[s]]}
            for s, n in zip(cfg.sizes, ty_le) if n
        ]
        goc_chung = (0.0,)
    elif cfg.che_do_canh_soi == "cung_chieu_ao":
        huong_nfp = "moi_bo"
        sizes = [
            {"size": s, "sets": n,
             "pieces": [{"id": ct.ma, "quantity": ct.so_luong, "vertices": [list(p) for p in hinh_gui[ct.ma]]}
                        for ct in rap[s]]}
            for s, n in zip(cfg.sizes, ty_le) if n
        ]
        goc_chung = (0.0, 180.0)
    elif cfg.che_do_canh_soi == "tu_do":
        huong_nfp = "tu_do"
        sizes = [
            {"size": s, "sets": n,
             "pieces": [{"id": ct.ma, "quantity": ct.so_luong, "vertices": [list(p) for p in hinh_gui[ct.ma]]}
                        for ct in rap[s]]}
            for s, n in zip(cfg.sizes, ty_le) if n
        ]
        goc_chung = None
    else:
        return SoDo(ty_le, math.inf, 0.0, ())

    don = {"W": float(cfg.kho_vai), "huong": huong_nfp, "sizes": sizes}
    with tempfile.TemporaryDirectory() as tmp:
        vao, ra = Path(tmp) / "vao.json", Path(tmp) / "ra.json"
        vao.write_text(json.dumps(don), encoding="utf-8")
        lenh = [str(NEST_NFP), "so-do", str(vao), str(ra), *CO_NFP,
                "--time", str(giay_chay), "--threads", str(max(1, cfg.luong)),
                "--seed", str(cfg.seed), "--quiet"]
        try:
            kq = subprocess.run(lenh, capture_output=True, text=True, timeout=giay_chay + 60)
        except subprocess.TimeoutExpired:
            return SoDo(ty_le, math.inf, 0.0, ())
        if kq.returncode != 0 or not ra.exists():
            return SoDo(ty_le, math.inf, 0.0, ())
        try:
            dat = json.loads(ra.read_text(encoding="utf-8"))["placements"]
        except (KeyError, ValueError):
            return SoDo(ty_le, math.inf, 0.0, ())

    try:
        vi_tri_raw = [
            tu_dinh(p["piece_id"], hinh_gui[p["piece_id"]], p["vertices"],
                    goc_cho_phep=goc_chung, nghieng=0.0)
            for p in dat
        ]
    except (KeyError, ValueError):
        return SoDo(ty_le, math.inf, 0.0, ())
    if not vi_tri_raw:
        return SoDo(ty_le, math.inf, 0.0, ())
    xs = [x for vt in vi_tri_raw for x, _ in dinh_dat(hinh_goc[vt.ma], vt)]
    x0 = min(xs)
    dai = max(xs) - x0
    if dai <= 0.0 or dai > cfg.dai_toi_da + 1e-6:
        return SoDo(ty_le, math.inf, 0.0, ())
    vi_tri = tuple(replace(vt, tx=vt.tx - x0) for vt in vi_tri_raw)
    sd = SoDo(ty_le, dai, dien_tich(rap, ty_le, cfg) / (dai * cfg.kho_vai), vi_tri)
    from .kiem_tra import kiem_so_do
    if kiem_so_do(rap, sd, cfg):
        return SoDo(ty_le, math.inf, 0.0, ())
    return sd


def _giac_wave6(rap: Mapping[str, Sequence[ChiTiet]], ty_le: TyLe, cfg: CauHinh,
                giay: float | None = None) -> SoDo:
    """Gọi lõi `nest_giac` (Wave 6) giác tỷ lệ `ty_le` trong `giay` giây."""
    co, goc_chung, nghieng = _quy_tac_goc(cfg)
    try:
        dat = goi_nest(bai_toan(rap, ty_le, cfg), co, cfg, giay)
    except RuntimeError as e:
        raise RuntimeError(f"Tỷ lệ {ty_le}: {e}") from e
    if dat is None:
        return SoDo(ty_le, math.inf, 0.0, ())
    hinh = hinh_theo_ma(rap)
    vi_tri = doc_vi_tri(dat, rap, cfg, goc_chung, nghieng)
    # Chiều dài = mép phải xa nhất, tính từ đỉnh thật; "length" trong báo cáo chỉ in 4 chữ số thập phân
    dai = max(x for vt in vi_tri for x, _ in dinh_dat(hinh[vt.ma], vt))
    return SoDo(ty_le, dai, dien_tich(rap, ty_le, cfg) / (dai * cfg.kho_vai), vi_tri)


def _chay_song_song_nfp_wave6(rap: Mapping[str, Sequence[ChiTiet]], ty_le: TyLe, cfg: CauHinh,
                              giay_chay: float) -> SoDo:
    """Đua song song `nest so-do` (NFP/AVX2) và `nest_giac` (Wave 6), trả sơ đồ ngắn hơn."""
    if cfg.luong <= 1:
        g_nfp = max(1.0, giay_chay * 0.5)
        g_w6 = max(1.0, giay_chay - g_nfp)
        kq = [goi_nest_nfp(rap, ty_le, cfg, g_nfp), _giac_wave6(rap, ty_le, cfg, g_w6)]
    else:
        l_nfp = max(1, cfg.luong // 2)
        l_w6 = max(1, cfg.luong - l_nfp)
        with ThreadPoolExecutor(max_workers=2) as tho:
            f_nfp = tho.submit(goi_nest_nfp, rap, ty_le, replace(cfg, luong=l_nfp), giay_chay)
            f_w6 = tho.submit(_giac_wave6, rap, ty_le, replace(cfg, luong=l_w6), giay_chay)
            kq = [f_nfp.result(), f_w6.result()]
    return min(kq, key=lambda s: s.dai)


def _chay_nfp_ep_wave6(rap: Mapping[str, Sequence[ChiTiet]], ty_le: TyLe, cfg: CauHinh,
                       giay_chay: float) -> SoDo:
    """Hai pha: khởi tạo nhanh bằng NFP/AVX2 rồi ép tiếp bằng `nest_giac --init` (Stage 3 exact-outline)."""
    g1 = max(1.0, giay_chay * 0.65)
    g2 = max(1.0, giay_chay - g1)
    sd1 = goi_nest_nfp(rap, ty_le, cfg, g1)
    if not math.isfinite(sd1.dai):
        if cfg.che_do_canh_soi == "cung_chieu_ao":
            return sd1
        return _giac_wave6(rap, ty_le, cfg, giay_chay)
    if cfg.che_do_canh_soi == "cung_chieu_ao":
        return sd1
    hinh = hinh_theo_ma(rap)
    khoi_tao = [
        {"set_id": 0, "piece_id": vt.ma, "vertices": [list(p) for p in dinh_dat(hinh[vt.ma], vt)]}
        for vt in sd1.vi_tri
    ]
    co, goc_chung, nghieng = _quy_tac_goc(cfg)
    try:
        dat2 = goi_nest(bai_toan(rap, ty_le, cfg), co, cfg, g2, khoi_tao=khoi_tao)
    except RuntimeError:
        return sd1
    if dat2 is None:
        return sd1
    vi_tri2 = doc_vi_tri(dat2, rap, cfg, goc_chung, nghieng)
    xs = [x for vt in vi_tri2 for x, _ in dinh_dat(hinh[vt.ma], vt)]
    x0 = min(xs)
    dai2 = max(xs) - x0
    vi_tri2 = tuple(replace(vt, tx=vt.tx - x0) for vt in vi_tri2)
    sd2 = SoDo(ty_le, dai2, dien_tich(rap, ty_le, cfg) / (dai2 * cfg.kho_vai), vi_tri2)
    from .kiem_tra import kiem_so_do
    if dai2 < sd1.dai - 1e-6 and not kiem_so_do(rap, sd2, cfg):
        return sd2
    return sd1


def giac(rap: Mapping[str, Sequence[ChiTiet]], ty_le: TyLe, cfg: CauHinh,
         giay: float | None = None) -> SoDo:
    """Giác tỷ lệ `ty_le` trong `giay` giây theo `cfg.dong_co` (wave6 | nfp | tu_dong | song_song | nfp_ep).

    Không xếp vừa, hoặc nest treo quá giờ: trả sơ đồ có `dai` = inf để vòng lặp bỏ qua tỷ lệ này.
    """
    giay_chay = float(cfg.giay_moi_so_do if giay is None else giay)
    if cfg.dong_co == "wave6" or not co_the_dung_nfp(cfg):
        return _giac_wave6(rap, ty_le, cfg, giay)
    if cfg.dong_co == "nfp":
        sd = goi_nest_nfp(rap, ty_le, cfg, giay_chay)
        if math.isfinite(sd.dai) or cfg.che_do_canh_soi == "cung_chieu_ao":
            return sd
        return _giac_wave6(rap, ty_le, cfg, giay)
    if cfg.dong_co == "song_song":
        if cfg.che_do_canh_soi == "cung_chieu_ao":
            return goi_nest_nfp(rap, ty_le, cfg, giay_chay)
        return _chay_song_song_nfp_wave6(rap, ty_le, cfg, giay_chay)
    if cfg.dong_co == "nfp_ep":
        return _chay_nfp_ep_wave6(rap, ty_le, cfg, giay_chay)
    # tu_dong: chạy ngắn ưu tiên NFP/AVX2 (fallback Wave 6); chạy dài >= 12s đua song song 2 lõi
    if giay_chay < NGUONG_SONG_SONG_S:
        sd = goi_nest_nfp(rap, ty_le, cfg, giay_chay)
        if math.isfinite(sd.dai) or cfg.che_do_canh_soi == "cung_chieu_ao":
            return sd
        return _giac_wave6(rap, ty_le, cfg, giay)
    if cfg.che_do_canh_soi == "cung_chieu_ao":
        return goi_nest_nfp(rap, ty_le, cfg, giay_chay)
    return _chay_song_song_nfp_wave6(rap, ty_le, cfg, giay_chay)
