"""Package existing QA17 outputs for the metric-recovery candidate."""
from pathlib import Path
import hashlib,json
import pandas as pd
root=Path(__file__).resolve().parents[1]
release=root/'work/meta_release_metric_recovery_20261216'
qa=release/'qa17';out=release/'qa17_delivery_20261217'
if out.exists():raise FileExistsError(out)
summary=json.loads((qa/'summary.json').read_text(encoding='utf8'))
a=pd.read_csv(qa/'qa17_seed_level.csv');b=pd.read_csv(qa/'qa17_seed_agg.csv')
assert len(a)==561 and len(b)==1797
combined=pd.concat([a,b],ignore_index=True)
assert not combined.duplicated(['table','column_name']).any()
assert set(combined.status)<=set(['PASS','NOT_CHECKABLE'])
assert all(x['status']=='PASS' for x in summary['checks']['cost_cross_checks'])
out.mkdir(parents=True)
combined.to_csv(out/'qa17_unit_table.csv',index=False,encoding='utf-8-sig')
counts=combined.groupby(['table','status']).size().to_dict()
report={'status':'PARTIAL','reason':'All nonempty columns and cost checks passed; all-null columns remain NOT_CHECKABLE.',
        'rows':len(combined),'status_counts':{f'{k[0]}:{k[1]}':int(v) for k,v in counts.items()},
        'cost_checks':summary['checks']['cost_cross_checks'],'source_sha256':summary['source_sha256']}
(out/'qa17_outcome.json').write_text(json.dumps(report,indent=2),encoding='utf8')
(out/'README.md').write_text('# QA17 – meta-release ứng viên bổ sung độ đo\n\nBảng `qa17_unit_table.csv` gồm 561 cột mức seed và 1.797 cột tổng hợp. Các cột có dữ liệu và kiểm tra chi phí đều đạt. Cột toàn NULL giữ NOT_CHECKABLE; vì vậy kết quả tổng thể ghi PARTIAL, không gán PASS cho cột không kiểm được. Gói chỉ là bằng chứng local, chưa xác nhận bàn giao hoặc nghiệm thu.\n',encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
(out/'SHA256SUMS.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(out.iterdir()) if p.is_file() and p.name!='SHA256SUMS.txt'),encoding='utf8')
print(json.dumps(report['status_counts'],indent=2))
