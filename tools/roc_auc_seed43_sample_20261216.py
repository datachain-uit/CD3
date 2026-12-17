"""Validate extraction, score metric and cohort join for one seed-43 archive."""
from pathlib import Path
import hashlib,json,tarfile,re
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score,confusion_matrix

root=Path(__file__).resolve().parents[1]
archive=root/'work/seed_metrics_recovery_20261216/sample/RNN_W1_V0.tar.gz'
saltfiles=[root/'CQ/resuilt/private/.vastai_cq_prediction_salt',root/'CQ/resuilt/private/.cq_matched_replay_prediction_salt',root/'downloads/private/cq_patchtst_prediction_salt',root/'downloads/private/lo_grid_prediction_salt',root/'downloads/private/lo_replay_protocol27_prediction_salt']
flags=pd.read_parquet(root/'work/phaseB/seen_flags_CQ.parquet',columns=['window_id','split_name','phase_id','enrollment_id','seen_learner','seen_course'])
flags=flags[(flags.window_id=='W1')&(flags.split_name=='VALIDATION')&(flags.phase_id=='P1')].copy()
with tarfile.open(archive,'r:gz') as tar:
    member=next(m for m in tar.getmembers() if m.name.endswith('/predictions/validation_P1.parquet'))
    pred=pd.read_parquet(tar.extractfile(member))
assert not pred.enrollment_id_hash.duplicated().any()
sample=set(pred.enrollment_id_hash)
matched=[]; seen=set()
for sf in saltfiles:
    if not sf.is_file():continue
    salt=sf.read_bytes().decode('utf8').rstrip('\n')
    fingerprint=hashlib.sha256(salt.encode()).digest()
    if fingerprint in seen: continue
    seen.add(fingerprint)
    if all(hashlib.sha256(f'{salt}|{x}'.encode()).hexdigest() in sample for x in flags.enrollment_id.astype(str).head(100)):
        matched.append(sf)
if len(matched)!=1: raise ValueError(f'exactly one salt required; found {len(matched)}')
salt=matched[0].read_bytes().decode('utf8').rstrip('\n')
flags['hash']=flags.enrollment_id.astype(str).map(lambda v:hashlib.sha256(f'{salt}|{v}'.encode()).hexdigest())
assert not flags['hash'].duplicated().any()
joined=pred.merge(flags[['hash','seen_learner','seen_course']],left_on='enrollment_id_hash',right_on='hash',how='left',validate='one_to_one')
assert joined[['seen_learner','seen_course']].notna().all().all()
df=pd.read_parquet(root/'work/r3_verified_candidate_20261216_v3/meta_dataset_seed_level.parquet')
df=df[(df.task=='CQ')&(df.window_id=='W1')&(df.pipeline_id=='V0')&(df.model_name=='RNN')&(df.seed==43)&(df.eval_split=='VALIDATION')&(df.phase_id=='P1')]
rows=[]
for axis,value,column in [('ALL','ALL',None),('LEARNER','SEEN','seen_learner'),('LEARNER','UNSEEN','seen_learner'),('COURSE','SEEN','seen_course'),('COURSE','UNSEEN','seen_course')]:
    sub=joined if column is None else joined[joined[column].eq(1 if value=='SEEN' else 0)]
    y=sub.y_true.map({'c0':0,'c1':1,'c2':2}).to_numpy(); probs=sub[['prob_c0','prob_c1','prob_c2']].to_numpy()
    mat=confusion_matrix(y,probs.argmax(axis=1),labels=[0,1,2]); expected=df[(df.subgroup_axis==axis)&(df.subgroup_value==value)]
    assert len(expected)==1 and int(expected.n_eval_samples.iloc[0])==len(sub)
    cm=expected.confusion_matrix.iloc[0]
    nums=re.findall(r'(?<![a-zA-Z0-9_.])-?\d+(?:\.\d+)?',cm)
    assert len(nums)==9 and np.array_equal(mat,np.asarray(nums,dtype=int).reshape(3,3))
    try: auc=float(roc_auc_score(y,probs,multi_class='ovr',average='macro',labels=[0,1,2]))
    except ValueError: auc=None
    rows.append({'axis':axis,'value':value,'n':len(sub),'roc_auc_macro_ovr':auc,'confusion_matrix':mat.tolist()})
out=root/'work/seed_metrics_recovery_20261216/sample/roc_auc_sample.json'
out.write_text(json.dumps({'task':'CQ','window':'W1','pipeline':'V0','model':'RNN','seed':43,'phase':'P1','split':'VALIDATION','salt_matches':len(matched),'cohort_unmatched':0,'rows':rows},indent=2),encoding='utf8')
print('sample PASS',len(rows),'slices, salt match and cohort counts verified; sample metrics saved')
