"""Test bộ rập đồ denim (scripts/gen_denim.py). Chạy: uv run python -m tests.test_denim"""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts.gen_denim import DO_DENIM, ROOT
from scripts.gen_stress import problem
from scripts.tao_don import tao_don
from src.ghep_cpp import tim_hoac_build_cpp
from src.so_do import kiem_tra
from src.verifier import check_input

DENIM = ROOT / "tests" / "denim"


class DoDenim(unittest.TestCase):
    """Rập đúng định dạng và solver xếp hợp lệ mọi loại đồ, kể cả đơn ít mảnh."""

    def test_dinh_dang(self) -> None:
        for ten, (_, f) in DO_DENIM.items():
            with self.subTest(ten):
                de = json.loads(json.dumps(problem(f())))
                self.assertFalse(check_input(de))
                self.assertEqual(de, json.loads((DENIM / f"{ten}.json").read_text(encoding="utf-8")))

    def test_cap_short_dai_hop_ly(self) -> None:
        """Cạp của short phải dài theo vòng bụng (nửa vòng, trên 380 mm), không co theo chiều dài quần."""
        for ten in ("short_nam", "short_nu"):
            cap = next(p for p in DO_DENIM[ten][1]() if p["id"] == "Cap")
            self.assertGreater(max(x for x, _ in cap["vertices"]) - min(x for x, _ in cap["vertices"]), 380)

    def test_xep_hop_le(self) -> None:
        nest = tim_hoac_build_cpp()
        if not nest:
            self.skipTest("không có trình biên dịch C++")
        for ten, huong, co in (("short_nam", "mot_chieu", []), ("short_nu", "moi_bo", []), ("vay_chu_a", "mot_chieu", ["--it-manh", "250"]),
                               ("ghi_le", "moi_bo", ["--it-manh", "250"])):
            with self.subTest(ten), tempfile.TemporaryDirectory() as tmp:
                don = tao_don(json.loads((DENIM / f"{ten}.json").read_text(encoding="utf-8")), {"S": 1, "M": 2, "L": 1}, huong)
                vao, ra = Path(tmp) / "don.json", Path(tmp) / "ra.json"
                vao.write_text(json.dumps(don), encoding="utf-8")
                r = subprocess.run([str(nest), "so-do", str(vao), str(ra), "--time", "6", "--threads", "2", *co],
                                   capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(r.returncode, 0, r.stderr)
                kq = json.loads(ra.read_text(encoding="utf-8"))
                self.assertEqual(kiem_tra(don, kq)["errors"], [])
                self.assertGreater(kq["density"], 0.7)


if __name__ == "__main__":
    unittest.main()
