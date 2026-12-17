"""Audit completed per-cell AUC artifacts and receipts without changing them."""
from pathlib import Path
from collections import Counter
import hashlib,json
import numpy as np
import pandas as pd
root=Path(__file__).resolve().parents[1]/'work/seed_metrics_recovery_20261216'
names=['cq_f1_seed43','cq_f1_seed44','lo_f1_seed43','lo_f1_seed44','cq_mantis_seed43','lo_mantis_seed43','cq_mantis_seed44','lo_mantis_seed44','cq_patchtst_seed43','lo_patchtst_seed43','cq_patchtst_seed44','lo_patchtst_seed44','cq_mantis_w2_seed42','cq_mantis_w1w3_seed42','lo_mantis_seed42','cq_patchtst_seed42','lo_patchtst_seed42']
report={}
for name in names:
    folder=root/name;files=list(folder.glob('*.parquet'));count=Counter();bad=[]
    for path in files:
        receipt=path.with_suffix('.json')
        if not receipt.exists():count['pending_receipt']+=1;continue
        rec=json.loads(receipt.read_text(encoding='utf8'))
        if hashlib.sha256(path.read_bytes()).hexdigest()!=rec.get('result_sha256'):bad.append([path.name,'sha256 mismatch']);continue
        d=pd.read_parquet(path); cols=['eval_split','phase_id','subgroup_axis','subgroup_value']
        if len(d)!=40 or d.duplicated(cols).any():bad.append([path.name,'slice key/count']);continue
        ok=d.status.eq('OK');v=pd.to_numeric(d.roc_auc_macro_ovr,errors='coerce')
        if (ok & (v.isna() | ~v.between(0,1))).any() or ((~ok) & v.notna()).any():bad.append([path.name,'status/value mismatch']);continue
        count.update(d.status.value_counts(dropna=False).to_dict());count['valid_cells']+=1
    report[name]={'files':len(files),'validated_cells':int(count.pop('valid_cells',0)),'slice_status_counts':dict(count),'problems':bad}
(root/'audit_interim.json').write_text(json.dumps(report,indent=2),encoding='utf8')
for n,x in report.items():print(n,x['validated_cells'],'/',x['files'],'problems',len(x['problems']))
if any(v['problems'] for v in report.values()):raise SystemExit(1)
