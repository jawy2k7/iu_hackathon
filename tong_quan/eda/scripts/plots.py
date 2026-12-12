"""Vẽ toàn bộ hình cho EDA. Chạy trong wt-ang (để import được src/ và scripts/plot_layouts):
    cd wt-ang && uv run -q --with matplotlib --with pandas python ../eda/plots.py
"""
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

S = "/private/tmp/claude-501/s/309769838334/scratchpad"
E = f"{S}/eda"
OUT = "/Users/macc/hackathon/eda"
DATA = "/Users/macc/hackathon/ITHackathon/train"
os.makedirs(OUT, exist_ok=True)

TEXT, TEXT2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
POS, NEG, MID = "#257de0", "#ec4647", "#efefef"
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
SEQ = ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
DIV = LinearSegmentedColormap.from_list("div", [NEG, MID, POS])
plt.rcParams.update({"font.size": 9, "text.color": TEXT, "axes.labelcolor": TEXT2, "xtick.color": TEXT2,
                     "ytick.color": TEXT2, "axes.edgecolor": BASE, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.titlesize": 9.5, "axes.titlelocation": "left",
                     "legend.frameon": False, "savefig.facecolor": "white", "savefig.dpi": 150})

m = pd.read_csv(f"{E}/master_x.csv")
m = m.merge(pd.read_csv(f"{E}/ml_oof.csv"), on="file")
p = pd.read_csv(f"{E}/pieces.csv")
ml2 = json.load(open(f"{E}/ml2.json"))
LW = 6000 * 1500


def vn(x, nd=2, sign=False):
    s = f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    return s.replace("-", "−").replace(".", ",")


def grid(ax, axis="y"):
    ax.grid(axis=axis, color=GRID, lw=0.6)
    ax.set_axisbelow(True)


def note(fig, s, y=0.005):
    fig.text(0.01, y, s, fontsize=7.5, color=TEXT2, ha="left", va="bottom")


def save(fig, name):
    fig.savefig(f"{OUT}/{name}")
    plt.close(fig)
    print("ghi", name)


def binned(ax, x, y, q=5, color=POS, label=None, scale=1.0, xfmt=None):
    """Trung bình y theo nhóm phân vị của x, kèm khoảng tin cậy 95 %."""
    b = pd.qcut(x, q, duplicates="drop")
    g = pd.DataFrame({"x": x, "y": y, "b": b}).groupby("b", observed=True)
    xm, ym = g.x.median(), g.y.mean() * scale
    ci = 1.96 * g.y.std() / np.sqrt(g.y.size()) * scale
    ax.errorbar(xm, ym, yerr=ci, color=color, lw=2, marker="o", ms=5, mec="white", mew=1, capsize=2.5,
                elinewidth=1, label=label)
    return xm, ym


# ---------------------------------------------------------------- 1. tổng quan bộ đề
def fig1():
    cols = [("n_types", "Số loại mảnh / đề", 1, "{:.0f}"), ("pieces_per_set", "Số mảnh / bộ", 1, "{:.0f}"),
            ("set_area_m2", "Diện tích một bộ (m²)", 1, "{:.2f}"), ("n_ub", "Cận trên diện tích (bộ)", 1, "{:.0f}"),
            ("verts_total", "Tổng số đỉnh / đề", 1, "{:.0f}"),
            ("convexity_wmean", "Độ lồi TB (diện tích / bao lồi)", 1, "{:.3f}")]
    fig, axs = plt.subplots(2, 3, figsize=(10, 5.6))
    for ax, (c, t, _, f) in zip(axs.flat, cols):
        x = m[c]
        bins = np.arange(x.min() - 0.5, x.max() + 1.5) if c in ("n_types",) else 30
        ax.hist(x, bins=bins, color=POS, edgecolor="white", lw=0.6)
        md = x.median()
        ax.axvline(md, color=TEXT, lw=1, ls="--")
        ax.text(md, ax.get_ylim()[1] * 0.97, f" trung vị {f.format(md).replace('.', ',')}", fontsize=8,
                va="top", color=TEXT)
        ax.set_title(t)
        grid(ax)
    axs[0, 0].set_ylabel("số đề")
    axs[1, 0].set_ylabel("số đề")
    fig.suptitle("1000 đề train: phân bố các đại lượng chính", x=0.01, ha="left", fontsize=11)
    note(fig, "Vải 6000 × 1500 mm ở mọi đề. Cận trên = ⌊diện tích vải / diện tích bộ đã nới khe⌋.")
    fig.tight_layout(rect=(0, 0.03, 1, 0.96))
    save(fig, "eda_01_tong_quan_de.png")


