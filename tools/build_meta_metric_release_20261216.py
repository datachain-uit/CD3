"""Build a new meta-release with verified legacy metrics; never mutate prior r3."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,sys
import numpy as np
import pandas as pd

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tmp/metamodel_handoff_20261121'))
from metamodel import contracts as C
base=root/'work/r3_verified_candidate_20261216_v4'
evidence=root/'work/seed_metrics_recovery_20261216/all_seeds_metric_evidence'
out=root/'work/meta_release_metric_recovery_20261216'
if out.exists():raise FileExistsError(out)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''):h.update(block)
    return h.hexdigest()
summary=json.loads((evidence/'summary.json').read_text(encoding='utf8'))
seedfile=base/'meta_dataset_seed_level.parquet'; aggfile=base/'meta_dataset_seed_agg.parquet'
if sha(seedfile)!=summary['source_release_seed_level_sha256']:raise ValueError('evidence/release source hash mismatch')
seed=pd.read_parquet(seedfile);agg=pd.read_parquet(aggfile)
e=pd.read_parquet(evidence/'metrics_seed.parquet')
keys=['task','feature_regime','window_id','pipeline_id','model_name','seed','eval_split','phase_id','subgroup_axis','subgroup_value']
if len(seed)!=73440 or len(agg)!=24480 or e.duplicated(keys).any():raise ValueError('input cardinality')
seed=seed.merge(e,on=keys,how='left',validate='one_to_one',indicator='_recovery_join')
if not seed['_recovery_join'].eq('both').all():raise ValueError('missing metric evidence')
seed=seed.drop(columns='_recovery_join')
metric_map={'accuracy':'accuracy','weighted_f1':'weighted_f1','roc_auc_macro_ovr':'roc_auc'}
edited=[]; comparisons={}
for target,source in metric_map.items():
    for part in ('before','imp_only','after'):
        c=f'{target}_{part}'; r=f'{source}_{part}_recovered'
        mask=seed[c].notna() & seed[r].notna()
        diff=np.abs(seed.loc[mask,c].astype(float)-seed.loc[mask,r].astype(float))
        comparisons[c]={'n_compared':int(mask.sum()),'max_abs_diff':float(diff.max()) if len(diff) else None}
        if len(diff) and diff.max()>1e-10:raise ValueError('existing values mismatch '+c)
        seed[c]=seed[r].astype(float);edited.append(c)
    for name,left,right in [('delta','after','before'),('delta_imp','imp_only','before'),('delta_bal','after','imp_only')]:
        c=f'{target}_{name}';seed[c]=seed[f'{target}_{left}']-seed[f'{target}_{right}'];edited.append(c)
valkeys=[k for k in C.KEY_FIELDS if k!='eval_split']
val=seed[seed.eval_split.eq('VALIDATION')].set_index(valkeys)
if val.index.duplicated().any():raise ValueError('duplicate validation keys')
idx=pd.MultiIndex.from_frame(seed[valkeys])
for target in metric_map:
    for part in ('before','after','delta'):
        c=f'val_{target}_{part}'
        values=val[f'{target}_{part}'].reindex(idx).to_numpy(dtype=float,copy=True)
        values[seed.eval_split.eq('VALIDATION').to_numpy()]=np.nan
        seed[c]=values;edited.append(c)
update_cols=list(edited)
maps=[]
for row in seed[['null_reason_map',*update_cols]].itertuples(index=False,name=None):
    d=json.loads(row[0]) if isinstance(row[0],str) and row[0] else {}
    for name,value in zip(update_cols,row[1:]):
        if pd.notna(value):d.pop(name,None)
        elif name.startswith('val_'):
            d[name]='NOT_APPLICABLE_OR_UNAVAILABLE_VALIDATION'
        elif name.startswith('roc_auc_macro_ovr_'):
            d[name]='NOT_ESTIMABLE_MISSING_CLASS_OR_UNAVAILABLE_COMPONENT'
        else:d[name]='UNAVAILABLE_COMPONENT'
    maps.append(json.dumps(d,sort_keys=True))
seed['null_reason_map']=maps
seed=seed.drop(columns=[c for c in e.columns if c not in keys])
aggkeys=[k for k in C.KEY_FIELDS if k!='seed']
group=seed.groupby(aggkeys,dropna=False,sort=False)
idxagg=pd.MultiIndex.from_frame(agg[aggkeys])
if idxagg.duplicated().any() or len(group)!=len(agg):raise ValueError('aggregate keys')
for target in metric_map:
    for part in ('before','imp_only','after','delta','delta_imp','delta_bal'):
        c=f'{target}_{part}';g=group[c]
        stats={'mean':g.mean(),'sd':g.std(),'median':g.median(),'min':g.min(),'max':g.max(),'p90':g.quantile(.9),'p95':g.quantile(.95)}
        for stat,values in stats.items():agg[f'{c}_{stat}']=values.reindex(idxagg).to_numpy()
    for part in ('before','after','delta'):
        c=f'val_{target}_{part}';agg[c]=group[c].first().reindex(idxagg).to_numpy()
if len(seed.columns)!=561 or len(agg.columns)!=1797:raise ValueError('schema changed')
for target in metric_map:
    if not np.allclose(seed[f'{target}_delta'],seed[f'{target}_after']-seed[f'{target}_before'],equal_nan=True):raise ValueError('delta mismatch')
    if seed.loc[seed.eval_split.eq('VALIDATION'),f'val_{target}_after'].notna().any():raise ValueError('validation leak')
out.mkdir(parents=True)
seed.to_parquet(out/'meta_dataset_seed_level.parquet',index=False)
agg.to_parquet(out/'meta_dataset_seed_agg.parquet',index=False)
(out/'meta_column_dictionary.csv').write_bytes((base/'qa17/meta_column_dictionary_with_units.csv').read_bytes())
release_id='CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r3_metric_recovery_20261216'
manifest={'meta_release_id':release_id,'created_at_utc':datetime.now(timezone.utc).isoformat(),'n_rows_seed_level':len(seed),'n_rows_seed_agg':len(agg),'status':'CANDIDATE_NOT_ACCEPTED','source_seed_level_sha256':sha(seedfile),'source_seed_agg_sha256':sha(aggfile),'metric_evidence_summary_sha256':sha(evidence/'summary.json'),'metrics_seed_sha256':sha(evidence/'metrics_seed.parquet'),'comparisons_to_previously_populated_values':comparisons,'seed_level_sha256':sha(out/'meta_dataset_seed_level.parquet'),'seed_agg_sha256':sha(out/'meta_dataset_seed_agg.parquet'),'note':'Metric recovery from locked predictions, no base-model retraining; historical seed42 F1 ROC-AUC not estimable when a class is absent.'}
(out/'meta_release_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
print(json.dumps({'release_id':release_id,'rows':len(seed),'aggregate_rows':len(agg),'comparisons':comparisons},indent=2))
