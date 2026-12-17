"""Recover accuracy and weighted F1 from stored confusion matrices; no release mutation."""
from pathlib import Path
import hashlib,json,re
import numpy as np
import pandas as pd

root=Path(__file__).resolve().parents[1]
src=root/'work/r3_verified_candidate_20261216_v3/meta_dataset_seed_level.parquet'
out=root/'work/seed_metrics_recovery_20261216'
out.mkdir(parents=True,exist_ok=True)
df=pd.read_parquet(src)
keys=['task','feature_regime','window_id','pipeline_id','model_name','seed','eval_split','phase_id','subgroup_axis','subgroup_value']
assert not df.duplicated(keys).any()
def from_cm(cm):
    try:
        if isinstance(cm,str):
            # Parquet stores the legacy 3x3 matrix as a numpy array representation.
            if not re.fullmatch(r'[\s\[\],0-9a-zA-Z().+\-]+',cm): return (np.nan,np.nan)
            nums=re.findall(r'(?<![a-zA-Z0-9_.])-?\d+(?:\.\d+)?',cm)
            if len(nums)!=9:return (np.nan,np.nan)
            a=np.asarray(nums,dtype=float).reshape(3,3)
        else: a=np.asarray([np.asarray(x,dtype=float) for x in cm],dtype=float)
        if a.shape!=(3,3) or not np.isfinite(a).all() or (a<0).any() or a.sum()<=0:return (np.nan,np.nan)
        sup=a.sum(axis=1); pred=a.sum(axis=0); tp=np.diag(a); den=sup+pred
        f1=np.divide(2*tp,den,out=np.zeros(3),where=den!=0)
        return float(tp.sum()/a.sum()),float(np.dot(f1,sup)/sup.sum())
    except (TypeError,ValueError): return (np.nan,np.nan)
vals=np.array([from_cm(c) for c in df['confusion_matrix']])
cur=df[keys+['parent_pipeline','slice_status']].copy()
cur['accuracy_calc']=vals[:,0];cur['weighted_f1_calc']=vals[:,1]
cur['metric_source']=np.where(cur.accuracy_calc.notna(),'CONFUSION_MATRIX','UNAVAILABLE')
comparisons={}
for c,calc in [('accuracy_after','accuracy_calc'),('weighted_f1_after','weighted_f1_calc')]:
    mask=df[c].notna() & cur[calc].notna()
    delta=(df.loc[mask,c].to_numpy()-cur.loc[mask,calc].to_numpy())
    comparisons[c]={'n':int(mask.sum()),'max_abs_error':float(np.max(np.abs(delta))) if len(delta) else None,'above_1e-10':int((np.abs(delta)>1e-10).sum())}
    if not mask.any(): raise ValueError('no matched historical rows: '+c)
    if (np.abs(delta)>1e-10).any(): raise ValueError(f'historical validation failed: {c}')
fallback=cur.accuracy_calc.isna() & df.accuracy_after.notna() & df.weighted_f1_after.notna()
cur.loc[fallback,'accuracy_calc']=df.loc[fallback,'accuracy_after'].to_numpy()
cur.loc[fallback,'weighted_f1_calc']=df.loc[fallback,'weighted_f1_after'].to_numpy()
cur.loc[fallback,'metric_source']='EXISTING_VERIFIED_FACT'
for suffix,column in [('after','pipeline_id'),('before',None),('imp_only','parent_pipeline')]:
    if suffix=='after':
        for metric in ('accuracy','weighted_f1'): cur[f'{metric}_{suffix}_recovered']=cur[f'{metric}_calc']
        continue
    lookup=cur[keys+['accuracy_calc','weighted_f1_calc']].copy()
    refkeys=[k for k in keys if k!='pipeline_id']
    left=cur[keys+['parent_pipeline']].copy()
    left['pipeline_id']='V0' if column is None else left[column]
    joined=left.merge(lookup,on=keys,how='left',validate='many_to_one',sort=False)
    for metric in ('accuracy','weighted_f1'):cur[f'{metric}_{suffix}_recovered']=joined[f'{metric}_calc'].to_numpy()
for suffix in ('before','imp_only'):
    for metric in ('accuracy','weighted_f1'):
        original=df[f'{metric}_{suffix}']; recovered=cur[f'{metric}_{suffix}_recovered']
        mask=original.notna() & recovered.notna()
        diff=np.abs(original[mask].to_numpy()-recovered[mask].to_numpy())
        comparisons[f'{metric}_{suffix}']={'n':int(mask.sum()),'max_abs_error':float(diff.max()) if len(diff) else None,'above_1e-10':int((diff>1e-10).sum())}
        if (diff>1e-10).any():raise ValueError('baseline mapping mismatch '+metric+'_'+suffix)
aggregate_keys=[k for k in keys if k!='seed']
metric_cols=[f'{m}_{s}_recovered' for m in ('accuracy','weighted_f1') for s in ('before','imp_only','after')]
ag=cur.groupby(aggregate_keys,dropna=False)[metric_cols].agg(['count','mean','std'])
ag.columns=[f'{a}_{b}' for a,b in ag.columns]
ag=ag.reset_index()
cur.to_parquet(out/'metrics_seed_candidate.parquet',index=False)
ag.to_parquet(out/'metrics_seed_aggregate_candidate.parquet',index=False)
report={'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'rows':len(df),'aggregate_rows':len(ag),'comparison_to_existing_seed42':comparisons,'metric_source_counts':cur.metric_source.value_counts().to_dict(),'nonnull_by_seed':{str(seed):int(g.accuracy_calc.notna().sum()) for seed,g in cur.groupby('seed')},'aggregate_sd_nonnull':{c:int(ag[c].notna().sum()) for c in ag if c.endswith('_std')},'roc_auc':'NOT_RECOVERABLE_FROM_CONFUSION_MATRIX; probabilities or equivalent original score distributions required','release_changed':False}
(out/'summary.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps(report,indent=2))