# ---------------------------------------------------------------- 2. từng loại mảnh
def fig2():
    grp = pd.cut(p.verts, [0, 8, 32, 200], labels=["≤ 8 đỉnh (cạnh thẳng)", "9–32 đỉnh", "> 32 đỉnh (đường cong)"])
    fig, axs = plt.subplots(1, 3, figsize=(12, 3.9))
    ax = axs[0]
    for i, g in enumerate(grp.cat.categories):
        s = p[grp == g]
        ax.scatter(s.mbr_long, s.mbr_short, s=4, alpha=0.35, color=CAT[i], lw=0, label=f"{g}: {len(s)} loại")
    ax.set_xlabel("cạnh dài MBR (mm); dài nhất 561 mm, khổ vải 1500 mm")
    ax.set_ylabel("cạnh ngắn (mm)")
    ax.set_title("Kích thước 11 593 loại mảnh")
    ax.legend(fontsize=7.5, markerscale=3, loc="upper left")
    grid(ax, "both")

    ax = axs[1]
    edges = [0, 0.5, 2, 5, 10, 20, 45.01]
    lab = ["0–0,5°", "0,5–2°", "2–5°", "5–10°", "10–20°", "20–45°"]
    tb = pd.cut(p.tilt, edges, right=False)
    w = p.area * p.q
    share_area = w.groupby(tb, observed=False).sum() / w.sum() * 100
    share_cnt = tb.value_counts(sort=False) / len(p) * 100
    xi = np.arange(len(lab))
    ax.bar(xi - 0.2, share_cnt.values, 0.38, color=CAT[0], label="% số loại mảnh")
    ax.bar(xi + 0.2, share_area.values, 0.38, color=CAT[1], label="% diện tích")
    for x0, v in zip(xi + 0.2, share_area.values):
        ax.text(x0, v + 0.8, f"{v:.0f}", ha="center", fontsize=7.5, color=TEXT)
    ax.set_xticks(xi, lab, fontsize=8)
    ax.set_title("Góc lệch trục của mảnh (theo MBR)")
    ax.set_ylim(0, 52)
    ax.set_ylabel("%")
    ax.legend(fontsize=7.5)
    grid(ax)

    ax = axs[2]
    cnt = grp.value_counts(sort=False) / len(p) * 100
    ar = w.groupby(grp, observed=False).sum() / w.sum() * 100
    xi = np.arange(3)
    ax.bar(xi - 0.2, cnt.values, 0.38, color=CAT[0], label="% số loại mảnh")
    ax.bar(xi + 0.2, ar.values, 0.38, color=CAT[1], label="% diện tích")
    for x0, v in zip(xi - 0.2, cnt.values):
        ax.text(x0, v + 0.8, f"{v:.0f}", ha="center", fontsize=7.5)
    for x0, v in zip(xi + 0.2, ar.values):
        ax.text(x0, v + 0.8, f"{v:.0f}", ha="center", fontsize=7.5)
    ax.set_xticks(xi, ["≤ 8 đỉnh", "9–32 đỉnh", "> 32 đỉnh"])
    ax.set_title("Mảnh cong: 54 % số loại, 93 % diện tích")
    ax.set_ylabel("%")
    ax.legend(fontsize=7.5)
    grid(ax)
    note(fig, "Góc lệch = góc giữa cạnh hình chữ nhật bao nhỏ nhất (MBR) và trục vải, gập về 0–45°. "
              "Diện tích tính theo số lượng trong bộ.")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "eda_02_manh.png")


# ---------------------------------------------------------------- 3. ví dụ đề
def draw_set(ax, name, title):
    d = json.load(open(f"{DATA}/{name}.json"))
    pcs = sorted(d["pieces"], key=lambda q: -max(np.ptp(np.array(q["vertices"])[:, 1]), 0))
    x = y = 0.0
    rowh = 0.0
    maxw = 1500.0
    for pc in pcs:
        v = np.array(pc["vertices"], float)
        v -= v.min(0)
        w_, h_ = v[:, 0].max(), v[:, 1].max()
        if x + w_ > maxw and x > 0:
            x, y, rowh = 0.0, y + rowh + 25, 0.0
        tilt = p[(p.file == name) & (p.pid == pc["id"])].tilt.iloc[0]
        col = CAT[1] if tilt >= 5 else (CAT[0] if tilt >= 0.5 else CAT[2])
        ax.add_patch(Polygon(v + [x, y], closed=True, facecolor=col, alpha=0.35, edgecolor=col, lw=0.8))
        if pc["quantity"] > 1:
            ax.text(x + w_ / 2, y + h_ / 2, f"×{pc['quantity']}", fontsize=6.5, ha="center", va="center", color=TEXT)
        x += w_ + 25
        rowh = max(rowh, h_)
    ax.set_xlim(-20, maxw + 20)
    ax.set_ylim(-20, max(y + rowh + 20, 600))
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=8.5)


