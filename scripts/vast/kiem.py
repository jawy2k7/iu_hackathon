"""Kiểm lại ở máy mình các bản vẽ mà máy thuê in ra log, không tin số máy thuê tự báo.

Dùng: python3 scripts/vast/kiem.py <log> <thư mục đơn có <id>_<chế độ>.json> <thư mục ra>
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.do_luong import mo_goi  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402


def main() -> int:
    """Ghi từng bản vẽ và kiem.csv; trả về 1 nếu có bản không hợp lệ."""
    log, don, ra = map(Path, sys.argv[1:4])
    ra.mkdir(parents=True, exist_ok=True)
    dong = []
    for d in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if not d.startswith("BANVE "):
            continue
        _, ten, h, c, hat, goi = d.split(" ")
        o = json.loads((don / f"{ten}_{h}.json").read_text(encoding="utf-8"))
        kq = mo_goi(o, goi)
        k = kiem_tra(o, kq)
        (ra / f"{ten}_{h}_{c}_{hat}.json").write_text(json.dumps(kq), encoding="utf-8")
        dong.append({"don": ten, "huong": h, "so_bo": sum(z["sets"] for z in o["sizes"]), "so_manh": len(kq["placements"]), "luong": c, "hat_giong": hat,
                     "dai_mm": round(k["length"], 3), "do_phu": round(100 * k["density"], 3), "khe_mm": round(k["min_gap"], 5), "loi": "; ".join(k["errors"][:2])})
        print(*dong[-1].values())
    if not dong:
        sys.exit("log không có bản vẽ nào")
    with open(ra / "kiem.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(dong[0]))
        w.writeheader()
        w.writerows(dong)
    return int(any(r["loi"] for r in dong))


if __name__ == "__main__":
    raise SystemExit(main())
