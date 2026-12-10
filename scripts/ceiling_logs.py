"""Phân tích log --verbose của benchmark: bao nhiêu bộ đến từ BLF, bao nhiêu từ GLS, pha nào dừng vì sao.

Chạy: uv run python scripts/ceiling_logs.py results/ceiling_logs/105 105 [--list results/eval_files.txt]
In bảng tóm tắt theo nhóm (a)/(b) và ghi CSV từng file (cùng thư mục log, tên phases.csv).
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys

RE_LEFT = re.compile(r"còn (-?[\d.]+)s")
RE_UB = re.compile(r"cận trên (\d+)")


def parse(path: str, budget: float) -> dict:
    """Đọc một log, trả về số bộ theo pha và lý do dừng."""
    lines = open(path, encoding="utf-8").read().splitlines()
    total = budget - 10.0  # hạn nội bộ của solve.py
    warm = 0.0
    n_inter = n_blf = 0
    n_ub = None
    blf_runs = gls_ok = gls_try = 0
    blf_end_left = gls_end_left = None
    last_gls_ok = None
    strip = None
    blf_lines = []
    for ln in lines:
        m = RE_LEFT.search(ln)
        left = float(m.group(1)) if m else None
        if ln.startswith("khởi động"):
            warm = float(re.search(r"nạp \+ biên dịch ([\d.]+)s", ln).group(1))
        elif ln.startswith("BLF"):
            n = int(re.search(r"(\d+) bộ", ln.split("->")[-1]).group(1))
            if ln.startswith("BLF xen kẽ"):
                n_inter = max(n_inter, n)
            else:
                blf_runs += 1
            u = RE_UB.search(ln)
            if u:
                n_ub = int(u.group(1))
            n_blf = max(n_blf, n)
            blf_end_left = left
            blf_lines.append(ln)
        elif ln.startswith("GLS lượt"):
            gls_try += 1
            last_gls_ok = "-> được" in ln
            gls_ok += last_gls_ok
            gls_end_left = left
            m2 = re.search(r"dải còn ([\d.]+) mm", ln)
            strip = float(m2.group(1)) if m2 else None
    # pha BLF có hạn = 60% thời gian còn lại lúc bắt đầu (trừ khi GLS không chạy được)
    blf_budget_end = 0.4 * (total - warm)
    if blf_end_left is None:
        blf_stop = "-"
    elif n_ub is not None and n_blf >= n_ub:
        blf_stop = "đạt cận trên"
    elif blf_end_left <= blf_budget_end + 1.0 or blf_end_left <= 1.0:
        blf_stop = "hết giờ"
    else:
        blf_stop = "hội tụ (2 lần hỏng / tìm nhị phân)"
    if gls_try == 0:
        gls_stop = "không chạy"
    elif last_gls_ok:
        gls_stop = "đạt cận trên" if n_ub is not None and n_blf + gls_ok >= n_ub else "dừng khác (max_pieces / BLF dải 2L hỏng)"
    else:
        gls_stop = "hết giờ (co dải chưa xong)" if (gls_end_left or 0) <= 2.0 else "khác"
    return dict(warm=warm, n_inter=n_inter, n_blf=n_blf, blf_add=n_blf - n_inter, blf_runs=blf_runs,
                blf_end_left=blf_end_left, blf_used=None if blf_end_left is None else round(total - blf_end_left, 1),
                blf_stop=blf_stop, gls_try=gls_try, gls_add=gls_ok, gls_end_left=gls_end_left, gls_stop=gls_stop,
                n_log=n_blf + gls_ok, n_ub=n_ub, strip=strip)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("logdir")
    ap.add_argument("budget", type=float)
    ap.add_argument("--list", default="results/eval_files.txt")
    a = ap.parse_args()
    names, group, g = [], {}, "?"
    for ln in open(a.list, encoding="utf-8"):
        ln = ln.strip()
        if ln.startswith("# (a)"):
            g = "a"
        elif ln.startswith("# (b)"):
            g = "b"
        elif ln and not ln.startswith("#"):
            names.append(ln)
            group[ln] = g
    rows = []
    for nm in names:
        p = os.path.join(a.logdir, nm + ".log")
        if os.path.exists(p):
            r = parse(p, a.budget)
            r["file"], r["group"] = nm, group[nm]
            rows.append(r)
    if not rows:
        print("không có log", file=sys.stderr)
        return 1
    keys = ["file", "group", "n_ub", "n_inter", "n_blf", "blf_add", "blf_runs", "blf_used", "blf_end_left", "blf_stop",
            "gls_try", "gls_add", "gls_end_left", "gls_stop", "strip", "n_log", "warm"]
    with open(os.path.join(a.logdir, "phases.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in keys})
    for gname in ("a", "b", None):
        rs = [r for r in rows if gname is None or r["group"] == gname]
        k = len(rs)
        stops_b, stops_g = {}, {}
        for r in rs:
            stops_b[r["blf_stop"]] = stops_b.get(r["blf_stop"], 0) + 1
            stops_g[r["gls_stop"]] = stops_g.get(r["gls_stop"], 0) + 1
        print(f"nhóm {gname or 'tất cả'} ({k} file): xen kẽ {sum(r['n_inter'] for r in rs) / k:.2f} | "
              f"BLF thêm {sum(r['blf_add'] for r in rs)} bộ (tổng), tb {sum(r['blf_runs'] for r in rs) / k:.1f} lượt, "
              f"pha BLF dùng tb {sum(r['blf_used'] or 0 for r in rs) / k:.1f}s | "
              f"GLS thêm {sum(r['gls_add'] for r in rs)} bộ ({sum(r['gls_add'] > 0 for r in rs)} file), "
              f"tb {sum(r['gls_try'] for r in rs) / k:.1f} lượt")
        st = [r["strip"] for r in rs if r["strip"]]
        if st:
            st.sort()
            print(f"   dải khi GLS hỏng (mm): trung vị {st[len(st) // 2]:.0f}, min {st[0]:.0f}, max {st[-1]:.0f}, "
                  f"<= 6060 mm: {sum(x <= 6060 for x in st)}/{len(st)}")
        print(f"   BLF dừng: {stops_b}")
        print(f"   GLS dừng: {stops_g}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
