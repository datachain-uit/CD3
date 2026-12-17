from pathlib import Path
import numpy as np
import pandas as pd

root=Path(__file__).resolve().parents[1]
old=pd.read_parquet(root/'work/r3_asm/deliv/release_r3/meta_dataset_seed_level.parquet').set_index('meta_obs_id').sort_index()
new=pd.read_parquet(root/'work/r3_verified_candidate_20261216_v2/meta_dataset_seed_level.parquet').set_index('meta_obs_id').sort_index()
assert old.index.equals(new.index) and list(old.columns)==list(new.columns)
mask=~((old.task=='CQ')&(old.window_id=='W2')&(old.seed==42)&(old.model_name=='MANTIS_V2'))
rows=[]
for c in old:
    a,b=old.loc[mask,c],new.loc[mask,c]
    if a.equals(b): continue
    if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
        x,y=pd.to_numeric(a,errors='coerce').to_numpy(float),pd.to_numeric(b,errors='coerce').to_numpy(float)
        null_mismatch=int((np.isnan(x)!=np.isnan(y)).sum())
        diff=np.abs(x-y)
        max_diff=float(np.nanmax(diff)) if np.isfinite(diff).any() else None
        over=int((diff>1e-9).sum())
        rows.append({'column':c,'kind':'numeric','null_mismatch':null_mismatch,'n_over_1e9':over,'max_abs_diff':max_diff})
    else:
        d=(a.fillna('<NULL>').astype(str)!=b.fillna('<NULL>').astype(str))
        rows.append({'column':c,'kind':'non_numeric','null_mismatch':None,'n_over_1e9':int(d.sum()),'max_abs_diff':None})
out=pd.DataFrame(rows)
out.to_csv(root/'work/r3_verified_candidate_20261216_v2/diff_outside_scope.csv',index=False)
print('outside_rows',int(mask.sum()),'columns_different',len(out),'material_columns',int(((out.n_over_1e9.fillna(0)>0)|(out.null_mismatch.fillna(0)>0)).sum()))
print(out[(out.n_over_1e9.fillna(0)>0)|(out.null_mismatch.fillna(0)>0)].head(25).to_string(index=False))
