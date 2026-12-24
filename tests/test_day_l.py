"""Test chế độ lấp đầy chiều dài L cố định (src/day_l.py)."""
import doctest
import time
import unittest
from unittest import mock

from src import day_l
from src.so_do import kiem_tra, tim_hoac_build_cpp


def don(L: float, tran: tuple[int, int] = (9, 9)) -> dict:
    """Hai cỡ hình chữ nhật cao trọn khổ, nên chiều dài đúng bằng tổng bề ngang + khe."""
    return {"W": 1000, "max_L": L, "huong": "moi_bo", "sizes": [
        {"size": t, "sets": n, "pieces": [{"id": "m", "quantity": 1, "vertices": [[0, 0], [w, 0], [w, 990], [0, 990]]}]}
        for t, n, w in (("S", tran[0], 300), ("M", tran[1], 400))]}


class LapDay(unittest.TestCase):
    def test_doctest(self) -> None:
        self.assertEqual(doctest.testmod(day_l).failed, 0)

    def test_tron_co_lap_cho_thua(self) -> None:
        """L = 1010: cỡ M nhiều nhất 2 bộ (800), trộn 2 S + 1 M được 1000."""
        self.assertIsNotNone(tim_hoac_build_cpp())
        d = don(1010)
        kq = day_l.lap_day(d, 20, 1.5, 2)
        self.assertEqual(kq["bo"], {"S": 2, "M": 1})
        self.assertLessEqual(kq["length"], 1010)
        con = {**d, "sizes": [{**c, "sets": kq["bo"][c["size"]]} for c in d["sizes"]]}
        self.assertEqual(kiem_tra(con, kq)["errors"], [])

    def test_khong_vuot_so_can(self) -> None:
        self.assertEqual(day_l.lap_day(don(1010, (0, 1)), 6, 1.5, 2)["bo"], {"S": 0, "M": 1})

    def test_dau_vao_sai_va_khong_lot(self) -> None:
        with self.assertRaises(ValueError):
            day_l.lap_day({**don(1), "max_L": 0}, 5)
        with mock.patch.object(day_l, "giai", return_value={"length": 9e9, "density": 0.5}), self.assertRaises(RuntimeError):
            day_l.lap_day(don(1010), 5, 1)

    def test_hut_lien_tiep_thi_lui_dan(self) -> None:
        """Mỗi lần xếp kém hơn lần trước một chút: nhắm lại đúng mức vừa đạt thì lần nào cũng hụt sát mép L."""
        d = don(5000, (200, 200))
        for c, w in zip(d["sizes"], (11, 13)):
            c["pieces"][0]["vertices"] = [[0, 0], [w, 0], [w, 990], [0, 990]]
        lan = []

        def xep_gia(thu: dict, *_: object) -> dict:
            lan.append(1)
            time.sleep(0.1)
            phu = 0.80 - 0.003 * len(lan)
            return {"density": phu, "length": sum(c["sets"] * day_l.dien_tich_bo(c) for c in thu["sizes"]) / phu / 1000}

        with mock.patch.object(day_l, "giai", side_effect=xep_gia):
            self.assertLessEqual(day_l.lap_day(d, 1.6, 0.1)["length"], 5000)


if __name__ == "__main__":
    unittest.main()
