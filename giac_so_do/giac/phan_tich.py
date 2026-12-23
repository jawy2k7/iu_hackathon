"""Wave 3: phân tích sơ đồ đã giác cho xưởng cắt, giác lại phần chưa khóa và nén chặt sơ đồ sẵn có.

Chỉ dùng hình học vector. Trục x là chiều dài vải, trục y là khổ vải, đơn vị mm.
`rap_cat` luôn là bộ rập cùng hệ tọa độ với `vi_tri`, tức đã qua `ap_dung_do_co` nếu cấu hình có độ co.
"""
from __future__ import annotations

import math
import warnings
from collections import Counter
from dataclasses import replace
from typing import Any, Mapping, Sequence

from .cau_hinh import CauHinh
from .doc_rap import ChiTiet
from .erp import kiem_so_do_chi_tiet, verify
from .giac import (SoDo, ViTri, _quy_tac_goc, bai_toan, co_canh_soc, dinh_dat, doc_vi_tri, goi_nest,
                   gop_nhom_canh_soc, hinh_theo_ma)
from .hinh_hoc import DaGiac, hop_bao, trong_tam
from .kiem_tra import kiem_quy_tac_bo_sung
from .quy_tac import ap_dung_khe_rieng, chieu_ao, goc_cho_phep, goc_cho_phep_chi_tiet, goc_duoc_phep, ten_tu_ma
from .ty_le import TyLe, dien_tich

Rap = Mapping[str, Sequence[ChiTiet]]

DUNG_SAI_CAT = 1e-6      # mm: đường nối chạm mép chi tiết trong khoảng này thì coi là không cắt qua
LECH_TRUNG_BINH = 25.0   # % khổ vải: từ mức này mới xếp TRUNG_BINH
NGAN_HON = 1e-6          # mm: sơ đồ mới phải ngắn hơn ít nhất chừng này mới được thay


# --- 1. Vị trí nối vải ---

