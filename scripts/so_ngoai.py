"""So hai lõi xếp trên đề không do đội tạo: 7 bộ rập ESICUP (chép từ JeroenGar/sparrow, giấy phép MIT).

Cùng đề, khổ vải, thời gian, số luồng, hạt giống và khe. Bài: xếp hết các mảnh vào dải vải ngắn nhất, khe 1 mm.
Chiều dài đo lại từ đỉnh trong file ra; mọi bản xếp đều qua `src/verifier.py`. Khổ vải lấy theo PPJ-Bench v1 của jawy2k7.

    python scripts/so_ngoai.py DE_ESICUP --minh solver_cpp/bin/nest --huy giac/solver_cpp/bin/nest --ra so.csv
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

KHO = {"trousers": 1480.0, "shirts": 1480.0, "swim": 1750.0, "albano": 1480.0, "mao": 1480.0, "marques": 1480.0, "dagli": 1480.0}
KHE = 1.0001
CO_LOI = "--hang 1 --hang-lon 0.12 --hang-phan 0.5".split()  # cờ công cụ ke_hoach đang dùng


def dien_tich(v: list[list[float]]) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(v, v[1:] + v[:1]))) / 2


def doc(tep: Path) -> tuple[float, list[dict[str, Any]]]:
    """Khổ vải và các mảnh, đổi ra mm."""
    d = json.loads(tep.read_text(encoding="utf-8"))
    W = KHO[tep.stem]
    k = W / float(d["strip_height"])
    ra = []
    for it in d["items"]:
        v = [[round(k * float(x), 6), round(k * float(y), 6)] for x, y in it["shape"]["data"]]
        v = [p for i, p in enumerate(v) if p != v[i - 1]]
        ra.append({"id": f"p{int(it['id']):02d}", "quantity": int(it["demand"]), "vertices": v})
    return W, ra


def xep(loi: str, nest: Path, W: float, manh: list[dict[str, Any]], huong: str, giay: float, luong: int, seed: int) -> dict[str, Any]:
    """Một lần xếp. huong: hai_chieu (từng mảnh được quay 180 độ) hoặc mot_chieu."""
    A = sum(p["quantity"] * dien_tich(p["vertices"]) for p in manh)
    de = {"L": max(20000.0, 3 * A / W), "W": W, "objective": "min_length", "demands": {"sets": 1}, "pieces": manh}
    with tempfile.TemporaryDirectory() as tam:
        vao, ra = Path(tam) / "vao.json", Path(tam) / "ra.json"
        chung = ["--time", str(giay), "--threads", str(luong), "--seed", str(seed), "--quiet"]
        if loi == "huy":
            vao.write_text(json.dumps(de), encoding="utf-8")
            lenh = [str(nest), str(vao), str(ra), "--sets", "1", "--grain" if huong == "hai_chieu" else "--one-way", "--gap", str(KHE), *chung]
        else:
            # hai_chieu: mỗi mảnh là một "bộ" riêng nên tự chọn chiều, đúng bằng --grain của lõi kia
            bo = ([{"size": p["id"], "sets": p["quantity"], "pieces": [{**p, "quantity": 1}]} for p in manh] if huong == "hai_chieu"
                  else [{"size": "tat_ca", "sets": 1, "pieces": manh}])
            vao.write_text(json.dumps({"W": W, "huong": "moi_bo" if huong == "hai_chieu" else "mot_chieu", "sizes": bo}), encoding="utf-8")
            lenh = [str(nest), "so-do", str(vao), str(ra), *CO_LOI, *chung]
        t0 = time.monotonic()
        r = subprocess.run(lenh, capture_output=True, text=True, timeout=giay * 2 + 60)
        t = time.monotonic() - t0
        if not ra.exists():
            return {"loi_chay": (r.stderr or "không có file ra").strip()[-150:], "giay_that": round(t, 1)}
        dat = json.loads(ra.read_text(encoding="utf-8"))["placements"]
    dat = [{"set_id": 1, "piece_id": p["piece_id"], "vertices": p["vertices"]} for p in dat]
    sai = verify(de, {"placements": dat})["errors"]
    dai = max(x for p in dat for x, _ in p["vertices"])
    return {"dai_mm": round(dai, 2), "do_phu": round(A / (W * dai), 5), "so_loi": len(sai), "giay_that": round(t, 1), "loi_chay": str(sai[0])[:120] if sai else ""}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--minh", type=Path, required=True)
    ap.add_argument("--huy", type=Path, required=True)
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--giay", type=float, default=60)
    ap.add_argument("--luong", type=int, default=2)
    ap.add_argument("--song-song", type=int, default=2)
    ap.add_argument("--seed", default="1,2,3")
    ap.add_argument("--manh", default="0/1")
    a = ap.parse_args()
    i, n = map(int, a.manh.split("/"))
    viec = [(t, h, s, loi) for s in a.seed.split(",") for t in KHO for h in ("hai_chieu", "mot_chieu") for loi in ("minh", "huy")]
    viec = [v for k, v in enumerate(viec) if k // 2 % n == i]  # hai lõi của cùng một ca luôn ở cùng máy

    def lam(v: tuple[str, str, str, str]) -> dict[str, Any]:
        t, h, s, loi = v
        W, manh = doc(a.thu_muc / f"{t}.json")
        kq = xep(loi, getattr(a, loi).resolve(), W, manh, h, a.giay, a.luong, int(s))
        return {"de": t, "huong": h, "seed": s, "loi": loi, **kq}

    with a.ra.open("w", newline="", encoding="utf-8") as f, ThreadPoolExecutor(a.song_song) as ex:
        w = csv.DictWriter(f, ["de", "huong", "seed", "loi", "dai_mm", "do_phu", "so_loi", "giay_that", "loi_chay"])
        w.writeheader()
        for r in ex.map(lam, viec):
            w.writerow(r)
            f.flush()


if __name__ == "__main__":
    main()
