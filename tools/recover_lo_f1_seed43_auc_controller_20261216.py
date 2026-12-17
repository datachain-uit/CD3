"""Resume-safe CQ F1 seed 43 ROC-AUC recovery from checksum-verified Drive archives."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,shutil,subprocess,sys,time
root=Path(__file__).resolve().parents[1]
out=root/'work/seed_metrics_recovery_20261216/lo_f1_seed43'
out.mkdir(parents=True,exist_ok=True)
drive='1GWiedVROrxp8jvGbd0xmvVmWriZUkpOn'
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
def log(msg):
    with (out/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+msg+'\n')
def hash_file(p):
    h=hashlib.md5()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
log('START scope=LO F1 seed43 only; 204 cells; fail-closed on missing/mismatched archive')
for model in ('RNN','LSTM','GRU','BILSTM'):
 for window in ('W1','W2','W3'):
  for i in range(17):
   version=f'V{i}';name=f'{model}_{window}_{version}';result=out/(name+'.parquet');receipt=out/(name+'.json')
   if result.exists() and receipt.exists():continue
   if result.exists() or receipt.exists():raise RuntimeError('partial existing result '+name)
   if shutil.disk_usage(root).free<3*1024**3:raise RuntimeError('less than 3 GiB free; stopped without deleting anything')
   remote=f'gdrive:LO/L1_runs/S3_model/seed=43/primary/family=F1_RECURRENT/f1_recurrent_seed43_20261110/{model}/{window}/{version}/{model}_{window}_{version}.tar.gz'
   temp=out/(name+'.download.tar.gz');log('FETCH '+name)
   try:
    md=subprocess.run(['rclone','md5sum',remote,'--drive-root-folder-id',drive],capture_output=True,text=True,check=True).stdout.strip().split()[0]
    if len(md)!=32:raise ValueError('missing Drive MD5')
    subprocess.run(['rclone','copyto',remote,str(temp),'--drive-root-folder-id',drive,'--checksum'],check=True)
    actual=hash_file(temp)
    if actual.lower()!=md.lower():raise ValueError('archive MD5 mismatch')
    cmd=[sys.executable,str(root/'tools/roc_auc_cell_generic_20261216.py'),str(temp),window,version,'--model',model,'--task','LO','--seed','43','--out',str(result)]
    subprocess.run(cmd,cwd=root,env=env,check=True)
    receipt.write_text(json.dumps({'task':'LO','seed':43,'model':model,'window':window,'pipeline':version,'remote':remote,'drive_md5':md,'download_md5':actual,'result_sha256':hashlib.sha256(result.read_bytes()).hexdigest(),'slices':40},indent=2),encoding='utf8')
    temp.unlink()
    log('PASS '+name+' prediction and cohort validated; local download removed after receipt')
   except Exception as exc:
    log('ERROR '+name+' '+repr(exc)+'; retained download and stopped')
    raise
log('COMPLETE LO F1 seed43 204 cells; remaining tasks and seeds are not included')