def tinh_vung_noi_vai(hinh_dat: Sequence[tuple[str, DaGiac]], dai_mm: float, kho_vai: float, *,
                      so_goi_y: int = 3, bien_le_mm: float = 250.0) -> dict[str, Any]:
    """Gợi ý tối đa `so_goi_y` vị trí x để nối vải, tốn ít vải gối nhất trước (`thu_tu` 1 là tốt nhất).

    Đường nối thẳng đứng tại `x_noi_mm` cắt qua chi tiết nào thì hai đầu vải phải gối nhau trọn chi tiết đó, nên
    `do_rong_goi_mm` = max(x_max) - min(x_min) của các chi tiết bị cắt. Khe sạch: `x_trai` = `x_phai` = `x_noi`.
    `so_goi_y` trong kết quả là số yêu cầu; số gợi ý thật có thể ít hơn vì các vị trí phải đủ xa nhau.

    >>> o = lambda x0, x1: ((x0, 0.0), (x1, 0.0), (x1, 50.0), (x0, 50.0))
    >>> kq = tinh_vung_noi_vai([("A|M", o(0.0, 480.0)), ("B|M", o(520.0, 1000.0))], 1000.0, 1500.0, so_goi_y=1)
    >>> kq["goi_y"][0]["x_noi_mm"], kq["goi_y"][0]["sach_hoan_toan"]
    (500.0, True)
    """
    if isinstance(so_goi_y, bool) or not isinstance(so_goi_y, int) or so_goi_y < 1:
        raise ValueError(f"so_goi_y phải là số nguyên >= 1, nhận {so_goi_y!r}")
    for ten, v in (("dai_mm", dai_mm), ("kho_vai", kho_vai)):
        if not (math.isfinite(v) and v > 0):
            raise ValueError(f"{ten} phải hữu hạn và > 0, nhận {v}")
    if not (math.isfinite(bien_le_mm) and bien_le_mm >= 0):
        raise ValueError(f"bien_le_mm phải hữu hạn và >= 0, nhận {bien_le_mm}")

    ket_qua: dict[str, Any] = {"dai_mm": float(dai_mm), "so_goi_y": so_goi_y, "goi_y": []}
    khoang = [(ma, *hop_bao(pts)[::2]) for ma, pts in hinh_dat]  # (mã, x nhỏ nhất, x lớn nhất)
    if not khoang:
        return ket_qua

    def bi_cat(x: float) -> list[tuple[str, float, float]]:
        return [k for k in khoang if k[1] + DUNG_SAI_CAT < x < k[2] - DUNG_SAI_CAT]

    # Tập chi tiết bị cắt chỉ đổi tại mép chi tiết: đủ xét các đoạn giữa hai mép liền nhau và chính các mép
    moc = sorted({float(x) for _, a, b in khoang for x in (a, b)})
    doan = list(zip(moc, moc[1:])) + [(m, m) for m in moc[1:-1]]
    trai, phai = moc[0] + 1e-3, moc[-1] - 1e-3  # hai đầu sơ đồ không phải chỗ nối
    if dai_mm > 2 * bien_le_mm:
        trai, phai = max(trai, bien_le_mm), min(phai, dai_mm - bien_le_mm)
    con_trong = [(trai, phai)] if trai <= phai else []
    cach = max(300.0, dai_mm / (so_goi_y + 2))

    while con_trong and len(ket_qua["goi_y"]) < so_goi_y:
        tot: tuple[tuple[float, int, float, float], list[tuple[str, float, float]]] | None = None
        for a, b in doan:
            for t, p in con_trong:
                lo, hi = max(a, t), min(b, p)
                if lo > hi:
                    continue
                x = min(max((a + b) / 2, lo), hi)
                cat = bi_cat(x)
                rong = max(k[2] for k in cat) - min(k[1] for k in cat) if cat else 0.0
                diem = (rong, len(cat), lo - hi, x)  # cùng độ gối và số chi tiết: khe rộng hơn trước, rồi x nhỏ hơn
                if tot is None or diem < tot[0]:
                    tot = (diem, cat)
        if tot is None:
            break
        (rong, _, _, x), cat = tot
        ket_qua["goi_y"].append({
            "thu_tu": len(ket_qua["goi_y"]) + 1,
            "x_noi_mm": x,
            "x_trai_mm": min((k[1] for k in cat), default=x),
            "x_phai_mm": max((k[2] for k in cat), default=x),
            "do_rong_goi_mm": rong,
            "so_manh_cat_qua": len(cat),
            "danh_sach_manh": [k[0] for k in cat],
            "sach_hoan_toan": not cat,
        })
        con_trong = [(t, p) for l, r in con_trong for t, p in ((l, min(r, x - cach)), (max(l, x + cach), r)) if t <= p]
    return ket_qua


# --- 2. Lệch màu biên - giữa khổ ---

