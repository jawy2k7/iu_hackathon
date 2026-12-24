"""Đề gốc cuộc thi (tấm 6000 x 1500, đếm số bộ): bản main của Huy so với "main + so-do", cùng máy, cùng tổng thời gian, cùng số luồng.

- huy: `solve.py` của nhánh main, chạy hết giờ.
- ghep: `solve.py` của main trong `--dau` giây, rồi `nest so-do` của nhánh này thử xếp thêm một bộ trong thời gian còn lại
  (nửa số luồng xoay 0/180 từng mảnh, nửa số luồng xoay tự do). Không thêm được thì giữ nghiệm của main.
Mọi nghiệm qua `src/verifier.py` với khe 1 mm. Phần thêm bộ của `ghep` là của lõi so-do, phần đầu vẫn là công của main.

    python scripts/so_thi.py DE_TRAIN --huy ../main --ds danh_sach.txt --ra so_thi.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC))
from src.verifier import verify  # noqa: E402

CO_LOI = "--hang 1 --hang-lon 0.12 --hang-phan 0.5".split()


def so_bo_dung(de: dict[str, Any], kq: dict[str, Any]) -> tuple[int, str]:
    """Số bộ của nghiệm; 0 nếu có lỗi bất kỳ."""
    sai = verify(de, kq)["errors"]
    return (0, str(sai[0])[:120]) if sai else (len({p["set_id"] for p in kq["placements"]}), "")


def chay_main(huy: Path, tep: Path, ra: Path, giay: float, luong: int) -> dict[str, Any]:
    r = subprocess.run([sys.executable, "solve.py", str(tep), str(ra), "--time", str(giay), "--luong", str(luong), "--ml-oof"],
                       cwd=huy, capture_output=True, text=True, timeout=giay + 90)
    if not ra.exists():
        raise RuntimeError(r.stderr.strip()[-200:])
    return json.loads(ra.read_text(encoding="utf-8"))


def them_bo(nest: Path, de: dict[str, Any], n: int, giay: float, luong: int, tam: Path) -> tuple[dict[str, Any] | None, str, float]:
    """Thử xếp n bộ vào tấm bằng so-do. Trả nghiệm (hoặc None), cách nào được, và chiều dài ngắn nhất đạt tới."""
    L, W = float(de.get("L", 6000)), float(de.get("W", 1500))

    def mot(cach: str) -> tuple[float, str, dict[str, Any] | None]:
        if cach == "tu_do":
            d = {"W": W, "huong": "tu_do", "sizes": [{"size": "A", "sets": n, "pieces": de["pieces"]}]}
        else:
            d = {"W": W, "huong": "moi_bo", "sizes": [{"size": str(p["id"]), "sets": n * p.get("quantity", 1), "pieces": [{**p, "quantity": 1}]}
                                                       for p in de["pieces"]]}
        vao, ra = tam / f"{cach}{n}.json", tam / f"{cach}{n}.ra.json"
        vao.write_text(json.dumps(d), encoding="utf-8")
        subprocess.run([str(nest), "so-do", str(vao), str(ra), "--time", f"{giay:.1f}", "--threads", str(max(1, luong // 2)), "--target", str(L - 0.01),
                        "--quiet", *(CO_LOI if cach != "tu_do" else [])], capture_output=True, timeout=giay + 60)
        if not ra.exists():
            return float("inf"), cach, None
        k = json.loads(ra.read_text(encoding="utf-8"))
        return k["length"], cach, k

    with ThreadPoolExecutor(2) as ex:
        ds = list(ex.map(mot, ("hai_chieu", "tu_do")))
    dai, cach, k = min(ds, key=lambda x: x[0])
    if k is None or dai > L:
        return None, cach, dai
    sl = {p["id"]: p.get("quantity", 1) for p in de["pieces"]}
    dat, dem = [], {}
    for p in k["placements"]:
        i = p["piece_id"]
        dem[i] = dem.get(i, 0) + 1
        dat.append({"set_id": (dem[i] - 1) // sl[i] + 1, "piece_id": i, **{x: p[x] for x in ("vertices", "center") if x in p}})
    return {"placements": dat}, cach, dai


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--huy", type=Path, required=True, help="thư mục nhánh main đã dựng lõi")
    ap.add_argument("--ds", type=Path, required=True, help="mỗi dòng một tên đề, ví dụ set_000012")
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--giay", type=float, default=110)
    ap.add_argument("--dau", type=float, default=45)
    ap.add_argument("--luong", type=int, default=4)
    ap.add_argument("--manh", default="0/1")
    a = ap.parse_args()
    i, m = map(int, a.manh.split("/"))
    huy, nest = a.huy.resolve(), GOC / "solver_cpp" / "bin" / "nest"
    cot = ["de", "n_huy", "giay_huy", "n_dau", "n_ghep", "giay_ghep", "cach", "dai_thu", "loi"]
    with a.ra.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cot)
        w.writeheader()
        for ten in a.ds.read_text().split()[i::m]:
            tep = (a.thu_muc / f"{ten}.json").resolve()
            de, d = json.loads(tep.read_text(encoding="utf-8")), {"de": ten, "loi": ""}
            with tempfile.TemporaryDirectory() as t:
                tam = Path(t)
                try:
                    t0 = time.monotonic()
                    d["n_huy"], sai = so_bo_dung(de, chay_main(huy, tep, tam / "huy.json", a.giay, a.luong))
                    d["giay_huy"], d["loi"] = round(time.monotonic() - t0, 1), sai
                    t0 = time.monotonic()
                    d["n_dau"], sai = so_bo_dung(de, chay_main(huy, tep, tam / "dau.json", a.dau, a.luong))
                    n = d["n_dau"]
                    while (con := a.giay - (time.monotonic() - t0) - 3) > 8:
                        kq, cach, dai = them_bo(nest, de, n + 1, con, a.luong, tam)
                        d["cach"], d["dai_thu"] = cach, round(dai, 1)
                        if kq is None:
                            break
                        moi, sai = so_bo_dung(de, kq)
                        if moi != n + 1:
                            d["loi"] += f" so-do sai: {sai}"
                            break
                        n = moi
                    d["n_ghep"], d["giay_ghep"] = n, round(time.monotonic() - t0, 1)
                except Exception as e:  # một đề hỏng không làm dừng cả lượt đo
                    d["loi"] += f" {type(e).__name__}: {str(e)[:150]}"
            w.writerow(d)
            f.flush()


if __name__ == "__main__":
    main()
