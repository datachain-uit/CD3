"""Validate all recovered cell receipts; produce standalone per-seed and SD evidence."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,time
import numpy as np
import pandas as pd
root=Path(__file__).resolve().parents[1];base=root/'work/seed_metrics_recovery_20261216'
groups={}
for task in ('cq','lo'):
    for seed in (43,44):
        groups[f'{task}_f1_seed{seed}']=204
        groups[f'{task}_mantis_seed{seed}']=51
        groups[f'{task}_patchtst_seed{seed}']=51
groups.update({'cq_mantis_w2_seed42':17,'cq_mantis_w1w3_seed42':34,'lo_mantis_seed42':51,'cq_patchtst_seed42':51,'lo_patchtst_seed42':51})
def log(s):
    with (base/'finalize_progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
log('WAIT: all expected per-cell receipts')
while True:
    missing={}
    for name,expected in groups.items():
        folder=base/name
        files=list(folder.glob('W*_V*.parquet')) if 'seed42' in name else list(folder.glob('*.parquet'))
        if name=='cq_mantis_w2_seed42': files=list(folder.glob('V*.parquet'))
        ready=sum(p.with_suffix('.json').is_file() for p in files)
        if ready!=expected:missing[name]={'ready':ready,'expected':expected}
        progress=folder/'progress.log'
        if progress.exists() and 'ERROR ' in progress.read_text(encoding='utf8').splitlines()[-1]:
            raise RuntimeError('source controller reported ERROR: '+name)
    if not missing:break
    (base/'finalize_waiting.json').write_text(json.dumps(missing,indent=2),encoding='utf8')
    time.sleep(30)
log('BEGIN receipt validation and assembly')
dfs=[];source_hashes={}
for name,expected in groups.items():
    folder=base/name
    files=list(folder.glob('W*_V*.parquet')) if 'seed42' in name else list(folder.glob('*.parquet'))
    if name=='cq_mantis_w2_seed42':files=list(folder.glob('V*.parquet'))
    assert len(files)==expected
    for file in sorted(files):
        receipt=json.loads(file.with_suffix('.json').read_text(encoding='utf8'))
        sha=hashlib.sha256(file.read_bytes()).hexdigest()
        if sha!=receipt.get('result_sha256'):raise ValueError('receipt mismatch '+str(file))
        d=pd.read_parquet(file);keys=['task','window_id','pipeline_id','model_name','seed','eval_split','phase_id','subgroup_axis','subgroup_value']
        if len(d)!=40 or d.duplicated(keys).any():raise ValueError('slice coverage '+str(file))
        val=pd.to_numeric(d.roc_auc_macro_ovr,errors='coerce');ok=d.status.eq('OK')
        if (ok & (val.isna() | ~val.between(0,1))).any() or ((~ok)&val.notna()).any():raise ValueError('status mismatch '+str(file))
        d['source_group']=name;dfs.append(d);source_hashes[str(file.relative_to(root))]=sha
auc=pd.concat(dfs,ignore_index=True);keys=['task','window_id','pipeline_id','model_name','seed','eval_split','phase_id','subgroup_axis','subgroup_value']
if len(auc)!=1428*40 or auc.duplicated(keys).any():raise ValueError('expected 1428 run × 40 unique slices')
release=root/'work/r3_verified_candidate_20261216_v4/meta_dataset_seed_level.parquet'
df=pd.read_parquet(release);source=df.merge(auc[keys+['roc_auc_macro_ovr','status']],on=keys,how='left',validate='one_to_one')
is_f1_42=source.seed.eq(42)&source.model_name.isin(['RNN','LSTM','GRU','BILSTM'])
missing=source.status.isna()&~is_f1_42
if missing.any():raise ValueError('unmatched recovered rows: '+str(int(missing.sum())))
source['roc_auc_after_recovered']=source.roc_auc_macro_ovr.where(~is_f1_42,source.roc_auc_macro_ovr_after)
source['roc_auc_recovery_status']=source.status.where(~is_f1_42,np.where(source.roc_auc_macro_ovr_after.notna(),'EXISTING_FACT','NOT_AVAILABLE_IN_FACT'))
for suffix,pipe in [('before',None),('imp_only','parent_pipeline')]:
    left=source[keys+['parent_pipeline']].copy();left['pipeline_id']='V0' if pipe is None else left[pipe]
    lookup=source[keys+['roc_auc_after_recovered']]
    source['roc_auc_'+suffix+'_recovered']=left.merge(lookup,on=keys,how='left',validate='many_to_one',sort=False).roc_auc_after_recovered.to_numpy()
recover=pd.read_parquet(base/'metrics_seed_candidate.parquet')
join_keys=['task','feature_regime','window_id','pipeline_id','model_name','seed','eval_split','phase_id','subgroup_axis','subgroup_value']
cols=[f'{m}_{s}_recovered' for m in ('accuracy','weighted_f1') for s in ('before','imp_only','after')]
source=source.merge(recover[join_keys+cols],on=join_keys,validate='one_to_one')
metric_cols=cols+[f'roc_auc_{s}_recovered' for s in ('before','imp_only','after')]
groupkeys=[k for k in join_keys if k!='seed']
agg=source.groupby(groupkeys,dropna=False)[metric_cols].agg(['count','mean','std'])
agg.columns=[f'{a}_{b}' for a,b in agg.columns];agg=agg.reset_index()
out=base/'all_seeds_metric_evidence';out.mkdir(exist_ok=False)
source[join_keys+metric_cols+['roc_auc_recovery_status']].to_parquet(out/'metrics_seed.parquet',index=False)
agg.to_parquet(out/'metrics_seed_agg.parquet',index=False)
summary={'seed_rows':len(source),'aggregate_rows':len(agg),'recovered_auc_cells':len(auc)//40,'roc_auc_status':source.roc_auc_recovery_status.value_counts(dropna=False).to_dict(),'sd_nonnull':{c:int(agg[c].notna().sum()) for c in agg if c.endswith('_std')},'source_release_seed_level_sha256':hashlib.sha256(release.read_bytes()).hexdigest(),'source_cell_sha256':source_hashes,'note':'standalone evidence only; not ingested and no meta-model rerun'}
(out/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf8')
log('COMPLETE standalone seed metrics; release ingest and downstream impact review remain')