def fig3():
    r = m.set_index("file")
    picks = [(r.n_ub.idxmin(), "cận trên nhỏ nhất"), (r.n_ub.idxmax(), "cận trên lớn nhất"),
             (r.convexity_wmean.idxmin(), "lõm nhất"), (r.convexity_wmean.idxmax(), "lồi nhất"),
             (r.tilt_frac5.idxmin(), "gần như không mảnh lệch > 5°"), (r.tilt_frac5.idxmax(), "hầu hết diện tích lệch > 5°")]
    fig, axs = plt.subplots(2, 3, figsize=(12, 6.6))
    for ax, (f, why) in zip(axs.flat, picks):
        x = r.loc[f]
        draw_set(ax, f, f"{f} · {why}\n{int(x.n_types)} loại, {int(x.pieces_per_set)} mảnh/bộ · cận {int(x.n_ub)} · "
                        f"lồi {vn(x.convexity_wmean, 2)} · dùng vải {vn(x.util * 100, 1)} %")
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(color=CAT[2], alpha=0.5, label="lệch trục < 0,5°"),
                        Patch(color=CAT[0], alpha=0.5, label="lệch 0,5–5°"),
                        Patch(color=CAT[1], alpha=0.5, label="lệch ≥ 5°")],
               loc="lower right", ncol=3, fontsize=8)
    fig.suptitle("Ví dụ đề: mỗi loại mảnh vẽ một lần, đúng hướng trong file đề (×k = số lượng trong bộ)",
                 x=0.01, ha="left", fontsize=11)
    note(fig, "Cùng tỉ lệ mm ở mọi ô; khung ngang mỗi ô rộng 1500 mm (= khổ vải). Dùng vải = kết quả angles-g0 trên Kaggle.")
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    save(fig, "eda_03_vi_du_de.png")


# ---------------------------------------------------------------- 4. tương quan
LBL = {"n_ub": "cận trên", "ub_frac": "phần lẻ cận", "n_types": "số loại", "pieces_per_set": "mảnh/bộ",
       "set_area_m2": "d.tích bộ", "verts_total": "tổng đỉnh", "reflex_total": "đỉnh lõm",
       "convexity_wmean": "độ lồi", "fill_mbr_wmean": "lấp MBR", "tilt_frac5": "% lệch > 5°",
       "aspect_wmean": "độ thuôn", "big_area_frac": "% mảnh lớn nhất", "piece_area_med": "mảnh trung vị",
       "t_il": "giây lượt đầu", "perim_area_ratio": "chu vi / √d.tích", "max_diam_L": "đường kính lớn nhất", "util": "DÙNG VẢI", "eff": "n / CẬN", "d_mbr": "LỢI MBR"}


def fig4():
    cols = list(LBL)
    c = m[cols].corr(method="spearman").values
    fig, ax = plt.subplots(figsize=(8.6, 7.4))
    im = ax.imshow(c, cmap=DIV, vmin=-1, vmax=1)
    ax.set_xticks(range(len(cols)), [LBL[k] for k in cols], rotation=55, ha="right", fontsize=8)
    ax.set_yticks(range(len(cols)), [LBL[k] for k in cols], fontsize=8)
    for i in range(len(cols)):
        for j in range(len(cols)):
            if i != j:
                ax.text(j, i, f"{c[i, j]:.1f}".replace(".", ",").replace("-", "−"), ha="center", va="center",
                        fontsize=6.5, color=TEXT if abs(c[i, j]) < 0.6 else "white")
    ax.axhline(len(cols) - 3.5, color=TEXT, lw=1)
    ax.axvline(len(cols) - 3.5, color=TEXT, lw=1)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, shrink=0.7)
    cb.outline.set_visible(False)
    ax.set_title("Tương quan hạng Spearman giữa đặc trưng đề và kết quả (1000 đề)", fontsize=10.5)
    note(fig, "3 hàng/cột cuối là kết quả: dùng vải và n/cận của angles-g0, lợi MBR = angles-g0 − nogls (bộ). "
              "|ρ| > 0,06 là có ý nghĩa ở mức 5 % với 1000 đề.")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    save(fig, "eda_04_tuong_quan.png")


# ---------------------------------------------------------------- 5. các phiên bản Kaggle
VER = [("v1", "v1: BLF + cặp + GLS"), ("tile_v1", "v1 + lặp khối"), ("cloudwip", "cloud-wip (v2)"),
       ("lgbm", "cloud-wip + LightGBM"), ("tile03", "lặp khối (tile03)"), ("nopairs", "không ghép cặp"),
       ("step4", "bước quét 4 mm"), ("portfolio", "danh mục + GLS"), ("pf_g0", "danh mục, không GLS"),
       ("nogls", "nogls (mốc)"), ("angles_run", "danh mục MBR + GLS"), ("angles_g0", "danh mục MBR, không GLS")]


