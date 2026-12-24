"""Chỗ trống trong bản vẽ nằm ở đâu? Chia phần vải thừa thành 6 loại rồi vẽ hình.

    uv run --with matplotlib --with shapely python scripts/phan_tich_khe.py --out hinh.png --nhan "911 (12 bộ)" ... -- ra1.json ra2.json ...

Đầu vào là kết quả của `nest so-do`. Bản vẽ đầu tiên được vẽ kèm, tô cam các hốc rộng từ 40 mm.
"""
from __future__ import annotations

import argparse
import json

import numpy as np
from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

LOAI = {"hoc40": "Hốc rộng trên 40 mm", "hoc20": "Hốc rộng 20–40 mm", "hep": "Khe hẹp dưới 20 mm", "mep": "Mép trên/dưới khổ vải",
        "khe1": "Khe 1 mm bắt buộc", "dau": "Đầu và đuôi"}


def doc(duong_dan: str) -> tuple[float, list[Polygon]]:
    """Khổ vải và hình các mảnh đã đặt."""
    with open(duong_dan, encoding="utf-8") as f:
        d = json.load(f)
    return d.get("W", 1500), [Polygon(p["vertices"]) if "vertices" in p else Point(p["center"]).buffer(p["radius"]) for p in d["placements"]]


def mo(g, r: float):
    """Phần của g mà hình tròn bán kính r lăn tới được."""
    return g.buffer(-r).buffer(r).intersection(g)


def tach(W: float, P: list[Polygon], buoc: float = 5.0) -> dict[str, float]:
    """Phần trăm tấm vải của từng loại chỗ trống; cộng với độ phủ ("phu") bằng 100."""
    L = max(p.bounds[2] for p in P)
    T, A = L * W, sum(p.area for p in P)
    no = unary_union([p.buffer(0.5, join_style=2) for p in P])
    vai = box(0, 0, L, W)
    trong = vai.difference(no)
    cay = STRtree(P)

    def nhin(doc_: bool, dai: float, rong: float) -> list[Polygon]:
        """Dải từ hai mép tới mảnh gần nhất: doc_=False nhìn theo chiều dài, True nhìn theo khổ."""
        ra = []
        for t in np.arange(buoc / 2, rong, buoc):
            tia = LineString([(t, 0), (t, dai)] if doc_ else [(0, t), (dai, t)])
            cham = [P[i].intersection(tia).bounds for i in cay.query(tia) if P[i].intersects(tia)]
            k = 1 if doc_ else 0
            a, b = (min(c[k] for c in cham), max(c[k + 2] for c in cham)) if cham else (dai, dai)
            for u, v in ((0, a), (b, dai)):
                if v > u:
                    ra.append(box(t - buoc / 2, u, t + buoc / 2, v) if doc_ else box(u, t - buoc / 2, v, t + buoc / 2))
        return ra

    dau = unary_union(nhin(False, L, W)).intersection(trong)
    mep = unary_union(nhin(True, W, L)).intersection(trong).difference(dau)
    giua = trong.difference(dau).difference(mep)
    r40, r20 = mo(giua, 20).area, mo(giua, 10).area
    s = {"phu": A, "hoc40": r40, "hoc20": r20 - r40, "hep": giua.area - r20, "mep": mep.area, "khe1": no.intersection(vai).area - A, "dau": dau.area}
    return {k: 100 * v / T for k, v in s.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tep", nargs="+")
    ap.add_argument("--nhan", nargs="+")
    ap.add_argument("--tieu-de", default="Vải thừa nằm ở đâu")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ban = [doc(f) for f in a.tep]
    so = [tach(*b) for b in ban]
    nhan = a.nhan or [str(i + 1) for i in range(len(so))]
    mau = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
    plt.rcParams.update({"font.size": 11, "text.color": "#191919", "axes.labelcolor": "#666666", "ytick.color": "#191919", "xtick.color": "#666666"})
    W, P = ban[0]
    L = max(p.bounds[2] for p in P)
    fig, (o1, o2) = plt.subplots(2, 1, figsize=(12, 0.42 * len(so) + 2.2 + 11 * W / L), height_ratios=[0.42 * len(so) + 1.2, 11 * W / L])
    trai = np.zeros(len(so))
    y = np.arange(len(so))
    for (k, ten), m in zip(LOAI.items(), mau):
        v = np.array([s[k] for s in so])
        o1.barh(y, v, left=trai, height=0.62, color=m, edgecolor="white", linewidth=1.5, label=ten)
        for i, x in enumerate(v):
            if x >= 1.0:
                o1.text(trai[i] + x / 2, i, f"{x:.1f}", ha="center", va="center", fontsize=9.5, color="white" if m == "#008a17" else "#191919")
        trai += v
    for i, t in enumerate(trai):
        o1.text(t + 0.2, i, f"thừa {t:.1f}%", va="center", color="#666666", fontsize=10)
    o1.set_yticks(y, nhan)
    o1.invert_yaxis()
    o1.set_xlabel("% diện tích tấm vải")
    o1.set_xlim(0, trai.max() * 1.12)
    o1.spines[["top", "right", "left"]].set_visible(False)
    o1.tick_params(length=0)
    o1.set_title(a.tieu_de, loc="left", fontweight="bold", pad=34)
    o1.legend(ncols=6, loc="lower left", bbox_to_anchor=(0, 1.0), frameon=False, fontsize=9.5, columnspacing=1.2, handlelength=1)
    lon = max(p.area for p in P)
    for p in P:
        o2.fill(*p.exterior.xy, fc="#dedcd5" if p.area > 0.25 * lon else "#b9d3f0", ec="#8a8984", lw=0.5)
    hoc = mo(box(0, 0, L, W).difference(unary_union([p.buffer(0.5) for p in P])), 20)
    for g in getattr(hoc, "geoms", [hoc]):
        if g.geom_type == "Polygon" and g.area > 400:
            o2.fill(*g.exterior.xy, fc="#257de0", ec="none")
    o2.set(aspect="equal", xlim=(0, L), ylim=(0, W), xlabel="mm")
    o2.set_title(f"{nhan[0]}: hốc rộng trên 40 mm tô xanh đậm", loc="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(a.out, dpi=130)
    for n, s in zip(nhan, so):
        print(n, {k: round(v, 1) for k, v in s.items()})


if __name__ == "__main__":
    main()
