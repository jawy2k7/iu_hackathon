"""Thí nghiệm 2 mức 7 nhân tố, 8 tổ hợp mỗi seed; seed 2 đảo dấu (foldover) để tách tác động chính khỏi tương tác đôi.

python giai_thua.py cau-hinh <exe> <seed>  -> in từng cấu hình trên một dòng
python giai_thua.py phan-tich <csv...>     -> tác động chính ± sai số chuẩn, đã trừ trung bình từng (đơn, seed)
"""
import csv
import itertools
import math
import statistics
import sys

_S = "C:/tmp/nest"
NT = [("win", "--win 0.95"), ("coop", "--coop 1 --vong 3 --nhom 4"), ("doico", "--doi-co 0.4"),
      ("ngang", "--buoc-ngang 0.5"), ("build", "--build 0.7"), ("plans1", "--plans 1"), ("pgo", f"exe={_S}/nest_pgo.exe")]


def to_hop(seed: int) -> list[list[int]]:
    r = []
    for a, b, c in itertools.product((-1, 1), repeat=3):
        v = [a, b, c, a * b, a * c, b * c, a * b * c]
        r.append([-x for x in v] if seed % 2 == 0 else v)
    return r


def ten(v: list[int]) -> str:
    return "t" + "".join("1" if x > 0 else "0" for x in v)


def phan_tich(files: list[str]) -> None:
    rows = [r for f in files for r in csv.DictReader(open(f, encoding="utf-8")) if not r["loi"] and r["cau_hinh"].startswith("t")]
    khoi: dict = {}
    for r in rows:
        khoi.setdefault((r["don"], r["seed"]), []).append(([1 if ch == "1" else -1 for ch in r["cau_hinh"][1:]], float(r["do_phu"])))
    khoi = {k: v for k, v in khoi.items() if len(v) == 8}
    X = [x for v in khoi.values() for x, _ in v]
    y = [d - statistics.mean(z for _, z in v) for v in khoi.values() for _, d in v]
    # mỗi khối đủ 8 tổ hợp nên các cột trực giao: hệ số = trung bình của dấu nhân y
    b = [statistics.mean(x[j] * z for x, z in zip(X, y)) for j in range(len(NT))]
    df = len(y) - len(khoi) - len(NT)
    if df <= 0:
        sys.exit("chưa đủ số liệu")
    s = math.sqrt(sum((z - sum(e * q for e, q in zip(b, x))) ** 2 for x, z in zip(X, y)) / df)
    print(f"{len(khoi)} khối, {len(y)} lượt, nhiễu một lượt {s:.2f}")
    for (n, co), e in zip(NT, b):
        print(f"{n:8s} {co:28s} {2 * e:+.3f} ± {2 * s / math.sqrt(len(y)):.3f}")


if __name__ == "__main__":
    if sys.argv[1] == "cau-hinh":
        for v in to_hop(int(sys.argv[3])):
            print(ten(v) + f"=exe={sys.argv[2]} " + " ".join(co for (_, co), x in zip(NT, v) if x > 0))
    else:
        phan_tich(sys.argv[2:])
