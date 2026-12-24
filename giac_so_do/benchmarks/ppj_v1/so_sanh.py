"""So sánh định lượng Trước (baseline) vs Sau tối ưu trên PPJ-Bench v1 và vẽ biểu đồ 4 panel.

Chạy:
    MPLCONFIGDIR=/tmp/mpl /Users/macc/hackathon/benchmarks_raw/.venv/bin/python \
        benchmarks/ppj_v1/so_sanh.py \
        --truoc ket_qua/ppj_v1/baseline \
        --sau ket_qua/ppj_v1/sau_toi_uu
Không có matplotlib (ví dụ `.venv` của giac_so_do) vẫn chạy được: biểu đồ được vẽ bằng thư viện chuẩn
ra `ppj_bench_v1_truoc_sau.svg` thay cho file `.png`.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import sys
from pathlib import Path
from typing import Any, Sequence

GOC_GIAC = Path(__file__).resolve().parents[2]
TEN_CD = {
    "hai_chieu": "2 chiều (0°/180°)",
    "mot_chieu": "1 chiều (0°)",
    "nghieng_1": "Nghiêng ±1°",
    "nghieng_2": "Nghiêng ±2°",
    "nghieng_3": "Nghiêng ±3°",
    "nghieng_nhe": "Nghiêng nhẹ",
    "cung_chieu_ao": "Cùng chiều áo",
}
TEN_KHOI = {
    "denim": "Denim (35%)",
    "woven": "Woven (30%)",
    "knit": "Knit (25%)",
    "suit": "Suit (10%)",
}


def _doc_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(d) for d in path.read_text(encoding="utf-8").splitlines() if d.strip()]


def _co_so(d: Any, *khoa: str) -> bool:
    """`d` là dict có đủ các khóa và giá trị đều là số hữu hạn (chặn bool/NaN/Inf)."""
    return isinstance(d, dict) and all(
        not isinstance(d.get(k), bool) and isinstance(d.get(k), (int, float)) and math.isfinite(d[k])
        for k in khoa
    )


# Biểu đồ dự phòng bằng SVG thuần. Mỗi phiên bản giữ một màu ở cả 4 panel.
MAU_TRUOC, MAU_SAU, MAU_SOTA = "#257de0", "#f47230", "#00b894"
MUC, MUC_PHU, LUOI = "#191919", "#666666", "#e5e5e5"
RONG, CAO = 1240, 940
Chuoi = tuple[str, str, Sequence[float]]  # (tên, màu, giá trị theo nhóm)


def _chu_svg(x: float, y: float, chu: str, co: int = 11, neo: str = "middle", mau: str = MUC, dam: bool = False) -> str:
    net = ' font-weight="700"' if dam else ""
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{co}" text-anchor="{neo}" fill="{mau}"{net}>'
            f"{html.escape(chu)}</text>")


def _vach_chia(thap: float, cao: float) -> list[float]:
    """Khoảng 5 vạch chia tròn (1, 2, 5 × 10^k) phủ trọn đoạn [thap, cao]."""
    tho = max(cao - thap, 1e-9) / 5.0
    mu = 10.0 ** math.floor(math.log10(tho))
    buoc = next(b * mu for b in (1, 2, 5, 10) if b * mu >= tho * 0.999)
    dau, cuoi = math.floor(thap / buoc + 1e-9), math.ceil(cao / buoc - 1e-9)
    return [i * buoc for i in range(dau, max(cuoi, dau + 1) + 1)]


def _panel(
    x0: float, y0: float, tieu_de: str, truc: str, nhom: Sequence[str], chuoi: Sequence[Chuoi],
    nhan: Sequence[Sequence[str]], ngang: bool = False,
) -> str:
    """Panel cột nhóm. `nhan` ghi trên chuỗi "Sau"; `ngang=True` vẽ thanh ngang quanh mốc 0."""
    w, h = RONG / 2 - 40, 400.0
    trai, phai, tren, duoi = x0 + (120 if ngang else 52), x0 + w - 12, y0 + 72, y0 + h - 34
    ra = [_chu_svg(x0, y0 + 16, tieu_de, 14, "start", dam=True), _chu_svg(x0, y0 + 34, truc, 11, "start", MUC_PHU)]
    if not nhom:
        return "".join([*ra, _chu_svg(x0 + w / 2, y0 + h / 2, "Không có dữ liệu chung để so sánh", 12, mau=MUC_PHU)])
    x = x0
    for ten, mau, _ in chuoi:
        ra.append(f'<rect x="{x:.1f}" y="{y0 + 44:.1f}" width="10" height="10" rx="2" fill="{mau}"/>'
                  + _chu_svg(x + 15, y0 + 53, ten, 11, "start"))
        x += 32 + 6.4 * len(ten)

    gia_tri = [v for _, _, vs in chuoi for v in vs]
    thap, cao = min(gia_tri), max(gia_tri)
    dem = max(cao - thap, 0.5) * 0.18  # chừa chỗ cho nhãn
    vach = _vach_chia(min(0.0, thap - dem), max(0.0, cao + dem)) if ngang else _vach_chia(max(0.0, thap - dem), cao + dem)
    v0, v1 = vach[0], vach[-1]

    def vi_tri(v: float) -> float:
        ty_le = (v - v0) / (v1 - v0)
        return trai + ty_le * (phai - trai) if ngang else duoi - ty_le * (duoi - tren)

    le = 0 if vach[1] - vach[0] >= 1 else 1 if vach[1] - vach[0] >= 0.1 else 2
    for v in vach:
        p = vi_tri(v)
        goc = abs(v) < 1e-9 if ngang else v == v0
        mau = MUC_PHU if goc else LUOI
        if ngang:
            ra.append(f'<line x1="{p:.1f}" y1="{tren}" x2="{p:.1f}" y2="{duoi}" stroke="{mau}"/>'
                      + _chu_svg(p, duoi + 16, f"{v:.{le}f}", 10, mau=MUC_PHU))
        else:
            ra.append(f'<line x1="{trai}" y1="{p:.1f}" x2="{phai}" y2="{p:.1f}" stroke="{mau}"/>'
                      + _chu_svg(trai - 6, p + 3.5, f"{v:.{le}f}", 10, "end", MUC_PHU))

    o = ((duoi - tren) if ngang else (phai - trai)) / len(nhom)
    day = min(28.0, o * 0.72 / len(chuoi))
    moc = vi_tri(0.0 if ngang else v0)
    for i, ten_nhom in enumerate(nhom):
        giua = (tren if ngang else trai) + (i + 0.5) * o
        ra.append(_chu_svg(trai - 8, giua + 4, ten_nhom, 11, "end") if ngang else
                  _chu_svg(giua, duoi + 17, ten_nhom, 11))
        for j, (ten, mau, vs) in enumerate(chuoi):
            a = giua + (j - len(chuoi) / 2) * day + 1  # chừa khe 2 px giữa hai cột
            p, b = vi_tri(vs[i]), day - 2
            r = min(4.0, abs(p - moc) / 2)
            if ngang:
                d = r if p >= moc else -r
                duong = f"M{moc:.1f} {a:.1f}H{p - d:.1f}q{d:.1f} 0 {d:.1f} {r:.1f}V{a + b - r:.1f}q0 {r:.1f} {-d:.1f} {r:.1f}H{moc:.1f}z"
            else:
                duong = f"M{a:.1f} {moc:.1f}V{p + r:.1f}q0 {-r:.1f} {r:.1f} {-r:.1f}H{a + b - r:.1f}q{r:.1f} 0 {r:.1f} {r:.1f}V{moc:.1f}z"
            ra.append(f'<path d="{duong}" fill="{mau}"/>')
            if ten != "Sau":
                continue
            for k, chu in enumerate(nhan[i]):
                if ngang:
                    ra.append(_chu_svg(p + (6 if p >= moc else -6), a + b / 2 + 4, chu, 11, "start" if p >= moc else "end", dam=True))
                else:
                    ra.append(_chu_svg(a + b / 2, p - 5 - 13 * (len(nhan[i]) - 1 - k), chu, 11, dam=k == 0))
    return "".join(ra)


def _ve_svg_4_panel(cac_panel: Sequence[str]) -> str:
    """Ghép 4 panel thành một file SVG độc lập (xmlns chỉ là tên không gian, không tải gì từ mạng)."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {RONG} {CAO}" width="{RONG}" height="{CAO}" '
            'font-family="Helvetica Neue, Arial, sans-serif"><title>PPJ-Bench v1: trước và sau tối ưu</title>'
            f'<rect width="{RONG}" height="{CAO}" fill="#ffffff"/>'
            + _chu_svg(24, 36, "PPJ-Bench v1: đối chiếu trước và sau tối ưu", 19, "start", dam=True)
            + "".join(cac_panel) + "</svg>\n")


