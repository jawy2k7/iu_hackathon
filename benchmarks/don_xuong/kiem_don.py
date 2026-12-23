"""Kiểm độc lập bộ đơn cỡ xưởng và in bảng phân bố. Sai chỗ nào thì thoát mã 1.

    python benchmarks/don_xuong/kiem_don.py /tmp/s/xuong --v11 /tmp/s/dl --giai 10

`--giai N`: giải thử N đơn train ngẫu nhiên bằng `ke_hoach`, mỗi đơn 15 giây, để chắc là giải được.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(GOC))
from ke_hoach.don import LoiDon, doc_don  # noqa: E402


def cat_nhau(a, b, c, d) -> bool:
    """Hai đoạn thẳng ab, cd chạm hoặc cắt nhau."""
    def huong(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) < 1e-9 else (1 if v > 0 else -1)
    o1, o2, o3, o4 = huong(a, b, c), huong(a, b, d), huong(c, d, a), huong(c, d, b)
    if o1 == o2 == 0:  # thẳng hàng: phải chồng nhau mới tính
        return all(min(a[k], b[k]) <= max(c[k], d[k]) and min(c[k], d[k]) <= max(a[k], b[k]) for k in (0, 1))
    return o1 != o2 and o3 != o4


def da_giac_don(v: list) -> bool:
    n = len(v)
    hop = [(min(v[i][0], v[(i + 1) % n][0]), max(v[i][0], v[(i + 1) % n][0])) for i in range(n)]
    for i in range(n):
        for j in range(i + 2, n - (i == 0)):
            if hop[i][0] <= hop[j][1] and hop[j][0] <= hop[i][1] and cat_nhau(v[i], v[(i + 1) % n], v[j], v[(j + 1) % n]):
                return False
    return n >= 3


def dien_tich(v: list) -> float:
    return abs(sum(v[i - 1][0] * v[i][1] - v[i][0] * v[i - 1][1] for i in range(len(v)))) / 2


def chu_ky(v: list) -> str:
    """Mã của một mảnh: dời về gốc, chọn đỉnh đầu chuẩn."""
    x0, y0 = min(x for x, _ in v), min(y for _, y in v)
    q = [(round(x - x0, 2), round(y - y0, 2)) for x, y in v]
    i = q.index(min(q))
    return hashlib.sha1(repr(q[i:] + q[:i]).encode()).hexdigest()


def so_lan_cat_dung_duoc(sl: int, n: int, lop: int, it: int, chan: bool) -> int | None:
    """Dựng thật một cách cắt riêng một cỡ (tối đa `n` bộ, `lop` lớp, ít nhất `it` lớp) và đếm số lần cắt; None nếu không được."""
    if chan:
        lop, it, sl = lop // 2 * 2, it + it % 2, sl + sl % 2
    if sl < it or lop < 2 * it:
        return None
    day, du = divmod(sl, n * lop)
    khoi, le = divmod(du, lop)
    lan = day + (khoi > 0)
    if le >= it:
        return lan + 1
    if not le:
        return lan
    return lan + 2  # bớt một phần của một chồng đầy cho phần lẻ đủ số lớp tối thiểu


def kiem_mot(don: dict[str, Any]) -> list[str]:
    loi = []
    try:
        d = doc_don(don)
    except LoiDon as e:
        return [f"doc_don: {e}"]
    cd = d["cai_dat"]
    D = cd["dai_ban_mm"] - cd["dau_ban_mm"]
    tong = 0
    for s in d["sizes"]:
        for p in s["pieces"]:
            v = p["vertices"]
            if not da_giac_don(v):
                loi.append(f"mảnh {p['id']} tự cắt")
            if max(y for _, y in v) - min(y for _, y in v) > cd["kho_mm"] or max(x for x, _ in v) - min(x for x, _ in v) > D:
                loi.append(f"mảnh {p['id']} không vừa khổ hoặc bàn")
        a = sum(p["quantity"] * dien_tich(p["vertices"]) for p in s["pieces"])
        if a > 0.75 * cd["kho_mm"] * D:
            loi.append(f"cỡ {s['size']}: một bộ quá to so với bàn")
        n = max(1, min(cd["max_bo"], int(0.65 * cd["kho_mm"] * D / a)))
        k = so_lan_cat_dung_duoc(s["sets"], n, cd["max_lop"], cd["min_lop"], cd["lop_chan"])
        if k is None:
            loi.append(f"cỡ {s['size']}: {s['sets']} cái không cắt được với số lớp này")
        else:
            tong += k
    if tong > cd["max_lan_cat"]:
        loi.append(f"cần tới {tong} lần cắt, chỉ cho {cd['max_lan_cat']}")
    return loi


def bang(ten: str, gia_tri: list, moc: list | None = None) -> None:
    """In phân bố: theo khoảng nếu có `moc`, không thì theo từng giá trị."""
    if moc:
        dem = collections.Counter(next((f"≤ {m:g}" for m in moc if x <= m), f"> {moc[-1]:g}") for x in gia_tri)
        khoa = [k for k in [f"≤ {m:g}" for m in moc] + [f"> {moc[-1]:g}"] if k in dem]
    else:
        dem = collections.Counter(gia_tri)
        khoa = sorted(dem)
    print(f"\n{ten}: " + " | ".join(f"{k}: {dem[k]} ({100 * dem[k] / len(gia_tri):.1f}%)" for k in khoa))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--v11", type=Path, help="bộ v1.1, để kiểm đơn mượn rập giữ đúng tập")
    ap.add_argument("--giai", type=int, default=0)
    ap.add_argument("--luong", type=int, default=1)
    a = ap.parse_args()
    man = json.loads((a.thu_muc / "MANIFEST.json").read_text(encoding="utf-8"))
    tap_v11 = {}
    if a.v11:
        import csv
        with (a.v11 / "splits.csv").open(encoding="utf-8") as fh:
            tap_v11 = {x["id"]: x["split"] for x in csv.DictReader(fh)}
    loi: list[str] = []
    dons, o_tap = [], collections.defaultdict(set)
    ten_file = {f.stem for f in (a.thu_muc / "orders").glob("*.json")}
    if ten_file != {m["id"] for m in man["files"]} or len(ten_file) != 1000:
        loi.append(f"số file ({len(ten_file)}) không khớp MANIFEST hoặc không đủ 1.000")
    for m in man["files"]:
        txt = (a.thu_muc / "orders" / f"{m['id']}.json").read_bytes()
        if hashlib.sha256(txt).hexdigest() != m["sha256"]:
            loi.append(f"{m['id']}: sai sha256")
        don = json.loads(txt)
        loi += [f"{m['id']}: {x}" for x in kiem_mot(don)]
        for s in don["rap"]["sizes"]:
            for p in s["pieces"]:
                o_tap[chu_ky(p["vertices"])].add(don["meta"]["split"])
        g = don["meta"]["nguon_rap"]
        if tap_v11 and g.startswith("v1.1:") and tap_v11[g[5:]] != don["meta"]["split"]:
            loi.append(f"{m['id']}: khác tập với đơn gốc {g}")
        dons.append(don)
    trung = sum(len(t) > 1 for t in o_tap.values())
    if trung:
        loi.append(f"{trung} mảnh rập xuất hiện ở hơn một tập")
    muon = collections.Counter(d["meta"]["nguon_rap"] for d in dons if d["meta"]["nguon_rap"].startswith("v1.1"))
    if any(c > 1 for c in muon.values()):
        loi.append("có đơn v1.1 bị mượn hai lần")

    M, C, cd = [d["meta"] for d in dons], [d["co"] for d in dons], [d["cai_dat"] for d in dons]
    print(f"{len(dons)} đơn; mảnh khác nhau: {len(o_tap)}; mảnh ở hơn một tập: {trung}")
    bang("Tập", [m["split"] for m in M])
    if "nhom_lon" in M[0]:
        bang("Nhóm lớn", [m["nhom_lon"] for m in M])
        for t in ("train", "val", "holdout"):
            bang(f"Nhóm lớn ({t})", [m["nhom_lon"] for m in M if m["split"] == t])
    bang("Nhóm", [m["nhom"] for m in M])
    bang("Họ sản phẩm", [m["ho"] for m in M])
    bang("Nguồn rập", [m["nguon_rap"].split(":")[0] for m in M])
    bang("Nhóm vải", [m["nhom_vai"] for m in M])
    bang("Tổng số cái mỗi đơn", [sum(c["so_luong"] for c in x) for x in C], [299, 600, 1200, 2400, 4000, 6000, 12500])
    bang("Số cỡ", [len(x) for x in C])
    bang("Bàn (m)", [c["dai_ban_mm"] / 1000 for c in cd])
    bang("Số lớp tối đa", [c["max_lop"] for c in cd])
    bang("Khổ vải (mm)", [c["kho_mm"] for c in cd], [1300, 1400, 1450, 1500, 1520, 1600, 1700, 1800])
    bang("Số bộ tối đa mỗi sơ đồ", [c["max_bo"] for c in cd])
    bang("Hướng", [c["huong"] for c in cd])
    bang("Thừa đầu bàn (mm)", [c["dau_ban_mm"] for c in cd])
    bang("Lớp chẵn", [c["lop_chan"] for c in cd])
    bang("Lớp tối thiểu", [c["min_lop"] for c in cd])
    bang("Cắt dư %", [c["cat_du"] for c in cd])
    bang("Số lần cắt tối đa", [c["max_lan_cat"] for c in cd], [8, 12, 18, 24, 36, 48, 60])

    if a.giai:
        train = [d for d in dons if d["meta"]["split"] == "train"]
        for d in random.Random(10).sample(train, a.giai):
            with tempfile.TemporaryDirectory() as tam:
                vao = Path(tam) / "don.json"
                vao.write_text(json.dumps({**d, "cai_dat": {**d["cai_dat"], "giay": 15}}), encoding="utf-8")
                r = subprocess.run([sys.executable, "-m", "ke_hoach.chay", str(vao), tam, "--luong", str(a.luong)], cwd=GOC,
                                   capture_output=True, text=True, timeout=120)
                pa = [] if r.returncode else json.loads((Path(tam) / "ket_qua.json").read_text(encoding="utf-8"))["phuong_an"]
            pa = [p for p in pa if p["so_lan_cat"] <= d["cai_dat"]["max_lan_cat"]]
            if not pa:
                loi.append(f"{d['meta']['id']}: giải thử không ra phương án: {r.stderr.strip()[-150:]}")
            p = min(pa, key=lambda p: p["tong_vai_m"] + 8.3333 * p["so_lan_cat"]) if pa else None
            print(f"giải thử {d['meta']['id']} ({d['meta']['nhom']}, {len(d['co'])} cỡ): "
                  + (f"{p['tong_vai_m']:.1f} m, {p['so_lan_cat']}/{d['cai_dat']['max_lan_cat']} lần cắt" if p else "HỎNG"), flush=True)

    print(f"\nLỗi: {len(loi)}")
    for x in loi[:30]:
        print(" ", x)
    sys.exit(bool(loi))


if __name__ == "__main__":
    main()
