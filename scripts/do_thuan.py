"""Chỉ dùng lõi `nest so-do` xếp thẳng cả tấm, không lặp khối: có xếp được nhiều bộ hơn cai-tien-main không?

Mỗi đề thử n+1 bộ rồi n bộ (n = kết quả của cai-tien-main trong results/cai_tien_main/kq_1000_de.csv), mỗi lần đủ giờ.
so-do được biết trước n nên số đo này là mức có lợi nhất cho nó; không vừa cả n bộ thì ghi n-1.

    python scripts/do_thuan.py DE_TRAIN --tap phat_trien --moi-buoc 2 --bien '{"goc8":"8","tu_do":""}' --ra kq.csv

Sau góc lệch có thể thêm cờ của so-do: "8 --max-dinh 96 --hang 1". Để so các cách dựng theo chiều dài (nhạy hơn đếm bộ nhiều)
thì thêm --chi-dai (bỏ lần thử n bộ) và --phu-toi-da 0.885 (chỉ lấy đề mà n+1 bộ cần phủ không quá mức này, như bước --ca-tam).
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC))
from src.verifier import verify  # noqa: E402


def xep(de: dict[str, Any], n: int, goc: str, giay: float, luong: int) -> tuple[bool, float, str]:
    """Xếp n bộ bằng so-do. Trả (có vừa tấm và hợp lệ không, chiều dài, lỗi)."""
    L, W = float(de.get("L", 6000)), float(de.get("W", 1500))
    nest = GOC / "solver_cpp/bin/nest_avx2"
    nest = nest if nest.exists() else GOC / "solver_cpp/bin/nest"
    with tempfile.TemporaryDirectory() as t:
        vao, ra = Path(t) / "vao.json", Path(t) / "ra.json"
        vao.write_text(json.dumps({"W": W, "huong": "tu_do", "sizes": [{"size": "A", "sets": n, "pieces": de["pieces"]}]}), encoding="utf-8")
        lenh = [str(nest), "so-do", str(vao), str(ra), "--time", str(giay), "--threads", str(luong), "--target", str(L - 0.01), "--quiet"]
        r = subprocess.run(lenh + (["--max-tilt", *goc.split()] if goc else []), capture_output=True, text=True, timeout=giay + 60)
        if not ra.exists():
            return False, -1.0, r.stderr.strip()[-80:].replace(",", " ")
        k = json.loads(ra.read_text(encoding="utf-8"))
    if k["length"] > L:
        return False, k["length"], ""
    sl = {p["id"]: p.get("quantity", 1) for p in de["pieces"]}
    dem: dict[Any, int] = {}
    dat = []
    for p in k["placements"]:
        i = p["piece_id"]
        dem[i] = dem.get(i, 0) + 1
        dat.append({"set_id": (dem[i] - 1) // sl[i] + 1, "piece_id": i, **{x: p[x] for x in ("vertices", "center") if x in p}})
    loi = verify(de, {"placements": dat})["errors"]
    return not loi, k["length"], str(loi[0])[:80].replace(",", " ") if loi else ""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--tap", default="phat_trien")
    ap.add_argument("--moi-buoc", type=int, default=1)
    ap.add_argument("--manh", default="0/1")
    ap.add_argument("--giay", type=float, default=105)
    ap.add_argument("--luong", type=int, default=4)
    ap.add_argument("--bien", required=True, help='JSON {tên: góc lệch tối đa, "" = xoay tự do}')
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--chi-dai", action="store_true")
    ap.add_argument("--phu-toi-da", type=float, default=1.0)
    a = ap.parse_args()
    ds = json.loads((GOC / "benchmarks/de_thi/chia_tap.json").read_text(encoding="utf-8"))[a.tap]
    with (GOC / "results/cai_tien_main/kq_1000_de.csv").open(encoding="utf-8") as f:
        moc = {int(r["de"]): int(r["n"]) for r in csv.DictReader(f) if r["bien"] == "moi"}
    i, m = map(int, a.manh.split("/"))
    with a.ra.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["de", "bien", "n_moc", "n", "dai_them", "giay", "loi"])
        bien = list(json.loads(a.bien).items())
        doc = {x: json.loads((a.thu_muc / f"set_{x:06d}.json").read_text(encoding="utf-8")) for x in sorted(ds)[:: a.moi_buoc]}
        chon = [x for x, de in doc.items()  # lọc trước khi chia để các máy nhận số đề đều nhau
                if (moc[x] + 1) * verify(de, {"placements": []})["set_area"] <= a.phu_toi_da * de.get("L", 6000) * de.get("W", 1500)]
        for q, x in enumerate(chon[i::m]):
            de = doc[x]
            for ten, goc in bien[q % len(bien):] + bien[: q % len(bien)]:  # đổi thứ tự để máy nóng lên không thiên vị bên nào
                t0, n = time.time(), moc[x]
                duoc, dai, loi = xep(de, n + 1, goc, a.giay, a.luong)
                kq = n + 1
                if not duoc and a.chi_dai:
                    kq = n
                elif not duoc:
                    lai, _, loi2 = xep(de, n, goc, a.giay, a.luong)
                    kq, loi = (n if lai else n - 1), loi or loi2
                w.writerow([x, ten, n, kq, round(dai, 1), round(time.time() - t0, 1), loi])
                f.flush()


if __name__ == "__main__":
    main()