def tao_bao_cao_so_sanh(truoc_dir: Path, sau_dir: Path) -> tuple[Path, Path]:
    """Ghi `SO_SANH_TRUOC_SAU.md` và biểu đồ vào `sau_dir`; trả (đường dẫn md, đường dẫn biểu đồ).

    Biểu đồ là PNG nếu có matplotlib, ngược lại là SVG. Chế độ hoặc bộ đề thiếu số liệu ở một bên
    thì bị bỏ khỏi phép so và được ghi tên ở cuối báo cáo.
    """
    tk_t = json.loads((truoc_dir / "ppj_bench_summary.json").read_text(encoding="utf-8"))
    tk_s = json.loads((sau_dir / "ppj_bench_summary.json").read_text(encoding="utf-8"))
    thu_tu_cd = ("hai_chieu", "nghieng_1", "nghieng_2", "nghieng_3", "cung_chieu_ao", "mot_chieu")
    cac_cd_po = ("hai_chieu", "nghieng_nhe", "cung_chieu_ao", "mot_chieu")
    cs_t, cs_s = tk_t.get("canh_soi_trong_so_ppj") or {}, tk_s.get("canh_soi_trong_so_ppj") or {}
    dh_t, dh_s = tk_t.get("don_hang_po") or {}, tk_s.get("don_hang_po") or {}
    khoa_cs = ("hs_ppj_trong_so_pct", "lech_vai_ppj_vs_hai_chieu_pct")
    cds_a = [c for c in thu_tu_cd if _co_so(cs_t.get(c), *khoa_cs) and _co_so(cs_s.get(c), *khoa_cs)]
    cds_po = [c for c in cac_cd_po if _co_so(dh_t.get(c), "so_po_pass") and _co_so(dh_s.get(c), "so_po_pass")]

    # Tập PO cùng PASS ở cả 2 phiên bản (để so chi phí ngang hàng trên 8 PO chung + 12/12 PO mới)
    po_t_map, po_s_map = (
        {(r.get("ma_po"), r.get("che_do_canh_soi")): r for r in _doc_jsonl(d / "po_raw.jsonl")
         if r.get("hop_le") and _co_so(r, "chi_phi_vnd")}
        for d in (truoc_dir, sau_dir))
    po_chung_8 = sorted({
        ma for ma, _ in po_t_map if cds_po and all((ma, c) in po_t_map and (ma, c) in po_s_map for c in cds_po)
    })

    dong: list[str] = [
        "# Đối Chiếu Trước vs Sau Tối Ưu 5 Điểm Nghẽn — PPJ-Bench v1",
        "",
        f"- **Kiểm định hình học `verifier.py` (`khe ≥ 1,0005 mm` & góc canh sợi):** "
        f"Trước `{tk_t.get('tong_so_pass_verifier', '—')}/{tk_t.get('tong_so_ca_verifier', '—')}` → "
        f"Sau **`{tk_s.get('tong_so_pass_verifier', '—')}/{tk_s.get('tong_so_ca_verifier', '—')} PASS`**",
        "",
        "## 1. Track 2 — Hiệu suất trọng số PPJ (35% Denim · 30% Woven · 25% Knit · 10% Suit, trung vị 3 seed)",
        "",
        "| Chế độ canh sợi | Hiệu suất Trước | Hiệu suất Sau | Tăng hiệu suất | Phạt vải Trước (vs 2c) | Phạt vải Sau (vs 2c) | Cải thiện phạt |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for cd in cds_a:
        vt, vs = cs_t[cd], cs_s[cd]
        d_hs = vs["hs_ppj_trong_so_pct"] - vt["hs_ppj_trong_so_pct"]
        pt = vt["lech_vai_ppj_vs_hai_chieu_pct"]
        ps = vs["lech_vai_ppj_vs_hai_chieu_pct"]
        d_p = ps - pt
        dong.append(
            f"| {TEN_CD[cd]} | {vt['hs_ppj_trong_so_pct']:.2f}% | **{vs['hs_ppj_trong_so_pct']:.2f}%** "
            f"| `{d_hs:+.2f} đ%` | `{pt:+.2f}%` | **`{ps:+.2f}%`** | `{d_p:+.2f} đ%` |"
        )

    dong += [
        "",
        "## 2. Track 1 — Đối chứng ESICUP SOTA (trung vị 3 seed, khe 1,0005 mm)",
        "",
        "| Bộ ESICUP | Chế độ | Trước | Sau | Chênh | SOTA quy đổi khe 1mm |",
        "|---|---|---:|---:|---:|---:|",
    ]
    es_t, es_s = (
        {(e.get("ten"), e.get("che_do")): e for e in tk.get("esicup_sota") or [] if _co_so(e, "hs_median", "sota_khe1_uoc")}
        for tk in (tk_t, tk_s))
    for ten in ("trousers", "shirts", "swim", "albano", "mao", "marques", "dagli"):
        for cd in ("hai_chieu", "nghieng_2", "mot_chieu"):
            if (ten, cd) in es_t and (ten, cd) in es_s:
                ht = es_t[(ten, cd)]["hs_median"] * 100.0
                hs = es_s[(ten, cd)]["hs_median"] * 100.0
                sota1 = es_s[(ten, cd)]["sota_khe1_uoc"] * 100.0
                dong.append(
                    f"| `{ten}` | `{cd}` | {ht:.2f}% | **{hs:.2f}%** | `{hs - ht:+.2f} đ%` | {sota1:.2f}% |"
                )

    dong += [
        "",
        f"## 3. Track 3 — Đơn hàng PO doanh nghiệp PPJ (tỷ lệ PASS + chi phí trên {len(po_chung_8)} PO ngang hàng)",
        "",
        "| Chế độ | PO PASS (Trước → Sau) | Chi phí chung Trước | Chi phí chung Sau | Tiết kiệm (VNĐ) | Tổng 12 PO Sau (vải / chi phí) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    po_bar_t, po_bar_s = [], []  # luôn cùng độ dài và cùng thứ tự với cds_po
    for cd in cds_po:
        pt_v, ps_v = dh_t[cd], dh_s[cd]
        tong_sau = (f"{ps_v['tong_vai_m']:,.1f} m / {ps_v['tong_chi_phi_trieu_vnd']:.2f} tr"
                    if _co_so(ps_v, "tong_vai_m", "tong_chi_phi_trieu_vnd") else "—")
        if not po_chung_8:  # không có PO nào so ngang hàng được: không in chi phí 0 giả
            dong.append(f"| {TEN_CD[cd]} | `{pt_v['so_po_pass']}/12 → {ps_v['so_po_pass']}/12` | — | — | — | {tong_sau} |")
            continue
        cp_t = sum(po_t_map[(p, cd)]["chi_phi_vnd"] for p in po_chung_8) / 1e6
        cp_s = sum(po_s_map[(p, cd)]["chi_phi_vnd"] for p in po_chung_8) / 1e6
        po_bar_t.append(cp_t)
        po_bar_s.append(cp_s)
        tiet_kiem = cp_t - cp_s
        dong.append(
            f"| {TEN_CD[cd]} | `{pt_v['so_po_pass']}/12 → {ps_v['so_po_pass']}/12` "
            f"| {cp_t:.2f} tr | **{cp_s:.2f} tr** | `{tiet_kiem:+.2f} tr` "
            f"| {tong_sau} |"
        )

    ten_es = [t for t in ("trousers", "shirts", "swim", "albano", "dagli") if (t, "nghieng_2") in es_t and (t, "nghieng_2") in es_s]
    thieu = [f"Track 2 `{c}`" for c in thu_tu_cd if c not in cds_a] + [f"Track 3 `{c}`" for c in cac_cd_po if c not in cds_po]
    if thieu:
        dong += ["", f"> Không so được vì thiếu số liệu ở ít nhất một phiên bản: {', '.join(thieu)}."]

    out_md = sau_dir / "SO_SANH_TRUOC_SAU.md"
    out_md.write_text("\n".join(dong) + "\n", encoding="utf-8")

    # Số liệu chung của 4 panel Trước vs Sau
    vals_t = [cs_t[c]["hs_ppj_trong_so_pct"] for c in cds_a]
    vals_s = [cs_s[c]["hs_ppj_trong_so_pct"] for c in cds_a]
    cds_b = [c for c in cds_a if c != "hai_chieu"]
    pt_b = [cs_t[c]["lech_vai_ppj_vs_hai_chieu_pct"] for c in cds_b]
    ps_b = [cs_s[c]["lech_vai_ppj_vs_hai_chieu_pct"] for c in cds_b]
    e_t2 = [es_t[(t, "nghieng_2")]["hs_median"] * 100.0 for t in ten_es]
    e_s2 = [es_s[(t, "nghieng_2")]["hs_median"] * 100.0 for t in ten_es]
    e_sota = [es_s[(t, "nghieng_2")]["sota_khe1_uoc"] * 100.0 for t in ten_es]
    cds_d = cds_po if po_chung_8 else []
    tong_ca = 12 * len(cds_po)
    pass_t, pass_s = (sum(d[c]["so_po_pass"] for c in cds_po) for d in (dh_t, dh_s))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
    except ImportError:
        x2, y1, y2 = RONG / 2 + 16, 64, 504
        out_svg = sau_dir / "ppj_bench_v1_truoc_sau.svg"
        out_svg.write_text(_ve_svg_4_panel([
            _panel(24, y1, "A. Hiệu suất trọng số PPJ theo chế độ canh sợi", "Hiệu suất (%), trung vị 3 seed; trục không bắt đầu từ 0",
                   [TEN_CD[c] for c in cds_a], [("Trước", MAU_TRUOC, vals_t), ("Sau", MAU_SAU, vals_s)],
                   [[f"{v:.2f}"] for v in vals_s]),
            _panel(x2, y1, "B. Tilt Gain & Grain Penalty", "Chênh chiều dài vải so với 2 chiều (%); âm là tiết kiệm vải",
                   [TEN_CD[c] for c in cds_b], [("Trước", MAU_TRUOC, pt_b), ("Sau", MAU_SAU, ps_b)],
                   [[f"{v:+.2f}%"] for v in ps_b], ngang=True),
            _panel(24, y2, "C. ESICUP nghiêng ±2° so với SOTA~1", "Hiệu suất (%); SOTA quy đổi khe 1 mm; trục không bắt đầu từ 0",
                   ten_es, [("Trước", MAU_TRUOC, e_t2), ("Sau", MAU_SAU, e_s2), ("SOTA~1", MAU_SOTA, e_sota)],
                   [[f"{v:.2f}"] for v in e_s2]),
            _panel(x2, y2, f"D. 12 PO doanh nghiệp: PASS {pass_t}/{tong_ca} → {pass_s}/{tong_ca}",
                   f"Chi phí {len(po_chung_8)} PO chung (triệu VNĐ); trục không bắt đầu từ 0",
                   [TEN_CD[c] for c in cds_d], [("Trước", MAU_TRUOC, po_bar_t), ("Sau", MAU_SAU, po_bar_s)],
                   [[f"{v:.1f}", f"{dh_s[c]['so_po_pass']}/12 PASS"] for c, v in zip(cds_d, po_bar_s)]),
        ]), encoding="utf-8")
        return out_md, out_svg

    fig, axes = plt.subplots(2, 2, figsize=(15.5, 10), dpi=180)
    fig.patch.set_facecolor("white")

    # Panel A: Hiệu suất trọng số PPJ Trước vs Sau
    ax = axes[0, 0]
    x = np.arange(len(cds_a))
    w = 0.36
    ax.bar(x - w / 2, vals_t, width=w, label="Trước tối ưu (baseline)", color="#a6bddb")
    b2 = ax.bar(x + w / 2, vals_s, width=w, label="Sau tối ưu 5 điểm nghẽn", color="#1f78b4")
    for b, v in zip(b2, vals_s):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.25, f"{v:.2f}", ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([TEN_CD[c] for c in cds_a], fontsize=8.5, rotation=12)
    ax.set_ylabel("Hiệu suất trọng số PPJ (%)")
    ax.set_title("A. Hiệu suất trọng số PPJ (6 cấu hình canh sợi, trung vị 3 seed)", fontweight="bold", fontsize=10.5)
    ax.set_ylim(78, 88)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(fontsize=8.5)

    # Panel B: Phạt vải / Tiết kiệm vải so với 2 chiều (Trước vs Sau)
    ax = axes[0, 1]
    yb = np.arange(len(cds_b))
    ax.barh(yb + 0.18, pt_b, height=0.34, label="Trước tối ưu", color="#fcae91")
    bars_s = ax.barh(yb - 0.18, ps_b, height=0.34, label="Sau tối ưu", color=["#009e73" if v <= 0 else "#e6550d" for v in ps_b])
    ax.axvline(0.0, color="#222222", linewidth=1.0)
    for b, v in zip(bars_s, ps_b):
        off = 0.08 if v >= 0 else -0.08
        ha = "left" if v >= 0 else "right"
        ax.text(v + off, b.get_y() + b.get_height() / 2, f"{v:+.2f}%", va="center", ha=ha, fontsize=8.5, fontweight="bold")
    ax.set_yticks(yb)
    ax.set_yticklabels([TEN_CD[c] for c in cds_b], fontsize=9)
    ax.set_xlabel("Chênh chiều dài vải vs 2 chiều (%)  [âm = tiết kiệm]")
    ax.set_title("B. Tilt Gain & Grain Penalty — Trước vs Sau tối ưu", fontweight="bold", fontsize=10.5)
    ax.grid(axis="x", linestyle="--", alpha=0.4)
    ax.legend(fontsize=8.5)

    # Panel C: ESICUP `nghieng_2` + `hai_chieu` Trước vs Sau
    ax = axes[1, 0]
    xe = np.arange(len(ten_es))
    w3 = 0.25
    ax.bar(xe - w3, e_t2, width=w3, label="Nghiêng ±2° (Trước)", color="#a6bddb")
    ax.bar(xe, e_s2, width=w3, label="Nghiêng ±2° (Sau)", color="#009e73")
    ax.bar(xe + w3, e_sota, width=w3, label="SOTA ESICUP (quy đổi khe 1mm)", color="#888888")
    ax.set_xticks(xe)
    ax.set_xticklabels(ten_es, fontsize=9)
    ax.set_ylabel("Hiệu suất (%)")
    ax.set_title("C. Đối chứng ESICUP SOTA — Trước vs Sau tối ưu", fontweight="bold", fontsize=10.5)
    ax.set_ylim(66, 94)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(fontsize=8, loc="lower left")

    # Panel D: Tỷ lệ PO PASS & chi phí ngang hàng trên 8 PO chung
    ax = axes[1, 1]
    xp = np.arange(len(cds_d))
    ax.bar(xp - w / 2, po_bar_t, width=w, label=f"Trước ({len(po_chung_8)} PO chung)", color="#fdbb84")
    b_ps = ax.bar(xp + w / 2, po_bar_s, width=w, label=f"Sau ({len(po_chung_8)} PO chung)", color="#2ca25f")
    for b, v, cd in zip(b_ps, po_bar_s, cds_d):
        p_cnt = dh_s[cd]["so_po_pass"]
        ax.text(b.get_x() + b.get_width() / 2, v + 2.0, f"{v:.1f}tr\n({p_cnt}/12 PASS)",
                ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax.set_xticks(xp)
    ax.set_xticklabels([TEN_CD[c] for c in cds_d], fontsize=9)
    ax.set_ylabel(f"Tổng chi phí {len(po_chung_8)} PO chung (triệu VNĐ)")
    ax.set_title(f"D. Đơn hàng PO PPJ: PASS {pass_t}/{tong_ca} → {pass_s}/{tong_ca} & chi phí PO chung",
                 fontweight="bold", fontsize=10.2)
    if po_bar_t and po_bar_s:
        ax.set_ylim(min(po_bar_t + po_bar_s) * 0.88, max(po_bar_t + po_bar_s) * 1.09)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(fontsize=8.5)

    fig.suptitle("PPJ-Bench v1 — Đối Chiếu Định Lượng Trước vs Sau Tối Ưu 5 Điểm Nghẽn",
                 fontsize=13, fontweight="bold", y=0.98)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    out_png = sau_dir / "ppj_bench_v1_truoc_sau.png"
    fig.savefig(out_png, dpi=180)
    plt.close(fig)
    return out_md, out_png


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="So sánh định lượng Trước vs Sau trên PPJ-Bench v1")
    ap.add_argument("--truoc", type=Path, default=GOC_GIAC / "ket_qua" / "ppj_v1" / "baseline")
    ap.add_argument("--sau", type=Path, default=GOC_GIAC / "ket_qua" / "ppj_v1" / "sau_toi_uu")
    a = ap.parse_args(argv)
    md, png = tao_bao_cao_so_sanh(a.truoc, a.sau)
    print(f"Đã xuất báo cáo so sánh: {md}")
    print(f"Đã xuất biểu đồ so sánh: {png}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
