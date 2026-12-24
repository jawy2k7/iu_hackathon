"""Đo moi_bo: chạy tuần tự từng lượt 8 luồng, xen kẽ cấu hình trong cùng đơn, kiểm tra độc lập, giữ log của nest.

python do.py <repo> <ra.csv> --tap do|kiem|moi --time 75 --seeds 1 2 --cau-hinh "ten=[exe=...] cờ" ...
Cấu hình đầu là mốc. Chạy lại cùng file thì bỏ qua lượt đã có. exe=đường dẫn: dùng bản nest khác.
"""
import argparse
import csv
import json
import math
import os
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("repo")
ap.add_argument("out")
ap.add_argument("--data", default="F:/CODING/first hackathon/ITHackathon/train")
ap.add_argument("--tap", default="do")
ap.add_argument("--don", type=int, default=8)
ap.add_argument("--time", type=float, default=75)
ap.add_argument("--seeds", type=int, nargs="+", default=[1])
ap.add_argument("--cau-hinh", nargs="+", required=True)
a = ap.parse_args()
sys.path.insert(0, a.repo)
from scripts.do_so_do import DO, KIEM  # noqa: E402
from scripts.tao_don import tao_don  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402

# 16 đơn xác nhận thêm: đề rút ngẫu nhiên (hạt cố định, chọn trước khi đo) từ các đề chưa dùng, cỡ xoay vòng như KIEM.
_dung = {f for f, _ in DO + KIEM}
MOI = [(f, KIEM[i % 8][1]) for i, f in enumerate(sorted(random.Random(2312).sample([f for f in range(1000) if f not in _dung], 16)))]
# 24 đơn chỉnh thêm, không trùng ba tập trên; không dùng để báo cáo mức lợi.
_dung |= {f for f, _ in MOI}
DO2 = [(f, (DO + KIEM)[i % 16][1]) for i, f in enumerate(sorted(random.Random(2412).sample([f for f in range(1000) if f not in _dung], 24)))]
# 24 đơn xác nhận mới (24/12), chưa từng chạy trước khi chọn bản: hạt cố định, loại mọi đề ở các tập trên.
_dung |= {f for f, _ in DO2}
MOI2 = [(f, (DO + KIEM)[i % 16][1]) for i, f in enumerate(sorted(random.Random(3112).sample([f for f in range(1000) if f not in _dung], 24)))]
# 24 đơn xác nhận thứ ba, chọn trước khi đo --hang-nhin (24/12).
_dung |= {f for f, _ in MOI2}
MOI3 = [(f, (DO + KIEM)[i % 16][1]) for i, f in enumerate(sorted(random.Random(2512).sample([f for f in range(1000) if f not in _dung], 24)))]
TAP = {"moi2": MOI2, "moi3": MOI3, "do": DO, "kiem": KIEM, "moi": MOI, "do2": DO2, "xac_nhan": KIEM + MOI, "do3": DO2[16:] + DO}

out = Path(a.out)
logd = out.with_suffix("")
logd.mkdir(parents=True, exist_ok=True)
COT = ["don", "cau_hinh", "seed", "time", "do_phu", "dai_mm", "loi"]
rows = list(csv.DictReader(out.open(encoding="utf-8"))) if out.exists() else []
done = {(r["don"], r["cau_hinh"], r["seed"], r["time"]) for r in rows}
cfg = [c.split("=", 1) for c in a.cau_hinh]
new = not rows
with out.open("a", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, COT)
    if new:
        w.writeheader()
    for sd in a.seeds:
        for i, (f, s) in enumerate(TAP[a.tap][: a.don]):
            de = json.loads((Path(a.data) / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))
            don = tao_don(de, {k: int(v) for k, v in (x.split("=") for x in s.split(","))}, "moi_bo")
            vao = logd / f"don_{f}.json"
            vao.write_text(json.dumps(don), encoding="utf-8")
            for j in range(len(cfg)):  # xoay thứ tự để tải nền không thiên vị cấu hình nào
                ten, co = cfg[(i + sd + j) % len(cfg)]
                key = (str(f), ten, str(sd), str(a.time))
                if key in done:
                    continue
                exe, flags, env = str(Path(a.repo) / "solver_cpp/bin/nest.exe"), [], dict(os.environ)
                for t in co.replace("{don}", str(f)).replace("{seed}", str(sd)).split():
                    if t.startswith("exe="):
                        exe = t[4:]
                    elif t.startswith("X_"):  # biến môi trường của bản thử
                        env[t.split("=")[0]] = t.split("=")[1]
                    else:
                        flags.append(t)
                ra = logd / f"ra_{f}_{ten}_{sd}.json"
                ra.unlink(missing_ok=True)
                r = dict(zip(COT, [*key, "", "", ""]))
                try:
                    p = subprocess.run([exe, "so-do", str(vao), str(ra), "--time", str(a.time), "--threads", "8",
                                        "--seed", str(sd), *flags], capture_output=True, text=True, encoding="utf-8",
                                       timeout=a.time + 60, env=env)
                    (logd / f"log_{f}_{ten}_{sd}.txt").write_text(p.stderr, encoding="utf-8")
                    if p.returncode:
                        raise RuntimeError(f"ma {p.returncode}: {p.stderr[-150:]}")
                    k = kiem_tra(don, json.loads(ra.read_text(encoding="utf-8")))
                    if not k["valid"]:
                        raise RuntimeError("; ".join(k["errors"][:2]))
                    r["do_phu"], r["dai_mm"] = f"{100 * k['density']:.4f}", f"{k['length']:.4f}"
                except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as e:
                    r["loi"] = str(e)[:200].replace("\n", " ")
                w.writerow(r)
                fh.flush()
                rows.append(r)

v = {(r["don"], r["seed"], r["time"], r["cau_hinh"]): float(r["do_phu"]) for r in rows if not r["loi"]}
goc = cfg[0][0]
for ten in dict.fromkeys(r["cau_hinh"] for r in rows):
    x = [y for k, y in v.items() if k[3] == ten]
    d = [y - v[(*k[:3], goc)] for k, y in v.items() if k[3] == ten and (*k[:3], goc) in v]
    s = f"{ten:22s} n={len(x):3d} TB {statistics.mean(x):.3f}" if x else f"{ten} không có số"
    if ten != goc and len(d) > 1:
        s += f"  so voi {goc}: {statistics.mean(d):+.3f} ± {statistics.stdev(d) / math.sqrt(len(d)):.3f}  thang {sum(z > 0 for z in d)}/{len(d)}"
    print(s)
print("loi:", sum(bool(r["loi"]) for r in rows), "/", len(rows))
