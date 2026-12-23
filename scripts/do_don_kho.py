"""Chạy một loạt đơn khó qua `ke_hoach.chay` rồi kiểm lại độc lập từ file xuất (DXF, CSV).

    taskset -c 2 python scripts/do_don_kho.py --giay 18 [--chi ten1,ten2] [--giu /tmp/thu_muc]

Mỗi sơ đồ được xuất ra DXF, đọc lại đường cắt và tên mảnh, rồi chạy `src.so_do.kiem_tra` trên rập dựng lại từ đơn.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC))
from ke_hoach import don as D  # noqa: E402
from ke_hoach.xuat import csv_ke_hoach, dxf_so_do  # noqa: E402
from src.so_do import kiem_tra  # noqa: E402

CO = ["XS", "S", "M", "L", "XL", "XXL", "28", "29", "30", "31", "32", "33"]


def don(so_luong: list[int], rap: Any = None, **cd: Any) -> dict[str, Any]:
    co = [{"ten": t, "so_luong": n} for t, n in zip(CO[1:] if len(so_luong) <= 5 else CO, so_luong)]
    return {"rap": rap or {"mau": "r01_quan_jean"}, "co": co, "cai_dat": cd}


def danh_sach() -> dict[str, dict[str, Any]]:
    tron = {"pieces": [{"id": "tron", "quantity": 2, "radius": 120},
                       {"id": "than", "quantity": 2, "vertices": [[0, 0], [700, 0], [650, 300], [0, 260]]}]}
    hai_wash = don([200, 300, 200])
    hai_wash["co"] += [{"ten": f"{c['ten']} W2", "rap_co": c["ten"], "so_luong": 70, "co_doc": 5, "co_ngang": 2.5}
                       for c in hai_wash["co"]]
    return {
        "mot_cai": don([1]),
        "mot_co_3000": don([3000]),
        "12_co": don([150, 220, 310, 400, 420, 380, 300, 250, 180, 120, 80, 40]),
        "20000_cai": don([20000]),
        "nguyen_to": don([997, 1009, 991]),
        "lech_1_va_3000": don([1, 3000]),
        "6000_6_co": don([500, 900, 1600, 1600, 900, 500]),
        "ban_4m": don([300, 500, 300], dai_ban_mm=4000),
        "lop_1": don([7, 11, 5], max_lop=1),
        "lop_1_lon": don([100, 100], max_lop=1),
        "min_lop_cao": don([120, 250, 130], min_lop=60, max_lop=80, cat_du=5),
        "min_lop_khong_du": don([30, 250], min_lop=60),
        "lop_chan_le": don([37, 83, 61], lop_chan=True),
        "lop_chan_lon": don([1001, 2003], lop_chan=True),
        "hai_wash": hai_wash,
        "manh_tron": don([300, 500], tron),
        "tu_do": don([200, 300], huong="tu_do"),
        "ep_2_lan_cat": don([600, 600, 600], max_lan_cat=2),
        "ep_3_lan_cat": don([1000, 1000, 1000], max_lan_cat=3),
    }


def doc_dxf_xuat(chu: str) -> list[dict[str, Any]]:
    """Đọc lại DXF do công cụ xuất: đường cắt (lớp CAT) và chữ tên mảnh cùng thứ tự."""
    d = chu.split("\r\n")
    cap = [(int(d[i]), d[i + 1]) for i in range(0, len(d) - 1, 2)]
    khoi: list[tuple[str, list[tuple[int, str]]]] = []
    for m, v in cap:
        if m == 0:
            khoi.append((v, []))
        else:
            khoi[-1][1].append((m, v))
    hinh, ten, dinh, lop = [], [], None, ""
    for loai, ds in khoi:
        g = dict(ds)
        if loai == "POLYLINE":
            dinh, lop = [], g[8]
        elif loai == "VERTEX" and dinh is not None:
            dinh.append([float(g[10]), float(g[20])])
        elif loai == "SEQEND":
            if lop == "CAT":
                hinh.append({"vertices": dinh})
            dinh = None
        elif loai == "CIRCLE" and g[8] == "CAT":
            hinh.append({"center": [float(g[10]), float(g[20])]})
        elif loai == "TEXT":
            ten.append(g[1])
    assert len(hinh) == len(ten), "số đường cắt khác số tên mảnh"
    return [{**h, "piece_id": t.rsplit(" #", 1)[0], "set_id": int(t.rsplit(" #", 1)[1])} for h, t in zip(hinh, ten)]


def kiem(vao: dict[str, Any], ra: Path) -> list[str]:
    """Mọi lỗi của các phương án trong `ra`."""
    dn = D.doc_don(vao)
    cd, loi = dn["cai_dat"], []
    ten = [s["size"] for s in dn["sizes"]]
    kq = json.loads((ra / "ket_qua.json").read_text(encoding="utf-8"))
    da: dict[str, list[str]] = {}
    for pa in kq["phuong_an"]:
        for s in pa["so_do"]:
            if s["id"] not in da:
                sd = json.loads((ra / "so-do" / f"{s['id']}.json").read_text(encoding="utf-8"))
                ds = doc_dxf_xuat(dxf_so_do(sd).decode("ascii"))
                # chữ trong DXF đã bỏ dấu và kèm cỡ: "<mảnh> <cỡ>"; tra ngược theo đúng cách xuất
                tra = {D_khong_dau(f"{p['id']} {c['size']}"): (c["size"], p["id"]) for c in dn["sizes"] for p in c["pieces"]}
                for q in ds:
                    q["size"], q["piece_id"] = tra[q["piece_id"]]
                b = kiem_tra({"W": cd["kho_mm"], "huong": cd["huong"],
                              "sizes": [{**c, "sets": s["bo"][c["size"]]} for c in dn["sizes"] if c["size"] in s["bo"]]},
                             {"placements": ds}, gap=1.0)
                e = list(b["errors"][:2])
                if b["length"] + cd["dau_ban_mm"] > cd["dai_ban_mm"] + 1e-3:
                    e.append(f"dài quá bàn: {b['length']:.1f}")
                if abs(b["length"] - s["dai_mm"]) > 0.11:
                    e.append(f"chiều dài ghi {s['dai_mm']} khác đo lại {b['length']:.2f}")
                if sum(s["bo"].values()) > cd["max_bo"]:
                    e.append("quá số bộ mỗi sơ đồ")
                da[s["id"]] = e
            loi += [f"{pa['id']}/sơ đồ {s['stt']}: {x}" for x in da[s["id"]]]
            for lop in s["lop_tung_lan"]:
                if not cd["min_lop"] <= lop <= cd["max_lop"] or (cd["lop_chan"] and lop % 2):
                    loi.append(f"{pa['id']}: số lớp {lop} sai luật")
            if sum(s["lop_tung_lan"]) != s["tong_lop"]:
                loi.append(f"{pa['id']}: cộng lớp sai")
        for c in dn["sizes"]:
            cat = sum(s["bo"].get(c["size"], 0) * s["tong_lop"] for s in pa["so_do"])
            if not c["sets"] <= cat <= D.tran_cat(c["sets"], cd):
                loi.append(f"{pa['id']}: cỡ {c['size']} đặt {c['sets']} cắt {cat}")
        lan = sum(len(s["lop_tung_lan"]) for s in pa["so_do"])
        if lan != pa["so_lan_cat"] or (pa["id"] != "rieng" and lan > cd["max_lan_cat"]):
            loi.append(f"{pa['id']}: {lan} lần cắt, ghi {pa['so_lan_cat']}, tối đa {cd['max_lan_cat']}")
        bang = list(csv.reader(io.StringIO(csv_ke_hoach(pa, ten).decode("utf-8-sig")), delimiter=";"))
        if bang[-1][1:1 + len(ten)] != [str(sum(s["bo"].get(t, 0) * s["tong_lop"] for s in pa["so_do"])) for t in ten]:
            loi.append(f"{pa['id']}: dòng tổng của CSV sai")
    return loi


def D_khong_dau(chu: str) -> str:
    from ke_hoach.xuat import _khong_dau
    return _khong_dau(chu)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--giay", type=int, default=18)
    ap.add_argument("--chi", default="")
    ap.add_argument("--giu", type=Path, help="giữ kết quả ở đây thay vì thư mục tạm")
    a = ap.parse_args()
    hong = 0
    with tempfile.TemporaryDirectory() as tam:
        goc = a.giu or Path(tam)
        for ten, vao in danh_sach().items():
            if a.chi and ten not in a.chi.split(","):
                continue
            vao["cai_dat"]["giay"] = a.giay
            ra = goc / ten
            ra.mkdir(parents=True, exist_ok=True)
            (ra / "don.json").write_text(json.dumps(vao), encoding="utf-8")
            t0 = time.monotonic()
            r = subprocess.run([sys.executable, "-m", "ke_hoach.chay", str(ra / "don.json"), str(ra), "--luong", "1"], cwd=GOC,
                               capture_output=True, text=True, encoding="utf-8", timeout=a.giay + 120)
            giay = time.monotonic() - t0
            if r.returncode == 2:
                print(f"{ten:18s} {giay:5.1f}s TỪ CHỐI: {r.stderr.strip().splitlines()[-1]}", flush=True)
                continue
            if r.returncode:
                hong += 1
                print(f"{ten:18s} {giay:5.1f}s VỠ: {r.stderr.strip()[-600:]}", flush=True)
                continue
            loi = kiem(vao, ra)
            if giay > a.giay:
                loi.append(f"quá giờ {giay:.1f}s")
            kq = json.loads((ra / "ket_qua.json").read_text(encoding="utf-8"))
            pa = min((p for p in kq["phuong_an"] if p["id"] != "rieng"), key=lambda p: p["tong_vai_m"] + 8.333 * p["so_lan_cat"])
            hong += bool(loi)
            print(f"{ten:18s} {giay:5.1f}s {'LỖI' if loi else 'đạt'}: {len(kq['phuong_an'])} phương án, rẻ nhất {pa['so_lan_cat']} lần "
                  f"{pa['tong_vai_m']:.1f} m phủ {100 * pa['do_phu']:.1f}% {'; '.join(loi[:4])}"
                  + (f" | bỏ sơ đồ: {r.stderr.count('bỏ sơ đồ')}" if "bỏ sơ đồ" in r.stderr else ""), flush=True)
    return int(hong > 0)


if __name__ == "__main__":
    raise SystemExit(main())
