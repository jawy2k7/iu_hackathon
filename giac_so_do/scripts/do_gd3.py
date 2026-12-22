"""GĐ 3 (Bước 11): Benchmark định lượng so sánh trước/sau (Bước 10), 3 đề quần 4 size thật,
4 chế độ quy tắc vải (Bước 9) và vẽ biểu đồ tổng hợp.

Chạy (trong giac_so_do/):
    .venv/bin/python scripts/do_gd3.py
Vẽ lại biểu đồ từ kết quả đã lưu (dùng matplotlib từ cache uv, không sửa pyproject.toml):
    MPLCONFIGDIR=/tmp/mpl uv run --offline --with matplotlib python scripts/do_gd3.py --chi-ve
"""
from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

GOC_GIAC = Path(__file__).resolve().parents[1]
if str(GOC_GIAC) not in sys.path:
    sys.path.insert(0, str(GOC_GIAC))

from giac.cau_hinh import GOC_REPO, CauHinh  # noqa: E402
from giac.doc_rap import doc_rap  # noqa: E402
from giac.kiem_tra import kiem_so_do, kiem_tra  # noqa: E402
from giac.quy_tac import ap_dung_do_co, giac_co_quy_tac  # noqa: E402
from giac.rap_mau import tao_rap_mau  # noqa: E402
from giac.ty_le import dien_tich as dt_ty_le  # noqa: E402
from giac.vong_lap import toi_uu  # noqa: E402
from giac.xuat import luu_vet_ke_hoach, xuat  # noqa: E402

DON_CHINH = {"S": 100, "M": 250, "L": 200, "XL": 50}
DON_DOI = {"S": 120, "M": 290, "L": 200, "XL": 50}
DE_QUAN_THAT = ("set_000000", "set_000100", "set_000200")
TY_LE_QUY_TAC = (1, 1, 1, 1)

MAU = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
CHU, CHU_PHU, LUOI, XAM = "#191919", "#555555", "#e5e5e5", "#b3b3b3"


def _thong_ke_ke_hoach(rap, ke_hoach, da_giac, cfg: CauHinh) -> tuple[float, int, float, float]:
    """Trả về (tổng vải m, số bàn, chi phí đồng, hiệu suất trung bình có trọng số lớp)."""
    tong_vai = sum(lop * (da_giac[r].dai + cfg.dau_ban) / 1000.0 for r, (lop, _) in ke_hoach.items())
    so_ban = sum(b for _, b in ke_hoach.values())
    chi_phi = tong_vai * cfg.gia_vai + so_ban * cfg.chi_phi_ban
    dt_cat = sum(lop * dt_ty_le(rap, r, cfg) for r, (lop, _) in ke_hoach.items())
    dt_vai = sum(lop * da_giac[r].dai * cfg.kho_vai for r, (lop, _) in ke_hoach.items())
    hs_tb = dt_cat / dt_vai if dt_vai > 0 else 0.0
    return tong_vai, so_ban, chi_phi, hs_tb


