"""Vẽ kế hoạch cắt thành PNG: các sơ đồ được chọn (đọc lại từ DXF đã xuất) và hiệu suất mọi lượt giác.

Chạy (trong giac_so_do/):
    uv run --with matplotlib python scripts/ve_ke_hoach.py ket_qua/rap_mau --out ../results/fig/giac_so_do_gd1.png
matplotlib chỉ dùng để vẽ hình báo cáo, không phải phụ thuộc của chương trình.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch, Polygon  # noqa: E402

MAU = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
CHU, CHU_PHU, LUOI, XAM = "#191919", "#666666", "#e5e5e5", "#b3b3b3"


def so(x: float, k: int = 1) -> str:
    """Số kiểu Việt Nam: dấu phẩy thập phân."""
    return f"{x:.{k}f}".replace(".", ",")


def doc_so_do(file_dxf: Path) -> list[tuple[str, list[tuple[float, float]]]]:
    """[(size, đỉnh)] của mọi chi tiết trong DXF do xuat.py ghi (polyline CAT rồi tới TEXT CHU)."""
    ra, cho = [], None
    for e in ezdxf.readfile(file_dxf).modelspace():
        if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "CAT":
            cho = [(p[0], p[1]) for p in e.get_points("xy")]
        elif e.dxftype() == "TEXT" and e.dxf.layer == "CHU" and cho is not None:
            ra.append((e.dxf.text.split()[-1], cho))
            cho = None
    return ra


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("thu_muc", help="thư mục kết quả có ke_hoach.json và so_do_*.dxf")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d = Path(a.thu_muc)
    kh = json.loads((d / "ke_hoach.json").read_text(encoding="utf-8"))
    sizes = list(kh["cau_hinh"]["don_hang"])
    mau = {s: MAU[i] for i, s in enumerate(sizes)}
    kho = kh["cau_hinh"]["kho_vai"]
    dai_max = max(sd["dai_mm"] for sd in kh["so_do"])

    cao = [kho / dai_max * 9 for _ in kh["so_do"]] + [2.2]
    fig, axs = plt.subplots(len(cao), 1, figsize=(10, sum(cao) + 1.6), gridspec_kw={"height_ratios": cao})
    for ax, sd in zip(axs, kh["so_do"]):
        for size, dinh in doc_so_do(d / sd["file"]):
            ax.add_patch(Polygon(dinh, closed=True, facecolor=mau[size], edgecolor="white", linewidth=0.6))
        ax.add_patch(Polygon([(0, 0), (sd["dai_mm"], 0), (sd["dai_mm"], kho), (0, kho)], closed=True,
                             fill=False, edgecolor=CHU_PHU, linewidth=0.8))
        ten = " ".join(f"{n}{s}" for s, n in sd["ty_le"].items() if n)
        ax.set_title(f"{ten} × {sd['lop']} lớp, {sd['ban']} bàn · dài {so(sd['dai_mm'] / 1000, 3)} m · "
                     f"hiệu suất {so(100 * sd['hieu_suat'])} %", loc="left", fontsize=10, color=CHU)
        ax.set_xlim(-20, dai_max + 20)
        ax.set_ylim(-20, kho + 20)
        ax.set_aspect("equal")
        ax.axis("off")

    ax = axs[-1]
    chon = {tuple(sd["ty_le"].values()) for sd in kh["so_do"]}
    hs = [(i + 1, 100 * g["hieu_suat"], tuple(g["ty_le"].values()) in chon) for i, g in enumerate(kh["da_giac"])]
    ax.scatter([i for i, _, c in hs if not c], [h for _, h, c in hs if not c], s=28, color=XAM,
               label="đã giác, không dùng", zorder=3)
    ax.scatter([i for i, _, c in hs if c], [h for _, h, c in hs if c], s=40, color=MAU[0],
               label="được chọn vào kế hoạch", zorder=4)
    ax.set_xlabel("lượt giác", color=CHU_PHU, fontsize=9)
    ax.set_ylabel("hiệu suất (%)", color=CHU_PHU, fontsize=9)
    ax.grid(axis="y", color=LUOI, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(XAM)
    ax.tick_params(colors=CHU_PHU, labelsize=8)
    ax.legend(loc="lower right", frameon=False, fontsize=8)
    dung = "dừng tự nhiên" if kh["dung_tu_nhien"] else "dừng vì hết lượt giác"
    ax.set_title(f"{kh['so_lan_giac']} lượt giác, {dung}", loc="left", fontsize=10, color=CHU)

    fig.legend(handles=[Patch(facecolor=mau[s], label=f"size {s}") for s in sizes], loc="upper right",
               ncol=len(sizes), frameon=False, fontsize=9)
    tien = f"{kh['chi_phi_dong']:,.0f}".replace(",", ".")  # dấu chấm ngăn hàng nghìn
    fig.suptitle(f"Kế hoạch cắt: {so(kh['tong_vai_m'])} m vải, {kh['so_ban']} bàn, {tien} đồng",
                 x=0.01, ha="left", fontsize=12, color=CHU)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, dpi=150, facecolor="white")
    print(f"Đã ghi {a.out}")


if __name__ == "__main__":
    main()
