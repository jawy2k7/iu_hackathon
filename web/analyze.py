"""Phân tích một lời giải: số liệu thô + bảng hiển thị + tóm tắt cho bảng lịch sử.

Thêm chỉ số mới: tính trong `phan_tich` (ghi vào `so`), thêm một dòng vào `bang`, và nếu muốn hiện trong
bảng lịch sử thì thêm vào LICH_SU_COT và `tom_tat`.
"""
from __future__ import annotations

import math
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.bounds import proven_upper_bound  # noqa: E402
from src.verifier import fit_rigid, load_problem, verify  # noqa: E402

GOC_THAM_CHIEU = 8.0  # chuẩn xưởng may của đội: so mọi phiên bản với mốc 8°

# Cột của bảng lịch sử: (khóa trong tom_tat, tiêu đề)
LICH_SU_COT: tuple[tuple[str, str], ...] = (
    ("luc", "Lúc"),
    ("phien_ban", "Phiên bản"),
    ("de", "Đề"),
    ("time", "Giờ đặt"),
    ("khe", "Khe"),
    ("n", "Số bộ"),
    ("can", "Cận trên"),
    ("dat", "Đạt/cận"),
    ("dung_vai", "Dùng vải"),
    ("dai", "Dài dùng"),
    ("lech", "Lệch > 8°"),
    ("hop_le", "Verifier"),
    ("t_thuc", "Chạy thực"),
)


def _goc_lech_truc(deg: float) -> float:
    """Độ lệch so với trục gần nhất (bội số 90°), trong [0, 45]."""
    return abs((deg + 45.0) % 90.0 - 45.0)


def _doc_log(log_text: str) -> dict[str, str]:
    """Lấy cách chia nhân và kết quả từng luồng từ log --verbose của solve.py (không có thì bỏ trống)."""
    out = {}
    m = re.search(r"ghép C\+\+/Python \(([^)]*)\): C\+\+ (\d+) luồng, Python (\d+) tiến trình", log_text)
    if m:
        out["chia_nhan"] = f"C++ {m.group(2)} luồng, Python {m.group(3)} tiến trình ({m.group(1)})"
    m = re.search(r"^luồng: (.+?); chọn (\S+)", log_text, re.M)
    if m:
        out["tung_luong"] = f"{m.group(1)} → chọn {m.group(2)}"
    return out


