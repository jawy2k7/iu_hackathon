#!/usr/bin/env python3
"""Markdown table for docs/AI_REPORT.md: --ai off vs --ai on on the same files (task 5.4).

python ai/report.py --pair val bench/results/v8_aioff_val.csv bench/results/v8_aion_val.csv \
                    --pair ood bench/results/v8_aioff_synth.csv bench/results/v8_aion_synth.csv
Δn = Σn(on) − Σn(off). Time-to-best = t_best (s) at which the final n was first reached; compared on all
files and on files where both runs end with the same n (pure speed effect).
"""
import argparse, csv, statistics as st


def load(p):
    return {r["file"]: r for r in csv.DictReader(open(p))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pair", nargs=3, action="append", metavar=("NAME", "OFF", "ON"), required=True)
    a = ap.parse_args()
    print("| Tập | File | valid off/on | Σn off | Σn on | Δn | Δn % | file on>off | file on<off | t_best TB off → on (s) | t_best TB cùng n off → on (s) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for name, off_p, on_p in a.pair:
        off, on = load(off_p), load(on_p)
        ks = sorted(set(off) & set(on))
        v_off = sum(off[k]["valid"] == "True" for k in ks); v_on = sum(on[k]["valid"] == "True" for k in ks)
        n_off = sum(int(off[k]["n"]) for k in ks); n_on = sum(int(on[k]["n"]) for k in ks)
        better = sum(int(on[k]["n"]) > int(off[k]["n"]) for k in ks); worse = sum(int(on[k]["n"]) < int(off[k]["n"]) for k in ks)
        tb = lambda d, kk: [float(d[k]["t_best"]) for k in kk if d[k].get("t_best") not in ("", None)]
        same = [k for k in ks if on[k]["n"] == off[k]["n"]]
        f = lambda xs: f"{st.mean(xs):.2f}" if xs else "–"
        print(f"| {name} | {len(ks)} | {v_off}/{v_on} | {n_off} | {n_on} | {n_on - n_off:+d} | {100 * (n_on - n_off) / max(n_off, 1):+.2f}% | {better} | {worse} "
              f"| {f(tb(off, ks))} → {f(tb(on, ks))} | {f(tb(off, same))} → {f(tb(on, same))} ({len(same)} file) |")


if __name__ == "__main__":
    main()
