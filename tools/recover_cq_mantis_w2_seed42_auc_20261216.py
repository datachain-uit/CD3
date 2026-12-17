"""Recover CQ Mantis W2 seed42 AUC from locally verified rerun archives."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,subprocess,sys
root=Path(__file__).resolve().parents[1];out=root/'work/seed_metrics_recovery_20261216/cq_mantis_w2_seed42';out.mkdir(parents=True,exist_ok=True)
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
def log(s):
    with (out/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
log('START CQ Mantis W2 seed42 from 17 local rerun archives')
for i in range(17):
    v=f'V{i}';source=root/f'work/mantis_w2_rerun/mantis_cq_W2_{v}_seed42_rerun.tar.gz';result=out/(v+'.parquet');receipt=out/(v+'.json')
    if result.exists() and receipt.exists():continue
    if result.exists() or receipt.exists():raise ValueError('partial result '+v)
    log('START '+v)
    try:
        subprocess.run([sys.executable,str(root/'tools/roc_auc_seed42_cell_20261216.py'),str(source),'W2',v,'--model','MANTIS_V2','--task','CQ','--seed','42','--out',str(result)],cwd=root,env=env,check=True)
        receipt.write_text(json.dumps({'source':str(source.relative_to(root)),'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'result_sha256':hashlib.sha256(result.read_bytes()).hexdigest(),'slices':40},indent=2),encoding='utf8')
        log('PASS '+v)
    except Exception as e:log('ERROR '+v+' '+repr(e));raise
log('COMPLETE CQ Mantis W2 seed42 17 cells')