def phan_tich(inp: dict[str, Any], out: dict[str, Any], khe: float, version: dict[str, Any],
              t_dat: float, t_thuc: float, log_text: str = "", ten_de: str = "") -> tuple[dict, dict]:
    """Trả về (kết quả cho giao diện, báo cáo verifier). `version` là dict của config.Version."""
    rep = verify(inp, out, gap=khe)
    L, W, types = load_problem(inp)
    tl = list(types.values())
    try:
        can = int(proven_upper_bound(L, W, tl, gap=khe)["best"])
    except Exception:
        can = None
    set_area = rep["set_area"]
    n = rep["n"]

    xmax, lech = 0.0, []
    for p in out.get("placements", []):
        t = types.get(p.get("piece_id"))
        if t is None:
            continue
        if t.pts is None:
            xmax = max(xmax, float(p["center"][0]) + t.radius)
            continue
        v = [(float(x), float(y)) for x, y in p["vertices"]]
        xmax = max(xmax, max(x for x, _ in v))
        if len(v) == len(t.pts):
            lech.append(_goc_lech_truc(math.degrees(fit_rigid(t, v)[2])))
    gioi_han = version.get("gioi_han_goc")
    nguong = gioi_han if gioi_han is not None else GOC_THAM_CHIEU
    so_lech = sum(1 for a in lech if a > nguong + 1e-6)
    lg = _doc_log(log_text)

    so = {
        "n": n, "can": can, "dat": (n / can) if can else None,
        "dung_vai": rep["utilization"], "WA_m2": rep["WA"] / 1e6,
        "dai_dung": xmax, "mat_do_doan": (n * set_area / (xmax * W)) if xmax > 0 else None,
        "so_loai": len(tl), "manh_bo": sum(t.quantity for t in tl), "so_manh": rep["num_placements"],
        "khe": khe, "khe_min": rep["min_gap"], "hop_le": rep["valid"], "so_loi": len(rep["errors"]),
        "lech_max": max(lech) if lech else 0.0, "so_lech": so_lech, "nguong_lech": nguong,
        "t_dat": t_dat, "t_thuc": t_thuc, "L": L, "W": W, **lg,
    }

    def row(nhom: str, ten: str, gia_tri: str, ghi_chu: str = "", trang_thai: str = "") -> dict:
        return {"nhom": nhom, "ten": ten, "gia_tri": gia_tri, "ghi_chu": ghi_chu, "trang_thai": trang_thai}

    pct = lambda x: f"{x * 100:.2f} %" if x is not None else "—"
    bang = [
        row("Kết quả", "Số bộ xếp được", str(n), "chỉ tính bộ đầy đủ, hợp lệ", "chinh"),
        row("Kết quả", "Cận trên đã chứng minh", str(can) if can is not None else "—",
            f"không thể xếp quá số bộ này với khe {khe:g} mm"),
        row("Kết quả", "Đạt so với cận", pct(so["dat"])),
        row("Kết quả", "Tỉ lệ dùng vải", pct(rep["utilization"]), f"diện tích mảnh / diện tích tấm {L:g} × {W:g} mm"),
        row("Kết quả", "Vải thừa (WA)", f"{so['WA_m2']:.3f} m²", "tiêu chí phụ của đề, càng nhỏ càng tốt"),
        row("Kết quả", "Chiều dài vải đã dùng", f"{xmax:.1f} mm",
            f"{xmax / L * 100:.1f} % chiều dài; còn trống {max(0.0, L - xmax):.1f} mm ở cuối tấm"),
        row("Kết quả", "Mật độ trên đoạn đã dùng", pct(so["mat_do_doan"]), "diện tích mảnh / (chiều dài đã dùng × W)"),
        row("Đề", "File đề", ten_de or "—"),
        row("Đề", "Số loại mảnh / mảnh mỗi bộ", f"{len(tl)} / {so['manh_bo']}"),
        row("Đề", "Số mảnh đã đặt", str(rep["num_placements"])),
        row("Kiểm tra", "Verifier (khe " + f"{khe:g} mm)",
            "Hợp lệ" if rep["valid"] else f"{len(rep['errors'])} lỗi",
            "" if rep["valid"] else "; ".join(e["message"] for e in rep["errors"][:3]),
            "tot" if rep["valid"] else "xau"),
        row("Kiểm tra", "Khe nhỏ nhất thực tế",
            f"{rep['min_gap']:.4f} mm" if rep["min_gap"] is not None else f"> {khe + 2:g} mm",
            f"yêu cầu ≥ {khe:g} mm"),
        row("Kiểm tra", "Góc lệch trục lớn nhất", f"{so['lech_max']:.2f}°", "so với bội số 90° gần nhất"),
        row("Kiểm tra", f"Số mảnh lệch trục > {nguong:g}°", str(so_lech),
            "phiên bản có giới hạn góc: phải bằng 0" if gioi_han is not None else "phiên bản xoay tự do: chỉ để so sánh",
            ("tot" if so_lech == 0 else "xau") if gioi_han is not None else ""),
        row("Chạy", "Phiên bản", version.get("ten", "—"), " ".join(version.get("args", ()))),
        row("Chạy", "Chia nhân", lg.get("chia_nhan", "—")),
        row("Chạy", "Kết quả từng luồng", lg.get("tung_luong", "—"), "cpp = luồng C++, số = tiến trình Python"),
        row("Chạy", "Thời gian đặt / chạy thực", f"{t_dat:g} s / {t_thuc:.1f} s", "chạy thực tính cả khởi động"),
    ]
    tom_tat = {
        "n": str(n), "can": str(can) if can is not None else "—", "dat": pct(so["dat"]),
        "dung_vai": pct(rep["utilization"]), "dai": f"{xmax:.0f}", "lech": str(so_lech),
        "hop_le": "Hợp lệ" if rep["valid"] else f"{len(rep['errors'])} lỗi", "t_thuc": f"{t_thuc:.1f} s",
    }
    return {"so_lieu": so, "bang": bang, "tom_tat": tom_tat}, rep
