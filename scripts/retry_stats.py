"""Gộp log lượt thử và thống kê.

  python scripts/retry_stats.py collect            # results/retry_data/*.jsonl -> trials.csv.gz (có cột file, fold)
  python scripts/retry_stats.py compare            # bảng + hình lượt thử B0 vs B1 (results/trial_stats/B0, B1)
  python scripts/retry_stats.py collect_mbr        # results/retry_data/mbr/*.jsonl -> trials_mbr.csv.gz (+ cột ang, nen)
  python scripts/retry_stats.py signal_mbr         # thống kê + hình dữ liệu nền MBR (results/retry_ai/data_stats.md)
  python scripts/retry_stats.py signal             # thống kê tín hiệu của dữ liệu khám phá (cần matplotlib)
Hình cần: uv run --with matplotlib python scripts/retry_stats.py compare
"""
from __future__ import annotations

import csv
import glob
import gzip
import json
import os
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "results", "retry_data")
COLS = ["file", "fold", "cfg", "attempt", "target", "lvl", "n_ub", "n_types", "order", "pairs", "first", "prev_n_sets",
        "prev_placed_frac", "prev_fail_type", "prev_fail_pos", "prev_fail_placed", "prev_fail_need", "n_tried",
        "time_left_frac", "move", "move_param", "success", "n_sets", "placed_frac", "secs"]


def read_jsonl(path: str) -> list[dict]:
    out = []
    with open(path, encoding="utf-8") as f:
        for ln in f:
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:  # dòng cuối bị cắt khi tiến trình bị dừng
                    pass
    return out


def flat(d: dict, fold: int) -> dict:
    pv = d.get("prev") or {}
    mp = d.get("move_param")
    return dict(file=d["file"], fold=fold, cfg=d.get("cfg", ""), attempt=d["attempt"], target=d["target"], lvl=d["lvl"],
                n_ub=d["n_ub"], n_types=len(d["order"]), order=" ".join(map(str, d["order"])),
                pairs="".join(map(str, d["pairs"])), first=int(not pv), prev_n_sets=pv.get("n_sets", ""),
                prev_placed_frac=pv.get("placed_frac", ""), prev_fail_type=pv.get("fail_type", ""),
                prev_fail_pos=pv.get("fail_pos", ""), prev_fail_placed=pv.get("fail_placed", ""),
                prev_fail_need=pv.get("fail_need", ""), n_tried=d["n_tried"], time_left_frac=d["time_left_frac"],
                move=d["move"], move_param="" if mp is None else (" ".join(map(str, mp)) if isinstance(mp, list) else mp),
                success=int(d["success"]), n_sets=d["n_sets"], placed_frac=d["placed_frac"], secs=d["secs"])


def collect() -> None:
    folds = json.load(open(os.path.join(ROOT, "models", "folds.json")))["folds"]
    rows = []
    for p in sorted(glob.glob(os.path.join(DATA, "*.jsonl"))):
        for d in read_jsonl(p):
            rows.append(flat(d, folds.get(d["file"], -1)))
    path = os.path.join(DATA, "trials.csv.gz")
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} mẫu, {len({r['file'] for r in rows})} đề, {os.path.getsize(path) / 1e6:.2f} MB -> {path}")


COLS_MBR = COLS[:10] + ["ang"] + COLS[10:] + ["cands", "nen"]


def collect_mbr() -> None:
    """Gộp log nền góc MBR tắt GLS (A2, có M6) + nối dữ liệu A1 (nen = nogls, ang rỗng) vào trials_mbr.csv.gz."""
    folds = json.load(open(os.path.join(ROOT, "models", "folds.json")))["folds"]
    rows = []
    for p in sorted(glob.glob(os.path.join(DATA, "mbr", "*.jsonl"))):
        for d in read_jsonl(p):
            r = flat(d, folds.get(d["file"], -1))
            r["ang"] = "".join(map(str, d.get("ang") or []))
            r["cands"] = json.dumps(d.get("cands"), separators=(",", ":")) if d.get("cands") else ""
            r["nen"] = "mbr"
            rows.append(r)
    n_mbr = len(rows)
    old = os.path.join(DATA, "trials.csv.gz")
    if os.path.exists(old):
        for r in load_trials(old):
            r["ang"], r["cands"], r["nen"] = "", "", "nogls"
            rows.append(r)
    path = os.path.join(DATA, "trials_mbr.csv.gz")
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS_MBR)
        w.writeheader()
        w.writerows(rows)
    print(f"{n_mbr} mẫu nền mbr ({len({r['file'] for r in rows[:n_mbr]})} đề) + {len(rows) - n_mbr} mẫu nogls, "
          f"{os.path.getsize(path) / 1e6:.2f} MB -> {path}")


