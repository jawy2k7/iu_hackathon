"""So sánh một CSV benchmark với gốc theo từng file, và đếm cấu hình portfolio thắng từ log --verbose.

Chạy: uv run python scripts/portfolio_compare.py results/eval40_pf_off.csv results/eval40_pf_X.csv [thư_mục_log]
Thêm `--bo <danh_sách.txt>` (lặp được) để in thêm dòng "sạch": bỏ các file đã dùng để tinh chỉnh/lọc
(vd. --bo results/eval_files.txt --bo results/val100_files.txt). Quy trình đo: scripts/QUY_TRINH_DO.md.
Log: dòng "portfolio: thắng <tên> (n bộ, dải ...); goc=.., xao1=.." do solve.py --verbose ghi.
"""
from __future__ import annotations

import collections
import csv
import glob
import os
import re
import sys


def load(p: str) -> dict[str, dict]:
    with open(p, encoding="utf-8") as f:
        return {r["file"]: r for r in csv.DictReader(f)}


def read_list(p: str) -> set[str]:
    """Đọc danh sách tên file (mỗi dòng một tên, # là chú thích)."""
    with open(p, encoding="utf-8") as f:
        return {s for s in (ln.split("#")[0].strip() for ln in f) if s}


def summary(tag: str, base: dict[str, dict], new: dict[str, dict], keys: list[str]) -> list[int]:
    """In một dòng tóm tắt Δ số bộ trên các file `keys`; trả về danh sách Δ."""
    d = [int(new[k]["n"]) - int(base[k]["n"]) for k in keys]
    print(f"{tag}: {len(keys)} file, Δn tổng {sum(d):+d} ({sum(d) / max(1, len(keys)):+.3f}/file), "
          f"hơn {sum(x > 0 for x in d)}, kém {sum(x < 0 for x in d)}, "
          f"t max {max(float(new[k]['time_s']) for k in keys):.1f}s, lỗi {sum(new[k]['valid'] != 'True' for k in keys)}")
    return d


def main(a: list[str]) -> int:
    bo: set[str] = set()
    while "--bo" in a:
        i = a.index("--bo")
        bo |= read_list(a[i + 1])
        del a[i:i + 2]
    base, new = load(a[0]), load(a[1])
    common = [k for k in base if k in new]
    d = summary(f"{os.path.basename(a[1])} so với {os.path.basename(a[0])}", base, new, common)
    if bo:
        summary("  sạch (bỏ file trong --bo)", base, new, [k for k in common if k not in bo])
    for k, x in zip(common, d):
        if x:
            print(f"  {k}: {base[k]['n']} -> {new[k]['n']}")
    if len(a) > 2:
        win, raised, ran = collections.Counter(), collections.Counter(), collections.Counter()
        for p in sorted(glob.glob(os.path.join(a[2], "*.log"))):
            txt = open(p, encoding="utf-8").read()
            m = re.search(r"portfolio: thắng (\S+) \((\d+) bộ.*?; (.*)", txt)
            if not m:
                continue
            win[m.group(1)] += 1
            runs = dict(x.split("=") for x in m.group(3).split(", "))
            g = int(runs.get("goc", 0))
            for name, v in runs.items():
                ran[name] += 1
                if name != "goc" and int(v) > g:
                    raised[name] += 1
        print("cấu hình thắng (kể cả hòa n nhưng dải ngắn hơn):", dict(win))
        print("số file cấu hình được chạy:", dict(ran))
        print("số file cấu hình đạt NHIỀU bộ hơn goc:", dict(raised))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
