"""Recompute all eight prediction files and five subgroups for a verified CQ RNN cell."""
from pathlib import Path
import argparse,hashlib,json,re,tarfile
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix,roc_auc_score

root=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('archive');ap.add_argument('window');ap.add_argument('pipeline');ap.add_argument('--model',required=True);ap.add_argument('--task',required=True,choices=['CQ','LO']);ap.add_argument('--seed',type=int,required=True);ap.add_argument('--out',required=True);args=ap.parse_args()
src=root/'work/r3_verified_candidate_20261216_v3/meta_dataset_seed_level.parquet'
df=pd.read_parquet(src)
df=df[(df.task==args.task)&(df.window_id==args.window)&(df.pipeline_id==args.pipeline)&(df.model_name==args.model)&(df.seed==args.seed)]
assert len(df)==40
flags=pd.read_parquet(root/f'work/phaseB/seen_flags_{args.task}.parquet',columns=['window_id','split_name','phase_id','enrollment_id','seen_learner','seen_course'])
flags=flags[flags.window_id==args.window]
paths=[root/'CQ/resuilt/private/.mantis_w2_rerun_20261215_salt',root/'CQ/resuilt/private/.vastai_cq_prediction_salt',root/'CQ/resuilt/private/.cq_matched_replay_prediction_salt',root/'downloads/private/cq_patchtst_prediction_salt',root/'downloads/private/lo_grid_prediction_salt',root/'downloads/private/lo_replay_protocol27_prediction_salt']
salts=[];seen=set()
for path in paths:
    if not path.is_file():continue
    s=path.read_bytes().decode('utf8').rstrip('\n');h=hashlib.sha256(s.encode()).digest()
    if h not in seen:salts.append(s);seen.add(h)
rows=[]
with tarfile.open(args.archive,'r:*') as tar:
    prefix=f'{args.task}/{args.window}/{args.pipeline}/{args.model}/seed={args.seed}/predictions/'
    members=[m for m in tar.getmembers() if ('/'+m.name.lstrip('./')).endswith(tuple('/'+prefix+x+'_'+p+'.parquet' for x in ('validation','test') for p in ('P1','P2','P3','P4')))]
    if not members and args.model=='PATCHTST':
        suffix=f'{args.window}/{args.pipeline}/{args.model}/seed={args.seed}/'
        manifests=[m for m in tar.getmembers() if ('/'+m.name.lstrip('./')).endswith('/'+suffix+'run_manifest.json')]
        if len(manifests)!=1:raise ValueError('one PATCHTST manifest required')
        record=json.load(tar.extractfile(manifests[0]))
        for key,value in [('task',args.task),('window_id',args.window),('pipeline_id',args.pipeline),('seed',args.seed),('model_name',args.model)]:
            if record.get(key)!=value:raise ValueError('PATCHTST manifest mismatch: '+key)
        base=manifests[0].name[:-len('run_manifest.json')]
        members=[m for m in tar.getmembers() if m.name.startswith(base+'predictions/') and re.search(r'/predictions/(validation|test)_P[1-4]\.parquet$',m.name)]
    if not members and args.model=='MANTIS_V2':
        bases=[f'runs/{args.window}/{args.pipeline}/']
        if args.task=='CQ' and args.window=='W2' and args.seed==42:bases.insert(0,f'{args.pipeline}/')
        manifest=next((m for m in tar.getmembers() if any(m.name.lstrip('./')==b+'run_manifest.json' for b in bases)),None)
        if manifest is None:raise ValueError('Mantis run manifest missing')
        base=next(b for b in bases if manifest.name.lstrip('./')==b+'run_manifest.json')
        record=json.load(tar.extractfile(manifest))
        for key,value in [('task',args.task),('window',args.window),('pipeline',args.pipeline),('seed',args.seed)]:
            if record.get(key)!=value:raise ValueError('Mantis manifest mismatch: '+key)
        members=[m for m in tar.getmembers() if m.name.lstrip('./').startswith(base+'predictions/') and re.search(r'/predictions/(validation|test)_P[1-4]\.parquet$',m.name)]
    if len(members)!=8:raise ValueError('expected eight distinct prediction members')
    for member in members:
        stem=Path(member.name).stem;split,phase=stem.split('_'); split=split.upper()
        pred=pd.read_parquet(tar.extractfile(member)); subset=flags[(flags.split_name==split)&(flags.phase_id==phase)].copy()
        if pred.enrollment_id_hash.duplicated().any():raise ValueError('duplicate prediction hash')
        ph=set(pred.enrollment_id_hash)
        matches=[s for s in salts if all(hashlib.sha256(f'{s}|{x}'.encode()).hexdigest() in ph for x in subset.enrollment_id.astype(str).head(100))]
        if len(matches)!=1:raise ValueError(f'salt matches {len(matches)} {split} {phase}')
        s=matches[0];subset['hash']=subset.enrollment_id.astype(str).map(lambda x:hashlib.sha256(f'{s}|{x}'.encode()).hexdigest())
        pred=pred.merge(subset[['hash','seen_learner','seen_course']],left_on='enrollment_id_hash',right_on='hash',how='left',validate='one_to_one')
        if pred[['seen_learner','seen_course']].isna().any().any():raise ValueError('unmatched cohort')
        for axis,value,column in [('ALL','ALL',None),('LEARNER','SEEN','seen_learner'),('LEARNER','UNSEEN','seen_learner'),('COURSE','SEEN','seen_course'),('COURSE','UNSEEN','seen_course')]:
            sub=pred if column is None else pred[pred[column].eq(1 if value=='SEEN' else 0)]
            y=sub.y_true.map({'c0':0,'c1':1,'c2':2}).to_numpy();p=sub[['prob_c0','prob_c1','prob_c2']].to_numpy()
            cm=confusion_matrix(y,p.argmax(axis=1),labels=[0,1,2]);ref=df[(df.eval_split==split)&(df.phase_id==phase)&(df.subgroup_axis==axis)&(df.subgroup_value==value)]
            if len(ref)!=1 or int(ref.n_eval_samples.iloc[0])!=len(sub):raise ValueError('cohort count mismatch')
            nums=re.findall(r'(?<![a-zA-Z0-9_.])-?\d+(?:\.\d+)?',ref.confusion_matrix.iloc[0])
            if len(nums)!=9 or not np.array_equal(cm,np.asarray(nums,dtype=int).reshape(3,3)):raise ValueError('confusion matrix mismatch')
            if len(np.unique(y))<3:
                auc=None;status='NOT_ESTIMABLE_MISSING_CLASS'
            else:
                try:
                    auc=float(roc_auc_score(y,p,multi_class='ovr',average='macro',labels=[0,1,2]))
                    if not np.isfinite(auc): raise ValueError('non-finite ROC-AUC')
                    status='OK'
                except ValueError:
                    auc=None;status='NOT_ESTIMABLE'
            rows.append({'task':args.task,'window_id':args.window,'pipeline_id':args.pipeline,'model_name':args.model,'seed':args.seed,'eval_split':split,'phase_id':phase,'subgroup_axis':axis,'subgroup_value':value,'n_eval_samples':len(sub),'roc_auc_macro_ovr':auc,'status':status})
if len(rows)!=40:raise ValueError('expected 40 slices')
out=Path(args.out);out.parent.mkdir(parents=True,exist_ok=True)
if out.exists():raise FileExistsError(out)
pd.DataFrame(rows).to_parquet(out,index=False)
print('PASS',args.window,args.pipeline,'40 slices',flush=True)
