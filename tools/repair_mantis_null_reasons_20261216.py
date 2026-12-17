"""Restore historical NULL-reason entries only where the repaired value remains NULL."""
from pathlib import Path
import hashlib,json
import pandas as pd
root=Path(__file__).resolve().parents[1]
old=root/'work/r3_asm/deliv/release_r3/meta_dataset_seed_level.parquet'
src=root/'work/r3_verified_candidate_20261216_v3';out=root/'work/r3_verified_candidate_20261216_v4'
if out.exists():raise FileExistsError(out)
a=pd.read_parquet(old);b=pd.read_parquet(src/'meta_dataset_seed_level.parquet')
scope=(b.task=='CQ')&(b.window_id=='W2')&(b.model_name=='MANTIS_V2')&(b.seed==42)
assert scope.sum()==680 and a.meta_obs_id.equals(b.meta_obs_id)
restored={};new=[]
for idx in b.index[scope]:
    prev=json.loads(a.at[idx,'null_reason_map']);cur=json.loads(b.at[idx,'null_reason_map'])
    for k,v in prev.items():
        if k in b and k not in cur and pd.isna(b.at[idx,k]):
            cur[k]=v;restored[k]=restored.get(k,0)+1
    new.append(json.dumps(cur,sort_keys=True))
b.loc[scope,'null_reason_map']=new
out.mkdir(parents=True)
b.to_parquet(out/'meta_dataset_seed_level.parquet',index=False)
(out/'meta_dataset_seed_agg.parquet').write_bytes((src/'meta_dataset_seed_agg.parquet').read_bytes())
report={'scope':'CQ Mantis seed42 W2','rows':int(scope.sum()),'restored_reason_names':len(restored),'restored_reason_counts':restored,'seed_agg_identical':hashlib.sha256((out/'meta_dataset_seed_agg.parquet').read_bytes()).hexdigest()==hashlib.sha256((src/'meta_dataset_seed_agg.parquet').read_bytes()).hexdigest(),'seed_level_sha256':hashlib.sha256((out/'meta_dataset_seed_level.parquet').read_bytes()).hexdigest(),'seed_agg_sha256':hashlib.sha256((out/'meta_dataset_seed_agg.parquet').read_bytes()).hexdigest()}
assert report['seed_agg_identical']
(out/'null_reasons_repair.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print('reason names restored',len(restored),'seed agg identical',report['seed_agg_identical'])