def _chay_ke_hoach(
    ten: str,
    nhom: str,
    bo_du_lieu: str,
    rap,
    file_rap: Path,
    cfg: CauHinh,
    thu_muc_xuat: Path | None = None,
    ghi_chu_them: str = "",
) -> dict[str, Any]:
    """Chạy `toi_uu`, kiểm chứng `kiem_tra`, xuất file nếu cần, và trả dòng kết quả."""
    nhat_ky: list[str] = []
    t0 = time.monotonic()
    ke_hoach, da_giac, xong = toi_uu(rap, cfg, uu_tien="re_nhat", in_ra=nhat_ky.append)
    giay = time.monotonic() - t0
    if not ke_hoach:
        raise RuntimeError(f"[{ten}] Không tìm được kế hoạch cắt!")
    loi = kiem_tra(rap, ke_hoach, da_giac, cfg)
    if loi:
        raise RuntimeError(f"[{ten}] Verifier báo {len(loi)} lỗi: {loi[:5]}")

    tong_vai, so_ban, chi_phi, hs_tb = _thong_ke_ke_hoach(rap, ke_hoach, da_giac, cfg)
    hit = miss = None
    for dong in nhat_ky:
        m = re.search(r"dùng lại (\d+) sơ đồ, giác mới (\d+)", dong)
        if m:
            hit, miss = int(m.group(1)), int(m.group(2))

    if thu_muc_xuat is not None:
        thu_muc_xuat.mkdir(parents=True, exist_ok=True)
        so_do_json = []
        for idx, (r, (lop, ban)) in enumerate(ke_hoach.items(), 1):
            sd = da_giac[r]
            xuat(sd, rap, cfg, thu_muc_xuat / f"so_do_{idx}")
            so_do_json.append({
                "ty_le": dict(zip(cfg.sizes, r)),
                "lop": lop,
                "ban": ban,
                "dai_mm": sd.dai,
                "hieu_suat": sd.hieu_suat,
                "file": f"so_do_{idx}.dxf",
                "file_plt": f"so_do_{idx}.plt",
            })
        tom_tat = {
            "rap": str(file_rap),
            "uu_tien": "re_nhat",
            "dung_tu_nhien": xong,
            "so_lan_giac": len(da_giac),
            "giay": round(giay, 2),
            "tong_vai_m": tong_vai,
            "so_ban": so_ban,
            "chi_phi_dong": chi_phi,
            "hop_le": True,
            "loi": [],
            "so_do": so_do_json,
            "da_giac": [
                {"ty_le": dict(zip(cfg.sizes, r)),
                 "dai_mm": sd.dai if math.isfinite(sd.dai) else None,
                 "hieu_suat": sd.hieu_suat}
                for r, sd in da_giac.items()
            ],
            "cau_hinh": dataclasses.asdict(cfg),
            "luu_vet": luu_vet_ke_hoach(file_rap, cfg),
        }
        (thu_muc_xuat / "ke_hoach.json").write_text(json.dumps(tom_tat, ensure_ascii=False, indent=1), encoding="utf-8")

    ghi_chu = ghi_chu_them
    if hit is not None:
        chi_tiet_cache = f"cache hit={hit}, miss={miss}"
        ghi_chu = f"{ghi_chu}; {chi_tiet_cache}" if ghi_chu else chi_tiet_cache

    ket_qua = {
        "nhom": nhom,
        "ten": ten,
        "bo_du_lieu": bo_du_lieu,
        "giay": round(giay, 2),
        "so_lan_giac": len(da_giac),
        "dung_tu_nhien": xong,
        "dai_hoac_tong_vai": round(tong_vai, 3),
        "don_vi_dai": "m_tong_vai",
        "so_ban": so_ban,
        "chi_phi_dong": round(chi_phi, 0),
        "hieu_suat_pct": round(hs_tb * 100.0, 2),
        "so_loi": len(loi),
        "cache_hit": hit,
        "cache_miss": miss,
        "ghi_chu": ghi_chu,
    }
    print(f"  [{nhom}] {ten:<30} | {giay:6.2f}s | {len(da_giac):2d} sơ đồ | "
          f"vải {tong_vai:6.2f} m | {so_ban} bàn | HS {hs_tb * 100:5.2f}% | lỗi={len(loi)} | {ghi_chu}")
    return ket_qua


