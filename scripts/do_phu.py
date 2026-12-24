"""Đo độ phủ của `nest so-do` trên đơn Train-v1.1: nhiều cấu hình, cùng đơn, cùng thời gian, xen kẽ thứ tự.

    python scripts/do_phu.py --don <thư mục orders> --repo-do <giac_so_do của nhánh so-hai-ban> \\
        --viec scripts/do_phu_viec.json --ra kq.csv --manh 0/20

--co-cau <thư mục orders>: thêm 1.000 đơn theo cơ cấu sản phẩm của benchmarks/don_xuong (nhánh ghep-hai-ban), gọi bằng "ho": "co_cau".
Chương trình ở thư mục giac/ là lõi của nhánh giac-so-do, gọi theo cách của nó (giac/giac.py) rồi kiểm như các lõi khác.

Mỗi bản vẽ được kiểm lại bằng Shapely, độc lập với bộ xếp: đủ mảnh, trong khổ, khe >= 1 mm, không biến dạng, đúng luật xoay.
"""
import argparse
import csv
import glob
import json
import math
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from shapely import STRtree
from shapely.geometry import Point, Polygon


def dien_tich(p):
    return math.pi * p["radius"] ** 2 if "radius" in p else Polygon(p["vertices"]).area


def so_do(don, rap_cat, dai, tran=400):
    """Số bộ mỗi cỡ theo tỷ trọng đơn hàng (Sainte-Laguë) tới khi sơ đồ dài khoảng `dai` mm ở độ phủ 80%."""
    W = don["fabric"]["width_W_mm"]
    rap = {s["name"]: rap_cat(don, s) for s in don["sizes"]}
    can = {s["name"]: s["demand"] for s in don["sizes"]}
    dt = {k: sum(p["quantity"] * dien_tich(p) for p in v) for k, v in rap.items()}
    sl = {k: sum(p["quantity"] for p in v) for k, v in rap.items()}
    n, tong, dem = dict.fromkeys(rap, 0), 0.0, 0
    while True:
        t = max(rap, key=lambda k: can[k] / (2 * n[k] + 1))
        if tong and (tong + dt[t] > 0.8 * W * dai or dem + sl[t] > tran):
            break
        n[t] += 1
        tong += dt[t]
        dem += sl[t]
    return W, [(k, n[k], rap[k]) for k in rap if n[k]]


def kiem(W, dat, goc, can, che_do):
    """Trả về (chiều dài, hợp lệ, khe nhỏ nhất)."""
    dem, hinh, lech, xoay = Counter(), [], 0.0, 0.0
    for ma, p in dat:
        dem[ma] += 1
        g = goc[ma]
        if "radius" in g:
            hinh.append((Point(p["center"]), g["radius"]))
            continue
        a, b = np.array(g["vertices"], float), np.array(p["vertices"], float)
        za, zb = (a - a.mean(0)) @ [1, 1j], (b - b.mean(0)) @ [1, 1j]
        w = (zb * za.conj()).sum()
        w /= abs(w)
        lech = max(lech, np.abs(zb - w * za).max())
        goc_deg = math.degrees(np.angle(w))
        xoay = max(xoay, abs(goc_deg) if che_do == "mot_chieu" else min(abs(goc_deg), 180 - abs(goc_deg)))
        hinh.append((Polygon(b), 0.0))
    g, R = [x for x, _ in hinh], np.array([r for _, r in hinh])
    hop = np.array([x.bounds for x in g])
    dai = (hop[:, 2] + R).max()
    ok = (hop[:, 0] - R).min() >= -1e-6 and (hop[:, 1] - R).min() >= -1e-6 and (hop[:, 3] + R).max() <= W + 1e-6
    ok = ok and lech < 1e-6 and dem == can and (che_do == "tu_do" or xoay < 1e-5)
    cay, khe = STRtree(g), math.inf
    for i, x in enumerate(g):
        for k in cay.query(x.buffer(R.max() * 2 + 3)):
            if k > i:
                khe = min(khe, x.distance(g[k]) - R[i] - R[k])
    return dai, bool(ok and khe >= 1 - 1e-6), khe


