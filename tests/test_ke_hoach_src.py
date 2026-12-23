"""Test kế hoạch cắt (src/ke_hoach.py). Chạy: uv run python -m tests.test_ke_hoach"""
from __future__ import annotations

import itertools
import json
import random
import unittest
from pathlib import Path

from scripts.tao_don import tao_don
from src.ghep_cpp import tim_hoac_build_cpp
from src.ke_hoach import HAO_MM, KeHoach, cac_ke_hoach, chon, don_ban_ve, lap, tim
from src.so_do import kiem_tra

SHORT = Path(__file__).resolve().parent / "denim" / "short_nam.json"


def vet_can(can: list[int], dai: list[float], max_L: float, so_ban: int, du: int) -> float:
    """Tổng vải ít nhất khi thử hết mọi tập bản vẽ và số lớp (chỉ cho đơn rất nhỏ)."""
    bo = [n for n in itertools.product(*(range(c + 1) for c in can))
          if any(n) and HAO_MM + sum(a * b for a, b in zip(n, dai)) <= max_L]
    tot = float("inf")
    for ban in itertools.combinations(bo, so_ban):
        for lop in itertools.product(range(1, max(can) + 1), repeat=so_ban):
            cat = [sum(p * b[z] for p, b in zip(lop, ban)) for z in range(len(can))]
            if all(x >= c for x, c in zip(cat, can)) and sum(cat) - sum(can) <= du:
                tot = min(tot, sum(p * (HAO_MM + sum(a * d for a, d in zip(b, dai))) for p, b in zip(lop, ban)))
    return tot


class ChiaDon(unittest.TestCase):
    """Phần chia đơn, không cần lõi C++."""

    def dung(self, k: KeHoach, can: list[int], dai: list[float], max_L: float, du: int) -> None:
        cat = [sum(p * b[z] for p, b in zip(k.lop, k.bo)) for z in range(len(can))]
        self.assertTrue(all(x >= c for x, c in zip(cat, can)), "cắt thiếu")
        self.assertLessEqual(sum(cat) - sum(can), du)
        for b in k.bo:
            self.assertLessEqual(HAO_MM + sum(n * d for n, d in zip(b, dai)), max_L + 1e-6)

    def test_luon_du_va_khong_qua_muc(self) -> None:
        rng = random.Random(3)
        for _ in range(12):
            can = [rng.choice((1, 3, 20, 98, 200, 700)) for _ in range(rng.randint(1, 6))]
            dai = [rng.uniform(400, 1300) for _ in can]
            du = int(0.03 * sum(can))
            for k in cac_ke_hoach(can, dai, 9000, du, 3, 0.3).values():
                with self.subTest(can=can, lop=k.lop):
                    self.dung(k, can, dai, 9000, du)

    def test_bang_vet_can(self) -> None:
        for can, so_ban, du in (([3, 5], 1, 3), ([3, 5], 2, 0), ([1, 6], 2, 1), ([4, 4], 1, 0), ([1, 2, 4], 2, 1)):
            dai = [900.0, 1000.0, 1100.0][:len(can)]
            with self.subTest(can=can, so_ban=so_ban):
                k = tim(can, dai, 3500, so_ban, du, 1.0)
                self.assertAlmostEqual(k.vai if k else float("inf"), vet_can(can, dai, 3500, so_ban, du), places=6)

    def test_mot_co_qua_it(self) -> None:
        """5 S, 200 M, 100 L: một bản vẽ phải dư nhiều, tự chuyển sang hai bản và gần như không dư."""
        can, dai = [5, 200, 100], [900.0, 1000.0, 1100.0]
        kh = cac_ke_hoach(can, dai, 10000, 9, 3, 1.0)
        self.assertNotIn(1, kh)
        k = chon(kh)
        self.assertEqual(len(k.lop), 2)
        self.assertLessEqual(k.vai, 1.01 * sum(a * b for a, b in zip(can, dai)) * 10000 / (10000 - HAO_MM))


    def test_nguong_them_ban_ve(self) -> None:
        """Đơn chia đều chỉ cần một bản vẽ; ngưỡng 0 % thì chọn cách ít vải nhất."""
        kh = cac_ke_hoach([100, 200, 100], [130.0, 137.0, 145.0], 6000, 12, 2, 1.0)
        self.assertEqual(len(chon(kh).lop), 1)
        self.assertEqual(chon(kh, 0).vai, min(k.vai for k in kh.values()))


class XepThat(unittest.TestCase):
    """Cả quy trình với lõi C++."""

    def yeu_cau(self, **them) -> dict:
        d = tao_don(json.loads(SHORT.read_text(encoding="utf-8")), {"S": 2, "M": 60, "L": 31}, "mot_chieu")
        for c in d["sizes"]:
            c["can"] = c.pop("sets")
        return {**d, "max_L": 4000, "max_lop": 10, **them}

    def test_ca_quy_trinh(self) -> None:
        nest = tim_hoac_build_cpp()
        if not nest:
            self.skipTest("không có trình biên dịch C++")
        yc = self.yeu_cau()
        kq = lap(yc, 20, 2, nest=nest)
        self.assertLessEqual(sum(kq["du"].values()), 0.03 * 93)
        for b in kq["ban_ve"]:
            don = don_ban_ve(yc, tuple(b["so_bo"].get(c["size"], 0) for c in yc["sizes"]))
            self.assertEqual(kiem_tra(don, b)["errors"], [])
            self.assertLessEqual(b["length"], 4000)
            self.assertEqual(b["so_lan_trai"], -(-b["so_lop"] // 10))
        for c in yc["sizes"]:
            cat = sum(b["so_lop"] * b["so_bo"].get(c["size"], 0) for b in kq["ban_ve"])
            self.assertEqual(cat, kq["cat_ra"][c["size"]])
            self.assertGreaterEqual(cat, c["can"])
        with self.assertRaisesRegex(ValueError, "cần cho dư khoảng"):
            lap(self.yeu_cau(max_ban_ve=1, du_toi_da=0), 10, 2, nest=nest)
        with self.assertRaisesRegex(ValueError, "ngắn hơn một bộ"):
            lap(self.yeu_cau(max_L=300), 10, 2, nest=nest)

    def test_dau_vao_sai(self) -> None:
        for them in ({"du_toi_da": -1}, {"huong": "ngang"}, {"sizes": []}):
            with self.subTest(them), self.assertRaises(ValueError):
                lap(self.yeu_cau(**them), 5, 2)


if __name__ == "__main__":
    unittest.main()
