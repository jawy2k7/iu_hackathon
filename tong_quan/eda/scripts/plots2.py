"""Hình bổ sung cho EDA bản dễ hiểu (15–21). Chạy: uv run --with matplotlib --with pandas --with scipy python plots2.py"""
import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

E = "/private/tmp/claude-501/s/309769838334/scratchpad/eda"
OUT = "/Users/macc/hackathon/eda"
DATA = "/Users/macc/hackathon/ITHackathon/train"
TEXT, TEXT2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
POS, NEG, MID = "#257de0", "#ec4647", "#efefef"
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"]
SEQ = ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]
plt.rcParams.update({"font.size": 9, "text.color": TEXT, "axes.labelcolor": TEXT2, "xtick.color": TEXT2,
                     "ytick.color": TEXT2, "axes.edgecolor": BASE, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.titlesize": 9.5, "axes.titlelocation": "left",
                     "legend.frameon": False, "savefig.facecolor": "white", "savefig.dpi": 150})
m = pd.read_csv(f"{E}/master_y.csv")
p = pd.read_csv(f"{E}/pieces.csv")
p["w"] = p.area * p.q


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


def rep_piece(verts):
    """Mảnh đại diện (diện tích trung vị) của khuôn có `verts` đỉnh."""
    g = p[p.verts == verts].sort_values("area")
    r = g.iloc[len(g) // 2]
    d = json.load(open(f"{DATA}/{r.file}.json"))
    v = next(np.array(pc["vertices"], float) for pc in d["pieces"] if pc["id"] == r.pid)
    return v - v.min(0)


def thumb(ax, verts, color, title):
    v = rep_piece(verts)
    s = max(np.ptp(v[:, 0]), np.ptp(v[:, 1]))
    ax.add_patch(Polygon(v / s, closed=True, facecolor=color, alpha=0.35, edgecolor=color, lw=1.2))
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(-0.05, 1.05)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=7.5, loc="center")


# ---------------------------------------------------------------- 15. thư viện khuôn
def fig15():
    files_with = p.groupby("verts").file.nunique()
    share = p.groupby("verts").w.sum() / p.w.sum() * 100
    top = share.sort_values(ascending=False).index[:12]
    fig, axs = plt.subplots(2, 6, figsize=(12, 5.6), gridspec_kw=dict(hspace=0.55))
    for ax, v in zip(axs.flat, top):
        g = p[p.verts == v]
        col = POS
        thumb(ax, v, col, f"khuôn {v} đỉnh\ncó ở {files_with[v]} đề · {vn(share[v], 1)} % d.tích\n"
                          f"lồi {vn(g.convexity.mean(), 2)} · lệch {vn(g.tilt.median(), 1)}°")
    fig.suptitle("12 khuôn mảnh chiếm nhiều diện tích nhất (mỗi khuôn vẽ 1 mảnh cỡ trung vị, cùng chiều trong file đề)",
                 x=0.01, ha="left", fontsize=10.5)
    note(fig, "Cả 1000 đề chỉ có 35 số đỉnh khác nhau; 12 khuôn này chiếm phần lớn diện tích vải cần xếp. "
              "Mảnh vẽ phóng cho vừa ô, không cùng tỉ lệ.")
    fig.subplots_adjust(left=0.02, right=0.98, top=0.84, bottom=0.06, hspace=0.6)
    save(fig, "eda_15_khuon_manh.png")