def chay_giac(nest, co, W, sd, che_do, giay, luong, hat):
    """Lõi `nest` của nhánh giac-so-do: đề và cờ giống hàm goi_nest trong giac/giac.py của nhánh đó."""
    A = sum(k * p["quantity"] * dien_tich(p) for _, k, ps in sd for p in ps)
    de = {"L": 2 * A / (0.8 * W), "W": W, "objective": "min_length", "demands": {"sets": 1},
          "pieces": [{"id": f"{n}|{p['id']}", "quantity": k * p["quantity"], "vertices": p["vertices"]} for n, k, ps in sd for p in ps]}
    with tempfile.TemporaryDirectory() as tm:
        vao, ra, bc = (os.path.join(tm, x) for x in ("de.json", "ra.json", "bc.json"))
        with open(vao, "w", encoding="utf-8") as f:
            json.dump(de, f)
        t0 = time.time()
        r = subprocess.run([nest, vao, ra, "--sets", "1", {"mot_chieu": "--one-way", "tu_do": "--free"}[che_do], "--gap", "1.0005", "--time", str(giay),
                            "--threads", str(luong), "--seed", str(hat), "--quiet", "--report", bc, *co], capture_output=True, text=True)
        dt = time.time() - t0
        try:
            with open(ra, encoding="utf-8") as f:
                dat = json.load(f)["placements"]
        except (OSError, ValueError, KeyError):
            return {"dens": math.nan, "ok": False, "wall": dt, "loi": r.stderr[-200:]}
    goc = {f"{n}|{p['id']}": p for n, _, ps in sd for p in ps}
    dai, ok, khe = kiem(W, [(p["piece_id"], p) for p in dat], goc, Counter({f"{n}|{p['id']}": k * p["quantity"] for n, k, ps in sd for p in ps}), che_do)
    return {"dens": 100 * A / (dai * W), "ok": ok, "wall": dt, "len": dai, "khe": khe, "n": len(dat)}


def chay(lenh, W, sd, che_do, giay, luong, hat):
    if lenh[0].startswith("giac/"):
        return chay_giac(lenh[0], lenh[1:], W, sd, che_do, giay, luong, hat)
    vao = {"W": W, "huong": che_do, "sizes": [{"size": n, "sets": k, "pieces": ps} for n, k, ps in sd]}
    mt = dict(os.environ, SASTAT="1")
    while "=" in lenh[0]:  # TEN=giá_trị đứng trước tên chương trình: biến môi trường
        k, _, v = lenh[0].partition("=")
        mt[k], lenh = v, lenh[1:]
    with tempfile.TemporaryDirectory() as tm:
        fi, fo = os.path.join(tm, "vao.json"), os.path.join(tm, "ra.json")
        with open(fi, "w", encoding="utf-8") as f:
            json.dump(vao, f)
        t0 = time.time()
        r = subprocess.run([lenh[0], "so-do", fi, fo, "--time", str(giay), "--threads", str(luong), "--seed", str(hat), *map(str, lenh[1:])],
                           capture_output=True, text=True, env=mt)
        dt = time.time() - t0
        if "--chi-hang" in lenh:  # chỉ xếp hàng: mỗi luồng in chiều dài và độ phủ nếu mọi mảnh nhỏ lọt vào chỗ trống
            dong = [x.split() for x in r.stdout.splitlines() if x[:1].isdigit()]
            tot = max(dong, key=lambda x: float(x[2]) if float(x[1]) > 0 else -1.0, default=None)
            if not tot or float(tot[1]) <= 0:
                return {"dens": math.nan, "ok": False, "wall": dt, "loi": r.stderr[-200:]}
            return {"dens": float(tot[2]), "ok": True, "wall": dt, "len": float(tot[1]), "khe": sum(int(x[4]) for x in dong), "n": len(dong)}
        try:
            with open(fo, encoding="utf-8") as f:
                ra = json.load(f)
        except (OSError, ValueError):
            return {"dens": math.nan, "ok": False, "wall": dt, "loi": r.stderr[-200:]}
    goc = {f"{n}|{p['id']}": p for n, _, ps in sd for p in ps}
    can = Counter({f"{n}|{p['id']}": k * p["quantity"] for n, k, ps in sd for p in ps})
    dai, ok, khe = kiem(W, [(f"{p['size']}|{p['piece_id']}", p) for p in ra["placements"]], goc, can, che_do)
    A = sum(k * p["quantity"] * dien_tich(p) for _, k, ps in sd for p in ps)
    hang = [tuple(map(float, x)) for x in re.findall(r"hàng ([\d.]+), thêm \d+ mảnh nhỏ: ([\d.]+)", r.stderr)]
    return {"dens": 100 * A / (dai * W), "ok": ok, "wall": dt, "len": dai, "khe": khe, "n": len(ra["placements"]),
            "hang": min((x for x, _ in hang), default=""), "chen": min((y for _, y in hang), default="")}


