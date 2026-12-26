"""Chạy nguyên bộ lập kế hoạch của đội (ke_hoach/chay.py) trên một file đề, để làm mốc so sánh.

Chỉ đổi những chỗ luật chung kết khác luật xưởng: khe, khe nối khối, thừa đầu bàn và giá một lần cắt đều về 0, đánh số bộ lại.
Dùng: python tools/old_plan.py data/228.json --time 60 [--table 10000] [--nest đường_dẫn_lõi] [--flags "--hang 0"]
"""
import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT.parent)]
from app.check import check
from app.model import parse

import ke_hoach.chay as chay
from ke_hoach import chon

MODE = {"one_way": "mot_chieu", "set_way": "moi_bo", "free": "manh_180"}


def solve(problem, mode="set_way", seconds=60.0, table=10_000.0, nest=None, seed=0, gap=0.0):
    """Trả về (file kết quả theo mục 3.2, tổng mm vải) của phương án ít vải nhất."""
    chon.KHE = gap + 0.001
    giai, kiem = GIAI, KIEM
    chay.giai = lambda d, t, luong, s, them, nest=None: giai({**d, "khe": gap}, t, luong, s + 1000 * seed, them, nest=nest)
    chay.kiem_tra = lambda d, k: kiem({**d, "khe": gap}, k)
    if nest:
        chay.tim_hoac_build_cpp = lambda: nest
        chay.ban_nhanh = lambda n: n
    order = {"ten": problem.name, "co": [{"ten": s, "so_luong": n} for s, n in problem.order.items()],
             "rap": {"sizes": [{"size": s, "pieces": [{"id": str(k), "quantity": p.quantity, "vertices": [list(v) for v in p.vertices]}
                                                      for k, p in enumerate(problem.pieces) if p.size == s]} for s in problem.order]},
             "cai_dat": {"kho_mm": problem.W, "dai_ban_mm": table, "max_lop": 500, "max_lan_cat": 12, "dau_ban_mm": 0, "gia_cat_m": 0,
                         "huong": MODE[mode], "giay": seconds}}
    with tempfile.TemporaryDirectory() as tmp:
        res = chay.lap_ke_hoach(order, Path(tmp), 4)
        best = min((p for p in res["phuong_an"]), key=lambda p: p["tong_vai_m"])
        markers, placements, fabric = [], [], 0.0
        for i, s in enumerate(best["so_do"], 1):
            markers.append({"marker_id": i, "spreads": s["lop_tung_lan"]})
            ids, longest = {}, 0.0
            for m in json.loads((Path(tmp) / "so-do" / f"{s['id']}.json").read_text())["manh"]:
                src = problem.pieces[int(m["id"])]
                v = [[round(x, 6), round(y, 6)] for x, y in m["dinh"]]
                longest = max(longest, max(x for x, _ in v))
                placements.append({"marker_id": i, "set_id": ids.setdefault((m["co"], m["bo"]), len(ids) + 1),
                                   "size": m["co"], "piece_id": src.id, "vertices": v})
            fabric += longest * s["tong_lop"]
    return {"markers": markers, "placements": placements}, fabric, best


GIAI, KIEM = chay.giai, chay.kiem_tra

if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("files", nargs="+")
    a.add_argument("--time", type=float, default=60)
    a.add_argument("--mode", default="set_way", choices=list(MODE))
    a.add_argument("--table", type=float, default=10_000)
    a.add_argument("--nest", help="đường dẫn lõi khác, mặc định solver_cpp/bin/nest")
    a.add_argument("--flags", help="cờ của lõi, thay cho cờ mặc định của ke_hoach")
    a.add_argument("--seed", type=int, default=0)
    o = a.parse_args()
    if o.flags is not None:
        os.environ["KH_CO"] = o.flags
    for f in o.files:
        p = parse(json.loads(Path(f).read_text(encoding="utf-8")), Path(f).stem)
        t0 = time.monotonic()
        res, fabric, best = solve(p, o.mode, o.time, o.table, o.nest, o.seed)
        sec = time.monotonic() - t0
        c = check(p, res, o.mode)
        print(f"{p.name:12s} bản cũ {'ĐẠT' if c['ok'] else 'LỖI'} {100 * p.order_area / p.W / fabric:.3f}% {fabric / 1000:.2f} m | {sec:.1f} s | "
              + " + ".join("/".join(f"{n}{t}" for t, n in s["bo"].items()) + f"x{s['tong_lop']}" for s in best["so_do"]), flush=True)
        for e in c["errors"][:3]:
            print("   ", e["text"])