# ---------------------------------------------------------------- 16. bản đồ liên hệ
FEAT = [("convexity_wmean", "Mảnh lồi (ít chỗ lõm)"), ("small_area", "Nhiều diện tích mảnh nhỏ cạnh thẳng"),
        ("n_ub", "Cận trên lớn (bộ nhỏ, nhiều bộ)"), ("aspect_wmean", "Mảnh thuôn dài"),
        ("rect_area", "Nhiều mảnh chữ nhật"), ("slight_area", "Mảnh lệch trục nhẹ 0,5–5°"),
        ("n_types", "Nhiều loại mảnh"), ("rep", "Mỗi loại lặp nhiều lần"),
        ("left_best_w", "Mảnh xếp chồng theo khổ bị dư"), ("tilt_frac5", "Mảnh lệch trục > 5°"),
        ("verts_total", "Nhiều đỉnh (đề nặng tính)"), ("t_il", "Lượt xếp đầu chậm"),
        ("n_curved", "Nhiều mảnh cong / bộ"), ("piece_area_med", "Mảnh to"), ("reflex_total", "Nhiều đỉnh lõm")]


def fig16():
    fig, axs = plt.subplots(1, 2, figsize=(12, 5.4), sharey=True)
    lab = [l for _, l in FEAT]
    for ax, (tgt, title) in zip(axs, [("util", "…với độ CHẶT của đề (dùng vải, angles-g0)"),
                                      ("d_mbr", "…với số bộ GÓC MBR thêm được (angles-g0 − nogls)")]):
        r = [m[f].corr(m[tgt], method="spearman") for f, _ in FEAT]
        yi = np.arange(len(r))[::-1]
        ax.barh(yi, r, height=0.6, color=[POS if v >= 0 else NEG for v in r])
        for y, v in zip(yi, r):
            ax.text(v + (0.015 if v >= 0 else -0.015), y, vn(v, 2, True), va="center",
                    ha="left" if v >= 0 else "right", fontsize=7.5)
        ax.axvline(0, color=TEXT, lw=0.8)
        for x in (-0.3, 0.3):
            ax.axvline(x, color=TEXT2, lw=0.6, ls=":")
        ax.set_xlim(-0.65, 0.65)
        ax.set_title(title)
        grid(ax, "x")
    axs[0].set_yticks(np.arange(len(lab))[::-1], lab)
    fig.suptitle("Bản đồ liên hệ: mỗi đặc điểm của đề liên quan thế nào tới kết quả (hệ số hạng ρ, 1000 đề)",
                 x=0.01, ha="left", fontsize=10.5)
    note(fig, "Xanh = đặc điểm càng nhiều thì kết quả càng cao; đỏ = càng thấp. |ρ| ≥ 0,3 (vạch chấm) là liên hệ rõ; "
              "|ρ| < 0,1 coi như không liên quan.")
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    save(fig, "eda_16_ban_do_lien_he.png")


# ---------------------------------------------------------------- 17. hai yếu tố
def fig17():
    a = pd.qcut(m.convexity_wmean, 4, labels=["lõm nhất", "lõm vừa", "lồi vừa", "lồi nhất"])
    b = pd.qcut(m.piece_area_med, 4, labels=["mảnh nhỏ", "nhỏ vừa", "to vừa", "mảnh to"])
    t = m.groupby([b, a], observed=True).util.mean().unstack() * 100
    c = m.groupby([b, a], observed=True).util.size().unstack()
    fig, ax = plt.subplots(figsize=(7, 4.4))
    cmap = LinearSegmentedColormap.from_list("s", ["#ffffff"] + SEQ)
    im = ax.imshow(t.values, cmap=cmap, vmin=72, vmax=84)
    for i in range(t.shape[0]):
        for j in range(t.shape[1]):
            v = t.values[i, j]
            ax.text(j, i, f"{vn(v, 1)} %\n({c.values[i, j]} đề)", ha="center", va="center", fontsize=8,
                    color="white" if v > 80 else TEXT)
    ax.set_xticks(range(4), t.columns)
    ax.set_yticks(range(4), t.index)
    ax.set_xlabel("độ lồi trung bình của mảnh →")
    ax.set_ylabel("← cỡ mảnh trung vị")
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(im, ax=ax, shrink=0.8)
    cb.outline.set_visible(False)
    cb.set_label("dùng vải (%)")
    ax.set_title("Mảnh nhỏ + lồi: 83 % vải; mảnh to + lõm: 74 %", fontsize=10.5)
    note(fig, "Mỗi ô = trung bình dùng vải của angles-g0 trên các đề thuộc ô đó (chia 4 nhóm đều theo mỗi trục).")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "eda_17_hai_yeu_to.png")


