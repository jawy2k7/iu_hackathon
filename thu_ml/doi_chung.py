"""Phép thử quyết định cho mô hình lọc: cùng đơn, cùng số lớp từng sơ đồ, lấy cách ghép cỡ mô hình đoán TỐT nhất, một cách NGẪU NHIÊN và cách
mô hình đoán TỆ nhất, xếp thật cả ba đủ lâu rồi so tổng mét vải. Mô hình có ích thì phải ra tốt < ngẫu nhiên < tệ.

    GOC=mihu python thu_ml/doi_chung.py /tmp/co_cau --tap train --moi-buoc 6 --manh 0/20 --giay 20 --ra kq.csv
"""
from __future__ import annotations
import argparse, csv, json, os, random, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
GOC = Path(os.environ.get("GOC", Path(__file__).resolve().parents[1])).resolve()
sys.path.insert(0, str(GOC))
from ke_hoach import doan_dai as DD  # noqa: E402
from ke_hoach import tron_co as T  # noqa: E402
from ke_hoach.don import doc_don, dien_tich_bo, tran_cat  # noqa: E402
from src.ghep_cpp import tim_hoac_build_cpp  # noqa: E402


def cac_cach(hc, kh, Q, tren, D, max_bo, giay, rd):
    """Mẫu ngẫu nhiên các cách chia bộ giữ nguyên số lớp, mọi sơ đồ đoán là vừa bàn; kèm tổng vải đoán."""
    ps, J, S = [p for _, p in kh], len(kh), len(Q)
    R = [DD.cach_chia(Q[s], tren[s], ps, [max_bo] * J, rd, 300) for s in range(S)]
    if any(not r for r in R):
        return []
    r = [tuple(v[s] for v, _ in kh) for s in range(S)]
    nho, ra, het = {}, {}, time.monotonic() + giay

    def L(v):
        if v not in nho:
            nho[v] = hc(v) if any(v) else 0.0
        return nho[v]
    qua = lambda r: sum(max(0.0, L(tuple(x[j] for x in r)) - D) for j in range(J)) + sum(max(0, sum(x[j] for x in r) - max_bo) for j in range(J)) * D  # noqa: E731
    c = qua(r)
    while time.monotonic() < het and len(ra) < 3000:  # đi ngẫu nhiên trong vùng vừa bàn
        m = r[:]
        for s in rd.sample(range(S), min(S, rd.choice((1, 2, 2, 3)))):
            m[s] = rd.choice(R[s])
        d = qua(m)
        if d <= max(c, 0.0):
            r, c = m, d
            if d == 0:
                vs = tuple(sorted((tuple(x[j] for x in r), ps[j]) for j in range(J) if any(x[j] for x in r)))
                ra[vs] = sum(p * (L(v)) for v, p in vs)
    return sorted((x, list(k)) for k, x in ra.items())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("thu_muc", type=Path); ap.add_argument("--tap", default="train"); ap.add_argument("--moi-buoc", type=int, default=6); ap.add_argument("--dich", type=int, default=0)
    ap.add_argument("--manh", default="0/1"); ap.add_argument("--giay", type=float, default=20); ap.add_argument("--luong", type=int, default=2); ap.add_argument("--song-song", type=int, default=2)
    ap.add_argument("--mo-hinh", default=""); ap.add_argument("--ra", type=Path, required=True)
    a = ap.parse_args()
    nest, cay = tim_hoac_build_cpp(), DD.doc_mo_hinh(Path(a.mo_hinh)) if a.mo_hinh else DD.doc_mo_hinh()
    dons = [d for f in sorted((a.thu_muc / "orders").glob("*.json")) if (d := json.loads(f.read_text(encoding="utf-8")))["meta"]["split"] in a.tap.split(",")]
    i, n = map(int, a.manh.split("/"))
    viec, bang = {}, []
    for d in dons[a.dich::a.moi_buoc][i::n]:
        ma, nhom = d["meta"]["id"], d["meta"]["nhom"]
        don = doc_don({k: v for k, v in d.items() if k != "meta"}); cd, S = don["cai_dat"], don["sizes"]
        Q, A = [s["sets"] for s in S], [dien_tich_bo(s["pieces"]) for s in S]
        tren, W, D = [tran_cat(q, cd) for q in Q], cd["kho_mm"], cd["dai_ban_mm"] - cd["dau_ban_mm"]
        Do = DD.Don(S, W, cd["huong"]); hc = DD.HieuChinh(Do, cay, {})
        mh = T.MoHinhDai({}, A, W); hc.thanh_thang(mh, [], D)
        bo = T.BoChon(Q, tren, cd, 1000.0 * cd["gia_cat_m"], 2)
        ds = bo.cac_cach_chia(nest, mh, {}, set(), 0.5)
        rd, tot = random.Random("dc-" + ma), []
        for _, kh in ds[:6]:  # vài kiểu số lớp rẻ nhất, lấy kiểu có nhiều cách ghép nhất
            x = cac_cach(hc, kh, Q, tren, D, cd["max_bo"], 1.0, rd)
            if len(x) > len(tot):
                tot = x
        if len(tot) < 5:
            bang.append([ma, nhom, cd["huong"], "khong du cach ghep", len(tot)]); continue
        for ten, (doan, kh) in (("tot", tot[0]), ("ngau", tot[rd.randrange(1, len(tot) - 1)]), ("te", tot[-1])):
            bang.append([ma, nhom, cd["huong"], ten, len(tot), doan, kh, {v: hc(v) for v, _ in kh}])
            for v, _ in kh:
                viec.setdefault((ma, v), {"W": W, "huong": cd["huong"], "sizes": [{**s, "sets": m} for s, m in zip(S, v) if m]})

    def lam(k):
        with tempfile.TemporaryDirectory() as tam:
            f, g = Path(tam) / "v.json", Path(tam) / "r.json"
            f.write_text(json.dumps(viec[k]), encoding="utf-8")
            subprocess.run([nest, "so-do", str(f), str(g), "--time", str(a.giay), "--threads", str(a.luong), "--seed", "1"], capture_output=True)
            return json.loads(g.read_text(encoding="utf-8"))["length"] if g.exists() else None
    ks = list(viec); random.Random(1).shuffle(ks)
    with ThreadPoolExecutor(a.song_song) as ex:
        that = dict(zip(ks, ex.map(lam, ks)))
    with a.ra.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["id", "nhom", "huong", "loai", "so_cach", "doan", "that", "so_do"])
        for x in bang:
            if len(x) == 5:
                w.writerow([*x, "", "", ""]); continue
            ma, nhom, huong, ten, so, doan, kh, L = x
            if any(not that[ma, v] for v, _ in kh):
                continue
            w.writerow([ma, nhom, huong, ten, so, round(doan), round(sum(p * that[ma, v] for v, p in kh)), " + ".join(f"{'/'.join(map(str, v))}x{p}={L[v]:.0f}:{that[ma, v]:.0f}" for v, p in kh)])


if __name__ == "__main__":
    main()
