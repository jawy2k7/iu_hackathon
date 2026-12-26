"""Đo ghép cặp trên một máy: một đề, một chế độ, một seed, mọi bản trong ban.json chạy lần lượt với 4 luồng (thứ tự xoay vòng).
python do.py <đề> <chế độ> <seed> <giây> <thư mục chứa các bản>"""
import json, os, subprocess, sys, time
from pathlib import Path

from kiem_ck import kiem

ten, che, seed, giay, goc = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), Path(sys.argv[5]).resolve()
lb = che == "free_lb"  # chế độ tự do, bật thêm --loose-build
che = che.removesuffix("_lb")
TEN_CHE = {"free": "tu_do", "set_way": "moi_bo", "one_way": "mot_chieu"}
ban = json.loads((Path(__file__).parent / "ban.json").read_text())
de = goc / "goc/chung_ket/data" / f"{ten}.json"
k = sum(map(ord, ten + che)) + seed
thu_tu = list(ban)[k % len(ban):] + list(ban)[: k % len(ban)]
for b in thu_tu:
    x, ra, t0 = ban[b], goc / "ra" / b, time.time()
    loi = goc / f"nest_{b}.sh"  # thêm cờ của bản thử vào mọi lần gọi lõi
    loi.write_text(f'#!/bin/sh\nexec {goc}/{x["ma"]}/solver_cpp/bin/nest_pgo "$@" {" ".join(x.get("loi", []))}\n')
    loi.chmod(0o755)
    lenh = [sys.executable, "tools/solve.py", str(de), "--time", str(giay), "--mode", che, "--seed", str(seed), "--out", str(ra)]
    lenh += (["--loose-build"] if lb else []) + x.get("ke", [])
    r = subprocess.run(lenh, cwd=goc / x["ma"] / "chung_ket", env={**os.environ, "SO_DO": str(loi)}, capture_output=True, text=True)
    try:
        z = kiem(json.loads(de.read_text()), json.loads((ra / f"{ten}.json").read_text()), TEN_CHE[che])
        kq = [z["dat"], round(z["hieu_suat"], 4), round(z["vai_m"], 3), str(z["loi"][:1])[:120]]
    except Exception as e:
        kq = [False, None, None, repr(e)[:150] + r.stderr[-200:]]
    print("GHEP", json.dumps([b, sys.argv[2], ten, seed, giay, *kq, round(time.time() - t0, 1)], ensure_ascii=False), flush=True)
