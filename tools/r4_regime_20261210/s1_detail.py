import pandas as pd, numpy as np, re, json
req=re.compile(r"^(missing__)?(video_catalog_coverage|problem_catalog_coverage|problem_score_catalog_coverage)_P[1-4]$|^(phase_available|video_observed_mask|problem_observed_mask|comment_observed_mask)_P[1-4]$")
rows=[]
for W in ("W1","W2","W3"):
  for s in ("train","validation","test_P1","test_P2","test_P3","test_P4"):
    sub="train" if s=="train" else "evaluation"
    G=pd.read_parquet(f"data/CQ/{sub}/{W}/V0/{s}.parquet"); P=pd.read_parquet(f"s1out/primary/{W}/{s}.parquet"); X=pd.read_parquet(f"s1out/proxies/{W}/{s}.parquet")
    cols=[c for c in G.columns if req.match(c)]
    reqdev=0.0; reqbad=0; dev={}; rel=0.0
    for c in G.columns:
        if not pd.api.types.is_numeric_dtype(G[c]): continue
        x=G[c].to_numpy("float64"); y=P[c].to_numpy("float64")
        d=np.abs(x-y); d[np.isnan(x)&np.isnan(y)]=0; d=np.where(np.isnan(d),np.inf,d)
        if c in cols: reqdev=max(reqdev,float(d.max())); reqbad+=int((d>1e-6).sum())
        if d.max()>1e-6:
            m=d>1e-6; dev[c]=int(m.sum()); rel=max(rel,float(np.max(d[m]/np.maximum(np.abs(x[m]),1e-30))))
    same=all(bool(((P[c].isna()&X[c].isna())|(P[c]==X[c])).all()) for c in P.columns)
    r=dict(window=W,split=s,rows=len(G),required_columns=len(cols),required_rows_over_1e6=reqbad,required_max_abs_dev=reqdev,
           other_columns_over_1e6=";".join(f"{k}:{v}" for k,v in dev.items()),max_relative_dev=rel,proxies_equal_primary_on_common_columns=same,
           proxy_extra_columns=len([c for c in X.columns if c not in P.columns]))
    rows.append(r); print(json.dumps(r)[:330])
pd.DataFrame(rows).to_csv("s1cmp/detail.csv",index=False)
