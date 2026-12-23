"""Đo `ke_hoach` trên bộ đơn Train-v1.1, nhiều cấu hình trên cùng một máy để so từng cặp.

Bộ đơn và cách quy đổi lấy từ nhánh so-hai-ban (`--repo-do`, thư mục giac_so_do), nên đề bài giống hệt lần so hai bản.
Chi phí = mét vải + 8,333 m cho mỗi lần cắt; cot `chi_phi_1m` tính 1 m mỗi lần cắt, lấy từ cùng lần chạy.

    python scripts/do_don_lon.py DU_LIEU --repo-do ../do/giac_so_do --ra kq.csv --tap train --manh 0/20 \
        --bien '{"moi60": {"giay": 60}, "moi285": {"giay": 300}}'

Mỗi biến là phần cài đặt ghi đè lên đơn; khóa bắt đầu bằng KH_ là biến môi trường (dùng khi thử nghiệm thuật toán).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[1]
M_MOI_LAN_CAT = 500_000 / 60_000
COT = ["id", "split", "nhom", "che_do", "bien", "giay_that", "tong_vai_m", "so_lan_cat", "chi_phi", "chi_phi_1m", "do_phu", "loi"]


def don_cua(bai: dict[str, Any], them: dict[str, Any]) -> dict[str, Any]:
    """Đổi bài chung thành thân yêu cầu của `ke_hoach`."""
    return {"rap": {"sizes": [{"size": s["size"], "pieces": s["pieces"]} for s in bai["sizes"]]},
            "co": [{"ten": s["size"], "so_luong": s["sl"]} for s in bai["sizes"]],
            "cai_dat": {"kho_mm": bai["W"], "dai_ban_mm": bai["maxL"], "max_lop": bai["lop"], "max_bo": bai["max_n"],
                        "max_lan_cat": bai["max_cat"], "dau_ban_mm": bai["dau_ban"], "huong": bai["huong"],
                        "gia_cat_m": round(M_MOI_LAN_CAT, 4), **{k: v for k, v in them.items() if not k.startswith("KH_")}}}


def mot(viec: tuple[dict[str, Any], dict[str, Any], str, dict[str, Any]], luong: int) -> dict[str, Any]:
    """Chạy một đơn với một cấu hình trong tiến trình riêng."""
    don, bai, ten, them = viec
    dong = {"id": don["id"], "split": don["split"], "che_do": bai["huong"], "bien": ten}
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as tam:
        vao = Path(tam) / "don.json"
        vao.write_text(json.dumps(don_cua(bai, them)), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "ke_hoach.chay", str(vao), tam, "--luong", str(luong)], cwd=GOC, capture_output=True,
                           text=True, encoding="utf-8", env={**os.environ, **{k: str(v) for k, v in them.items() if k.startswith("KH_")}})
        dong["giay_that"] = round(time.monotonic() - t0, 1)
        if r.returncode:
            return {**dong, "loi": r.stderr.strip()[-160:].replace("\n", " ")}
        kq = json.loads((Path(tam) / "ket_qua.json").read_text(encoding="utf-8"))
    pa = [p for p in kq["phuong_an"] if p["so_lan_cat"] <= bai["max_cat"]]
    if not pa:
        return {**dong, "loi": "không có phương án trong giới hạn"}
    gia = lambda p, q: p["tong_vai_m"] + q * p["so_lan_cat"]  # noqa: E731
    p = min(pa, key=lambda p: gia(p, M_MOI_LAN_CAT))
    return {**dong, "tong_vai_m": p["tong_vai_m"], "so_lan_cat": p["so_lan_cat"], "chi_phi": round(gia(p, M_MOI_LAN_CAT), 3),
            "chi_phi_1m": round(min(gia(p, 1.0) for p in pa), 3), "do_phu": round(bai["dien_tich"] / (p["tong_vai_m"] * 1000 * bai["W"]), 4)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--repo-do", type=Path, required=True)
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--bien", default='{"moi": {"giay": 60}}')
    ap.add_argument("--tap", default="", help="train, val hoặc holdout; trống là tất cả")
    ap.add_argument("--moi-buoc", type=int, default=1, help="lấy 1 trong mỗi N đơn")
    ap.add_argument("--manh", default="0/1")
    ap.add_argument("--luong", type=int, default=2)
    ap.add_argument("--song-song", type=int, default=2)
    a = ap.parse_args()
    sys.path.insert(0, str(a.repo_do.resolve()))
    from benchmarks.train_v1.do_chuan import nhom
    from benchmarks.train_v1.so_hai_nhanh import bai_chung, moi_don
    dons = [d for d in moi_don(a.thu_muc) if not a.tap or d["split"] in a.tap.split(",")]
    i, n = map(int, a.manh.split("/"))
    viec = [(d, bai_chung(d), ten, them) for d in dons[::a.moi_buoc][i::n] for ten, them in json.loads(a.bien).items()]
    with a.ra.open("w", newline="", encoding="utf-8") as fh, ThreadPoolExecutor(a.song_song) as ex:
        w = csv.DictWriter(fh, fieldnames=COT)
        w.writeheader()
        ten_nhom = {d["id"]: nhom(d) for d in dons}
        for t in as_completed([ex.submit(mot, v, a.luong) for v in viec]):
            x = t.result()
            w.writerow({**x, "nhom": ten_nhom[x["id"]]})
            fh.flush()
    print(f"Đã chạy {len(viec)} lượt, ghi vào {a.ra}")


if __name__ == "__main__":
    main()