# ---------------------------------------------------------------- 18. khuôn làm khó / dễ
def fig18():
    rows = []
    for v, g in p.groupby("verts"):
        files = set(g.file)
        if len(files) < 100:
            continue
        inn = m.file.isin(files)
        rows.append((v, len(files), (m.util[inn].mean() - m.util[~inn].mean()) * 100, g.convexity.mean(),
                     g.tilt.median(), g.area.median()))
    t = pd.DataFrame(rows, columns=["v", "n", "d", "conv", "tilt", "area"]).sort_values("d")
    fig = plt.figure(figsize=(12, 6.2))
    gs = fig.add_gridspec(2, 6, height_ratios=[1, 2.3])
    hard, easy = t.head(3), t.tail(3)[::-1]
    for k, (_, r) in enumerate(list(hard.iterrows()) + list(easy.iterrows())):
        ax = fig.add_subplot(gs[0, k])
        col = NEG if k < 3 else POS
        thumb(ax, int(r.v), col, f"khuôn {int(r.v)} đỉnh: {vn(r.d, 1, True)} điểm\nlồi {vn(r.conv, 2)} · "
                                 f"lệch {vn(r.tilt, 1)}°\nmảnh ~{r.area / 1e4:.1f} dm²".replace(".", ","))
    ax = fig.add_subplot(gs[1, :])
    xi = np.arange(len(t))
    ax.bar(xi, t.d, color=[NEG if v < 0 else POS for v in t.d], width=0.7)
    ax.set_xticks(xi, [f"{int(v)}" for v in t.v], fontsize=7.5)
    ax.set_xlabel("khuôn (số đỉnh)")
    ax.set_ylabel("dùng vải: đề CÓ khuôn − đề KHÔNG có (điểm %)")
    ax.axhline(0, color=TEXT, lw=0.8)
    grid(ax)
    ax.set_title("Đề có khuôn to, lõm, lệch trục thì kém hơn; đề có mảnh nhỏ cạnh thẳng thì tốt hơn "
                 "(khuôn có mặt ở ≥ 100 đề)")
    note(fig, "Hàng trên: 3 khuôn làm đề khó nhất (đỏ) và 3 khuôn làm đề dễ nhất (xanh). Sau khi tính tới độ lồi và cỡ mảnh "
              "thì khác biệt gần như biến mất: khuôn khó vì nó to và lõm, không có gì 'đặc biệt' hơn.")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "eda_18_khuon_kho_de.png")


# ---------------------------------------------------------------- 19. hành trình phiên bản
HIST = [("v1", "v1\nBLF+cặp+GLS", True), ("tile_v1", "v1 +\nlặp khối", False), ("cloudwip", "cloud-wip\n(v2)", True),
        ("lgbm", "+ LightGBM", True), ("nopairs", "bỏ ghép\ncặp", False), ("step4", "bước\n4 mm", False),
        ("tile03", "lặp khối\n(tile03)", False), ("nogls", "tắt GLS\n(nogls)", True), ("portfolio", "danh mục\n+ GLS", False),
        ("pf_g0", "danh mục\nkhông GLS", False), ("angles_run", "góc MBR\n+ GLS", False), ("angles_g0", "góc MBR\nkhông GLS", True)]


