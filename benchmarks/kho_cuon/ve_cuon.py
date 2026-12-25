"""Vẽ từng cuộn vải được dùng thế nào: lấy cuộn theo danh sách so với tính theo kho cuộn, trên cùng một đơn đã tính.

Chạy: uv run --with matplotlib --with ortools python benchmarks/kho_cuon/ve_cuon.py ke_hoach/runs/<mã đơn> --out results/fig/kho_cuon_vi_du.png
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ke_hoach import kho_cuon as K  # noqa: E402
from ke_hoach.don import dien_tich_bo, doc_don, tran_cat  # noqa: E402

MAU = ("#2a78d6", "#1baf7a", "#4a3aa7", "#008300", "#e87ba4", "#eda100")  # mỗi sơ đồ một màu, hai bên dùng chung
BO, CAT, CHU, NHAT = "#e34948", "#d9d8d2", "#0b0b0b", "#52514e"


def ve(p: plt.Axes, ck: K.ChonKho, kh: K.KeHoachKho, ten: list[str], tua: str, mau: dict[K.Cot, str]) -> None:
    """Mỗi cuộn một thanh ngang: phần trải cho từng sơ đồ, rồi mẩu bỏ (đỏ) hoặc phần còn lại (xám)."""
    lop = K.so_lop(kh)
    for i, (c, _) in enumerate(lop.items()):
        bo = "/".join(f"{n}{t}" for t, n in zip(ten, c.v) if n)
        p.barh(0, 0, color=mau[c], label=f"Sơ đồ {i + 1}: {bo}, khổ {c.kho_mm / 10:g} cm, {ck.dai(c) / 1000:.1f} m".replace(".", ","))
    p.barh(0, 0, color=BO, label="Mẩu bỏ")
    p.barh(0, 0, color=CAT, label="Cất lại kho hoặc chưa mở")
    for r, w in enumerate(ck.cuon):
        x = 0.0
        for c in lop:
            for _ in range(kh.get((c, r), 0)):  # mỗi lớp một ô, để thấy số lớp
                p.barh(r, ck.dai(c) / 1000, left=x, height=0.72, color=mau[c], edgecolor="#fcfcfb", linewidth=1)
                x += ck.dai(c) / 1000
        con = w.met - x
        p.barh(r, con, left=x, height=0.72, color=BO if x and con < ck.giu / 1000 else CAT, edgecolor="#fcfcfb", linewidth=1)
    t = ck.tong(kh)
    p.set_yticks(range(len(ck.cuon)), [f"{w.ten} ({w.kho_mm / 10:g} cm)" for w in ck.cuon], fontsize=9)
    p.invert_yaxis()
    p.set_xlabel("Chiều dài cuộn (m)")
    p.set_title(f"{tua}\ntrải {t['trai_m']:.0f} m, bỏ {t['bo_m']:.0f} m, {t['lan_cat']} lần cắt, cộng quy ra vải {t['chi_phi_m']:.0f} m", loc="left", fontsize=12)
    p.spines[["top", "right"]].set_visible(False)
    p.set_facecolor("#fcfcfb")
    p.legend(loc="upper center", bbox_to_anchor=(0.46, -0.09), ncols=2, frameon=False, fontsize=9)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("don", type=Path, help="thư mục của một đơn có cuộn vải")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    doc = lambda f: json.loads((a.don / f).read_text(encoding="utf-8"))  # noqa: E731
    don, kq = doc_don(doc("don.json")), doc("ket_qua.json")
    cd, ten, Q = don["cai_dat"], [s["size"] for s in don["sizes"]], [s["sets"] for s in don["sizes"]]
    ck = K.ChonKho(Q, [tran_cat(q, cd) for q in Q], [dien_tich_bo(s["pieces"]) for s in don["sizes"]], cd, don["cuon"], cd["giu_m"])
    cot = {b["id"]: K.Cot(tuple(b["v"]), b["kho_mm"], b["dai_mm"]) for b in doc("bang_so_do.json")}
    re = min((p for p in kq["phuong_an"] if p["id"] not in ("rieng", "kho")), key=lambda p: p["tong_vai_m"] + p["so_lan_cat"] * cd["gia_cat_m"])
    moc = {cot[s["id"]]: s["tong_lop"] for s in re["so_do"]}
    sau = ck.gan(moc, 3.0)
    kh = ck.giai(list(cot.values()), 12.0, [sau] if sau else [])
    plt.rcParams.update({"font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"], "font.size": 10.5, "text.color": CHU, "axes.labelcolor": NHAT})
    fig, (p, q) = plt.subplots(1, 2, figsize=(14, 0.27 * len(ck.cuon) + 2.6), facecolor="#fcfcfb", sharex=True)
    lan_luot = ck.lan_luot(moc)
    mau = {c: MAU[i % len(MAU)] for i, c in enumerate(dict.fromkeys([*K.so_lop(lan_luot), *K.so_lop(kh)]))}
    ve(p, ck, lan_luot, ten, "Lập kế hoạch xong, lấy cuộn theo danh sách", mau)
    ve(q, ck, kh, ten, "Tính theo kho cuộn", mau)
    fig.tight_layout()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=140, bbox_inches="tight")
    print({"lan_luot": ck.tong(lan_luot), "chia_sau": sau and ck.tong(sau), "kho": ck.tong(kh)})


if __name__ == "__main__":
    main()
