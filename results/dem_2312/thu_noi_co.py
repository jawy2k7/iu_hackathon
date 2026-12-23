"""Thử ý "mỗi cỡ một đoạn": xếp từng cỡ riêng, cộng chiều dài (chưa ép chỗ nối), so với bản trộn cỡ cùng tổng thời gian.

python thu_noi_co.py <nest> <tổng giây> <seed> [do|kiem]
"""
import json
import statistics as st
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from scripts.do_so_do import DO, KIEM  # noqa: E402
from scripts.tao_don import tao_don  # noqa: E402
from src.ke_hoach_cat import dien_tich_bo  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402

NEST, GIAY, SEED = sys.argv[1], float(sys.argv[2]), sys.argv[3]
TRAIN = Path("F:/CODING/first hackathon/ITHackathon/train")
lech = []
with tempfile.TemporaryDirectory() as tam:
    vao, ra = Path(tam) / "don.json", Path(tam) / "ra.json"

    def xep(d, t):
        vao.write_text(json.dumps(d), encoding="utf-8")
        subprocess.run([NEST, "so-do", str(vao), str(ra), "--time", str(t), "--threads", "8", "--seed", SEED, "--quiet"],
                       check=True, capture_output=True, timeout=t + 60)
        k = kiem_tra(d, json.loads(ra.read_text(encoding="utf-8")))
        assert k["valid"], k["errors"][:2]
        return k

    for f, bo in KIEM if sys.argv[4:] == ["kiem"] else DO:
        de = json.loads((TRAIN / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))
        d = tao_don(de, {k: int(v) for k, v in (x.split("=") for x in bo.split(","))}, "moi_bo")
        dt = [c["sets"] * dien_tich_bo(c["pieces"]) for c in d["sizes"]]
        tron = 100 * xep(d, GIAY)["density"]
        rieng = [xep({**d, "sizes": [c]}, GIAY * a / sum(dt)) for c, a in zip(d["sizes"], dt)]
        dai = sum(k["length"] for k in rieng) + 1.001 * (len(rieng) - 1)
        noi = 100 * sum(dt) / dai / d["W"]
        lech.append(noi - tron)
        print(f"{f} {bo:22s} trộn {tron:.2f}  nối {noi:.2f} ({noi - tron:+.2f})  từng cỡ",
              " ".join(f"{c['size']}{c['sets']}:{100 * k['density']:.1f}" for c, k in zip(d["sizes"], rieng)), flush=True)
print(f"nối - trộn: {st.mean(lech):+.3f} ± {st.stdev(lech) / len(lech) ** 0.5:.3f}")
