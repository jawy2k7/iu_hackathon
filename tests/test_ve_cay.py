"""Kiểm tệp cây nghiên cứu đọc được và đủ nguồn cho mỗi ý."""

import sys
import unittest
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GOC / "scripts"))

import ve_cay  # noqa: E402


class TestVeCay(unittest.TestCase):
    def setUp(self) -> None:
        self.s = ve_cay.TEP.read_text(encoding="utf-8")

    def test_moi_y_co_so_va_nguon(self) -> None:
        dong = [d for d in ve_cay.doc_muc(self.s, 3).splitlines() if d.startswith("- ")]
        self.assertTrue(dong)
        for d in dong:
            self.assertEqual(len(d.split(" · ")), 3, d)
            self.assertIn(d[2:].split(" ")[0], ve_cay.TRANG_THAI, d)

    def test_cay_nhanh_khong_trung_va_khong_nhay_bac(self) -> None:
        ds = ve_cay.doc_nhanh(self.s)
        ten = [d[1] for d in ds]
        self.assertEqual(len(ten), len(set(ten)))
        for truoc, sau in zip(ds, ds[1:]):
            self.assertLessEqual(sau[0], truoc[0] + 1, sau[1])

    def test_moc_vong_loai_tang_dan_theo_ngay(self) -> None:
        moc = ve_cay.doc_moc(self.s)
        self.assertGreaterEqual(len(moc), 2)
        self.assertEqual([m[0] for m in moc], sorted(m[0] for m in moc))


if __name__ == "__main__":
    unittest.main()
