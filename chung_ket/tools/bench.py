"""Đo lõi giác: python tools/bench.py 60 4 set_way V3207-BLUE 228 ... (giây, số bộ, chế độ, mã)."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.model import parse
from app.nest import Settings, nest

sec, K, mode, names = float(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4:]
seeds = [1]


def one(job):
    name, seed = job
    p = parse(json.loads((Path("data") / f"{name}.json").read_text()))
    r = {s: K // len(p.sizes) for s in p.sizes}
    for s in p.sizes[1:1 + K % len(p.sizes)]:
        r[s] += 1
    r = {s: n for s, n in r.items() if n}
    m = nest(p, r, Settings(mode), sec, seed)
    return name, seed, r, m.length, 100 * sum(p.set_area[s] * n for s, n in r.items()) / p.W / m.length


with ThreadPoolExecutor(4) as ex:
    for name, seed, r, L, e in ex.map(one, [(n, s) for n in names for s in seeds]):
        print(f"{name:20s} {mode} {'-'.join(map(str, r.values()))} seed {seed}: {L:.1f} mm {e:.2f}%", flush=True)
