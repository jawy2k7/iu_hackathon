"""Thử lai: `nest so-do` dựng, sparrow (MIT) ép tiếp từ bản đó; so với nest tự chạy cùng tổng số giây. moi_bo, 8 luồng.

python results/dem_2312/lai_sparrow.py <ra.csv> <nest.exe> <sparrow.exe> --don 8 --dung 30 --ep 60
moi_bo: mảnh xuôi và mảnh ngược là hai loại riêng, mỗi loại một góc, nên sparrow không làm lẫn chiều của bộ.
"""
import argparse
import csv
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, ".")
from scripts.do_so_do import DO, KIEM  # noqa: E402
from scripts.tao_don import tao_don  # noqa: E402
from src.so_do import giai, kiem_tra  # noqa: E402


def ep_tiep(don: dict, kq: dict, exe: str, giay: int, khe: float = 1.0008, noi: float = 1.003) -> tuple[dict, str]:
    """Đưa bản vẽ của nest cho sparrow ép tiếp; trả về bản vẽ mới và log. noi: giãn theo chiều dài trước khi ép."""
    goc = {(c["size"], m["id"]): m["vertices"] for c in don["sizes"] for m in c["pieces"]}
    loai: dict[tuple, int] = {}
    bo: dict[int, list] = {}
    dat = []
    for p in kq["placements"]:
        g, v = goc[p["size"], p["piece_id"]], p["vertices"]
        nguoc = (g[1][0] - g[0][0]) * (v[1][0] - v[0][0]) + (g[1][1] - g[0][1]) * (v[1][1] - v[0][1]) < 0
        i = loai.setdefault((p["size"], p["piece_id"], nguoc), len(loai))
        s = -1 if nguoc else 1
        bo.setdefault(i, []).append(p["set_id"])
        dat.append({"item_id": i, "transformation": {"rotation": 180.0 if nguoc else 0.0, "translation": [noi * (v[0][0] - s * g[0][0]), v[0][1] - s * g[0][1]]}})
    vao = {"name": "don", "strip_height": don["W"], "min_item_separation": khe, "items": [
        {"id": i, "demand": len(bo[i]), "orientation": {"rotation": {"mode": "discrete", "angles": [180.0 if n else 0.0]}},
         "shape": {"type": "simple_polygon", "data": goc[c, m] + goc[c, m][:1]}} for (c, m, n), i in loai.items()],
        "solution": {"strip_width": noi * kq["length"] + 0.01, "density": 0.8, "run_time_sec": 0,
                     "layout": {"container_id": 0, "density": 0.8, "placed_items": dat}}}
    with tempfile.TemporaryDirectory() as tam:
        (Path(tam) / "vao.json").write_text(json.dumps(vao), encoding="utf-8")
        p = subprocess.run([exe, "-i", "vao.json", "-t", str(giay), "-s", "1", "--workers", "8"], cwd=tam, capture_output=True,
                           text=True, encoding="utf-8", timeout=giay + 90)
        if p.returncode:
            raise RuntimeError(p.stderr[-300:])
        ra = json.loads((Path(tam) / "output/final_don.json").read_text(encoding="utf-8"))["solution"]
    ten = {i: k for k, i in loai.items()}
    moi = []
    for x in ra["layout"]["placed_items"]:
        co, ma, n = ten[x["item_id"]]
        s, (tx, ty) = (-1 if n else 1), x["transformation"]["translation"]
        y = [s * b + ty for _, b in goc[co, ma]]
        ty += max(0.0, -min(y)) - max(0.0, max(y) - don["W"])  # sparrow dùng float 32 bit, lệch mép tới 0,0003 mm
        moi.append({"size": co, "set_id": bo[x["item_id"]].pop(), "piece_id": ma, "vertices": [[s * a + tx, s * b + ty] for a, b in goc[co, ma]]})
    dau = min(v[0] for q in moi for v in q["vertices"])
    for q in moi:
        q["vertices"] = [[a - dau, b] for a, b in q["vertices"]]
    return {"length": max(v[0] for q in moi for v in q["vertices"]), "W": don["W"], "placements": moi}, p.stdout


def main() -> None:
    """Đo từng cặp, ghi ngay ra CSV."""
    ap = argparse.ArgumentParser()
    ap.add_argument("ra")
    ap.add_argument("nest")
    ap.add_argument("sparrow")
    ap.add_argument("--data", default="F:/CODING/first hackathon/ITHackathon/train")
    ap.add_argument("--don", type=int, default=8)
    ap.add_argument("--dung", type=int, default=30)
    ap.add_argument("--ep", type=int, default=60)
    a = ap.parse_args()
    with open(a.ra, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["don", "dung_s", "ep_s", "phu_sau_dung", "phu_lai", "khe_lai", "phu_nest_du_giay", "loi"])
        for f, s in (DO + KIEM)[: a.don]:
            don = tao_don(json.loads((Path(a.data) / f"set_{f:06d}.json").read_text(encoding="utf-8-sig")),
                          {k: int(v) for k, v in (x.split("=") for x in s.split(","))}, "moi_bo")
            d = giai(don, a.dung, 8, 1, None, a.nest)
            try:
                lai, log = ep_tiep(don, d, a.sparrow, a.ep)
                Path(a.ra).with_suffix(f".{f}.log").write_text(log, encoding="utf-8")
                b = kiem_tra(don, lai)
                x = [round(100 * b["density"], 4), round(b["min_gap"], 5)]
                loi = "; ".join(b["errors"][:2])
            except (RuntimeError, KeyError, OSError, subprocess.TimeoutExpired) as e:
                x, loi = ["", ""], f"{type(e).__name__}: {e}"[:300]
            n = giai(don, a.dung + a.ep, 8, 1, None, a.nest)
            w.writerow([f, a.dung, a.ep, round(100 * d["density"], 4), *x, round(100 * n["density"], 4), loi])
            fh.flush()


if __name__ == "__main__":
    main()
