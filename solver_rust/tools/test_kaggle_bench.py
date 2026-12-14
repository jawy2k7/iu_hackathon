#!/usr/bin/env python3
"""End-to-end dry run of the Kaggle pipeline without Kaggle: bundle -> fake /kaggle/input -> kernel.py -> collect.
python3 tools/test_kaggle_bench.py   (≈ 1 min; needs cargo + the musl target, node)"""
import csv, json, os, shutil, subprocess, sys, tarfile, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "tools/kaggle_bench.py")


class KaggleDryRun(unittest.TestCase):
    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, KAGGLE_BENCH_STAGE=os.path.join(td, "stage"), KAGGLE_USERNAME="tester")
            run = lambda *a, **kw: subprocess.run([sys.executable, TOOL, *a, "--dry-run"], env=env, check=True, capture_output=True, text=True, **kw)
            run("bundle")
            md = json.load(open(os.path.join(td, "stage/dataset/dataset-metadata.json")))
            self.assertEqual(md["id"], "tester/fabric-nesting-bundle")
            names = tarfile.open(os.path.join(td, "stage/dataset/bundle.tar.gz")).getnames()
            for need in ("bin/nest-gnu", "bin/nest-musl", "bench/run.py", "checker/check.mjs", "data/train/set_000000.json"):
                self.assertIn(need, names)
            self.assertFalse(any(n.startswith((".git", "target", "ai/")) for n in names))
            # 12 h cap guard
            bad = subprocess.run([sys.executable, TOOL, "launch", "--set", "train", "--time", "600", "--shards", "2", "--tag", "x", "--dry-run"], env=env, capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0); self.assertIn("12 h cap", bad.stderr)
            run("launch", "--set", "smoke", "--time", "3", "--limit", "2", "--shards", "2", "--tag", "dry", "--extra", "--threads 1")
            kd = os.path.join(td, "stage/kernels/fn-dry-s1")
            # --only pushes just the named shards (Kaggle may allow 1 concurrent batch session)
            shutil.rmtree(os.path.join(td, "stage/kernels"))
            run("launch", "--set", "smoke", "--time", "3", "--limit", "2", "--shards", "2", "--only", "1", "--tag", "dry", "--extra", "--threads 1")
            self.assertEqual(os.listdir(os.path.join(td, "stage/kernels")), ["fn-dry-s1"])
            # --accelerator runs on a many-core TPU/GPU host (separate quota); metadata must ask for it
            run("launch", "--set", "smoke", "--time", "3", "--limit", "2", "--shards", "2", "--only", "0", "--tag", "dry", "--accelerator", "TpuV5E8", "--extra", "--threads 1")
            km0 = json.load(open(os.path.join(td, "stage/kernels/fn-dry-s0/kernel-metadata.json")))
            self.assertEqual(km0["machine_shape"], "TpuV5E8"); self.assertTrue(km0["enable_tpu"]); self.assertFalse(km0["enable_gpu"])
            km = json.load(open(os.path.join(kd, "kernel-metadata.json")))
            self.assertTrue(km["is_private"]); self.assertEqual(km["dataset_sources"], ["tester/fabric-nesting-bundle"])
            # simulate Kaggle: dataset mounted read-only-ish under input/, kernel writes to working/
            inp, work = os.path.join(td, "input/fabric-nesting-bundle"), os.path.join(td, "working")
            os.makedirs(inp); os.makedirs(work)
            shutil.copy(os.path.join(td, "stage/dataset/bundle.tar.gz"), inp)
            k = subprocess.run([sys.executable, os.path.join(kd, "kernel.py")], cwd=work, capture_output=True, text=True,
                               env=dict(os.environ, KAGGLE_INPUT=os.path.dirname(inp), KAGGLE_WORK=work), timeout=300)
            self.assertEqual(k.returncode, 0, k.stdout[-2000:] + k.stderr[-2000:])
            info = json.load(open(os.path.join(work, "run_info.json")))
            self.assertEqual(info["checker_selftest_rc"], 0); self.assertEqual(info["nest"], "bin/nest-gnu")
            self.assertFalse(os.path.exists(os.path.join(work, "fn")))
            out = os.path.join(td, "stage/out/dry/s1"); os.makedirs(out)
            for f in os.listdir(work): shutil.copy(os.path.join(work, f), out) if os.path.isfile(os.path.join(work, f)) else None
            dest = os.path.join(td, "merged.csv")
            run("collect", "--tag", "dry", "--shards", "2", "-o", dest)
            rows = list(csv.DictReader(open(dest)))
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(r["valid"] == "True" and int(r["n"]) > 0 for r in rows), rows)


class PushError(unittest.TestCase):
    def test_detects_kaggle_push_error(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("kb", TOOL); kb = importlib.util.module_from_spec(spec); spec.loader.exec_module(kb)
        self.assertTrue(kb.push_failed("Kernel push error: Maximum batch CPU session count of 1 reached."))
        self.assertFalse(kb.push_failed("Kernel version 1 successfully pushed.  Please check progress at https://www.kaggle.com/code/u/x"))


if __name__ == "__main__":
    unittest.main()
