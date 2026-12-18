"""Vẽ hình minh họa lỗi "cạnh song song" của web checker (cặp mảnh lệch 180° bị báo oan).

Chạy:  uv run --with matplotlib python spikes/s1_checker/ve_loi_180.py
Ghi results/fig/web_checker_180.png. Cần dataset ở ../ITHackathon/train/.
"""
from __future__ import annotations

import json
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from make_files import web_placement  # noqa: E402
from src.verifier import point_seg_d2  # noqa: E402


def web_un(e: list, t: list, n: list, i: list) -> bool:
    """Hàm "hai cạnh có giao nhau" của web checker, chép lại từ nhánh mr2-improve (mr2_run.py).

    Lỗi: khi hai cạnh song song (m ≈ 0), chỉ cần một đầu mút nằm trong hộp bao của cả hai cạnh
    là báo giao nhau, dù hai cạnh cách xa nhau.
    """
    if (max(e[0], t[0]) < min(n[0], i[0]) - 1e-5 or max(n[0], i[0]) < min(e[0], t[0]) - 1e-5
            or max(e[1], t[1]) < min(n[1], i[1]) - 1e-5 or max(n[1], i[1]) < min(e[1], t[1]) - 1e-5):
        return False
    r, o = t[0] - e[0], t[1] - e[1]
    a, c = i[0] - n[0], i[1] - n[1]
    m = r * c - o * a
    if abs(m) > 1e-12:
        h = ((n[0] - e[0]) * o - (n[1] - e[1]) * r) / m
        f = ((n[0] - e[0]) * c - (n[1] - e[1]) * a) / m
        return -1e-9 <= f <= 1 + 1e-9 and -1e-9 <= h <= 1 + 1e-9
    return any(trong_ca_hai_hop(p, e, t, n, i) for p in (e, t, n, i))


def trong_ca_hai_hop(p: list, e: list, t: list, n: list, i: list) -> bool:
    """Điểm p có nằm trong hộp bao của cả cạnh e–t lẫn cạnh n–i không."""
    return all(min(u[k], v[k]) - 1e-9 <= p[k] <= max(u[k], v[k]) + 1e-9
               for u, v in ((e, t), (n, i)) for k in (0, 1))


def canh_bi_bao(a: list, b: list) -> tuple[float, int, int] | None:
    """Cặp cạnh (i của a, j của b) mà web báo giao nhau, gần nhau nhất; None nếu web không báo."""
    best = None
    for i in range(len(a)):
        p, q = a[i], a[(i + 1) % len(a)]
        for j in range(len(b)):
            r, s = b[j], b[(j + 1) % len(b)]
            if web_un(p, q, r, s):
                d = math.sqrt(min(point_seg_d2(*p, *r, *s), point_seg_d2(*q, *r, *s),
                                  point_seg_d2(*r, *p, *q), point_seg_d2(*s, *p, *q)))
                best = min(best or (math.inf, 0, 0), (d, i, j))
    return best


def ve_hinh(ax, va: list, vb: list, i: int, j: int) -> None:
    """Tô hai mảnh và tô đỏ cạnh i của mảnh a, cạnh j của mảnh b."""
    for v, mau in ((va, "#4C78A8"), (vb, "#F58518")):
        xs, ys = zip(*(v + v[:1]))
        ax.fill(xs, ys, color=mau, alpha=0.35)
        ax.plot(xs, ys, color=mau, lw=1)
    for v, k in ((va, i), (vb, j)):
        p, q = v[k], v[(k + 1) % len(v)]
        ax.plot([p[0], q[0]], [p[1], q[1]], color="#E45756", lw=3)


def ve_cap(ax, a: dict, b: dict, tieu_de: str, phong_to: bool = False) -> None:
    """Vẽ hai mảnh, tô đỏ cặp cạnh song song mà web báo chạm, ghi khoảng cách thật giữa hai cạnh đó."""
    va, vb = a["vertices"], b["vertices"]
    d, i, j = canh_bi_bao(va, vb)
    ve_hinh(ax, va, vb, i, j)
    for v, nhan in ((va, a), (vb, b)):
        cx, cy = sum(x for x, _ in v) / len(v), sum(y for _, y in v) / len(v)
        ax.text(cx, cy, f"{nhan['piece_id']} · bộ {nhan['set_id']}\nxoay {nhan['rotation']:.0f}°",
                ha="center", va="center", fontsize=8)
    ax.set_title(f"{tieu_de}\nhai cạnh đỏ song song, cách {d:.2f} mm ≥ 1 mm\n→ web vẫn báo \"vi phạm khe dao\"",
                 fontsize=9)
    ax.set_aspect("equal")
    ax.tick_params(labelsize=7)
    if phong_to:
        e, t, n, k = va[i], va[(i + 1) % len(va)], vb[j], vb[(j + 1) % len(vb)]
        diem = [p for p in (e, t, n, k) if trong_ca_hai_hop(p, e, t, n, k)] or [e, t, n, k]
        mx, my = sum(p[0] for p in diem) / len(diem), sum(p[1] for p in diem) / len(diem)
        r = max(12.0, 4 * d)
        ins = ax.inset_axes([1.1, 0.0, 0.8, 0.75])
        ve_hinh(ins, va, vb, i, j)
        ins.set_xlim(mx - r, mx + r)
        ins.set_ylim(my - r, my + r)
        ins.set_aspect("equal")
        ins.tick_params(labelsize=6)
        ins.set_title(f"phóng to: cách {d:.2f} mm", fontsize=8)
        ax.indicate_inset_zoom(ins, edgecolor="#E45756")


def main() -> None:
    """Vẽ 2 khung: bản dò p19 và một cặp mảnh thật trong output set_000012 mà web báo oan."""
    p19 = json.load(open(os.path.join(HERE, "files", "nghi_ngo", "p19_song_song_180_chi_set1.json")))
    a, b = p19["placements"]

    inp = json.load(open(os.path.join(ROOT, "..", "ITHackathon", "train", "set_000012.json")))
    out = json.load(open(os.path.join(ROOT, "results", "outputs", "set_000012.out.json")))
    pl = [web_placement(inp, "set_000012.json", p) for p in out["placements"]]
    ung = [(x, y) for x in pl for y in pl
           if x["piece_id"] == y["piece_id"] == "piece0" and (x["set_id"], y["set_id"]) == (9, 12)
           and canh_bi_bao(x["vertices"], y["vertices"])]
    thuc = min(ung, key=lambda c: canh_bi_bao(c[0]["vertices"], c[1]["vertices"])[0])

    fig, axs = plt.subplots(1, 3, figsize=(12, 4.8), gridspec_kw={"width_ratios": [1.2, 0.6, 0.6]})
    axs[2].axis("off")  # chừa chỗ cho khung phóng to của hình thật
    ve_cap(axs[0], a, b, "Bản dò p19: tam giác và bản xoay 180°")
    ve_cap(axs[1], *thuc, "Output thật set_000012 (solver của đội)", phong_to=True)
    fig.tight_layout()
    os.makedirs(os.path.join(ROOT, "results", "fig"), exist_ok=True)
    path = os.path.join(ROOT, "results", "fig", "web_checker_180.png")
    fig.savefig(path, dpi=150)
    print(path)


if __name__ == "__main__":
    main()
