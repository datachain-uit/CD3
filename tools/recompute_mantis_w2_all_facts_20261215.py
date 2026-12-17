"""Recompute ALL rows on saved predictions using frozen real-parent sanity values.

Writes separate candidate facts. Does not establish seen/unseen subgroup joins.
"""
from pathlib import Path
import glob
import json
import sys
import numpy as np
import pandas as pd

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from metrics_core.evaluation import classification_metrics, COMPOSITE_EPS

run = root/'work/mantis_w2_rerun'
old = pd.read_parquet(root/'work/r3_asm/deliv/release_r3/meta_dataset_seed_level.parquet')
ref = old[(old.task=='CQ')&(old.window_id=='W2')&(old.seed==42)&(old.model_name=='MANTIS_V2')&(old.subgroup_axis=='ALL')]
facts = pd.read_csv(run/'facts/sanity_components.csv')
view = glob.glob(str(root/'downloads/raw_views_20261108/CQ/phase_views_v2_2/*.parquet'))
assert len(view)==1
train = pd.read_parquet(view[0], columns=['window','split','CQ_label_final'])
ytrain = train[(train.window=='W2')&(train.split=='train')].CQ_label_final.astype(str).map({'warning':0,'average':1,'good':2})
assert ytrain.notna().all()
counts = np.bincount(ytrain.astype(int), minlength=3)
del train, ytrain
changes = []
for idx in facts.index[(facts.task=='CQ')&(facts.window_id=='W2')&(facts.seed==42)&(facts.model_name=='MANTIS_V2')]:
    row = facts.loc[idx]
    v, split, phase = row.pipeline_id, row.eval_split, row.phase_id
    rr = ref[(ref.pipeline_id==v)&(ref.eval_split==split)&(ref.phase_id==phase)]
    assert len(rr)==1
    rr = rr.iloc[0]
    pred = pd.read_parquet(run/'extracted'/v/'predictions'/f'{split.lower()}_{phase}.parquet')
    y = pred.y_true.map({'c0':0,'c1':1,'c2':2})
    assert y.notna().all() and len(pred)==int(row.n_eval_samples)
    m = classification_metrics(y.to_numpy(), pred[['prob_c0','prob_c1','prob_c2']].to_numpy(float), train_class_counts=counts,
                               s_eff=float(rr.s_eff_after), s_leak=float(rr.s_leak_after))
    m['s_cal']=max(0.0,1.0-float(m['ece']))
    m['s_san_plus_v2']=float(np.prod(np.clip([m['s_nan'],m['s_maj_jsd'],m['s_cal'],m['s_drift'],m['s_eff'],m['s_leak']],COMPOSITE_EPS,1.0))**(1/6))
    m['acctempo_m4']=float(max(m['s_perf'],COMPOSITE_EPS)**.6 * max(m['s_san_plus_v2'],COMPOSITE_EPS)**.4)
    changes.append({'pipeline_id':v,'split':split,'phase':phase,'old_eff_fact':row.s_eff,'new_eff':m['s_eff'],'old_leak_fact':row.s_leak,'new_leak':m['s_leak']})
    for key,value in m.items():
        if key in facts.columns:
            if isinstance(value,(list,dict,np.ndarray)):
                facts.at[idx,key]=str(value.tolist() if isinstance(value,np.ndarray) else value)
            else:
                facts.at[idx,key]=value
    facts.at[idx,'s_leak_probe_auc'] = float(rr.s_leak_probe_auc_after)
    print(v,split,phase,flush=True)
out=root/'work/qa17_independent_20261215'
out.mkdir(parents=True,exist_ok=True)
facts.to_csv(out/'sanity_components_proposed_correction.csv',index=False)
pd.DataFrame(changes).to_csv(out/'all_canonical_corrections.csv',index=False)
print(json.dumps({'rows_corrected':len(changes),'training_counts':counts.tolist(),'scope':'ALL only; subgroup results pending verified salt'}),flush=True)
