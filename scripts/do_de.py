"""Đếm số bộ trên đề gốc cuộc thi: nhiều biến thể, cùng đề, cùng máy, chạy lần lượt với mọi luồng.

    python scripts/do_de.py DE_TRAIN --tap huan_luyen --moi-buoc 5 --bien '{"goc":{"GOC":"goc"},"moi":{"NEST_CO":"--khoi moi"}}' --ra kq.csv
Biến thể: GOC = thư mục repo chạy (mặc định repo này), giay, co = cờ thêm của solve.py, còn lại là biến môi trường.
Thêm "co": "--verbose" thì cột moc ghi các mốc của lõi C++: tên@giây:số bộ nhắm tới:% dài hơn tấm (khoi, tam, ep, xong).
Mọi nghiệm qua src/verifier.py của repo này (khe 1 mm); cột goc là độ lệch canh sợi lớn nhất (độ),
cột oan là số cặp mảnh mà trang chấm thử báo oan (src/web_180.py). --luu: giữ lại các nghiệm để kiểm nơi khác.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC))
from src.verifier import verify  # noqa: E402
from src.web_180 import dem_loi  # noqa: E402


def lech_goc(de: dict, kq: dict) -> float:
    """Độ lệch lớn nhất so với 0/90/180/270 độ, đo trên cặp đỉnh xa nhau nhất của mỗi mảnh."""
    cap = {}
    for p in de["pieces"]:
        v = p.get("vertices")
        if v:
            cap[p["id"]] = (v, *max(((i, j) for i in range(len(v)) for j in range(i)), key=lambda t: math.dist(v[t[0]], v[t[1]])))
    lon = 0.0
    for q in kq["placements"]:
        if q["piece_id"] in cap and "vertices" in q:
            a, i, j = cap[q["piece_id"]]
            b = q["vertices"]
            d = math.degrees(math.atan2(b[j][1] - b[i][1], b[j][0] - b[i][0]) - math.atan2(a[j][1] - a[i][1], a[j][0] - a[i][0])) % 90
            lon = max(lon, min(d, 90 - d))
    return lon


def chay(tep: Path, b: dict, giay: float, luong: int, luu: Path | None = None) -> dict:
    """Chạy một biến thể, trả số bộ (0 nếu có lỗi), giờ, góc lệch, lỗi."""
    noi = GOC / b.get("GOC", ".")
    giay = float(b.get("giay", giay))
    env = {**os.environ, **{k: str(v) for k, v in b.items() if k not in ("GOC", "giay", "co")}}
    with tempfile.TemporaryDirectory() as t:
        ra, t0 = Path(t) / "r.json", time.monotonic()
        r = subprocess.run([sys.executable, "solve.py", str(tep), str(ra), "--time", str(giay), "--luong", str(luong), "--ml-oof",
                            *str(b.get("co", "")).split()], cwd=noi, env=env, capture_output=True, text=True, timeout=giay + 120)
        moc = re.search(r"moc:(.*)", r.stderr)
        d = {"giay": round(time.monotonic() - t0, 1), "n": 0, "goc": "", "oan": "", "loi": "", "moc": moc[1].strip() if moc else ""}
        if not ra.exists():
            return {**d, "loi": r.stderr.strip()[-150:].replace("\n", " ")}
        de, kq = json.loads(tep.read_text()), json.loads(ra.read_text())
        if luu:
            luu.parent.mkdir(parents=True, exist_ok=True)
            luu.write_bytes(gzip.compress(ra.read_bytes()))
        sai = verify(de, kq)["errors"]
        if sai:
            return {**d, "loi": str(sai[0])[:150]}
        return {**d, "n": len({p["set_id"] for p in kq["placements"]}), "goc": round(lech_goc(de, kq), 2),
                "oan": dem_loi(de, kq["placements"])}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--tap", default="huan_luyen", help="tên tập trong chia_tap.json, hoặc tat_ca")
    ap.add_argument("--moi-buoc", type=int, default=1)
    ap.add_argument("--manh", default="0/1")
    ap.add_argument("--giay", type=float, default=110)
    ap.add_argument("--luong", type=int, default=4)
    ap.add_argument("--bien", required=True)
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--luu", type=Path, help="thư mục giữ các nghiệm (.json.gz)")
    a = ap.parse_args()
    i, m = map(int, a.manh.split("/"))
    tap = json.loads((GOC / "benchmarks/de_thi/chia_tap.json").read_text())
    ds = sorted(x for v in tap.values() for x in v) if a.tap == "tat_ca" else tap[a.tap]
    bien = json.loads(a.bien)
    with a.ra.open("w", newline="") as f:
        w = csv.DictWriter(f, ["de", "bien", "n", "giay", "goc", "oan", "loi", "moc"])
        w.writeheader()
        for q, so in enumerate(ds[:: a.moi_buoc][i::m]):
            ten = list(bien)
            ten = ten[q % len(ten):] + ten[: q % len(ten)]  # đổi thứ tự để máy nóng lên không thiên vị bên nào
            for t in ten:
                try:
                    d = chay((a.thu_muc / f"set_{so:06d}.json").resolve(), bien[t], a.giay, a.luong,
                             a.luu / f"{t}-{so:06d}.json.gz" if a.luu else None)
                except Exception as e:  # một lượt hỏng không làm dừng cả lượt đo
                    d = {"n": 0, "loi": f"{type(e).__name__}: {str(e)[:120]}"}
                w.writerow({"de": so, "bien": t, **{k: str(v).replace(",", ";") for k, v in d.items()}})
                f.flush()


if __name__ == "__main__":
    main()