def signal_mbr() -> None:
    """Thống kê dữ liệu nền góc MBR + M6: theo nước đi, theo vị trí loại hỏng, theo tỉ lệ mảnh đã đặt (bảng + hình)."""
    rows = [r for r in load_trials(os.path.join(DATA, "trials_mbr.csv.gz")) if r["nen"] == "mbr"]
    mv = [r for r in rows if r["move"] not in ("none", "") and r["prev_placed_frac"] != ""]
    out = [f"Nền góc MBR tắt GLS + M6 (--retry khampha): {len(rows)} lượt, {len({r['file'] for r in rows})} đề, "
           f"thành công {sum(int(r['success']) for r in rows)} ({100 * sum(int(r['success']) for r in rows) / max(1, len(rows)):.2f} %); "
           f"{len(mv)} lượt thử lại có nước đi, thành công {sum(int(r['success']) for r in mv)}.", ""]

    def table(title: str, key, keys: list) -> list:
        g = defaultdict(list)
        for r in mv:
            k = key(r)
            if k is not None:
                g[k].append(r)
        res = []
        lines = [f"| {title} | số mẫu | thành công | tỉ lệ | placed_frac tb | Δ so lượt trước tb |", "|---|---|---|---|---|---|"]
        for k in keys:
            rs = g.get(k, [])
            if not rs:
                continue
            ns = sum(int(r["success"]) for r in rs)
            pf = sum(float(r["placed_frac"]) for r in rs) / len(rs)
            d = sum(float(r["placed_frac"]) - float(r["prev_placed_frac"]) for r in rs) / len(rs)
            res.append((k, len(rs), ns, ns / len(rs), pf, d))
            lines.append(f"| {k} | {len(rs)} | {ns} | {100 * ns / len(rs):.2f} % | {pf:.3f} | {d:+.4f} |")
        out.extend(lines + [""])
        return res

    by_move = table("nước đi", lambda r: r["move"], ["M1", "M2", "M3", "M4", "M5", "M6"])

    def pos_bin(r):
        n = int(r["n_types"])
        if n < 2 or r["prev_fail_pos"] == "":
            return None
        q = int(r["prev_fail_pos"]) / (n - 1)
        return "đầu (0)" if q == 0 else "≤ 1/3" if q <= 1 / 3 else "≤ 2/3" if q <= 2 / 3 else "cuối (> 2/3)"
    pos_keys = ["đầu (0)", "≤ 1/3", "≤ 2/3", "cuối (> 2/3)"]
    by_pos = table("vị trí loại hỏng (tương đối)", pos_bin, pos_keys)

    def pf_bin(r):
        v = float(r["prev_placed_frac"])
        return "< 0,5" if v < 0.5 else "0,5–0,7" if v < 0.7 else "0,7–0,8" if v < 0.8 else "0,8–0,9" if v < 0.9 else "≥ 0,9"
    pf_keys = ["< 0,5", "0,5–0,7", "0,7–0,8", "0,8–0,9", "≥ 0,9"]
    by_pf = table("placed_frac lượt trước", pf_bin, pf_keys)
    # M6 theo hướng đổi (MBR -> gốc hay gốc -> MBR)
    m6 = [r for r in mv if r["move"] == "M6"]
    to_goc = [r for r in m6 if r["ang"] and int(r["ang"][int(r["prev_fail_type"])]) == 1]
    out.append(f"M6: {len(m6)} lượt; đổi MBR→gốc {len(to_goc)} (thành công {sum(int(r['success']) for r in to_goc)}), "
               f"gốc→MBR {len(m6) - len(to_goc)} (thành công {sum(int(r['success']) for r in m6) - sum(int(r['success']) for r in to_goc)}).")
    n_ang1 = [r for r in rows if "1" in (r["ang"] or "")]
    out.append(f"Lượt chạy có ít nhất 1 loại dùng tập góc gốc: {len(n_ang1)} (thành công {sum(int(r['success']) for r in n_ang1)}).")
    os.makedirs(os.path.join(ROOT, "results", "retry_ai"), exist_ok=True)
    path = os.path.join(ROOT, "results", "retry_ai", "data_stats.md")
    open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print("\n".join(out))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(16, 4.6))
    for a, res, title in ((ax[0], by_move, "theo nước đi"), (ax[1], by_pos, "theo vị trí loại hỏng"),
                          (ax[2], by_pf, "theo placed_frac lượt trước")):
        ks = [x[0] for x in res]
        a.bar(ks, [100 * x[3] for x in res], color="#4a7bb7")
        for i, x in enumerate(res):
            a.text(i, 100 * x[3], f"{100 * x[3]:.2f}%\nn={x[1]}", ha="center", va="bottom", fontsize=8)
        a.set(title=f"Tỉ lệ thành công {title}", ylabel="% lượt thành công")
        a.set_ylim(0, max([100 * x[3] for x in res] + [0.1]) * 1.35)
        a2 = a.twinx()
        a2.plot(ks, [x[5] for x in res], "o-", color="#e08e45")
        a2.axhline(0, color="#e08e45", lw=0.5, ls=":")
        a2.set_ylabel("Δ placed_frac so lượt trước", color="#e08e45")
        a.tick_params(axis="x", rotation=15)
    fig.tight_layout()
    os.makedirs(os.path.join(ROOT, "results", "fig"), exist_ok=True)
    fig.savefig(os.path.join(ROOT, "results", "fig", "retry_ai_data.png"), dpi=110)
    print("hình: results/fig/retry_ai_data.png")


