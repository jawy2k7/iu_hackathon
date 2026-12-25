"""Tổng hợp và vẽ kết quả của do_kho.py (chênh lệch ghép cặp trên cùng đơn, cùng máy).

Chạy: uv run --with matplotlib python benchmarks/kho_cuon/ve.py benchmarks/kho_cuon/ket_qua/kho_p*.jsonl --out results/fig/kho_cuon.png
"""
from __future__ import annotations

import argparse
import json
import statistics as st
from pathlib import Path

XANH, CAM, VANG, CHU, NHAT = "#2a78d6", "#eb6834", "#eda100", "#0b0b0b", "#52514e"
TEN = {"denim/ao_khoac": "Áo khoác", "denim/ong_rong": "Quần ống rộng", "denim/short_nam": "Short nam", "denim/short_nu": "Short nữ",
       "denim/so_mi": "Sơ mi", "denim/tre_em": "Quần trẻ em", "denim/vay_chu_a": "Váy chữ A", "denim/yem": "Yếm", "stress/r01_quan_jean": "Quần jean",
       "stress/r02_quan_jean_nho": "Quần jean nhỏ", "stress/r03_quan_short": "Quần short"}


def doc(files: list[str]) -> list[dict]:
    """Các đơn chạy đủ hai cách; in ra đơn hỏng hoặc đơn mà mốc không đủ vải."""
    tot = []
    for f in files:
        for dong in Path(f).read_text(encoding="utf-8").splitlines():
            d = json.loads(dong)
            ten = f"{d['rap']} {d['met']} ±{d['lech']:g}"
            if "loi" in d["kho"] or "loi" in d["moc"]:
                print("hỏng:", ten, d["kho"].get("loi"), d["moc"].get("loi"))
            elif d["kho"]["thieu_bo"] or not d["moc"]["chia_sau"]:
                print("thiếu vải:", ten, "kho thiếu", d["kho"]["thieu_bo"], "bộ; mốc", "chia được" if d["moc"]["chia_sau"] else "không chia được")
            else:
                tot.append(d)
    return tot


def lech(d: dict, moc: str = "chia_sau") -> float:
    """Chi phí ít hơn mốc bao nhiêu phần trăm (dương là tốt)."""
    return 100 * (1 - d["kho"]["chi_phi_m"] / d["moc"][moc]["chi_phi_m"])


