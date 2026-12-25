"""Chạy thử GĐ 0: nest ở chế độ dải (--sets 1) và canh sợi (--grain) trên khổ 1750 mm.

Chạy (trong thư mục giac_so_do/): uv run python scripts/thu_nest.py [--giay 3] [--luong 4]
Đạt khi: nest báo status ok, checker.py của đội báo hợp lệ (nằm trong vải, đúng hình, không lật),
khe nhỏ nhất >= --khe (mặc định 1,0005 mm, team chốt 22/12), và mọi mảnh chỉ xoay 0° hoặc 180°.
Cần dựng nest trước: sh solver_cpp/build.sh (ở thư mục gốc repo).
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]  # thư mục gốc repo
NEST = GOC / "solver_cpp" / "bin" / "nest_giac"
CHECKER = GOC / "solver_cpp" / "tools" / "checker.py"


def de_thu() -> dict:
    """Một 'bộ' gồm 3 loại mảnh (có mảnh lõm), khổ 1750 mm, dài tối đa 8000 mm."""
    chu_nhat = [[0, 0], [400, 0], [400, 300], [0, 300]]
    tam_giac = [[0, 0], [500, 0], [100, 350]]
    chu_l = [[0, 0], [600, 0], [600, 150], [150, 150], [150, 500], [0, 500]]
    return {"L": 8000, "W": 1750, "objective": "min_length", "demands": {"sets": 1},
            "pieces": [{"id": "CHU_NHAT", "quantity": 4, "vertices": chu_nhat},
                       {"id": "TAM_GIAC", "quantity": 3, "vertices": tam_giac},
                       {"id": "CHU_L", "quantity": 2, "vertices": chu_l}]}


def goc_xoay(goc: list[list[float]], moi: list[list[float]]) -> float:
    """Góc xoay (độ, trong [0, 360)) của cạnh đầu tiên, từ hình gốc sang hình đã đặt.

    >>> round(goc_xoay([[0, 0], [1, 0]], [[5, 5], [4, 5]]), 6)
    180.0
    """
    a = math.atan2(goc[1][1] - goc[0][1], goc[1][0] - goc[0][0])
    b = math.atan2(moi[1][1] - moi[0][1], moi[1][0] - moi[0][0])
    return math.degrees(b - a) % 360.0


def main() -> int:
    """Chạy nest, kiểm bằng checker.py và kiểm góc; trả 0 nếu đạt."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--giay", type=float, default=3.0, help="thời gian giác (giây)")
    ap.add_argument("--luong", type=int, default=4, help="số luồng của nest")
    ap.add_argument("--khe", type=float, default=1.0005, help="khe tối thiểu (mm), truyền cho nest --gap")
    a = ap.parse_args()
    if not NEST.exists():
        print(f"Chưa có {NEST}. Chạy: sh solver_cpp/build.sh", file=sys.stderr)
        return 1

    de = de_thu()
    with tempfile.TemporaryDirectory() as tmp:
        vao, ra, bc = (Path(tmp) / t for t in ("de.json", "ra.json", "bao_cao.json"))
        vao.write_text(json.dumps(de), encoding="utf-8")
        subprocess.run([str(NEST), str(vao), str(ra), "--sets", "1", "--grain", "--gap", repr(a.khe), "--time", str(a.giay),
                        "--threads", str(a.luong), "--seed", "1", "--quiet", "--report", str(bc)],
                       check=True)
        bao_cao = json.loads(bc.read_text(encoding="utf-8"))
        kiem = subprocess.run([sys.executable, str(CHECKER), str(vao), str(ra), "--json"],
                              capture_output=True, text=True)
        ket_qua_kiem = json.loads(kiem.stdout)
        dat_ra = json.loads(ra.read_text(encoding="utf-8"))["placements"]

    hinh = {p["id"]: p["vertices"] for p in de["pieces"]}
    goc = [goc_xoay(hinh[p["piece_id"]], p["vertices"]) for p in dat_ra]
    lech = [min(abs(g - 0), abs(g - 180), abs(g - 360)) for g in goc]
    can = sum(p["quantity"] for p in de["pieces"])

    print(f"nest: status={bao_cao['status']} dài={bao_cao['length']:.1f} mm "
          f"mật độ={bao_cao['density']:.3f} cận dưới={bao_cao['lower_bound']:.1f} mm")
    print(f"checker: valid={ket_qua_kiem['valid']} min_gap={ket_qua_kiem['min_gap']} "
          f"lỗi={ket_qua_kiem['errors'][:3]}")
    print(f"mảnh: {len(dat_ra)}/{can}, góc gặp: {sorted({round(g, 6) for g in goc})}, "
          f"lệch tối đa khỏi 0°/180°: {max(lech):.2e}°")
    dat = (bao_cao["status"] == "ok" and ket_qua_kiem["valid"] and len(dat_ra) == can
           and max(lech) < 1e-6 and ket_qua_kiem["min_gap"] >= a.khe - 1e-6)
    print("ĐẠT" if dat else "KHÔNG ĐẠT")
    return 0 if dat else 1


if __name__ == "__main__":
    sys.exit(main())
