"""Gom dữ liệu cho EDA: đặc trưng đề + đặc trưng từng loại mảnh + kết quả các phiên bản.

Ra: master.csv (1 dòng/đề), pieces.csv (1 dòng/loại mảnh).
Chạy: python3 build_data.py   (chỉ cần numpy)
"""
import csv
import glob
import json
import math
import os

import numpy as np

S = "/private/tmp/claude-501/s/309769838334/scratchpad"
DATA = "/Users/macc/hackathon/ITHackathon/train"
KQ = "/Users/macc/hackathon/kaggle_kq"
RES = f"{S}/wt-ang/results"
OUT = f"{S}/eda"
L, W = 6000.0, 1500.0


def hull(p):
    p = sorted(set(map(tuple, p)))
    if len(p) < 3:
        return np.array(p)

    def half(pts):
        h = []
        for q in pts:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (q[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(q)
        return h

    lo, up = half(p), half(p[::-1])
    return np.array(lo[:-1] + up[:-1])


def area(p):
    x, y = p[:, 0], p[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))


def piece_stats(v):
    p = np.asarray(v, float)
    a = area(p)
    h = hull(p)
    ha = area(h)
    e = np.roll(h, -1, 0) - h
    ln = np.hypot(e[:, 0], e[:, 1])
    k = ln > 1e-9
    u = e[k] / ln[k, None]
    pa = h @ u.T
    pb = h @ np.stack([-u[:, 1], u[:, 0]], 1).T
    wa, wb = pa.max(0) - pa.min(0), pb.max(0) - pb.min(0)
    i = int(np.argmin(wa * wb))
    mbr_long, mbr_short = max(wa[i], wb[i]), min(wa[i], wb[i])
    ang = math.degrees(math.atan2(u[i, 1], u[i, 0])) % 90.0
    tilt = min(ang, 90.0 - ang)  # 0 = cạnh hình chữ nhật bao nhỏ nhất song song trục
    bw, bh = np.ptp(p[:, 0]), np.ptp(p[:, 1])
    # số đỉnh lõm (đa giác theo chiều kim đồng hồ hay ngược đều được: so dấu với tổng)
    d1 = np.roll(p, -1, 0) - p
    d0 = p - np.roll(p, 1, 0)
    cr = d0[:, 0] * d1[:, 1] - d0[:, 1] * d1[:, 0]
    s = np.sign(np.dot(p[:, 0], np.roll(p[:, 1], -1)) - np.dot(p[:, 1], np.roll(p[:, 0], -1)))
    reflex = int((cr * s < -1e-9).sum())
    return dict(area=a, verts=len(p), reflex=reflex, convexity=a / ha, mbr_long=mbr_long, mbr_short=mbr_short,
                fill_mbr=a / (mbr_long * mbr_short), fill_axis=a / (bw * bh), tilt=tilt,
                bbox_long=max(bw, bh), bbox_short=min(bw, bh), elong=mbr_long / max(mbr_short, 1e-9))


def read_res(path):
    out = {}
    if path.endswith(".tsv"):
        for line in open(path):
            x = line.rstrip("\n").split("\t")
            if len(x) >= 6:
                out[x[0]] = (int(x[1]), float(x[4]), x[5] == "OK")
        return out
    for r in csv.DictReader(open(path)):
        k = r["file"].split("/")[-1].replace(".json", "")
        out[k] = (int(r["n"]), float(r["time_s"]), r["valid"] == "True" and not r["error"])
    return out


# phiên bản Kaggle 1000 đề: mã, đường dẫn
KAGGLE = [
    ("v1", f"{RES}/kaggle_v1_1000x105s.tsv"),
    ("tile_v1", f"{RES}/kaggle_tile_1000x105s.tsv"),
    ("cloudwip", f"{KQ}/iu-nesting-bench-cloudwip-run/result.csv"),
    ("lgbm", f"{KQ}/iu-nesting-bench-lgbm-run/result.csv"),
    ("nopairs", f"{KQ}/iu-port-nopairs/result.csv"),
    ("step4", f"{KQ}/iu-port-step4/result.csv"),
    ("tile03", f"{KQ}/iu-port-tile03/result.csv"),
    ("nogls", f"{KQ}/iu-port-nogls/result.csv"),
    ("portfolio", f"{KQ}/iu-nesting-bench-portfolio-run/result.csv"),
    ("pf_g0", f"{KQ}/iu-pf-g0/result.csv"),
    ("angles_run", f"{KQ}/iu-angles-run/result.csv"),
    ("angles_g0", f"{KQ}/iu-angles-g0/result.csv"),
    ("mbr_g0", f"{KQ}/iu-mbr-g0/result.csv"),
    ("mbr_nogls", f"{KQ}/iu-mbr-nogls/result.csv"),
]
VAL = [("R1_nogls", "val100_nogls.csv"), ("B0_nogls", "val100_nogls_A1.csv"), ("R2_mbr", "val100_mbr_nogls.csv"),
       ("R3_cw", "val100_cw.csv"), ("R4_mbr_gls", "val100_mbr_gls.csv"), ("B1_retry", "val100_retry_moi.csv")]
CEIL = [("c105", "ceiling_105.csv"), ("c300", "ceiling_300.csv"), ("c600", "ceiling_600.csv")]


def main():
    os.makedirs(OUT, exist_ok=True)
    feats = {r["file"]: r for r in csv.DictReader(open(f"{S}/features_1000.csv"))}
    folds = json.load(open(f"{S}/wt-ang/models/folds.json"))
    folds = folds.get("folds", folds)
    val_files = {l.strip() for l in open(f"{RES}/val100_files.txt") if l.strip() and not l.startswith("#")}
    eval_files = {l.strip().replace(".json", "") for l in open(f"{RES}/eval_files.txt") if l.strip() and not l.startswith("#")}
    res = {}
    for name, p in KAGGLE:
        if os.path.exists(p):
            r = read_res(p)
            if len(r) >= 990:
                res["k_" + name] = r
    for name, p in VAL:
        res["v_" + name] = read_res(f"{S}/v100/{p}")
    for name, p in CEIL:
        res["c_" + name] = read_res(f"{S}/ceil/{p}")
    print({k: len(v) for k, v in res.items()})

    prow = []
    rows = []
    for f in sorted(glob.glob(f"{DATA}/*.json")):
        name = os.path.basename(f)[:-5]
        d = json.load(open(f))
        ps = []
        for pc in d["pieces"]:
            st = piece_stats(pc["vertices"])
            st.update(file=name, pid=pc["id"], q=pc["quantity"])
            ps.append(st)
            prow.append(st)
        wq = np.array([s["q"] * s["area"] for s in ps])
        A = wq.sum()
        wm = lambda key: float(np.dot(wq, [s[key] for s in ps]) / A)
        row = dict(file=name)
        row.update({k: float(v) for k, v in feats[name].items() if k != "file"})
        row.update(
            set_area=A, set_area_m2=A / 1e6, n_area_raw=L * W / A,
            tilt_wmean=wm("tilt"), tilt_frac5=float(wq[[s["tilt"] > 5 for s in ps]].sum() / A),
            fill_mbr_wmean=wm("fill_mbr"), fill_axis_wmean=wm("fill_axis"),
            mbr_gain_wmean=wm("fill_mbr") - wm("fill_axis"), reflex_total=sum(s["reflex"] * s["q"] for s in ps),
            elong_wmean=wm("elong"), long_max=max(s["mbr_long"] for s in ps),
            short_max=max(s["mbr_short"] for s in ps), n_long_gtW=sum(s["q"] for s in ps if s["mbr_long"] > W),
            piece_area_med=float(np.median([s["area"] for s in ps])),
            fold=int(folds.get(name, -1)), in_val100=name in val_files, in_eval40=name in eval_files,
        )
        for k, r in res.items():
            if name in r:
                n, t, ok = r[name]
                row[f"n_{k}"], row[f"t_{k}"], row[f"ok_{k}"] = n, t, ok
        rows.append(row)
    keys = sorted({k for r in rows for k in r}, key=lambda k: (k.startswith(("n_k", "t_k", "ok_k", "n_v", "t_v", "ok_v", "n_c", "t_c", "ok_c")), k))
    keys.remove("file")
    keys = ["file"] + keys
    with open(f"{OUT}/master.csv", "w", newline="") as fo:
        w = csv.DictWriter(fo, keys)
        w.writeheader()
        w.writerows(rows)
    pk = ["file", "pid", "q", "area", "verts", "reflex", "convexity", "mbr_long", "mbr_short", "fill_mbr", "fill_axis",
          "tilt", "bbox_long", "bbox_short", "elong"]
    with open(f"{OUT}/pieces.csv", "w", newline="") as fo:
        w = csv.DictWriter(fo, pk)
        w.writeheader()
        w.writerows([{k: s[k] for k in pk} for s in prow])
    print(len(rows), "đề;", len(prow), "loại mảnh")


if __name__ == "__main__":
    main()
