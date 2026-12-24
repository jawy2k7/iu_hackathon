"""Độ phủ đổi bao nhiêu theo cách ghép cỡ, bao nhiêu là nhiễu của bộ xếp, mô hình đường thẳng đang dùng còn sót bao nhiêu."""
import csv, sys, json, math, collections, statistics as S
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ke_hoach.tron_co import MoHinhDai
from ke_hoach.don import dien_tich_bo
O = Path(sys.argv[2] if len(sys.argv) > 2 else '/tmp/co_cau') / 'orders'
D = collections.defaultdict(lambda: collections.defaultdict(list))
for r in csv.DictReader(open(sys.argv[1])):
    D[r['id']][tuple(map(int, r['vec'].split('-')))].append((float(r['dai']), float(r['dt'])))
print('don          nhom          huong      n   phu   sd(ghep)  nhieu(1 luot)  sd that | duong thang: sai so bo-1  | doan phu khong doi')
T = []
for i, x in sorted(D.items()):
    d = json.load(open(O / f'{i}.json')); W = d['cai_dat']['kho_mm']; A = [dien_tich_bo(s['pieces']) for s in d['rap']['sizes']]
    m = {v: S.mean(l for l, _ in ls) for v, ls in x.items()}; dt = {v: ls[0][1] for v, ls in x.items()}
    phu = {v: 100 * dt[v] / W / m[v] for v in m}
    ne = [100 * dt[v] / W * (1 / ls[0][0] - 1 / ls[1][0]) for v, ls in x.items() if len(ls) > 1]
    nh = math.sqrt(sum(z * z for z in ne) / 2 / len(ne)) if ne else float('nan')
    sd = S.stdev(phu.values()); that = math.sqrt(max(0, sd * sd - nh * nh / 2)) if ne else float('nan')
    # sai số bỏ một của mô hình đường thẳng, tính theo % chiều dài
    e = []
    for v in m:
        mh = MoHinhDai({u: l for u, l in m.items() if u != v}, A, W); e.append(100 * (mh(v) / m[v] - 1))
    kd = S.mean(phu.values()); e0 = [100 * (phu[v] / kd - 1) for v in m]
    q = lambda z: math.sqrt(sum(a * a for a in z) / len(z))
    T.append((sd, nh, that, q(e), q(e0)))
    print('%-12s %-13s %-9s %3d  %5.1f   %5.2f     %5.2f         %5.2f  |   %5.2f%%                 |  %5.2f%%' % (i, d['meta']['nhom'], d['cai_dat']['huong'], len(m), kd, sd, nh, that, q(e), q(e0)))
print('TB', ' '.join('%.2f' % S.mean(t[k] for t in T) for k in range(5)))
