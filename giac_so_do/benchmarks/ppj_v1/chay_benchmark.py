"""Trình chạy benchmark toàn diện PPJ-Bench v1 (ESICUP SOTA + 4/6 chế độ canh sợi × 3 seed + PO doanh nghiệp).

Chạy hoàn toàn bằng môi trường chuẩn `giac_so_do/.venv/bin/python` (không cần GarmentCode khi đo):
    .venv/bin/python benchmarks/ppj_v1/chay_benchmark.py --track all --tang core

Các track:
- `esicup`: 7 bộ chuẩn quốc tế ESICUP (trousers, shirts, swim, albano, mao, marques, dagli) × 3 chế độ × 3 seed.
- `grain`: 12 mã PPJ-Core (hoặc 60 mã PPJ-Full) × 6 cấu hình canh sợi (hai_chieu, mot_chieu,
  nghieng ±1°/±2°/±3°, cung_chieu_ao) × 3 seed cố định (1, 2, 3), kiểm định cứng 100% qua verifier.py.
- `po`: 12 kịch bản đơn hàng xuất khẩu PPJ (PO_BELL / PO_BROKEN / PO_BULK) × 4 chế độ canh sợi,
  đo tổng mét vải, số bàn, chi phí VNĐ/PO, thời gian và 100% hợp lệ `kiem_tra`.

Mọi ca đều ghi checkpoint ngay sau khi hoàn tất (`--tiep-tuc` tự bỏ qua ca đã xong).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import statistics
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
from typing import Any, Sequence

GOC_GIAC = Path(__file__).resolve().parents[2]
GOC_REPO = GOC_GIAC.parent
THU_MUC_DATA_MAC_DINH = GOC_GIAC / "ket_qua" / "ppj_v1"

if str(GOC_GIAC) not in sys.path:
    sys.path.insert(0, str(GOC_GIAC))
if str(GOC_REPO) not in sys.path:
    sys.path.insert(0, str(GOC_REPO))

from benchmarks.ppj_v1.danh_muc import (  # noqa: E402
    CHE_DO_CANH_SOI_BENCH,
    CHE_DO_CHINH_4,
    PHAN_KHOI_PPJ,
    SEED_CORE,
    MaHangPPJ,
    lay_danh_muc,
)
from giac.cau_hinh import NEST, CauHinh  # noqa: E402
from giac.doc_rap import doc_rap  # noqa: E402
from giac.kiem_tra import kiem_so_do, kiem_tra  # noqa: E402
from giac.quy_tac import ap_dung_do_co, giac_co_quy_tac  # noqa: E402
from giac.ty_le import dien_tich as dt_ty_le  # noqa: E402
from giac.vong_lap import toi_uu  # noqa: E402
from src.verifier import verify  # noqa: E402


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _xac_minh_manifest(thu_muc: Path, danh_muc: Sequence[MaHangPPJ]) -> dict[str, Any]:
    """Đọc manifest.json và kiểm SHA-256 mọi file DXF cần dùng để bảo đảm bộ đề bất biến."""
    mp = thu_muc / "manifest.json"
    if not mp.exists():
        raise FileNotFoundError(f"Chưa có {mp}. Hãy chạy sinh_du_lieu.py trước.")
    manifest = json.loads(mp.read_text(encoding="utf-8"))
    theo_ma = {m["ma"]: m for m in manifest["ma_hang"]}
    for mh in danh_muc:
        if mh.ma not in theo_ma:
            raise ValueError(f"Manifest thiếu mã hàng {mh.ma} (hãy chạy lại sinh_du_lieu.py --tang {mh.tang})")
        dxf = thu_muc / theo_ma[mh.ma]["file_dxf"]
        if not dxf.exists():
            raise FileNotFoundError(f"Thiếu file DXF {dxf}")
        if _sha256(dxf) != theo_ma[mh.ma]["sha256"]:
            raise ValueError(f"Sai SHA-256 của {dxf}: bộ đề đã bị thay đổi!")
    return manifest


def _doc_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    kq: list[dict[str, Any]] = []
    for dong in path.read_text(encoding="utf-8").splitlines():
        dong = dong.strip()
        if dong:
            kq.append(json.loads(dong))
    return kq


def _ghi_them_jsonl(path: Path, ban_ghi: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(ban_ghi, ensure_ascii=False) + "\n")


def _thong_ke_nhom(gia_tri: Sequence[float]) -> dict[str, float]:
    """Trung vị, IQR, min, max, CV% trên tập seed (lọc bỏ giá trị inf/nan)."""
    sach = sorted(v for v in gia_tri if math.isfinite(v))
    if not sach:
        return {"median": math.nan, "mean": math.nan, "iqr": math.nan, "cv_pct": math.nan, "min": math.nan, "max": math.nan}
    med = statistics.median(sach)
    mean = statistics.fmean(sach)
    if len(sach) >= 4:
        qs = statistics.quantiles(sach, n=4)
        iqr = qs[2] - qs[0]
    elif len(sach) >= 2:
        iqr = sach[-1] - sach[0]
    else:
        iqr = 0.0
    sd = statistics.stdev(sach) if len(sach) >= 2 else 0.0
    cv = (sd / mean * 100.0) if mean > 0 else 0.0
    return {
        "median": round(med, 6),
        "mean": round(mean, 6),
        "iqr": round(iqr, 6),
        "cv_pct": round(cv, 3),
        "min": round(sach[0], 6),
        "max": round(sach[-1], 6),
    }


# =============================================================================
# TRACK 1: ESICUP SOTA ĐỐI CHỨNG QUỐC TẾ
# =============================================================================
def chay_track_esicup(
    thu_muc_data: Path,
    thu_muc_kq: Path,
    manifest: dict[str, Any],
    seeds: Sequence[int],
    giay: float,
    luong: int,
    tiep_tuc: bool,
) -> list[dict[str, Any]]:
    """Chạy trực tiếp lõi C++ `nest` trên 7 bộ ESICUP (chuẩn ESICUP + 1 chiều + nghiêng ±2°)."""
    file_log = thu_muc_kq / "esicup_raw.jsonl"
    da_xong = _doc_jsonl(file_log) if tiep_tuc else []
    if not tiep_tuc and file_log.exists():
        file_log.unlink()
    khoa_da_xong = {(r["ten"], r["che_do"], r["seed"]) for r in da_xong}

    che_do_es = (
        ("chuan_esicup", None),  # dùng đúng góc chuẩn ESICUP (0/180 hoặc 0/90/180/270)
        ("hai_chieu", ["--grain"]),
        ("mot_chieu", ["--one-way"]),
        ("nghieng_2", ["--grain", "--tilt", "2.0"]),
    )

    tong_ca = len(manifest["esicup_sota"]) * len(che_do_es) * len(seeds)
    dem = 0
    print(f"\n=== TRACK 1: ESICUP SOTA ({len(manifest['esicup_sota'])} bộ × {len(che_do_es)} chế độ × {len(seeds)} seed = {tong_ca} ca) ===")

    for es in manifest["esicup_sota"]:
        ten = es["ten"]
        de_path = thu_muc_data / es["file_json"]
        de = json.loads(de_path.read_text(encoding="utf-8"))
        goc_4 = len(es["goc_esicup"]) == 4

        for ten_cd, co_mac in che_do_es:
            # Nếu bộ ESICUP gốc đã là 2 góc (0/180), bỏ qua bản trùng `chuan_esicup` với `hai_chieu`
            if ten_cd == "chuan_esicup" and not goc_4:
                continue
            co = [] if ten_cd == "chuan_esicup" else list(co_mac or [])
            for seed in seeds:
                dem += 1
                if (ten, ten_cd, seed) in khoa_da_xong:
                    continue
                t0 = time.monotonic()
                with tempfile.TemporaryDirectory() as tmp:
                    ra = Path(tmp) / "out.json"
                    bc = Path(tmp) / "rep.json"
                    lenh = [
                        str(NEST), str(de_path), str(ra),
                        "--sets", "1", *co,
                        "--gap", "1.0005",
                        "--time", str(giay),
                        "--threads", str(luong),
                        "--seed", str(seed),
                        "--quiet", "--report", str(bc),
                    ]
                    kq = subprocess.run(lenh, capture_output=True, text=True, timeout=giay + 60)
                    thoi_gian = time.monotonic() - t0
                    hop_le = False
                    loi: list[str] = []
                    dai_mm = math.inf
                    hieu_suat = 0.0
                    if kq.returncode == 0 and bc.exists() and ra.exists():
                        rep = json.loads(bc.read_text(encoding="utf-8"))
                        if rep.get("status") == "ok":
                            sol = json.loads(ra.read_text(encoding="utf-8"))
                            v_res = verify(de, sol, gap=1.0005)
                            loi = [e["message"] for e in v_res["errors"]]
                            hop_le = not loi
                            xs = [pt[0] for pl in sol["placements"] for pt in pl["vertices"]]
                            dai_mm = max(xs) if xs else math.inf
                            hieu_suat = (es["tong_dt_m2"] * 1e6) / (dai_mm * es["kho_mm"]) if math.isfinite(dai_mm) else 0.0

                sota0 = es["sota_hieu_suat_khe0"]
                sota1_uoc = sota0 * (1.0 - es["hao_khe_1mm_uoc_luong"])
                ban_ghi = {
                    "ten": ten,
                    "phan_khoi": es["phan_khoi"],
                    "che_do": ten_cd,
                    "seed": seed,
                    "so_manh": es["so_manh"],
                    "kho_mm": es["kho_mm"],
                    "dai_mm": round(dai_mm, 3) if math.isfinite(dai_mm) else None,
                    "hieu_suat": round(hieu_suat, 6),
                    "sota_khe0": sota0,
                    "sota_khe1_uoc": round(sota1_uoc, 6),
                    "lech_vs_sota_khe1_pct": round((hieu_suat - sota1_uoc) * 100.0, 2) if hop_le else None,
                    "hop_le": hop_le,
                    "so_loi": len(loi),
                    "giay": round(thoi_gian, 2),
                }
                _ghi_them_jsonl(file_log, ban_ghi)
                da_xong.append(ban_ghi)
                khoa_da_xong.add((ten, ten_cd, seed))
                trang_thai = "OK" if hop_le else f"FAIL({len(loi)})"
                print(f"  [ESICUP] {ten:<9} {ten_cd:<13} s={seed} | hs={hieu_suat * 100:5.2f}% "
                      f"(SOTA~khe1={sota1_uoc * 100:5.2f}%) | {dai_mm:7.1f}mm | {thoi_gian:4.1f}s | {trang_thai}")
    return da_xong


# =============================================================================
# TRACK 2: CHẨN ĐOÁN 6 CẤU HÌNH CANH SỢI × 3 SEED TRÊN PPJ-CORE / PPJ-FULL
# =============================================================================
def _cfg_cho_ma_hang(
    mh: MaHangPPJ,
    che_do_canh_soi: str,
    nghieng: float,
    giay_loi: float,
    luong: int,
    seed: int,
    don_hang: dict[str, int] | None = None,
) -> CauHinh:
    return CauHinh(
        don_hang=don_hang or {s: 100 for s in mh.sizes},
        kho_vai=mh.kho_vai,
        dai_toi_da=mh.dai_toi_da,
        lop_toi_da=mh.lop_toi_da,
        ao_toi_da=mh.ao_toi_da,
        gia_vai=mh.gia_vai,
        chi_phi_ban=mh.chi_phi_ban,
        giay_moi_so_do=giay_loi,
        luong=luong,
        seed=seed,
        che_do_canh_soi=che_do_canh_soi,
        nghieng_toi_da=nghieng,
        do_co_x=mh.do_co_x,
        do_co_y=mh.do_co_y,
        nhom_ep_keo=mh.nhom_ep_keo,
        chong_lech_mau=mh.chong_lech_mau,
        ao_moi_doan=mh.ao_moi_doan,
    )


def chay_track_grain(
    thu_muc_data: Path,
    thu_muc_kq: Path,
    manifest: dict[str, Any],
    danh_muc: Sequence[MaHangPPJ],
    che_do_ds: Sequence[tuple[str, str, float]],
    seeds: Sequence[int],
    giay_loi: float,
    luong: int,
    tiep_tuc: bool,
) -> list[dict[str, Any]]:
    """Đo định lượng tất cả chế độ canh sợi × 3 seed trên từng mã hàng PPJ, kiểm định 100% verifier.py."""
    file_log = thu_muc_kq / "grain_raw.jsonl"
    da_xong = _doc_jsonl(file_log) if tiep_tuc else []
    if not tiep_tuc and file_log.exists():
        file_log.unlink()
    khoa_da_xong = {(r["ma_hang"], r["nhan_che_do"], r["seed"]) for r in da_xong}
    theo_ma = {m["ma"]: m for m in manifest["ma_hang"]}

    tong = len(danh_muc) * len(che_do_ds) * len(seeds)
    dem = 0
    print(f"\n=== TRACK 2: CANH SỢI ({len(danh_muc)} mã × {len(che_do_ds)} cấu hình × {len(seeds)} seed = {tong} ca, {giay_loi}s/ca) ===")

    for mh in danh_muc:
        dxf = thu_muc_data / theo_ma[mh.ma]["file_dxf"]
        rap = doc_rap(str(dxf), mh.sizes)
        for nhan, che_do, ngh in che_do_ds:
            for seed in seeds:
                dem += 1
                if (mh.ma, nhan, seed) in khoa_da_xong:
                    continue
                cfg = _cfg_cho_ma_hang(mh, che_do, ngh, giay_loi=giay_loi, luong=luong, seed=seed)
                rap_cat = ap_dung_do_co(rap, cfg)
                t0 = time.monotonic()
                sd = giac_co_quy_tac(rap, mh.ty_le_loi, cfg)
                thoi_gian = time.monotonic() - t0
                if math.isfinite(sd.dai):
                    loi = kiem_so_do(rap_cat, sd, cfg)
                    hop_le = not loi
                else:
                    loi = ["Không xếp vừa trong dai_toi_da"]
                    hop_le = False

                ban_ghi = {
                    "ma_hang": mh.ma,
                    "phan_khoi": mh.phan_khoi,
                    "nguon": mh.nguon,
                    "so_size": len(mh.sizes),
                    "so_ao_so_do": sum(mh.ty_le_loi),
                    "ty_le": list(mh.ty_le_loi),
                    "nhan_che_do": nhan,
                    "che_do_canh_soi": che_do,
                    "nghieng_toi_da": ngh,
                    "seed": seed,
                    "kho_vai_mm": mh.kho_vai,
                    "dai_mm": round(sd.dai, 3) if math.isfinite(sd.dai) else None,
                    "hieu_suat": round(sd.hieu_suat, 6),
                    "so_manh_dat": len(sd.vi_tri),
                    "hop_le": hop_le,
                    "so_loi": len(loi),
                    "loi_mau": loi[:2],
                    "giay": round(thoi_gian, 2),
                }
                _ghi_them_jsonl(file_log, ban_ghi)
                da_xong.append(ban_ghi)
                khoa_da_xong.add((mh.ma, nhan, seed))
                tt = "OK" if hop_le else f"FAIL({len(loi)})"
                dai_txt = f"{sd.dai:7.1f}mm" if math.isfinite(sd.dai) else "    INF"
                print(f"  [{dem:3d}/{tong}] {mh.ma:<30} {nhan:<13} s={seed} | hs={sd.hieu_suat * 100:5.2f}% | {dai_txt} | {thoi_gian:4.1f}s | {tt}")
    return da_xong


# =============================================================================
# TRACK 3: ĐƠN HÀNG DOANH NGHIỆP PPJ END-TO-END (CHIA ĐƠN + GIÁC + CHI PHÍ VNĐ)
# =============================================================================
def chay_track_po(
    thu_muc_data: Path,
    thu_muc_kq: Path,
    manifest: dict[str, Any],
    danh_muc: Sequence[MaHangPPJ],
    giay_nhanh: float,
    giay_ky: float,
    so_lan_giac: int,
    luong: int,
    tiep_tuc: bool,
) -> list[dict[str, Any]]:
    """Chạy toàn bộ luồng chia đơn (CP-SAT / Column Gen + Bước 9 + Bước 10) trên các PO PPJ."""
    file_log = thu_muc_kq / "po_raw.jsonl"
    da_xong = _doc_jsonl(file_log) if tiep_tuc else []
    if not tiep_tuc and file_log.exists():
        file_log.unlink()
    khoa_da_xong = {(r["ma_po"], r["che_do_canh_soi"]) for r in da_xong}
    theo_ma = {m["ma"]: m for m in manifest["ma_hang"]}

    thu_muc_cache = thu_muc_kq / "po_cache"
    thu_muc_cache.mkdir(parents=True, exist_ok=True)
    tong = len(danh_muc) * len(CHE_DO_CHINH_4)
    dem = 0
    print(f"\n=== TRACK 3: ĐƠN HÀNG PO DOANH NGHIỆP ({len(danh_muc)} PO × {len(CHE_DO_CHINH_4)} chế độ = {tong} ca) ===")

    for mh in danh_muc:
        po = mh.tao_po()
        dxf = thu_muc_data / theo_ma[mh.ma]["file_dxf"]
        rap = doc_rap(str(dxf), mh.sizes)
        for che_do in CHE_DO_CHINH_4:
            dem += 1
            if (po.ma_po, che_do) in khoa_da_xong:
                continue
            ngh = mh.nghieng_mac_dinh if che_do == "nghieng_nhe" else 0.0
            cfg = replace(
                _cfg_cho_ma_hang(mh, che_do, ngh, giay_loi=giay_ky, luong=luong, seed=1, don_hang=po.don_hang),
                cat_du=po.cat_du,
                buoc_lop=po.buoc_lop,
                ban_toi_da=po.ban_toi_da,
                so_lan_giac=so_lan_giac,
                giay_nhanh=giay_nhanh,
                dung_uoc_tinh_thong_minh=True,
                dung_column_generation=True,
                thu_muc_cache=str(thu_muc_cache),
                giay_chon=10.0,
            )
            t0 = time.monotonic()
            ke_hoach, da_giac, xong = toi_uu(rap, cfg, uu_tien="re_nhat", in_ra=lambda _: None)
            thoi_gian = time.monotonic() - t0
            if ke_hoach:
                rap_cat = ap_dung_do_co(rap, cfg)
                loi = kiem_tra(rap_cat, ke_hoach, da_giac, cfg)
                hop_le = not loi
                tong_vai = sum(lop * (da_giac[r].dai + cfg.dau_ban) / 1000.0 for r, (lop, _) in ke_hoach.items())
                so_ban = sum(b for _, b in ke_hoach.values())
                chi_phi = tong_vai * cfg.gia_vai + so_ban * cfg.chi_phi_ban
                dt_cat = sum(lop * dt_ty_le(rap_cat, r, cfg) for r, (lop, _) in ke_hoach.items())
                dt_vai = sum(lop * da_giac[r].dai * cfg.kho_vai for r, (lop, _) in ke_hoach.items())
                hs_tb = dt_cat / dt_vai if dt_vai > 0 else 0.0
            else:
                loi = ["Không tìm được kế hoạch cắt"]
                hop_le = False
                tong_vai, so_ban, chi_phi, hs_tb = math.inf, 0, math.inf, 0.0

            ban_ghi = {
                "ma_po": po.ma_po,
                "ma_hang": mh.ma,
                "phan_khoi": mh.phan_khoi,
                "loai_po": po.loai_po,
                "so_size": len(mh.sizes),
                "tong_ao_don": sum(po.don_hang.values()),
                "che_do_canh_soi": che_do,
                "nghieng_toi_da": ngh,
                "tong_vai_m": round(tong_vai, 3) if math.isfinite(tong_vai) else None,
                "so_ban": so_ban,
                "so_so_do": len(ke_hoach) if ke_hoach else 0,
                "chi_phi_vnd": round(chi_phi) if math.isfinite(chi_phi) else None,
                "hieu_suat_tb": round(hs_tb, 6),
                "so_lan_giac": len(da_giac),
                "dung_tu_nhien": xong,
                "hop_le": hop_le,
                "so_loi": len(loi),
                "loi_mau": loi[:2],
                "giay": round(thoi_gian, 2),
            }
            _ghi_them_jsonl(file_log, ban_ghi)
            da_xong.append(ban_ghi)
            khoa_da_xong.add((po.ma_po, che_do))
            tt = "OK" if hop_le else f"FAIL({len(loi)})"
            vai_txt = f"{tong_vai:7.1f}m" if math.isfinite(tong_vai) else "    INF"
            cp_txt = f"{chi_phi / 1e6:6.2f}tr" if math.isfinite(chi_phi) else "    INF"
            print(f"  [{dem:2d}/{tong}] {po.ma_po:<38} {che_do:<13} | hs={hs_tb * 100:5.2f}% | {vai_txt} | {so_ban}b | {cp_txt} | {thoi_gian:4.1f}s | {tt}")
    return da_xong


# =============================================================================
# TỔNG HỢP CHỈ SỐ CHẨN ĐOÁN PPJ (CSV + JSON SUMMARY)
# =============================================================================
def tong_hop_ket_qua(
    thu_muc_kq: Path,
    esicup_rows: Sequence[dict[str, Any]],
    grain_rows: Sequence[dict[str, Any]],
    po_rows: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Tính toàn bộ chỉ số PPJ: trung vị 3 seed, Grain Penalty, Tilt Gain, trọng số 4 phân khối PPJ."""
    # 1. Tổng hợp ESICUP SOTA
    es_nhom: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in esicup_rows:
        es_nhom[(r["ten"], r["che_do"])].append(r)
    es_summary: list[dict[str, Any]] = []
    for (ten, cd), ds in sorted(es_nhom.items()):
        tk = _thong_ke_nhom([x["hieu_suat"] for x in ds if x["hop_le"]])
        sota0 = ds[0]["sota_khe0"]
        sota1 = ds[0]["sota_khe1_uoc"]
        es_summary.append({
            "ten": ten,
            "phan_khoi": ds[0]["phan_khoi"],
            "che_do": cd,
            "so_seed": len(ds),
            "ty_le_pass": sum(1 for x in ds if x["hop_le"]) / len(ds),
            "hs_median": tk["median"],
            "hs_iqr": tk["iqr"],
            "cv_pct": tk["cv_pct"],
            "sota_khe0": sota0,
            "sota_khe1_uoc": sota1,
            "lech_vs_sota_khe1_pp": round((tk["median"] - sota1) * 100.0, 2) if math.isfinite(tk["median"]) else None,
        })

    # 2. Tổng hợp Grain theo từng (ma_hang, nhan_che_do)
    g_nhom: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in grain_rows:
        g_nhom[(r["ma_hang"], r["nhan_che_do"])].append(r)

    g_chi_tiet: list[dict[str, Any]] = []
    med_theo_ma: dict[tuple[str, str], dict[str, float]] = {}
    khoi_theo_ma: dict[str, str] = {}
    for (ma, cd), ds in sorted(g_nhom.items()):
        khoi_theo_ma[ma] = ds[0]["phan_khoi"]
        tk_hs = _thong_ke_nhom([x["hieu_suat"] for x in ds if x["hop_le"]])
        tk_dai = _thong_ke_nhom([x["dai_mm"] for x in ds if x["hop_le"] and x["dai_mm"] is not None])
        med_theo_ma[(ma, cd)] = {"hs": tk_hs["median"], "dai": tk_dai["median"], "cv": tk_hs["cv_pct"]}
        g_chi_tiet.append({
            "ma_hang": ma,
            "phan_khoi": ds[0]["phan_khoi"],
            "nguon": ds[0]["nguon"],
            "nhan_che_do": cd,
            "so_seed": len(ds),
            "pass_cnt": sum(1 for x in ds if x["hop_le"]),
            "hs_median": tk_hs["median"],
            "hs_iqr": tk_hs["iqr"],
            "hs_cv_pct": tk_hs["cv_pct"],
            "dai_median_mm": tk_dai["median"],
        })

    # Tính Grain Penalty (% dài thêm so với hai_chieu) & hiệu suất trung bình theo từng phân khối + trọng số PPJ
    cac_cd = sorted({r["nhan_che_do"] for r in grain_rows})
    theo_khoi: dict[str, dict[str, Any]] = {}
    for khoi in ("denim", "woven", "knit", "suit"):
        ma_khoi = sorted({m for m, k in khoi_theo_ma.items() if k == khoi})
        if not ma_khoi:
            continue
        theo_khoi[khoi] = {}
        for cd in cac_cd:
            hs_ds = [med_theo_ma[(m, cd)]["hs"] for m in ma_khoi if (m, cd) in med_theo_ma and math.isfinite(med_theo_ma[(m, cd)]["hs"])]
            cv_ds = [med_theo_ma[(m, cd)]["cv"] for m in ma_khoi if (m, cd) in med_theo_ma and math.isfinite(med_theo_ma[(m, cd)]["cv"])]
            lech_dai_pct = []
            for m in ma_khoi:
                if (m, cd) in med_theo_ma and (m, "hai_chieu") in med_theo_ma:
                    d_cd = med_theo_ma[(m, cd)]["dai"]
                    d_2c = med_theo_ma[(m, "hai_chieu")]["dai"]
                    if math.isfinite(d_cd) and math.isfinite(d_2c) and d_2c > 0:
                        lech_dai_pct.append((d_cd - d_2c) / d_2c * 100.0)
            theo_khoi[khoi][cd] = {
                "so_ma": len(hs_ds),
                "hs_tb_pct": round(statistics.fmean(hs_ds) * 100.0, 2) if hs_ds else None,
                "cv_tb_pct": round(statistics.fmean(cv_ds), 2) if cv_ds else None,
                "lech_vai_vs_hai_chieu_pct": round(statistics.fmean(lech_dai_pct), 2) if lech_dai_pct else None,
            }

    # Tổng điểm có trọng số đúng cơ cấu 4 phân khối PPJ (35/30/25/10)
    tong_ppj_trong_so: dict[str, dict[str, Any]] = {}
    for cd in cac_cd:
        tu_hs = tu_lech = tong_w = 0.0
        for khoi, info in PHAN_KHOI_PPJ.items():
            if khoi in theo_khoi and cd in theo_khoi[khoi] and theo_khoi[khoi][cd]["hs_tb_pct"] is not None:
                w = float(info["trong_so"])
                tu_hs += w * theo_khoi[khoi][cd]["hs_tb_pct"]
                tu_lech += w * (theo_khoi[khoi][cd]["lech_vai_vs_hai_chieu_pct"] or 0.0)
                tong_w += w
        if tong_w > 0:
            tong_ppj_trong_so[cd] = {
                "hs_ppj_trong_so_pct": round(tu_hs / tong_w, 2),
                "lech_vai_ppj_vs_hai_chieu_pct": round(tu_lech / tong_w, 2),
            }

    # 3. Tổng hợp PO doanh nghiệp (tổng chung trên tập PO cùng PASS ở mọi chế độ — tránh lệch mẫu)
    po_theo_cd: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in po_rows:
        po_theo_cd[r["che_do_canh_soi"]].append(r)
    po_ok_theo_cd = {cd: {x["ma_po"] for x in ds if x["hop_le"] and x["chi_phi_vnd"] is not None}
                     for cd, ds in po_theo_cd.items()}
    po_chung = set.intersection(*po_ok_theo_cd.values()) if po_ok_theo_cd else set()
    po_summary: dict[str, Any] = {}
    for cd, ds in sorted(po_theo_cd.items()):
        ok = [x for x in ds if x["hop_le"] and x["chi_phi_vnd"] is not None]
        ok_chung = [x for x in ok if x["ma_po"] in po_chung]
        po_summary[cd] = {
            "so_po": len(ds),
            "so_po_pass": len(ok),
            "so_po_chung": len(po_chung),
            "tong_vai_chung_m": round(sum(x["tong_vai_m"] for x in ok_chung), 1),
            "tong_ban_chung": sum(x["so_ban"] for x in ok_chung),
            "tong_chi_phi_chung_trieu_vnd": round(sum(x["chi_phi_vnd"] for x in ok_chung) / 1e6, 2),
            "hs_tb_chung_pct": round(statistics.fmean(x["hieu_suat_tb"] for x in ok_chung) * 100.0, 2) if ok_chung else None,
            "tong_vai_m": round(sum(x["tong_vai_m"] for x in ok), 1),
            "tong_so_ban": sum(x["so_ban"] for x in ok),
            "tong_chi_phi_trieu_vnd": round(sum(x["chi_phi_vnd"] for x in ok) / 1e6, 2),
            "hs_tb_pct": round(statistics.fmean(x["hieu_suat_tb"] for x in ok) * 100.0, 2) if ok else None,
            "giay_tb": round(statistics.fmean(x["giay"] for x in ds), 2) if ds else None,
        }

    # Ghi CSV sạch
    if g_chi_tiet:
        with (thu_muc_kq / "grain_summary.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(g_chi_tiet[0].keys()))
            w.writeheader()
            w.writerows(g_chi_tiet)
    if es_summary:
        with (thu_muc_kq / "esicup_summary.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(es_summary[0].keys()))
            w.writeheader()
            w.writerows(es_summary)
    if po_rows:
        with (thu_muc_kq / "po_summary.csv").open("w", newline="", encoding="utf-8") as f:
            cols = [k for k in po_rows[0].keys() if k != "loi_mau"]
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in po_rows:
                w.writerow({k: r[k] for k in cols})

    tong_ket = {
        "phien_ban": "PPJ-Bench-v1",
        "tong_so_ca_verifier": len(esicup_rows) + len(grain_rows) + len(po_rows),
        "tong_so_pass_verifier": (
            sum(1 for r in esicup_rows if r["hop_le"])
            + sum(1 for r in grain_rows if r["hop_le"])
            + sum(1 for r in po_rows if r["hop_le"])
        ),
        "esicup_sota": es_summary,
        "canh_soi_theo_khoi": theo_khoi,
        "canh_soi_trong_so_ppj": tong_ppj_trong_so,
        "don_hang_po": po_summary,
    }
    (thu_muc_kq / "ppj_bench_summary.json").write_text(
        json.dumps(tong_ket, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return tong_ket


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Chạy benchmark chuẩn hóa PPJ-Bench v1 cho các chế độ canh sợi")
    ap.add_argument("--data", type=Path, default=THU_MUC_DATA_MAC_DINH, help="thư mục chứa dxf/ và manifest.json")
    ap.add_argument("--ra", type=Path, default=THU_MUC_DATA_MAC_DINH / "baseline", help="thư mục lưu kết quả")
    ap.add_argument("--tang", choices=("core", "full"), default="core", help="core (12 mã) hoặc full (60 mã)")
    ap.add_argument("--track", choices=("all", "esicup", "grain", "po"), default="all")
    ap.add_argument("--che-do", choices=("4", "6"), default="6",
                    help="6 = đủ hai_chieu, mot_chieu, nghieng ±1/2/3°, cung_chieu_ao; 4 = 4 chế độ chính")
    ap.add_argument("--seeds", type=int, nargs="+", default=list(SEED_CORE), help="danh sách seed (mặc định: 1 2 3)")
    ap.add_argument("--giay-esicup", type=float, default=4.0, help="giây mỗi lần giác track ESICUP")
    ap.add_argument("--giay-loi", type=float, default=3.0, help="giây mỗi lần giác track canh sợi")
    ap.add_argument("--giay-po-nhanh", type=float, default=1.5, help="giây pha nhanh của track PO")
    ap.add_argument("--giay-po-ky", type=float, default=3.5, help="giây pha kỹ của track PO")
    ap.add_argument("--so-lan-giac-po", type=int, default=12, help="số sơ đồ giác tối đa mỗi PO")
    ap.add_argument("--luong", type=int, default=min(os.cpu_count() or 1, 8), help="số luồng cho nest")
    ap.add_argument("--tiep-tuc", action="store_true", help="bỏ qua các ca đã có trong file .jsonl")
    a = ap.parse_args(argv)

    a.ra.mkdir(parents=True, exist_ok=True)
    danh_muc = lay_danh_muc(a.tang)
    manifest = _xac_minh_manifest(a.data, danh_muc)

    che_do_ds = (
        CHE_DO_CANH_SOI_BENCH
        if a.che_do == "6"
        else (("hai_chieu", "hai_chieu", 0.0), ("mot_chieu", "mot_chieu", 0.0),
              ("nghieng_2", "nghieng_nhe", 2.0), ("cung_chieu_ao", "cung_chieu_ao", 0.0))
    )

    es_rows = _doc_jsonl(a.ra / "esicup_raw.jsonl")
    g_rows = _doc_jsonl(a.ra / "grain_raw.jsonl")
    po_rows = _doc_jsonl(a.ra / "po_raw.jsonl")

    if a.track in ("all", "esicup"):
        es_rows = chay_track_esicup(a.data, a.ra, manifest, a.seeds, a.giay_esicup, a.luong, a.tiep_tuc)
    if a.track in ("all", "grain"):
        g_rows = chay_track_grain(a.data, a.ra, manifest, danh_muc, che_do_ds, a.seeds, a.giay_loi, a.luong, a.tiep_tuc)
    if a.track in ("all", "po"):
        po_rows = chay_track_po(a.data, a.ra, manifest, danh_muc, a.giay_po_nhanh, a.giay_po_ky,
                                a.so_lan_giac_po, a.luong, a.tiep_tuc)

    tong_ket = tong_hop_ket_qua(a.ra, es_rows, g_rows, po_rows)
    print("\n================ TỔNG KẾT PPJ-BENCH v1 ================")
    print(f"Kiểm định verifier.py: {tong_ket['tong_so_pass_verifier']}/{tong_ket['tong_so_ca_verifier']} PASS")
    for cd, v in tong_ket["canh_soi_trong_so_ppj"].items():
        print(f"  {cd:<14}: hiệu suất PPJ = {v['hs_ppj_trong_so_pct']:5.2f}% | chênh vải vs 2 chiều = {v['lech_vai_ppj_vs_hai_chieu_pct']:+5.2f}%")
    if tong_ket["don_hang_po"]:
        print("Đơn hàng PO (12 PO doanh nghiệp):")
        for cd, v in tong_ket["don_hang_po"].items():
            print(f"  {cd:<14}: {v['so_po_pass']}/{v['so_po']} PASS | tổng vải = {v['tong_vai_m']:7.1f} m | chi phí = {v['tong_chi_phi_trieu_vnd']:6.2f} tr VNĐ")
    print(f"Đã lưu báo cáo JSON/CSV tại: {a.ra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
