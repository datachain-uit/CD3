"""Compare candidate to its immediate source and record frozen-input provenance."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
import pandas as pd
root=Path(__file__).resolve().parents[1];old=root/'work/r3_verified_candidate_20261216_v4';new=root/'work/meta_release_metric_recovery_20261216';out=root/'work/metric_release_provenance_20261217'
if out.exists():raise FileExistsError(out)
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
metric=('accuracy_','weighted_f1_','roc_auc_macro_ovr_','val_accuracy_','val_weighted_f1_','val_roc_auc_macro_ovr_')
result={};rows=[]
for name,key in [('seed_level','meta_obs_id'),('seed_agg','meta_obs_id_agg')]:
    path=f'meta_dataset_{name}.parquet';a=pd.read_parquet(old/path);b=pd.read_parquet(new/path)
    if list(a.columns)!=list(b.columns) or len(a)!=len(b):raise ValueError('schema or row count mismatch '+name)
    a=a.set_index(key).sort_index();b=b.set_index(key).sort_index()
    if a.index.has_duplicates or not a.index.equals(b.index):raise ValueError('key mismatch '+name)
    changed=[];unexpected=[]
    for col in a.columns:
        x,y=a[col],b[col]
        if x.equals(y):continue
        allowed=col.startswith(metric) or (name=='seed_level' and col=='null_reason_map')
        rec={'table':name,'column':col,'allowed_metric_or_reason':allowed}
        if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
            same=x.eq(y)|(x.isna()&y.isna());rec['changed_rows']=int((~same).sum())
            delta=(x-y).abs();rec['max_numeric_abs_diff']=float(delta.max()) if delta.notna().any() else None
        else:rec['changed_rows']=None;rec['max_numeric_abs_diff']=None
        changed.append(col);rows.append(rec)
        if not allowed:unexpected.append(col)
    result[name]={'rows':len(a),'columns':len(a.columns)+1,'changed_columns':len(changed),'unexpected_columns':unexpected,'source_sha256':sha(old/path),'candidate_sha256':sha(new/path)}
    if unexpected:raise ValueError('unexpected changes '+str(unexpected))
out.mkdir(parents=True)
pd.DataFrame(rows).to_csv(out/'changed_columns.csv',index=False,encoding='utf-8-sig')
support=root/'work/r3_deliver/D_tra_loi_20261214/diff_r2_r3_FINAL_summary.json'
sources=[support,new/'meta_release_manifest.json',new/'phaseC_frozen_configurations_metric_recovery.json',new/'qa17/summary.json',new/'subgroup_qa.json',root/'work/seed_metrics_recovery_20261216/all_seeds_metric_evidence/summary.json']
report={'created_at_utc':datetime.now(timezone.utc).isoformat(),'status':'PASS_WITH_SCOPE','tables':result,'prior_r2_to_r3_audit':{'path':str(support.relative_to(root)),'sha256':sha(support),'content':json.loads(support.read_text(encoding='utf8'))},'support_files':[{'path':str(p.relative_to(root)),'sha256':sha(p)} for p in sources], 'note':'Changes are limited to recovered metric columns and their NULL reasons; does not establish external review acceptance.'}
(out/'provenance.json').write_text(json.dumps(report,indent=2,default=str),encoding='utf8')
(out/'README.md').write_text('# Đối chiếu provenance release bổ sung độ đo\n\nSo sánh từng cột theo khóa giữa bản sửa Mantis W2 và release ứng viên bổ sung accuracy, weighted F1, ROC-AUC. File `changed_columns.csv` liệt kê các cột thay đổi. Chỉ các cột ba độ đo, validation tương ứng và `null_reason_map` được phép đổi. Bảng so r2–r3 đã có được dẫn lại bằng hash, không coi phép đối chiếu đó là kiểm nghiệm thu release mới.\n',encoding='utf8')
(out/'SHA256SUMS.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(out.iterdir()) if p.is_file() and p.name!='SHA256SUMS.txt'),encoding='utf8')
print(json.dumps(result,indent=2))
