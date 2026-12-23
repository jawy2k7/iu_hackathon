"""So bước dựng khối: trung bình độ phủ của 8 luồng và luồng tốt nhất, từng đơn. python khoi.py "ten=cờ" ..."""
import math, re, statistics as st, subprocess, sys
from pathlib import Path
S = "C:/tmp/nest"
cfg = [c.split("=", 1) for c in sys.argv[1:]]
don = sorted(Path(f"{S}/f1").glob("don_*.json"))
kq = {t: [] for t, _ in cfg}
for i, d in enumerate(don):
    for j in range(len(cfg)):
        t, co = cfg[(i + j) % len(cfg)]
        p = subprocess.run([f"{S}/nest_x3.exe", "so-do", str(d), f"{S}/mk/ra.json", "--time", "36", "--threads", "8", "--seed", str(31 + i), "--build", "0.95", "--win", "0", *co.split()],
                           capture_output=True, text=True, encoding="utf-8")
        v = [float(x) for x in re.findall(r"khối.*độ phủ ([\d.]+)%", p.stderr)]
        kq[t].append((st.mean(v), max(v)))
g = kq[cfg[0][0]]
for t, v in kq.items():
    s = f"{t:14s} tb luồng {st.mean(a for a, _ in v):.3f}  tốt nhất {st.mean(b for _, b in v):.3f}"
    for k in (0, 1):
        d = [x[k] - y[k] for x, y in zip(v, g)]
        s += f"   {st.mean(d):+.3f} ± {st.stdev(d) / math.sqrt(len(d)):.3f}"
    print(s, flush=True)
