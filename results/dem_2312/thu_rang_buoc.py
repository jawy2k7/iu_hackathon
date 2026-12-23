"""Đo giá của ràng buộc hướng trên 8 đơn "do": xoay cả rập cùng một góc, hoặc cho từng mảnh quay đầu 180 độ.

python thu_rang_buoc.py <nest> <giây> <seed>
"""
import json
import math
import statistics as st
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from scripts.do_so_do import DO  # noqa: E402
from scripts.tao_don import tao_don  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402

NEST, GIAY, SEED = sys.argv[1], sys.argv[2], sys.argv[3]
TRAIN = Path("F:/CODING/first hackathon/ITHackathon/train")
CFG = {"goc": (0.0, "moi_bo"), "xoay1": (1.0, "moi_bo"), "xoay2": (2.0, "moi_bo"), "manh_180": (0.0, "manh_180")}


def xoay(don, do):
    """Xoay mọi mảnh cùng góc `do` độ quanh gốc tọa độ."""
    c, s = math.cos(math.radians(do)), math.sin(math.radians(do))
    co = [{**z, "pieces": [{**m, "vertices": [[c * x - s * y, s * x + c * y] for x, y in m["vertices"]]}
                           if "vertices" in m else m for m in z["pieces"]]} for z in don["sizes"]]
    return {**don, "sizes": co}


kq = {t: [] for t in CFG}
with tempfile.TemporaryDirectory() as tam:
    vao, ra = Path(tam) / "don.json", Path(tam) / "ra.json"
    for i, (f, bo) in enumerate(DO):
        de = json.loads((TRAIN / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))
        ten = list(CFG)
        for t in ten[i % 4:] + ten[:i % 4]:
            goc, huong = CFG[t]
            don = tao_don(de, {k: int(v) for k, v in (x.split("=") for x in bo.split(","))}, huong)
            don = xoay(don, goc) if goc else don
            vao.write_text(json.dumps(don), encoding="utf-8")
            subprocess.run([NEST, "so-do", str(vao), str(ra), "--time", GIAY, "--threads", "8", "--seed", SEED, "--quiet"],
                           check=True, capture_output=True, timeout=float(GIAY) + 60)
            k = kiem_tra(don, json.loads(ra.read_text(encoding="utf-8")))
            if not k["valid"]:
                raise SystemExit(f"{f} {t}: {k['errors'][:2]}")
            kq[t].append(100 * k["density"])
        print(f, {t: round(v[-1], 2) for t, v in kq.items()}, flush=True)
for t, v in kq.items():
    d = [a - b for a, b in zip(v, kq["goc"])]
    print(f"{t:9s} {st.mean(v):.2f}  {st.mean(d):+.3f} ± {st.stdev(d) / len(d) ** 0.5:.3f}  tang {sum(x > 0 for x in d)}/8")