def tb(x: list[float]) -> str:
    return f"{st.mean(x):+.2f} ± {st.stdev(x) / len(x) ** 0.5 if len(x) > 1 else 0:.2f} (n={len(x)}, tốt hơn {sum(v > 0 for v in x)})"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out")
    a = ap.parse_args()
    ds = doc(a.files)
    print("so với chia cuộn tối ưu sau khi lập kế hoạch, %:", tb([lech(d) for d in ds]))
    for met in sorted({d["met"] for d in ds}):
        for l in sorted({d["lech"] for d in ds}):
            if x := [lech(d) for d in ds if (d["met"], d["lech"]) == (met, l)]:
                print(f"  đơn {met} m, khổ ±{l:g} cm:", tb(x))
    co = [d for d in ds if not d["moc"]["lan_luot"]["thieu_bo"]]
    print("so với lấy cuộn theo danh sách, %:", tb([lech(d, "lan_luot") for d in co]))
    if not a.out:
        return
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 11, "text.color": CHU, "axes.labelcolor": NHAT,
                         "xtick.color": NHAT, "ytick.color": CHU, "axes.edgecolor": "#c9c8c2"})
    fig, (p, q) = plt.subplots(1, 2, figsize=(13, 5.6), gridspec_kw={"width_ratios": [1.15, 1]}, facecolor="#fcfcfb")
    rap = sorted({d["rap"] for d in ds}, key=lambda r: st.mean(lech(d) for d in ds if d["rap"] == r))
    for i, r in enumerate(rap):
        x = [(d["met"], lech(d)) for d in ds if d["rap"] == r]
        p.plot([min(v for _, v in x), max(v for _, v in x)], [i, i], color="#e1e0d9", lw=2, zorder=1)
        for met, mau, dang in ((700, XANH, "o"), (3500, CAM, "D")):
            y = [v for m, v in x if m == met]
            p.scatter(y, [i] * len(y), s=52, color=mau, marker=dang, edgecolor="#fcfcfb", linewidth=1.2, zorder=3, label=f"Đơn cần chừng {met} m vải" if i == 0 else None)
    p.axvline(0, color=NHAT, lw=1)
    p.axvline(m := st.mean(lech(d) for d in ds), color=NHAT, lw=1, ls=(0, (4, 3)))
    p.annotate(f"trung bình {m:+.1f}%".replace(".", ","), (m, len(rap) - 0.45), color=NHAT, fontsize=10, ha="center", annotation_clip=False)
    p.set_yticks(range(len(rap)), [TEN.get(r, r) for r in rap])
    p.set_xlabel("Chi phí ít hơn so với cùng thời gian tính, lập kế hoạch xong mới chia cuộn (%)")
    p.set_title("Từng đơn: tính theo kho cuộn được lợi bao nhiêu", loc="left", fontsize=12.5, pad=22)
    p.legend(frameon=False, loc="lower right", fontsize=10)
    cach = [("Lấy cuộn theo\ndanh sách", [d["moc"]["lan_luot"] for d in co]), ("Chia cuộn tối ưu\nsau khi lập", [d["moc"]["chia_sau"] for d in co]),
            ("Tính theo\nkho cuộn", [d["kho"] for d in co])]
    goc = [min(d["moc"]["lan_luot"]["trai_m"], d["moc"]["chia_sau"]["trai_m"], d["kho"]["trai_m"]) for d in co]
    for i, (ten, t) in enumerate(cach):
        cat = [x["chi_phi_m"] - x["trai_m"] - x["bo_m"] for x in t]
        phan = [st.mean(100 * (x["trai_m"] - g) / g for x, g in zip(t, goc)), st.mean(100 * x["bo_m"] / g for x, g in zip(t, goc)),
                st.mean(100 * c / g for c, g in zip(cat, goc))]
        day = 0.0
        for v, mau, nhan in zip(phan, (XANH, CAM, VANG), ("Vải trải thêm", "Mẩu đầu cuộn bỏ", "Lần cắt và công đổi cuộn, quy ra vải")):
            q.bar(i, v, 0.52, bottom=day, color=mau, edgecolor="#fcfcfb", linewidth=1.5, label=nhan if i == 0 else None)
            if v > 0.25:
                q.annotate(f"{v:.1f}".replace(".", ","), (i, day + v / 2), ha="center", va="center", color="#ffffff" if mau == XANH else CHU, fontsize=10)
            day += v
        q.annotate(f"{day:.1f}%".replace(".", ","), (i, day), xytext=(0, 5), textcoords="offset points", ha="center", fontsize=12, fontweight="bold",
                   bbox={"facecolor": "#fcfcfb", "edgecolor": "none", "pad": 1})
    q.set_ylim(0, 1.12 * q.dataLim.y1)
    q.set_xticks(range(3), [t for t, _ in cach])
    q.set_ylabel("% so với cách trải ít vải nhất của đơn đó")
    q.set_title("Phần chi phí ngoài mức vải tối thiểu, trung bình các đơn", loc="left", fontsize=12.5, pad=22)
    q.legend(frameon=False, fontsize=10, loc="upper right")
    for x in (p, q):
        x.set_facecolor("#fcfcfb")
        x.spines[["top", "right"]].set_visible(False)
        x.grid(axis="x" if x is p else "y", color="#e8e7e1", lw=0.8)
        x.set_axisbelow(True)
    fig.text(0.01, 0.005, "Kho cuộn giả lập (dài 55–110 m, khổ lệch 0, ±1, ±2 cm), không nối vải giữa lớp. Đầu cuộn từ 10 m trở lên tính là cất lại kho.", color=NHAT, fontsize=9.5)
    fig.tight_layout(rect=(0, 0.035, 1, 1))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=150)


if __name__ == "__main__":
    main()
