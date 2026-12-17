"""Record factual completion and QA evidence for the ten meta configurations."""
from pathlib import Path
import hashlib, json
from datetime import datetime, timezone
import pandas as pd
root=Path(__file__).resolve().parents[1]
base=root/'work/meta_runs_metric_recovery_20261216'
out=root/'work/meta_metric_runs_qa_20261217'
out.mkdir(exist_ok=True)
spec=json.loads((base/'frozen_configurations.json').read_text(encoding='utf8'))
rows=[]; controls=[]
for run in spec['runs']:
    name=run['name']; d=base/name
    required=['mm_run_registry','mm_negative_control','mm_fold_composition','mm_metrics','mm_predictions','mm_split_manifest']
    missing=[n for n in required if not (d/(n+'.parquet')).is_file()]
    row={'configuration':name,'missing':','.join(missing),'expected_digest':run['mm_config_sha256']}
    if not missing:
        registry=pd.read_parquet(d/'mm_run_registry.parquet'); control=pd.read_parquet(d/'mm_negative_control.parquet'); folds=pd.read_parquet(d/'mm_fold_composition.parquet')
        digest=(d/'mm_config_sha256.txt').read_text().strip()
        row.update(config_digest=digest,digest_match=digest==run['mm_config_sha256'],registry_rows=len(registry),statuses=json.dumps(registry.status.value_counts(dropna=False).to_dict(),default=str),protocols=','.join(sorted(registry.protocol.dropna().astype(str).unique())),folds=len(folds),negative_control_rows=len(control),mq08_pass=int(control.MQ08_pass.fillna(False).astype(bool).sum()),mq08_total=len(control),sha_registry=hashlib.sha256((d/'mm_run_registry.parquet').read_bytes()).hexdigest())
        control.insert(0,'configuration',name);controls.append(control)
    rows.append(row)
summary=pd.DataFrame(rows);summary.to_csv(out/'configuration_checks.csv',index=False,encoding='utf-8-sig')
if controls: pd.concat(controls,ignore_index=True).to_csv(out/'registered_negative_controls.csv',index=False,encoding='utf-8-sig')
(out/'README.md').write_text('# Kiểm tra kết quả meta-model\n\nĐối chiếu file cần thiết, digest cấu hình, registry, fold và MQ08 đã đăng ký. Đây là kiểm kê sơ bộ; không thay thế QA toàn diện hoặc phép đối chứng năm hoán vị bổ sung.\n',encoding='utf8')
print(summary.to_string(index=False))
