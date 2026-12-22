"""Đo bản vẽ nhiều cỡ trên nhiều đơn: so các cấu hình của `nest so-do` theo từng cặp cùng đơn.

Đơn được dựng từ tập train (các cỡ là bản phóng). Mỗi dòng kết quả ghi ngay ra CSV nên dừng giữa chừng vẫn dùng được;
chạy lại với cùng --out thì bỏ qua các dòng đã có.

Ví dụ:
    uv run python scripts/do_so_do.py --time 290 --out results/so_do_12600k.csv
    uv run python scripts/do_so_do.py --time 60 --don 4 --cau-hinh "goc=" "swap=--swap 0.4" --out results/thu.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
import time
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(GOC))

from scripts.tao_don import tao_don  # noqa: E402
from src.so_do import HUONG, giai  # noqa: E402

COT = ["don", "huong", "cau_hinh", "seed", "giay", "luong", "dai_mm", "do_phu", "khe_mm", "loi"]
# (đề train, số bộ mỗi cỡ): DO dùng để chọn cấu hình, KIEM chỉ để báo cáo.
DO = [(50, "S=5,M=10,L=5"), (100, "S=4,M=7,L=3"), (200, "S=6,M=6"), (250, "M=8,L=4,XL=4"),
      (300, "S=3,M=5,L=5,XL=2"), (400, "S=4,M=7,L=3"), (450, "S=2,M=4,L=2"), (550, "S=5,M=10,L=5")]
KIEM = [(611, "S=5,M=10,L=5"), (677, "S=4,M=7,L=3"), (723, "S=2,M=4,L=2"), (789, "M=8,L=4,XL=4"),
        (834, "S=3,M=5,L=5,XL=2"), (911, "S=6,M=6"), (937, "S=4,M=8,L=4"), (971, "S=3,M=6,L=5")]


def tom_tat(dong: list[dict[str, str]]) -> str:
    """Bảng trung bình theo chế độ và chênh lệch từng cặp so với cấu hình đầu tiên."""
    ra = []
    cau_hinh = list(dict.fromkeys(r["cau_hinh"] for r in dong))
    for h in dict.fromkeys(r["huong"] for r in dong):
        o = {(r["don"], r["seed"], r["cau_hinh"]): float(r["do_phu"]) for r in dong if r["huong"] == h and not r["loi"]}
        for c in cau_hinh:
            v = [x for (_, _, k), x in o.items() if k == c]
            if not v:
                continue
            chu = f"{h:10s} {c:14s} {len(v):3d} đơn  TB {statistics.mean(v):6.2f}%  thấp {min(v):6.2f}  cao {max(v):6.2f}"
            d = [x - o[(a, b, cau_hinh[0])] for (a, b, k), x in o.items() if k == c and (a, b, cau_hinh[0]) in o]
            if c != cau_hinh[0] and len(d) > 1:
                chu += f"  so với {cau_hinh[0]}: {statistics.mean(d):+.2f} ± {statistics.stdev(d) / math.sqrt(len(d)):.2f}"
            ra.append(chu)
    loi = sum(1 for r in dong if r["loi"])
    return "\n".join(ra + [f"Lỗi: {loi}/{len(dong)} lượt"])


def main() -> None:
    """Chạy tuần tự từng lượt (mỗi lượt dùng mọi luồng), ghi CSV rồi in bảng."""
    ap = argparse.ArgumentParser(description="Đo bản vẽ nhiều cỡ")
    ap.add_argument("--data", default=str(GOC.parent / "ITHackathon" / "train"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--time", type=float, default=290)
    ap.add_argument("--threads", type=int, default=0, help="0 = mọi luồng")
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--tap", choices=("do", "kiem"), default="do", help="do: chọn cấu hình; kiem: báo cáo")
    ap.add_argument("--don", type=int, default=8, help="số đơn đầu của tập")
    ap.add_argument("--huong", nargs="+", choices=HUONG, default=["moi_bo", "mot_chieu"])
    ap.add_argument("--cau-hinh", nargs="+", default=["mac_dinh="], help='tên=cờ của nest so-do')
    a = ap.parse_args()
    ra = Path(a.out)
    ra.parent.mkdir(parents=True, exist_ok=True)
    cu = list(csv.DictReader(ra.open(encoding="utf-8"))) if ra.exists() else []
    xong = {(r["don"], r["huong"], r["cau_hinh"], r["seed"]) for r in cu}
    ch = [c.split("=", 1) for c in a.cau_hinh]
    viec = [(f, s, h, sd, ten, co) for sd in range(1, a.seeds + 1) for f, s in (DO if a.tap == "do" else KIEM)[:a.don]
            for h in a.huong for ten, co in ch if (f"{f}:{s}", h, ten, str(sd)) not in xong]
    print(f"{len(viec)} lượt, khoảng {len(viec) * a.time / 60:.0f} phút")
    with ra.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, COT)
        if not cu:
            w.writeheader()
        for i, (f, s, h, sd, ten, co) in enumerate(viec, 1):
            de = json.loads((Path(a.data) / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))
            don = tao_don(de, {k: int(v) for k, v in (x.split("=") for x in s.split(","))}, h)
            r = dict.fromkeys(COT, "")
            r |= {"don": f"{f}:{s}", "huong": h, "cau_hinh": ten, "seed": str(sd), "luong": str(a.threads)}
            t0 = time.monotonic()
            try:
                kq = giai(don, a.time, a.threads, sd, co.split())
                r |= {"dai_mm": f"{kq['length']:.4f}", "do_phu": f"{100 * kq['density']:.4f}", "khe_mm": f"{kq['min_gap']:.6f}"}
            except Exception as e:  # ghi lại rồi chạy tiếp đơn khác
                r["loi"] = str(e)[:200]
            r["giay"] = f"{time.monotonic() - t0:.1f}"
            w.writerow(r)
            fh.flush()
            cu.append(r)
            print(f"[{i}/{len(viec)}] {r['don']} {h} {ten}: {r['do_phu'] or r['loi']}", flush=True)
    print(tom_tat(cu))


if __name__ == "__main__":
    main()
