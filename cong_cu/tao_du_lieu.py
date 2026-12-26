"""Dựng train/ và test/ theo đúng định dạng đề chung kết (W, order, pieces).

Nguồn:
  1. 896 đơn Train-v1.1 của đội (nhánh du-lieu-train-don-hang, rập sinh bằng công thức).
  2. Biến thể của 11 bộ BTC: đổi số lượng đặt, khổ vải, bỏ bớt cỡ. Rập giữ nguyên.
Chạy: python cong_cu/tao_du_lieu.py <thư mục don/orders của Train-v1.1>
"""
import csv
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES = {1: ["M"], 2: ["M", "L"], 3: ["S", "M", "L"], 4: ["S", "M", "L", "XL"]}
BTC_TEST = {"54304", "PPJ-QJM-002-100CT", "V3207-BLUE"}  # biến thể của ba mã này chỉ nằm ở test/


def area(v):
    return sum(v[i][0] * v[(i + 1) % len(v)][1] - v[(i + 1) % len(v)][0] * v[i][1] for i in range(len(v))) / 2


def cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def simple(v):
    """Đa giác không tự cắt."""
    n = len(v)
    for i in range(n):
        a, b = v[i], v[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = v[j], v[(j + 1) % n]
            if cross(a, b, c) * cross(a, b, d) <= 0 and cross(c, d, a) * cross(c, d, b) <= 0:
                return False
    return True


def polygon(p):
    if "vertices" in p:
        v = [[round(float(x), 3), round(float(y), 3)] for x, y in p["vertices"]]
    else:
        v = [[round(p["radius"] * (1 + math.cos(2 * math.pi * k / 24)), 3), round(p["radius"] * (1 + math.sin(2 * math.pi * k / 24)), 3)] for k in range(24)]
    out = [q for k, q in enumerate(v) if q != v[k - 1]]
    return out if area(out) > 0 else out[::-1]


def fits(W, pieces):
    for p in pieces:
        ys = [y for _, y in p["vertices"]]
        if len(p["vertices"]) < 3 or max(ys) - min(ys) > W or area(p["vertices"]) < 1 or not simple(p["vertices"]):
            return False
    return True


def from_order(d):
    sizes = [s for s in d["sizes"] if s["demand"] > 0]
    if not sizes:
        return None
    start = max(0, (len(sizes) - 4) // 2)
    sizes = sizes[start:start + 4]
    names = NAMES[len(sizes)]
    pieces = [{"id": p["id"], "size": n, "quantity": p["quantity"], "vertices": polygon(p)} for n, s in zip(names, sizes) for p in s["pieces"]]
    out = {"W": d["fabric"]["width_W_mm"], "order": {n: s["demand"] for n, s in zip(names, sizes)}, "pieces": pieces}
    return out if fits(out["W"], pieces) else None


def variant(d, rng):
    out = json.loads(json.dumps(d))
    sizes = [s for s in ("S", "M", "L", "XL") if s in d["order"]]
    if len(sizes) > 2 and rng.random() < 0.25:
        sizes.remove(rng.choice(sizes))
    base = rng.choice([20, 60, 150, 300, 600])
    step = rng.choice([1, 1, 5, 10])
    out["order"] = {s: max(1, round(base * rng.uniform(0.4, 1.3) / step) * step) for s in sizes}
    tallest = max(max(y for _, y in p["vertices"]) - min(y for _, y in p["vertices"]) for p in d["pieces"])
    out["W"] = rng.choice([w for w in (1390, 1450, 1500, 1520, 1600) if w >= tallest])
    out["pieces"] = [p for p in out["pieces"] if p["size"] in sizes]
    return out


def main(src):
    rows = []

    def save(part, name, data, source, family):
        (ROOT / part).mkdir(exist_ok=True)
        (ROOT / part / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        sets = {s: sum(p["quantity"] for p in data["pieces"] if p["size"] == s) for s in data["order"]}
        met = sum(area(p["vertices"]) * p["quantity"] * data["order"][p["size"]] for p in data["pieces"]) / data["W"] / 1000
        rows.append([f"{part}/{name}.json", part, source, family, data["W"], *(data["order"].get(s, 0) for s in ("S", "M", "L", "XL")),
                     max(sets.values()), round(abs(met), 1)])

    skipped = 0
    for f in sorted(Path(src).glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        data = from_order(d)
        if data is None or d["meta"].get("du_kien_khong_giai_duoc"):
            skipped += 1
            continue
        save("test" if d["split"] == "holdout" else "train", f"don_{d['id'][4:]}", data, "Train-v1.1", d["family"])
    rng = random.Random(2026)
    for f in sorted((ROOT / "btc").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for k in range(1, 9):
            save("test" if f.stem in BTC_TEST else "train", f"btc_{f.stem}_{k}", variant(d, rng), "biến thể BTC", f.stem)
    for part, src_name in (("btc", "BTC"), ("kho", "ca khó")):
        for f in sorted((ROOT / part).glob("*.json")):
            save_row = json.loads(f.read_text(encoding="utf-8"))
            sets = {s: sum(p["quantity"] for p in save_row["pieces"] if p["size"] == s) for s in save_row["order"]}
            met = sum(abs(area(p["vertices"])) * p["quantity"] * save_row["order"].get(p["size"], 0) for p in save_row["pieces"]) / save_row["W"] / 1000
            rows.append([f"{part}/{f.name}", part, src_name, f.stem, save_row["W"], *(save_row["order"].get(s, 0) for s in ("S", "M", "L", "XL")), max(sets.values()), round(met, 1)])
    with open(ROOT / "danh_sach.csv", "w", newline="", encoding="utf-8-sig") as h:
        w = csv.writer(h)
        w.writerow(["file", "tap", "nguon", "nhom", "W_mm", "S", "M", "L", "XL", "so_mieng_moi_bo", "vai_net_m"])
        w.writerows(sorted(rows))
    print({p: sum(r[1] == p for r in rows) for p in ("btc", "train", "test", "kho")}, "bỏ qua", skipped)


if __name__ == "__main__":
    main(sys.argv[1])
