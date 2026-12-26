"""Thuê máy Vultr chạy benchmark, theo dõi và xóa máy. Chỉ dùng thư viện chuẩn.

Cần biến môi trường VULTR_API_KEY (trên Claude cloud, proxy tự chèn key: đặt VULTR_API_KEY=proxy-injected).

Chạy:
    python scripts/vultr/vultr.py plans --min-cpu 8              # liệt kê gói máy ở Singapore kèm giá/giờ
    python scripts/vultr/vultr.py create --tag val100-main --plan voc-c-16c-32gb-300s-amd \\
        --ref main --list results/val100_files.txt --time 115 --jobs 2 \\
        --solver-args="--luong=8 --goc-mbr=duoi8 --ml-oof" --deploy-key ~/.ssh/iu_vultr_deploy
    python scripts/vultr/vultr.py list                           # máy đang thuê + tiền đã tính
    python scripts/vultr/vultr.py destroy <instance_id>          # XÓA máy (chỉ xóa mới ngừng tính tiền)

Kết quả: máy tự push lên nhánh vultr/<tag>, xem bằng
    git fetch origin vultr/<tag> && git show FETCH_HEAD:results/vultr/<tag>/status.txt
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any

API = "https://api.vultr.com/v2"
HERE = os.path.dirname(os.path.abspath(__file__))
UBUNTU_2404 = 2284
LABEL_PREFIX = "iu-bench-"


def call(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Gọi Vultr API v2, trả JSON (rỗng nếu 204)."""
    key = os.environ.get("VULTR_API_KEY", "")
    if not key:
        sys.exit("Thiếu VULTR_API_KEY")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        sys.exit(f"Vultr {method} {path}: HTTP {e.code} {e.read().decode(errors='replace')}")
    return json.loads(raw) if raw else {}


def render_startup(values: dict[str, str]) -> str:
    """Thay các biến @@TÊN@@ trong startup.sh. Báo lỗi nếu còn biến chưa thay.

    >>> render_startup.__name__
    'render_startup'
    """
    with open(os.path.join(HERE, "startup.sh"), encoding="utf-8") as f:
        text = f.read()
    for k, v in values.items():
        if k != "DEPLOY_KEY" and ('"' in v or "$" in v or "`" in v or "\\" in v):
            sys.exit(f"Giá trị {k} không được chứa \" $ ` \\: {v!r}")
        text = text.replace(f"@@{k}@@", v)
    left = re.findall(r"@@[A-Z_]+@@", text)
    if left:
        sys.exit(f"Chưa thay: {left}")
    return text


def cmd_plans(a: argparse.Namespace) -> None:
    plans = call("GET", "/plans?per_page=500")["plans"]
    rows = [p for p in plans if a.region in p["locations"] and p["vcpu_count"] >= a.min_cpu]
    for p in sorted(rows, key=lambda p: (p["vcpu_count"], p.get("hourly_cost", 0))):
        print(f"{p['id']:28} {p['vcpu_count']:3} vCPU {p['ram'] // 1024:4} GB  ${p.get('hourly_cost', 0):.3f}/giờ")


def cmd_create(a: argparse.Namespace) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,40}", a.tag):
        sys.exit("--tag chỉ gồm a-z 0-9 . -")
    with open(os.path.expanduser(a.deploy_key), encoding="utf-8") as f:
        key = f.read().strip()
    script = render_startup({"REF": a.ref, "TAG": a.tag, "LIST": a.list, "FILES": str(a.files),
                             "TIME": str(a.time), "JOBS": str(a.jobs), "SOLVER_ARGS": a.solver_args,
                             "DEPLOY_KEY": key})
    body = {"region": a.region, "plan": a.plan, "os_id": UBUNTU_2404, "label": LABEL_PREFIX + a.tag,
            "hostname": LABEL_PREFIX + a.tag, "backups": "disabled", "enable_ipv6": False,
            "user_data": base64.b64encode(script.encode()).decode()}
    inst = call("POST", "/instances", body)["instance"]
    print(f"Đã tạo {inst['id']} ({a.plan}, {a.region}). Kết quả sẽ ở nhánh vultr/{a.tag}.")
    print(f"Nhớ xóa khi xong: python scripts/vultr/vultr.py destroy {inst['id']}")


def cmd_list(a: argparse.Namespace) -> None:
    insts = call("GET", "/instances?per_page=500")["instances"]
    if not insts:
        print("Không có máy nào đang thuê.")
    for i in insts:
        print(f"{i['id']}  {i['label']:30} {i['plan']:26} {i['status']}/{i['power_status']}  "
              f"tạo {i['date_created']}")
    acc = call("GET", "/account")["account"]
    print(f"Số dư: {acc['balance']} (âm = còn tín dụng), phí đang tính: {acc['pending_charges']}")


def cmd_destroy(a: argparse.Namespace) -> None:
    call("DELETE", f"/instances/{a.id}")
    print(f"Đã xóa {a.id}.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plans")
    p.add_argument("--region", default="sgp")
    p.add_argument("--min-cpu", type=int, default=2)
    p.set_defaults(fn=cmd_plans)
    p = sub.add_parser("create")
    p.add_argument("--tag", required=True)
    p.add_argument("--plan", required=True)
    p.add_argument("--region", default="sgp")
    p.add_argument("--ref", default="main")
    p.add_argument("--list", default="", help="danh sách file, vd results/val100_files.txt")
    p.add_argument("--files", type=int, default=20, help="dùng khi không có --list (0 = cả 1000)")
    p.add_argument("--time", type=float, default=115)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--solver-args", default="")
    p.add_argument("--deploy-key", required=True, help="khóa riêng SSH đã gắn làm deploy key (ghi) của repo")
    p.set_defaults(fn=cmd_create)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    p = sub.add_parser("destroy")
    p.add_argument("id")
    p.set_defaults(fn=cmd_destroy)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