def chay_thuc_nghiem(thu_muc_gd3: Path) -> list[dict[str, Any]]:
    """Chạy đủ 3 nhóm thực nghiệm GĐ 3 và trả về danh sách bản ghi."""
    thu_muc_gd3.mkdir(parents=True, exist_ok=True)
    ket_qua: list[dict[str, Any]] = []

    # Chuẩn bị rập áo thun mẫu
    file_rap_mau = thu_muc_gd3 / "rap_mau.dxf"
    tao_rap_mau(str(file_rap_mau), list(DON_CHINH))
    rap_mau = doc_rap(str(file_rap_mau), list(DON_CHINH))

    print("=== 1. So sánh Cơ sở GĐ 1 vs Tối ưu Bước 10 (rập áo thun mẫu, giay=2s, so_lan_giac=20) ===")
    cfg_gd1 = CauHinh(
        don_hang=dict(DON_CHINH),
        giay_moi_so_do=2.0,
        so_lan_giac=20,
        dung_uoc_tinh_thong_minh=False,
        giay_nhanh=None,
        song_song_so_do=1,
        thu_muc_cache=None,
    )
    ket_qua.append(_chay_ke_hoach(
        "Cơ sở GĐ 1 (+1%, 1 pha)", "buoc10", "rap_mau.dxf", rap_mau, file_rap_mau, cfg_gd1,
        thu_muc_xuat=thu_muc_gd3 / "ao_gd1", ghi_chu_them="ước tính +1%, không cache",
    ))

    thu_muc_cache = thu_muc_gd3 / "cache_b10"
    if thu_muc_cache.exists():
        shutil.rmtree(thu_muc_cache)

    cfg_b10_lanh = CauHinh(
        don_hang=dict(DON_CHINH),
        giay_moi_so_do=2.0,
        so_lan_giac=20,
        dung_uoc_tinh_thong_minh=True,
        giay_nhanh=1.0,
        song_song_so_do=2,
        thu_muc_cache=str(thu_muc_cache),
    )
    ket_qua.append(_chay_ke_hoach(
        "Bước 10 (lạnh)", "buoc10", "rap_mau.dxf", rap_mau, file_rap_mau, cfg_b10_lanh,
        thu_muc_xuat=thu_muc_gd3 / "ao_b10_lanh", ghi_chu_them="Ridge + 2 pha (1s/2s) + 2 luồng sơ đồ",
    ))

    cfg_b10_am = dataclasses.replace(cfg_b10_lanh, don_hang=dict(DON_DOI))
    ket_qua.append(_chay_ke_hoach(
        "Bước 10 (ấm - đổi đơn)", "buoc10", "rap_mau.dxf", rap_mau, file_rap_mau, cfg_b10_am,
        thu_muc_xuat=thu_muc_gd3 / "ao_b10_am", ghi_chu_them="đổi đơn S120/M290/L200/XL50 (660 áo), dùng cache",
    ))

    print("\n=== 2. Quy trình đầy đủ trên 3 đề quần 4 size thật (ITHackathon/train, khổ 1500 mm) ===")
    thu_muc_dxf = thu_muc_gd3 / "dxf"
    for ten_de in DE_QUAN_THAT:
        file_dxf = thu_muc_dxf / f"{ten_de}_4size.dxf"
        if not file_dxf.exists():
            from tao_bo_da_size import chuyen_json_sang_dxf_4size
            chuyen_json_sang_dxf_4size(GOC_REPO.parent / "ITHackathon" / "train" / f"{ten_de}.json", file_dxf)
        rap_quan = doc_rap(str(file_dxf), list(DON_CHINH))
        cfg_quan = CauHinh(
            don_hang=dict(DON_CHINH),
            kho_vai=1500.0,
            dai_toi_da=6000.0,
            ao_toi_da=6,
            giay_moi_so_do=2.0,
            so_lan_giac=15,
            dung_uoc_tinh_thong_minh=True,
            giay_nhanh=1.0,
            song_song_so_do=2,
        )
        ket_qua.append(_chay_ke_hoach(
            f"{ten_de} (4 size)", "de_that", file_dxf.name, rap_quan, file_dxf, cfg_quan,
            thu_muc_xuat=thu_muc_gd3 / ten_de, ghi_chu_them="khổ 1500 mm, khe >= 1,0005 mm",
        ))

    print("\n=== 3. Kiểm chứng 4 chế độ quy tắc vải Bước 9 (rập mẫu, sơ đồ 1S 1M 1L 1XL) ===")
    cau_hinh_qt: list[tuple[str, CauHinh, str]] = [
        ("Vải trơn 2 chiều (0°/180°)",
         CauHinh(don_hang=dict(DON_CHINH), giay_moi_so_do=2.0, che_do_canh_soi="hai_chieu"),
         "hai_chieu"),
        ("Vải 1 chiều (0°)",
         CauHinh(don_hang=dict(DON_CHINH), giay_moi_so_do=2.0, che_do_canh_soi="mot_chieu"),
         "mot_chieu"),
        ("Nghiêng canh sợi ±2°",
         CauHinh(don_hang=dict(DON_CHINH), giay_moi_so_do=2.0, che_do_canh_soi="nghieng_nhe", nghieng_toi_da=2.0),
         "nghieng_nhe 2°"),
        ("Co 2% + ép keo + lệch màu",
         CauHinh(don_hang=dict(DON_CHINH), giay_moi_so_do=2.0, che_do_canh_soi="hai_chieu",
                 do_co_x=0.02, do_co_y=0.02, nhom_ep_keo=("TAY", "TAY_LAT", "VIEN_CO"),
                 chong_lech_mau=True, ao_moi_doan=2),
         "do_co 2% + ep_keo(TAY,TAY_LAT,VIEN_CO) + chong_lech_mau(2 áo/đoạn)"),
    ]
    for nhan, cfg_qt, mo_ta in cau_hinh_qt:
        rap_cat = ap_dung_do_co(rap_mau, cfg_qt) if (cfg_qt.do_co_x or cfg_qt.do_co_y) else rap_mau
        cfg_chay = dataclasses.replace(cfg_qt, do_co_x=0.0, do_co_y=0.0) if (cfg_qt.do_co_x or cfg_qt.do_co_y) else cfg_qt
        t0 = time.monotonic()
        sd = giac_co_quy_tac(rap_cat, TY_LE_QUY_TAC, cfg_chay)
        giay = time.monotonic() - t0
        loi = kiem_so_do(rap_cat, sd, cfg_chay)
        if loi or not math.isfinite(sd.dai):
            raise RuntimeError(f"[{nhan}] Kiểm chứng quy tắc vải thất bại: {loi[:5]}")
        ket_qua.append({
            "nhom": "quy_tac_vai",
            "ten": nhan,
            "bo_du_lieu": "rap_mau.dxf (1S 1M 1L 1XL)",
            "giay": round(giay, 2),
            "so_lan_giac": 1,
            "dung_tu_nhien": True,
            "dai_hoac_tong_vai": round(sd.dai / 1000.0, 4),
            "don_vi_dai": "m_so_do",
            "so_ban": 1,
            "chi_phi_dong": 0,
            "hieu_suat_pct": round(sd.hieu_suat * 100.0, 2),
            "so_loi": len(loi),
            "cache_hit": None,
            "cache_miss": None,
            "ghi_chu": mo_ta,
        })
        print(f"  [quy_tac_vai] {nhan:<30} | {giay:6.2f}s | dài {sd.dai / 1000:.3f} m | "
              f"HS {sd.hieu_suat * 100:5.2f}% | lỗi={len(loi)}")

    return ket_qua


