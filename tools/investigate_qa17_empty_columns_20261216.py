"""Explain all-null QA17 columns without altering the candidate release."""
from collections import Counter
from pathlib import Path
import json
import pandas as pd

root=Path(__file__).resolve().parents[1]
release=root/'work/r3_verified_candidate_20261216_v3'
out=root/'work/qa17_empty_columns_investigation_20261216'
out.mkdir(parents=True,exist_ok=True)
result={}
for level in ('seed_level','seed_agg'):
    frame=pd.read_parquet(release/f'meta_dataset_{level}.parquet')
    audit=pd.read_csv(release/'qa17'/f'qa17_{level}.csv')
    names=audit.loc[audit.status.eq('NOT_CHECKABLE'),'column_name'].tolist()
    records=[]
    maps=(frame['null_reason_map'].map(lambda x: json.loads(x) if isinstance(x,str) and x else {})
          if 'null_reason_map' in frame else pd.Series([{}]*len(frame),index=frame.index))
    for col in names:
        assert frame[col].notna().sum()==0
        rec={'table':level,'column':col,'n_rows':len(frame),'nonnull':0,
             'map_reason_counts':dict(Counter(m.get(col,'NO_ENTRY') for m in maps))}
        if col.endswith('_reason'):
            base=col[:-7]
            rec['group']='reason field'
            rec['base_column']=base
            rec['base_nonnull']=int(frame[base].notna().sum()) if base in frame else None
            rec['base_null']=int(frame[base].isna().sum()) if base in frame else None
            rec['base_null_reason_counts']=dict(Counter(m.get(base,'NO_ENTRY') for m in maps)) if base in frame else {}
        elif col=='run_id_ref' or col.startswith('acctempo_m3_ref') or col.startswith('acctempo_m3_delta_ref'):
            rec['group']='reference'
        elif col.endswith('_sd'):
            rec['group']='seed standard deviation'
            base=col[:-3]
            rec['base_column']=base
            rec['seed_level_nonnull']=int(seed_frame[base].notna().sum()) if base in seed_frame else None
            if base in seed_frame:
                rec['seed_level_nonnull_by_seed']={str(k):int(v) for k,v in seed_frame.groupby('seed',dropna=False)[base].count().items()}
        else: rec['group']='other'
        records.append(rec)
    if level=='seed_level': seed_frame=frame
    result[level]={'n_columns':len(names),'group_counts':dict(Counter(x['group'] for x in records)),'columns':records}
(out/'investigation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
flat=[]
for level in result.values():
    for r in level['columns']:
        flat.append({k:json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,dict) else v for k,v in r.items()})
pd.DataFrame(flat).to_csv(out/'investigation.csv',index=False,encoding='utf-8-sig')
print(json.dumps({k:{'n_columns':v['n_columns'],'group_counts':v['group_counts']} for k,v in result.items()},indent=2))
