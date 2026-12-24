"""Học lại trên dữ liệu lõi mới (thời gian xếp thay đổi), so với mô hình cũ trên đơn dev. --luu: học trên TẤT CẢ train rồi xuất JSON."""
import sys, csv, json, math, collections, time, argparse, numpy as np, lightgbm as lgb
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from ke_hoach import doan_dai as M
ap = argparse.ArgumentParser(); ap.add_argument('--cu', default='/home/claude/gh/ml1'); ap.add_argument('--moi', default='/home/claude/gh/ml8'); ap.add_argument('--luu'); ap.add_argument('--cay', type=int, default=400); ap.add_argument('--la', type=int, default=63); a = ap.parse_args()
dev = set()
for f in ('splits_co_cau.csv', 'splits.csv'): dev |= set(sorted(r['id'] for r in csv.DictReader(open(R / 'benchmarks/don_xuong' / f)) if r['split'] == 'train')[::6])
O = {}
def don(i):
    if i not in O:
        d = json.load(open(f"/tmp/{'co_cau' if i[:2] == 'cc' else 'xuong'}/orders/{i}.json")); cd = d['cai_dat']; O[i] = (M.Don(d['rap']['sizes'], cd['kho_mm'], cd['huong']), cd['dai_ban_mm'] - cd['dau_ban_mm'])
    return O[i]
X, y, G, L, N, T = [], [], [], [], [], []
for f, moi in ((a.cu + '/train_cc.csv', 0), (a.cu + '/train_xg.csv', 0), (a.moi + '/moi_cc.csv', 1), (a.moi + '/moi_xg.csv', 1)):
    for r in csv.DictReader(open(f)):
        D, ban = don(r['id']); v = tuple(map(int, r['vec'].split('-'))); tg = math.log2(float(r['giay']) * float(r.get('luong') or 1))
        X.append(D.x(v)[:-2] + [moi, tg]); y.append(100 * float(r['dt']) / D.W / float(r['dai'])); G.append(r['id']); L.append(float(r['dai']) / ban); N.append(moi); T.append(tg)
X, y, G, L, N, T = map(np.array, (X, y, G, L, N, T)); dai = L >= .6; W = np.where(dai, 1., .3); D = np.array([g in dev for g in G]); print(len(y), 'mau; loi moi', N.sum(), '; dev', D.sum())
def hoc(k, cot, **q):
    P = dict(objective='l2', learning_rate=.03, num_leaves=a.la, min_data_in_leaf=60, feature_fraction=.6, bagging_fraction=.8, bagging_freq=1, lambda_l2=5, verbose=-1, seed=1, num_threads=2); P.update(q)
    return lgb.train(P, lgb.Dataset(X[k][:, cot], y[k], weight=W[k]), a.cay)
def cham(p, k):
    e = 100 * np.log(y[k] / p); g = G[k]; r = [e[g == i] - e[g == i].mean() for i in set(g) if (g == i).sum() >= 4]; n = sum(len(z) for z in r); return 'lech %+.2f%% rmse %.2f%% | bo lech chung cua don %.2f%%' % (e.mean(), math.sqrt((e ** 2).mean()), math.sqrt(sum((z ** 2).sum() for z in r) / (n - len(r))))
n = len(M.TEN) - 2; goc, du = list(range(n)), list(range(n + 2)); tm = goc + [n + 1]
if not a.luu:
    nh = D & (N == 1) & dai & (T <= 2.4); kỹ = D & (N == 1) & dai & (T > 3)
    for ten, m, c in (('cu (du lieu loi cu)', hoc(~D & (N == 0), goc), goc), ('moi, khong thoi gian', hoc(~D & (N == 1), goc), goc), ('moi + thoi gian', hoc(~D & (N == 1), tm), tm), ('ca hai + loi + thoi gian', hoc(~D, du), du)):
        print('%-26s' % ten, 'xep nhanh:', cham(m.predict(X[nh][:, c]), nh), '|| xep ky:', cham(m.predict(X[kỹ][:, c]), kỹ), flush=True)
else:
    def cay(t):
        nut, la = {}, {}
        def di(n):
            if 'split_index' not in n: la[n.get('leaf_index', 0)] = n['leaf_value']; return ~n.get('leaf_index', 0)
            nut[n['split_index']] = [n['split_feature'], n['threshold'], di(n['left_child']), di(n['right_child'])]; return n['split_index']
        di(t)
        if not nut: nut[0] = [0, 1e30, -1, -1]
        N = [nut[k] for k in range(len(nut))]; return [[n[0] for n in N], [float('%.8g' % n[1]) for n in N], [n[2] for n in N], [n[3] for n in N], [float('%.6g' % la[k]) for k in range(len(la))]]
    for ten, k in ((a.luu, np.ones(len(y), bool)), (a.luu.replace('.json', '_dev.json'), ~D)):
        m = hoc(k, du); json.dump({'ten': M.TEN, 'sai': 0.9, 'cay': [cay(t['tree_structure']) for t in m.dump_model()['tree_info']]}, open(ten, 'w'), separators=(',', ':'))
        C = M.doc_mo_hinh(Path(ten)); z = X[D][:150]; t0 = time.time(); p = [C(list(x)) for x in z]; print(ten, Path(ten).stat().st_size // 1000, 'KB, lech voi LightGBM %.1e, %.2f ms/lan' % (np.abs(np.array(p) - m.predict(z)).max(), (time.time() - t0) / 150 * 1000))
    if True:
        q = D & (N == 1) & dai & (T <= 2.4); print('mo hinh _dev, xep nhanh:', cham(m.predict(X[q]), q))