def load_trials(path: str) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def compare_stats(label_dir: dict[str, str], csv_files: dict[str, str]) -> dict[str, dict]:
    """Mỗi cấu hình: tổng lượt, lượt hỏng, trạng thái khác nhau, % thời gian lượt hỏng / lặp (so với thời gian chạy)."""
    res = {}
    for lab, d in label_dir.items():
        tot_time = {r["file"]: float(r["time_s"]) for r in csv.DictReader(open(csv_files[lab], encoding="utf-8"))}
        agg = defaultdict(float)
        per_file = []
        for p in sorted(glob.glob(os.path.join(d, "*.jsonl"))):
            seen, trials, fails, rep_n = set(), 0, 0, 0
            t_fail = t_rep = t_all = 0.0
            for r in read_jsonl(p):
                key = (r["target"], tuple(r["order"]), tuple(r["pairs"]))
                trials += 1
                t_all += r["secs"]
                if not r["success"]:
                    fails += 1
                    t_fail += r["secs"]
                if key in seen:
                    rep_n += 1
                    t_rep += r["secs"]
                seen.add(key)
            f = os.path.splitext(os.path.basename(p))[0]
            per_file.append(dict(file=f, trials=trials, fails=fails, distinct=len(seen), repeats=rep_n,
                                 t_fail=t_fail, t_rep=t_rep, t_all=t_all, total=tot_time.get(f, 0.0)))
        n = max(1, len(per_file))
        tt = sum(x["total"] for x in per_file) or 1.0
        res[lab] = dict(per_file=per_file, files=len(per_file),
                        trials=sum(x["trials"] for x in per_file) / n, fails=sum(x["fails"] for x in per_file) / n,
                        distinct=sum(x["distinct"] for x in per_file) / n,
                        repeats=sum(x["repeats"] for x in per_file) / n,
                        pct_fail=100 * sum(x["t_fail"] for x in per_file) / tt,
                        pct_rep=100 * sum(x["t_rep"] for x in per_file) / tt,
                        pct_trials=100 * sum(x["t_all"] for x in per_file) / tt)
    return res


