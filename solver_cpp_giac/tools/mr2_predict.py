#!/usr/bin/env python3
"""AI du doan nhanh u(N) va L(N) tu hinh hoc de, khong chay solver (bao gia trong 1 giay).

Mo hinh GradientBoosting (neu co scikit-learn) hoac RBF Kernel Ridge thuan NumPy (khi khong co
scikit-learn) hoc tu cac CSV do cua bench_mr2.py (results/mr2/*.csv, cot de/N/status/density).
Dac trung: so manh/bo, so loai, dien tich bo/(W*1000), do loi (dien tich/bao loi), manh dai nhat/W,
ti le dai/rong TB, N, 1/N. Sai so CV theo de (MAE) duoc in kem; loai tru chinh de dau vao khoi tap
huan luyen de tranh ro ri du lieu.
  python solver_cpp/tools/mr2_predict.py de.json --N 10 --csv "results/mr2/p1_full1000_*.csv" --data ../ITHackathon/train
"""
import argparse, csv, glob, json, math, os, random, sys
import numpy as np

try:
    from sklearn.ensemble import GradientBoostingRegressor
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False


class _NumpyRBFRegressor:
    """Pure-NumPy RBF Kernel Ridge Regression fallback when scikit-learn is unavailable."""

    def __init__(self, alpha=0.08, gamma=0.25):
        self.alpha = alpha
        self.gamma = gamma

    def fit(self, X, y):
        X = np.asarray(X, dtype=float)
        y = np.asarray(y, dtype=float)
        self.mu_ = X.mean(axis=0)
        self.sd_ = np.where(X.std(axis=0) > 1e-12, X.std(axis=0), 1.0)
        Xs = (X - self.mu_) / self.sd_
        self.X_ = Xs
        d2 = np.sum((Xs[:, None, :] - Xs[None, :, :]) ** 2, axis=2)
        K = np.exp(-self.gamma * d2)
        K[np.diag_indices_from(K)] += self.alpha
        self.y_mean_ = float(y.mean())
        self.w_ = np.linalg.solve(K, y - self.y_mean_)
        return self

    def predict(self, X):
        X = np.asarray(X, dtype=float)
        Xs = (X - self.mu_) / self.sd_
        d2 = np.sum((Xs[:, None, :] - self.X_[None, :, :]) ** 2, axis=2)
        K = np.exp(-self.gamma * d2)
        return self.y_mean_ + K @ self.w_


def hull(pts):
    pts=sorted(set(map(tuple,pts)))
    if len(pts)<3: return pts
    def cr(o,a,b): return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    lo=[]
    for p in pts:
        while len(lo)>=2 and cr(lo[-2],lo[-1],p)<=0: lo.pop()
        lo.append(p)
    up=[]
    for p in reversed(pts):
        while len(up)>=2 and cr(up[-2],up[-1],p)<=0: up.pop()
        up.append(p)
    return lo[:-1]+up[:-1]
def parea(v): return abs(sum(v[i][0]*v[(i+1)%len(v)][1]-v[(i+1)%len(v)][0]*v[i][1] for i in range(len(v))))/2
def feats(path):
    d=json.load(open(path)); W=d['W']; A=0;H=0;n=0;mx=0;ar=[]
    for p in d['pieces']:
        q=p['quantity']
        if q<=0: continue
        if 'radius' in p: a=math.pi*p['radius']**2; h=a; ex=2*p['radius']; ar.append(1.0)
        else:
            v=p['vertices']; a=parea(v); hv=hull(v); h=parea(hv) if len(hv)>=3 else a
            xs=[x for x,_ in v]; ys=[y for _,y in v]; w=max(xs)-min(xs); hh=max(ys)-min(ys); ex=max(w,hh); ar.append(max(w,hh)/max(1e-9,min(w,hh)))
        A+=a*q;H+=h*q;n+=q;mx=max(mx,ex)
    return [n,len(d['pieces']),A/(W*1000.0),A/max(H,1e-9),mx/W,sum(ar)/max(1,len(ar))]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("input"); ap.add_argument("--N", type=int, required=True)
    ap.add_argument("--csv", required=True); ap.add_argument("--data", required=True)
    ap.add_argument("--split", default="", help="chi dung nhom 'huan_luyen' trong mr2_split.json")
    a = ap.parse_args()
    allowed = None
    if a.split:
        sp = json.load(open(a.split))
        allowed = {f"set_{i:06d}" for i in sp["huan_luyen"]}
    target_id = os.path.splitext(os.path.basename(a.input))[0]
    rows = []
    seen = set()
    for f in sorted(glob.glob(a.csv)):
        for x in csv.DictReader(open(f)):
            de = x.get("de", "")
            if de == target_id:
                continue  # prevent data leakage when predicting on a train file
            if allowed is not None and de not in allowed:
                continue
            if x.get("status") == "ok" and os.path.exists(os.path.join(a.data, de + ".json")):
                key = (de, int(x["N"]), x.get("seed", "1"))
                if key not in seen:
                    seen.add(key)
                    rows.append((de, int(x["N"]), float(x["density"])))
    if not rows:
        raise SystemExit("khong co mau huan luyen hop le tu --csv")
    des = sorted({r[0] for r in rows}); F = {d: feats(os.path.join(a.data, d + ".json")) for d in des}
    X = np.array([F[d] + [n, 1.0 / n] for d, n, _ in rows]); y = np.array([u for *_, u in rows]); g = [d for d, *_ in rows]
    if HAS_SKLEARN:
        mk = lambda: GradientBoostingRegressor(n_estimators=150, max_depth=3, learning_rate=0.05, subsample=0.8, random_state=1)
        backend = "sklearn_gbr"
    else:
        mk = lambda: _NumpyRBFRegressor(alpha=0.08, gamma=0.25)
        backend = "numpy_rbf"
    random.seed(3); ds = des[:]; random.shuffle(ds); fold = {d: i % 5 for i, d in enumerate(ds)}; err = []
    for k in range(5):
        tr = [i for i, d in enumerate(g) if fold[d] != k]; te = [i for i, d in enumerate(g) if fold[d] == k]
        if tr and te:
            err += list(np.abs(mk().fit(X[tr], y[tr]).predict(X[te]) - y[te]))
    m = mk().fit(X, y); mae = float(np.mean(err)) if err else 0.015
    f = feats(a.input); u = float(np.clip(m.predict(np.array([f + [a.N, 1.0 / a.N]]))[0], 0.2, 0.98))
    d0 = json.load(open(a.input)); A = f[2] * d0["W"] * 1000.0
    L = a.N * A / (d0["W"] * u)
    print(json.dumps({"N": a.N, "u_du_doan": round(u, 3), "L_du_doan_mm": round(L), "sai_so_u_MAE": round(mae, 3),
                      "L_khoang_mm": [round(L * (1 - mae / u)), round(L * (1 + mae / u))], "mau": len(rows), "de": len(des),
                      "backend": backend}))


if __name__ == "__main__":
    main()
