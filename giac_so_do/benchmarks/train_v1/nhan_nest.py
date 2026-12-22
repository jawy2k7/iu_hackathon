"""Chạy lõi C++ `nest` trên các đơn Train-v1 để lấy NHÃN thật (chiều dài sơ đồ ngắn nhất, độ phủ) cho học/hiệu chỉnh.

Với mỗi đơn chọn size có nhiều bộ nhất, k = min(maxN, demand, --k-toi-da) bộ; chạy 2 lần:
  - đúng chế độ xoay của đơn (all_one_way -> --one-way, per_set_one_way -> --grain (0/180), free -> không cờ);
  - xoay tự do (đối chứng) để đo "giá của ràng buộc góc".
Ghi nối tiếp vào CSV (chạy lại được, bỏ qua dòng đã có).

Lưu ý: `nest` hiện chưa có chế độ "mỗi bộ một chiều" thật sự (cả bộ cùng 0° hoặc cùng 180°); `--grain` cho từng mảnh 0/180
nên nhãn của per_set_one_way là cận trên lạc quan. Cột `co_nest` ghi rõ cờ đã dùng.

Chạy:  python -m benchmarks.train_v1.nhan_nest ket_qua/train_v1 --ra ket_qua/train_v1/labels.csv --giay 6 --song-song 4 --so-don 300
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
NEST = GOC.parent / "solver_cpp" / "bin" / "nest"
COT = ["id", "split", "family", "mode", "size", "k", "co_nest", "gap", "giay", "status", "length_mm", "eff", "area_set_mm2", "W"]
CO = {"all_one_way": ["--one-way"], "per_set_one_way": ["--grain"], "free": []}


def mot_lan(arg: tuple) -> dict:
    thu_muc, id_, giay, gap = arg
    don = json.loads((Path(thu_muc) / "orders" / f"{id_}.json").read_text(encoding="utf-8"))
    s = max(don["sizes"], key=lambda z: z["demand"])
    cn = don["constraints"]
    k = min(s["demand"], cn["max_sets_per_marker"] or 99, 4)
    W = don["fabric"]["width_W_mm"]
    de = {"L": 20000, "W": W, "objective": "min_length", "demands": {"sets": k}, "pieces": s["pieces"]}
    ket_qua = []
    for ten, co in (("dung_che_do", CO[cn["rotation_mode"]]), ("tu_do", [])):
        if ten == "tu_do" and cn["rotation_mode"] == "free":
            continue
        with tempfile.TemporaryDirectory() as tmp:
            vao, ra, bc = (Path(tmp) / t for t in ("de.json", "ra.json", "bc.json"))
            vao.write_text(json.dumps(de), encoding="utf-8")
            try:
                kq = subprocess.run([str(NEST), str(vao), str(ra), "--sets", str(k), *co, "--gap", str(gap), "--time", str(giay),
                                     "--threads", "1", "--seed", "1", "--quiet", "--report", str(bc)],
                                    capture_output=True, text=True, timeout=giay + 90)
                rep = json.loads(bc.read_text(encoding="utf-8")) if bc.exists() else {}
                status = rep.get("status", f"rc{kq.returncode}")
                dai = None
                if status == "ok" and ra.exists():
                    pl = json.loads(ra.read_text(encoding="utf-8"))["placements"]
                    dai = max(x for p in pl for x, _ in p.get("vertices", [])) if pl else None
            except subprocess.TimeoutExpired:
                status, dai = "timeout", None
        a = s["area_per_set_mm2"]
        ket_qua.append({"id": id_, "split": don["split"], "family": don["family"], "mode": ten + ":" + cn["rotation_mode"], "size": s["name"],
                        "k": k, "co_nest": " ".join(co) or "-", "gap": gap, "giay": giay, "status": status,
                        "length_mm": "" if dai is None else round(dai, 3), "eff": "" if not dai else round(k * a / (dai * W), 4),
                        "area_set_mm2": a, "W": W})
    return {"rows": ket_qua}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--giay", type=float, default=6.0)
    ap.add_argument("--gap", type=float, default=1.0005)
    ap.add_argument("--song-song", type=int, default=4)
    ap.add_argument("--so-don", type=int, default=300)
    ap.add_argument("--bo-qua", default="bien", help="họ bỏ qua (mặc định bỏ họ biên: nhiều ca không giải được)")
    a = ap.parse_args()
    if not NEST.exists():
        sys.exit(f"Chưa có {NEST}. Chạy: sh solver_cpp/build.sh")
    man = json.loads((a.thu_muc / "MANIFEST.json").read_text(encoding="utf-8"))["files"]
    xong = set()
    if a.ra.exists():
        xong = {r["id"] for r in csv.DictReader(a.ra.open(encoding="utf-8"))}
    ds = [m["id"] for m in man if m["family"] not in a.bo_qua.split(",") and m["id"] not in xong][:a.so_don]
    moi = not a.ra.exists()
    with a.ra.open("a", newline="", encoding="utf-8") as fh, ProcessPoolExecutor(a.song_song) as ex:
        w = csv.DictWriter(fh, fieldnames=COT)
        if moi:
            w.writeheader()
        for kq in ex.map(mot_lan, [(str(a.thu_muc), i, a.giay, a.gap) for i in ds]):
            w.writerows(kq["rows"])
            fh.flush()
    print(f"Đã ghi nhãn cho {len(ds)} đơn vào {a.ra}")


if __name__ == "__main__":
    main()
