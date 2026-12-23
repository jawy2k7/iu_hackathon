"""L cố định thì phủ được bao nhiêu? Với mỗi rập và mỗi L: (a) chỉ cỡ M, nhiều bộ nhất lọt L; (b) trộn S/M/L sao cho
tổng diện tích lớn nhất mà vẫn lọt L. Mốc (c) là độ phủ khi chiều dài tự do. Mỗi lần xếp 8 luồng, 0 lỗi mới tính.

python results/dem_2312/thu_l_co_dinh.py <ra.csv> <nest> --de 17 124 ... --L 5000 6000 --time 8
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from scripts.tao_don import tao_don  # noqa: E402
from src.so_do import giai, kiem_tra  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("ra")
ap.add_argument("nest")
ap.add_argument("--data", default="F:/CODING/first hackathon/ITHackathon/train")
ap.add_argument("--de", type=int, nargs="+", required=True)
ap.add_argument("--L", type=float, nargs="+", default=[5000, 6000])
ap.add_argument("--time", type=float, default=8)
ap.add_argument("--thu", type=int, default=6, help="số cách trộn thử nhiều nhất")
a = ap.parse_args()
CO = ("S", "M", "L")
W = 1500.0


def xep(de, bo):
    """Xếp thật bo = (S, M, L); trả (chiều dài, độ phủ), chiều dài vô hạn nếu có lỗi."""
    d = tao_don(de, {c: n for c, n in zip(CO, bo) if n}, "moi_bo")
    k = kiem_tra(d, giai(d, a.time, 8, 1, nest=a.nest))
    return (float("inf") if k["errors"] else k["length"]), k["density"]


with open(a.ra, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["de", "L", "cach", "bo", "dai", "phu_theo_L", "phu_tu_do", "lan_xep"])
    for so in a.de:
        de = json.loads((Path(a.data) / f"set_{so:06d}.json").read_text(encoding="utf-8-sig"))
        dt = []  # diện tích một bộ từng cỡ, lấy từ một lần xếp rất ngắn của đúng cỡ đó
        for i in range(3):
            v = tuple(int(i == j) for j in range(3))
            dai, phu = xep(de, v)
            dt.append(dai * phu * W)
        for L in a.L:
            n, tot, lan = max(1, round(0.83 * L * W / dt[1])), None, 0
            while n > 0:  # (a) bắt đầu ở mức ước lượng, thừa thì bớt, còn lọt thì thêm
                dai, phu = xep(de, (0, n, 0))
                lan += 1
                if dai <= L:
                    tot = (n, dai, phu)
                    n += 1
                elif tot:
                    break
                else:
                    n -= 1
                if tot and n * dt[1] > 0.93 * L * W:
                    break
            if not tot:
                continue
            nen, tu_do = tot[0] * dt[1], tot[2]
            w.writerow([so, L, "mot_co", f"0-{tot[0]}-0", round(tot[1], 1), nen / (L * W), tu_do, lan])
            cac = sorted(((sum(x * y for x, y in zip(v, dt)), v) for v in ((s, m, l) for s in range(40) for m in range(40) for l in range(40)
                          if s + m + l) if nen < sum(x * y for x, y in zip(v, dt)) <= (tu_do + 0.012) * L * W), reverse=True)
            buoc = max(1, len(cac) // a.thu)  # rải đều từ đầy nhất xuống mức của (a)
            tot2, lan = None, 0
            for _, v in cac[::buoc][: a.thu]:
                dai, phu = xep(de, v)
                lan += 1
                if dai <= L:
                    tot2 = (v, dai, phu)
                    break
            v, dai, phu = tot2 or ((0, tot[0], 0), tot[1], tot[2])
            w.writerow([so, L, "tron_co", "-".join(map(str, v)), round(dai, 1), sum(x * y for x, y in zip(v, dt)) / (L * W), phu, lan])
            f.flush()
            print(so, L, "mot co", tot, "| tron", v, round(dai), "| phu", round(nen / (L * W), 4), "->",
                  round(sum(x * y for x, y in zip(v, dt)) / (L * W), 4), flush=True)
