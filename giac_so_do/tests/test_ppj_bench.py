"""Kiểm thử tự động cho bộ benchmark chuẩn hóa PPJ-Bench v1."""
from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

GOC_GIAC = Path(__file__).resolve().parents[1]
if str(GOC_GIAC) not in sys.path:
    sys.path.insert(0, str(GOC_GIAC))

from benchmarks.ppj_v1.chay_benchmark import (  # noqa: E402
    _cfg_cho_ma_hang,
    _sha256,
    _thong_ke_nhom,
    _xac_minh_manifest,
    tong_hop_ket_qua,
)
from benchmarks.ppj_v1.danh_muc import (  # noqa: E402
    CHUONG_TRINH_PO,
    ESICUP_SOTA,
    MA_HANG_CORE,
    MA_HANG_FULL,
    PHAN_KHOI_PPJ,
    lay_danh_muc,
)
from giac.doc_rap import doc_rap  # noqa: E402
from giac.kiem_tra import kiem_so_do  # noqa: E402
from giac.quy_tac import ap_dung_do_co, giac_co_quy_tac  # noqa: E402

THU_MUC_DATA = GOC_GIAC / "ket_qua" / "ppj_v1"


class TestDanhMucPPJ(unittest.TestCase):
    def test_trong_so_4_phan_khoi_bang_100_phan_tram(self) -> None:
        tong = sum(v["trong_so"] for v in PHAN_KHOI_PPJ.values())
        self.assertAlmostEqual(tong, 1.0, places=9)

    def test_so_luong_va_phan_bo_core_va_full(self) -> None:
        self.assertEqual(len(MA_HANG_CORE), 12)
        self.assertEqual(len(MA_HANG_FULL), 60)
        self.assertEqual(len({m.ma for m in MA_HANG_FULL}), 60)
        # Kiểm tra đúng tỷ trọng PPJ trên toàn bộ 60 mã Full: 21/18/15/6 = 35%/30%/25%/10%
        dem = {k: sum(1 for m in MA_HANG_FULL if m.phan_khoi == k) for k in PHAN_KHOI_PPJ}
        self.assertEqual(dem, {"denim": 21, "woven": 18, "knit": 15, "suit": 6})
        # Mọi tỷ lệ lõi phải khớp chiều dài sizes và có ít nhất 1 áo
        for mh in MA_HANG_FULL:
            self.assertEqual(len(mh.ty_le_loi), len(mh.sizes))
            self.assertGreaterEqual(sum(mh.ty_le_loi), 4)
            self.assertLessEqual(sum(mh.ty_le_loi), mh.ao_toi_da)

    def test_sinh_po_cho_moi_ma_hang(self) -> None:
        for mh in MA_HANG_CORE:
            for loai in CHUONG_TRINH_PO:
                po = mh.tao_po(loai)
                self.assertEqual(list(po.don_hang.keys()), list(mh.sizes))
                self.assertTrue(all(v > 0 for v in po.don_hang.values()))

    def test_thong_ke_nhom_va_tong_hop(self) -> None:
        tk = _thong_ke_nhom([0.80, 0.82, 0.84])
        self.assertAlmostEqual(tk["median"], 0.82, places=6)
        self.assertAlmostEqual(tk["iqr"], 0.04, places=6)
        self.assertGreater(tk["cv_pct"], 0.0)
        with tempfile.TemporaryDirectory() as tmp:
            kq = tong_hop_ket_qua(
                Path(tmp),
                esicup_rows=[],
                grain_rows=[
                    {"ma_hang": "A", "phan_khoi": "denim", "nguon": "esicup", "nhan_che_do": "hai_chieu",
                     "seed": 1, "dai_mm": 5000.0, "hieu_suat": 0.85, "hop_le": True},
                    {"ma_hang": "A", "phan_khoi": "denim", "nguon": "esicup", "nhan_che_do": "mot_chieu",
                     "seed": 1, "dai_mm": 5250.0, "hieu_suat": 0.8095, "hop_le": True},
                ],
                po_rows=[],
            )
            self.assertEqual(kq["tong_so_pass_verifier"], 2)
            self.assertAlmostEqual(kq["canh_soi_trong_so_ppj"]["mot_chieu"]["lech_vai_ppj_vs_hai_chieu_pct"], 5.0, places=2)


class TestDuLieuVaChayPPJ(unittest.TestCase):
    @unittest.skipUnless((THU_MUC_DATA / "manifest.json").exists(), "Chưa sinh dữ liệu ket_qua/ppj_v1/manifest.json")
    def test_manifest_sha256_va_doc_rap_core(self) -> None:
        manifest = _xac_minh_manifest(THU_MUC_DATA, lay_danh_muc("core"))
        self.assertGreaterEqual(manifest["tong_ma_hang"], 12)
        self.assertEqual(len(manifest["esicup_sota"]), len(ESICUP_SOTA))
        # Đọc thử toàn bộ 12 mã Core qua doc_rap và xác nhận 0 lỗi
        theo_ma = {m["ma"]: m for m in manifest["ma_hang"]}
        for mh in MA_HANG_CORE:
            dxf = THU_MUC_DATA / theo_ma[mh.ma]["file_dxf"]
            self.assertEqual(_sha256(dxf), theo_ma[mh.ma]["sha256"])
            rap = doc_rap(str(dxf), mh.sizes)
            self.assertEqual(len(rap), len(mh.sizes))

    @unittest.skipUnless((THU_MUC_DATA / "manifest.json").exists(), "Chưa sinh dữ liệu ket_qua/ppj_v1/manifest.json")
    def test_giac_4_che_do_tren_1_ma_garmentcode_khong_loi_verifier(self) -> None:
        manifest = json.loads((THU_MUC_DATA / "manifest.json").read_text(encoding="utf-8"))
        theo_ma = {m["ma"]: m for m in manifest["ma_hang"]}
        mh = next(m for m in MA_HANG_CORE if m.ma == "KN01_gc_tshirt_crew_6size")
        rap = doc_rap(str(THU_MUC_DATA / theo_ma[mh.ma]["file_dxf"]), mh.sizes)
        for cd, ngh in (("hai_chieu", 0.0), ("mot_chieu", 0.0), ("nghieng_nhe", 2.0), ("cung_chieu_ao", 0.0)):
            cfg = _cfg_cho_ma_hang(mh, cd, ngh, giay_loi=1.0, luong=2, seed=1)
            sd = giac_co_quy_tac(rap, mh.ty_le_loi, cfg)
            self.assertTrue(math.isfinite(sd.dai), f"{cd} không xếp vừa")
            loi = kiem_so_do(ap_dung_do_co(rap, cfg), sd, cfg)
            self.assertEqual(loi, [], f"{cd} có lỗi verifier: {loi[:3]}")


if __name__ == "__main__":
    unittest.main()
