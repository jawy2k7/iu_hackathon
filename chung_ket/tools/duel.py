"""So hai lõi giác trên cùng 8 sơ đồ ngắn: python tools/duel.py <giây> <số seed> [cách ...]

Cách là một trong: "cu" (lõi so-do, viết thêm cờ được, ví dụ "cu --hang 1"), "moi" (lõi nester),
"cu_moi:0.5" (lõi so-do dựng trong nửa thời gian đầu, lõi nester ép tiếp).
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.model import parse
from app.nest import NestJob, Settings, SoDoJob

CASES = [("44720", {"S": 1, "M": 1}), ("228", {"S": 1, "M": 1, "L": 1}), ("V3207-BLUE", {"M": 1, "L": 1}), ("Z80252", {"L": 2, "XL": 1}),
         ("IN51", {"S": 1, "L": 1}), ("9968", {"M": 2, "XL": 1}), ("54304", {"S": 2, "XL": 1}), ("282626", {"M": 1, "L": 2})]
SETTINGS = Settings("set_way")


def efficiency(way: str, name: str, ratio: dict[str, int], seconds: float, seed: int) -> float:
    problem = parse(json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8")))
    if way == "moi":
        length = NestJob(problem, ratio, SETTINGS, seconds, seed).result().length
    elif way.startswith("cu_moi"):
        share = float(way.partition(":")[2] or 0.5)
        first = SoDoJob(problem, ratio, SETTINGS, seconds * share, seed).result()
        second = NestJob(problem, ratio, SETTINGS, seconds * (1 - share), seed, first.items, first.length)
        second.thread.join()
        length = min(first.length, second.marker.length if second.marker else first.length)
    else:
        length = SoDoJob(problem, ratio, SETTINGS, seconds, seed, tuple(way.split()[1:])).result().length
    return 100 * sum(problem.set_area[s] * n for s, n in ratio.items()) / (problem.W * length)


def main():
    seconds, seeds, ways = float(sys.argv[1]), int(sys.argv[2]), sys.argv[3:] or ["cu", "moi", "cu_moi"]
    with ThreadPoolExecutor(4) as pool:
        for way in ways:
            runs = [pool.submit(efficiency, way, *case, seconds, seed) for case in CASES for seed in range(1, seeds + 1)]
            values = [r.result() for r in runs]
            by_case = [sum(values[i:i + seeds]) / seeds for i in range(0, len(values), seeds)]
            print(f"{way:26s}", " ".join(f"{x:.2f}" for x in by_case), f"| trung bình {sum(by_case) / len(by_case):.3f}", flush=True)


if __name__ == "__main__":
    main()
