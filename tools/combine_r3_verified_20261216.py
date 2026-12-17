"""Combine already validated CQ child with unchanged LO, in a new folder."""
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd
import sys

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'tmp/metamodel_handoff_20261121'))
from metamodel import assemble as A

prior=root/'work/r3_asm/deliv/release_r3'
build=root/'work/r3_verified_candidate_20261215'
child=build/'CQ_3seed'
out=root/'work/r3_verified_candidate_20261216_v2'
if out.exists(): raise FileExistsError(out)
manifest=json.loads((child/'meta_release_manifest.json').read_text(encoding='utf8'))
assert manifest['subgroup_report']['ok'] and all(v==1.0 for v in manifest['qa_pass_rates'].values())
out.mkdir(parents=True)
report={'CQ_child_qa':manifest['qa_pass_rates'],'CQ_subgroup_ok':manifest['subgroup_report']['ok'],'tables':{}}
for name in ('meta_dataset_seed_level','meta_dataset_seed_agg'):
    base=pd.read_parquet(prior/f'{name}.parquet')
    cq=pd.read_parquet(child/f'{name}.parquet')
    lo=base[base.task=='LO'].copy()
    assert len(cq)==len(lo) and set(cq.columns).issubset(set(lo.columns))
    missing=[c for c in base.columns if c not in cq.columns]
    if any(base.loc[base.task=='CQ',c].notna().any() for c in missing):
        raise ValueError('CQ columns unexpectedly missing values: '+str(missing))
    frame=pd.concat([cq.reindex(columns=base.columns),lo],ignore_index=True)
    for col in frame.columns:
        if frame[col].dtype == object:
            frame[col]=frame[col].map(lambda v:json.dumps(v.tolist() if isinstance(v,np.ndarray) else v) if isinstance(v,(np.ndarray,list,tuple)) else v)
    path=out/f'{name}.parquet'
    frame.to_parquet(path,index=False)
    reread=pd.read_parquet(path)
    assert list(reread.columns)==list(base.columns) and len(reread)==len(base)
    report['tables'][name]={'rows':len(reread),'columns':len(reread.columns),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    if name.endswith('seed_level'):
        flags=[x for x in reread if x.startswith('qa_')]
        report['combined_qa']={c:{str(k):int(v) for k,v in reread[c].value_counts(dropna=False).items()} for c in flags}
        for c in flags:
            if not reread[c].fillna(False).all(): raise ValueError(f'Combined QA flag fails: {c}')
        subgroup=A.subgroup_report(reread)
        report['combined_subgroup_ok']=subgroup['ok']
        report['combined_subgroup_violations']=subgroup['violations']
        if not subgroup['ok']: raise ValueError('Combined subgroup report failed')
(out/'assembly_report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps(report,indent=2))
