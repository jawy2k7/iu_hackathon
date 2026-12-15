"""Test --shard k/m và --resume trong scripts/benchmark.py."""
from __future__ import annotations

import csv
import json
import os
import tempfile
import unittest
from unittest import mock

from scripts import benchmark


def _make_dataset(n: int = 8) -> tuple[str, str]:
    d = tempfile.mkdtemp()
    data = os.path.join(d, "train")
    os.makedirs(data)
    for i in range(n):
        with open(os.path.join(data, f"set_{i:06d}.json"), "w", encoding="utf-8") as f:
            json.dump({"L": 600, "W": 150, "pieces": []}, f)
    return d, data


class TestBenchmarkShardResume(unittest.TestCase):
    def test_select_files_shard(self) -> None:
        _, data = _make_dataset(8)
        s0 = [os.path.basename(p) for p in benchmark.select_files(data, "", 20, "0/4", files_explicit=False)]
        s1 = [os.path.basename(p) for p in benchmark.select_files(data, "", 20, "1/4", files_explicit=False)]
        s2 = [os.path.basename(p) for p in benchmark.select_files(data, "", 20, "2/4", files_explicit=False)]
        s3 = [os.path.basename(p) for p in benchmark.select_files(data, "", 20, "3/4", files_explicit=False)]
        self.assertEqual(s0, ["set_000000.json", "set_000004.json"])
        self.assertEqual(s1, ["set_000001.json", "set_000005.json"])
        self.assertEqual(sorted(s0 + s1 + s2 + s3), [f"set_{i:06d}.json" for i in range(8)])

    def test_invalid_shard_raises(self) -> None:
        for bad in ("4/4", "-1/4", "0/0", "abc"):
            with self.assertRaises(ValueError):
                benchmark.parse_shard(bad)

    def test_resume_skips_valid_and_reruns_failed(self) -> None:
        d, data = _make_dataset(4)
        out_csv = os.path.join(d, "sub", "res.csv")
        os.makedirs(os.path.dirname(out_csv))
        with open(out_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=benchmark.FIELDS)
            w.writeheader()
            w.writerow({"file": "set_000000", "n_ub": 10, "time_s": 1.2, "n": 8, "valid": True, "utilization": 0.8, "WA": 100.0, "error": ""})
            w.writerow({"file": "set_000001", "n_ub": 10, "time_s": 1.0, "n": 0, "valid": False, "utilization": 0.0, "WA": 900.0, "error": "boom"})

        ran = []

        def fake_run_one(path, out_dir, budget, extra=(), trial_dir=""):
            name = os.path.splitext(os.path.basename(path))[0]
            ran.append(name)
            return {"file": name, "n_ub": 10, "time_s": 1.5, "n": 9, "valid": True, "utilization": 0.85, "WA": 80.0, "error": ""}

        with mock.patch.object(benchmark, "run_one", side_effect=fake_run_one):
            rc = benchmark.main(["--data", data, "--files", "4", "--jobs", "1", "--resume", "--out", out_csv])
        self.assertEqual(rc, 0)
        self.assertEqual(ran, ["set_000001", "set_000002", "set_000003"])
        with open(out_csv, encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["n"], "8")
        self.assertEqual(rows[1]["n"], "9")

        # Chạy lại lần nữa khi đã xong hết: không chạy thêm file nào
        ran.clear()
        with mock.patch.object(benchmark, "run_one", side_effect=fake_run_one):
            rc2 = benchmark.main(["--data", data, "--files", "4", "--jobs", "1", "--resume", "--out", out_csv])
        self.assertEqual(rc2, 0)
        self.assertEqual(ran, [])


if __name__ == "__main__":
    unittest.main()
