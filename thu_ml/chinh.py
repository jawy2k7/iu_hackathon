"""Chỉnh cách sửa mô hình theo các sơ đồ đã đo trong đơn (chỉ dùng đơn dev, lấy từ train)."""
import sys, csv, json, math, collections, random, numpy as np, lightgbm as lgb, pickle, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ke_hoach import doan_dai as M
mo, *fs = sys.argv[1:]
R = Path(__file__).resolve().parents[1]
ids = sorted(r['id'] for r in csv.DictReader(open(R / 'benchmarks/don_xuong/splits_co_cau.csv')) if r['split'] == 'train'); dev = set(ids[::6])
g = collections.defaultdict(list)
for f in fs:
    for r in csv.DictReader(open(f)):
        if r['id'] in dev: g[r['id']].append((tuple(map(int, r['vec'].split('-'))), float(r['dai'])))
B = lgb.Booster(model_file=mo); DS = {}
for i, ds in g.items():
    d = json.load(open(f'/tmp/co_cau/orders/{i}.json')); cd = d['cai_dat']; D = M.Don(d['rap']['sizes'], cd['kho_mm'], cd['huong']); ban = cd['dai_ban_mm'] - cd['dau_ban_mm']
    p = B.predict(np.array([D.x(v) for v, _ in ds])); y = np.array([100 * D.dt(v) / D.W / l for v, l in ds])
    sh = np.array([[n * a / D.dt(v) for n, a in zip(v, D.A)] for v, _ in ds]); L = np.array([D.dt(v) / D.W / D.W for v, _ in ds])
    DS[i] = (p, y, sh, L, np.array([l / ban for _, l in ds]))
tq = lambda x, y: np.corrcoef(np.argsort(np.argsort(x)), np.argsort(np.argsort(y)))[0, 1]
def gp(tham, biet, con, x):
    p, y, sh, L, _ = x; sa, sb, sc, sk, ell, nh = tham
    def K(a, b):
        k = sa ** 2 + sb ** 2 * sh[a] @ sh[b].T + sc ** 2 * np.outer(np.minimum(3, 1 / L[a]) - .4, np.minimum(3, 1 / L[b]) - .4)
        if sk: k = k + sk ** 2 * np.exp(-(np.abs(sh[a][:, None] - sh[b][None]).sum(2) / 2 + .5 * np.abs(np.log(L[a][:, None] / L[b][None]))) / ell)
        return k
    return p[con] + K(con, biet) @ np.linalg.solve(K(biet, biet) + nh ** 2 * np.eye(len(biet)), y[biet] - p[biet]) if len(biet) else p[con]
def cham(tham, mm, phang=False):
    E, C, G = [], [], []
    for i, x in DS.items():
        if phang: x = (np.full(len(x[0]), 83.9), *x[1:])
        for lap in range(4):
            q = list(range(len(x[0]))); random.Random(f'{i}{lap}').shuffle(q); biet = np.array(q[:mm], int); con = np.array([k for k in q[20:] if x[4][k] >= .75], int)
            if len(con) < 4: continue
            u = gp(tham, biet, con, x); y = x[1][con]; e = u - y; E += list(e - e.mean())
            if np.std(u) > 1e-9: C.append(tq(u, y)); G.append(y[u.argmax()] - y.mean())
            else: C.append(0); G.append(0)
    return math.sqrt(np.mean(np.square(E))), np.mean(C), np.mean(G)
print('moi o: sai so sau khi bo lech chung (diem) / tuong quan hang / chon cach doan tot nhat trong ~6 cach thi hon trung binh bao nhieu diem')
for ten, th in (('cu: sb 1.2', (1.5, 1.2, .8, 0, 1, .6)), ('sb .6', (1.5, .6, .8, 0, 1, .8)), ('sb .3', (1.5, .3, .5, 0, 1, .8)), ('chi lech chung', (1.5, 0, 0, 0, 1, .8)), ('nhan gan .8/.3', (1.5, .3, .5, .8, .3, .6)), ('nhan gan 1/.5', (1.5, 0, .5, 1, .5, .6)), ('nhan gan 1.2/1', (1.5, 0, .5, 1.2, 1., .6)), ('nhan gan 1/.2', (1.5, 0, .5, 1, .2, .6))):
    print('%-18s'%ten, '  '.join('m=%d %.2f/%.2f/%.2f' % (mm, *cham(th, mm)) for mm in (0, 5, 10, 20)))
print('%-18s'%'phang + nhan gan', '  '.join('m=%d %.2f/%.2f/%.2f' % (mm, *cham((3, 0, 1, 1.2, .5, .6), mm, True)) for mm in (5, 10, 20)))
