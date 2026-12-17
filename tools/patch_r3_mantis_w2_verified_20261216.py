"""Patch only the approved 680 seed/aggregate keys from validated CQ assembly."""
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

root=Path(__file__).resolve().parents[1]
prior=root/'work/r3_asm/deliv/release_r3'
child=root/'work/r3_verified_candidate_20261215/CQ_3seed'
out=root/'work/r3_verified_candidate_20261216_v3'
if out.exists() and any(out.iterdir()): raise FileExistsError(out)
m=json.loads((child/'meta_release_manifest.json').read_text(encoding='utf8'))
assert m['subgroup_report']['ok'] and all(v==1.0 for v in m['qa_pass_rates'].values())
out.mkdir(parents=True,exist_ok=True)
report={}
for name,key in (('meta_dataset_seed_level','meta_obs_id'),('meta_dataset_seed_agg','meta_obs_id_agg')):
    base=pd.read_parquet(prior/f'{name}.parquet')
    cq=pd.read_parquet(child/f'{name}.parquet')
    scope=(base.task=='CQ')&(base.window_id=='W2')&(base.model_name=='MANTIS_V2')
    if name.endswith('seed_level'): scope &= base.seed==42
    assert scope.sum()==680
    selected=base.loc[scope,key]
    source=cq.set_index(key).loc[selected]
    assert len(source)==680 and not source.index.duplicated().any()
    missing=[c for c in base.columns if c not in source.columns and c!=key]
    if name.endswith('seed_level'):
        allowed={'strict_share','multiclass_nll','multiclass_brier','top_label_ece_15','probe_solver','probe_tol','probe_max_iter','probe_n_iter','probe_deterministic_single_thread'}
        if set(missing)!=allowed: raise ValueError('Unexpected missing columns: '+str(missing))
        old=base.loc[scope].set_index(key).loc[selected]
        if not old['n_eval_samples'].equals(source['n_eval_samples']):
            raise ValueError('Cohort counts changed; cannot retain historical strict_share')
        for c in ('probe_seed','probe_fit_rows','s_leak_probe_n_eval','probe_fit_scope','probe_score_scope'):
            if not np.array_equal(old[c].fillna('NULL').to_numpy(),source[c].fillna('NULL').to_numpy()):
                raise ValueError('Canonical probe changed; cannot retain probe metadata: '+c)
        for target,src in [('multiclass_nll','log_loss_after'),('multiclass_brier','brier_after'),('top_label_ece_15','ece_after')]:
            base.loc[scope,target]=source[src].where(old[target].notna()).to_numpy()
    elif missing:
        raise ValueError('Unexpected missing aggregate columns: '+str(missing))
    for c in source.columns:
        if c not in base.columns or c==key: continue
        values=source[c].to_numpy()
        if c=='null_reason_map':
            merged=[]
            for old,new in zip(base.loc[scope,c],values):
                prior_reasons=json.loads(old) if isinstance(old,str) and old else {}
                new_reasons=json.loads(new) if isinstance(new,str) and new else {}
                for k,v in prior_reasons.items():
                    if k not in source.columns and k not in new_reasons:
                        new_reasons[k]=v
                merged.append(json.dumps(new_reasons,sort_keys=True))
            values=merged
        if base[c].dtype==object:
            values=[json.dumps(v.tolist() if isinstance(v,np.ndarray) else v) if isinstance(v,(np.ndarray,list,tuple)) else v for v in values]
        base.loc[scope,c]=values
    path=out/f'{name}.parquet'
    base.to_parquet(path,index=False)
    result=pd.read_parquet(path)
    original=pd.read_parquet(prior/f'{name}.parquet')
    untouched=~scope
    changed=[c for c in original if not original.loc[untouched,c].reset_index(drop=True).equals(result.loc[untouched,c].reset_index(drop=True))]
    if changed: raise ValueError('Outside-scope rows changed: '+str(changed))
    report[name]={'rows':len(base),'columns':len(base.columns),'patched_rows':int(scope.sum()),'outside_scope_identical':True,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
(out/'patch_report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps(report,indent=2))
