"""Thuê máy CPU mạnh trên Vast.ai để chạy scripts/vast/chay.sh, chỉ qua HTTPS (không cần SSH).

Khóa API đọc từ biến VAST_API_KEY. Trong phiên cloud có lưu khóa dạng network secret thì không cần biến này.

    python3 scripts/vast/thue.py tim --luong 32 --ghz 5        # máy trọn, rẻ nhất trước
    python3 scripts/vast/thue.py thue <id> --tran 0.8 -- 600 3 111 323 563 823
    python3 scripts/vast/thue.py log <máy> ; python3 scripts/vast/thue.py huy <máy>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any

MAY_CHU = "https://console.vast.ai/api/v0"
REPO = "https://github.com/jawy2k7/iu_hackathon"
ANH = "ubuntu:24.04"
O_DIA_GB = 12


def goi(cach: str, duong: str, than: dict[str, Any] | None = None) -> dict[str, Any]:
    """Gọi API của Vast, trả về JSON; lỗi HTTP thì báo kèm nội dung trả về."""
    dau = {"Content-Type": "application/json", "User-Agent": "thue-may/1.0"}
    if os.environ.get("VAST_API_KEY"):  # không có biến này thì proxy của phiên cloud tự điền khóa, còn tìm máy thì không cần khóa
        dau["Authorization"] = "Bearer " + os.environ["VAST_API_KEY"]
    yc = urllib.request.Request(MAY_CHU + duong, method=cach, data=json.dumps(than or {}).encode() if cach != "GET" else None, headers=dau)
    try:
        with urllib.request.urlopen(yc, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Vast trả lỗi {e.code}: {e.read().decode(errors='replace')[:400]}") from None


def loc(luong: int, toi_da: int, ghz: float) -> dict[str, Any]:
    """Bộ lọc: máy đã xác minh, thuê được ngay, thuê trọn (gpu_frac = 1), đủ luồng và đủ xung, rẻ nhất trước."""
    return {"verified": {"eq": True}, "external": {"eq": False}, "rentable": {"eq": True}, "rented": {"eq": False}, "gpu_frac": {"eq": 1},
            "cpu_arch": {"eq": "amd64"}, "cpu_cores_effective": {"gte": luong, "lte": toi_da}, "cpu_ghz": {"gte": ghz},
            "reliability": {"gte": 0.98}, "disk_space": {"gte": O_DIA_GB}, "order": [["dph_total", "asc"]], "type": "on-demand",
            "limit": 40, "allocated_storage": O_DIA_GB}


def lenh_khoi_dong(tham_so: list[str], nhanh: str) -> str:
    """Lệnh chạy trong máy: tải nhánh của repo rồi gọi chay.sh. Chỉ nhận số để không lẫn lệnh lạ."""
    for t in tham_so:
        float(t)
    return (f"apt-get update -qq && apt-get install -y -qq git ca-certificates python3 >/dev/null && cd /root && "
            f"([ -d iu ] || git clone -q --depth 1 -b {nhanh} {REPO} iu) && exec bash iu/scripts/vast/chay.sh {' '.join(tham_so)}")


def doc_log(may: int, duoi: int) -> str:
    """Xin log của máy rồi tải về từ địa chỉ Vast trả lại."""
    url = goi("PUT", f"/instances/request_logs/{may}/", {"tail": str(duoi)}).get("result_url")
    if not url:
        raise SystemExit("Vast chưa trả địa chỉ log")
    for _ in range(20):
        time.sleep(1.5)
        try:
            with urllib.request.urlopen(url, timeout=30) as r:  # không gửi khóa API tới nơi chứa log
                return r.read().decode(errors="replace")
        except urllib.error.HTTPError as e:
            loi = e
    raise SystemExit(f"log chưa sẵn sàng: {loi}")


def main() -> int:
    """Tìm, thuê, xem log, liệt kê, hủy."""
    ap = argparse.ArgumentParser(description="Thuê máy CPU trên Vast.ai")
    con = ap.add_subparsers(dest="viec", required=True)
    p = con.add_parser("tim")
    p.add_argument("--luong", type=int, default=32)
    p.add_argument("--toi-da", type=int, default=10**6)
    p.add_argument("--ghz", type=float, default=5.0)
    p = con.add_parser("thue")
    p.add_argument("id", type=int)
    p.add_argument("--tran", type=float, required=True, help="giá tối đa mỗi giờ (USD), đắt hơn thì không thuê")
    p.add_argument("--nhanh", default="claude/admiring-ptolemy-usnm4e")
    p.add_argument("tham_so", nargs="+", help="tham số của chay.sh: giây, giờ tối đa, id đơn...")
    p = con.add_parser("log")
    p.add_argument("may", type=int)
    p.add_argument("--duoi", type=int, default=4000)
    con.add_parser("huy").add_argument("may", type=int)
    con.add_parser("ds")
    a = ap.parse_args()

    if a.viec == "tim":
        may = goi("POST", "/bundles/", loc(a.luong, a.toi_da, a.ghz))["offers"]
        print(f"{'id':>10s} {'USD/giờ':>8s} {'luồng':>5s} {'GHz':>4s} {'tin cậy':>7s}  CPU | GPU | nơi đặt")
        for m in may:
            print(f"{m['id']:10d} {m['dph_total']:8.3f} {m['cpu_cores_effective']:5.0f} {m.get('cpu_ghz') or 0:4.1f} "
                  f"{100 * (m.get('reliability2') or m.get('reliability') or 0):6.1f}%  {m.get('cpu_name')} | {m.get('num_gpus')}x {m.get('gpu_name')} | {m.get('geolocation')}")
        print(f"{len(may)} máy")
    elif a.viec == "thue":
        o = goi("POST", "/bundles/", loc(1, 10**6, 0) | {"ask_contract_id": {"eq": a.id}})["offers"]
        if not o:
            raise SystemExit("máy này không còn thuê được")
        if o[0]["dph_total"] > a.tran:
            raise SystemExit(f"giá {o[0]['dph_total']:.3f} USD/giờ vượt trần {a.tran}")
        r = goi("PUT", f"/asks/{a.id}/", {"client_id": "me", "image": ANH, "disk": O_DIA_GB, "label": "do-so-do", "env": {}, "runtype": "args",
                                         "args": ["bash", "-c", lenh_khoi_dong(a.tham_so, a.nhanh)], "cancel_unavail": True})
        print(json.dumps(r))
    elif a.viec == "log":
        sys.stdout.write(doc_log(a.may, a.duoi))
    elif a.viec == "huy":
        print(json.dumps(goi("DELETE", f"/instances/{a.may}/")))
    else:
        for m in goi("GET", "/instances/?owner=me").get("instances", []):
            print(m["id"], m.get("label"), m.get("actual_status"), m.get("status_msg"), f"{m.get('dph_total') or 0:.3f} USD/giờ", m.get("cpu_name"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
