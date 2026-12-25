"""Ghép đơn nhỏ: nhiều đơn may cùng loại vải cắt chung một kế hoạch để bớt lần cắt.

Mỗi "cỡ" của bộ tính chỉ là một bộ rập có tên, nên đơn ghép là một đơn thường dạng `rap.sizes`, tên cỡ "A·M", "B·M"…
Phần mềm không biết loại vải và màu: người dùng tự xác nhận.

So riêng với ghép: python -m ke_hoach.gop a.json b.json --ra thu_muc [--giay 60]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ke_hoach.chay import ghi_json, lap_ke_hoach
from ke_hoach.don import GIOI_HAN, TEN_O, LoiDon, doc_don

SO_DON = (2, 6)
CHU = "ABCDEF"
# các ô phải giống hệt nhau thì mới trải chung một bàn được
PHAI_GIONG = {**{k: TEN_O[k] for k in ("kho_mm", "dai_ban_mm", "max_lop", "min_lop", "cat_du", "dau_ban_mm", "gia_cat_m")},
              "huong": "Hướng mảnh", "lop_chan": "Số lớp chẵn"}


def _doc(vao: Any, noi: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """(đơn đã kiểm đủ, đơn đọc với độ co bằng 0). Bản thứ hai cho rập đã phóng cỡ nhưng chưa bù co."""
    try:
        don = doc_don(vao)
        cd = {**(vao.get("cai_dat") or {}), "co_doc": 0, "co_ngang": 0}
        chua_co = doc_don({**vao, "cai_dat": cd, "co": [{**c, "co_doc": 0, "co_ngang": 0} for c in vao["co"]]})
    except LoiDon as e:
        raise LoiDon(f"{noi}: {e}") from None
    return don, chua_co


def _ten_co(chu: str, ten: str, da_co: set[str]) -> str:
    """"A·<tên cỡ>", không quá 20 ký tự (don.py cắt ở đó) và không trùng."""
    moi, i = f"{chu}·{ten}"[:20].strip(), 1
    while moi in da_co:
        i += 1
        duoi = f"~{i}"
        moi = f"{chu}·{ten}"[:20 - len(duoi)].strip() + duoi
    da_co.add(moi)
    return moi


def gop_don(ds_don: list[Any], ten: str = "") -> dict[str, Any]:
    """2 đến 6 thân đơn (dạng POST /api/jobs) thành một thân đơn `rap.sizes`. Không ghép được thì ném LoiDon."""
    if not isinstance(ds_don, list) or not SO_DON[0] <= len(ds_don) <= SO_DON[1]:
        raise LoiDon(f"Chọn từ {SO_DON[0]} đến {SO_DON[1]} đơn để ghép")
    doc, nhan = [], []
    for chu, vao in zip(CHU, ds_don):
        if not isinstance(vao, dict):
            raise LoiDon(f"Đơn {chu} không đúng dạng")
        nhan.append(f"đơn {chu} “{str(vao.get('ten') or '').strip()[:80] or 'không tên'}”")
        doc.append(_doc(vao, f"Đơn {chu}"))
    cds = [d["cai_dat"] for d, _ in doc]
    khac = []
    for k, o in PHAI_GIONG.items():
        lech = next((i for i, cd in enumerate(cds) if cd[k] != cds[0][k]), None)
        if lech is not None:
            gia = lambda v: ("có" if v else "không") if isinstance(v, bool) else v if isinstance(v, str) else f"{v:g}"  # noqa: E731
            khac.append(f"ô “{o}”: {nhan[0]} là {gia(cds[0][k])}, {nhan[lech]} là {gia(cds[lech][k])}")
    if khac:
        raise LoiDon("Không ghép được vì cài đặt khác nhau. " + "; ".join(khac) + ".")
    tong_co = sum(len(d["sizes"]) for d, _ in doc)
    if tong_co > GIOI_HAN["so_co"][1]:
        raise LoiDon(f"Đơn ghép có {tong_co} cỡ, tối đa {GIOI_HAN['so_co'][1]:g}. Hãy ghép ít đơn hơn.")
    sizes, co, ghi_chu, da_co = [], [], [], set()
    for chu, vao, (don, chua_co) in zip(CHU, ds_don, doc):
        for s, c in zip(chua_co["sizes"], vao["co"]):
            moi = _ten_co(chu, s["size"], da_co)
            sizes.append({"size": moi, "pieces": s["pieces"]})  # rập đã phóng cỡ; bù co để `doc_don` làm theo từng dòng
            co.append({"ten": moi, "so_luong": s["sets"], **{k: c.get(k, don["cai_dat"][k]) for k in ("co_doc", "co_ngang")}})
        ghi_chu += [f"Đơn {chu}: {x}" for x in chua_co["canh_bao"] if "tỉ lệ" in x or "phóng" in x]
    cd = {k: v for k, v in cds[0].items() if k != "max_lan_cat"}  # số lần cắt tối đa: tự tính theo đơn ghép
    cd["giay"] = max(x["giay"] for x in cds)
    cd["max_bo"] = min(x["max_bo"] for x in cds)
    if any(x["max_bo"] != cd["max_bo"] for x in cds):
        ghi_chu.append(f"Số bộ tối đa mỗi sơ đồ khác nhau giữa các đơn, đang lấy mức nhỏ nhất: {cd['max_bo']}.")
    for k in ("co_doc", "co_ngang"):  # mức chung chỉ để hiển thị; mỗi dòng cỡ đã mang mức riêng
        cd[k] = co[0][k] if all(c[k] == co[0][k] for c in co) else 0
    return {"ten": (str(ten or "").strip() or "Ghép: " + " + ".join(d["ten"] for d, _ in doc))[:80],
            "rap": {"sizes": sizes}, "ten_rap": f"Ghép {len(ds_don)} đơn", "co": co, "cai_dat": cd,
            "ghep": {"don": [d["ten"] for d, _ in doc], "canh_bao": ghi_chu}}


def _re_nhat(kq: dict[str, Any], gia_cat_m: float) -> dict[str, Any]:
    """Phương án rẻ nhất (không tính cách thường): vải, số lần cắt, chi phí quy ra mét vải."""
    cp = lambda p: p["tong_vai_m"] + gia_cat_m * p["so_lan_cat"]  # noqa: E731
    p = min((p for p in kq["phuong_an"] if p["id"] not in ("rieng", "kho")), key=cp)
    return {"vai_m": p["tong_vai_m"], "so_lan_cat": p["so_lan_cat"], "chi_phi": round(cp(p), 3)}


def so_gop(ds_don: list[Any], ra: Path, giay: float = 60, luong: int = 0) -> dict[str, Any]:
    """Tính từng đơn riêng rồi tính đơn ghép, cùng tổng thời gian; ghi vào `ra`, in và trả bảng so."""
    ghep = gop_don(ds_don)  # không ghép được thì báo ngay, khỏi tính
    n, (thap, cao) = len(ds_don), GIOI_HAN["giay"]
    moi_don = max(thap, min(giay, cao) / n)
    gia = ghep["cai_dat"]["gia_cat_m"]
    rieng = []
    for chu, vao in zip(CHU, ds_don):
        v = {**vao, "cai_dat": {**(vao.get("cai_dat") or {}), "giay": moi_don}}
        rieng.append({"don": chu, "ten": doc_don(v)["ten"], **_re_nhat(lap_ke_hoach(v, ra / f"don_{chu}", luong), gia)})
    tong = {k: round(sum(r[k] for r in rieng), 3) for k in ("vai_m", "so_lan_cat", "chi_phi")}
    ghep["cai_dat"]["giay"] = min(cao, moi_don * n)
    chung = _re_nhat(lap_ke_hoach(ghep, ra / "ghep", luong), gia)
    kq = {"gia_cat_m": gia, "giay_moi_don": moi_don, "giay_ghep": ghep["cai_dat"]["giay"], "tung_don": rieng,
          "rieng": tong, "ghep": chung, "chenh_chi_phi": round(chung["chi_phi"] - tong["chi_phi"], 3),
          "nen_ghep": chung["chi_phi"] < tong["chi_phi"]}
    ghi_json(ra / "so_gop.json", kq)
    print(f"{'':10s} {'vải (m)':>10s} {'lần cắt':>8s} {'chi phí (m)':>12s}")
    for ten, r in [*((f"  đơn {r['don']}", r) for r in rieng), ("Riêng", tong), ("Ghép", chung)]:
        print(f"{ten:10s} {r['vai_m']:10.2f} {r['so_lan_cat']:8d} {r['chi_phi']:12.2f}")
    print(f"{'Nên ghép' if kq['nen_ghep'] else 'Không nên ghép'}: ghép {'rẻ' if kq['nen_ghep'] else 'đắt'} hơn "
          f"{abs(kq['chenh_chi_phi']):.2f} m ({100 * abs(kq['chenh_chi_phi']) / tong['chi_phi']:.1f}%). "
          f"Chi phí = mét vải + {gia:g} m mỗi lần cắt. Mỗi bên chỉ chạy một lần, chênh nhỏ có thể do ngẫu nhiên.")
    print("Phần mềm không biết loại vải và màu: chỉ ghép khi cùng loại vải, cùng màu, cùng cây vải.")
    return kq


def main() -> int:
    """Dòng lệnh; mã thoát 2 khi đơn sai hoặc không ghép được."""
    ap = argparse.ArgumentParser(description="So cắt riêng với cắt chung nhiều đơn")
    ap.add_argument("don", nargs="+", help="2 đến 6 file đơn JSON (thân POST /api/jobs)")
    ap.add_argument("--ra", required=True, help="thư mục ghi kết quả")
    ap.add_argument("--giay", type=float, default=60, help="tổng thời gian mỗi bên, giây")
    ap.add_argument("--luong", type=int, default=0, help="số luồng, 0 = mọi nhân")
    a = ap.parse_args()
    for f in (sys.stdout, sys.stderr):
        f.reconfigure(encoding="utf-8")
    try:
        so_gop([json.loads(Path(f).read_text(encoding="utf-8-sig")) for f in a.don], Path(a.ra), a.giay, a.luong)
    except (LoiDon, json.JSONDecodeError) as e:
        print(f"Lỗi: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