def kiem_lech_mau_ngang_kho(vi_tri: Sequence[ViTri], hinh_theo_ma_map: Mapping[str, DaGiac], kho_vai: float, *,
                            nguong_canh_bao_pct: float = 40.0) -> dict[str, Any]:
    """Độ trải theo khổ vải của trọng tâm các chi tiết cùng size: trải càng rộng càng dễ lệch màu biên - giữa.

    Sơ đồ không ghi chi tiết nào thuộc áo nào nên size có nhiều áo được tính chung.
    """
    if not (math.isfinite(kho_vai) and kho_vai > 0):
        raise ValueError(f"kho_vai phải hữu hạn và > 0, nhận {kho_vai}")
    if not (math.isfinite(nguong_canh_bao_pct) and nguong_canh_bao_pct > 0):
        raise ValueError(f"nguong_canh_bao_pct phải hữu hạn và > 0, nhận {nguong_canh_bao_pct}")
    if la := sorted({vt.ma for vt in vi_tri} - set(hinh_theo_ma_map)):
        raise ValueError(f"mã chi tiết không có trong rập: {la}")

    tam_y: dict[str, list[float]] = {}
    for vt in vi_tri:
        tam_y.setdefault(vt.ma.rsplit("|", 1)[-1], []).append(trong_tam(dinh_dat(hinh_theo_ma_map[vt.ma], vt))[1])

    theo_size: list[dict[str, Any]] = []
    for size, ys in tam_y.items():
        chenh = max(ys) - min(ys)
        pct = round(100.0 * chenh / kho_vai, 2)
        canh_bao = pct >= nguong_canh_bao_pct
        if canh_bao:
            ghi_chu = f"Trải {pct:g}% khổ vải, vượt ngưỡng {nguong_canh_bao_pct:g}%: dễ lệch màu biên - giữa, nên gom lại"
        elif pct >= LECH_TRUNG_BINH:
            ghi_chu = f"Trải {pct:g}% khổ vải: nên so màu biên - giữa trước khi cắt"
        else:
            ghi_chu = f"Trải {pct:g}% khổ vải: ít nguy cơ lệch màu"
        theo_size.append({
            "size": size, "so_manh": len(ys), "y_min_mm": min(ys), "y_max_mm": max(ys), "chenh_lech_y_mm": chenh,
            "lech_bien_giua_pct": pct, "canh_bao": canh_bao, "ghi_chu": ghi_chu,
        })
    so_canh_bao = sum(s["canh_bao"] for s in theo_size)
    vua = any(s["lech_bien_giua_pct"] >= LECH_TRUNG_BINH for s in theo_size)
    return {
        "kho_vai_mm": float(kho_vai),
        "nguong_canh_bao_pct": float(nguong_canh_bao_pct),
        "co_canh_bao": so_canh_bao > 0,
        "so_size_canh_bao": so_canh_bao,
        "muc_do_tong": "CANH_BAO" if so_canh_bao else "TRUNG_BINH" if vua else "TOT",
        "theo_size": theo_size,
    }


# --- Phần chung cho giác lại và nén chặt ---

def _chieu(vt: ViTri, cfg: CauHinh) -> int:
    """Chiều áo chứa chi tiết: 0 (quay 0° ± nghiêng) hoặc 1 (quay 180° ± nghiêng)."""
    if ten_tu_ma(vt.ma) in cfg.goc_chi_tiet:
        return chieu_ao(vt.goc)
    return int(90.0 <= vt.goc % 360.0 < 270.0)


def _goc_theo_chieu_ao(ten: str, chieu: int, cfg: CauHinh) -> list[float]:
    """Các góc chi tiết `ten` được đặt khi nằm trong áo chiều `chieu` (chế độ `cung_chieu_ao`)."""
    return [g for g in goc_cho_phep_chi_tiet(ten, cfg) if _chieu(ViTri(f"{ten}|", g, 0.0, 0.0), cfg) == chieu]


def _so_do(rap: Rap, ty_le: TyLe, vi_tri: Sequence[ViTri], cfg: CauHinh) -> SoDo:
    """SoDo với `dai` = mép phải xa nhất của mọi chi tiết, tính từ hình thật."""
    hinh = hinh_theo_ma(rap)
    dai = max(x for vt in vi_tri for x, _ in dinh_dat(hinh[vt.ma], vt))
    return SoDo(tuple(ty_le), dai, dien_tich(rap, ty_le, cfg) / (dai * cfg.kho_vai) if dai > 0 else 0.0, tuple(vi_tri))


