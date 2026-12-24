"""Học mô hình nhẹ đoán độ phủ của một cách ghép cỡ; so với mô hình đường thẳng của ke_hoach trên các đơn chưa thấy.

    python thu_ml/hoc.py --train a.csv b.csv --val c.csv [--luu ke_hoach/doan_dai.json]
"""
import argparse, csv, json, math, sys, collections, random, time
from pathlib import Path
import numpy as np, lightgbm as lgb
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ke_hoach.tron_co import MoHinhDai
from ke_hoach import doan_dai as M
ap = argparse.ArgumentParser(); ap.add_argument('--train', nargs='+'); ap.add_argument('--val', nargs='+'); ap.add_argument('--luu'); ap.add_argument('--cay', type=int, default=400); ap.add_argument('--la', type=int, default=63); ap.add_argument('--kho', default='/tmp/ml_dt2.json'); ap.add_argument('--nap'); ap.add_argument('--ghi'); ap.add_argument('--luong', type=int, default=1); ap.add_argument('--giua', action='store_true', help='học độ lệch so với trung bình đơn')
ap.add_argument('--bo-dev', action='store_true', help='chừa 1/6 đơn train theo cơ cấu sản phẩm để chỉnh vòng chọn')
ap.add_argument('--tam', type=float, default=0.3, help='trọng số của sơ đồ ngắn hơn 0,75 bàn')
a = ap.parse_args()
DON = {}
def don(i):
    if i not in DON:
        d = json.load(open(Path('/tmp/co_cau' if i.startswith('cc') else '/tmp/xuong') / 'orders' / f'{i}.json')); cd = d['cai_dat']
        DON[i] = (M.Don(d['rap']['sizes'], cd['kho_mm'], cd['huong']), cd['dai_ban_mm'] - cd['dau_ban_mm'], d['meta']['nhom'])
    return DON[i]
KHO = Path(a.kho); kho = json.load(open(KHO)) if KHO.exists() else {}
if kho.get('ten') != M.TEN: kho = {'ten': M.TEN, 'x': {}}
def doc(fs):
    g = collections.defaultdict(list)
    for f in fs:
        if f == 'dev': continue
        for r in csv.DictReader(open(f)): g[r['id'], r['vec']].append((float(r['dai']), float(r['dt'])))
    ra = []
    for (i, s), ls in g.items():
        D, ban, _ = don(i); v = tuple(map(int, s.split('-'))); k = i + ' ' + s
        if k not in kho['x']: kho['x'][k] = [round(z, 6) for z in D._x(v)]
        l = float(np.mean([x[0] for x in ls])); ra.append((i, v, l, ls[0][1], 100 * ls[0][1] / D.W / l, kho['x'][k], l / ban))
    return ra
tr, va = doc(a.train), doc(a.val); json.dump(kho, open(KHO, 'w'))
if a.bo_dev:
    dev, n0 = set(), len(tr)
    for f in ('splits_co_cau.csv', 'splits.csv'):
        dev |= set(sorted(r['id'] for r in csv.DictReader(open(Path(__file__).resolve().parents[1] / 'benchmarks/don_xuong' / f)) if r['split'] == 'train')[::6])
    va = [r for r in tr if r[0] in dev] if a.val == ['dev'] else va; tr = [r for r in tr if r[0] not in dev]; print('chua', len(dev), 'don dev; train', n0, '->', len(tr))
X, y, G = np.array([r[5] for r in tr]), np.array([r[4] for r in tr]), np.array([r[0] for r in tr])
Xv, yv, Gv, tl = np.array([r[5] for r in va]), np.array([r[4] for r in va]), np.array([r[0] for r in va]), np.array([r[6] for r in va])
print('train', len(tr), 'mau', len(set(G)), 'don; val', len(va), 'mau', len(set(Gv)), 'don; do phu val %.2f sd %.2f; so do dai >= 0,75 ban: %d' % (yv.mean(), yv.std(), (tl >= .75).sum()))
def hoc(X, y, G, cay=a.cay, la=a.la, **k):
    # trọng số: mỗi đơn như nhau, và trừ bớt phần lệch chung giữa các đơn bằng cách học trên độ lệch trong đơn cộng trung bình đơn
    P = dict(objective='l2', learning_rate=0.03, num_leaves=la, min_data_in_leaf=100, feature_fraction=0.6, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5, verbose=-1, seed=1, num_threads=a.luong); P.update(k)
    return lgb.train(P, lgb.Dataset(X, y, feature_name=M.TEN, weight=np.where(Lt >= .75, 1.0, a.tam)), cay)
