"""So các cách chia giờ giữa hai lõi trên cùng sơ đồ: python tools/duel.py <giây> <số hạt giống> [cách ...]"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.model import parse
from app.nest import NestJob, Settings, SoDoJob

CASES = [("44720", {"S": 1, "M": 1}), ("228", {"S": 1, "M": 1, "L": 1}), ("V3207-BLUE", {"M": 1, "L": 1}), ("Z80252", {"L": 2, "XL": 1}),
         ("IN51", {"S": 1, "L": 1}), ("9968", {"M": 2, "XL": 1}), ("54304", {"S": 2, "XL": 1}), ("282626", {"M": 1, "L": 2})]
sec, seeds, ways = float(sys.argv[1]), int(sys.argv[2]), sys.argv[3:] or ["cu", "moi", "cu_moi"]
mode = "set_way"
P = {n: parse(json.loads((Path(__file__).resolve().parent.parent / "data" / f"{n}.json").read_text())) for n, _ in CASES}


def run(job):
    way, (name, ratio), seed = job
    p, st = P[name], Settings(mode)
    if way.startswith("cu") and not way.startswith("cu_moi"):  # "cu --hang 0": lõi cũ kèm tham số
        m = SoDoJob(p, ratio, st, sec, seed, tuple(way.split()[1:])).result()
    elif way == "moi":
        m = NestJob(p, ratio, st, sec, seed).result()
    else:  # lõi cũ dựng, lõi mới ép tiếp
        share = float(way.split(":")[1]) if ":" in way else 0.5
        a = SoDoJob(p, ratio, st, sec * share, seed).result()
        b = NestJob(p, ratio, st, sec * (1 - share), seed, a.items, a.length)
        b.thread.join()
        m = min([a] + ([b.marker] if b.marker else []), key=lambda m: m.length)
    return 100 * sum(p.set_area[s] * n for s, n in ratio.items()) / p.W / m.length


with ThreadPoolExecutor(4) as ex:
    for way in ways:
        r = list(ex.map(run, [(way, c, s) for s in range(1, seeds + 1) for c in CASES]))
        by = [sum(r[i::len(CASES)]) / seeds for i in range(len(CASES))]
        print(f"{way:26s}", " ".join(f"{x:.2f}" for x in by), f"| trung bình {sum(by) / len(by):.3f}", flush=True)
