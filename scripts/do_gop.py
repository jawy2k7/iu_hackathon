"""Đo lợi ích cắt chung các đơn nhỏ: mỗi ca là 2 đến 4 đơn, mỗi đơn một mẫu quần của đề train, 3 cỡ, mỗi cỡ 5-60 cái.

Rập lấy từ đề gốc, cỡ S và L phóng theo tỉ lệ ước lượng. Số lượng do máy bốc (hạt giống cố định), không phải số của xưởng.
Hai bên cùng tổng thời gian. Chi phí = mét vải + 8,33 m mỗi lần cắt; ghi cả tổng số lớp phải trải.

    python scripts/do_gop.py DE_TRAIN --ra gop.csv --so-ca 60 --giay 60 --manh 0/20
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import tempfile
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC))
from ke_hoach.don import LoiDon  # noqa: E402
from ke_hoach.gop import so_gop  # noqa: E402

GIA_CAT = 8.3333


def cac_ca(so_ca: int, hat: int = 2412) -> list[dict[str, Any]]:
    r = random.Random(hat)
    return [{"ca": i, "don": [(k, [r.randint(5, 60) for _ in range(3)]) for k in r.sample(range(1000), 2 + i % 3)]} for i in range(so_ca)]


def don(thu_muc: Path, k: int, sl: list[int]) -> dict[str, Any]:
    p = json.loads((thu_muc / f"set_{k:06d}.json").read_text(encoding="utf-8-sig"))["pieces"]
    p = [{a: b for a, b in m.items() if a in ("id", "quantity", "vertices", "radius")} for m in p]
    return {"ten": f"Đơn {k}", "rap": {"pieces": p}, "co": [{"ten": t, "so_luong": n} for t, n in zip("SML", sl)],
            "cai_dat": {"max_lan_cat": None, "gia_cat_m": GIA_CAT}}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--so-ca", type=int, default=60)
    ap.add_argument("--giay", type=float, default=60)
    ap.add_argument("--luong", type=int, default=4)
    ap.add_argument("--manh", default="0/1")
    a = ap.parse_args()
    i, n = map(int, a.manh.split("/"))
    with a.ra.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["ca", "so_don", "so_cai", "vai_rieng", "cat_rieng", "cp_rieng", "vai_ghep", "cat_ghep", "cp_ghep", "loi"])
        w.writeheader()
        for c in cac_ca(a.so_ca)[i::n]:
            d = {"ca": c["ca"], "so_don": len(c["don"]), "so_cai": sum(sum(q) for _, q in c["don"])}
            try:
                with tempfile.TemporaryDirectory() as t:
                    k = so_gop([don(a.thu_muc, m, q) for m, q in c["don"]], Path(t), a.giay, a.luong)
                for b in ("rieng", "ghep"):
                    d.update({f"vai_{b}": round(k[b]["vai_m"], 2), f"cat_{b}": k[b]["so_lan_cat"], f"cp_{b}": round(k[b]["chi_phi"], 2)})
            except LoiDon as e:
                d["loi"] = str(e)[:100]
            w.writerow(d)
            f.flush()


if __name__ == "__main__":
    main()
