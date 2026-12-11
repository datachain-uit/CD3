"""CQ_ONLY_LABEL_PROXIES input: main-grid V0 input + the 38 extra columns (19 proxy columns and their missing__ masks)
from the S1 V0 re-run that kept them. Rows are joined in file order after checking the id-code columns row by row."""
import pandas as pd, numpy as np, json, hashlib, shutil
from pathlib import Path
out=Path('/root/olp/CQ'); rep=[]
for W in ('W1','W2','W3'):
    for s in ('train','validation','test_P1','test_P2','test_P3','test_P4'):
        sub='train' if s=='train' else 'evaluation'
        G=pd.read_parquet(f'/root/data/CQ/{sub}/{W}/V0/{s}.parquet'); X=pd.read_parquet(f'/root/s1out/proxies/{W}/{s}.parquet')
        ids=[c for c in G.columns if c.endswith('_id_code')]
        assert len(G)==len(X) and all((G[c].values==X[c].values).all() for c in ids)
        extra=[c for c in X.columns if c not in G.columns]
        assert len(extra)==38, extra
        R=pd.concat([G, X[extra]], axis=1)
        p=out/sub/W/'V0'/f'{s}.parquet'; p.parent.mkdir(parents=True, exist_ok=True); R.to_parquet(p, index=False)
        rep.append({'window':W,'split':s,'rows':len(R),'columns':R.shape[1],'extra_columns':';'.join(extra),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
shutil.copy('/root/data/CQ/download_manifest.json', out/'download_manifest.json')
pd.DataFrame(rep).to_csv('/root/s1cmp/olp_input_files.csv', index=False)
print('OK', len(rep))
