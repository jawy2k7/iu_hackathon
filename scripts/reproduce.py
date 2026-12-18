#!/usr/bin/env python3
"""Kịch bản tái lập & kiểm chứng 1 lệnh dành cho reviewer / giám khảo.

Thực hiện lần lượt:
  1. Biên dịch solver C++17 (bin/nest + bin/harness) đa nền tảng (Windows / Linux / macOS).
  2. Chạy 35 unit tests cho bộ kiểm định độc lập src/verifier.py.
  3. Chạy solver trên toàn bộ 14 ca stress test (tests/stress/s01..s14) và kiểm định chéo
     bằng CẢ HAI checker (solver_cpp/tools/checker.py --max-tilt 8 và src/verifier.py).
  4. (Tùy chọn) Chạy thêm một file mẫu cụ thể qua --sample PATH --time SEC.

Cách dùng:
    python scripts/reproduce.py
    python scripts/reproduce.py --time 4 --jobs 4 --max-tilt 8
    python scripts/reproduce.py --sample ../ITHackathon/train/set_000450.json --sample-time 20
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import solve  # noqa: E402

DONE_RE = re.compile(
    r"done:\s*n=(\d+)\s*\(upper bound (\d+)\),\s*utilization=([0-9.]+).*max_tilt=([0-9.]+)deg"
)


def run_stress_one(inp: Path, out_dir: Path, nest_bin: Path, secs: float, threads: int, max_tilt: float) -> dict:
    out = out_dir / inp.name
    cmd = [
        str(nest_bin), str(inp), str(out),
        "--time", str(secs), "--threads", str(threads), "--max-tilt", str(max_tilt),
    ]
    p = subprocess.run(cmd, capture_output=True, text=True)
    m = DONE_RE.search(p.stderr)
    n = int(m.group(1)) if m else -1
    ub = int(m.group(2)) if m else -1
    tilt = float(m.group(4)) if m else -1.0

    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    chk_cmd = [sys.executable, str(ROOT / "solver_cpp" / "tools" / "checker.py"), str(inp), str(out)]
    if 0 <= max_tilt < 45 and "diagonal_only" not in inp.name:
        chk_cmd += ["--max-tilt", str(max_tilt)]
    c = subprocess.run(chk_cmd, capture_output=True, text=True, env=env)

    v = subprocess.run(
        [sys.executable, "-m", "src.verifier", str(inp), str(out), "--json"],
        cwd=str(ROOT), capture_output=True, text=True, env=env,
    )
    ok_v = False
    if v.returncode == 0:
        try:
            vj = json.loads(v.stdout)
            ok_v = bool(vj.get("valid")) and vj.get("n_strict") == n and len(vj.get("errors", [])) == 0
        except Exception:
            ok_v = False

    return {
        "name": inp.name, "n": n, "ub": ub, "tilt": tilt,
        "ok_chk": c.returncode == 0, "ok_ver": ok_v,
        "err": (c.stdout + c.stderr).strip()[:120] if c.returncode != 0 else "",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Tái lập build + unit tests + 14 stress tests trong 1 lệnh.")
    ap.add_argument("--time", type=float, default=4.0, help="Thời gian chạy mỗi ca stress test (giây)")
    ap.add_argument("--threads", type=int, default=4, help="Số luồng mỗi ca stress test")
    ap.add_argument("--jobs", type=int, default=4, help="Số ca stress chạy song song")
    ap.add_argument("--max-tilt", type=float, default=8.0, help="Giới hạn góc nghiêng tối đa (độ)")
    ap.add_argument("--rebuild", action="store_true", help="Ép biên dịch lại từ đầu")
    ap.add_argument("--sample", type=str, default=None, help="Chạy kiểm chứng thêm 1 file JSON bất kỳ")
    ap.add_argument("--sample-time", type=float, default=20.0, help="Thời gian cho file --sample (giây)")
    args = ap.parse_args()

    print("=== [1/3] Biên dịch solver C++17 (nest + harness) ===")
    nest_bin = solve.ensure_built(build_ml=True, rebuild=args.rebuild)
    print(f"OK: {nest_bin}")

    print("\n=== [2/3] Chạy unit tests bộ kiểm định src/verifier.py ===")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    ut = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-q"], cwd=str(ROOT), env=env)
    if ut.returncode != 0:
        print("FAIL: unit tests thất bại!")
        return 1
    print("OK: toàn bộ unit tests verifier PASS.")

    print(f"\n=== [3/3] Chạy & kiểm định chéo 14 ca stress test ({args.time:g}s, --max-tilt {args.max_tilt:g}) ===")
    stress_files = sorted((ROOT / "tests" / "stress").glob("s*.json"))
    out_dir = ROOT / "solver_cpp" / "out" / "reproduce_stress"
    out_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
        rows = list(ex.map(lambda p: run_stress_one(p, out_dir, nest_bin, args.time, args.threads, args.max_tilt), stress_files))

    passed = 0
    for r in rows:
        ok = r["ok_chk"] and r["ok_ver"]
        passed += int(ok)
        print(f"  {r['name']:28s} n={r['n']:5d}/{r['ub']:<5d} tilt={r['tilt']:5.2f}deg "
              f"checker={'OK' if r['ok_chk'] else 'FAIL'} verifier={'OK' if r['ok_ver'] else 'FAIL'}")
    print(f"TỔNG KẾT STRESS: {passed}/{len(rows)} PASS")
    if passed != len(rows):
        return 1

    if args.sample:
        sample_p = Path(args.sample)
        out_p = out_dir / f"sample_{sample_p.name}"
        print(f"\n=== [Bonus] Chạy mẫu {sample_p.name} ({args.sample_time:g}s) qua solve.py --verify ===")
        rc = solve.main([
            str(sample_p), str(out_p),
            "--time", str(args.sample_time), "--threads", str(args.threads),
            "--max-tilt", str(args.max_tilt), "--verify",
        ])
        if rc != 0:
            return rc

    print("\nALL CHECKS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
