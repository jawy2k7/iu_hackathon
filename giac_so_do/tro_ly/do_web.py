"""Đo chính phần tính của web trên các đề có sẵn: mỗi đề chạy ba chế độ hướng, nhiều hạt giống, ngắn và dài.

    uv run python -m tro_ly.do_web --ra tro_ly/so_do_web.csv
Gọi đúng hàm mà nút "Chạy chia đơn & giác" gọi. Mỗi lượt in một dòng `DO ...` và ghi ngay vào file.
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from web import app as web_app

COT = ["de", "huong", "seed", "giay_moi_so_do", "so_lan", "san_pham", "tong_vai_m", "hieu_suat_pct", "so_ban", "so_so_do", "hop_le", "dung_so_luong", "khe_nho_nhat_mm", "giay_chay"]
HUONG = ("mot_chieu", "moi_bo", "tu_do")
# (hạt giống, giây mỗi sơ đồ, số lượt tính): dòng đầu là mức điền sẵn trên trang
LUOT = [(1, 6, 18), (2, 6, 18), (3, 6, 18), (1, 15, 18)]


def chay(tep: Path, huong: str, seed: int, giay: float, lan: int) -> tuple[dict[str, Any], Any]:
    """Một lượt tính như người dùng bấm nút trên trang. Trả về (dòng kết quả, phiên làm việc)."""
    t = time.monotonic()
    phien, erp, *_ = web_app._xu_ly_chay_ke_hoach({"de": json.loads(tep.read_text()), "ten_file": tep.name, "huong": huong, "seed": seed, "giay_moi_so_do": giay, "so_lan_giac": lan,
                                                   "song_song_so_do": 2, "luong": 8, "dung_uoc_tinh_thong_minh": True})
    return dict(zip(COT, (tep.stem, huong, seed, giay, lan, erp["tong_ao_dat"], round(erp["tong_vai_m"], 3), erp["hieu_suat_tb_pct"], erp["so_ban"], len(erp["so_do"]), int(erp["hop_le"]),
                          int(all(v["du"] == 0 for v in erp["chi_tiet_size"].values())), erp["min_gap_mm"], round(time.monotonic() - t, 1)))), phien


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--song-song", type=int, default=1, help="số lượt chạy cùng lúc; mỗi lượt dùng 8 luồng như web")
    a = ap.parse_args()
    viec = [(tep, h, *l) for l in LUOT for tep in sorted(web_app.DE_CO_SAN_DIR.glob("*.json")) for h in HUONG]
    with a.ra.open("w", newline="") as f, ThreadPoolExecutor(a.song_song) as tho:
        ghi = csv.DictWriter(f, COT)
        ghi.writeheader()

        def lam(v: tuple[Any, ...]) -> dict[str, Any]:
            try:
                return chay(*v)[0]
            except Exception as e:  # một lượt hỏng không làm mất các lượt khác, nhưng phải thấy được
                return dict.fromkeys(COT, "") | dict(zip(COT, (v[0].stem, *v[1:]))) | {"hop_le": 0, "khe_nho_nhat_mm": str(e)[:60]}
        for d in tho.map(lam, viec):
            ghi.writerow(d)
            f.flush()
            print("DO", ";".join(str(x) for x in d.values()), flush=True)
    print("DO XONG", flush=True)


if __name__ == "__main__":
    main()