def ghi_csv_va_json(ket_qua: list[dict[str, Any]], thu_muc_gd3: Path) -> tuple[Path, Path]:
    """Lưu kết quả benchmark ra `so_sanh_gd3.csv` và `so_sanh_gd3.json`."""
    thu_muc_gd3.mkdir(parents=True, exist_ok=True)
    truong = [
        "nhom", "ten", "bo_du_lieu", "giay", "so_lan_giac", "dung_tu_nhien",
        "dai_hoac_tong_vai", "don_vi_dai", "so_ban", "chi_phi_dong",
        "hieu_suat_pct", "so_loi", "cache_hit", "cache_miss", "ghi_chu",
    ]
    file_csv = thu_muc_gd3 / "so_sanh_gd3.csv"
    with file_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=truong)
        w.writeheader()
        for dong in ket_qua:
            w.writerow(dong)
    file_json = thu_muc_gd3 / "so_sanh_gd3.json"
    file_json.write_text(json.dumps(ket_qua, ensure_ascii=False, indent=2), encoding="utf-8")
    return file_csv, file_json


def _so_vn(x: float, k: int = 1) -> str:
    return f"{x:.{k}f}".replace(".", ",")


def _doc_so_do_dxf(file_dxf: Path) -> list[tuple[str, list[tuple[float, float]]]]:
    """Đọc lại các đa giác cắt từ file DXF do `giac/xuat.py` ghi."""
    import ezdxf

    ra, cho = [], None
    for e in ezdxf.readfile(file_dxf).modelspace():
        if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "CAT":
            cho = [(p[0], p[1]) for p in e.get_points("xy")]
        elif e.dxftype() == "TEXT" and e.dxf.layer == "CHU" and cho is not None:
            ra.append((e.dxf.text.split()[-1], cho))
            cho = None
    return ra


