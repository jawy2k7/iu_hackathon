"""In bảng so sánh theo cặp từ các CSV của `so_hai_nhanh.py` và `so_loi.py`.

Luật chốt trước khi xem số: chỉ gọi là hơn khi |chênh lệch trung bình| > 2 lần sai số chuẩn, tính trên các đơn cả hai cùng giải được.
    python -m benchmarks.train_v1.phan_tich benchmarks/train_v1/so_lieu/1027don
"""
from __future__ import annotations

import csv
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable

Dong = dict[str, str]


def doc(f: Path, khoa: str) -> dict[str, dict[str, Dong]]:
    """{công cụ: {mã đơn: dòng}}."""
    ra: dict[str, dict[str, Dong]] = defaultdict(dict)
    for r in csv.DictReader(f.open(encoding="utf-8")):
        ra[r[khoa]][r["id"]] = r
    return ra


def chenh(a: dict[str, Dong], b: dict[str, Dong], cot: str, loc: Callable[[Dong], bool] = lambda r: True) -> list[float]:
    """% chênh của a so với b trên các đơn cả hai cùng giải được; âm là a tốt hơn (tốn ít hơn)."""
    return [100 * (float(a[i][cot]) / float(b[i][cot]) - 1) for i in sorted(a.keys() & b.keys())
            if a[i]["trang_thai"] == b[i]["trang_thai"] == "ok" and loc(a[i])]


def dong(ten: str, x: list[float]) -> str:
    """Một dòng bảng: số đơn, trung bình ± sai số chuẩn, trung vị, số đơn a/b hơn, kết luận."""
    if len(x) < 2:
        return f"| {ten} | {len(x)} | | | | |"
    tb, se = st.mean(x), st.stdev(x) / len(x) ** 0.5
    kl = "hòa" if abs(tb) <= 2 * se else ("A hơn" if tb < 0 else "B hơn")
    return f"| {ten} | {len(x)} | {tb:+.2f}% ± {se:.2f} | {st.median(x):+.2f}% | {sum(v < -0.05 for v in x)} / {sum(v > 0.05 for v in x)} | {kl} |"


def bang(tieu_de: str, a: dict[str, Dong], b: dict[str, Dong], cot: str, chi_tiet: bool = False) -> None:
    """In bảng chênh lệch, có thể tách theo tập, chế độ, nhóm."""
    print(f"\n### {tieu_de} ({cot})\n| Nhóm | Số đơn | Trung bình | Trung vị | A hơn / B hơn | Kết luận |\n|---|---:|---:|---:|---:|---|")
    print(dong("**tất cả**", chenh(a, b, cot)))
    print(dong("rập đề thi", chenh(a, b, cot, lambda r: r["nhom"] == "jeans_that")))
    print(dong("rập tự sinh", chenh(a, b, cot, lambda r: r["nhom"] != "jeans_that")))
    if chi_tiet:
        for k in ("split", "che_do", "nhom"):
            for v in sorted({r[k] for r in a.values()}):
                print(dong(f"{k}: {v}", chenh(a, b, cot, lambda r: r[k] == v)))


def on_dinh(ten: str, a: dict[str, Dong]) -> None:
    """Số đơn hợp lệ, thời gian, lý do hỏng."""
    g = sorted(float(r["giay_that"]) for r in a.values())
    ok = [r for r in a.values() if r["trang_thai"] == "ok"]
    print(f"- {ten}: hợp lệ {len(ok)}/{len(a)}; giây TB {st.mean(g):.0f}, p95 {g[int(.95 * len(g))]:.0f}, max {g[-1]:.0f}, quá 300 s: {sum(x > 300 for x in g)}; "
          f"tự giảm ao_toi_da: {sum(bool(r.get('ghi_chu')) for r in ok)}"
          + (f"; lần cắt TB {st.mean(int(r['so_lan_cat']) for r in ok):.2f}" if "so_lan_cat" in ok[0] else ""))
    for l, n in Counter(r["trang_thai"][:150] for r in a.values() if r["trang_thai"] != "ok").most_common(6):
        print(f"    - {n}x {l}")


def main() -> None:
    d = Path(sys.argv[1])
    kh, g1, lau, loi = (doc(d / f, k) for f, k in (("ke_hoach.csv", "cong_cu"), ("gia_1m.csv", "cong_cu"), ("chay_lau.csv", "cong_cu"), ("so_loi.csv", "loi")))
    print("A = tên đứng trước, B = tên đứng sau; số âm nghĩa là A tốn ít hơn")
    for x in ("khc", "giac_ky", "ghep"):
        on_dinh(x, kh[x])
    hong = {x: {i for i, r in kh[x].items() if r["trang_thai"] != "ok"} for x in ("khc", "giac_ky", "ghep")}
    print(f"- chỉ khc hỏng {len(hong['khc'] - hong['giac_ky'])}, chỉ giac hỏng {len(hong['giac_ky'] - hong['khc'])}, cả hai {len(hong['khc'] & hong['giac_ky'])}")
    for cot in ("chi_phi_m", "tong_vai_m"):
        bang("giac_ky so với khc", kh["giac_ky"], kh["khc"], cot, True)
        bang("ghep so với khc", kh["ghep"], kh["khc"], cot)
        bang("ghep so với giac_ky", kh["ghep"], kh["giac_ky"], cot)
    bang("1 m mỗi lần cắt: giac_ky@1m so với khc@1m", g1["giac_ky@1m"], kh["khc@1m"], "chi_phi_m")
    for x in ("khc_dai", "giac_dai"):
        on_dinh(x, lau[x])
    bang("chạy lâu: giac_dai so với khc_dai", lau["giac_dai"], lau["khc_dai"], "chi_phi_m")
    bang("khc_dai so với khc", lau["khc_dai"], kh["khc"], "chi_phi_m")
    bang("giac_dai so với giac_ky", lau["giac_dai"], kh["giac_ky"], "chi_phi_m")
    for x in ("giac", "khc"):
        on_dinh("lõi " + x, loi[x])
    bang("lõi giac so với lõi khc, cùng sơ đồ", loi["giac"], loi["khc"], "dai_mm", True)


if __name__ == "__main__":
    main()
