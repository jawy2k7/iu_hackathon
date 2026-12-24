"""Đo chiều dài một khối k bộ khi xếp bằng `nest so-do` (góc lệch tối đa 8 độ), để biết nên chọn k nào.

    python scripts/do_khoi.py DE_TRAIN --tap huan_luyen --moi-buoc 3 --manh 0/20 --ra khoi.csv
Mỗi dòng: đề, k, giây, chiều dài (mm), độ phủ.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]


def xep_khoi(nest: Path, de: dict, k: int, giay: float, luong: int, co: list[str]) -> tuple[float, float]:
    """Chiều dài và độ phủ của khối k bộ; lỗi thì trả (inf, 0)."""
    with tempfile.TemporaryDirectory() as t:
        vao, ra = Path(t) / "v.json", Path(t) / "r.json"
        vao.write_text(json.dumps({"W": de.get("W", 1500), "huong": "tu_do", "sizes": [{"size": "A", "sets": k, "pieces": de["pieces"]}]}))
        subprocess.run([str(nest), "so-do", str(vao), str(ra), "--time", str(giay), "--threads", str(luong), "--quiet",
                        "--max-tilt", "8", *co], capture_output=True, timeout=giay + 60)
        if not ra.exists():
            return float("inf"), 0.0
        q = json.loads(ra.read_text())
        return q["length"], q["density"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--tap", default="huan_luyen")
    ap.add_argument("--moi-buoc", type=int, default=3)
    ap.add_argument("--manh", default="0/1")
    ap.add_argument("--giay", type=float, default=12)
    ap.add_argument("--luong", type=int, default=4)
    ap.add_argument("--ks", default="1,2,3,4,5,6,8")
    ap.add_argument("--dai-max", type=float, default=2600, help="bỏ k có khối ước tính dài hơn mức này (mm)")
    ap.add_argument("--co", default="")
    ap.add_argument("--ra", type=Path, required=True)
    a = ap.parse_args()
    i, m = map(int, a.manh.split("/"))
    ds = json.loads((GOC / "benchmarks/de_thi/chia_tap.json").read_text())[a.tap][:: a.moi_buoc][i::m]
    with a.ra.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["de", "k", "giay", "dai", "phu"])
        for so in ds:
            de = json.loads((a.thu_muc / f"set_{so:06d}.json").read_text())
            dai1 = 0.0
            for k in map(int, a.ks.split(",")):
                if k > 1 and k * dai1 > a.dai_max:
                    break
                dai, phu = xep_khoi(GOC / "solver_cpp/bin/nest", de, k, a.giay, a.luong, a.co.split())
                dai1 = dai1 or dai
                w.writerow([so, k, a.giay, round(dai, 2), round(phu, 5)])
                f.flush()


if __name__ == "__main__":
    main()
