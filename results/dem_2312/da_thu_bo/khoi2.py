"""So bước dựng khối trên 8 đơn "do", 8 luồng: python khoi2.py <giây> <seed> "ten=BIEN=1 BIEN2=3 @exe cờ" ..."""
import math, os, re, statistics as st, subprocess, sys
from pathlib import Path
S = Path(__file__).parent
giay, sd = sys.argv[1], int(sys.argv[2])
cfg = [c.split("=", 1) for c in sys.argv[3:]]
don = sorted((S / "f1").glob("don_*.json"))
kq = {t: [] for t, _ in cfg}
for i, d in enumerate(don):
    for j in range(len(cfg)):
        t, co = cfg[(i + j) % len(cfg)]
        w = co.split()
        env = {**os.environ, **dict(x.split("=") for x in w if x.startswith("X_"))}
        exe = next((x[1:] for x in w if x[0] == "@"), "nest_ex.exe")
        p = subprocess.run([str(S / exe), "so-do", str(d), str(S / "mk/ra.json"), "--time", giay, "--threads", "8", "--seed", str(sd + i),
                            "--build", "0.95", "--win", "0", *[x for x in w if not x.startswith(("X_", "@"))]],
                           capture_output=True, text=True, encoding="utf-8", env=env)
        v = [float(x) for x in re.findall(r"khối.*độ phủ ([\d.]+)%", p.stderr)]
        kq[t].append((st.mean(v), max(v)))
g = kq[cfg[0][0]]
for t, v in kq.items():
    s = f"{t:14s} tb luồng {st.mean(a for a, _ in v):.3f}  tốt nhất {st.mean(b for _, b in v):.3f}"
    for k in (0, 1):
        d = [x[k] - y[k] for x, y in zip(v, g)]
        s += f"   {st.mean(d):+.3f} ± {st.stdev(d) / math.sqrt(len(d)):.3f} ({sum(z > 0 for z in d)}/{len(d)})"
    print(s, flush=True)
