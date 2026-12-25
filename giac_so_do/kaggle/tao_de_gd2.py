"""GĐ 2, bước 1 (chạy trên máy, vài giây): sinh đề để đo nest ở chế độ canh sợi.

- 20 tỷ lệ size của rập áo thun mẫu (khổ 1750, dài tối đa 8000): 2 tỷ lệ của kế hoạch GĐ 1,
  4 tỷ lệ 1–3 áo và 14 tỷ lệ 4–6 áo chọn ngẫu nhiên (seed 22).
- 10 đề train (set_000000, set_000100, …, set_000900; khổ 1500 của đề), mỗi đề xếp k bộ sao cho
  sơ đồ dài khoảng 3,5 m. Đây là rập quần; hướng gốc của mảnh được coi là canh sợi.
Ghi: kaggle/gd2/de/<ten>.json và kaggle/gd2/danh_sach.csv (thư mục gd2/ không commit).

Chạy (trong giac_so_do/): uv run python kaggle/tao_de_gd2.py
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from giac.cau_hinh import GOC_REPO, CauHinh  # noqa: E402
from giac.doc_rap import doc_rap  # noqa: E402
from giac.giac import bai_toan  # noqa: E402
from giac.hinh_hoc import dien_tich  # noqa: E402
from giac.rap_mau import tao_rap_mau  # noqa: E402
from giac.ty_le import dien_tich as dt_ty_le, liet_ke_ty_le  # noqa: E402

THU_MUC = Path(__file__).resolve().parent / "gd2"
KE_HOACH_GD1 = [(1, 0, 4, 1), (1, 5, 0, 0)]


def dien_tich_bo(de: dict) -> float:
    """Diện tích một bộ của đề kiểu cuộc thi (đa giác hoặc hình tròn)."""
    return sum(p["quantity"] * (math.pi * p["radius"] ** 2 if "radius" in p else dien_tich(p["vertices"]))
               for p in de["pieces"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--train", type=Path, default=GOC_REPO.parent / "ITHackathon" / "train")
    a = ap.parse_args()
    (THU_MUC / "de").mkdir(parents=True, exist_ok=True)
    cfg = CauHinh()
    with tempfile.TemporaryDirectory() as tmp:
        f = str(Path(tmp) / "rap.dxf")
        tao_rap_mau(f, cfg.sizes)
        rap = doc_rap(f, cfg.sizes)

    rng = random.Random(22)
    ds = liet_ke_ty_le(rap, 0.80, cfg)
    it = [r for r in ds if sum(r) <= 3]
    nhieu = [r for r in ds if sum(r) >= 4 and r not in KE_HOACH_GD1]
    dong = []
    for r in KE_HOACH_GD1 + rng.sample(it, 4) + rng.sample(nhieu, 14):
        ten = "ao_" + "-".join(map(str, r))
        de = bai_toan(rap, r, cfg)
        (THU_MUC / "de" / f"{ten}.json").write_text(json.dumps(de), encoding="utf-8")
        dong.append({"ten": ten, "nguon": "rap_mau", "mo_ta": " ".join(f"{n}{s}" for s, n in zip(cfg.sizes, r) if n),
                     "so_chi_tiet": sum(p["quantity"] for p in de["pieces"]), "W": de["W"],
                     "dien_tich": round(dt_ty_le(rap, r, cfg), 1)})

    for i in range(0, 1000, 100):
        goc = json.loads((a.train / f"set_{i:06d}.json").read_text(encoding="utf-8"))
        a_bo = dien_tich_bo(goc)
        k = max(1, round(3500 * goc["W"] * 0.80 / a_bo))
        de = {"L": 8000, "W": goc["W"], "objective": "min_length", "demands": {"sets": k}, "pieces": goc["pieces"]}
        ten = f"quan_{i:06d}"
        (THU_MUC / "de" / f"{ten}.json").write_text(json.dumps(de), encoding="utf-8")
        dong.append({"ten": ten, "nguon": "train", "mo_ta": f"set_{i:06d} x {k} bộ",
                     "so_chi_tiet": k * sum(p["quantity"] for p in goc["pieces"]), "W": goc["W"],
                     "dien_tich": round(k * a_bo, 1)})

    with (THU_MUC / "danh_sach.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(dong[0]))
        w.writeheader()
        w.writerows(dong)
    print(f"Đã ghi {len(dong)} đề vào {THU_MUC}")
    for d in dong:
        print(f"  {d['ten']:16} {d['mo_ta']:22} {d['so_chi_tiet']:4} chi tiết, khổ {d['W']}")


if __name__ == "__main__":
    main()
