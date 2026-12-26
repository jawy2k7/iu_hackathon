"""Chạy trọn một bộ dữ liệu từ dòng lệnh: python tools/solve.py data/228.json --time 60 --mode set_way."""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.check import check
from app.model import parse
from app.nest import Settings
from app.plan import Limits, Planner
from app.report import export, metrics, proposed

a = argparse.ArgumentParser()
a.add_argument("files", nargs="+")
a.add_argument("--time", type=float, default=60)
a.add_argument("--mode", default="set_way", choices=["one_way", "set_way", "free"])
a.add_argument("--gap", type=float, default=0)
a.add_argument("--margin", type=float, default=0)
a.add_argument("--plies", type=int)
a.add_argument("--sets", type=int)
a.add_argument("--table", type=float)
a.add_argument("--cores", default="both", choices=["both", "so_do", "nester"], help="đo riêng từng lõi giác")
a.add_argument("--seed", type=int, default=0)
a.add_argument("--out", help="thư mục ghi file kết quả")
a.add_argument("-v", action="store_true")
o = a.parse_args()
for f in o.files:
    p = parse(json.loads(Path(f).read_text(encoding="utf-8")), Path(f).stem)
    t0 = time.monotonic()
    lim = Limits(o.plies, o.sets, o.table)
    pl = Planner(p, Settings(o.mode, o.margin, o.gap), lim, o.time, cores=o.cores, seed=o.seed)
    plans = pl.run()
    sec = time.monotonic() - t0
    for plan in plans:
        res = json.loads(json.dumps(export(p, plan)))
        c = check(p, res, o.mode, o.plies, o.sets, o.table)
        m = metrics(p, plan, sec)
        print(f"{p.name:18s} {plan.title:24s} {'ĐẠT' if c['ok'] else 'LỖI'} {m['efficiency']:.3f}% {m['fabric_m']:.2f} m "
              f"sơ đồ {m['marker_count']} bàn {m['spread_count']} | {sec:.1f} s | {[(tuple(r['ratio'].items()), r['plies'], round(r['efficiency'], 2)) for r in m['markers']] if o.v else ''}", flush=True)
        for e in c["errors"][:3]:
            print("   ", e["text"])
        if o.out and plan is plans[0]:
            Path(o.out).mkdir(parents=True, exist_ok=True)
            (Path(o.out) / f"{p.name}.json").write_text(json.dumps(res), encoding="utf-8")
    if o.v:
        print("   ", proposed(plans[0], lim), [(round(t), round(100 * p.order_area / p.W / x, 2)) for t, x in pl.history])
        print("   ", sum(c.marker is not None for c in pl.cols.values()), "cột,", sum(c.runs for c in pl.cols.values()), "lượt")