def _kiem_dau_vao(rap: Rap, ty_le: TyLe, vi_tri: Sequence[ViTri], cfg: CauHinh) -> None:
    """Chặn quy tắc chưa hỗ trợ và sơ đồ không đủ / thừa chi tiết so với `ty_le`."""
    if cfg.nhom_ep_keo or cfg.chong_lech_mau:
        raise ValueError("Giác lại phần còn lại và nén chặt chưa hỗ trợ nhom_ep_keo hoặc chong_lech_mau: "
                         "chi tiết sẽ rời khối ép keo hoặc rời đoạn của áo. Hãy tắt quy tắc này hoặc giác lại từ đầu")
    if len(ty_le) != len(cfg.sizes):
        raise ValueError(f"ty_le {tuple(ty_le)} không khớp các size {cfg.sizes}")
    can = Counter({ct.ma: n * ct.so_luong for s, n in zip(cfg.sizes, ty_le) if n for ct in rap[s]})
    co = Counter(vt.ma for vt in vi_tri)
    if sai := {ma: (co[ma], can[ma]) for ma in sorted(set(co) | set(can)) if co[ma] != can[ma]}:
        raise ValueError(f"Sơ đồ hiện tại không khớp tỷ lệ {tuple(ty_le)}, {{mã: (đang có, cần có)}} = {sai}")


def _so_ao_quay(rap: Rap, ty_le: TyLe, hien_tai: Sequence[ViTri], khoa: Sequence[ViTri],
                cfg: CauHinh) -> dict[str, int]:
    """`cung_chieu_ao`: số áo quay 180° của mỗi size sao cho các chi tiết đã khóa vẫn ghép được thành áo cùng chiều.

    Ưu tiên số áo quay của sơ đồ hiện tại, rồi tới cách chia gần nửa - nửa nhất.
    """
    dem = Counter((vt.ma, _chieu(vt, cfg)) for vt in khoa)
    dem_ht = Counter((vt.ma, _chieu(vt, cfg)) for vt in hien_tai)
    quay: dict[str, int] = {}
    for s, n in zip(cfg.sizes, ty_le):
        if not n:
            continue
        duoc = [q for q in range(n + 1)
                if all(dem[ct.ma, c] <= so_ao * ct.so_luong and (not so_ao or _goc_theo_chieu_ao(ct.ten, c, cfg))
                       for ct in rap[s] for c, so_ao in ((0, n - q), (1, q)))]
        if not duoc:
            raise ValueError(f"Size {s}: các chi tiết đã khóa quay trái chiều nhau, không ghép được thành áo "
                             "cùng chiều (cung_chieu_ao). Hãy mở khóa bớt hoặc xoay lại cho cùng chiều")
        muon = sum(dem_ht[ct.ma, 1] for ct in rap[s]) / sum(ct.so_luong for ct in rap[s])
        quay[s] = min(duoc, key=lambda q: (abs(q - muon) > 1e-9, abs(2 * q - n), q))
    return quay


def _de_va_co(rap: Rap, ty_le: TyLe, cfg: CauHinh, hien_tai: Sequence[ViTri], khoa: Sequence[ViTri],
              ) -> tuple[dict[str, Any], list[str], tuple[float, ...] | None, float]:
    """(đề nest cho phần chưa khóa, cờ canh sợi, góc chung, độ nghiêng).

    `cung_chieu_ao`: mỗi mã tách thành hai mục cùng `id`, một mục cho áo quay 0° và một mục cho áo quay 180°.
    """
    de = bai_toan(rap, ty_le, cfg)
    if cfg.che_do_canh_soi != "cung_chieu_ao":
        dem = Counter(vt.ma for vt in khoa)
        de["pieces"] = [{**p, "quantity": n} for p in de["pieces"] if (n := p["quantity"] - dem[p["id"]]) > 0]
        return de, *_quy_tac_goc(cfg)

    quay = _so_ao_quay(rap, ty_le, hien_tai, khoa, cfg)
    dem_chieu = Counter((vt.ma, _chieu(vt, cfg)) for vt in khoa)
    so_ao = dict(zip(cfg.sizes, ty_le))
    pieces = []
    for p in de["pieces"]:
        ten, size = p["id"].rsplit("|", 1)
        moi_ao = p["quantity"] // so_ao[size]
        for c, ao in ((0, so_ao[size] - quay[size]), (1, quay[size])):
            n = ao * moi_ao - dem_chieu[p["id"], c]
            if n > 0:
                # Áo hai chiều là hai áo khác nhau nên không bắt chung pha sọc
                nhom = {"match_group": f"{p['match_group']}~{c}"} if "match_group" in p else {}
                pieces.append({**p, "quantity": n, "allowed_angles": _goc_theo_chieu_ao(ten, c, cfg), **nhom})
    de["pieces"] = pieces
    return de, ["--grain"], goc_cho_phep(cfg), 0.0


