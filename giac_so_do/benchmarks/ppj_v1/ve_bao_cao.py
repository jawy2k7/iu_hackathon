"""Sinh báo cáo Markdown chẩn đoán chi tiết và biểu đồ 4 panel cho PPJ-Bench v1.

Chạy (dùng matplotlib qua uv offline hoặc benchmarks_raw/.venv, không cần thêm matplotlib vào giac_so_do):
    MPLCONFIGDIR=/tmp/mpl /Users/macc/hackathon/benchmarks_raw/.venv/bin/python \
        benchmarks/ppj_v1/ve_bao_cao.py --kq ket_qua/ppj_v1/baseline
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

GOC_GIAC = Path(__file__).resolve().parents[2]
THU_MUC_KQ_MAC_DINH = GOC_GIAC / "ket_qua" / "ppj_v1" / "baseline"

MAU = ["#257de0", "#e6550d", "#009e73", "#d99b00", "#8c564b", "#7b4173"]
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


def viet_bao_cao_md(thu_muc_kq: Path, tk: dict[str, Any]) -> Path:
    """Sinh báo cáo chẩn đoán tiếng Việt định lượng cho cả 3 track PPJ-Bench v1."""
    dong: list[str] = [
        "# Báo Cáo Baseline PPJ-Bench v1 — Chẩn Đoán Các Chế Độ Canh Sợi",
        "",
        f"- **Kiểm định hình học `verifier.py` (`khe ≥ 1,0005 mm` & góc canh sợi):** "
        f"**{tk['tong_so_pass_verifier']}/{tk['tong_so_ca_verifier']} PASS**",
        "- **Trọng số 4 phân khối PPJ:** Denim `35%` · Woven `30%` · Knit `25%` · Suit & Outerwear `10%`",
        "",
        "## 1. Tổng hợp trọng số PPJ theo 6 cấu hình canh sợi (trung vị 3 seed)",
        "",
        "| Chế độ canh sợi | Hiệu suất trọng số PPJ (%) | Chênh mét vải vs 2 chiều (%) | Diễn giải |",
        "|---|---:|---:|---|",
    ]
    thu_tu_cd = ["hai_chieu", "nghieng_1", "nghieng_2", "nghieng_3", "cung_chieu_ao", "mot_chieu"]
    for cd in thu_tu_cd:
        v = tk["canh_soi_trong_so_ppj"].get(cd)
        if not v:
            continue
        lech = v["lech_vai_ppj_vs_hai_chieu_pct"]
        dg = "Baseline chuẩn vải trơn" if cd == "hai_chieu" else (
            "Tiết kiệm vải (Tilt Gain)" if lech < 0 else "Hao vải do siết góc (Grain Penalty)"
        )
        dong.append(f"| {TEN_CD.get(cd, cd)} | **{v['hs_ppj_trong_so_pct']:.2f}%** | `{lech:+.2f}%` | {dg} |")

    dong += [
        "",
        "## 2. Phân rã hiệu suất (%) theo 4 phân khối PPJ",
        "",
        "| Phân khối PPJ | 2 chiều | Nghiêng ±1° | Nghiêng ±2° | Nghiêng ±3° | Cùng chiều áo | 1 chiều (0°) | Phạt 1 chiều vs 2 chiều |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for khoi in ("denim", "woven", "knit", "suit"):
        row = tk["canh_soi_theo_khoi"].get(khoi)
        if not row:
            continue
        def _val(c: str) -> str:
            x = row.get(c, {}).get("hs_tb_pct")
            return f"{x:.2f}%" if x is not None else "—"
        p1 = row.get("mot_chieu", {}).get("lech_vai_vs_hai_chieu_pct")
        p1_s = f"`{p1:+.2f}%`" if p1 is not None else "—"
        dong.append(
            f"| **{TEN_KHOI[khoi]}** | {_val('hai_chieu')} | {_val('nghieng_1')} | {_val('nghieng_2')} "
            f"| {_val('nghieng_3')} | {_val('cung_chieu_ao')} | {_val('mot_chieu')} | {p1_s} |"
        )

    if tk["esicup_sota"]:
        dong += [
            "",
            "## 3. Đối chứng SOTA quốc tế trên bộ ESICUP (khe an toàn 1,0005 mm)",
            "",
            "| Bộ ESICUP | Phân khối | Chế độ | Hiệu suất `nest` (median) | SOTA ước quy đổi khe 1mm | SOTA gốc khe 0mm | Chênh vs SOTA khe 1mm | CV 3 seed |",
            "|---|---|---|---:|---:|---:|---:|---:|",
        ]
        for es in tk["esicup_sota"]:
            lech = es["lech_vs_sota_khe1_pp"]
            lech_s = f"`{lech:+.2f} đ%`" if lech is not None else "—"
            dong.append(
                f"| `{es['ten']}` | {es['phan_khoi']} | `{es['che_do']}` | **{es['hs_median'] * 100:.2f}%** "
                f"| {es['sota_khe1_uoc'] * 100:.2f}% | {es['sota_khe0'] * 100:.2f}% | {lech_s} | {es['cv_pct']:.2f}% |"
            )

    if tk["don_hang_po"]:
        so_chung = next(iter(tk["don_hang_po"].values())).get("so_po_chung", 0)
        dong += [
            "",
            f"## 4. Kết quả đơn hàng doanh nghiệp PPJ End-to-End (đối chiếu ngang hàng trên {so_chung}/12 PO cùng PASS)",
            "",
            "| Chế độ canh sợi | PO PASS | Tổng vải chung (m) | Tổng bàn chung | Tổng chi phí chung (tr VNĐ) | Hiệu suất TB chung | Giây TB/PO |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        for cd in ("hai_chieu", "nghieng_nhe", "cung_chieu_ao", "mot_chieu"):
            v = tk["don_hang_po"].get(cd)
            if not v:
                continue
            hs_c = v.get("hs_tb_chung_pct")
            hs_s = f"{hs_c:.2f}%" if hs_c is not None else "—"
            dong.append(
                f"| {TEN_CD.get(cd, cd)} | {v['so_po_pass']}/{v['so_po']} | {v['tong_vai_chung_m']:.1f} m "
                f"| {v['tong_ban_chung']} | **{v['tong_chi_phi_chung_trieu_vnd']:.2f} tr** "
                f"| {hs_s} | {v['giay_tb']:.1f}s |"
            )

    out_md = thu_muc_kq / "BAO_CAO_PPJ_BENCH_V1.md"
    out_md.write_text("\n".join(dong) + "\n", encoding="utf-8")
    return out_md


def ve_bieu_do(thu_muc_kq: Path, tk: dict[str, Any]) -> Path:
    """Vẽ biểu đồ chẩn đoán 4 panel cho PPJ-Bench v1 (PNG 180 DPI)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    fig, axes = plt.subplots(2, 2, figsize=(15, 10), dpi=180)
    fig.patch.set_facecolor("white")

    # Panel A: Hiệu suất theo 4 phân khối PPJ × 4 chế độ chính
    ax = axes[0, 0]
    khoi_ds = [k for k in ("denim", "woven", "knit", "suit") if k in tk["canh_soi_theo_khoi"]]
    cd_4 = ["hai_chieu", "nghieng_2", "cung_chieu_ao", "mot_chieu"]
    x = np.arange(len(khoi_ds))
    w = 0.19
    for idx, cd in enumerate(cd_4):
        vals = [tk["canh_soi_theo_khoi"][k].get(cd, {}).get("hs_tb_pct") or 0.0 for k in khoi_ds]
        bars = ax.bar(x + (idx - 1.5) * w, vals, width=w, label=TEN_CD[cd], color=MAU[idx], edgecolor="white")
        for b, v in zip(bars, vals):
            if v > 0:
                ax.text(b.get_x() + b.get_width() / 2, v + 0.5, f"{v:.1f}", ha="center", va="bottom", fontsize=7.5)
    ax.set_xticks(x)
    ax.set_xticklabels([TEN_KHOI[k] for k in khoi_ds], fontsize=9)
    ax.set_ylabel("Hiệu suất sơ đồ trung vị (%)")
    ax.set_title("A. Hiệu suất vải theo 4 phân khối PPJ × 4 chế độ canh sợi", fontweight="bold", fontsize=10.5)
    ax.set_ylim(55, 95)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(fontsize=8, ncol=2, loc="lower right")

    # Panel B: Chênh lệch % tiêu hao vải so với 2 chiều (Grain Penalty & Tilt Gain)
    ax = axes[0, 1]
    cd_so = [c for c in ("nghieng_1", "nghieng_2", "nghieng_3", "cung_chieu_ao", "mot_chieu")
             if c in tk["canh_soi_trong_so_ppj"]]
    vals_b = [tk["canh_soi_trong_so_ppj"][c]["lech_vai_ppj_vs_hai_chieu_pct"] for c in cd_so]
    colors_b = ["#009e73" if v <= 0 else "#e6550d" for v in vals_b]
    y_pos = np.arange(len(cd_so))
    bars = ax.barh(y_pos, vals_b, color=colors_b, height=0.55)
    ax.axvline(0.0, color="#333333", linewidth=1.0)
    for b, v in zip(bars, vals_b):
        off = 0.12 if v >= 0 else -0.12
        ha = "left" if v >= 0 else "right"
        ax.text(v + off, b.get_y() + b.get_height() / 2, f"{v:+.2f}%", va="center", ha=ha, fontsize=9, fontweight="bold")
    ax.set_yticks(y_pos)
    ax.set_yticklabels([TEN_CD[c] for c in cd_so], fontsize=9)
    ax.set_xlabel("Chênh lệch chiều dài vải so với 2 chiều (%)  [âm = tiết kiệm]")
    ax.set_title("B. Tilt Gain vs Grain Penalty (trọng số PPJ 35/30/25/10)", fontweight="bold", fontsize=10.5)
    ax.grid(axis="x", linestyle="--", alpha=0.4)

    # Panel C: Đối chứng ESICUP SOTA (nest 2 chiều vs SOTA ước quy đổi khe 1mm vs nest 1 chiều)
    ax = axes[1, 0]
    es_by_name: dict[str, dict[str, float]] = {}
    for es in tk["esicup_sota"]:
        es_by_name.setdefault(es["ten"], {})[es["che_do"]] = es["hs_median"] * 100.0
        es_by_name[es["ten"]]["sota1"] = es["sota_khe1_uoc"] * 100.0
    ten_es = [t for t in ("trousers", "shirts", "swim", "albano", "mao", "marques", "dagli") if t in es_by_name]
    xe = np.arange(len(ten_es))
    w3 = 0.25
    v_sota = [es_by_name[t]["sota1"] for t in ten_es]
    v_2c = [es_by_name[t].get("hai_chieu", es_by_name[t].get("chuan_esicup", 0.0)) for t in ten_es]
    v_1c = [es_by_name[t].get("mot_chieu", 0.0) for t in ten_es]
    ax.bar(xe - w3, v_sota, width=w3, label="SOTA ESICUP (quy đổi khe 1mm)", color="#888888")
    ax.bar(xe, v_2c, width=w3, label="nest — 2 chiều (0°/180°)", color=MAU[0])
    ax.bar(xe + w3, v_1c, width=w3, label="nest — 1 chiều (0°)", color=MAU[1])
    ax.set_xticks(xe)
    ax.set_xticklabels(ten_es, fontsize=9)
    ax.set_ylabel("Hiệu suất (%)")
    ax.set_title("C. Đối chứng lõi `nest` trên 7 bộ chuẩn quốc tế ESICUP", fontweight="bold", fontsize=10.5)
    ax.set_ylim(55, 96)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(fontsize=8, loc="lower left")

    # Panel D: Tổng chi phí ngang hàng trên tập PO cùng PASS ở mọi chế độ (triệu VNĐ)
    ax = axes[1, 1]
    po_cds = [c for c in ("hai_chieu", "nghieng_nhe", "cung_chieu_ao", "mot_chieu") if c in tk["don_hang_po"]]
    so_chung = tk["don_hang_po"][po_cds[0]].get("so_po_chung", 0) if po_cds else 0
    cp_vals = [tk["don_hang_po"][c]["tong_chi_phi_chung_trieu_vnd"] for c in po_cds]
    vai_vals = [tk["don_hang_po"][c]["tong_vai_chung_m"] for c in po_cds]
    xp = np.arange(len(po_cds))
    bars = ax.bar(xp, cp_vals, width=0.52, color=[MAU[0], MAU[2], MAU[3], MAU[1]])
    for b, cp, mv in zip(bars, cp_vals, vai_vals):
        ax.text(b.get_x() + b.get_width() / 2, cp + max(cp_vals) * 0.015,
                f"{cp:.1f} tr\n({mv:,.0f} m)", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax.set_xticks(xp)
    ax.set_xticklabels([TEN_CD[c] for c in po_cds], fontsize=9)
    ax.set_ylabel(f"Tổng chi phí {so_chung} PO chung (triệu VNĐ)")
    ax.set_title(f"D. So sánh ngang hàng chi phí trên {so_chung}/12 PO cùng PASS", fontweight="bold", fontsize=10.5)
    if cp_vals:
        ax.set_ylim(min(cp_vals) * 0.85, max(cp_vals) * 1.08)
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    fig.suptitle("PPJ-Bench v1 — Chẩn Đoán Baseline 4 Chế Độ Canh Sợi (100% Kiểm Định Hình Học)",
                 fontsize=13, fontweight="bold", y=0.98)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    out_png = thu_muc_kq / "ppj_bench_v1_baseline.png"
    fig.savefig(out_png, dpi=180)
    plt.close(fig)
    return out_png


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Xuất báo cáo Markdown + biểu đồ PNG cho PPJ-Bench v1")
    ap.add_argument("--kq", type=Path, default=THU_MUC_KQ_MAC_DINH, help="thư mục chứa ppj_bench_summary.json")
    a = ap.parse_args(argv)
    tk = json.loads((a.kq / "ppj_bench_summary.json").read_text(encoding="utf-8"))
    md = viet_bao_cao_md(a.kq, tk)
    png = ve_bieu_do(a.kq, tk)
    print(f"Đã xuất báo cáo: {md}")
    print(f"Đã xuất biểu đồ: {png}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
