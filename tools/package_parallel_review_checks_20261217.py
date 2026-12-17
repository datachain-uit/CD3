"""Build compact review package without sample-level predictions."""
from pathlib import Path
import hashlib,json,shutil
root=Path(__file__).resolve().parents[1]
out=root/'work/review_parallel_checks_delivery_20261217'
if out.exists():raise FileExistsError(out)
out.mkdir(parents=True)
groups={
    'B9_mantis_w2':'work/b9_mantis_w2_metric_recovery_20261217',
    'provenance':'work/metric_release_provenance_20261217',
    'QA17':'work/meta_release_metric_recovery_20261216/qa17_delivery_20261217',
}
for name,src in groups.items():shutil.copytree(root/src,out/name)
shutil.copy2(root/'work/review_parallel_checks_20261217/BAO_CAO_KIEM_TRA.md',out/'BAO_CAO_KIEM_TRA.md')
shutil.copy2(root/'work/seed_metrics_recovery_20261216/audit_interim.json',out/'auc_receipt_audit.json')
scripts=out/'scripts';scripts.mkdir()
for p in ['work/b9/out/r3b_temperature_check.py','tools/package_b9_mantis_w2_metric_recovery_20261217.py','tools/audit_metric_release_provenance_20261217.py','tools/audit_auc_recovered_20261216.py','tools/package_qa17_metric_release_20261217.py']:
    shutil.copy2(root/p,scripts/Path(p).name)
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
files=sorted(p for p in out.rglob('*') if p.is_file())
(out/'SHA256SUMS.txt').write_text(''.join(f'{sha(p)}  {p.relative_to(out).as_posix()}\n' for p in files),encoding='utf8')
for p in files:
    if not p.is_file():raise ValueError('missing packaged file')
print('files',len(files),'bytes',sum(p.stat().st_size for p in files),'manifest_entries',len(files))
