"""So sánh các kernel Kaggle 1000 file (dựng trên cloud-wip) và tính mức lợi tối đa của vai trò 2.

Chạy: python3 so_sanh.py   (trong thư mục kaggle_kq)
"""
import csv
import itertools
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V1 = os.path.join(HERE, "..", "IU hackathon", "results", "kaggle_v1_1000x105s.tsv")
KERNELS = [("cloudwip", "iu-nesting-bench-cloudwip-run"), ("nogls", "iu-port-nogls"),
           ("nopairs", "iu-port-nopairs"), ("step4", "iu-port-step4"), ("tile03", "iu-port-tile03"),
           ("lgbm", "iu-nesting-bench-lgbm-run"), ("portfolio", "iu-nesting-bench-portfolio-run"),
           ("pf_g0", "iu-pf-g0"), ("angles", "iu-angles-run"), ("ang_g0", "iu-angles-g0"), ("mbr_g0", "iu-mbr-g0")]


def key(r):
    return r["file"].split("/")[-1].replace(".json", "")


R, T, UB, ERR = {}, {}, {}, {}
for name, k in KERNELS:
    p = os.path.join(HERE, k, "result.csv")
    if not os.path.exists(p):
        continue
    rows = list(csv.DictReader(open(p)))
    if len(rows) < 1000:
        print(f"({name}: chỉ có {len(rows)} dòng, bỏ qua)")
        continue
    R[name] = {key(r): int(r["n"]) for r in rows}
    T[name] = sorted(float(r["time_s"]) for r in rows)
    ERR[name] = sum(r["valid"] != "True" or bool(r["error"]) for r in rows)
    UB.update({key(r): int(r["n_ub"]) for r in rows})
if os.path.exists(V1):
    R["v1"] = {x[0]: int(x[1]) for x in (l.split("\t") for l in open(V1)) if len(x) >= 3}

C = sorted(set.intersection(*[set(d) for d in R.values()]))
N, ub = len(C), sum(UB[k] for k in C)
base = R["cloudwip"]
print(f"{N} file chung | mốc cloud-wip {sum(base[k] for k in C) / N:.3f}\n")
print(f"{'cấu hình':10s} {'bộ/file':>7s} {'n/ub':>6s} {'Δ cw':>6s} {'hơn':>4s} {'kém':>4s} {'tb s':>5s} {'max s':>6s} {'>100s':>5s} {'lỗi':>4s}")
for name, d in sorted(R.items(), key=lambda x: -sum(x[1][k] for k in C)):
    s = sum(d[k] for k in C)
    dd = [d[k] - base[k] for k in C]
    t = T.get(name)
    ts = f"{sum(t) / len(t):5.1f} {t[-1]:6.1f} {sum(x > 100 for x in t):5d}" if t else f"{'-':>5s} {'-':>6s} {'-':>5s}"
    print(f"{name:10s} {s / N:7.3f} {s / ub:6.4f} {sum(dd) / N:+6.3f} {sum(x > 0 for x in dd):4d} "
          f"{sum(x < 0 for x in dd):4d} {ts} {ERR.get(name, '-'):>4}")

# Vai trò 2: chỉ các cấu hình chạy được bằng một cờ trên cùng code (không tính v1, lgbm)
pool = [c for c in ["cloudwip", "nogls", "nopairs", "step4", "tile03", "portfolio", "pf_g0", "angles", "ang_g0", "mbr_g0"] if c in R]
print(f"\nVai trò 2: mức lợi tối đa khi chọn đúng cấu hình cho từng file (trong {', '.join(pool)})")
best_single = max(pool, key=lambda c: sum(R[c][k] for k in C))
bs = sum(R[best_single][k] for k in C) / N
print(f"  cấu hình đơn tốt nhất: {best_single} {bs:.3f}")
for r in range(2, len(pool) + 1):
    v, combo = max((sum(max(R[c][k] for c in cb) for k in C) / N, cb) for cb in itertools.combinations(pool, r))
    print(f"  tốt nhất với {r} cấu hình: {v:.3f} ({v - bs:+.3f} so với {best_single})  {' + '.join(combo)}")
print("\nSố file mỗi cấu hình là DUY NHẤT tốt nhất:")
for c in pool:
    u = sum(R[c][k] > max(R[x][k] for x in pool if x != c) for k in C)
    print(f"  {c:10s} {u}")
if "tile03" in R:
    dd = [R["tile03"][k] - R["cloudwip"][k] for k in C]
    print(f"\ntile03 so với cloud-wip: {sum(dd) / N:+.3f} bộ/file, hơn {sum(x > 0 for x in dd)} / kém {sum(x < 0 for x in dd)}")