def _placements(hinh: Mapping[str, DaGiac], vi_tri: Sequence[ViTri]) -> list[dict[str, Any]]:
    """Dạng `placements` của nest / verifier cho các chi tiết đã đặt."""
    return [{"set_id": 0, "piece_id": vt.ma, "vertices": [[float(x), float(y)] for x, y in dinh_dat(hinh[vt.ma], vt)]}
            for vt in vi_tri]


def _ghep(hien_tai: Sequence[ViTri], giu: set[int], moi: Sequence[ViTri]) -> tuple[ViTri, ...]:
    """Thay các vị trí ngoài `giu` bằng vị trí mới cùng mã, giữ nguyên thứ tự chi tiết của sơ đồ hiện tại."""
    kho: dict[str, list[ViTri]] = {}
    for vt in reversed(moi):
        kho.setdefault(vt.ma, []).append(vt)
    return tuple(vt if i in giu else kho[vt.ma].pop() for i, vt in enumerate(hien_tai))


# --- 3. Giác lại phần chưa khóa ---

def _kiem_manh_khoa(rap: Rap, ty_le: TyLe, khoa: Sequence[ViTri], cfg: CauHinh) -> None:
    """Các chi tiết khóa phải đúng góc, nằm trong vải, cách nhau đủ khe và không đè vùng lỗi; sai thì ValueError."""
    loi = [f"{vt.ma} xoay {vt.goc:g}°, chế độ {cfg.che_do_canh_soi} không cho phép"
           for vt in khoa if not goc_duoc_phep(vt.goc, ten_tu_ma(vt.ma), cfg)]
    hinh = hinh_theo_ma(rap)
    dem = Counter(vt.ma for vt in khoa)
    dat = _placements(hinh, khoa)
    de = {"L": float(cfg.dai_toi_da), "W": float(cfg.kho_vai), "objective": "min_length", "demands": {"sets": 1},
          "pieces": [{"id": ma, "quantity": n, "vertices": [list(p) for p in hinh[ma]]} for ma, n in dem.items()]}
    loi += [e["message"] for e in verify(de, {"placements": dat}, gap=cfg.bien_khe)["errors"]]
    # Chiều áo và pha sọc chỉ xét được trên cả sơ đồ, nên ở đây chỉ kiểm khe riêng và vùng lỗi vải
    cfg_khoa = replace(cfg, che_do_canh_soi="hai_chieu", nghieng_toi_da=0.0, nhom_canh_soc=())
    loi += kiem_quy_tac_bo_sung(rap, SoDo(tuple(ty_le), cfg.dai_toi_da, 0.0, tuple(khoa)), cfg_khoa,
                                [p["vertices"] for p in dat])[0]
    if loi:
        raise ValueError(f"Chi tiết đã khóa không hợp lệ: {'; '.join(loi[:5])}")