def fig19():
    fig, ax = plt.subplots(figsize=(12, 4.6))
    xs = np.arange(len(HIST))
    ys = [m[f"n_k_{k}"].mean() for k, _, _ in HIST]
    best = np.maximum.accumulate(ys)
    ax.step(xs, best, where="post", color=POS, lw=2, label="kỷ lục đến thời điểm đó")
    for x, y, (k, lab, keep) in zip(xs, ys, HIST):
        ax.plot(x, y, "o", ms=9 if keep else 7, color=POS if keep else TEXT2, mec="white", mew=1.2)
        ax.text(x, y + (0.04 if keep else -0.05), vn(y, 2), ha="center", va="bottom" if keep else "top",
                fontsize=8, color=TEXT if keep else TEXT2)
    ax.set_xticks(xs, [lab for _, lab, _ in HIST], fontsize=7.5)
    ax.set_ylabel("bộ/đề (Kaggle, 1000 đề × 105 s)")
    ax.set_ylim(17.2, 18.35)
    ax.plot([], [], "o", color=POS, label="giữ lại (lên kỷ lục)")
    ax.plot([], [], "o", color=TEXT2, label="thử rồi loại")
    ax.legend(fontsize=8, loc="upper left")
    grid(ax)
    ax.set_title("Hành trình 12 phiên bản: +0,63 bộ/đề từ v1 tới angles-g0; 4 bước được giữ, 7 thử nghiệm bị loại")
    note(fig, "Xếp theo thứ tự chạy (gần đúng). Ba bước lớn: v1 → v2 (+0,30), tắt GLS (+0,14), góc MBR (+0,19).")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    save(fig, "eda_19_hanh_trinh.png")


# ---------------------------------------------------------------- 20. MBR và GLS kéo ngược nhau
def fig20():
    k = m.d_mbr.clip(-1, 2)
    lab = {-1: "MBR kém 1 bộ", 0: "MBR bằng", 1: "MBR +1 bộ", 2: "MBR +2, +3 bộ"}
    g = m.groupby(k).agg(gls=("d_glsang", "mean"), n=("d_glsang", "size"),
                         se=("d_glsang", lambda s: 1.96 * s.std() / np.sqrt(len(s))))
    fig, axs = plt.subplots(1, 2, figsize=(11, 3.9))
    ax = axs[0]
    xi = np.arange(len(g))
    ax.bar(xi, g.gls, color=[POS if v >= 0 else NEG for v in g.gls], width=0.6)
    ax.errorbar(xi, g.gls, yerr=g.se, fmt="none", ecolor=TEXT, elinewidth=0.9, capsize=3)
    for x, (v, n) in zip(xi, zip(g.gls, g.n)):
        ax.text(x + 0.33, min(v, 0) - 0.02, f"{vn(v, 2, True)}\n{n} đề", ha="left", va="top", fontsize=7.5)
    ax.axhline(0, color=TEXT, lw=0.8)
    ax.set_xticks(xi, [lab[i] for i in g.index])
    ax.set_ylim(-1.75, 0.3)
    ax.set_ylabel("Δ khi thêm GLS vào góc MBR (bộ/đề)")
    ax.set_title(f"Đề MBR lợi càng nhiều thì GLS lấy lại càng nhiều (ρ = {vn(m.d_mbr.corr(m.d_glsang, method='spearman'), 2, True)})")
    grid(ax)
    ax = axs[1]
    tab = pd.crosstab(m.d_mbr.clip(-1, 2), m.n_k_angles_run - m.n_k_nogls)
    net = (m.n_k_angles_run - m.n_k_nogls)
    vals = [((m.d_mbr.clip(-1, 2) == i) & (net > 0)).sum() for i in g.index], \
           [((m.d_mbr.clip(-1, 2) == i) & (net == 0)).sum() for i in g.index], \
           [((m.d_mbr.clip(-1, 2) == i) & (net < 0)).sum() for i in g.index]
    bottom = np.zeros(len(g))
    for v, c, name in zip(vals, [POS, "#c2c2c2", NEG], ["MBR + GLS vẫn hơn nogls", "bằng nogls", "kém nogls"]):
        ax.bar(xi, v, bottom=bottom, color=c, width=0.6, label=name, edgecolor="white", lw=1)
        bottom += np.array(v)
    ax.set_xticks(xi, [lab[i] for i in g.index])
    ax.set_ylabel("số đề")
    ax.set_title("Sau khi thêm GLS, phần lợi của MBR còn lại bao nhiêu")
    ax.legend(fontsize=7.5)
    grid(ax)
    del tab
    note(fig, "GLS chiếm 40 % thời gian; khi đó BLF góc MBR không đủ giờ để tìm bộ thứ n+1 nữa. "
              "Trục hoành: kết quả angles-g0 − nogls của từng đề.")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    save(fig, "eda_20_mbr_gls.png")


