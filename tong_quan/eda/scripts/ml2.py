import pandas as pd, numpy as np, json, warnings; warnings.filterwarnings("ignore")
from sklearn.metrics import r2_score, roc_auc_score
m = pd.read_csv("master_x.csv")
F=["n_ub","ub_frac","n_types","pieces_per_set","set_area_m2","verts_total","reflex_total","convexity_wmean","fill_mbr_wmean","fill_axis_wmean","mbr_gain_wmean","tilt_wmean","tilt_frac5","aspect_wmean","big_area_frac","area_ratio_max_min","max_diam_L","perim_area_ratio","piece_area_med"]
X=m[F].values; fold=m.fold.values
from sklearn.ensemble import HistGradientBoostingRegressor as HR, HistGradientBoostingClassifier as HC
from sklearn.inspection import permutation_importance
P=dict(max_iter=300,learning_rate=0.03,max_leaf_nodes=7,min_samples_leaf=20,random_state=0)
out={}
def cv(y, cls=False):
    p=np.zeros(len(y)); imp=np.zeros(len(F))
    for k in range(5):
        tr,te=fold!=k,fold==k
        md=(HC if cls else HR)(**P).fit(X[tr],y[tr])
        p[te]=md.predict_proba(X[te])[:,1] if cls else md.predict(X[te])
        imp+=np.maximum(permutation_importance(md,X[te],y[te],n_repeats=5,random_state=0,scoring=("roc_auc" if cls else "r2")).importances_mean,0)
    return p, imp/imp.sum()
for tgt in ["util","eff"]:
    y=m[tgt].values; p,imp=cv(y)
    r2=r2_score(y,p); print(tgt,"CV R2",round(r2,3),"MAE",round(np.abs(y-p).mean(),4))
    top=sorted(zip(F,imp),key=lambda x:-x[1])[:8]; print(" top",[(a,round(b,3)) for a,b in top])
    out[tgt]=dict(r2=r2,imp=dict(zip(F,imp.tolist())),pred=p.tolist())
y=(m.d_mbr>0).astype(int).values; p,imp=cv(y,True)
auc=roc_auc_score(y,p); print("d_mbr>0 AUC",round(auc,3), "base rate", y.mean())
top=sorted(zip(F,imp),key=lambda x:-x[1])[:8]; print(" top",[(a,round(b,3)) for a,b in top])
out["d_mbr_pos"]=dict(auc=auc,imp=dict(zip(F,imp.tolist())),pred=p.tolist())
# lift: top 20% predicted
q=np.quantile(p,0.8); print("top20% pred: rate", y[p>=q].mean(), "mean d_mbr", m.d_mbr[p>=q].mean(), "bottom20%", m.d_mbr[p<=np.quantile(p,0.2)].mean())
# linear baseline for util
from sklearn.linear_model import RidgeCV
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
pl=np.zeros(len(m))
for k in range(5):
    tr,te=fold!=k,fold==k
    md=make_pipeline(StandardScaler(),RidgeCV()).fit(X[tr],m.util.values[tr]); pl[te]=md.predict(X[te])
print("ridge util R2", round(r2_score(m.util,pl),3))
json.dump(out,open("ml2.json","w"))
