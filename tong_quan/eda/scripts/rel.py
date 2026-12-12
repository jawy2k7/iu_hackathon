import pandas as pd, numpy as np, warnings; warnings.filterwarnings("ignore")
m = pd.read_csv("master_x.csv"); p = pd.read_csv("pieces.csv")
W=1500.0
p["w"]=p.area*p.q
p["rect"]=(p.verts==4)&(p.fill_mbr>0.999)
p["small"]=p.verts<=8
amax=p.groupby("file").area.transform("max")
p["tiny"]=p.area<0.05*amax
# vừa khổ: phần dư khi xếp chồng mảnh theo chiều rộng vải
for side in ["mbr_long","mbr_short"]:
    k=np.floor(W/p[side]); p["left_"+side]=(W-k*p[side])/W
p["left_best"]=p[["left_mbr_long","left_mbr_short"]].min(1)
g=p.groupby("file")
f=pd.DataFrame({
 "rep": m.set_index("file").pieces_per_set/m.set_index("file").n_types,
 "small_area": g.apply(lambda s:(s.w*s.small).sum()/s.w.sum()),
 "tiny_cnt": g.apply(lambda s:(s.q*s.tiny).sum()),
 "rect_area": g.apply(lambda s:(s.w*s.rect).sum()/s.w.sum()),
 "left_long_w": g.apply(lambda s:(s.w*s.left_mbr_long).sum()/s.w.sum()),
 "left_best_w": g.apply(lambda s:(s.w*s.left_best).sum()/s.w.sum()),
 "big_long_W": g.apply(lambda s:s.mbr_long.max()/W),
 "big_left": g.apply(lambda s:s.loc[s.w.idxmax(),"left_mbr_long"]),
 "n_curved": g.apply(lambda s:(s.q*(s.verts>32)).sum()),
 "slight_area": g.apply(lambda s:(s.w*((s.tilt>=0.5)&(s.tilt<5))).sum()/s.w.sum()),
}).reset_index().rename(columns={"index":"file"})
m=m.merge(f,on="file")
m["search_gain"]=m.n_k_angles_g0-m.n_il
m["search_gain_rel"]=m.search_gain/m.n_ub
m["gap"]=m.n_ub-m.n_k_angles_g0
m["d_total"]=m.n_k_angles_g0-m.n_k_v1
m["d_ang_pf"]=m.n_k_angles_g0-m.n_k_pf_g0
m["ml_err"]=pd.read_csv("ml_oof.csv").n_hat.values-m.n_k_angles_g0
m["eff_il"]=m.n_il/m.n_ub
out=["util","eff","gap","search_gain","search_gain_rel","d_mbr","d_total","d_pairs","d_glsang","ml_err"]
new=["rep","small_area","tiny_cnt","rect_area","left_long_w","left_best_w","big_long_W","big_left","n_curved","slight_area","tilt_frac5","convexity_wmean","piece_area_med","n_ub","t_il","verts_total"]
print(m[new+out].corr(method="spearman").loc[new,out].round(2).to_string())
# partial: residual util after convexity + piece_area_med + n_ub (linear)
X=np.c_[np.ones(len(m)),m.convexity_wmean,np.log(m.piece_area_med),m.n_ub]
beta=np.linalg.lstsq(X,m.util,rcond=None)[0]; m["util_res"]=m.util-X@beta
print("R2 base", 1-m.util_res.var()/m.util.var())
print(m[new].corrwith(m.util_res,method="spearman").round(2).to_string())
# version interactions
print("corr d_mbr vs d_pairs", m.d_mbr.corr(m.d_pairs,method="spearman").round(3), "d_mbr vs d_glsang", m.d_mbr.corr(m.d_glsang,method="spearman").round(3), "d_mbr vs d_gls", m.d_mbr.corr(m.d_gls,method="spearman").round(3))
# search gain vs t_il
print(m.groupby(pd.qcut(m.t_il,5)).agg(sg=("search_gain","mean"),sgr=("search_gain_rel","mean"),eff_il=("eff_il","mean"),eff=("eff","mean")).round(3))
m.to_csv("master_y.csv",index=False)
