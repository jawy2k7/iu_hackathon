"""Kiểm hợp lệ toàn bộ bộ dữ liệu Train-v1 và ghi thống kê.

Mỗi size của mỗi đơn được ghép thành đề cuộc thi {"L","W","pieces"} rồi kiểm bằng `src.verifier.check_input`
(đúng cam kết dữ liệu của đề: đa giác đơn, ngược chiều kim đồng hồ, <=30 loại, <=40 mảnh, 3-256 đỉnh, <=6 chữ số thập phân,
bán kính nguyên >= 1). Ngoài ra kiểm: schema đơn, SHA-256 theo MANIFEST, mảnh vừa khổ vải (trừ ca "khong_vua"), tỷ lệ chia tập.

Chạy:  python -m benchmarks.train_v1.kiem_train ket_qua/train_v1  [--thong-ke ket_qua/train_v1/THONG_KE.md]
Mã thoát 0 = sạch, 1 = có lỗi.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

GOC = Path(__file__).resolve().parents[2]
for p in (GOC, GOC.parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from benchmarks.train_v1.mau_rap import be_rong_nho_nhat  # noqa: E402
from benchmarks.train_v1.sinh_train import KIEU_BIEN, rap_cat  # noqa: E402
from src.verifier import check_input  # noqa: E402

KHOA_BAT_BUOC = ("schema", "id", "family", "fabric", "constraints", "targets", "sizes", "split")


def de_cuoc_thi(don: dict, size: dict) -> dict:
    """Đề cuộc thi tương ứng một size của đơn (khổ 6000 x W; L không ảnh hưởng tới cam kết dữ liệu)."""
    return {"L": 6000, "W": don["fabric"]["width_W_mm"], "pieces": size["pieces"]}


def kiem_don(don: dict) -> list[str]:
    loi: list[str] = []
    for k in KHOA_BAT_BUOC:
        if k not in don:
            loi.append(f"thiếu khóa {k}")
    if loi:
        return loi
    W = don["fabric"]["width_W_mm"]
    c = don["constraints"]
    if c["rotation_mode"] not in ("per_set_one_way", "all_one_way", "free"):
        loi.append(f"rotation_mode lạ: {c['rotation_mode']}")
    if (c["rotation_mode"] == "free") != (c["allowed_angles_deg"] is None):
        loi.append("allowed_angles_deg không khớp rotation_mode")
    if c["max_length_mm"] < 1 or c["max_layers"] < 1 or (c["max_sets_per_marker"] is not None and c["max_sets_per_marker"] < 1):
        loi.append("maxL/maxN/lớp phải >= 1")
    if not don["sizes"]:
        loi.append("đơn không có size")
    tong = 0
    ten_size = set()
    vo_nghiem = don.get("meta", {}).get("du_kien_khong_giai_duoc")
    for s in don["sizes"]:
        ten = f"size {s['name']}"
        tong += s["demand"]
        if s["name"] in ten_size:
            loi.append(f"trùng tên {ten}")
        ten_size.add(s["name"])
        if s["demand"] < 1 or s["demand"] % c["layer_step"]:
            loi.append(f"{ten}: demand phải >= 1 và là bội của layer_step")
        cat = rap_cat(don, s)
        for loai, manh in (("rập gốc", s["pieces"]), ("rập đã bù co", cat)):
            loi += [f"{ten} ({loai}): {v}" for v in check_input({**de_cuoc_thi(don, s), "pieces": manh})]
        for p in [] if vo_nghiem else cat:
            v = p.get("vertices") or [[-p["radius"]] * 2, [p["radius"]] * 2]
            dai, rong = (max(q[i] for q in v) - min(q[i] for q in v) for i in (0, 1))
            if c["rotation_mode"] == "free":
                rong = be_rong_nho_nhat([tuple(q) for q in v]) if "vertices" in p else rong
            elif dai > c["max_length_mm"] - c["end_loss_mm"]:
                loi.append(f"{ten} mảnh {p['id']} dài {dai:.0f} mm, quá maxL")
            if rong > W - 1:
                loi.append(f"{ten} mảnh {p['id']} rộng {rong:.0f} mm, không lọt khổ {W}")
    if tong != don["targets"]["total_sets"]:
        loi.append("targets.total_sets không khớp tổng demand")
    return loi


def kiem_chia_tap(dons: list[dict]) -> list[str]:
    """Không rập thật nào nằm ở hai đơn; đề đội giữ riêng chỉ ở holdout; mỗi kiểu biên có ở cả ba tập (khi bộ đủ lớn)."""
    loi: list[str] = []
    rap = Counter(d["meta"]["nguon_train"] for d in dons if "nguon_train" in d["meta"])
    loi += [f"rập {f} dùng ở {n} đơn" for f, n in rap.items() if n > 1]
    chia = json.loads((GOC.parent / "solver_cpp" / "tools" / "mr2_split.json").read_text(encoding="utf-8"))
    giu = {f"set_{i:06d}.json" for i in chia["giu_rieng"]}
    loi += [f"{d['id']}: đề giữ riêng {d['meta']['nguon_train']} nằm ở {d['split']}" for d in dons
            if d["meta"].get("nguon_train") in giu and d["split"] != "holdout"]
    bien = defaultdict(set)
    for d in dons:
        if "kieu_bien" in d["meta"]:
            bien[d["meta"]["kieu_bien"]].add(d["split"])
    if len(dons) >= 1000:
        loi += [f"kiểu biên {k} chỉ có ở {sorted(bien[k])}" for k in KIEU_BIEN if len(bien[k]) < 3]
    return loi


def chay(thu_muc: Path, thong_ke: Path | None) -> int:
    man = json.loads((thu_muc / "MANIFEST.json").read_text(encoding="utf-8"))
    tong_loi = 0
    dem_ho: Counter = Counter()
    dem_tap: Counter = Counter()
    so_size, so_loai, so_manh, so_dinh, tong_bo = [], [], [], [], []
    che_do: Counter = Counter()
    theo_ho: dict[str, list[float]] = defaultdict(list)
    dons = []
    for m in man["files"]:
        f = thu_muc / "orders" / f"{m['id']}.json"
        raw = f.read_bytes()
        if hashlib.sha256(raw).hexdigest() != m["sha256"]:
            print(f"{m['id']}: SHA-256 không khớp MANIFEST")
            tong_loi += 1
        don = json.loads(raw)
        dons.append(don)
        loi = kiem_don(don)
        if loi:
            tong_loi += len(loi)
            print(f"{m['id']} [{don['family']}]: " + "; ".join(loi[:4]))
        dem_ho[don["family"]] += 1
        dem_tap[don["split"]] += 1
        che_do[don["constraints"]["rotation_mode"]] += 1
        so_size.append(len(don["sizes"]))
        tong_bo.append(don["targets"]["total_sets"])
        for s in don["sizes"]:
            so_loai.append(s["n_types"])
            so_manh.append(s["n_pieces"])
            so_dinh += [len(p["vertices"]) for p in s["pieces"] if "vertices" in p]
            theo_ho[don["family"]].append(s["n_types"])
    for e in kiem_chia_tap(dons):
        tong_loi += 1
        print("chia tập: " + e)
    n = len(man["files"])
    print(f"{n} đơn, {tong_loi} lỗi")
    if thong_ke:
        d = sorted(so_dinh)
        dong = [f"# Thống kê Train-v1 ({n} đơn)", "", f"- Lỗi kiểm hợp lệ: **{tong_loi}**", "",
                "| Họ | Số đơn | Loại mảnh/size (TB) |", "|---|---:|---:|"]
        dong += [f"| {h} | {c} | {st.mean(theo_ho[h]):.1f} |" for h, c in sorted(dem_ho.items())]
        dong += ["", f"Chia tập: " + ", ".join(f"{k} {v}" for k, v in sorted(dem_tap.items())),
                 f"Chế độ xoay: " + ", ".join(f"{k} {v}" for k, v in sorted(che_do.items())),
                 f"Số size/đơn: min {min(so_size)}, TB {st.mean(so_size):.1f}, max {max(so_size)}",
                 f"Loại mảnh/size: min {min(so_loai)}, TB {st.mean(so_loai):.1f}, max {max(so_loai)}",
                 f"Mảnh/bộ: min {min(so_manh)}, TB {st.mean(so_manh):.1f}, max {max(so_manh)}",
                 f"Đỉnh/đa giác: min {d[0]}, trung vị {d[len(d)//2]}, p95 {d[int(len(d)*.95)]}, max {d[-1]}",
                 f"Tổng số bộ/đơn: min {min(tong_bo)}, trung vị {sorted(tong_bo)[n//2]}, max {max(tong_bo)}"]
        thong_ke.write_text("\n".join(dong) + "\n", encoding="utf-8")
        print(f"Đã ghi {thong_ke}")
    return 1 if tong_loi else 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", type=Path)
    ap.add_argument("--thong-ke", type=Path, default=None)
    a = ap.parse_args()
    sys.exit(chay(a.thu_muc, a.thong_ke))


if __name__ == "__main__":
    main()
