"""Kiểm phần chọn mức luồng và đọc kết quả của scripts/do_luong.py, thêm một lượt chạy thật rất ngắn."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GOC))

from scripts import do_luong as dl  # noqa: E402

NEST = GOC / "solver_cpp" / "bin" / ("nest.exe" if os.name == "nt" else "nest")
MAY = {"cpu": "CPU thử", "luong_thay": 32, "luong_duoc_chia": 32, "nhan_that": 16}


def dong(don: str, cau_hinh: str, do_phu: float | str, hat: int = 1, loi: str = "") -> dict[str, str]:
    """Một dòng do_phu.csv."""
    return {"don": don, "huong": "moi_bo", "so_bo": "20", "so_manh": "320", "cau_hinh": cau_hinh, "giay": "60.0",
            "hat_giong": str(hat), "dai_mm": "1", "do_phu": str(do_phu), "khe_mm": "1", "loi": loi, "thoi_gian_s": "60"}


class TestMucLuong(unittest.TestCase):
    def test_theo_may(self) -> None:
        self.assertEqual(dl.muc_luong(32, 16), [4, 8, 16, 32])  # Ryzen 9950X
        self.assertEqual(dl.muc_luong(16, 10), [4, 8, 10, 16])  # 12600K
        self.assertEqual(dl.muc_luong(4, None), [1, 2, 4])
        self.assertEqual(dl.muc_luong(1, 1), [1])

    def test_tach(self) -> None:
        self.assertEqual(dl.tach("16"), (1, 16))
        self.assertEqual(dl.tach("4x8"), (4, 8))
        for sai in ("0", "x8", "4x", "4x0", "-1", "8 "):
            with self.assertRaises(ValueError):
                dl.tach(sai)

    def test_han_muc_cgroup(self) -> None:
        with tempfile.TemporaryDirectory() as t:
            self.assertIsNone(dl.han_muc_cgroup(Path(t)))
            (Path(t) / "cpu").mkdir()
            (Path(t) / "cpu" / "cpu.cfs_quota_us").write_text("400000\n")
            (Path(t) / "cpu" / "cpu.cfs_period_us").write_text("100000\n")
            self.assertEqual(dl.han_muc_cgroup(Path(t)), 4.0)
            (Path(t) / "cpu.max").write_text("800000 100000\n")
            self.assertEqual(dl.han_muc_cgroup(Path(t)), 8.0)
            (Path(t) / "cpu.max").write_text("max 100000\n")
            self.assertIsNone(dl.han_muc_cgroup(Path(t)))


class TestTomTat(unittest.TestCase):
    def test_so_tung_cap_va_bo_cap_thieu(self) -> None:
        ds = [dong("a", "8", 84), dong("a", "16", 85), dong("b", "8", 80), dong("b", "16", 81.2), dong("c", "8", 90)]
        muc, o = dl.so_cap(ds, "moi_bo", "60.0")
        self.assertEqual(muc, ["8", "16"])
        self.assertEqual(set(o["8"]), {("a", "moi_bo", "1"), ("b", "moi_bo", "1")})  # đơn c chưa đo ở mức 16
        m, s = dl.lech(o["16"], o["8"])
        self.assertAlmostEqual(m, 1.1)
        self.assertAlmostEqual(s, 0.1)

    def test_it_cap_thi_chua_ket_luan(self) -> None:
        ds = [dong(d, c, x) for d, a, b in (("a", 84, 85), ("b", 80, 81.2)) for c, x in (("8", a), ("16", b))]
        self.assertIn("Chưa phân biệt được với: 8.", dl.tom_tat(MAY, [], ds))  # +1,1 ± 0,1 nhưng mới 2 cặp
        self.assertIn("Chưa phân biệt được với: 8.", dl.tom_tat(MAY, [], ds[:2]))
        ds += [dong("c", "8", 82), dong("c", "16", 83.1), dong("d", "8", 82), dong("d", "16", 83)]
        chu = dl.tom_tat(MAY, [], ds)
        self.assertIn("Cao nhất: 16 luồng.", chu)
        self.assertNotIn("Chưa phân biệt", chu)

    def test_chenh_nho_hon_sai_so_thi_noi_ro(self) -> None:
        ds = [dong("a", "8", 84), dong("a", "16", 85), dong("b", "8", 81), dong("b", "16", 80.5)]
        self.assertIn("Cao nhất: 16 luồng. Chưa phân biệt được với: 8.", dl.tom_tat(MAY, [], ds))

    def test_luot_loi_khong_tinh_vao_trung_binh(self) -> None:
        ds = [dong("a", "8", 84), dong("a", "16", "", loi="khe 0.9"), dong("b", "8", 80), dong("b", "16", 81)]
        self.assertEqual(set(dl.so_cap(ds, "moi_bo", "60.0")[1]["8"]), {("b", "moi_bo", "1")})
        self.assertIn("Lượt có lỗi: 1/4", dl.tom_tat(MAY, [], ds))

    def test_gop_hai_che_do(self) -> None:
        ds = [dong("a", "8", 84), dong("a", "16", 85)]
        self.assertNotIn("Gộp các chế độ", dl.tom_tat(MAY, [], ds))
        ds += [r | {"huong": "mot_chieu"} for r in ds]
        self.assertEqual(len(dl.so_cap(ds, None, "60.0")[1]["8"]), 2)
        self.assertIn("Gộp các chế độ", dl.tom_tat(MAY, [], ds))

    def test_canh_bao_may_bi_chia_se(self) -> None:
        td = [{"lan": "1", "luong": "1", "giay": "10", "so_lan_thu": "10000000"}, {"lan": "2", "luong": "1", "giay": "10", "so_lan_thu": "5000000"}]
        self.assertIn("bị chia sẻ", dl.tom_tat(MAY, td, []))


@unittest.skipUnless(NEST.exists(), "chưa có lõi C++")
class TestChayThat(unittest.TestCase):
    def test_mot_luot_ngan(self) -> None:
        don = dl.tao_don(json.loads((GOC / "tests/stress/r02_quan_jean_nho.json").read_text(encoding="utf-8")), {"S": 1, "M": 1}, "moi_bo")
        with tempfile.TemporaryDirectory() as t:
            ra = Path(t) / "thu.json"
            kq = dl.do_mot_luot(str(NEST), don, "2x1", 2, 1, ra)
            self.assertEqual(kq["loi"], "")
            self.assertGreater(kq["do_phu"], 50)
            self.assertGreaterEqual(kq["khe_mm"], 1)
            self.assertEqual([p.name for p in Path(t).iterdir()], ["thu.json"])  # dọn hết tệp tạm
            self.assertAlmostEqual(dl.kiem_tra(don, json.loads(ra.read_text(encoding="utf-8")))["length"], kq["dai_mm"], places=2)
            tep = Path(t) / "don.json"
            tep.write_text(json.dumps(don), encoding="utf-8")
            goi = dl.dong_goi(don, json.loads(ra.read_text(encoding="utf-8")))  # nén rồi mở lại phải ra đúng bản vẽ đó
            lai = dl.kiem_tra(don, dl.mo_goi(don, goi))
            self.assertTrue(lai["valid"], lai["errors"][:2])
            self.assertAlmostEqual(lai["length"], kq["dai_mm"], places=2)
            self.assertLess(len(goi), 4000)
            self.assertEqual(dl.don_tu_tep([Path(t) / "don.json"], "mot_chieu")["don"]["huong"], "mot_chieu")
            self.assertGreater(dl.do_toc_do(str(NEST), tep, 1, 1), 1000)


if __name__ == "__main__":
    unittest.main()
