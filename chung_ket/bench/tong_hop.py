"""Lưu vết số liệu 11 file BTC từ log của lượt `Do BTC`: từng file, hiệu suất gộp theo đề, trung bình các file, tổng vải, chiều dài trung bình một sơ đồ.

python bench/tong_hop.py LOG_DIR --ma COMMIT --luot RUN_ID [--width 1450 --table 8000 --plies 80] [--ghi so_lieu.csv] [--luu DIR]
Tên cách chạy trong bench/btc.txt phải mở đầu bằng chế độ và kết thúc bằng số giây, ví dụ free_60, free_xoay_60, set_way_300.
"""
import argparse
import base64
import csv
import json
import lzma
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.check import check  # noqa: E402
from app.model import parse  # noqa: E402

COT = ["ma", "luot", "cach", "che_do", "giay", "seed", "file", "kho_mm", "ban_mm", "lop_toi_da", "hieu_suat", "tong_vai_m", "so_so_do",
       "so_ban_trai", "dai_tb_so_do_m", "dai_nhat_m", "lop_nhieu_nhat", "hop_le"]


def doc(o) -> list[dict]:
    rows = []
    for log in sorted(o.log.glob("*.txt")):
        for ten, cach, seed, b in re.findall(r"FILE,([\w-]+),(\w+),(\d+),([A-Za-z0-9+/=]+)", log.read_text(encoding="utf-8")):
            data = json.loads((ROOT / "data" / f"{ten}.json").read_text(encoding="utf-8"))
            data["W"] = min(data["W"], o.width or data["W"])
            raw = lzma.decompress(base64.b64decode(b))
            result, mode = json.loads(raw), next(m for m in ("one_way", "set_way", "free") if cach.startswith(m))
            r = check(parse(data, ten), result, mode, o.plies, None, o.table)
            dai = [m["length_mm"] / 1000 for m in r["markers"]]
            trai = [n for m in result["markers"] for n in m["spreads"]]
            rows.append(dict(zip(COT, [o.ma, o.luot, cach, mode, cach.rsplit("_", 1)[1], seed, ten, data["W"], o.table or "", o.plies or "", round(r["efficiency"], 3),
                                       round(r["fabric_mm"] / 1000, 2), len(dai), len(trai), round(sum(dai) / len(dai), 3), round(max(dai), 3), max(trai),
                                       "co" if r["ok"] else "khong"])))
            if o.luu:
                d = o.luu / f"{cach}_s{seed}"
                d.mkdir(parents=True, exist_ok=True)
                (d / f"{ten}.json").write_bytes(raw)
    return rows


def gop(rows: list[dict]) -> float:
    """Hiệu suất chung theo mục 7 của đề: cộng diện tích chi tiết, cộng diện tích vải của mọi bộ dữ liệu rồi mới chia."""
    vai = [float(r["tong_vai_m"]) * float(r["kho_mm"]) for r in rows]
    return sum(v * float(r["hieu_suat"]) for v, r in zip(vai, rows)) / sum(vai)


def bang(rows: list[dict]) -> str:
    """Mỗi cách chạy một dòng cho từng file (trung bình các seed) và dòng trung bình các file."""
    nhom = defaultdict(lambda: defaultdict(list))
    for r in rows:
        nhom[r["cach"]][r["file"]].append(r)
    tb = lambda rs, c: sum(float(r[c]) for r in rs) / len(rs)  # noqa: E731
    out = []
    for cach, files in nhom.items():
        n = {len(v) for v in files.values()}
        out += [f"### {cach} ({min(n)} lần chạy mỗi file)", "",
                "| File | Hiệu suất (%) | Tổng vải (m) | Số sơ đồ | Dài trung bình một sơ đồ (m) | Dài nhất (m) |", "|---|---|---|---|---|---|"]
        ds = [[tb(v, c) for c in ("hieu_suat", "tong_vai_m", "so_so_do", "dai_tb_so_do_m")] + [max(r["dai_nhat_m"] for r in v)] for v in files.values()]
        dong = lambda t, x: f"| {t} | {x[0]:.2f} | {x[1]:.1f} | {x[2]:.1f} | {x[3]:.2f} | {x[4]:.2f} |"  # noqa: E731
        out += [dong(f, x) for f, x in zip(files, ds)]
        k = len(ds)
        out += [dong(f"**Trung bình {k} file**", [sum(x[i] for x in ds) / k for i in range(4)] + [max(x[4] for x in ds)]),
                f"\nHiệu suất gộp theo đề (mục 7): {gop([r for v in files.values() for r in v]):.2f}%.",
                f"Tổng vải cả {k} file: {sum(x[1] for x in ds):.1f} m. Hợp lệ: {sum(r['hop_le'] == 'co' for v in files.values() for r in v)}/{sum(map(len, files.values()))}.\n"]
    return "\n".join(out)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("log", type=Path)
    a.add_argument("--ma", required=True)
    a.add_argument("--luot", required=True)
    a.add_argument("--width", type=float)
    a.add_argument("--table", type=float)
    a.add_argument("--plies", type=int)
    a.add_argument("--ghi", type=Path, help="ghi nối vào file CSV này")
    a.add_argument("--luu", type=Path, help="lưu các file kết quả vào thư mục này")
    o = a.parse_args()
    rows = doc(o)
    if o.ghi:
        moi = not o.ghi.exists()
        with o.ghi.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, COT, delimiter=";")
            if moi:
                w.writeheader()
            w.writerows(rows)
    print(bang(rows))


if __name__ == "__main__":
    main()