Lt = np.array([r[6] for r in tr])
def trong(y, p, g):
    s0 = s1 = n = 0; R = []
    for i in set(g):
        k = g == i
        if k.sum() < 5: continue
        u, w = y[k] - y[k].mean(), p[k] - p[k].mean(); s0 += (u ** 2).sum(); s1 += ((u - w) ** 2).sum(); n += k.sum() - 1
        if w.std() > 1e-9: R.append(np.corrcoef(u, w)[0, 1])
    return 1 - s1 / s0, math.sqrt(s0 / n), math.sqrt(s1 / n), float(np.mean(R))
t0 = time.time(); m = lgb.Booster(model_file=a.nap) if a.nap else hoc(X, y, G); p = m.predict(Xv)
if a.ghi: m.save_model(a.ghi)
print('hoc %.0f giay; val: sai so tuyet doi %.2f, R2 chung %.3f' % (time.time() - t0, np.abs(yv - p).mean(), 1 - ((yv - p) ** 2).mean() / yv.var()))
for ten, k in (('moi so do', tl > 0), ('dai >= 0,75 ban', tl >= .75)):
    print('  trong tung don, %-16s R2 %.3f, sd that %.2f -> con %.2f diem, tuong quan tb %.2f' % (ten, *trong(yv[k], p[k], Gv[k])))
im = sorted(zip(m.feature_importance('gain'), M.TEN), reverse=True); print('quan trong:', ', '.join(f'{t} {100 * g / sum(x for x, _ in im):.0f}%' for g, t in im[:16]))

BV = collections.defaultdict(list)
for r, q in zip(va, p): BV[r[0]].append((r[1], r[2], r[6], q))
hang = lambda e: math.sqrt(np.mean(np.square(e)))
print('\nsai so chieu dai (%) khi doan cac so do dai >= 0,75 ban CHUA do cua don, sau khi da do m so do bat ky cua don; trong ngoac: bo lech chung cua don (thu dung de chon cach ghep); tuong quan xep hang trong don')
def tq(x, y):
    r = lambda z: np.argsort(np.argsort(z)); return np.corrcoef(r(x), r(y))[0, 1]
for mm in (0, 3, 6, 10, 15, 20):
    K, T, C = (collections.defaultdict(list) for _ in range(3))
    for i, ds in BV.items():
        if len(ds) < 30: continue
        D = don(i)[0]; rd = random.Random(i); gv = {v: g for v, _, _, g in ds}
        for lap in range(3):
            q = ds[:]; rd.shuffle(q); biet, con = {v: l for v, l, _, _ in q[:mm]}, [z for z in q[mm:] if z[2] >= .75][:12]
            if len(con) < 4: continue
            c = {'thang': MoHinhDai(biet, D.A, D.W), 'ML+chinh': M.HieuChinh(D, None, biet, dict(gv)), 'phang+chinh': M.HieuChinh(D, None, biet, dict.fromkeys(gv, float(y.mean())))}
            for t, h in c.items():
                e = [100 * math.log(h(v) / l) for v, l, _, _ in con]; K[t] += e; T[t] += [x - np.mean(e) for x in e]
                x1, x2 = [100 * D.dt(v) / D.W / h(v) for v, *_ in con], [100 * D.dt(v) / D.W / l for v, l, *_ in con]
                C[t].append(tq(x1, x2) if np.std(x1) > 1e-9 else 0.0)
    print('  m=%2d ' % mm, '  '.join('%s %.2f (%.2f) %.2f' % (t, hang(K[t]), hang(T[t]), np.mean(C[t])) for t in K))
if a.luu:
    def cay(t):
        nut, la = {}, {}
        def di(n):
            if 'split_index' not in n: la[n.get('leaf_index', 0)] = n['leaf_value']; return ~n.get('leaf_index', 0)
            nut[n['split_index']] = [n['split_feature'], n['threshold'], di(n['left_child']), di(n['right_child'])]; return n['split_index']
        di(t)
        if not nut: nut[0] = [0, 1e30, -1, -1]
        N = [nut[k] for k in range(len(nut))]; return [[n[0] for n in N], [float('%.8g' % n[1]) for n in N], [n[2] for n in N], [n[3] for n in N], [float('%.6g' % la[k]) for k in range(len(la))]]
    k = tl >= .75
    json.dump({'ten': M.TEN, 'sai': round(trong(yv[k], p[k], Gv[k])[2], 3), 'cay': [cay(t['tree_structure']) for t in m.dump_model()['tree_info']]}, open(a.luu, 'w'), separators=(',', ':'))
    C = M.doc_mo_hinh(Path(a.luu)); z = [C(x) for x in Xv[:200]]; t0 = time.time(); [C(x) for x in Xv[:200]]
    print('luu', a.luu, Path(a.luu).stat().st_size // 1000, 'KB; lech lon nhat so voi LightGBM %.1e; %.2f ms moi lan' % (max(abs(u - w) for u, w in zip(z, p[:200])), (time.time() - t0) * 5))
