"""Sửa sơ đồ bằng tay: dời hoặc quay mảnh trên trang web, kiểm lại bằng đúng bộ kiểm của bản tự động rồi mới lưu."""
from __future__ import annotations

import copy
import json
import math
import re
from pathlib import Path
from typing import Any

from ke_hoach.chay import ghi_json
from ke_hoach.don import LoiDon, _so
from ke_hoach.kho_cuon import doi_dai
from src.so_do import kiem_tra


def ap_dung(sd: dict[str, Any], sizes: list[dict[str, Any]], doi: Any) -> list[dict[str, Any]]:
    """Các mảnh sau khi sửa. `doi`: {"<số thứ tự mảnh>": [dx, dy, quay]}; tính từ rập gốc nên không cộng dồn sai số."""
    if not isinstance(doi, dict) or not all(re.fullmatch(r"\d{1,5}", str(k)) and int(k) < len(sd["manh"]) for k in doi):
        raise LoiDon("Danh sách mảnh cần dời không đúng dạng")
    goc = {(s["size"], p["id"]): p for s in sizes for p in s["pieces"]}
    manh = copy.deepcopy(sd["manh"])
    for k, x in doi.items():
        if not isinstance(x, (list, tuple)) or len(x) != 3 or not isinstance(x[2], bool):
            raise LoiDon("Danh sách mảnh cần dời không đúng dạng")
        dx, dy = (_so(v, "Độ dời") for v in x[:2])
        if max(abs(dx), abs(dy)) > 1e5:
            raise LoiDon("Mảnh bị dời quá xa")
        m = manh[int(k)]
        if "tam" in m:
            m["tam"] = [m["tam"][0] + dx, m["tam"][1] + dy]
            continue
        d, a = m["dinh"], goc[m["co"], m["id"]]["vertices"]
        n = len(a)
        # góc quay từ rập gốc, tính trên mọi đỉnh; gần 0 hay 180 thì lấy đúng 0 hay 180
        (ax, ay), (bx, by) = ((sum(p[0] for p in q) / n, sum(p[1] for p in q) / n) for q in (a, d))
        t = math.atan2(sum((p[0] - ax) * (q[1] - by) - (p[1] - ay) * (q[0] - bx) for p, q in zip(a, d)),
                       sum((p[0] - ax) * (q[0] - bx) + (p[1] - ay) * (q[1] - by) for p, q in zip(a, d)))
        c, s = math.cos(t), math.sin(t)
        if abs(s) < 1e-6:
            c, s = math.copysign(1.0, c), 0.0
        if x[2]:  # quay nửa vòng quanh tâm khung bao, nên khung bao đứng yên
            xs, ys = [p[0] for p in d], [p[1] for p in d]
            c, s, bx, by = -c, -s, min(xs) + max(xs) - bx, min(ys) + max(ys) - by
            m["nguoc"] = not m["nguoc"]
        m["dinh"] = [[round(bx + dx + c * (p[0] - ax) - s * (p[1] - ay), 9), round(by + dy + s * (p[0] - ax) + c * (p[1] - ay), 9)] for p in a]
    return manh


def kiem(don: dict[str, Any], sd: dict[str, Any], manh: list[dict[str, Any]]) -> dict[str, Any]:
    """{"hop_le", "dai_mm", "do_phu", "cham": số thứ tự các mảnh phạm lỗi, "loi": [câu cho người dùng]}."""
    cd = don["cai_dat"]
    dat = [{"size": m["co"], "set_id": m["bo"], "piece_id": m["id"], **({"center": m["tam"]} if "tam" in m else {"vertices": m["dinh"]})} for m in manh]
    b = kiem_tra({"W": sd["W"], "huong": cd["huong"],  # khổ của chính sơ đồ: đơn theo kho cuộn có sơ đồ rộng hơn khổ của đơn
                  "sizes": [{**s, "sets": sd["bo"][s["size"]]} for s in don["sizes"] if sd["bo"].get(s["size"])]}, {"placements": dat})
    cham, loi = set(), []
    for e in b["errors"]:
        so = [int(x) for x in re.findall(r"mảnh (\d+)|và (\d+)", e) for x in x if x]
        cham |= set(so)
        ten = " và ".join(f"{manh[i]['id']} ({manh[i]['co']}, bộ {manh[i]['bo']})" for i in so)
        if "khe" in e:
            loi.append(f"{ten} cách nhau chưa đủ 1 mm.")
        elif "khổ vải" in e:
            loi.append(f"{ten} nằm ngoài khổ vải.")
        elif "xoay 180" in e:
            loi.append(f"{ten} bị quay ngược, đơn này chỉ cho một chiều.")
        elif "ngược chiều" in e:
            loi.append("Có bộ bị lẫn mảnh xuôi và mảnh ngược.")
        else:
            loi.append(e)
    toi_da = cd["dai_ban_mm"] - cd["dau_ban_mm"]
    if b["length"] > toi_da + 1e-6:
        loi.append(f"Sơ đồ dài {b['length'] / 1000:.2f} m, quá bàn (tối đa {toi_da / 1000:.2f} m).".replace(".", ",", 1))
    return {"hop_le": not loi, "dai_mm": b["length"], "do_phu": b["density"], "cham": sorted(cham), "loi": loi[:20]}


def luu(thu_muc: Path, don: dict[str, Any], kq: dict[str, Any], sd: dict[str, Any], manh: list[dict[str, Any]], b: dict[str, Any]) -> str:
    """Ghi bản sửa thành sơ đồ mới, thay vào mọi phương án đang dùng sơ đồ cũ. Trả về mã mới; bản cũ vẫn còn trên đĩa.

    Sơ đồ dài ra làm một cuộn không còn đủ vải thì bỏ phương án "kho" và ghi `b["bo_kho"] = True`.
    """
    so = max(int(f.stem[1:]) for f in (thu_muc / "so-do").glob("s*.json")) + 1
    ma = f"s{so}"
    ghi_json(thu_muc / "so-do" / f"{ma}.json", {**sd, "id": ma, "dai_mm": b["dai_mm"], "manh": manh, "sua_tu": sd["id"]})
    cd = don["cai_dat"]
    for p in kq["phuong_an"]:
        truoc = p["tong_vai_m"]
        for s in p["so_do"]:
            if s["id"] == sd["id"]:
                s.update(id=ma, dai_mm=round(b["dai_mm"], 1), do_phu=round(b["do_phu"], 4), sua_tay=True,
                         vai_m=round(s["tong_lop"] * (b["dai_mm"] + cd["dau_ban_mm"]) / 1000, 3))
        p["tong_vai_m"] = round(sum(s["vai_m"] for s in p["so_do"]), 3)
        p["do_phu"] = round(p["do_phu"] * truoc / p["tong_vai_m"], 4)
        if p["id"] == "kho" and any(s["id"] == ma for s in p["so_do"]) and not doi_dai(p, cd["dau_ban_mm"]):
            b["bo_kho"] = True
    if b.get("bo_kho"):
        kq["phuong_an"] = [p for p in kq["phuong_an"] if p["id"] != "kho"]
    bang = thu_muc / "bang_so_do.json"
    if bang.is_file():
        ds = json.loads(bang.read_text(encoding="utf-8"))
        ghi_json(bang, [{**x, "id": ma, "dai_mm": b["dai_mm"]} if x["id"] == sd["id"] else x for x in ds])
    ghi_json(thu_muc / "ket_qua.json", kq)
    return ma
