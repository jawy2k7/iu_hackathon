"""Như thu_noi_co.py nhưng nối thật các đoạn rồi cho lõi ép tiếp (--load-start): 2/3 thời gian xếp, 1/3 ép.

python thu_noi_ep.py <nest> <tổng giây> <seed>   (chỉ các đơn nhiều bộ; so với số "trộn" của thu_noi_co.py)
"""
import json
import statistics as st
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from scripts.do_so_do import DO  # noqa: E402
from scripts.tao_don import tao_don  # noqa: E402
from src.ke_hoach_cat import dien_tich_bo  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402

NEST, GIAY, SEED = sys.argv[1], float(sys.argv[2]), sys.argv[3]
TRAIN = Path("F:/CODING/first hackathon/ITHackathon/train")
TRON = {50: 80.98, 100: 79.36, 200: 78.25, 250: 82.39, 300: 81.81, 400: 83.66, 450: 80.04, 550: 80.56}


def tam_dt(v):
    """Trọng tâm diện tích."""
    a = cx = cy = 0.0
    for (x, y), (u, w) in zip(v, v[1:] + v[:1]):
        c = x * w - u * y
        a += c
        cx += (x + u) * c
        cy += (y + w) * c
    return cx / (3 * a), cy / (3 * a)


lech = []
with tempfile.TemporaryDirectory() as tam:
    vao, ra, dau = (Path(tam) / x for x in ("don.json", "ra.json", "dau.txt"))

    def xep(d, t, *them):
        vao.write_text(json.dumps(d), encoding="utf-8")
        subprocess.run([NEST, "so-do", str(vao), str(ra), "--time", str(t), "--threads", "8", "--seed", SEED, "--quiet", *them],
                       check=True, capture_output=True, timeout=t + 60)
        kq = json.loads(ra.read_text(encoding="utf-8"))
        k = kiem_tra(d, kq)
        assert k["valid"], k["errors"][:2]
        return k, kq["placements"]

    for f, bo in DO:
        if f == 450:
            continue
        de = json.loads((TRAIN / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))
        d = tao_don(de, {k: int(v) for k, v in (x.split("=") for x in bo.split(","))}, "moi_bo")
        dt = [c["sets"] * dien_tich_bo(c["pieces"]) for c in d["sizes"]]
        dong, x0, loai = [], 0.0, 0
        for c, a in zip(d["sizes"], dt):
            k, pl = xep({**d, "sizes": [c]}, GIAY * 2 / 3 * a / sum(dt))
            chi_so = {m["id"]: (loai + 2 * i, m) for i, m in enumerate(c["pieces"])}
            for p in pl:
                i, m = chi_so[p["piece_id"]]
                e0 = [m["vertices"][1][j] - m["vertices"][0][j] for j in (0, 1)]
                e1 = [p["vertices"][1][j] - p["vertices"][0][j] for j in (0, 1)]
                cx, cy = tam_dt(p["vertices"])
                dong.append(f"{i + (e0[0] * e1[0] + e0[1] * e1[1] < 0)} 0 {cx + x0:.17g} {cy:.17g}")
            loai += 2 * len(c["pieces"])
            x0 += k["length"] + 1.01
        dau.write_text(f"1 {x0:.17g}\n" + "\n".join(dong) + "\n", encoding="utf-8")
        k, _ = xep(d, GIAY / 3, "--load-start", str(dau), "--win", "0.7")
        r = 100 * k["density"]
        lech.append(r - TRON[f])
        print(f"{f} trộn {TRON[f]:.2f}  nối {100 * sum(dt) / x0 / d['W']:.2f} -> ép {r:.2f} ({lech[-1]:+.2f})", flush=True)
print(f"nối+ép - trộn: {st.mean(lech):+.3f} ± {st.stdev(lech) / len(lech) ** 0.5:.3f}")