# ---------------------------------------------------------------- 21. tốc độ và giai đoạn tìm kiếm
def fig21():
    b = pd.qcut(m.t_il, 5)
    g = m.groupby(b, observed=True).agg(t=("t_il", "median"), il=("eff_il", "mean"), fin=("eff", "mean"),
                                        sg=("search_gain", "mean"))
    fig, axs = plt.subplots(1, 2, figsize=(11, 3.9))
    ax = axs[0]
    xi = np.arange(len(g))
    ax.plot(xi, g.il * 100, "o-", color=TEXT2, lw=2, ms=6, mec="white", label="sau lượt xếp đầu tiên")
    ax.plot(xi, g.fin * 100, "o-", color=POS, lw=2, ms=6, mec="white", label="kết quả cuối (105 s)")
    for x, a, f in zip(xi, g.il * 100, g.fin * 100):
        ax.annotate("", (x, f - 0.2), (x, a + 0.2), arrowprops=dict(arrowstyle="->", color=CAT[1], lw=1.2))
    ax.set_xticks(xi, [f"~{vn(t, 1)} s" for t in g.t])
    ax.set_xlabel("thời gian lượt xếp đầu (5 nhóm × 200 đề), nhanh → chậm")
    ax.set_ylabel("n / cận (%)")
    ax.set_ylim(74, 85)
    ax.legend(fontsize=7.5, loc="upper right")
    ax.set_title("Lượt đầu như nhau (~76 %); khác biệt sinh ra ở giai đoạn tìm kiếm")
    grid(ax)
    ax = axs[1]
    ug = pd.qcut(m.n_ub, 3, labels=["cận nhỏ (6–17)", "cận vừa (18–25)", "cận lớn (26–43)"])
    tg = pd.qcut(m.t_il, 3, labels=["nhanh", "vừa", "chậm"])
    t = m.pivot_table(index=tg, columns=ug, values="search_gain_rel", aggfunc="mean", observed=True) * 100
    x3 = np.arange(3)
    for i, c in enumerate(t.columns):
        ax.bar(x3 + (i - 1) * 0.26, t[c], 0.24, color=CAT[i], label=str(c))
        for x, v in zip(x3 + (i - 1) * 0.26, t[c]):
            ax.text(x, v + 0.08, vn(v, 1), ha="center", fontsize=7)
    ax.set_xticks(x3, ["lượt đầu nhanh", "vừa", "chậm"])
    ax.set_ylabel("giai đoạn tìm kiếm thêm (% cận)")
    ax.set_title("Cùng nhóm cận, đề nhanh vẫn được thêm nhiều hơn")
    ax.legend(fontsize=7.5, loc="upper right")
    ax.set_ylim(0, 7.5)
    grid(ax)
    note(fig, "Lượt đầu = lượt BLF xen kẽ (n_il, đo trên cloud). Kết quả cuối = angles-g0 trên Kaggle. "
              "Mũi tên cam = phần giai đoạn tìm kiếm (tìm nhị phân mục tiêu + thử lại + danh mục) thêm vào.")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    save(fig, "eda_21_toc_do_tim_kiem.png")