def fig5():
    base = m.n_k_nogls
    rows = []
    for k, lab in VER:
        d = m[f"n_k_{k}"] - base
        t = m[f"t_k_{k}"]
        rows.append(dict(k=k, lab=lab, mean=m[f"n_k_{k}"].mean(), d=d.mean(), ci=1.96 * d.std() / np.sqrt(len(d)),
                         hon=(d > 0).sum(), kem=(d < 0).sum(), p50=t.median(), mx=t.max(), o100=(t > 100).sum()))
    r = pd.DataFrame(rows).sort_values("d")
    fig, axs = plt.subplots(1, 3, figsize=(13, 4.6), gridspec_kw=dict(width_ratios=[1.3, 1, 1]), sharey=True)
    yi = np.arange(len(r))
    ax = axs[0]
    for y, (_, x) in zip(yi, r.iterrows()):
        if x.k == "nogls":
            ax.plot(0, y, "D", color=TEXT, ms=5)
            ax.text(0.02, y, f"  {vn(x['mean'], 2)} bộ/đề", va="center", fontsize=8)
            continue
        c = POS if x.d >= 0 else NEG
        ax.barh(y, x.d, height=0.55, color=c)
        ax.errorbar(x.d, y, xerr=x.ci, fmt="none", ecolor=TEXT, elinewidth=0.9, capsize=2.5)
        ax.text(x.d + (0.03 if x.d >= 0 else -0.03) + (x.ci if x.d >= 0 else -x.ci), y,
                f"{vn(x.d, 2, True)} ({vn(x['mean'], 2)})", va="center", ha="left" if x.d >= 0 else "right", fontsize=8)
    ax.axvline(0, color=TEXT, lw=0.8)
    ax.set_yticks(yi, r.lab)
    ax.set_xlim(-0.95, 0.5)
    ax.set_title("Δ bộ/đề so với nogls (khoảng tin cậy 95 %)")
    grid(ax, "x")
    ax = axs[1]
    ax.barh(yi, r.hon, height=0.55, color=POS, label="số đề hơn")
    ax.barh(yi, -r.kem, height=0.55, color=NEG, label="số đề kém")
    for y, (_, x) in zip(yi, r.iterrows()):
        if x.k != "nogls":
            ax.text(x.hon + 8, y, str(x.hon), va="center", fontsize=7.5)
            ax.text(-x.kem - 8, y, str(x.kem), va="center", ha="right", fontsize=7.5)
    ax.axvline(0, color=TEXT, lw=0.8)
    ax.set_xlim(-560, 330)
    ax.set_title("Số đề hơn / kém nogls")
    ax.legend(fontsize=7.5, loc="upper left")
    grid(ax, "x")
    ax = axs[2]
    ax.plot(r.p50, yi, "o", color=SEQ[1], ms=6, mec="white", label="trung vị")
    ax.plot(r.mx, yi, "o", color=SEQ[4], ms=6, mec="white", label="chậm nhất")
    for y, (_, x) in zip(yi, r.iterrows()):
        ax.text(x.mx + 0.4, y, f"{vn(x.mx, 1)} s" + (f" · {x.o100} đề > 100 s" if x.o100 else ""), va="center",
                fontsize=7.5, color=NEG if x.mx > 105 else TEXT)
    ax.axvline(100, color=TEXT2, lw=1, ls="--")
    ax.axvline(105, color=NEG, lw=1, ls=":")
    ax.set_xlim(94, 117)
    ax.set_title("Thời gian mỗi đề (s)")
    ax.legend(fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=2)
    grid(ax, "x")
    fig.suptitle("12 phiên bản đã chạy trên Kaggle, cùng 1000 đề × 105 s, mọi bản 0 lỗi verifier",
                 x=0.01, ha="left", fontsize=11)
    note(fig, "Mốc nogls = 17,967 bộ/đề. Khoảng tin cậy tính theo cặp (cùng đề). Đường đỏ chấm = 105 s, ngưỡng max của quy trình đo.")
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    save(fig, "eda_05_phien_ban.png")
    return r


