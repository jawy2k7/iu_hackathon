"""Đo `ke_hoach` trên bộ đơn Train-v1.1, nhiều cấu hình trên cùng một máy để so từng cặp.

Bộ đơn và cách quy đổi lấy từ nhánh so-hai-ban (`--repo-do`, thư mục giac_so_do), nên đề bài giống hệt lần so hai bản.
Chi phí = mét vải + 8,333 m cho mỗi lần cắt; cot `chi_phi_1m` tính 1 m mỗi lần cắt, lấy từ cùng lần chạy.

    python scripts/do_don_lon.py DU_LIEU --repo-do ../do/giac_so_do --ra kq.csv --tap train --manh 0/20 \
        --bien '{"moi60": {"giay": 60}, "moi285": {"giay": 300}}'

Bộ 1.000 đơn cỡ xưởng (sinh bằng benchmarks/don_xuong/sinh_don.py) thì thêm `--don-xuong`, không cần `--repo-do`:

    python scripts/do_don_lon.py /tmp/s/xuong --don-xuong --ra kq.csv --tap train --moi-buoc 20 --bien '{"moi": {"giay": 60}}'

Mỗi biến là phần cài đặt ghi đè lên đơn; khóa bắt đầu bằng KH_ là biến môi trường (dùng khi thử nghiệm thuật toán).
"TACH": 1 là mốc mỗi cỡ cắt riêng: lập kế hoạch từng cỡ như một đơn riêng, cùng tổng thời gian (ít nhất 15 giây mỗi cỡ).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[1]
M_MOI_LAN_CAT = 500_000 / 60_000
COT = ["id", "split", "nhom", "che_do", "bien", "giay_that", "tong_vai_m", "so_lan_cat", "chi_phi", "chi_phi_1m", "do_phu", "chi_phi_rieng", "vai_rieng", "loi"]


def don_cua(bai: dict[str, Any], them: dict[str, Any]) -> dict[str, Any]:
    """Đổi bài chung thành thân yêu cầu của `ke_hoach`."""
    return {"rap": {"sizes": [{"size": s["size"], "pieces": s["pieces"]} for s in bai["sizes"]]},
            "co": [{"ten": s["size"], "so_luong": s["sl"]} for s in bai["sizes"]],
            "cai_dat": {"kho_mm": bai["W"], "dai_ban_mm": bai["maxL"], "max_lop": bai["lop"], "max_bo": bai["max_n"],
                        "max_lan_cat": bai["max_cat"], "dau_ban_mm": bai["dau_ban"], "huong": bai["huong"],
                        "gia_cat_m": round(M_MOI_LAN_CAT, 4), **bai.get("them", {}), **{k: v for k, v in them.items() if not k.startswith("KH_") and k not in ("GOC", "TACH")}}}


def cho_xuong(don: dict[str, Any], bai: dict[str, Any], dien_tich_bo: Any) -> dict[str, Any]:
    """Đổi một đơn Train-v1.1 thành đơn cỡ xưởng: giữ rập, khổ vải và tỉ lệ cỡ; thay số lượng, bàn, số lớp, số bộ.

    Mức tham khảo từ tài liệu công khai (không phải số của một xưởng cụ thể): bàn 8–10 m, 50–100 lớp, 300–6.000 cái mỗi màu.
    """
    rd = random.Random("xuong-" + don["id"])
    tong = 300 * 20 ** rd.random()  # đều theo log từ 300 đến 6.000
    cu = sum(s["sl"] for s in bai["sizes"])
    sizes = [{**s, "sl": max(5, round(s["sl"] * tong / cu / 5) * 5)} for s in bai["sizes"]]
    ban, lop, dau = rd.choice((8000, 9000, 10000)), rd.choice((50, 60, 80, 80, 100)), 40
    dt = sum(s["sl"] * dien_tich_bo(s["pieces"]) for s in sizes)
    it_nhat = math.ceil(dt / (bai["W"] * (ban - dau) * 0.75 * lop))
    return {**bai, "sizes": sizes, "maxL": ban, "lop": lop, "dau_ban": dau, "max_n": 60, "dien_tich": dt, "max_cat": min(60, it_nhat + 6)}


def don_xuong(thu_muc: Path, dien_tich_bo: Any) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Đọc bộ đơn cỡ xưởng thành các cặp (đơn, bài chung) giống cách cũ."""
    ra = []
    for f in sorted((thu_muc / "orders").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        cd, m = d["cai_dat"], d["meta"]
        sizes = [{"size": s["size"], "sl": c["so_luong"], "pieces": s["pieces"]} for s, c in zip(d["rap"]["sizes"], d["co"])]
        bai = {"W": cd["kho_mm"], "maxL": cd["dai_ban_mm"], "dau_ban": cd["dau_ban_mm"], "lop": cd["max_lop"], "max_n": cd["max_bo"],
               "max_cat": cd["max_lan_cat"], "huong": cd["huong"], "sizes": sizes,
               "dien_tich": sum(s["sl"] * dien_tich_bo(s["pieces"]) for s in sizes),
               "them": {k: cd[k] for k in ("min_lop", "lop_chan", "cat_du")}}
        ra.append(({"id": m["id"], "split": m["split"], "nhom": m["nhom"]}, bai))
    return ra


def mot_tach(viec: tuple[dict[str, Any], dict[str, Any], str, dict[str, Any]], luong: int) -> dict[str, Any]:
    """Mốc "mỗi cỡ cắt riêng" (biến có "TACH": 1): lập kế hoạch từng cỡ như một đơn riêng, tổng thời gian bằng biến thường."""
    don, bai, ten, them = viec
    n = len(bai["sizes"])
    dt = bai["dien_tich"] / sum(s["sl"] for s in bai["sizes"])  # chỉ để điền do_phu của từng cỡ, tính lại ở dưới
    ra = [mot((don, {**bai, "sizes": [s], "dien_tich": dt * s["sl"]}, ten, {**{k: v for k, v in them.items() if k != "TACH"},
                                                                            "giay": max(15, them["giay"] / n)}), luong) for s in bai["sizes"]]
    dong = {"id": don["id"], "split": don["split"], "che_do": bai["huong"], "bien": ten, "giay_that": round(sum(x["giay_that"] for x in ra), 1)}
    loi = [x["loi"] for x in ra if x.get("loi")]
    if loi:
        return {**dong, "loi": f"{len(loi)}/{n} cỡ: {loi[0]}"}
    vai, lan = sum(x["tong_vai_m"] for x in ra), sum(x["so_lan_cat"] for x in ra)
    return {**dong, "tong_vai_m": round(vai, 3), "so_lan_cat": lan, "chi_phi": round(vai + M_MOI_LAN_CAT * lan, 3),
            "chi_phi_1m": round(sum(x["chi_phi_1m"] for x in ra), 3), "do_phu": round(bai["dien_tich"] / (vai * 1000 * bai["W"]), 4)}


def mot(viec: tuple[dict[str, Any], dict[str, Any], str, dict[str, Any]], luong: int) -> dict[str, Any]:
    """Chạy một đơn với một cấu hình trong tiến trình riêng."""
    if viec[3].get("TACH"):
        return mot_tach(viec, luong)
    don, bai, ten, them = viec
    dong = {"id": don["id"], "split": don["split"], "che_do": bai["huong"], "bien": ten}
    t0 = time.monotonic()
    with tempfile.TemporaryDirectory() as tam:
        vao = Path(tam) / "don.json"
        vao.write_text(json.dumps(don_cua(bai, them)), encoding="utf-8")
        r = subprocess.run([sys.executable, "-m", "ke_hoach.chay", str(vao), tam, "--luong", str(luong)],
                           cwd=Path(them.get("GOC", GOC)).resolve(), capture_output=True,
                           text=True, encoding="utf-8", env={**os.environ, **{k: str(v) for k, v in them.items() if k.startswith("KH_")}})
        dong["giay_that"] = round(time.monotonic() - t0, 1)
        if r.returncode:
            return {**dong, "loi": r.stderr.strip()[-160:].replace("\n", " ")}
        kq = json.loads((Path(tam) / "ket_qua.json").read_text(encoding="utf-8"))
    pa = [p for p in kq["phuong_an"] if p["so_lan_cat"] <= bai["max_cat"]]
    if not pa:
        return {**dong, "loi": "không có phương án trong giới hạn"}
    rieng = next((p for p in kq["phuong_an"] if p["id"] == kq.get("cat_rieng")), None)  # mỗi cỡ một sơ đồ, chỉ để tham khảo
    gia = lambda p, q: p["tong_vai_m"] + q * p["so_lan_cat"]  # noqa: E731
    p = min(pa, key=lambda p: gia(p, M_MOI_LAN_CAT))
    return {**dong, "tong_vai_m": p["tong_vai_m"], "so_lan_cat": p["so_lan_cat"], "chi_phi": round(gia(p, M_MOI_LAN_CAT), 3),
            "chi_phi_1m": round(min(gia(p, 1.0) for p in pa), 3),
            **({"chi_phi_rieng": round(gia(rieng, M_MOI_LAN_CAT), 3), "vai_rieng": rieng["tong_vai_m"]} if rieng else {}), "do_phu": round(bai["dien_tich"] / (p["tong_vai_m"] * 1000 * bai["W"]), 4)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--repo-do", type=Path, help="bắt buộc, trừ khi dùng --don-xuong")
    ap.add_argument("--ra", type=Path, required=True)
    ap.add_argument("--bien", default='{"moi": {"giay": 60}}')
    ap.add_argument("--tap", default="", help="train, val hoặc holdout; trống là tất cả")
    ap.add_argument("--moi-buoc", type=int, default=1, help="lấy 1 trong mỗi N đơn")
    ap.add_argument("--manh", default="0/1")
    ap.add_argument("--luong", type=int, default=2)
    ap.add_argument("--song-song", type=int, default=2)
    ap.add_argument("--xuong", action="store_true", help="đổi thành đơn cỡ xưởng (bỏ nhóm đơn biên và đơn quá to so với bàn)")
    ap.add_argument("--don-xuong", action="store_true", help="thư mục là bộ 1.000 đơn của benchmarks/don_xuong")
    a = ap.parse_args()
    if a.don_xuong and a.xuong:
        ap.error("--don-xuong đã là đơn cỡ xưởng, không dùng cùng --xuong")
    if not a.don_xuong and not a.repo_do:
        ap.error("thiếu --repo-do")
    sys.path.insert(0, str(GOC))
    from ke_hoach.don import dien_tich_bo
    i, n = map(int, a.manh.split("/"))
    tap = lambda d: not a.tap or d["split"] in a.tap.split(",")  # noqa: E731
    if a.don_xuong:
        cap = [(d, b) for d, b in don_xuong(a.thu_muc, dien_tich_bo) if tap(d)][::a.moi_buoc][i::n]
        ten_nhom = {d["id"]: d["nhom"] for d, _ in cap}
    else:
        sys.path.insert(0, str(a.repo_do.resolve()))
        from benchmarks.train_v1.do_chuan import nhom
        from benchmarks.train_v1.so_hai_nhanh import bai_chung, moi_don
        dons = [d for d in moi_don(a.thu_muc) if tap(d)]
        if a.xuong:
            dons = [d for d in dons if nhom(d) not in ("bien", "tron_wash")]
        de = lambda d: cho_xuong(d, bai_chung(d), dien_tich_bo) if a.xuong else bai_chung(d)  # noqa: E731
        cap = [(d, de(d)) for d in dons[::a.moi_buoc][i::n]]
        ten_nhom = {d["id"]: nhom(d) for d in dons}
    viec = []
    for d, bai in cap:  # xáo thứ tự biến theo từng đơn, để không biến nào luôn chạy cùng lúc với một biến khác
        bien = list(json.loads(a.bien).items())
        random.Random(d["id"]).shuffle(bien)
        viec += [(d, bai, ten, them) for ten, them in bien]
    with a.ra.open("w", newline="", encoding="utf-8") as fh, ThreadPoolExecutor(a.song_song) as ex:
        w = csv.DictWriter(fh, fieldnames=COT)
        w.writeheader()
        for t in as_completed([ex.submit(mot, v, a.luong) for v in viec]):
            x = t.result()
            w.writerow({**x, "nhom": ten_nhom[x["id"]]})
            fh.flush()
    print(f"Đã chạy {len(viec)} lượt, ghi vào {a.ra}")


if __name__ == "__main__":
    main()
