"""Sinh mẫu có thời gian xếp khác nhau, để học "xếp nhanh chừng này thì xếp kỹ sẽ còn bao nhiêu".

    GOC=mihu python thu_ml/sinh_mau2.py /tmp/co_cau --tap train --manh 0/20 --moi-don 24 --het-gio 1700 --ra mau.csv
Mỗi dòng: id, vec, hat, giay, luong, dai, dt. Khoảng nửa số cách ghép được xếp hai lần với hai mức thời gian.
"""
from __future__ import annotations
import argparse, csv, json, random, subprocess, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sinh_mau import boc  # noqa: E402
from ke_hoach.don import dien_tich_bo, tran_cat  # noqa: E402
from src.ghep_cpp import tim_hoac_build_cpp  # noqa: E402

MUC = [(1.2, 1), (2.5, 1), (5.0, 1), (10.0, 1), (10.0, 2), (20.0, 2)]  # (giây, luồng)
NANG = [.20, .30, .20, .10, .12, .08]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("thu_muc", type=Path); ap.add_argument("--tap", default="train"); ap.add_argument("--moi-buoc", type=int, default=1); ap.add_argument("--manh", default="0/1")
    ap.add_argument("--moi-don", type=int, default=24); ap.add_argument("--het-gio", type=float, default=1e9); ap.add_argument("--goc-hat", type=int, default=11); ap.add_argument("--nhan", type=int, default=4)
    ap.add_argument("--ra", type=Path, required=True)
    a = ap.parse_args()
    nest = tim_hoac_build_cpp()
    dons = [d for f in sorted((a.thu_muc / "orders").glob("*.json")) if (d := json.loads(f.read_text(encoding="utf-8")))["meta"]["split"] in a.tap.split(",")]
    i, n = map(int, a.manh.split("/"))
    viec = []
    for d in dons[::a.moi_buoc][i::n]:
        cd, S = d["cai_dat"], d["rap"]["sizes"]
        A, Q = [dien_tich_bo(s["pieces"]) for s in S], [c["so_luong"] for c in d["co"]]
        tran, W, D = [min(cd["max_bo"], tran_cat(q, cd)) for q in Q], cd["kho_mm"], cd["dai_ban_mm"] - cd["dau_ban_mm"]
        rd, co, k = random.Random(f"{a.goc_hat}-{d['meta']['id']}"), {}, 0
        for _ in range(60 * a.moi_don):
            if len(co) >= a.moi_don:
                break
            if rd.random() < 0.15:  # khối ngắn một cỡ, như bước đầu của ke_hoach
                s = rd.randrange(len(S)); m = min(tran[s], max(1, round(900 * 0.78 * W / A[s])) + rd.randint(0, 1)); v = tuple(m if t == s else 0 for t in range(len(S)))
            else:
                v = boc(rd, A, Q, tran, W, D, cd["max_bo"])
                if v and rd.random() < 0.8 and sum(x * y for x, y in zip(v, A)) / W / 0.84 < 0.72 * D:
                    continue
            if v and v not in co and any(v):
                co[v] = 1
        for v in co:
            for j, m in enumerate(rd.choices(MUC, NANG, k=2 if rd.random() < 0.5 else 1)):
                viec.append((k, d, v, A, m, j + 1)); k += 1
    viec.sort(key=lambda x: x[0])
    t0, khoa, ranh, dk = time.monotonic(), threading.Lock(), [a.nhan], threading.Condition()
    fh = a.ra.open("w", newline=""); w = csv.writer(fh); w.writerow(["id", "vec", "hat", "giay", "luong", "dai", "dt"])

    def lam(x):
        _, d, v, A, (giay, luong), h = x
        cd = d["cai_dat"]
        don = {"W": cd["kho_mm"], "huong": cd["huong"], "sizes": [{"size": s["size"], "pieces": s["pieces"], "sets": m} for s, m in zip(d["rap"]["sizes"], v) if m]}
        try:
            with tempfile.TemporaryDirectory() as tam:
                f, g = Path(tam) / "v.json", Path(tam) / "r.json"
                f.write_text(json.dumps(don), encoding="utf-8")
                r = subprocess.run([nest, "so-do", str(f), str(g), "--time", str(giay), "--threads", str(luong), "--seed", str(h)], capture_output=True)
                if not r.returncode and g.exists():
                    dai = json.loads(g.read_text(encoding="utf-8"))["length"]
                    with khoa:
                        w.writerow([d["meta"]["id"], "-".join(map(str, v)), h, giay, luong, round(dai, 1), round(sum(m * x for m, x in zip(v, A)))]); fh.flush()
        finally:
            with dk:
                ranh[0] += luong
                dk.notify()

    ds = []
    for x in viec:
        if time.monotonic() - t0 > a.het_gio:
            break
        with dk:
            while ranh[0] < x[4][1]:
                dk.wait()
            ranh[0] -= x[4][1]
        ds.append(threading.Thread(target=lam, args=(x,))); ds[-1].start()
    for t in ds:
        t.join()
    fh.close(); print(len(viec), "lượt dự tính,", len(ds), "lượt đã chạy,", round(time.monotonic() - t0), "giây")


if __name__ == "__main__":
    main()