def cac_don(thu_muc, tap, ho, dung_duoc):
    """Đơn vải chính của một tập; ho = btc (quần của BTC) hoặc syn (đơn mô phỏng)."""
    ra = []
    for f in sorted(glob.glob(os.path.join(thu_muc, "*.json"))):
        with open(f, encoding="utf-8") as g:
            d = json.load(g)
        if d["split"] == tap and d["fabric"]["group"] == "chinh" and d["family"] != "bien" and (d["family"] == "jeans_that") == (ho == "btc") and dung_duoc(d):
            ra.append(d)
    return ra


def don_co_cau(thu_muc, tap):
    """Đơn của benchmarks/don_xuong đổi về dạng đơn Train-v1.1 (rập đã sẵn, không cần rap_cat). Bỏ đơn có mảnh tròn: lõi của giac-so-do không nhận."""
    ra = []
    for f in sorted(glob.glob(os.path.join(thu_muc, "*.json"))):
        with open(f, encoding="utf-8") as g:
            d = json.load(g)
        rap = {s["size"]: s["pieces"] for s in d["rap"]["sizes"]}
        if d["meta"]["split"] != tap or any("radius" in p for v in rap.values() for p in v):
            continue
        ra.append({"id": d["meta"]["id"], "family": d["meta"]["ho"], "fabric": {"width_W_mm": d["cai_dat"]["kho_mm"]}, "rap": rap,
                   "sizes": [{"name": c["ten"], "demand": c["so_luong"]} for c in d["co"]]})
    return ra


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--don", required=True, help="thư mục orders của Train-v1.1")
    a.add_argument("--repo-do", required=True, help="thư mục giac_so_do của nhánh so-hai-ban")
    a.add_argument("--co-cau", help="thư mục orders của bộ đơn theo cơ cấu sản phẩm (benchmarks/don_xuong)")
    a.add_argument("--viec", required=True, help="tệp JSON: danh sách phép đo")
    a.add_argument("--ra", required=True)
    a.add_argument("--manh", default="0/1", help="i/n: chỉ chạy phần thứ i trong n phần")
    o = a.parse_args()
    sys.path.insert(0, o.repo_do)
    from benchmarks.train_v1.do_chuan import dung_duoc
    from benchmarks.train_v1.sinh_train import rap_cat

    with open(o.viec, encoding="utf-8") as f:
        phep = json.load(f)
    kho, viec = {}, []
    for p in phep:
        khoa = (p.get("tap", "train"), p.get("ho", "btc"))
        if khoa not in kho:
            kho[khoa] = don_co_cau(o.co_cau, khoa[0]) if khoa[1] == "co_cau" else cac_don(o.don, *khoa, dung_duoc)
        hat = p.get("hat", [1])  # chạy song song thì gộp mọi hạt giống của một đơn vào một việc cho kín các luồng
        for h in [hat] if p.get("song_song", 1) > 1 else [[h] for h in hat]:
            for L in p.get("dai", [5000]):
                viec += [(p, d, L, h) for d in kho[khoa][p.get("tu", 0): p.get("den"): p.get("buoc", 1)]]
    i, n = map(int, o.manh.split("/"))
    with open(o.ra, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow("ten,id,ho,L,mode,cfg,seed,sec,thr,n,len,dens,ok,khe,wall,hang,chen".split(","))
        for p, d, L, h in viec[i::n]:
            W, sd = so_do(d, (lambda d, s: d["rap"][s["name"]]) if "rap" in d else rap_cat, L, p.get("tran", 400))
            cfg, c, giay, luong = p["cau_hinh"], p["che_do"], p.get("giay", 60), p.get("luong", 4)
            thu_tu = [(t, s) for s in h for t in cfg]
            random.Random(f"{d['id']}{L}{c}{h[0]}").shuffle(thu_tu)
            with ThreadPoolExecutor(p.get("song_song", 1)) as ex:
                for (t, s), r in zip(thu_tu, ex.map(lambda x: chay(cfg[x[0]].split(), W, sd, c, giay, luong, x[1]), thu_tu)):
                    w.writerow([p["ten"], d["id"], p.get("ho", "btc"), L, c, t, s, giay, luong, r.get("n"), r.get("len"), round(r["dens"], 3), r["ok"], r.get("khe"), round(r["wall"], 1), r.get("hang", ""), r.get("chen", "")])
                    f.flush()
                    print(p["ten"], d["id"], c, L, t, round(r["dens"], 2), r["ok"], r.get("loi", ""), flush=True)


if __name__ == "__main__":
    main()
