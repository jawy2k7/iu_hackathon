"""Thử nhanh vài cách học trên đơn dev (1/6 đơn train, không dùng để học)."""
import sys, csv, json, math, collections, numpy as np, lightgbm as lgb, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from ke_hoach import doan_dai as M
ids = sorted(r['id'] for r in csv.DictReader(open(R / 'benchmarks/don_xuong/splits_co_cau.csv')) if r['split'] == 'train'); dev = set(ids[::6])
kho = json.load(open('/tmp/ml_dt2.json')); assert kho['ten'] == M.TEN
O = {}
def don(i):
    if i not in O:
        d = json.load(open(f"/tmp/{'co_cau' if i[:2] == 'cc' else 'xuong'}/orders/{i}.json")); O[i] = (d['cai_dat']['kho_mm'], d['cai_dat']['dai_ban_mm'] - d['cai_dat']['dau_ban_mm'], d['meta']['nhom'])
    return O[i]
X, y, G, L = [], [], [], []
for f in ('train_cc', 'train_xg'):
    for r in csv.DictReader(open(f'/home/claude/gh/ml1/{f}.csv')):
        W, D, _ = don(r['id']); X.append(kho['x'][r['id'] + ' ' + r['vec']]); y.append(100 * float(r['dt']) / W / float(r['dai'])); G.append(r['id']); L.append(float(r['dai']) / D)
X, y, G, L = np.array(X), np.array(y), np.array(G), np.array(L); D = np.array([g in dev for g in G]); u, inv = np.unique(G, return_inverse=True)
tb = np.bincount(inv, y) / np.bincount(inv); dai = L >= .75; tbd = np.bincount(inv, y * dai) / np.maximum(1, np.bincount(inv, dai))
def cham(p):
    C, g, s0, s1 = [], [], 0, 0
    for k in np.unique(inv[D]):
        q = np.where((inv == k) & dai)[0]
        if len(q) < 5: continue
        a, b = y[q], p[q]; C.append(np.corrcoef(np.argsort(np.argsort(a)), np.argsort(np.argsort(b)))[0, 1]); g.append(a[b.argmax()] - a.mean()); s0 += ((a - a.mean()) ** 2).sum(); s1 += ((a - a.mean() - b + b.mean()) ** 2).sum()
    return 'hang %.3f  R2 trong don %.3f  chon tot nhat +%.2f  (%d don)' % (np.mean(C), 1 - s1 / s0, np.mean(g), len(C))
def hoc(tr, yy, w, cay=250, bo=None, **k):
    P = dict(objective='l2', learning_rate=.05, num_leaves=15, min_data_in_leaf=60, feature_fraction=.6, bagging_fraction=.8, bagging_freq=1, lambda_l2=5, verbose=-1, seed=1, num_threads=1); P.update(k)
    c = [i for i in range(X.shape[1]) if not bo or M.TEN[i] not in bo]
    return lgb.train(P, lgb.Dataset(X[tr][:, c], yy[tr], weight=w[tr]), cay).predict(X[:, c])
T = ~D; W1 = np.where(dai, 1., .5); W2 = np.where(dai, 1., .15); yc = y - tb[inv]; yd = np.where(dai, y - tbd[inv], y - tb[inv])
rd = np.random.RandomState(0); nua = np.isin(inv, rd.permutation(len(u))[:len(u) // 2]); tu = np.isin(inv, rd.permutation(len(u))[:len(u) // 4])
xg = np.array([g[:2] == 'xg' for g in G])
for ten, f in (('goc', lambda: hoc(T, y, W1)), ('nua so don', lambda: hoc(T & nua, y, W1)), ('1/4 so don', lambda: hoc(T & tu, y, W1)), ('chi co_cau', lambda: hoc(T & ~xg, y, W1)),
    ('dich = lech trong don', lambda: hoc(T, yc, W1)), ('lech trong don, dai', lambda: hoc(T, yd, W2)), ('lech, chi so do dai', lambda: hoc(T & dai, yd, W2)),
    ('lech, 31 la', lambda: hoc(T, yd, W2, num_leaves=31, min_data_in_leaf=80)), ('lech, 600 cay lr .03', lambda: hoc(T, yd, W2, 600, learning_rate=.03)), ('lech, 63 la 400 cay', lambda: hoc(T, yd, W2, 400, num_leaves=63, learning_rate=.03, min_data_in_leaf=100))):
    t = time.time(); print('%-24s' % ten, cham(f()), '%.0fs' % (time.time() - t), flush=True)
