"""Recover CQ Mantis seed43 ROC-AUC from verified per-cell result archives."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,re,shutil,subprocess,sys
task=sys.argv[1].upper()
if task not in ('CQ','LO'):raise ValueError('task must be CQ or LO')
root=Path(__file__).resolve().parents[1];out=root/f'work/seed_metrics_recovery_20261216/{task.lower()}_mantis_seed44';out.mkdir(parents=True,exist_ok=True)
drive='1GWiedVROrxp8jvGbd0xmvVmWriZUkpOn';date='20261116' if task=='CQ' else '20261118'
remote=f'gdrive:{task}/L1_runs/S3_model/seed=44/primary/family=MANTIS_V2/mantis_v2_seed44_exploratory_{date}'
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
def log(s):
    with (out/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
def md5file(path):
    h=hashlib.md5()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
listing=json.loads(subprocess.run(['rclone','lsjson',remote,'--drive-root-folder-id',drive,'-R','--files-only','--hash'],capture_output=True,text=True,check=True).stdout)
found={}
for item in listing:
    m=re.fullmatch(r'host[^/]+/mantis_'+task.lower()+r'44_(V(?:[0-9]|1[0-6]))_(W[123])_\d+_results\.tar\.gz',item['Path'])
    if m:
        key=(m.group(2),m.group(1))
        if key in found:raise ValueError('multiple matching archives '+str(key))
        found[key]=item
if len(found)!=51:raise ValueError(f'expected 51 unique source cells, found {len(found)}')
log(f'START scope={task} Mantis seed44; 51 verified source paths')
for (w,v),item in sorted(found.items()):
    name=f'{w}_{v}';result=out/(name+'.parquet');receipt=out/(name+'.json')
    if result.exists() and receipt.exists():continue
    if result.exists() or receipt.exists():raise RuntimeError('partial existing result '+name)
    if shutil.disk_usage(root).free<item['Size']+3*1024**3:raise RuntimeError('insufficient disk')
    tmp=out/(name+'.download.tar.gz');log('FETCH '+name)
    try:
        expected=item.get('Hashes',{}).get('md5')
        if not expected:raise ValueError('missing Drive MD5')
        subprocess.run(['rclone','copyto',remote+'/'+item['Path'],str(tmp),'--drive-root-folder-id',drive,'--checksum'],check=True)
        if md5file(tmp).lower()!=expected.lower():raise ValueError('archive MD5 mismatch')
        subprocess.run([sys.executable,str(root/'tools/roc_auc_cell_generic_20261216.py'),str(tmp),w,v,'--model','MANTIS_V2','--task',task,'--seed','44','--out',str(result)],cwd=root,env=env,check=True)
        receipt.write_text(json.dumps({'task':task,'seed':44,'model':'MANTIS_V2','window':w,'pipeline':v,'remote':item['Path'],'drive_md5':expected,'result_sha256':hashlib.sha256(result.read_bytes()).hexdigest(),'slices':40},indent=2),encoding='utf8')
        tmp.unlink();log('PASS '+name)
    except Exception as e:log('ERROR '+name+' '+repr(e)+' retained download; stopped');raise
log(f'COMPLETE {task} Mantis seed44 51 cells; other task/seeds/families not included')
