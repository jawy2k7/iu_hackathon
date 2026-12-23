"""Đo lợi ích của hai tùy chọn theo xưởng trên 16 đơn "moi" (moi_bo): mảnh nhỏ được khác chiều, khe 0,5 mm.

"Mảnh nhỏ" ở đây = diện tích dưới 10% mảnh lớn nhất, chỉ để ước lượng; xưởng phải tự chọn mảnh nào khuất.
python thu_tuy_chon.py <nest> <giây> <seed> <ra.csv>
"""
import csv
import json
import random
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

NEST, GIAY, SEED, RA = sys.argv[1:5]
TRAIN = Path("F:/CODING/first hackathon/ITHackathon/train")
dung = {f for f, _ in DO + KIEM}  # cùng 16 đơn như --tap moi của do.py
MOI = [(f, KIEM[i % 8][1]) for i, f in enumerate(sorted(random.Random(2312).sample([f for f in range(1000) if f not in dung], 16)))]
CFG = {"goc": (False, 1), "khuat": (True, 1), "khe05": (False, 0.5), "ca_hai": (True, 0.5)}


def don_thu(de, bo, khuat, khe):
    d = tao_don(de, {k: int(v) for k, v in (x.split("=") for x in bo.split(","))}, "moi_bo")
    d["khe"] = khe
    if khuat:
        for c in d["sizes"]:
            dt = [dien_tich_bo([{**m, "quantity": 1}]) for m in c["pieces"]]
            c["pieces"] = [{**m, "khac_chieu": a < 0.1 * max(dt)} for m, a in zip(c["pieces"], dt)]
    return d


kq = {t: [] for t in CFG}
with open(RA, "w", newline="", encoding="utf-8") as fh, tempfile.TemporaryDirectory() as tam:
    w = csv.writer(fh)
    w.writerow(["don", "cau_hinh", "seed", "time", "do_phu", "dai_mm", "loi"])
    vao, ra = Path(tam) / "don.json", Path(tam) / "ra.json"
    for i, (f, bo) in enumerate(MOI):
        de = json.loads((TRAIN / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))
        ten = list(CFG)
        for t in ten[i % 4:] + ten[:i % 4]:
            d = don_thu(de, bo, *CFG[t])
            vao.write_text(json.dumps(d), encoding="utf-8")
            subprocess.run([NEST, "so-do", str(vao), str(ra), "--time", GIAY, "--threads", "8", "--seed", SEED, "--quiet"],
                           check=True, capture_output=True, timeout=float(GIAY) + 60)
            k = kiem_tra(d, json.loads(ra.read_text(encoding="utf-8")))
            w.writerow([f, t, SEED, GIAY, f"{100 * k['density']:.4f}", f"{k['length']:.4f}", "; ".join(k["errors"][:2])])
            fh.flush()
            if not k["valid"]:
                raise SystemExit(f"{f} {t}: {k['errors'][:2]}")
            kq[t].append(100 * k["density"])
        print(f, {t: round(v[-1], 2) for t, v in kq.items()}, flush=True)
for t, v in kq.items():
    d = [a - b for a, b in zip(v, kq["goc"])]
    print(f"{t:7s} {st.mean(v):.2f}  {st.mean(d):+.3f} ± {st.stdev(d) / len(d) ** 0.5:.3f}  tang {sum(x > 0 for x in d)}/{len(d)}")