def fig6():
    ks = ["v1", "cloudwip", "lgbm", "tile03", "nopairs", "step4", "portfolio", "pf_g0", "nogls", "angles_run", "angles_g0"]
    lab = dict(VER)
    n = len(ks)
    D = np.zeros((n, n))
    S_ = np.zeros((n, n))
    for i, a in enumerate(ks):
        for j, b in enumerate(ks):
            d = m[f"n_k_{a}"] - m[f"n_k_{b}"]
            D[i, j] = d.mean()
            S_[i, j] = (d == 0).mean()
    fig, axs = plt.subplots(1, 2, figsize=(13, 5.8))
    ax = axs[0]
    im = ax.imshow(D, cmap=DIV, vmin=-0.8, vmax=0.8)
    for i in range(n):
        for j in range(n):
            if i != j:
                ax.text(j, i, vn(D[i, j], 2, True), ha="center", va="center", fontsize=6.5,
                        color="white" if abs(D[i, j]) > 0.5 else TEXT)
    ax.set_xticks(range(n), [lab[k] for k in ks], rotation=50, ha="right", fontsize=7.5)
    ax.set_yticks(range(n), [lab[k] for k in ks], fontsize=7.5)
    ax.set_title("Δ bộ/đề trung bình: hàng − cột")
    for s in ax.spines.values():
        s.set_visible(False)
    ax = axs[1]
    im2 = ax.imshow(S_ * 100, cmap=LinearSegmentedColormap.from_list("seq", ["#ffffff"] + SEQ), vmin=30, vmax=100)
    for i in range(n):
        for j in range(n):
            if i != j:
                ax.text(j, i, f"{S_[i, j] * 100:.0f}", ha="center", va="center", fontsize=6.5,
                        color="white" if S_[i, j] > 0.8 else TEXT)
    ax.set_xticks(range(n), [lab[k] for k in ks], rotation=50, ha="right", fontsize=7.5)
    ax.set_yticks(range(n), [""] * n)
    ax.set_title("% số đề hai bản ra CÙNG số bộ")
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im2, ax=ax, shrink=0.7)
    cb.outline.set_visible(False)
    fig.suptitle("So từng cặp phiên bản trên 1000 đề Kaggle", x=0.01, ha="left", fontsize=11)
    note(fig, "Ô xanh bên trái: bản ở hàng hơn bản ở cột. Bên phải: hai bản giống nhau càng nhiều thì đổi cấu hình "
              "càng ít tác dụng trên từng đề.")
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    save(fig, "eda_06_cap_phien_ban.png")


# ---------------------------------------------------------------- 7. hiệu suất theo đặc trưng
def fig7():
    feats = [("convexity_wmean", "Độ lồi TB của mảnh"), ("piece_area_med", "Diện tích mảnh trung vị (mm²)"),
             ("n_ub", "Cận trên (bộ)"), ("reflex_total", "Tổng số đỉnh lõm / bộ"),
             ("aspect_wmean", "Độ thuôn TB (dài / rộng)"), ("tilt_frac5", "Tỉ lệ diện tích lệch trục > 5°")]
    fig, axs = plt.subplots(2, 3, figsize=(11.5, 6.2), sharey=True)
    for ax, (c, t) in zip(axs.flat, feats):
        binned(ax, m[c], m.util, q=5, color=POS, scale=100)
        rho = m[c].corr(m.util, method="spearman")
        ax.set_title(f"{t}   ρ = {vn(rho, 2, True)}")
        grid(ax, "both")
    for ax in axs[:, 0]:
        ax.set_ylabel("dùng vải (%)")
    fig.suptitle("Đề nào xếp được chặt hơn? Tỉ lệ dùng vải của angles-g0 theo 5 nhóm (mỗi nhóm 200 đề)",
                 x=0.01, ha="left", fontsize=11)
    note(fig, "Điểm = trung bình nhóm, vạch = khoảng tin cậy 95 %, trục hoành = trung vị nhóm. "
              "Dùng vải = n × diện tích bộ / diện tích vải.")
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    save(fig, "eda_07_hieu_suat_theo_dac_trung.png")


def fig8():
    fig, axs = plt.subplots(1, 2, figsize=(10.5, 3.9), sharey=False)
    ax = axs[0]
    binned(ax, m.ub_frac, m.eff, q=10, color=POS, scale=100)
    ax.set_xlabel("phần lẻ của cận diện tích (vd 22,8 → 0,8)")
    ax.set_ylabel("n / cận trên (%)")
    ax.set_title(f"n / cận phụ thuộc phần lẻ: ρ = {vn(m.ub_frac.corr(m.eff, method='spearman'), 2, True)}")
    grid(ax, "both")
    ax = axs[1]
    binned(ax, m.ub_frac, m.util, q=10, color=CAT[1], scale=100)
    ax.set_xlabel("phần lẻ của cận diện tích")
    ax.set_ylabel("dùng vải (%)")
    ax.set_title(f"Dùng vải thì không: ρ = {vn(m.ub_frac.corr(m.util, method='spearman'), 2, True)}")
    grid(ax, "both")
    fig.suptitle("Tỉ lệ n / cận trên bị méo do làm tròn xuống; tỉ lệ dùng vải thì không (angles-g0, 10 nhóm × 100 đề)",
                 x=0.01, ha="left", fontsize=10.5)
    note(fig, "Cận 22,9 làm tròn thành 22: đạt 18 bộ là 82 % cận. Cận 22,1 cũng thành 22 nhưng cần dùng vải nhiều hơn mới được 18 bộ.")
    fig.tight_layout(rect=(0, 0.05, 1, 0.93))
    save(fig, "eda_08_phan_le_can.png")


