"""Một bản vẽ cho đơn hàng nhiều cỡ: số bộ mỗi cỡ cho sẵn, tìm chiều dài vải ngắn nhất.

Đơn hàng (JSON):
    {"W": 1500, "max_L": 12000, "huong": "moi_bo",
     "sizes": [{"size": "S", "sets": 5, "pieces": [{"id", "quantity", "vertices" | "radius"}]}]}
`huong`: mot_chieu (mọi mảnh 0 độ), moi_bo (mỗi quần một chiều, 0 hoặc 180 độ),
manh_180 (từng mảnh 0 hoặc 180 độ), tu_do (góc bất kỳ). `max_L` có thể bỏ trống.
Tùy chọn theo xưởng: `"khe": 0.5` ở đơn (mm, mặc định 1) và `"khac_chieu": true` ở từng mảnh khuất, để với moi_bo
mảnh đó được 0 hoặc 180 độ riêng, không theo chiều của bộ (vẫn đúng canh sợi).

Kết quả: {"length", "W", "density", "fits_max_L", "placements": [{"size", "set_id", "piece_id", "vertices" | "center"}]}

Lõi C++ (solver_cpp, lệnh `nest so-do`) tìm bản vẽ; `kiem_tra` ở đây kiểm lại bằng mã Python
độc lập (khe, khổ vải, đủ số bộ, hướng từng bộ) trước khi ghi file.

Chạy:
    uv run python -m src.so_do don.json ra.json --time 290
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from src.ghep_cpp import tim_hoac_build_cpp
from src.verifier import EPS, GAP, PieceType, Shape, fit_rigid, shape_distance

HUONG = ("mot_chieu", "moi_bo", "manh_180", "tu_do")
EPS_GOC = 1e-6  # rad


def _loai_manh(don: dict[str, Any]) -> dict[tuple[str, str], PieceType]:
    """(cỡ, id mảnh) -> PieceType; báo ValueError nếu trùng tên cỡ hoặc mảnh."""
    loai: dict[tuple[str, str], PieceType] = {}
    for co in don["sizes"]:
        for m in co["pieces"]:
            k = (co["size"], m["id"])
            if k in loai:
                raise ValueError(f"trùng mảnh {k}")
            if "vertices" in m:
                loai[k] = PieceType(m["id"], m["quantity"], pts=[(float(x), float(y)) for x, y in m["vertices"]])
            else:
                loai[k] = PieceType(m["id"], m["quantity"], radius=float(m["radius"]))
    return loai


def kiem_tra(don: dict[str, Any], kq: dict[str, Any], gap: float | None = None) -> dict[str, Any]:
    """Kiểm tra bản vẽ. Trả về {valid, errors, length, density, min_gap}; length là chiều dài đo lại.

    `gap` bỏ trống thì lấy `khe` của đơn (mặc định 1 mm).
    """
    gap = float(don.get("khe", GAP)) if gap is None else gap
    khac_chieu = {(c["size"], m["id"]) for c in don["sizes"] for m in c["pieces"] if m.get("khac_chieu") is True}
    loi: list[str] = []
    loai = _loai_manh(don)
    W, huong = float(don["W"]), don.get("huong", "moi_bo")
    dem: Counter = Counter()
    goc_bo: dict[tuple[str, int], set[int]] = defaultdict(set)
    hinh: list[Shape] = []
    for i, p in enumerate(kq["placements"]):
        k = (p["size"], p["piece_id"])
        t = loai.get(k)
        if t is None:
            loi.append(f"mảnh lạ {k}")
            continue
        dem[(p["size"], p["set_id"], p["piece_id"])] += 1
        if t.pts is None:
            hinh.append(Shape(i, center=(float(p["center"][0]), float(p["center"][1])), r=t.radius))
            continue
        q = [(float(x), float(y)) for x, y in p["vertices"]]
        if len(q) != len(t.pts):
            loi.append(f"mảnh {i}: sai số đỉnh")
            continue
        khop, lech, goc = fit_rigid(t, q)
        if lech > EPS:
            loi.append(f"mảnh {i}: méo hoặc bị lật ({lech:.2e} mm)")
        hinh.append(Shape(i, pts=khop))
        if huong != "tu_do":
            if abs(goc) <= EPS_GOC:
                chieu = 0
            elif math.pi - abs(goc) <= EPS_GOC:
                chieu = 180
            else:
                loi.append(f"mảnh {i}: góc {math.degrees(goc):.4f} độ, chỉ được 0 hoặc 180")
                continue
            if huong == "mot_chieu" and chieu:
                loi.append(f"mảnh {i}: xoay 180 độ ở chế độ một chiều")
            if k not in khac_chieu:
                goc_bo[(p["size"], p["set_id"])].add(chieu)
    if huong == "moi_bo":
        loi += [f"bộ {b}: có mảnh ngược chiều nhau" for b, g in goc_bo.items() if len(g) > 1]
    can = Counter({(c["size"], s, m["id"]): m["quantity"]
                   for c in don["sizes"] for s in range(1, c["sets"] + 1) for m in c["pieces"]})
    if dem != can:
        loi.append(f"sai số lượng: thiếu {sum((can - dem).values())}, thừa {sum((dem - can).values())} mảnh")

    dai = max((h.maxx for h in hinh), default=0.0)
    for h in hinh:
        if h.minx < -EPS or h.miny < -EPS or h.maxy > W + EPS:
            loi.append(f"mảnh {h.idx}: ra ngoài khổ vải")
    khe = gap + 1.0
    hinh.sort(key=lambda h: h.minx)
    song: list[Shape] = []  # quét theo x: chỉ so với mảnh còn trong tầm khe
    for h in hinh:
        song = [s for s in song if s.maxx + khe >= h.minx]
        for s in song:
            if s.miny - khe <= h.maxy and h.miny - khe <= s.maxy:
                d = shape_distance(s, h, gap + 1.0)
                khe = min(khe, d)
                if d < gap - EPS:
                    loi.append(f"mảnh {s.idx} và {h.idx}: khe {d:.6f} < {gap} mm")
        song.append(h)
    dt = sum(c["sets"] * m["quantity"] * loai[(c["size"], m["id"])].area for c in don["sizes"] for m in c["pieces"])
    return {"valid": not loi, "errors": loi, "length": dai, "density": dt / (dai * W) if dai else 0.0, "min_gap": khe}


def giai(don: dict[str, Any], time_s: float = 290.0, threads: int = 0, seed: int = 1,
         extra: list[str] | None = None, nest: str | None = None, log: bool = False) -> dict[str, Any]:
    """Gọi lõi C++ lập bản vẽ rồi kiểm tra lại; RuntimeError nếu lõi lỗi hoặc bản vẽ không hợp lệ."""
    if don.get("huong", "moi_bo") not in HUONG:
        raise ValueError(f"huong phải là một trong {HUONG}")
    exe = nest or tim_hoac_build_cpp()
    if not exe:
        raise RuntimeError("không có lõi C++: chạy sh solver_cpp/build.sh")
    with tempfile.TemporaryDirectory() as tam:
        vao, ra = Path(tam) / "don.json", Path(tam) / "ra.json"
        vao.write_text(json.dumps(don), encoding="utf-8")
        lenh = [exe, "so-do", str(vao), str(ra), "--time", str(time_s), "--threads", str(threads),
                "--seed", str(seed), *(extra or [])]
        r = subprocess.run(lenh, stderr=None if log else subprocess.PIPE, text=True, encoding="utf-8",
                           timeout=time_s + 60)
        if r.returncode:
            raise RuntimeError(f"lõi C++ lỗi {r.returncode}: {(r.stderr or '').strip()[-300:]}")
        kq = json.loads(ra.read_text(encoding="utf-8"))
    bao = kiem_tra(don, kq)
    if not bao["valid"]:
        raise RuntimeError("bản vẽ không hợp lệ: " + "; ".join(bao["errors"][:3]))
    kq["min_gap"] = bao["min_gap"]
    return kq


def main() -> int:
    """Đọc đơn hàng, lập bản vẽ, ghi kết quả."""
    ap = argparse.ArgumentParser(description="Một bản vẽ cho đơn hàng nhiều cỡ")
    ap.add_argument("don")
    ap.add_argument("ra")
    ap.add_argument("--time", type=float, default=290.0, help="giây (mặc định 290, tức dưới 5 phút)")
    ap.add_argument("--threads", type=int, default=0, help="0 = mọi luồng")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--huong", choices=HUONG, help="ghi đè chế độ hướng trong đơn")
    a = ap.parse_args()
    don = json.loads(Path(a.don).read_text(encoding="utf-8-sig"))
    if a.huong:
        don["huong"] = a.huong
    kq = giai(don, a.time, a.threads, a.seed, log=True)
    Path(a.ra).write_text(json.dumps(kq), encoding="utf-8")
    so_bo = sum(c["sets"] for c in don["sizes"])
    print(f"Dài {kq['length']:.1f} mm, độ phủ {100 * kq['density']:.2f}%, "
          f"{kq['length'] / 1000 / so_bo:.4f} m vải/quần, khe nhỏ nhất {kq['min_gap']:.4f} mm"
          + ("" if kq["fits_max_L"] else " — VƯỢT max_L"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
