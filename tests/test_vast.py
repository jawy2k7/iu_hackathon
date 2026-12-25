"""Kiểm phần không cần mạng của scripts/vast: bộ lọc máy, lệnh khởi động, tự hủy."""

import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

GOC = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("thue", GOC / "scripts" / "vast" / "thue.py")
thue = importlib.util.module_from_spec(spec)
spec.loader.exec_module(thue)


class TestThue(unittest.TestCase):
    def test_loc_chi_lay_may_tron(self) -> None:
        q = thue.loc(32, 32, 5)
        self.assertEqual((q["gpu_frac"], q["rented"], q["verified"]), ({"eq": 1}, {"eq": False}, {"eq": True}))
        self.assertEqual(q["cpu_cores_effective"], {"gte": 32, "lte": 32})

    def test_lenh_khoi_dong_chi_nhan_so(self) -> None:
        lenh = thue.lenh_khoi_dong(["600", "3", "111"], "nhanh")
        self.assertTrue(lenh.endswith("exec bash iu/scripts/vast/chay.sh 600 3 111"))
        self.assertEqual(subprocess.run(["bash", "-n", "-c", lenh]).returncode, 0)
        with self.assertRaises(ValueError):
            thue.lenh_khoi_dong(["600; rm -rf /"], "nhanh")

    def test_khong_thue_khi_vuot_tran(self) -> None:
        goi = mock.Mock(return_value={"offers": [{"dph_total": 0.9}]})
        with mock.patch.object(thue, "goi", goi), mock.patch("sys.argv", ["thue", "thue", "7", "--tran", "0.5", "600", "3", "111"]):
            with self.assertRaises(SystemExit) as e:
                thue.main()
        self.assertIn("vượt trần", str(e.exception))
        self.assertEqual(goi.call_count, 1)  # chỉ hỏi giá, chưa gọi lệnh thuê

    @unittest.skipUnless(os.name == "posix", "cần bash")
    def test_hong_thi_tu_huy_dung_may(self) -> None:
        with tempfile.TemporaryDirectory() as t:
            for ten, than in (("curl", 'echo "$@" > "$T/curl.txt"'), ("git", "exit 7"), ("sleep", '[ "$1" = infinity ] || exit 0')):
                p = Path(t) / ten
                p.write_text(f"#!/bin/sh\n{than}\n")
                p.chmod(0o755)
            r = subprocess.run(["bash", str(GOC / "scripts/vast/chay.sh"), "1", "0", "111"], capture_output=True, text=True, timeout=30,
                               env=os.environ | {"PATH": f"{t}:{os.environ['PATH']}", "T": t, "VIEC": f"{t}/viec", "CAI": "0", "CONTAINER_ID": "42", "CONTAINER_API_KEY": "k"})
            self.assertIn("HONG", r.stdout)
            self.assertIn("/api/v0/instances/42/", (Path(t) / "curl.txt").read_text())


class TestDonGoc(unittest.TestCase):
    def test_du_29_don_hai_che_do(self) -> None:
        ten = [d.split()[1] for d in (GOC / "scripts/vast/don.sha256").read_text().splitlines()]
        self.assertEqual(len(ten), 58)
        self.assertEqual({t[4:] for t in ten}, {"moi_bo.json", "mot_chieu.json"})


if __name__ == "__main__":
    unittest.main()
