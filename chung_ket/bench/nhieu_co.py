"""Sinh đơn nhiều cỡ để đo. DỮ LIỆU TỰ TẠO, không phải của BTC: rập nội suy, ngoại suy tuyến tính từ rập S..XL trong data/.

Chạy: python bench/nhieu_co.py 228 --so 16 --kho 1422.4 --ra don.json     (hoặc --nhan XS,S,M,L,XL,XXL)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHU = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "3XL", "4XL", "5XL", "6XL", "7XL"]
SO = [str(x) for x in (26, 27, 28, 29, 30, 31, 32, 33, 34, 36, 38, 40, 42, 44, 46, 48)]
BASE = ("S", "M", "L", "XL")


def _box(v: list) -> tuple[float, float]:
    xs, ys = [p[0] for p in v], [p[1] for p in v]
    return max(xs) - min(xs), max(ys) - min(ys)


def gen(style: str, labels: list[str], W: float | None = None, total: int | None = None) -> dict:
    """Đơn tự tạo: labels xếp từ nhỏ tới lớn, cỡ giữa đặt nhiều hơn cỡ hai đầu, tổng số xấp xỉ `total`."""
    d = json.loads((ROOT / f"data/{style}.json").read_text(encoding="utf-8"))
    piece = {(p["id"], p["size"]): p for p in d["pieces"]}
    ids = [p["id"] for p in d["pieces"] if p["size"] == "M"]
    assert all((i, s) in piece for i in ids for s in BASE), "file gốc thiếu chi tiết ở một cỡ"
    n = len(labels)
    qs = [1 + min(i, n - 1 - i) for i in range(n)]
    total = total or sum(d["order"].values())
    order = {x: max(1, round(total * q / sum(qs) / 5) * 5) for x, q in zip(labels, qs)}
    out = []
    for i, label in enumerate(labels):
        t = -1 + 5 * i / (n - 1) if n > 1 else 1  # bậc cỡ: từ nhỏ hơn S một bậc tới lớn hơn XL một bậc (M là 1)
        for name in ids:
            mid = piece[name, "M"]
            (sw, sh), (mw, mh), (xw, xh) = (_box(piece[name, s]["vertices"]) for s in ("S", "M", "XL"))
            kx, ky = 1 + (t - 1) * (xw - sw) / 3 / mw, 1 + (t - 1) * (xh - sh) / 3 / mh
            out.append({"id": name, "size": label, "quantity": mid["quantity"],
                        "vertices": [[round(x * kx, 3), round(y * ky, 3)] for x, y in mid["vertices"]]})
    return {"W": W or d["W"], "order": order, "pieces": out}


def main():
    a = argparse.ArgumentParser(description="Sinh đơn nhiều cỡ (dữ liệu tự tạo).")
    a.add_argument("ma", help="mã hàng trong data/, ví dụ 228")
    a.add_argument("--so", type=int, default=16, help="số cỡ số lấy từ danh sách 26..48")
    a.add_argument("--nhan", help="danh sách nhãn cỡ, cách nhau dấu phẩy, từ nhỏ tới lớn")
    a.add_argument("--kho", type=float, help="khổ vải mm, bỏ trống thì theo file gốc")
    a.add_argument("--tong", type=int, help="tổng số sản phẩm")
    a.add_argument("--ra", required=True, help="file JSON ghi ra")
    x = a.parse_args()
    labels = x.nhan.split(",") if x.nhan else SO[: x.so]
    Path(x.ra).write_text(json.dumps(gen(x.ma, labels, x.kho, x.tong)), encoding="utf-8")


if __name__ == "__main__":
    main()