# ---------------------------------------------------------------- 9. lợi ích theo nhóm đề
def fig9():
    iv = [("d_mbr", "Góc MBR: angles-g0 − nogls"), ("d_pairs", "Ghép cặp 180°: cloud-wip − không cặp"),
          ("d_gls", "Bật GLS: cloud-wip − nogls"), ("d_glsang", "GLS trên nền MBR: angles-run − angles-g0")]
    feats = [("tilt_frac5", "Tỉ lệ diện tích lệch trục > 5°"), ("convexity_wmean", "Độ lồi TB"),
             ("n_ub", "Cận trên (bộ)"), ("verts_total", "Tổng số đỉnh / đề")]
    fig, axs = plt.subplots(1, 4, figsize=(14, 4.3), sharey=True)
    for ax, (c, t) in zip(axs, feats):
        for i, (d, lab) in enumerate(iv):
            binned(ax, m[c], m[d], q=5, color=CAT[i], label=lab)
        ax.axhline(0, color=TEXT, lw=0.8)
        ax.set_title(t)
        grid(ax, "both")
    axs[0].set_ylabel("Δ bộ/đề")
    h, lb = axs[0].get_legend_handles_labels()
    fig.legend(h, lb, loc="upper center", ncol=4, fontsize=8, bbox_to_anchor=(0.5, 0.93))
    fig.suptitle("Mỗi kỹ thuật lợi ở nhóm đề nào? Δ trung bình theo 5 nhóm × 200 đề (Kaggle 1000 đề)",
                 x=0.01, ha="left", fontsize=11)
    note(fig, "Góc MBR lợi nhất ở đề mà mảnh chỉ lệch trục nhẹ (0,5–5°) và mảnh lồi; GLS kém ở mọi nhóm. "
              "Vạch = khoảng tin cậy 95 %.")
    fig.tight_layout(rect=(0, 0.04, 1, 0.86))
    save(fig, "eda_09_loi_ich_theo_nhom.png")


# ---------------------------------------------------------------- 10. thời gian
def fig10():
    fig, axs = plt.subplots(1, 2, figsize=(11, 4))
    ax = axs[0]
    ax.scatter(m.verts_total, m.t_il, s=6, color=POS, alpha=0.4, lw=0)
    ax.set_xlabel("tổng số đỉnh / đề")
    ax.set_ylabel("giây cho lượt xếp đầu tiên")
    ax.set_title(f"Đề nhiều đỉnh chạy chậm: ρ = {vn(m.verts_total.corr(m.t_il, method='spearman'), 2, True)}")
    grid(ax, "both")
    ax = axs[1]
    t = m.t_k_angles_g0
    ax.scatter(m.n_ub, t, s=6, color=TEXT2, alpha=0.35, lw=0, label="angles-g0, mọi đề")
    o = m[t > 100]
    ax.scatter(o.n_ub, o.t_k_angles_g0, s=22, color=NEG, edgecolors="white", linewidths=0.6, label=f"{len(o)} đề > 100 s")
    ax.axhline(100, color=TEXT2, lw=1, ls="--")
    ax.set_xlabel("cận trên (bộ)")
    ax.set_ylabel("thời gian (s)")
    ax.set_title(f"Đề > 100 s có cận TB {vn(o.n_ub.mean(), 1)} (cả bộ đề {vn(m.n_ub.mean(), 1)})")
    ax.legend(fontsize=7.5, loc="lower right")
    grid(ax, "both")
    note(fig, "Trái: lượt BLF xen kẽ đầu tiên (đo trên cloud khi tính đặc trưng). Phải: Kaggle, angles-g0.")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "eda_10_thoi_gian.png")


# ---------------------------------------------------------------- 11. cloud vs Kaggle + trần thời gian
def fig11():
    v = m[m.in_val100]
    fig, axs = plt.subplots(1, 2, figsize=(11, 3.9))
    ax = axs[0]
    vals = [("nogls", v.n_v_R1_nogls.mean(), v.n_k_nogls.mean()), ("góc MBR", v.n_v_R2_mbr.mean(), v.n_k_angles_g0.mean())]
    xi = np.arange(2)
    ax.bar(xi - 0.2, [a for _, a, _ in vals], 0.38, color=CAT[0], label="cloud (val100)")
    ax.bar(xi + 0.2, [b for _, _, b in vals], 0.38, color=CAT[1], label="Kaggle (cùng 100 đề)")
    for x0, (_, a, b) in zip(xi, vals):
        ax.text(x0 - 0.2, a + 0.02, vn(a, 2), ha="center", fontsize=8)
        ax.text(x0 + 0.2, b + 0.02, vn(b, 2), ha="center", fontsize=8)
    ax.set_xticks(xi, ["nogls", "góc MBR\n(cloud: 1 cấu hình; Kaggle: danh mục)"])
    ax.set_ylim(17.8, 18.6)
    ax.set_ylabel("bộ/đề")
    ax.set_title("Cùng 100 đề: cloud cao hơn Kaggle, Δ hai bản như nhau (+0,23)")
    ax.legend(fontsize=7.5, loc="upper left")
    grid(ax)
    ax = axs[1]
    c = m[m.n_c_c105.notna()]
    xs = [105, 300, 600]
    ys = [c.n_c_c105.mean(), c.n_c_c300.mean(), c.n_c_c600.mean()]
    ax.plot(xs, ys, "o-", color=POS, lw=2, ms=6, mec="white")
    for x0, y0 in zip(xs, ys):
        ax.text(x0, y0 + 0.02, vn(y0, 2), ha="center", fontsize=8)
    ax.axhline(c.n_k_angles_g0.mean(), color=CAT[1], lw=1, ls="--")
    ax.text(600, c.n_k_angles_g0.mean() - 0.04, f"angles-g0 Kaggle 105 s: {vn(c.n_k_angles_g0.mean(), 2)}",
            ha="right", va="top", fontsize=7.5, color=TEXT)
    ax.set_xticks(xs, ["105 s", "300 s", "600 s"])
    ax.set_ylabel("bộ/đề (40 đề eval40)")
    ax.set_title("Cho cloud-wip chạy lâu hơn: +0,15 rồi bão hoà")
    ax.set_ylim(22.4, 22.85)
    grid(ax)
    note(fig, "Trái: val100 trên cloud (R1, R2) và kết quả Kaggle 1000 đề lọc đúng 100 đề đó. "
              "Phải: cloud-wip (BLF 60 % + GLS) trên cloud, cận TB 28,45.")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    save(fig, "eda_11_cloud_kaggle_tran.png")


