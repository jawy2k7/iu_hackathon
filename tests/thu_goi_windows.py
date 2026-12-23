"""Thử gói Windows như người dùng: mở bằng file .bat, gửi đơn qua web, tải file. Không thuộc bộ unittest.

    python tests/thu_goi_windows.py THU_MUC/KeHoachCat
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

URL = "http://127.0.0.1:8770"


def goi(duong: str, than: object = None) -> bytes:
    """GET, hoặc POST khi có thân."""
    r = urllib.request.Request(URL + duong, None if than is None else json.dumps(than).encode(), {"Content-Type": "application/json"})
    return urllib.request.urlopen(r, timeout=20).read()


def main() -> None:
    thu_muc = Path(sys.argv[1]).resolve()
    sys.stdout.reconfigure(encoding="utf-8")
    # PATH chỉ còn hệ thống, để chắc rằng gói không mượn Python hay g++ của máy dựng
    env = {**os.environ, "PATH": r"C:\Windows\System32;C:\Windows", "BROWSER": "none"}
    p = subprocess.Popen(["cmd", "/c", str(thu_muc / "MO_KE_HOACH_CAT.bat")], env=env, cwd="C:\\")
    try:
        for _ in range(60):
            try:
                goi("/api/cau-hinh")
                break
            except OSError:
                time.sleep(1)
        ma = json.loads(goi("/api/jobs", {
            "ten": "Thử gói Windows", "rap": {"mau": "r01_quan_jean"},
            "co": [{"ten": "S", "so_luong": 37}, {"ten": "M", "so_luong": 83}, {"ten": "L", "so_luong": 61}],
            "cai_dat": {"giay": 30}}))["id"]
        for _ in range(90):
            j = json.loads(goi(f"/api/jobs/{ma}"))
            if j["trang_thai"] in ("xong", "loi", "huy"):
                break
            time.sleep(1)
        assert j["trang_thai"] == "xong", j
        pa = j["ket_qua"]["phuong_an"][0]
        for duoi in ("1.svg", "1.dxf", "1.plt"):
            assert len(goi(f"/api/jobs/{ma}/{pa['id']}/{duoi}")) > 1000, duoi
        import base64
        dxf = base64.b64encode(goi(f"/api/jobs/{ma}/{pa['id']}/1.dxf")).decode()
        try:
            goi("/api/doc-dxf", {"b64": dxf, "don_vi": "mm"})
        except urllib.error.HTTPError as e:  # sơ đồ không phải file rập: phải là lời từ chối có nghĩa, không phải lỗi thiếu thư viện
            loi = json.loads(e.read())["loi"]
            print("đọc DXF:", e.code, loi)
            assert e.code == 400
        kiem = subprocess.run([str(thu_muc / "python" / "python.exe"), "-I", "-c", "import ezdxf; from ortools.sat.python import cp_model"], env=env)
        assert kiem.returncode == 0, "thiếu ezdxf hoặc ortools"
        for x in j["ket_qua"]["phuong_an"]:
            print(x["id"], x["so_lan_cat"], "lần cắt", x["tong_vai_m"], "m, độ phủ", x["do_phu"])
        print("GÓI WINDOWS CHẠY ĐƯỢC")
    finally:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)


if __name__ == "__main__":
    main()
