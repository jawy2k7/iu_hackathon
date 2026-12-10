"""Phân tích dừng sớm theo kinh nghiệm từ log `--verbose` của solve.py.

Chạy: uv run python scripts/early_stop_stats.py <thư_mục_log> <ngân_sách_giây> [--ml]
Mỗi log: các dòng "... BLF xen kẽ: n bộ ..., còn Xs", "BLF lượt k: mục tiêu T -> n bộ ..., còn Xs",
"GLS lượt k: N bộ -> được, còn Xs". Thời điểm t = (ngân sách − 10) − X (hạn nội bộ của solve.py).

In ra: phân phối thời điểm đạt n cuối; với các chính sách dừng (cố định T, không tiến bộ sau T giây,
đạt dự đoán LightGBM): số bộ mất và số giây tiết kiệm.
"""
from __future__ import annotations

import argparse
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

RE_LEFT = re.compile(r"còn (-?[0-9.]+)s")
RE_IL = re.compile(r"BLF xen kẽ(?: không ghép cặp)?: (\d+) bộ")
RE_BLF = re.compile(r"BLF lượt \d+: mục tiêu \d+ -> (\d+) bộ")
RE_GLS = re.compile(r"GLS lượt \d+: (\d+) bộ -> được")
RE_WARM = re.compile(r"khởi động: nạp \+ biên dịch ([0-9.]+)s")


def parse(path: str, budget: float) -> dict:
    """Trả về {"events": [(t, n tốt nhất)], "n_il": int, "t_il": float, "end": t kết thúc}."""
    end = budget - 10.0
    best, events, n_il, t_il, t_warm = 0, [], 0, 0.0, 0.0
    with open(path, encoding="utf-8") as f:
        for ln in f:
            m = RE_WARM.search(ln)
            if m:
                t_warm = float(m.group(1))
            ml = RE_LEFT.search(ln)
            if not ml:
                continue
            t = end - float(ml.group(1))
            n = None
            m = RE_IL.search(ln)
            if m:
                n = int(m.group(1))
                if n > n_il:
                    n_il = n
                t_il = t - t_warm  # gần đúng: tính từ sau khi khởi động
            m = RE_BLF.search(ln) or RE_GLS.search(ln)
            if m:
                n = int(m.group(1))
            if n is not None and n > best:
                best = n
                events.append((t, best))
    return {"events": events, "n_il": n_il, "t_il": t_il, "end": end, "n": best}


def n_at(events: list[tuple[float, int]], t: float) -> int:
    """n tốt nhất đã có tại thời điểm t."""
    n = 0
    for te, ne in events:
        if te <= t:
            n = ne
    return n


def stop_no_progress(events: list[tuple[float, int]], T: float, end: float) -> tuple[int, float]:
    """Dừng khi T giây không có tiến bộ (tính từ lần cải thiện gần nhất). Trả về (n, thời điểm dừng)."""
    for k, (te, ne) in enumerate(events):
        nxt = events[k + 1][0] if k + 1 < len(events) else end
        if nxt - te >= T and te + T < end:
            return ne, te + T
    return (events[-1][1] if events else 0), end


def predicted(name: str, n_il: int, t_il: float, data: str) -> float | None:
    """n̂ của mô hình fold KHÔNG chứa file (giống --ml-oof)."""
    try:
        from src.features import runtime_features, static_features
        from src.io_json import read_problem
        from src.ml import TargetModel, model_path
        path = os.path.join(data, name + ".json")
        _, L, W, types = read_problem(path)
        model = TargetModel.load(model_path(path, oof=True))
        return model.predict_n(runtime_features(static_features(L, W, types), n_il, t_il))
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("logdir")
    ap.add_argument("budget", type=float)
    ap.add_argument("--ml", action="store_true", help="đánh giá thêm chính sách 'đạt dự đoán LightGBM'")
    ap.add_argument("--data", default=os.path.join(ROOT, "..", "ITHackathon", "train"))
    a = ap.parse_args()
    logs = sorted(glob.glob(os.path.join(a.logdir, "*.log")))
    runs = {os.path.splitext(os.path.basename(p))[0]: parse(p, a.budget) for p in logs}
    runs = {k: v for k, v in runs.items() if v["events"]}
    k = len(runs)
    end = a.budget - 10.0
    n_tot = sum(r["n"] for r in runs.values())
    print(f"## {a.logdir} (ngân sách {a.budget:.0f} s, {k} file, Σn = {n_tot})\n")
    t_last = sorted(r["events"][-1][0] for r in runs.values())
    print("Thời điểm đạt n cuối (giây từ lúc khởi động):", ", ".join(f"{t:.0f}" for t in t_last))
    print("\n| Mốc T (s) | % file đã đạt n cuối trước T |")
    print("|---|---|")
    for T in (20, 30, 45, 60, 90, 120, 200, 300):
        if T <= end + 1e-9:
            print(f"| {T} | {100 * sum(t <= T for t in t_last) / k:.0f} % |")
    print("\n| Chính sách | Σ bộ mất | Số file mất bộ | Thời gian tb (s) | Tiết kiệm tb (s) |")
    print("|---|---|---|---|---|")
    for T in (20, 30, 45, 60):
        if T < end:
            lost = [r["n"] - n_at(r["events"], T) for r in runs.values()]
            print(f"| dừng cứng ở {T} s | {sum(lost)} | {sum(x > 0 for x in lost)} | {T:.1f} | {end - T:.1f} |")
    for T in (5, 10, 15, 20, 30):
        res = [stop_no_progress(r["events"], T, end) for r in runs.values()]
        lost = [r["n"] - n for r, (n, _) in zip(runs.values(), res)]
        tt = [t for _, t in res]
        print(f"| không tiến bộ sau {T} s | {sum(lost)} | {sum(x > 0 for x in lost)} | {sum(tt) / k:.1f} | "
              f"{end - sum(tt) / k:.1f} |")
    if a.ml:
        for margin in (0.0, 0.5, 1.0):
            lost, tt, cnt = [], [], 0
            for name, r in runs.items():
                nh = predicted(name, r["n_il"], r["t_il"], a.data)
                t_stop = end
                if nh is not None:
                    for te, ne in r["events"]:
                        if ne >= round(nh + margin):
                            t_stop = te
                            cnt += 1
                            break
                lost.append(r["n"] - n_at(r["events"], t_stop))
                tt.append(t_stop)
            print(f"| đạt round(n̂ + {margin}) (dừng ở {cnt} file) | {sum(lost)} | {sum(x > 0 for x in lost)} | "
                  f"{sum(tt) / k:.1f} | {end - sum(tt) / k:.1f} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