# ---------------------------------------------------------------- 12. ML
def fig12():
    fig, axs = plt.subplots(1, 3, figsize=(13.5, 4.1), gridspec_kw=dict(width_ratios=[1, 1, 1.15]))
    ax = axs[0]
    jit = (np.random.default_rng(0).random(len(m)) - 0.5) * 0.4
    ax.scatter(m.n_k_v1 + jit, m.n_hat, s=5, color=POS, alpha=0.4, lw=0)
    lim = [3, 42]
    ax.plot(lim, lim, color=TEXT, lw=0.8)
    e = (m.n_hat - m.n_k_v1).abs()
    ax.set_xlabel("số bộ thật (nhãn huấn luyện: Kaggle v1)")
    ax.set_ylabel("số bộ dự đoán n̂ (ngoài fold)")
    ax.set_title(f"LightGBM n̂: sai số TB {vn(e.mean(), 2)} bộ, {vn((e < 1).mean() * 100, 0)} % đúng ±1")
    grid(ax, "both")
    ax = axs[1]
    labs = [("n_k_v1", "v1\n(nhãn học)"), ("n_k_cloudwip", "cloud-wip"), ("n_k_nogls", "nogls"), ("n_k_angles_g0", "angles-g0")]
    bias = [(m.n_hat - m[k]).mean() for k, _ in labs]
    mae = [(m.n_hat - m[k]).abs().mean() for k, _ in labs]
    xi = np.arange(len(labs))
    ax.bar(xi - 0.2, bias, 0.38, color=[POS if b >= 0 else NEG for b in bias], label="lệch TB (n̂ − n)")
    ax.bar(xi + 0.2, mae, 0.38, color=TEXT2, label="sai số tuyệt đối TB")
    for x0, b in zip(xi - 0.2, bias):
        ax.text(x0, b + (0.02 if b >= 0 else -0.02), vn(b, 2, True), ha="center", va="bottom" if b >= 0 else "top", fontsize=7.5)
    for x0, b in zip(xi + 0.2, mae):
        ax.text(x0, b + 0.02, vn(b, 2), ha="center", va="bottom", fontsize=7.5)
    ax.axhline(0, color=TEXT, lw=0.8)
    ax.set_xticks(xi, [l for _, l in labs])
    ax.set_title("Mô hình học từ v1 nên đoán thấp dần khi solver mạnh lên")
    ax.legend(fontsize=7.5, loc="lower left")
    grid(ax)
    ax = axs[2]
    imp = ml2["util"]["imp"]
    top = sorted(imp.items(), key=lambda x: -x[1])[:8][::-1]
    ax.barh([LBL.get(k, k) for k, _ in top], [v * 100 for _, v in top], color=POS, height=0.55)
    for y, (_, v_) in enumerate(top):
        ax.text(v_ * 100 + 0.5, y, f"{v_ * 100:.0f} %", va="center", fontsize=7.5)
    ax.set_title(f"Dự đoán độ khó (dùng vải) chỉ từ hình học: R² = {vn(ml2['util']['r2'], 2)}")
    ax.set_xlabel("tầm quan trọng (hoán vị, % tổng)")
    grid(ax, "x")
    note(fig, "Trái, giữa: mô hình n̂ đang chạy trong solver (models/target_lgbm_fold*.json), dự đoán ngoài fold. "
              "Phải: cây tăng cường (scikit-learn) 5 fold, 19 đặc trưng tĩnh, chỉ để phân tích.")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    save(fig, "eda_12_ml.png")


