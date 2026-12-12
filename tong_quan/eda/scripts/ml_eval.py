import sys, json, csv
sys.path.insert(0, ".")
import pandas as pd, numpy as np
from src.ml import TargetModel
m = pd.read_csv("../eda/master_x.csv")
folds = json.load(open("models/folds.json"))["folds"]
models = {k: TargetModel.load(f"models/target_lgbm_fold{k}.json") for k in range(5)}
pred = []
for _, r in m.iterrows():
    k = int(folds[r.file]); pred.append(models[k].predict_n(r.to_dict()))
m["n_hat"] = pred
m[["file","n_hat"]].to_csv("../eda/ml_oof.csv", index=False)
ok = m.n_hat.notna(); print("usable", ok.sum())
for lab in ["n_k_v1","n_k_cloudwip","n_k_nogls","n_k_angles_g0"]:
    e = m.loc[ok,"n_hat"] - m.loc[ok,lab]
    print(lab, "MAE", round(e.abs().mean(),3), "bias", round(e.mean(),3), "within1", round((e.abs()<1).mean(),3))
b = (0.8*m.n_ub).astype(int) - m.n_k_v1; print("baseline 0.8ub MAE vs v1", round(b.abs().mean(),3))
