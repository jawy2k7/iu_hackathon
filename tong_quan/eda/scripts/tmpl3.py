import pandas as pd, numpy as np, warnings; warnings.filterwarnings("ignore")
m = pd.read_csv("master_y.csv"); p = pd.read_csv("pieces.csv")
p["w"]=p.area*p.q
A=p.groupby("file").w.transform("sum"); p["share"]=p.w/A
rows=[]
for v,g in p.groupby("verts"):
    files=set(g.file)
    if len(files)<40: continue
    inn=m.file.isin(files)
    sh=g.groupby("file").share.sum()
    rows.append(dict(verts=v,n_files=len(files),share_mean=sh.mean(),util_in=m.util[inn].mean(),util_out=m.util[~inn].mean(),
        res_in=m.util_res[inn].mean(),d_mbr_in=m.d_mbr[inn].mean(),conv=g.convexity.mean(),tilt=g.tilt.median(),area_med=g.area.median(),
        rho_share=pd.Series(m.set_index("file").util.reindex(sh.index).values).corr(pd.Series(sh.values),method="spearman")))
t=pd.DataFrame(rows); t["diff"]=t.util_in-t.util_out
print(t.sort_values("diff").round(3).to_string())
