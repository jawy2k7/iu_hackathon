"""Tách đơn Train-v1 thành các đề cuộc thi (một file một size) để chạy thẳng `solver_cpp/bin/nest` hoặc `solve.py`.

Mỗi đề có dạng của đề thi: {"L","W","pieces"}; thêm "objective":"min_length", "demands":{"sets":k} cho `nest --sets k`.

Chạy:  python -m benchmarks.train_v1.xuat_de_thi ket_qua/train_v1 --ra ket_qua/train_v1/de_thi --tap train --k 4
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from benchmarks.train_v1.sinh_train import rap_cat  # noqa: E402


def tach(don: dict, k: int | None = None, L: int = 6000) -> list[tuple[str, dict]]:
    """[(tên file, đề)] cho mọi size của đơn, dùng rập đã bù co. `k`: số bộ cần xếp (None = không ghi demands, đề cuộc thi gốc)."""
    out = []
    for s in don["sizes"]:
        de: dict = {"L": L, "W": don["fabric"]["width_W_mm"], "pieces": rap_cat(don, s)}
        if k:
            de.update({"objective": "min_length", "demands": {"sets": min(k, s["demand"])}, "L": max(L, 20000)})
        out.append((f"{don['id']}_{s['name'].replace('|', '-')}.json", de))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--tap", choices=("train", "val", "holdout", "all"), default="all")
    ap.add_argument("--k", type=int, default=None)
    a = ap.parse_args()
    a.ra.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in sorted((a.thu_muc / "orders").glob("*.json")):
        don = json.loads(f.read_text(encoding="utf-8"))
        if a.tap != "all" and don["split"] != a.tap:
            continue
        for ten, de in tach(don, a.k):
            (a.ra / ten).write_text(json.dumps(de, separators=(",", ":")), encoding="utf-8")
            n += 1
    print(f"Đã ghi {n} đề vào {a.ra}")


if __name__ == "__main__":
    main()