def compare() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    labs = {"B0 (cũ)": os.path.join(ROOT, "results", "trial_stats", "B0"),
            "B1 (moi)": os.path.join(ROOT, "results", "trial_stats", "B1")}
    csvs = {"B0 (cũ)": os.path.join(ROOT, "results", "val100_nogls_A1.csv"),
            "B1 (moi)": os.path.join(ROOT, "results", "val100_retry_moi.csv")}
    res = compare_stats(labs, csvs)
    lines = ["| | " + " | ".join(res) + " |", "|---|" + "---|" * len(res)]
    for k, name in (("files", "số đề"), ("trials", "lượt thử / đề"), ("fails", "lượt hỏng / đề"),
                    ("distinct", "trạng thái khác nhau / đề"), ("repeats", "lượt lặp / đề"),
                    ("pct_trials", "% thời gian chạy tiêu cho các lượt tìm mục tiêu"),
                    ("pct_fail", "% thời gian chạy của lượt hỏng"), ("pct_rep", "% thời gian chạy của lượt lặp")):
        lines.append(f"| {name} | " + " | ".join(f"{res[l][k]:.1f}" if k != "files" else str(res[l][k]) for l in res) + " |")
    out = "\n".join(lines)
    print(out)
    open(os.path.join(ROOT, "results", "trial_stats", "compare_table.md"), "w", encoding="utf-8").write(out + "\n")
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.8))
    cols = ["#888888", "#1f77b4"]
    for i, (k, t) in enumerate((("trials", "lượt thử / đề"), ("distinct", "trạng thái khác nhau / đề"))):
        ax[i].bar(list(res), [res[l][k] for l in res], color=cols)
        ax[i].set_title(t)
        for j, l in enumerate(res):
            ax[i].text(j, res[l][k], f"{res[l][k]:.1f}", ha="center", va="bottom")
    w = 0.35
    xs = range(len(res))
    ax[2].bar([x - w / 2 for x in xs], [res[l]["pct_fail"] for l in res], w, label="lượt hỏng", color="#d62728")
    ax[2].bar([x + w / 2 for x in xs], [res[l]["pct_rep"] for l in res], w, label="lượt lặp", color="#ff9896")
    ax[2].set_xticks(list(xs), list(res))
    ax[2].set_title("% thời gian chạy")
    ax[2].legend()
    plt.tight_layout()
    os.makedirs(os.path.join(ROOT, "results", "fig"), exist_ok=True)
    plt.savefig(os.path.join(ROOT, "results", "fig", "retry_trials_B0_B1.png"), dpi=130)


def signal() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = [r for r in load_trials(os.path.join(DATA, "trials.csv.gz"))]
    print(f"số mẫu {len(rows)}, số đề {len({r['file'] for r in rows})}, thành công {sum(int(r['success']) for r in rows) / len(rows):.3f}")
    stuck = [r for r in rows if r["first"] == "0"]  # lượt thử lại (có kết quả lượt trước ở cùng mục tiêu)
    by_move = defaultdict(lambda: [0, 0])
    for r in stuck:
        by_move[r["move"]][0] += 1
        by_move[r["move"]][1] += int(r["success"])
    lines = ["| nước đi | số mẫu | thành công | tỉ lệ |", "|---|---|---|---|"]
    for m in sorted(by_move):
        n, s = by_move[m]
        lines.append(f"| {m} | {n} | {s} | {100 * s / n:.2f} % |")
    n_all, s_all = len(stuck), sum(int(r["success"]) for r in stuck)
    lines.append(f"| (mọi nước) | {n_all} | {s_all} | {100 * s_all / max(1, n_all):.2f} % |")
    print("\n".join(lines))
    open(os.path.join(DATA, "signal_table.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    fig, ax = plt.subplots(1, 3, figsize=(14, 3.8))
    ms = sorted(by_move)
    ax[0].bar(ms, [100 * by_move[m][1] / by_move[m][0] for m in ms], color="#1f77b4")
    ax[0].set_title("tỉ lệ thành công theo nước đi (%)")
    for i, m in enumerate(ms):
        ax[0].text(i, 100 * by_move[m][1] / by_move[m][0], str(by_move[m][0]), ha="center", va="bottom", fontsize=8)

    def rate(key, bins):
        d = defaultdict(lambda: [0, 0])
        for r in stuck:
            v = bins(r)
            if v is not None:
                d[v][0] += 1
                d[v][1] += int(r["success"])
        ks = sorted(d)
        return ks, [100 * d[k][1] / d[k][0] for k in ks]
    ks, vs = rate("pos", lambda r: None if r["prev_fail_pos"] == "" else min(int(r["prev_fail_pos"]), 8))
    ax[1].bar([str(k) if k < 8 else "8+" for k in ks], vs, color="#2ca02c")
    ax[1].set_title("thành công theo vị trí loại hỏng trong thứ tự (%)")
    ks, vs = rate("frac", lambda r: None if r["prev_placed_frac"] == "" else min(int(float(r["prev_placed_frac"]) * 10), 9) / 10)
    ax[2].bar([f"{k:.1f}" for k in ks], vs, color="#ff7f0e")
    ax[2].set_title("thành công theo tỉ lệ mảnh đã đặt (lượt trước) (%)")
    plt.tight_layout()
    plt.savefig(os.path.join(ROOT, "results", "fig", "retry_signal.png"), dpi=130)


if __name__ == "__main__":
    {"collect": collect, "collect_mbr": collect_mbr, "signal_mbr": signal_mbr, "compare": compare, "signal": signal}[sys.argv[1]]()
