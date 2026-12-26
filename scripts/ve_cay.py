"""Vẽ cây nghiên cứu, cây nhánh và mốc vòng loại từ reports/CAY_NGHIEN_CUU.md.

Chạy: uv run --with matplotlib python scripts/ve_cay.py
Sửa số trong tệp .md rồi chạy lại là ảnh đổi theo.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
TEP = GOC / "reports" / "CAY_NGHIEN_CUU.md"
HINH = GOC / "results" / "fig"
NEN, MUC, MO, VACH = "#fcfcfb", "#1f1f1e", "#6b6a66", "#cfcdc5"
# trạng thái -> (màu, dấu trong ô, chữ chú giải); luôn có dấu + chữ, không chỉ dựa vào màu
TRANG_THAI = {
    "✅": ("#0a7d3c", "✓", "giữ"),
    "❌": ("#c0312f", "✕", "bỏ"),
    "➖": ("#7d7b75", "=", "hòa / để đối chiếu"),
    "🟡": ("#b87700", "?", "còn mở"),
}


def doc_muc(s: str, so: int) -> str:
    """Trả về phần thân của mục '## <so>. ...'."""
    m = re.search(rf"^## {so}\. .*?$(.*?)(?=^## |\Z)", s, re.M | re.S)
    if not m:
        raise ValueError(f"không thấy mục {so}")
    return m.group(1)


def doc_cay(s: str) -> dict[str, list[tuple[str, list[tuple[str, str, str]]]]]:
    """Đọc mục 3: {thân: [(nhánh, [(trạng thái, tên, số)])]}."""
    cay: dict = {}
    for d in doc_muc(s, 3).splitlines():
        if d.startswith("### "):
            than = cay.setdefault(d[4:].strip(), [])
        elif d.startswith("#### "):
            than.append((d[5:].strip(), []))
        elif d.startswith("- "):
            phan = [p.strip().replace("`", "") for p in d[2:].split(" · ")]
            tt, ten = phan[0].split(" ", 1)
            than[-1][1].append((tt, ten, phan[1]))
    return cay


def doc_nhanh(s: str) -> list[tuple[int, str, str, str]]:
    """Đọc mục 4: [(độ sâu, tên nhánh, ghi chú, trạng thái)] theo thứ tự trong tệp."""
    ra = []
    for d in doc_muc(s, 4).splitlines():
        m = re.match(r"( *)- `([^`]+)` · (.*) · (\S+)$", d)
        if m:
            ra.append((len(m[1]) // 2, m[2], m[3].replace("`", ""), m[4]))
    return ra


def doc_moc(s: str) -> list[tuple[str, str, float, str]]:
    """Đọc bảng mục 6: [(ngày, bản, bộ/đề, máy)]."""
    ra = []
    for d in doc_muc(s, 6).splitlines():
        o = [x.strip() for x in d.strip("|").split("|")]
        if len(o) == 4 and re.match(r"\d\d/\d\d$", o[0]):
            ra.append((o[0], o[1], float(o[2].replace(",", ".")), o[3]))
    return ra


def _khung(plt, rong: float, cao: float, tieu_de: str):
    """Tạo hình một trục, đơn vị trục = inch, gốc ở góc trên trái."""
    fig = plt.figure(figsize=(rong, cao), facecolor=NEN)
    a = fig.add_axes((0, 0, 1, 1))
    a.set_xlim(0, rong)
    a.set_ylim(cao, 0)
    a.axis("off")
    a.text(0.3, 0.38, tieu_de, fontsize=15, fontweight="bold", color=MUC, va="center")
    return fig, a


def _dau(a, x: float, y: float, tt: str) -> None:
    """Chấm trạng thái: vòng tròn màu có dấu bên trong."""
    mau, dau, _ = TRANG_THAI[tt]
    a.scatter([x], [y], s=120, color=mau, zorder=3, linewidths=0)
    a.text(x, y + 0.005, dau, color="white", fontsize=8, fontweight="bold", ha="center", va="center", zorder=4)


def _chu_giai(a, x: float, y: float, dung: set[str]) -> None:
    """Hàng chú giải các trạng thái có dùng trong hình."""
    for tt, (_, _, chu) in TRANG_THAI.items():
        if tt in dung:
            _dau(a, x, y, tt)
            a.text(x + 0.16, y, chu, fontsize=10, color=MO, va="center")
            x += 0.55 + 0.085 * len(chu)


def _noi(a, x0: float, y0: float, x1: float, y1: float) -> None:
    """Nối cha với con bằng đường gấp khúc vuông."""
    xm = x0 + 0.16
    a.plot([x0, xm, xm, x1], [y0, y0, y1, y1], color=VACH, lw=1.4, zorder=1, solid_joinstyle="round")


def ve_cay(plt, than: str, nhom: list, ra: Path) -> None:
    """Vẽ một thân cây: thân -> hướng nghiên cứu -> từng ý đã thử."""
    import textwrap

    H, KHE = 0.3, 0.22
    n = sum(len(la) for _, la in nhom)
    cao = 1.25 + n * H + len(nhom) * KHE
    fig, a = _khung(plt, 16, cao, f"Cây nghiên cứu: {than.lower()}")
    _chu_giai(a, 0.42, 0.78, {tt for _, la in nhom for tt, _, _ in la})
    y, giua = 1.2, []
    for ten, la in nhom:
        ys = [y + (i + 0.5) * H for i in range(len(la))]
        ym = (ys[0] + ys[-1]) / 2
        giua.append(ym)
        a.text(1.55, ym, "\n".join(textwrap.wrap(ten, 25)), fontsize=11, fontweight="bold", color=MUC, va="center",
               bbox={"boxstyle": "round,pad=0.35", "fc": "#efede6", "ec": "none"}, zorder=3)
        for yi, (tt, t, so) in zip(ys, la):
            _noi(a, 3.95, ym, 4.4, yi)
            _dau(a, 4.45, yi, tt)
            a.text(4.65, yi, t, fontsize=10.5, color=MUC, va="center")
            a.text(9.35, yi, so, fontsize=10.5, color=MO, va="center")
        y = ys[-1] + 0.5 * H + KHE
    goc = (giua[0] + giua[-1]) / 2
    for ym in giua:
        _noi(a, 1.12, goc, 1.5, ym)
        a.plot([0.5, 1.12], [goc, goc], color=VACH, lw=1.4, zorder=1)
        a.plot([1.5, 3.95], [ym, ym], color=VACH, lw=1.4, zorder=1)
    a.text(0.3, goc, "\n".join(than.split(" ")), fontsize=13, fontweight="bold", color="white", va="center",
           bbox={"boxstyle": "round,pad=0.4", "fc": "#257de0", "ec": "none"}, zorder=3)
    fig.savefig(ra, dpi=130)
    plt.close(fig)


def ve_nhanh(plt, ds: list[tuple[int, str, str, str]], ra: Path) -> None:
    """Vẽ phả hệ các nhánh git, thụt theo độ sâu."""
    H, B = 0.29, 0.3
    fig, a = _khung(plt, 16, 1.3 + len(ds) * H, f"Cây nhánh git: {len(ds)} nhánh, tới 26/12/2026")
    _chu_giai(a, 0.42, 0.78, {d[3] for d in ds})
    cha: dict[int, float] = {}
    for i, (sau, ten, chu, tt) in enumerate(ds):
        y, x = 1.25 + i * H, 0.45 + sau * B
        if sau:
            a.plot([x - B, x - B, x], [cha[sau - 1], y, y], color=VACH, lw=1.4, zorder=1)
        cha[sau] = y
        _dau(a, x, y, tt)
        a.text(x + 0.18, y, ten, fontsize=10.5, fontweight="bold", color=MUC, va="center")
        a.text(9.1, y, chu, fontsize=10.5, color=MO, va="center")
    fig.savefig(ra, dpi=130)
    plt.close(fig)


def ve_moc(plt, moc: list[tuple[str, str, float, str]], ra: Path) -> None:
    """Vẽ số bộ/đề qua các mốc vòng loại."""
    fig, a = plt.subplots(figsize=(11, 5), facecolor=NEN)
    a.set_facecolor(NEN)
    v = [m[2] for m in moc]
    a.plot(range(len(v)), v, color="#257de0", lw=2, marker="o", ms=9, mec=NEN, mew=1.5)
    for i, x in enumerate(v):
        a.annotate(f"{x:.2f}".replace(".", ","), (i, x), (0, 11), textcoords="offset points", ha="center",
                   color=MUC, fontweight="bold")
    ngan = [m[1].split(" (")[0].replace(": ", ":\n").replace(" + ", "\n+ ").replace(", ", ",\n") for m in moc]
    a.set_xticks(range(len(v)), [f"{m[0]}\n{t}\n({m[3].replace(', ', ',\n')})" for m, t in zip(moc, ngan)], fontsize=8.5)
    a.set_ylim(17, 19.8)
    a.set_yticks([17, 17.5, 18, 18.5, 19, 19.5], ["17", "17,5", "18", "18,5", "19", "19,5"])
    a.set_ylabel("bộ/đề (trục bắt đầu từ 17)", color=MO)
    a.grid(axis="y", color="#e6e5e0")
    a.set_axisbelow(True)
    a.tick_params(colors=MO, length=0)
    for c in a.spines.values():
        c.set_visible(False)
    fig.suptitle("Vòng loại: số bộ trung bình trên 1.000 đề (khác máy, số luồng và số giây)", x=0.01, ha="left",
                 color=MUC, fontweight="bold")
    fig.tight_layout()
    fig.savefig(ra, dpi=130)
    plt.close(fig)


def main() -> int:
    """Đọc tệp .md rồi ghi bốn ảnh vào results/fig/."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.family"] = "DejaVu Sans"
    s = TEP.read_text(encoding="utf-8")
    cay = doc_cay(s)
    for than, ten in (("Vòng loại", "cay_vong_loai"), ("Chung kết", "cay_chung_ket")):
        ve_cay(plt, than, cay[than], HINH / f"{ten}.png")
    ve_nhanh(plt, doc_nhanh(s), HINH / "cay_nhanh.png")
    ve_moc(plt, doc_moc(s), HINH / "tien_hoa_vong_loai.png")
    print({k: sum(len(x) for _, x in v) for k, v in cay.items()}, len(doc_nhanh(s)), "nhánh", len(doc_moc(s)), "mốc")
    return 0


if __name__ == "__main__":
    sys.exit(main())
