"""So sánh định lượng Trước (baseline) vs Sau tối ưu trên PPJ-Bench v1 và vẽ biểu đồ 4 panel.

Chạy:
    MPLCONFIGDIR=/tmp/mpl /Users/macc/hackathon/benchmarks_raw/.venv/bin/python \
        benchmarks/ppj_v1/so_sanh.py \
        --truoc ket_qua/ppj_v1/baseline \
        --sau ket_qua/ppj_v1/sau_toi_uu
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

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


def tao_bao_cao_so_sanh(truoc_dir: Path, sau_dir: Path) -> tuple[Path, Path]:
    tk_t = json.loads((truoc_dir / "ppj_bench_summary.json").read_text(encoding="utf-8"))
    tk_s = json.loads((sau_dir / "ppj_bench_summary.json").read_text(encoding="utf-8"))

    # Tập PO cùng PASS ở cả 2 phiên bản (để so chi phí ngang hàng trên 8 PO chung + 12/12 PO mới)
    po_t = _doc_jsonl(truoc_dir / "po_raw.jsonl")
    po_s = _doc_jsonl(sau_dir / "po_raw.jsonl")
    po_t_map = {(r["ma_po"], r["che_do_canh_soi"]): r for r in po_t if r["hop_le"] and r["chi_phi_vnd"] is not None}
    po_s_map = {(r["ma_po"], r["che_do_canh_soi"]): r for r in po_s if r["hop_le"] and r["chi_phi_vnd"] is not None}
    cac_cd_po = ("hai_chieu", "nghieng_nhe", "cung_chieu_ao", "mot_chieu")
    po_chung_8 = sorted({
        r["ma_po"] for r in po_t
        if all((r["ma_po"], c) in po_t_map and (r["ma_po"], c) in po_s_map for c in cac_cd_po)
    })

    dong: list[str] = [
        "# Đối Chiếu Trước vs Sau Tối Ưu 5 Điểm Nghẽn — PPJ-Bench v1",
        "",
        f"- **Kiểm định hình học `verifier.py` (`khe ≥ 1,0005 mm` & góc canh sợi):** "
        f"Trước `{tk_t['tong_so_pass_verifier']}/{tk_t['tong_so_ca_verifier']}` → "
        f"Sau **`{tk_s['tong_so_pass_verifier']}/{tk_s['tong_so_ca_verifier']} PASS`**",
        "",
        "## 1. Track 2 — Hiệu suất trọng số PPJ (35% Denim · 30% Woven · 25% Knit · 10% Suit, trung vị 3 seed)",
        "",
        "| Chế độ canh sợi | Hiệu suất Trước | Hiệu suất Sau | Tăng hiệu suất | Phạt vải Trước (vs 2c) | Phạt vải Sau (vs 2c) | Cải thiện phạt |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    thu_tu_cd = ("hai_chieu", "nghieng_1", "nghieng_2", "nghieng_3", "cung_chieu_ao", "mot_chieu")
    for cd in thu_tu_cd:
        vt = tk_t["canh_soi_trong_so_ppj"].get(cd)
        vs = tk_s["canh_soi_trong_so_ppj"].get(cd)
        if not vt or not vs:
            continue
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
    es_t = {(e["ten"], e["che_do"]): e for e in tk_t["esicup_sota"]}
    es_s = {(e["ten"], e["che_do"]): e for e in tk_s["esicup_sota"]}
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
    po_bar_t, po_bar_s = [], []
    for cd in cac_cd_po:
        pt_v = tk_t["don_hang_po"][cd]
        ps_v = tk_s["don_hang_po"][cd]
        cp_t = sum(po_t_map[(p, cd)]["chi_phi_vnd"] for p in po_chung_8) / 1e6
        cp_s = sum(po_s_map[(p, cd)]["chi_phi_vnd"] for p in po_chung_8) / 1e6
        po_bar_t.append(cp_t)
        po_bar_s.append(cp_s)
        tiet_kiem = cp_t - cp_s
        dong.append(
            f"| {TEN_CD[cd]} | `{pt_v['so_po_pass']}/12 → {ps_v['so_po_pass']}/12` "
            f"| {cp_t:.2f} tr | **{cp_s:.2f} tr** | `{tiet_kiem:+.2f} tr` "
            f"| {ps_v['tong_vai_m']:,.1f} m / {ps_v['tong_chi_phi_trieu_vnd']:.2f} tr |"
        )

    out_md = sau_dir / "SO_SANH_TRUOC_SAU.md"
    out_md.write_text("\n".join(dong) + "\n", encoding="utf-8")

    # Vẽ biểu đồ 4 panel Trước vs Sau
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    fig, axes = plt.subplots(2, 2, figsize=(15.5, 10), dpi=180)
    fig.patch.set_facecolor("white")

    # Panel A: Hiệu suất trọng số PPJ Trước vs Sau
    ax = axes[0, 0]
    x = np.arange(len(thu_tu_cd))
    w = 0.36
    vals_t = [tk_t["canh_soi_trong_so_ppj"][c]["hs_ppj_trong_so_pct"] for c in thu_tu_cd]
    vals_s = [tk_s["canh_soi_trong_so_ppj"][c]["hs_ppj_trong_so_pct"] for c in thu_tu_cd]
    b1 = ax.bar(x - w / 2, vals_t, width=w, label="Trước tối ưu (baseline)", color="#a6bddb")
    b2 = ax.bar(x + w / 2, vals_s, width=w, label="Sau tối ưu 5 điểm nghẽn", color="#1f78b4")
    for b, v in zip(b2, vals_s):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.25, f"{v:.2f}", ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([TEN_CD[c] for c in thu_tu_cd], fontsize=8.5, rotation=12)
    ax.set_ylabel("Hiệu suất trọng số PPJ (%)")
    ax.set_title("A. Hiệu suất trọng số PPJ (6 cấu hình canh sợi, trung vị 3 seed)", fontweight="bold", fontsize=10.5)
    ax.set_ylim(78, 88)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    ax.legend(fontsize=8.5)

    # Panel B: Phạt vải / Tiết kiệm vải so với 2 chiều (Trước vs Sau)
    ax = axes[0, 1]
    cds_b = ("nghieng_1", "nghieng_2", "nghieng_3", "cung_chieu_ao", "mot_chieu")
    yb = np.arange(len(cds_b))
    pt_b = [tk_t["canh_soi_trong_so_ppj"][c]["lech_vai_ppj_vs_hai_chieu_pct"] for c in cds_b]
    ps_b = [tk_s["canh_soi_trong_so_ppj"][c]["lech_vai_ppj_vs_hai_chieu_pct"] for c in cds_b]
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
    ten_es = ("trousers", "shirts", "swim", "albano", "dagli")
    xe = np.arange(len(ten_es))
    w3 = 0.25
    e_t2 = [es_t[(t, "nghieng_2")]["hs_median"] * 100.0 for t in ten_es]
    e_s2 = [es_s[(t, "nghieng_2")]["hs_median"] * 100.0 for t in ten_es]
    e_sota = [es_s[(t, "nghieng_2")]["sota_khe1_uoc"] * 100.0 for t in ten_es]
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
    xp = np.arange(len(cac_cd_po))
    ax.bar(xp - w / 2, po_bar_t, width=w, label=f"Trước ({len(po_chung_8)} PO chung)", color="#fdbb84")
    b_ps = ax.bar(xp + w / 2, po_bar_s, width=w, label=f"Sau ({len(po_chung_8)} PO chung)", color="#2ca25f")
    for b, v, cd in zip(b_ps, po_bar_s, cac_cd_po):
        p_cnt = tk_s["don_hang_po"][cd]["so_po_pass"]
        ax.text(b.get_x() + b.get_width() / 2, v + 2.0, f"{v:.1f}tr\n({p_cnt}/12 PASS)",
                ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax.set_xticks(xp)
    ax.set_xticklabels([TEN_CD[c] for c in cac_cd_po], fontsize=9)
    ax.set_ylabel(f"Tổng chi phí {len(po_chung_8)} PO chung (triệu VNĐ)")
    ax.set_title(f"D. Đơn hàng PO PPJ: PASS tăng 33/48 → {sum(tk_s['don_hang_po'][c]['so_po_pass'] for c in cac_cd_po)}/48 & chi phí giảm",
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
