"""Đối chứng với sparrow (mã mở, MIT) để ước lượng trần độ phủ.

A = bộ giải của ta trên bài chuẩn quốc tế (so với số công bố, 20 phút x 3 luồng).
B = sparrow và ta trên cùng đơn moi_bo của ta, khe 1 mm, cùng số luồng và thời gian, kiểm bằng kiem_tra.
python doi_chung.py <thư mục tạm> A|B|C <nest> [giây]     (C: thử nhanh cả hai đường, vài giây)
"""
import json
import math
import subprocess
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from scripts.do_so_do import DO  # noqa: E402
from scripts.tao_don import tao_don  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402

TAM, CHE_DO, NEST = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
GIAY = int(sys.argv[4]) if len(sys.argv) > 4 else 450
SPARROW = "F:/CODING/first hackathon/spike/sparrow/target/release/sparrow.exe"
TRAIN = Path("F:/CODING/first hackathon/ITHackathon/train")
TAM.mkdir(parents=True, exist_ok=True)


def ta(don, ten, giay, seed, gap):
    vao, ra = TAM / f"{ten}.don.json", TAM / f"{ten}.ta{seed}.json"
    vao.write_text(json.dumps(don), encoding="utf-8")
    p = subprocess.run([NEST, "so-do", str(vao), str(ra), "--time", str(giay), "--threads", "8", "--seed", str(seed)],
                       capture_output=True, text=True, encoding="utf-8", timeout=giay + 90)
    if p.returncode:
        return f"LOI {p.stderr[-200:]}"
    k = kiem_tra(don, json.loads(ra.read_text(encoding="utf-8")), gap)
    (TAM / f"{ten}.ta{seed}.log").write_text(p.stderr, encoding="utf-8")
    return f"{100 * k['density']:.3f}% dai {k['length']:.1f} hop le {k['valid']} {k['errors'][:1]}"


def sparrow(don, ten, giay, seed):
    """moi_bo: chốt trước nửa số bộ xuôi, nửa ngược (một nghiệm con hợp lệ của moi_bo)."""
    items, tra = [], []
    le = True
    for c in don["sizes"]:
        xuoi = c["sets"] // 2 + (1 if c["sets"] % 2 and le else 0)
        le = le != bool(c["sets"] % 2)
        for goc, bo in ((0, range(1, xuoi + 1)), (180, range(xuoi + 1, c["sets"] + 1))):
            for m in c["pieces"]:
                if bo:
                    items.append({"id": len(items), "demand": len(bo) * m["quantity"],
                                  "orientation": {"rotation": {"mode": "discrete", "angles": [goc]}},
                                  "shape": {"type": "simple_polygon", "data": m["vertices"]}})
                    tra.append((c["size"], m, [b for b in bo for _ in range(m["quantity"])]))
    (TAM / f"{ten}.sp.json").write_text(json.dumps(
        {"name": ten, "min_item_separation": 1.01, "strip_height": don["W"], "items": items}), encoding="utf-8")
    p = subprocess.run([SPARROW, "-i", f"{ten}.sp.json", "-t", str(giay), "--workers", "8", "-s", str(seed)],
                       cwd=TAM, capture_output=True, text=True, encoding="utf-8", timeout=giay + 300)
    f = TAM / "output" / f"final_{ten}.json"
    if p.returncode or not f.exists():
        return f"LOI {p.returncode} {(p.stderr + p.stdout)[-300:]}"
    sol = json.loads(f.read_text(encoding="utf-8"))["solution"]
    pl = []
    for it in sol["layout"]["placed_items"]:
        size, m, bo = tra[it["item_id"]]
        r, (tx, ty) = math.radians(it["transformation"]["rotation"]), it["transformation"]["translation"]
        cs, sn = round(math.cos(r)), round(math.sin(r))
        pl.append({"size": size, "set_id": bo.pop(), "piece_id": m["id"],
                   "vertices": [[cs * x - sn * y + tx, sn * x + cs * y + ty] for x, y in m["vertices"]]})
    x0 = min(x for q in pl for x, _ in q["vertices"])
    pl = [{**q, "vertices": [[x - x0, y] for x, y in q["vertices"]]} for q in pl]
    (TAM / f"{ten}.sp_ra.json").write_text(json.dumps({"placements": pl}), encoding="utf-8")
    k = kiem_tra(don, {"placements": pl})
    return f"{100 * k['density']:.3f}% dai {k['length']:.1f} hop le {k['valid']} {k['errors'][:1]}"


def chuan(ten):
    d = json.loads((Path(__file__).parent / "esicup" / f"{ten}.json").read_text(encoding="utf-8"))
    tl = 1500 / d["strip_height"]
    ps = [{"id": str(i["id"]), "quantity": i["demand"], "vertices": [[x * tl, y * tl] for x, y in i["shape"]["data"]]}
          for i in d["items"]]
    for q in ps:  # bỏ đỉnh cuối trùng đỉnh đầu
        if q["vertices"][0] == q["vertices"][-1]:
            q["vertices"].pop()
    return {"W": 1500, "huong": "manh_180", "sizes": [{"size": "M", "sets": 1, "pieces": ps}]}


def don_do(i):
    f, s = DO[i]
    de = json.loads((TRAIN / f"set_{f:06d}.json").read_text(encoding="utf-8-sig"))
    return f, tao_don(de, {k: int(v) for k, v in (x.split("=") for x in s.split(","))}, "moi_bo")


if CHE_DO == "C":
    print("chuan", ta(chuan("trousers"), "trousers", GIAY, 1, 0.004), flush=True)
    print("sparrow", sparrow(don_do(6)[1], "d450", GIAY, 1), flush=True)
elif CHE_DO == "A":
    for ten, cb in (("trousers", "91,79 (tot nhat 92,29)"), ("shirts", "89,66"), ("swim", "78,26")):
        for sd in (1, 2):
            print(ten, "seed", sd, "ta:", ta(chuan(ten), ten, GIAY, sd, 0.004), "| sparrow cong bo:", cb, flush=True)
elif CHE_DO == "B":
    for i in (0, 2, 4, 6):
        f, don = don_do(i)
        print(f, "sparrow:", sparrow(don, f"d{f}", GIAY, 1), flush=True)
        print(f, "ta     :", ta(don, f"d{f}", GIAY, 1, 1.0), flush=True)