def _kiem_soc_khoa(rap: Rap, ty_le: TyLe, khoa: Sequence[ViTri], cfg: CauHinh) -> None:
    """Canh sọc: nest tự chọn pha cho phần giác lại, nên một áo không được vừa có chi tiết khóa vừa có chi tiết mở."""
    if not co_canh_soc(cfg):
        return
    nhom = gop_nhom_canh_soc(cfg.nhom_canh_soc)
    dem = Counter(vt.ma for vt in khoa)
    for s, n in zip(cfg.sizes, ty_le):
        for g in sorted(set(nhom.values())) if n else ():
            so_ao = {dem[ct.ma] / ct.so_luong for ct in rap[s] if nhom.get(ct.ten) == g}
            if len(so_ao) > 1 or any(k != int(k) for k in so_ao):
                ten = sorted(t for t, h in nhom.items() if h == g)
                raise ValueError(f"Size {s}: nhóm sọc {ten} mới khóa một phần của áo, phần giác lại không giữ được cùng "
                                 "pha sọc. Hãy khóa đủ nhóm của áo đó hoặc mở khóa cả nhóm")


def giac_phan_con_lai(rap_cat: Rap, ty_le: TyLe, vi_tri_hien_tai: Sequence[ViTri], chi_so_khoa: Sequence[int],
                      cfg: CauHinh, *, giay: float | None = None) -> SoDo:
    """Giữ nguyên các chi tiết có chỉ số trong `chi_so_khoa`, giác lại phần còn lại quanh chúng.

    Chi tiết khóa vào đề của nest như vùng cấm. Thứ tự chi tiết trong kết quả giống `vi_tri_hien_tai`, và sơ đồ
    không bị dời về x = 0. Sơ đồ hiện tại đã hợp lệ mà giác lại không ngắn hơn thì trả sơ đồ hiện tại.
    """
    hien_tai = tuple(vi_tri_hien_tai)
    _kiem_dau_vao(rap_cat, ty_le, hien_tai, cfg)
    for i in chi_so_khoa:
        if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(hien_tai):
            raise ValueError(f"chi_so_khoa có {i!r}, phải là số nguyên trong [0, {len(hien_tai) - 1}]")
    giu = set(chi_so_khoa)
    if len(giu) != len(chi_so_khoa):
        raise ValueError(f"chi_so_khoa bị trùng: {sorted(i for i, n in Counter(chi_so_khoa).items() if n > 1)}")
    khoa = [hien_tai[i] for i in sorted(giu)]
    if khoa:
        _kiem_manh_khoa(rap_cat, ty_le, khoa, cfg)

    sd_cu = _so_do(rap_cat, ty_le, hien_tai, cfg)
    kiem_cu = kiem_so_do_chi_tiet(rap_cat, sd_cu, cfg)
    if len(giu) == len(hien_tai):
        if not kiem_cu["hop_le"]:
            raise ValueError(f"Đã khóa mọi chi tiết nhưng sơ đồ không hợp lệ: {'; '.join(kiem_cu['loi'][:5])}")
        return sd_cu
    _kiem_soc_khoa(rap_cat, ty_le, khoa, cfg)

    # Hình đã nới khe riêng dùng cho cả vật cản lẫn chi tiết sắp giác, nên khe giữa hai bên luôn đủ
    rap_giac = ap_dung_khe_rieng(rap_cat, cfg) if cfg.khe_rieng else rap_cat
    de, co, goc_chung, nghieng = _de_va_co(rap_giac, ty_le, cfg, hien_tai, khoa)
    vat_can = [{"vertices": p["vertices"]} for p in _placements(hinh_theo_ma(rap_giac), khoa)]
    if vat_can:
        de["defects"] = de.get("defects", []) + vat_can
        de["defect_gap"] = float(cfg.bien_khe)
    dat = goi_nest(de, co, cfg, giay)
    if dat is None:
        if kiem_cu["hop_le"]:
            return sd_cu
        raise ValueError(f"Không xếp vừa phần còn lại quanh {len(khoa)} chi tiết đã khóa trong {cfg.dai_toi_da:g} mm. "
                         "Hãy mở khóa bớt hoặc tăng thời gian giác")

    moi = doc_vi_tri(dat, rap_giac, cfg, goc_chung, nghieng)
    sd_moi = _so_do(rap_cat, ty_le, _ghep(hien_tai, giu, moi), cfg)
    kiem_moi = kiem_so_do_chi_tiet(rap_cat, sd_moi, cfg)
    if kiem_cu["hop_le"] and not (kiem_moi["hop_le"] and sd_moi.dai < sd_cu.dai - NGAN_HON):
        return sd_cu
    if not kiem_moi["hop_le"]:
        raise RuntimeError(f"Sơ đồ giác lại không qua kiểm định: {'; '.join(kiem_moi['loi'][:5])}")
    return sd_moi


