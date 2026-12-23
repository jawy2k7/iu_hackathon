"""Bộ đơn theo cơ cấu sản phẩm: rập mới là đa giác đơn, trọng số đúng từng tập, sinh hai lần giống nhau.

Cần thư mục giac_so_do (biến KH_REPO_DO, mặc định ../iu_hackathon/giac_so_do); không có thì bỏ qua. Không mượn rập v1.1.
"""
from __future__ import annotations

import collections
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
BO = GOC / "benchmarks" / "don_xuong"
REPO_DO = Path(os.environ.get("KH_REPO_DO", GOC.parent / "iu_hackathon" / "giac_so_do")).resolve()
sys.path.insert(0, str(BO))


@unittest.skipUnless((REPO_DO / "benchmarks" / "train_v1").is_dir(), "không có giac_so_do")
class DonCoCau(unittest.TestCase):
    def test_rap_moi_la_da_giac_don(self) -> None:
        sys.path.append(str(REPO_DO))
        from benchmarks.train_v1 import sinh_train as st
        import kiem_don
        import rap_them
        for ho, sp in rap_them.san_pham(st).items():
            for m in sp["manh"]:
                for k in (-6, 0, 6):
                    for seed in (1, 2, 3):
                        v = st.dung_manh(m, k, 1.0, None, {"w": 1.0, "h": 1.0, "seed": seed})["vertices"]
                        self.assertTrue(kiem_don.da_giac_don(v), (ho, m.id, k, seed))
                        self.assertLessEqual(len(v), 256)

    def test_trong_so_tung_tap_va_lap_lai_giong_nhau(self) -> None:
        cc = json.loads((BO / "co_cau.json").read_text(encoding="utf-8"))["nhom_lon"]
        with tempfile.TemporaryDirectory() as tam:
            ra = [Path(tam) / x for x in ("a", "b")]
            for d in ra:
                subprocess.run([sys.executable, str(BO / "sinh_don.py"), "--repo-do", str(REPO_DO), "--ra", str(d),
                                "--co-cau", str(BO / "co_cau.json")], check=True, capture_output=True)
            man = (ra[0] / "MANIFEST.json").read_bytes()
            self.assertEqual(man, (ra[1] / "MANIFEST.json").read_bytes())
            files = json.loads(man)["files"]
        self.assertEqual(len(files), 1000)
        self.assertTrue(all(f["id"].startswith("cc_") for f in files))
        tong = sum(x["trong_so"] for x in cc.values())
        for tap, n in (("train", 600), ("val", 200), ("holdout", 200)):
            dem = collections.Counter(f["nhom_lon"] for f in files if f["split"] == tap)
            self.assertEqual(sum(dem.values()), n)
            for g, x in cc.items():
                self.assertEqual(dem[g], round(n * x["trong_so"] / tong), (tap, g))


if __name__ == "__main__":
    unittest.main()
