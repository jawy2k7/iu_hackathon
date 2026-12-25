"""Kiểm thử M2 (xuất DXF AAMA layer 4/8/13/14, SVG, HPGL/PLT, lưu vết phiên bản, CLI) và GĐ 3 (bộ 4 size).

Chạy (trong giac_so_do/):
    .venv/bin/python -m unittest tests/test_xuat_va_gd3.py tests/test_giac.py -v
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import ezdxf

GOC_GIAC = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = GOC_GIAC / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from giac import __main__ as cli_main  # noqa: E402
from giac.cau_hinh import GOC_REPO, NEST, CauHinh  # noqa: E402
from giac.doc_rap import (  # noqa: E402
    LAYER_DAU_BAM,
    LAYER_DAU_DUI,
    LAYER_DUONG_MAY,
    LAYER_NOI_BO,
    ChiTiet,
    doc_rap,
)
from giac.giac import SoDo, ViTri, dinh_dat  # noqa: E402
from giac.hinh_hoc import dien_tich, hop_bao  # noqa: E402
from giac.xuat import HPGL_DON_VI_MOI_MM, luu_vet_ke_hoach, xuat, xuat_plt  # noqa: E402
from tao_bo_da_size import (  # noqa: E402
    TI_LE_SIZE,
    chuyen_json_sang_dxf_4size,
    hinh_tron_ngoai_tiep,
)


def _chi_tiet_du_aama(ten: str = "THAN", size: str = "S") -> ChiTiet:
    """Chi tiết chữ nhật 100 × 60 mm kèm đầy đủ layer AAMA 4, 8, 13, 14."""
    hinh = ((0.0, 0.0), (100.0, 0.0), (100.0, 60.0), (0.0, 60.0))
    dau_bam = ((50.0, 0.0), (50.0, 60.0))
    duong_noi_bo = (
        ((15.0, 30.0), (85.0, 30.0)),  # đường hở
        ((20.0, 15.0), (40.0, 15.0), (40.0, 25.0), (20.0, 25.0), (20.0, 15.0)),  # đường kín
    )
    dau_dui = ((70.0, 20.0),)
    duong_may = (((5.0, 5.0), (95.0, 5.0), (95.0, 55.0), (5.0, 55.0), (5.0, 5.0)),)
    return ChiTiet(
        ten=ten,
        size=size,
        hinh=hinh,
        so_luong=1,
        dau_bam=dau_bam,
        duong_noi_bo=duong_noi_bo,
        dau_dui=dau_dui,
        duong_may=duong_may,
    )


class TestXuatAAMA(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_xuat_dxf_svg_aama_layers_va_tuong_thich_ve_ke_hoach(self) -> None:
        ct_s = _chi_tiet_du_aama("THAN", "S")
        ct_m = _chi_tiet_du_aama("THAN", "M")
        rap = {"S": [ct_s], "M": [ct_m]}
        cfg = CauHinh(don_hang={"S": 10, "M": 10}, kho_vai=500.0)
        vt_s = ViTri("THAN|S", 180.0, 120.0, 80.0)
        vt_m = ViTri("THAN|M", 0.0, 140.0, 20.0)
        sd = SoDo((1, 1), 240.0, 0.1, (vt_s, vt_m))

        goc = self.dir / "so_do_1"
        xuat(sd, rap, cfg, goc)

        file_dxf = self.dir / "so_do_1.dxf"
        file_svg = self.dir / "so_do_1.svg"
        file_plt = self.dir / "so_do_1.plt"
        self.assertTrue(file_dxf.is_file())
        self.assertTrue(file_svg.is_file())
        self.assertTrue(file_plt.is_file())

        doc = ezdxf.readfile(file_dxf)
        msp = list(doc.modelspace())

        # Tương thích 100% với scripts/ve_ke_hoach.py: CAT ngay sau là CHU, có KHO_VAI
        kho_vai = [e for e in msp if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "KHO_VAI"]
        self.assertEqual(len(kho_vai), 1)
        cap_ve: list[str] = []
        cho = None
        for e in msp:
            if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "CAT":
                self.assertIsNone(cho, "Hai polyline CAT liên tiếp không có TEXT CHU ở giữa")
                cho = [(p[0], p[1]) for p in e.get_points("xy")]
            elif e.dxftype() == "TEXT" and e.dxf.layer == "CHU" and cho is not None:
                cap_ve.append(e.dxf.text.split()[-1])
                cho = None
        self.assertEqual(cap_ve, ["S", "M"])

        # Kiểm tra layer 4 (dấu bấm POINT) đúng phép biến đổi cứng
        pts_4 = sorted((round(e.dxf.location.x, 6), round(e.dxf.location.y, 6))
                       for e in msp if e.dxf.layer == LAYER_DAU_BAM and e.dxftype() == "POINT")
        ky_vong_4 = sorted((round(x, 6), round(y, 6))
                           for ct, vt in ((ct_s, vt_s), (ct_m, vt_m))
                           for x, y in dinh_dat(ct.dau_bam, vt))
        self.assertEqual(pts_4, ky_vong_4)

        # Kiểm tra layer 13 (dấu dùi CIRCLE) đúng tâm biến đổi cứng
        pts_13 = sorted((round(e.dxf.center.x, 6), round(e.dxf.center.y, 6))
                        for e in msp if e.dxf.layer == LAYER_DAU_DUI and e.dxftype() == "CIRCLE")
        ky_vong_13 = sorted((round(x, 6), round(y, 6))
                            for ct, vt in ((ct_s, vt_s), (ct_m, vt_m))
                            for x, y in dinh_dat(ct.dau_dui, vt))
        self.assertEqual(pts_13, ky_vong_13)

        # Kiểm tra layer 8 (đường nội bộ) & layer 14 (đường may)
        ent_8 = [e for e in msp if e.dxf.layer == LAYER_NOI_BO and e.dxftype() == "LWPOLYLINE"]
        ent_14 = [e for e in msp if e.dxf.layer == LAYER_DUONG_MAY and e.dxftype() == "LWPOLYLINE"]
        self.assertEqual(len(ent_8), 4)  # 2 chi tiết × (1 hở + 1 kín)
        self.assertEqual(sum(1 for e in ent_8 if e.is_closed), 2)
        self.assertEqual(sum(1 for e in ent_8 if not e.is_closed), 2)
        self.assertEqual(len(ent_14), 2)
        self.assertTrue(all(e.is_closed for e in ent_14))

        # Kiểm tra tọa độ thực trên layer 14 của chi tiết xoay 180°
        d14_s = [(p[0], p[1]) for p in ent_14[0].get_points("xy")]
        ky_vong_14_s = dinh_dat(ct_s.duong_may[0][:-1], vt_s)
        for p, q in zip(d14_s, ky_vong_14_s):
            self.assertLess(math.dist(p, q), 1e-6)

        # Kiểm tra SVG chứa đủ các layer AAMA 4/8/13/14 với nét đứt/chấm
        svg_txt = file_svg.read_text(encoding="utf-8")
        for lop in (LAYER_DAU_BAM, LAYER_NOI_BO, LAYER_DAU_DUI, LAYER_DUONG_MAY):
            self.assertIn(f'data-layer="{lop}"', svg_txt)
        self.assertIn("stroke-dasharray", svg_txt)

    def test_ghi_plt_false_khong_tao_file_plt(self) -> None:
        ct = _chi_tiet_du_aama("A", "S")
        cfg = CauHinh(don_hang={"S": 10}, kho_vai=500.0)
        sd = SoDo((1,), 100.0, 0.12, (ViTri("A|S", 0.0, 0.0, 0.0),))
        goc = self.dir / "khong_plt"
        xuat(sd, {"S": [ct]}, cfg, goc, ghi_plt=False)
        self.assertTrue((self.dir / "khong_plt.dxf").is_file())
        self.assertTrue((self.dir / "khong_plt.svg").is_file())
        self.assertFalse((self.dir / "khong_plt.plt").exists())


class TestXuatPLT(unittest.TestCase):
    def test_dinh_dang_hpgl_va_ti_le_40_don_vi_moi_mm(self) -> None:
        ct = _chi_tiet_du_aama("AO", "M")
        rap = {"M": [ct]}
        cfg = CauHinh(don_hang={"M": 10}, kho_vai=200.0)
        vt = ViTri("AO|M", 0.0, 10.0, 20.0)  # hộp cắt: [10..110] × [20..80]
        sd = SoDo((1,), 150.0, 0.2, (vt,))

        with tempfile.TemporaryDirectory() as tmp:
            plt_path = xuat_plt(sd, rap, cfg, Path(tmp) / "marker.plt")
            noi_dung = plt_path.read_text(encoding="utf-8")

        self.assertEqual(HPGL_DON_VI_MOI_MM, 40.0)
        dong = noi_dung.strip().splitlines()
        self.assertEqual(dong[0], "IN;SP1;")
        self.assertEqual(dong[-1], "SP0;PG;")
        self.assertIn("SP2;", dong)

        # Khung khổ vải: 150 mm × 200 mm -> 6000 × 8000 đơn vị HPGL
        self.assertIn("PU0,0;PD6000,0,6000,8000,0,8000,0,0;PU;", noi_dung)
        # Đa giác cắt dịch (10, 20) kích thước 100×60 mm -> (400,800)..(4400,3200)
        self.assertIn("PU400,800;PD4400,800,4400,3200,400,3200,400,800;PU;", noi_dung)
        # Nhãn chi tiết ở bút 2 kết thúc bằng ký tự ETX \x03;
        vi_tri_sp2 = noi_dung.index("SP2;")
        phan_sp2 = noi_dung[vi_tri_sp2:]
        self.assertIn("LBAO M\x03;", phan_sp2)
        # Đường nội bộ (15+10=25 mm -> 1000, 30+20=50 mm -> 2000) xuất hiện ở bút 2
        self.assertIn("PU1000,2000;PD3800,2000;PU;", phan_sp2)


class TestLuuVet(unittest.TestCase):
    def test_luu_vet_sha256_va_quy_tac(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            file_rap = Path(tmp) / "mau.dxf"
            file_rap.write_bytes(b"giac-so-do-test-dxf-bytes")
            expected_sha = hashlib.sha256(b"giac-so-do-test-dxf-bytes").hexdigest()

            cfg = CauHinh(
                che_do_canh_soi="nghieng_nhe",
                nghieng_toi_da=2.0,
                do_co_x=0.02,
                do_co_y=0.01,
                nhom_ep_keo=("TAY", "VIEN_CO"),
                chong_lech_mau=True,
                ao_moi_doan=2,
                dung_uoc_tinh_thong_minh=True,
                giay_nhanh=1.0,
                song_song_so_do=2,
                thu_muc_cache=str(Path(tmp) / "cache"),
            )
            vet = luu_vet_ke_hoach(file_rap, cfg)

        self.assertEqual(vet["sha256_rap"], expected_sha)
        self.assertTrue(vet["phien_ban"])
        dt = datetime.fromisoformat(vet["thoi_gian_utc"])
        self.assertEqual(dt.tzinfo, timezone.utc)
        if NEST.exists():
            self.assertEqual(len(vet["sha256_nest"]), 64)
        if vet["git_head"] is not None:
            self.assertEqual(len(vet["git_head"]), 40)
        self.assertEqual(vet["quy_tac"]["che_do_canh_soi"], "nghieng_nhe")
        self.assertEqual(vet["quy_tac"]["do_co_x"], 0.02)
        self.assertEqual(vet["quy_tac"]["nhom_ep_keo"], ["TAY", "VIEN_CO"])
        self.assertTrue(vet["quy_tac"]["chong_lech_mau"])
        self.assertTrue(vet["quy_tac"]["dung_cache"])
        self.assertIn("uoc_tinh_thong_minh", vet["quy_tac_bat"])
        self.assertIn("cache", vet["quy_tac_bat"])

    def test_luu_vet_khong_co_file_rap(self) -> None:
        vet = luu_vet_ke_hoach(None, CauHinh())
        self.assertIsNone(vet["sha256_rap"])
        self.assertEqual(vet["quy_tac_bat"], [])


class TestTaoBoDaSize(unittest.TestCase):
    def test_hinh_tron_ngoai_tiep_32_canh_va_doc_lai_khop(self) -> None:
        de_gia = {
            "L": 6000,
            "W": 1500,
            "pieces": [
                {"id": "p_poly", "quantity": 2, "vertices": [[0.0, 0.0], [100.0, 0.0], [100.0, 40.0], [0.0, 40.0]]},
                {"id": "p_tron", "quantity": 1, "radius": 25.0},
            ],
        }
        da_giac_tron = hinh_tron_ngoai_tiep(25.0, so_canh=32)
        self.assertEqual(len(da_giac_tron), 32)
        # Diện tích đa giác ngoại tiếp >= diện tích hình tròn gốc
        self.assertGreater(dien_tich(da_giac_tron), math.pi * 25.0 * 25.0)
        # Khoảng cách từ tâm (0, 0) tới trung điểm mọi cạnh đúng bằng bán kính 25 mm
        for i in range(32):
            a, b = da_giac_tron[i], da_giac_tron[(i + 1) % 32]
            mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
            self.assertAlmostEqual(math.hypot(mx, my), 25.0, places=9)

        with tempfile.TemporaryDirectory() as tmp:
            f_json = Path(tmp) / "de_tron.json"
            f_dxf = Path(tmp) / "de_tron_4size.dxf"
            f_json.write_text(json.dumps(de_gia), encoding="utf-8")
            kq = chuyen_json_sang_dxf_4size(f_json, f_dxf)
            self.assertTrue(kq["hop_le"])
            self.assertLess(kq["sai_so_tuong_doi_max"], 1e-6)
            rap = doc_rap(str(f_dxf), list(TI_LE_SIZE))
            for s, k in TI_LE_SIZE.items():
                self.assertAlmostEqual(kq["dt_theo_size_mm2"][s] / kq["dt_theo_size_mm2"]["M"], k * k, places=9)
                self.assertEqual(len(rap[s]), 2)

    def test_de_train_that_4_size_doc_lai_khop_dien_tich(self) -> None:
        f_train = GOC_REPO.parent / "ITHackathon" / "train" / "set_000000.json"
        if not f_train.exists():
            self.skipTest("Không có tập ITHackathon/train")
        with tempfile.TemporaryDirectory() as tmp:
            f_dxf = Path(tmp) / "set_000000_4size.dxf"
            kq = chuyen_json_sang_dxf_4size(f_train, f_dxf)
            self.assertTrue(kq["hop_le"])
            self.assertEqual(kq["so_loai_manh"], 6)
            self.assertEqual(kq["so_manh_moi_bo"], 12)
            self.assertLess(kq["sai_so_tuong_doi_max"], 1e-6)


class TestCLIMoi(unittest.TestCase):
    def test_cli_co_moi_ghi_file_plt_va_luu_vet(self) -> None:
        """Chạy `giac.__main__.main` với cờ Bước 9 & 10 (mock `toi_uu` đặt hợp lệ, không tốn thời gian nest)."""
        def fake_toi_uu(rap, cfg, uu_tien):
            # Xếp 1 sơ đồ 1S theo hàng ngang có khe 5 mm để verifier kiểm đạt 100%
            x = 0.0
            vi_tri = []
            for ct in rap["S"]:
                x0, y0, x1, _ = hop_bao(ct.hinh)
                rong = x1 - x0
                for _ in range(ct.so_luong):
                    vi_tri.append(ViTri(ct.ma, 0.0, x - x0, -y0))
                    x += rong + 5.0
            dai = x - 5.0
            sd = SoDo((1,), dai, 0.5, tuple(vi_tri))
            return {(1,): (10, 1)}, {(1,): sd}, True

        with tempfile.TemporaryDirectory() as tmp:
            thu_muc = Path(tmp) / "ra"
            cfg_file = Path(tmp) / "cfg.json"
            cfg_file.write_text(json.dumps({"don_hang": {"S": 10}, "dai_toi_da": 9000.0}), encoding="utf-8")

            with mock.patch.object(cli_main, "toi_uu", side_effect=fake_toi_uu):
                ma = cli_main.main([
                    "--ra", str(thu_muc),
                    "--cau-hinh", str(cfg_file),
                    "--canh-soi", "nghieng_nhe",
                    "--nghieng", "2.0",
                    "--do-co-x", "0.02",
                    "--do-co-y", "0.01",
                    "--ep-keo", "TAY,VIEN_CO",
                    "--chong-lech-mau",
                    "--ao-moi-doan", "2",
                    "--cache", str(Path(tmp) / "cache"),
                    "--song-song", "2",
                    "--giay-nhanh", "1.0",
                    "--uoc-tinh-thong-minh",
                ])

            self.assertEqual(ma, 0)
            self.assertTrue((thu_muc / "so_do_1.dxf").is_file())
            self.assertTrue((thu_muc / "so_do_1.svg").is_file())
            self.assertTrue((thu_muc / "so_do_1.plt").is_file())

            kh = json.loads((thu_muc / "ke_hoach.json").read_text(encoding="utf-8"))
            self.assertTrue(kh["hop_le"])
            self.assertEqual(kh["so_do"][0]["file"], "so_do_1.dxf")
            self.assertEqual(kh["so_do"][0]["file_plt"], "so_do_1.plt")
            self.assertIn("luu_vet", kh)
            self.assertEqual(len(kh["luu_vet"]["sha256_rap"]), 64)
            # Lưu vết phải ghi đúng độ co gốc người dùng cấu hình (trước khi zero hóa trong cfg_chay)
            self.assertAlmostEqual(kh["luu_vet"]["quy_tac"]["do_co_x"], 0.02)
            self.assertAlmostEqual(kh["luu_vet"]["quy_tac"]["do_co_y"], 0.01)
            self.assertEqual(kh["luu_vet"]["quy_tac"]["che_do_canh_soi"], "nghieng_nhe")
            self.assertTrue(kh["luu_vet"]["quy_tac"]["dung_uoc_tinh_thong_minh"])
            self.assertEqual(kh["luu_vet"]["quy_tac"]["song_song_so_do"], 2)


if __name__ == "__main__":
    unittest.main()
