"""Đo tốc độ rút của bước ép từng đoạn: từ các bản vẽ lưu sẵn, chạy T giây không ghi kết quả, đếm mm/giây.
python toc.py <T> "ten=exe=PATH cờ" ...   (cấu hình đầu là mốc)"""
import math, subprocess, sys
S = "C:/tmp/nest"
from pathlib import Path
T = float(sys.argv[1]); cfg = [c.split("=", 1) for c in sys.argv[2:]]
mk = sorted(Path(f"{S}/mk").glob("m_*.txt"))
kq = {t: [0, 0, 0.0, []] for t, _ in cfg}
for i, m in enumerate(mk):
    f = m.stem.split("_")[1]
    for j in range(len(cfg)):
        t, co = cfg[(i + j) % len(cfg)]
        exe, fl = f"{S}/nest_x.exe", []
        for w in co.split():
            if w.startswith("exe="): exe = w[4:]
            else: fl.append(w)
        p = subprocess.run([exe, "so-do", f"{S}/f1/don_{f}.json", f"{S}/mk/ra.json", "--time", "40", "--threads", "8", "--seed", str(11 + i),
                            "--load-start", str(m), "--thu-doan", str(T), *fl], capture_output=True, text=True, encoding="utf-8")
        if p.returncode: sys.exit(f"{t} {m}: {p.stderr[-300:]}")
        a, b, g = p.stdout.split(); k = kq[t]
        k[0] += int(a); k[1] += int(b); k[2] += float(g); k[3].append(float(g) / T)
g0 = kq[cfg[0][0]]
for t, k in kq.items():
    r = [x - y for x, y in zip(k[3], g0[3])]
    n = len(mk)
    # tỉ số theo số lần thành công, sai số Poisson
    print(f"{t:16s} thử {k[0]:6d} được {k[1]:5d}  {k[2] / T / n:7.3f} mm/s  mm/s x{k[2] / max(g0[2], 1e-9):.3f}  số lần x{k[1] / max(g0[1], 1):.3f} ± {math.sqrt(1 / max(k[1], 1) + 1 / max(g0[1], 1)):.3f}", flush=True)
