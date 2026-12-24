"""So `nest so-do` với sparrow (https://github.com/JeroenGar/sparrow, MIT): cùng đơn, cùng giây, 8 luồng, cùng bộ kiểm.

python results/dem_2312/so_sparrow.py <ra.csv> <nest.exe> <sparrow.exe> --don 8 --time 30
Chỉ so mot_chieu và manh_180: sparrow không có ràng buộc "cả bộ cùng chiều" của moi_bo.
"""
import argparse
import csv
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, ".")
from scripts.do_so_do import KIEM  # noqa: E402
from scripts.tao_don import tao_don  # noqa: E402
from src.so_do import giai, kiem_tra  # noqa: E402


def sparrow(don: dict, exe: str, giay: int) -> dict:
    """Chạy sparrow trong thư mục tạm, đổi kết quả về dạng của src/so_do.py."""
    manh = [(c["size"], m, c["sets"]) for c in don["sizes"] for m in c["pieces"]]
    goc = [0.0] if don["huong"] == "mot_chieu" else [0.0, 180.0]
    vao = {"name": "don", "strip_height": don["W"], "min_item_separation": 1.001, "items": [
        {"id": i, "demand": n * m["quantity"], "orientation": {"rotation": {"mode": "discrete", "angles": goc}},
         "shape": {"type": "simple_polygon", "data": m["vertices"] + m["vertices"][:1]}} for i, (_, m, n) in enumerate(manh)]}
    with tempfile.TemporaryDirectory() as tam:
        (Path(tam) / "vao.json").write_text(json.dumps(vao), encoding="utf-8")
        p = subprocess.run([exe, "-i", "vao.json", "-t", str(giay), "-s", "1", "--workers", "8"], cwd=tam, capture_output=True,
                           text=True, encoding="utf-8", timeout=giay + 90)
        if p.returncode:
            raise RuntimeError(p.stderr[-300:])
        s = json.loads((Path(tam) / "output/final_don.json").read_text(encoding="utf-8"))["solution"]
    dem: dict[int, int] = {}
    dat = []
    for x in s["layout"]["placed_items"]:
        i, (co, m, _) = x["item_id"], manh[x["item_id"]]
        k = dem[i] = dem.get(i, -1) + 1
        r = math.radians(round(x["transformation"]["rotation"]) % 360)
        tx, ty = x["transformation"]["translation"]
        c, sn = math.cos(r), math.sin(r)
        dat.append({"size": co, "set_id": k // m["quantity"] + 1, "piece_id": m["id"],
                    "vertices": [[c * a - sn * b + tx, sn * a + c * b + ty] for a, b in m["vertices"]]})
    dau = min(v[0] for q in dat for v in q["vertices"])
    for q in dat:
        q["vertices"] = [[a - dau, b] for a, b in q["vertices"]]
    return {"length": max(v[0] for q in dat for v in q["vertices"]), "W": don["W"], "placements": dat}


def main() -> None:
    """Đo từng cặp, ghi ngay ra CSV."""
    ap = argparse.ArgumentParser()
    ap.add_argument("ra")
    ap.add_argument("nest")
    ap.add_argument("sparrow")
    ap.add_argument("--data", default="F:/CODING/first hackathon/ITHackathon/train")
    ap.add_argument("--don", type=int, default=8)
    ap.add_argument("--time", type=int, default=30)
    a = ap.parse_args()
    # Đề rút ngẫu nhiên với hạt cố định, cỡ xoay vòng như KIEM.
    de = sorted(random.Random(3112).sample(range(1000), a.don))
    with open(a.ra, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["don", "huong", "loi_xep", "giay", "dai_mm", "do_phu", "khe_mm", "loi"])
        for n, f in enumerate(de):
            cx = {k: int(v) for k, v in (x.split("=") for x in KIEM[n % 8][1].split(","))}
            goc = json.loads((Path(a.data) / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))
            for h in ("mot_chieu", "manh_180"):
                don = tao_don(goc, cx, h)
                for ten in ("nest", "sparrow") if n % 2 else ("sparrow", "nest"):
                    try:
                        kq = giai(don, a.time, 8, 1, None, a.nest) if ten == "nest" else sparrow(don, a.sparrow, a.time)
                        b = kiem_tra(don, kq)
                        loi = "; ".join(b["errors"][:2])
                        d = [round(b["length"], 2), round(100 * b["density"], 4), round(b["min_gap"], 5)]
                    except (RuntimeError, OSError, KeyError, ValueError, subprocess.TimeoutExpired) as e:
                        loi, d = f"{type(e).__name__}: {e}"[:200], ["", "", ""]
                    w.writerow([f, h, ten, a.time, *d, loi])
                    fh.flush()


if __name__ == "__main__":
    main()