def ve_bieu_do(ket_qua: list[dict[str, Any]], file_png: Path, thu_muc_gd3: Path) -> bool:
    """Vẽ biểu đồ 4 ô so sánh GĐ 3 ra `file_png`. Trả True nếu vẽ được bằng matplotlib."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Patch, Polygon
    except ImportError:
        print("Chưa có matplotlib trong môi trường hiện tại; chạy `uv run --offline --with matplotlib "
              "python scripts/do_gd3.py --chi-ve` để vẽ PNG.", file=sys.stderr)
        return False

    b10 = [r for r in ket_qua if r["nhom"] == "buoc10"]
    de_that = [r for r in ket_qua if r["nhom"] == "de_that"]
    qt = [r for r in ket_qua if r["nhom"] == "quy_tac_vai"]

    fig, axs = plt.subplots(2, 2, figsize=(13.6, 8.8), facecolor="white")
    plt.subplots_adjust(hspace=0.38, wspace=0.26, top=0.90, bottom=0.08, left=0.07, right=0.97)

    # --- Panel (a): Tăng tốc Bước 10 ---
    ax = axs[0, 0]
    nhan_b10 = ["Cơ sở GĐ 1\n(+1%, 1 pha, 600 áo)", "Bước 10 lạnh\n(600 áo)", "Bước 10 ấm\n(đổi đơn 660 áo)"]
    giay_b10 = [r["giay"] for r in b10]
    mau_b10 = [XAM, MAU[0], MAU[2]]
    bars = ax.bar(nhan_b10, giay_b10, color=mau_b10, width=0.50, zorder=3)
    t_goc = giay_b10[0] if giay_b10 else 1.0
    for bar, r in zip(bars, b10):
        h = bar.get_height()
        toc_do = f" ({t_goc / max(h, 0.01):.1f}×)" if h < t_goc * 0.95 else ""
        cache_tag = f" · hit {r['cache_hit']}" if r.get("cache_hit") else ""
        ax.text(bar.get_x() + bar.get_width() / 2, h + max(giay_b10) * 0.03,
                f"{_so_vn(h, 2)} s{toc_do}\n{r['so_lan_giac']} lượt · HS {_so_vn(r['hieu_suat_pct'], 1)}%{cache_tag}",
                ha="center", va="bottom", fontsize=8.3, color=CHU)
    ax.set_ylim(0, max(giay_b10) * 1.28)
    ax.set_ylabel("Thời gian chạy (giây)", color=CHU_PHU, fontsize=9.5)
    ax.set_title("(a) Tăng tốc Bước 10 — Rập áo thun mẫu (giay=2s)", loc="left", fontsize=10.5, fontweight="bold", color=CHU)
    ax.grid(axis="y", color=LUOI, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    # --- Panel (b): 4 chế độ quy tắc vải Bước 9 ---
    ax = axs[0, 1]
    nhan_qt = ["Trơn 2 chiều\n(0° / 180°)", "Vải 1 chiều\n(0°)", "Nghiêng nhẹ\n(±2°)", "Co 2% + ép keo\n+ lệch màu"]
    dai_qt = [r["dai_hoac_tong_vai"] for r in qt]
    mau_qt = [MAU[0], MAU[1], MAU[2], MAU[3]]
    y_pos = list(range(len(qt)))
    bars = ax.barh(y_pos, dai_qt, color=mau_qt, height=0.55, zorder=3)
    ax.set_yticks(y_pos)
    ax.set_yticklabels(nhan_qt, fontsize=8.8)
    ax.invert_yaxis()
    dai_max_qt = max(dai_qt) if dai_qt else 3.0
    for bar, r in zip(bars, qt):
        w = bar.get_width()
        ax.text(w + dai_max_qt * 0.02, bar.get_y() + bar.get_height() / 2,
                f"{_so_vn(w, 3)} m · HS {_so_vn(r['hieu_suat_pct'], 1)}% · 0 lỗi",
                va="center", ha="left", fontsize=8.5, color=CHU)
    ax.set_xlim(0, dai_max_qt * 1.48)
    ax.set_xlabel("Chiều dài sơ đồ 1S·1M·1L·1XL (m)", color=CHU_PHU, fontsize=9.5)
    ax.set_title("(b) Kiểm chứng 4 quy tắc vải Bước 9 (khe ≥ 1,0005 mm)", loc="left", fontsize=10.5, fontweight="bold", color=CHU)
    ax.grid(axis="x", color=LUOI, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    # --- Panel (c): 3 đề quần 4 size thật ---
    ax = axs[1, 0]
    nhan_de = [r["ten"].replace(" (4 size)", "") for r in de_that]
    hs_de = [r["hieu_suat_pct"] for r in de_that]
    bars = ax.bar(nhan_de, hs_de, color=[MAU[0], MAU[4], MAU[6]], width=0.50, zorder=3)
    for bar, r in zip(bars, de_that):
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 1.4,
                f"{_so_vn(h, 1)}%\n{_so_vn(r['dai_hoac_tong_vai'], 1)} m · {r['so_ban']} bàn\n{_so_vn(r['giay'], 1)} s · 0 lỗi",
                ha="center", va="bottom", fontsize=8.3, color=CHU)
    ax.set_ylim(0, 108)
    ax.set_ylabel("Hiệu suất sử dụng vải (%)", color=CHU_PHU, fontsize=9.5)
    ax.set_title("(c) Quy trình đầy đủ trên 3 đề quần 4 size thật (khổ 1,5 m)", loc="left", fontsize=10.5, fontweight="bold", color=CHU)
    ax.grid(axis="y", color=LUOI, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

    # --- Panel (d): Trực quan hóa 1 sơ đồ quần 4 size thật đọc ngược từ DXF xuất ---
    ax = axs[1, 1]
    thu_muc_mau = thu_muc_gd3 / DE_QUAN_THAT[0]
    kh_file = thu_muc_mau / "ke_hoach.json"
    if kh_file.exists():
        kh = json.loads(kh_file.read_text(encoding="utf-8"))
        sd0 = kh["so_do"][0]
        kho = kh["cau_hinh"]["kho_vai"]
        sizes = list(kh["cau_hinh"]["don_hang"])
        mau_size = {s: MAU[i % len(MAU)] for i, s in enumerate(sizes)}
        for size, dinh in _doc_so_do_dxf(thu_muc_mau / sd0["file"]):
            ax.add_patch(Polygon(dinh, closed=True, facecolor=mau_size.get(size, MAU[0]),
                                 edgecolor="white", linewidth=0.5))
        ax.add_patch(Polygon([(0, 0), (sd0["dai_mm"], 0), (sd0["dai_mm"], kho), (0, kho)],
                             closed=True, fill=False, edgecolor=CHU_PHU, linewidth=1.0))
        ty_le_chu = " ".join(f"{n}{s}" for s, n in sd0["ty_le"].items() if n)
        ax.set_xlim(-30, sd0["dai_mm"] + 30)
        ax.set_ylim(-30, kho + 30)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(
            f"(d) Sơ đồ 1 đề thật {DE_QUAN_THAT[0]} (đọc ngược từ DXF)\n"
            f"Tỷ lệ {ty_le_chu} · dài {_so_vn(sd0['dai_mm'] / 1000, 3)} m · HS {_so_vn(sd0['hieu_suat'] * 100, 1)}%",
            loc="center", fontsize=9.8, fontweight="bold", color=CHU, pad=8,
        )
        ax.legend(handles=[Patch(facecolor=mau_size[s], label=f"Size {s}") for s in sizes],
                  loc="lower center", bbox_to_anchor=(0.5, -0.14), ncol=len(sizes), frameon=False, fontsize=8.8)
    else:
        ax.text(0.5, 0.5, "Chưa có sơ đồ DXF mẫu", ha="center", va="center")
        ax.axis("off")

    fig.suptitle("Giai đoạn 3 — Đánh giá định lượng hệ thống chia đơn & giác sơ đồ (Bước 9–11, 0 lỗi verifier)",
                 fontsize=12.5, fontweight="bold", color=CHU, y=0.965)
    file_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(file_png, dpi=160, facecolor="white")
    plt.close(fig)
    print(f"Đã vẽ biểu đồ so sánh tại {file_png}")
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Benchmark định lượng GĐ 3 và vẽ biểu đồ so sánh")
    ap.add_argument("--ra", type=Path, default=GOC_GIAC / "ket_qua" / "gd3", help="thư mục lưu kết quả GĐ 3")
    ap.add_argument("--hinh", type=Path, default=GOC_REPO / "results" / "fig" / "giac_so_do_gd3_so_sanh.png",
                    help="đường dẫn ảnh PNG biểu đồ so sánh")
    ap.add_argument("--chi-ve", action="store_true", help="chỉ đọc so_sanh_gd3.json đã có để vẽ lại biểu đồ")
    a = ap.parse_args(argv)

    file_json = a.ra / "so_sanh_gd3.json"
    if a.chi_ve:
        if not file_json.exists():
            print(f"Chưa có {file_json}, hãy chạy không có --chi-ve trước.", file=sys.stderr)
            return 1
        ket_qua = json.loads(file_json.read_text(encoding="utf-8"))
    else:
        ket_qua = chay_thuc_nghiem(a.ra)
        file_csv, file_json = ghi_csv_va_json(ket_qua, a.ra)
        print(f"\nĐã lưu bảng số liệu tại {file_csv}")

    ve_bieu_do(ket_qua, a.hinh, a.ra)
    return 0


if __name__ == "__main__":
    sys.exit(main())