# ---------------------------------------------------------------- 13. lãng phí WA
def fig13():
    slack = (LW - m.n_ub * m.set_area) / 1e6
    fig, axs = plt.subplots(1, 2, figsize=(11, 3.9))
    ax = axs[0]
    b = pd.qcut(m.n_ub, 5)
    rows = []
    for k, lab in [("nogls", "nogls"), ("angles_g0", "angles-g0")]:
        loss = (m.n_ub - m[f"n_k_{k}"]) * m.set_area / 1e6
        rows.append((lab, slack.groupby(b, observed=True).mean(), loss.groupby(b, observed=True).mean()))
    xi = np.arange(5)
    lab_b = [f"cận {int(i.left) + 1}–{int(i.right)}" for i in slack.groupby(b, observed=True).mean().index]
    lab_b[0] = f"cận {int(m.n_ub.min())}–{int(slack.groupby(b, observed=True).mean().index[0].right)}"
    sl, l0 = rows[0][1].values, rows[0][2].values
    l1 = rows[1][2].values
    ax.bar(xi - 0.2, sl, 0.38, color=TEXT2, label="phần lẻ của cận (không tránh được)")
    ax.bar(xi - 0.2, l0, 0.38, bottom=sl, color=SEQ[2], label="khoảng tới cận: nogls")
    ax.bar(xi + 0.2, sl, 0.38, color=TEXT2)
    ax.bar(xi + 0.2, l1, 0.38, bottom=sl, color=CAT[1], label="khoảng tới cận: angles-g0")
    ax.set_xticks(xi, lab_b, fontsize=8)
    ax.set_ylabel("vải thừa WA trung bình (m²)")
    ax.set_title("Vải thừa mỗi đề theo nhóm cận trên")
    ax.set_ylim(0, 3.0)
    ax.legend(fontsize=7.5, loc="upper right")
    grid(ax)
    ax = axs[1]
    ax.hist(m.set_area_m2, bins=30, color=POS, edgecolor="white", lw=0.6)
    ax.set_xlabel("diện tích một bộ (m²) = WA giảm được khi thêm 1 bộ")
    ax.set_ylabel("số đề")
    ax.set_title("Thêm 1 bộ giảm WA 0,2–1,35 m² tuỳ đề")
    grid(ax)
    tot0 = (LW - m.n_k_nogls * m.set_area).sum() / 1e6
    tot1 = (LW - m.n_k_angles_g0 * m.set_area).sum() / 1e6
    note(fig, f"Tổng WA 1000 đề: nogls {vn(tot0, 0)} m², angles-g0 {vn(tot1, 0)} m². "
              f"Trung bình mỗi đề: {vn(slack.mean(), 2)} m² do làm tròn cận, phần còn lại do xếp chưa tới cận.")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    save(fig, "eda_13_vai_thua.png")


# ---------------------------------------------------------------- 14. sơ đồ xếp thật
def fig14():
    sys.path.insert(0, f"{S}/wt-ang/scripts")
    sys.path.insert(0, f"{S}/wt-ang")
    from plot_layouts import draw
    X = f"{E}/xep"
    rows = [("ang_g0", "set_000367", "đề dùng vải thấp nhất bộ đề"),
            ("ang_g0", "set_000332", "đề ở giữa bộ đề"),
            ("ang_g0", "set_000971", "đề dùng vải cao nhất"),
            ("nogls", "set_000709", "đề MBR lợi nhiều, mảnh lệch nhẹ: nogls"),
            ("ang_g0", "set_000709", "cùng đề: angles-g0")]
    fig, axs = plt.subplots(len(rows), 1, figsize=(9, 2.1 * len(rows) + 0.5))
    for ax, (ver, f, why) in zip(axs, rows):
        op = f"{X}/outputs/{ver}/{f}.out.json"
        if not os.path.exists(op):
            ax.axis("off")
            ax.set_title(f"{f}: thiếu kết quả", fontsize=9)
            continue
        inp = json.load(open(f"{DATA}/{f}.json"))
        rep = draw(ax, inp, json.load(open(op)), "")
        ub = int(m.set_index("file").loc[f, "n_ub"])
        ax.set_title(f"{f} · {why} — {rep['n']} bộ / cận {ub} · dùng vải {vn(rep['utilization'] * 100, 1)} %"
                     + ("" if rep["valid"] else " · LỖI"), fontsize=9, loc="left")
    fig.suptitle("Sơ đồ xếp thật (chạy lại ở máy, 105 s, cấu hình như kernel Kaggle)", x=0.01, ha="left", fontsize=11)
    note(fig, "Mỗi bộ một màu, viền đỏ = bộ bị verifier loại. Tấm vải 6000 × 1500 mm. Máy cá nhân nhanh hơn Kaggle nên số bộ có thể lệch ±1.")
    fig.tight_layout(rect=(0, 0.02, 1, 0.96))
    save(fig, "eda_14_xep_that.png")


if __name__ == "__main__":
    which = sys.argv[1:] or [f"fig{i}" for i in range(1, 15)]
    for w in which:
        globals()[w]()
