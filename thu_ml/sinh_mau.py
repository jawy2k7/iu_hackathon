"""Sinh mẫu cho mô hình đoán chiều dài: mỗi đơn bốc ngẫu nhiên nhiều cách ghép cỡ, xếp thật bằng `nest so-do`, ghi chiều dài.

    python thu_ml/sinh_mau.py /tmp/co_cau --tap train --manh 0/20 --moi-don 40 --giay 4 --song-song 4 --ra mau.csv
Mỗi dòng: id, vec (số bộ từng cỡ), hat, giay, dai (mm), dt (mm2 cả sơ đồ).
"""
from __future__ import annotations
import argparse, csv, json, os, random, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
GOC = Path(os.environ.get("GOC", Path(__file__).resolve().parents[1])).resolve()  # nơi có ke_hoach/ và lõi đã dựng
sys.path.insert(0, str(GOC))
from ke_hoach.don import dien_tich_bo, tran_cat  # noqa: E402
from src.ghep_cpp import tim_hoac_build_cpp  # noqa: E402


def boc(rd: random.Random, A: list[float], Q: list[int], tran: list[int], W: float, D: float, max_bo: int, phu: float = 0.84) -> tuple[int, ...] | None:
    """Một cách ghép cỡ ngẫu nhiên: 60% dài gần hết bàn, còn lại ngắn hơn; trộn nhiều cỡ, vài cỡ hoặc một cỡ."""
    S = len(A)
    L = D * (rd.uniform(0.82, 1.0) if rd.random() < 0.6 else rd.uniform(0.2, 0.82))
    can = phu * W * L
    x = rd.random()
    if x < 0.5:
        k = rd.randint(max(1, S // 2), S)
        g = rd.uniform(0.3, 1.2)
        nang = [q ** g * rd.uniform(0.5, 1.5) for q in Q]
    elif x < 0.85:
        k, nang = rd.randint(1, min(3, S)), [rd.uniform(0.3, 1.0) for _ in Q]
    else:
        k, nang = 1, [1.0] * S
    chon = set(rd.sample(range(S), k))
    nang = [w if s in chon and tran[s] else 0.0 for s, w in enumerate(nang)]
    if not sum(nang):
        return None
    v, dt = [0] * S, 0.0
    muc = [w / sum(nang) for w in nang]
    while sum(v) < max_bo:
        s = max((s for s in range(S) if muc[s] and v[s] < tran[s]), key=lambda s: muc[s] / (2 * v[s] + 1), default=None)
        if s is None or dt + A[s] > can * 1.02 and dt:
            break
        v[s] += 1
        dt += A[s]
    return tuple(v) if sum(v) else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--tap", default="train")
    ap.add_argument("--id", nargs="*", help="chỉ các đơn này")
    ap.add_argument("--moi-buoc", type=int, default=1)
    ap.add_argument("--manh", default="0/1")
    ap.add_argument("--moi-don", type=int, default=40)
    ap.add_argument("--hat", type=int, default=1, help="số lượt mỗi cách ghép")
    ap.add_argument("--giay", type=float, default=4)
    ap.add_argument("--luong", type=int, default=1)
    ap.add_argument("--song-song", type=int, default=4)
    ap.add_argument("--huong", default="", help="ghi đè hướng của đơn")
    ap.add_argument("--het-gio", type=float, default=1e9, help="dừng sau chừng này giây")
    ap.add_argument("--goc-hat", type=int, default=7)
    ap.add_argument("--dai", type=float, default=0.0, help="chỉ lấy sơ đồ ước dài từ chừng này lần bàn trở lên (coi như phủ 84%%)")
    ap.add_argument("--tron", action="store_true", help="chỉ lấy sơ đồ từ hai cỡ trở lên")
    ap.add_argument("--ra", type=Path, required=True)
    a = ap.parse_args()
    nest = tim_hoac_build_cpp()
    fs = [f for f in sorted((a.thu_muc / "orders").glob("*.json"))]
    dons = []
    for f in fs:
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["meta"]["split"] in a.tap.split(",") and (not a.id or d["meta"]["id"] in a.id):
            dons.append(d)
    i, n = map(int, a.manh.split("/"))
    dons = dons[::a.moi_buoc][i::n]
    viec = []
    for d in dons:
        cd = d["cai_dat"]
        S = d["rap"]["sizes"]
        A = [dien_tich_bo(s["pieces"]) for s in S]
        Q = [c["so_luong"] for c in d["co"]]
        tran = [min(cd["max_bo"], tran_cat(q, cd)) for q in Q]
        rd = random.Random(f"{a.goc_hat}-{d['meta']['id']}")
        co: dict = {}
        for _ in range(60 * a.moi_don):
            v = boc(rd, A, Q, tran, cd["kho_mm"], cd["dai_ban_mm"] - cd["dau_ban_mm"], cd["max_bo"])
            if v and v not in co and sum(x * y for x, y in zip(v, A)) / cd["kho_mm"] / 0.84 >= a.dai * (cd["dai_ban_mm"] - cd["dau_ban_mm"]) \
                    and (not a.tron or sum(n > 0 for n in v) > 1):
                co[v] = 1
            if len(co) >= a.moi_don:
                break
        for k, v in enumerate(co):
            for h in range(1, a.hat + 1):
                viec.append((k, h, d, v, A))
    viec.sort(key=lambda x: (x[0], x[1]))  # lượt nào cũng rải đều mọi đơn, dừng giữa chừng vẫn cân
    t0 = time.monotonic()

    def lam(x):
        k, h, d, v, A = x
        if time.monotonic() - t0 > a.het_gio:
            return None
        cd = d["cai_dat"]
        don = {"W": cd["kho_mm"], "huong": a.huong or cd["huong"], "sizes": [{"size": s["size"], "pieces": s["pieces"], "sets": m} for s, m in zip(d["rap"]["sizes"], v) if m]}
        t1 = time.monotonic()
        with tempfile.TemporaryDirectory() as tam:
            vao, ra = Path(tam) / "v.json", Path(tam) / "r.json"
            vao.write_text(json.dumps(don), encoding="utf-8")
            r = subprocess.run([nest, "so-do", str(vao), str(ra), "--time", str(a.giay), "--threads", str(a.luong), "--seed", str(h)], capture_output=True, text=True)
            if r.returncode or not ra.exists():
                print(d["meta"]["id"], v, r.stderr[-150:], file=sys.stderr)
                return None
            dai = json.loads(ra.read_text(encoding="utf-8"))["length"]
        return [d["meta"]["id"], "-".join(map(str, v)), h, a.giay, round(dai, 2), round(sum(m * x for m, x in zip(v, A)), 1), round(time.monotonic() - t1, 2)]

    with a.ra.open("w", newline="") as fh, ThreadPoolExecutor(a.song_song) as ex:
        w = csv.writer(fh)
        w.writerow(["id", "vec", "hat", "giay", "dai", "dt", "giay_that"])
        for t in as_completed([ex.submit(lam, x) for x in viec]):
            if t.result():
                w.writerow(t.result())
                fh.flush()
    print(f"{len(dons)} đơn, {len(viec)} lượt, {time.monotonic() - t0:.0f} giây", flush=True)


if __name__ == "__main__":
    main()