# --- 4. Nén chặt sơ đồ sẵn có ---

def nen_chat_so_do(rap_cat: Rap, ty_le: TyLe, vi_tri_hien_tai: Sequence[ViTri], cfg: CauHinh, *,
                   giay: float | None = None) -> SoDo:
    """Nén tiếp sơ đồ hiện tại bằng `nest --init`; chỉ thay khi kết quả hợp lệ và ngắn hơn, không thì trả nguyên.

    Sơ đồ hiện tại phải hợp lệ (ValueError nếu không). Nest từ chối sơ đồ thì báo qua `warnings` và trả nguyên.
    """
    hien_tai = tuple(vi_tri_hien_tai)
    _kiem_dau_vao(rap_cat, ty_le, hien_tai, cfg)
    sd_cu = _so_do(rap_cat, ty_le, hien_tai, cfg)
    kiem_cu = kiem_so_do_chi_tiet(rap_cat, sd_cu, cfg)
    if not kiem_cu["hop_le"]:
        raise ValueError(f"Sơ đồ hiện tại không hợp lệ, chưa nén được: {'; '.join(kiem_cu['loi'][:5])}")

    rap_giac = ap_dung_khe_rieng(rap_cat, cfg) if cfg.khe_rieng else rap_cat
    de, co, goc_chung, nghieng = _de_va_co(rap_giac, ty_le, cfg, hien_tai, ())
    # Vùng lỗi và lưới sọc gắn với tọa độ vải: khi đó không được dời cả sơ đồ theo x
    doi_duoc = not (cfg.vung_loi_vai or (cfg.chu_ky_soc_x > 0 and cfg.nhom_canh_soc))
    hinh_giac = hinh_theo_ma(rap_giac)
    xs = [x for vt in hien_tai for x, _ in dinh_dat(hinh_giac[vt.ma], vt)]
    lui = min(xs) if doi_duoc and min(xs) < 0 else 0.0  # hình đã nới khe có thể thò ra trước x = 0
    dau_vao = [replace(vt, tx=vt.tx - lui) for vt in hien_tai]
    de["L"] = max(float(de["L"]), max(xs) - lui + 1e-3)  # sơ đồ dài đúng dai_toi_da vẫn làm nghiệm đầu được
    try:
        dat = goi_nest(de, co, cfg, giay, khoi_tao=_placements(hinh_giac, dau_vao))
    except RuntimeError as e:
        warnings.warn(f"Không nén được sơ đồ, giữ nguyên: {e}", RuntimeWarning, stacklevel=2)
        return sd_cu
    if dat is None:
        return sd_cu

    moi = doc_vi_tri(dat, rap_giac, cfg, goc_chung, nghieng)
    if doi_duoc:
        hinh = hinh_theo_ma(rap_cat)
        x0 = min(x for vt in moi for x, _ in dinh_dat(hinh[vt.ma], vt))
        moi = tuple(replace(vt, tx=vt.tx - x0) for vt in moi)
    sd_moi = _so_do(rap_cat, ty_le, _ghep(hien_tai, set(), moi), cfg)
    if sd_moi.dai < sd_cu.dai - NGAN_HON and kiem_so_do_chi_tiet(rap_cat, sd_moi, cfg)["hop_le"]:
        return sd_moi
    return sd_cu
