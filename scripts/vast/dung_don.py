"""Dựng lại các đơn kiểm tra Train-v1.1 (quần của BTC) từ repo công khai, mỗi đơn hai chế độ.

Cần numpy, shapely. Dùng: python3 dung_don.py <thư mục orders> <giac_so_do của nhánh so-hai-ban> <thư mục ra> <3 số cuối của id>...
"""
import json
import sys
from pathlib import Path


def main() -> None:
    """Ghi <id>_<chế độ>.json, bộ mỗi cỡ chọn theo cùng cách với scripts/do_phu.py (dài khoảng 5 m, tối đa 400 mảnh)."""
    orders, giac, ra, *chon = sys.argv[1:]
    sys.path[:0] = [giac, str(Path(__file__).resolve().parent.parent)]
    import do_phu
    from benchmarks.train_v1.do_chuan import dung_duoc
    from benchmarks.train_v1.sinh_train import rap_cat

    for d in do_phu.cac_don(orders, "val", "btc", dung_duoc):
        if d["id"][-3:] not in chon:
            continue
        W, co = do_phu.so_do(d, rap_cat, 5000, 400)
        for h in ("mot_chieu", "moi_bo"):
            don = {"W": W, "huong": h, "sizes": [{"size": n, "sets": k, "pieces": p} for n, k, p in co]}
            Path(ra, f"{d['id'][-3:]}_{h}.json").write_text(json.dumps(don))


if __name__ == "__main__":
    main()
