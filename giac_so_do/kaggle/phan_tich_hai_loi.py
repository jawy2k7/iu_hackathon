"""So ghép cặp hai lõi giác từ hai_loi_p*.jsonl (cùng mã, seed, giây, máy): bảng Markdown và hình PNG.

    uv run --with matplotlib python kaggle/phan_tich_hai_loi.py <thư mục kết quả>
Sai số chuẩn tính trên trung bình từng mã (12 mã), không tính trên từng lượt, vì ba seed của một mã không độc lập.
"""
from __future__ import annotations

import json
import statistics as st
import sys
from pathlib import Path

NFP = ("hai_chieu", "mot_chieu", "cung_chieu_ao", "tu_do")
TEN = {"hai_chieu": "2 chiều", "mot_chieu": "1 chiều", "cung_chieu_ao": "Cùng chiều áo", "tu_do": "Tự do",
       "bon_chieu": "4 chiều", "nghieng_1": "Nghiêng ±1°", "nghieng_2": "Nghiêng ±2°", "nghieng_3": "Nghiêng ±3°"}


def doc(thu_muc: Path) -> dict[tuple, dict]:
    """{(mã, chế độ, giây, seed, lõi): bản ghi}."""
    ds = [json.loads(d) for f in sorted(thu_muc.glob("hai_loi_p*.jsonl")) for d in f.read_text(encoding="utf-8").splitlines()]
    return {(r["ma"], r["che_do"], r["giay"], r["seed"], r["dong_co"]): r for r in ds}


def so(kq: dict[tuple, dict], cd_a: str, loi_a: str, cd_b: str, loi_b: str, giay: float) -> dict | None:
    """Hiệu suất B trừ A (điểm %), ghép cặp theo (mã, seed); chỉ lấy cặp cả hai đều hợp lệ."""
    cap: dict[str, list[tuple[float, float]]] = {}
    bo = 0
    for (ma, cd, g, seed, loi), a in kq.items():
        if (cd, loi, g) != (cd_a, loi_a, giay):
            continue
        b = kq.get((ma, cd_b, g, seed, loi_b))
        if b is None:
            continue
        if a["loi"] or b["loi"]:
            bo += 1
            continue
        cap.setdefault(ma, []).append((a["hs"], b["hs"]))
    if len(cap) < 2:
        return None
    tb = {ma: st.fmean(y - x for x, y in ds) for ma, ds in cap.items()}
    d = list(tb.values())
    return {"a": st.fmean(st.fmean(x for x, _ in ds) for ds in cap.values()),
            "b": st.fmean(st.fmean(y for _, y in ds) for ds in cap.values()),
            "d": st.fmean(d), "se": st.stdev(d) / len(d) ** 0.5, "hon": sum(x > 0 for x in d), "ma": len(d),
            "bo": bo, "tung_ma": tb}


def main() -> None:
    thu_muc = Path(sys.argv[1])
    kq = doc(thu_muc)
    hong = [k for k, r in kq.items() if r["loi"]]
    print(f"{len(kq)} lượt, {len(hong)} lượt không hợp lệ hoặc không xếp vừa: {hong[:6]}\n")
    phep = [(f"{TEN[c]}: {b} so với wave6", c, "wave6", c, b) for b in ("nfp", "song_song") for c in NFP]
    phep += [(f"{TEN[c]}: dùng sơ đồ 2 chiều của nfp thay wave6", c, "wave6", "hai_chieu", "nfp")
             for c in ("nghieng_1", "nghieng_2", "nghieng_3", "bon_chieu", "tu_do")]
    print("| Phép so | Giây | Lõi cũ | Phương án | Chênh ± sai số chuẩn | Mã hơn | Vượt 2 sai số |\n|---|---:|---:|---:|---:|---:|---|")
    luu = {}
    for giay in sorted({k[2] for k in kq}):
        for ten, *p in phep:
            r = so(kq, *p, giay)
            if r:
                luu[ten, giay] = r
                bo = f" (bỏ {r['bo']} cặp)" if r["bo"] else ""
                print(f"| {ten} | {giay:g} | {r['a']:.2f} | {r['b']:.2f} | {r['d']:+.2f} ± {r['se']:.2f}{bo} | "
                      f"{r['hon']}/{r['ma']} | {'có' if abs(r['d']) > 2 * r['se'] else 'không'} |")
    giay_that = {(g, loi): st.fmean(r["giay_that"] for k, r in kq.items() if k[2] == g and k[4] == loi)
                 for g, loi in {(k[2], k[4]) for k in kq}}
    print("\nGiây thật trung bình:", {f"{g:g}s {loi}": round(v, 2) for (g, loi), v in sorted(giay_that.items())})
    ve(luu, thu_muc / "hai_loi.png")


def ve(luu: dict, dich: Path) -> None:
    """Chấm từng mã và trung bình ± 2 sai số chuẩn, mỗi mức giây một ô."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    muc = sorted({g for _, g in luu})
    fig, truc = plt.subplots(1, len(muc), figsize=(5.4 * len(muc), 4.4), sharex=True, sharey=True, squeeze=False)
    for ax, g in zip(truc[0], muc):
        ds = [(t.split(":")[0] if "thay" not in t else t.split(":")[0] + " ← 2 chiều", r) for (t, gg), r in luu.items()
              if gg == g and "song_song" not in t]
        for i, (ten, r) in enumerate(ds):
            y = len(ds) - 1 - i
            ax.scatter(list(r["tung_ma"].values()), [y] * r["ma"], s=26, color="#9ec5f4", edgecolors="#fcfcfb", linewidths=.8, zorder=2)
            ax.errorbar(r["d"], y, xerr=2 * r["se"], fmt="o", ms=8, color="#1c5cab", capsize=3, lw=2, zorder=3)
            ax.annotate(f"{r['d']:+.2f}", (r["d"], y), xytext=(0, 9), textcoords="offset points", ha="center", fontsize=9, color="#0b0b0b")
        ax.axvline(0, color="#898781", lw=1)
        ax.set_yticks(range(len(ds)), [t for t, _ in ds][::-1])
        ax.set_title(f"{g:g} giây mỗi sơ đồ", fontsize=11, loc="left", color="#0b0b0b")
        ax.set_xlabel("Lõi mới trừ lõi cũ (điểm % hiệu suất vải)", color="#52514e")
        ax.grid(axis="x", color="#e1e0d9", lw=.7)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.tick_params(length=0, colors="#52514e")
    fig.text(.01, .005, "Chấm nhạt: từng mã hàng (trung bình 3 seed). Chấm đậm: trung bình 12 mã, thanh ngang ±2 sai số chuẩn.",
             fontsize=8.5, color="#52514e")
    fig.tight_layout(rect=(0, .03, 1, 1))
    fig.savefig(dich, dpi=150, facecolor="#fcfcfb")
    print(f"\nHình: {dich}")


if __name__ == "__main__":
    main()
