"""Một phép đo, chạy trong thư mục chung_ket/ của bản cần đo. In một dòng KQ.

so_do <đề> <chế độ> <seed> <giây> <luồng> <v,v,..> [lần ép]   độ khít một sơ đồ: dựng mới rồi ép tiếp vài lần như bộ lập kế hoạch
mau   <đề> <chế độ> <seed> <giây> <v,v,..> <kiểu> <lượt>      nhiều lượt dựng mới một luồng, kiểu là rows, blocks hoặc nester
ke    <đề> <chế độ> <seed> <giây> [cờ solve.py]               cả đơn hàng, chấm bằng bộ kiểm độc lập
"""
import json, os, subprocess as sp, sys, time

sys.path[:0] = [".", os.path.dirname(os.path.abspath(__file__))]
TEN = {"free": "tu_do", "set_way": "moi_bo", "one_way": "mot_chieu"}


def main(k, f, m, seed, giay, *a):
    seed, giay, src = int(seed), float(giay), f"data/{f}.json"
    if k == "ke":
        from kiem_ck import kiem
        o, t = f"/tmp/r{os.getpid()}", time.time()
        r = sp.run([sys.executable, "tools/solve.py", src, "--time", str(giay), "--mode", m, "--seed", str(seed), "--out", o, *a], capture_output=True, text=True)
        try:
            z = kiem(json.load(open(src)), json.load(open(f"{o}/{f}.json")), TEN[m])
        except Exception as e:
            return [None, repr(e)[:100] + r.stderr[-200:]]
        return [round(z["hieu_suat"], 4) if z["dat"] else None, z["dat"], round(z["vai_m"], 3), round(time.time() - t, 1), str(z["loi"][:1])[:100]]
    from app.model import parse
    from app.nest import NestJob, Settings, SoDoJob
    from app.team import BLOCKS, ROWS
    p = parse(json.load(open(src)))
    st = Settings(mode=m)
    if k == "mau":
        v, kieu, n = [int(x) for x in a[0].split(",")], a[1], int(a[2])
        r = {s: x for s, x in zip(p.sizes, v) if x}
        A, ra = sum(x * p.set_area[s] for s, x in r.items()) / p.W, []
        for i in range(n):
            j = NestJob(p, r, st, giay, seed + i) if kieu == "nester" else SoDoJob(p, r, st, giay, seed + i, {"rows": ROWS, "blocks": BLOCKS}[kieu], 1, None, m == "free")
            b = j.result()
            ra.append(round(100 * A / b.length, 3) if b else None)
        return [ra, v, kieu]
    th, v, ep = int(a[0]), [int(x) for x in a[1].split(",")], int(a[2]) if len(a) > 2 else 4
    r = {s: x for s, x in zip(p.sizes, v) if x}
    A, b, vet = sum(x * p.set_area[s] for s, x in r.items()) / p.W, None, []
    for i, t in enumerate([giay * 0.4] + [giay * 0.6 / ep] * ep):
        if i == 0 and os.environ.get("KH_DUNG") == "nester":  # mỗi luồng một lượt dựng riêng, lấy bản ngắn nhất
            x = min(filter(None, [j.result() for j in [NestJob(p, r, st, t, seed + k) for k in range(th)]]), key=lambda q: q.length, default=None)
        else:
            x = SoDoJob(p, r, st, t, seed + 97 * i, ROWS if sum(v) > 2 else BLOCKS, th, b, m == "free" and i % 2 == 0).result()
        if x and (b is None or x.length < b.length):
            b = x
        vet.append(round(100 * A / b.length, 3) if b else None)
    return [vet[-1], v, vet]


if __name__ == "__main__":
    print("KQ", json.dumps([os.environ.get("BAN", "?"), sys.argv[1:], main(*sys.argv[1:])], ensure_ascii=False), flush=True)