# ---------------------------------------------------------------- 22. sơ đồ chuỗi liên hệ
def fig22():
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(12.5, 6.2))
    ax.set_xlim(0, 100)
    ax.set_ylim(2, 60)
    ax.axis("off")

    def box(x, y, w, h, txt, kind="feat"):
        fc = {"feat": "#f3f3f3", "mid": "#e3effd", "out": "#0e3d7e", "bad": "#fde4e4"}[kind]
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2", fc=fc,
                                    ec=fc if kind == "out" else "#c2c2c2", lw=1))
        ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=8.3,
                color="white" if kind == "out" else TEXT)

    def arr(p0, p1, txt="", color=TEXT2, tx=None, ha="center", va="bottom", ls="-"):
        ax.annotate("", p1, p0, arrowprops=dict(arrowstyle="-|>", color=color, lw=1.6, ls=ls))
        if txt:
            x, y = tx or ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2 + 1)
            ax.text(x, y, txt, ha=ha, va=va, fontsize=7.6, color=color)

    # cột 1: đặc điểm đề; cột 2: khi giải; cột 3: tìm kiếm / GLS; cột 4: kết quả
    box(1, 45, 19, 10, "Hình dạng mảnh\nlồi hay lõm, to hay nhỏ,\ncó mảnh nhỏ lấp khe")
    box(1, 27, 19, 9, "Số đỉnh của đề\n(tổng đỉnh, mảnh cong)")
    box(1, 8, 19, 9, "Mảnh lớn lệch trục\nnhẹ (≤ 5°) hay mạnh")
    box(29, 45, 20, 10, "Lượt xếp đầu\n(~76 % cận, đề nhanh\nhay chậm đều vậy)", "mid")
    box(29, 27, 20, 9, "Tốc độ tính\n(giây cho lượt đầu)", "mid")
    box(29, 8, 20, 9, "Góc MBR", "mid")
    box(57, 27, 20, 9, "Giai đoạn tìm kiếm\n(mục tiêu n+1, thử lại)", "mid")
    box(57, 8, 20, 9, "GLS chiếm 40 % giờ\n(bản cũ)", "bad")
    box(85, 27, 14, 28, "SỐ BỘ CUỐI\n\ndùng vải\n63–89 %", "out")
    arr((20.6, 50), (28.4, 50), "lồi, mảnh nhỏ\n→ chặt hơn", tx=(24.5, 51.2))
    arr((49.6, 50), (84.4, 50), "nền: ~76 % cận", tx=(67, 51))
    arr((20.6, 31.5), (28.4, 31.5), "ρ +0,85", tx=(24.5, 32.5))
    arr((49.6, 31.5), (56.4, 31.5), "nhanh: +6,2 % cận\nchậm: +4,4 % cận", tx=(53, 37), va="bottom")
    arr((77.6, 31.5), (84.4, 31.5), "cộng\nthêm", tx=(81, 32.5))
    arr((20.6, 12.5), (28.4, 12.5), "nhẹ: +0,40 bộ\nmạnh: +0,12", tx=(24.5, 13.6), va="bottom")
    arr((49.6, 14), (56.4, 28), "MBR cần giờ\ntìm kiếm", color=POS, tx=(48.6, 20.5), ha="right")
    arr((67, 17.6), (67, 26.4), "lấy bớt giờ: đề MBR +1 bộ\nthì GLS lấy lại −0,83", color=NEG,
        tx=(68.3, 20.5), ha="left", va="center")
    ax.plot([39, 39], [36.6, 44.4], color="#c2c2c2", lw=1, ls=":")
    fig.suptitle("Các mối liên hệ nối với nhau thế nào (tóm tắt EDA)", x=0.01, ha="left", fontsize=11)
    note(fig, "Ô xám = đặc điểm của đề; ô xanh nhạt = điều xảy ra khi giải; ô xanh đậm = kết quả; ô đỏ = thứ làm hại. "
              "Số trên mũi tên lấy từ 1000 đề Kaggle (xem các mục B–D).")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    save(fig, "eda_22_chuoi_lien_he.png")


if __name__ == "__main__":
    for w in sys.argv[1:] or [f"fig{i}" for i in range(15, 23)]:
        globals()[w]()
