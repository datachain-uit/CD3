"""Recover CQ Mantis W1/W3 seed42 AUC from the locked facts source inventory."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,re,shutil,subprocess,sys,tarfile
root=Path(__file__).resolve().parents[1];out=root/'work/seed_metrics_recovery_20261216/cq_mantis_w1w3_seed42';out.mkdir(parents=True,exist_ok=True)
drive='1GWiedVROrxp8jvGbd0xmvVmWriZUkpOn'
inv=json.loads((root/'CQ/resuilt/cq_mantis_v2_v0_v16_full_facts_20261109_r3/source_inventory.json').read_text(encoding='utf8'))['archives']
assert len(inv)==38
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
def log(s):
    with (out/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
def digest(path,name):
    h=hashlib.new(name)
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
log('START CQ Mantis seed42 W1/W3; source inventory 38 archives')
for idx,rec in enumerate(inv):
    marker=out/f'archive_{idx:02d}.json'
    if marker.exists():continue
    path=rec['drive_path'].replace('CQ/L1_runs/S3_model/staging_incoming/','CQ/L1_runs/S3_model/seed=42/primary/family=MANTIS_V2/',1)
    if path==rec['drive_path']:raise ValueError('unknown inventory path')
    if shutil.disk_usage(root).free<rec['bytes']+3*1024**3:raise RuntimeError('insufficient disk')
    tmp=out/f'archive_{idx:02d}.download.tar.gz';log('FETCH '+path)
    try:
        subprocess.run(['rclone','copyto','gdrive:'+path,str(tmp),'--drive-root-folder-id',drive,'--checksum'],check=True)
        if digest(tmp,'md5')!=rec['drive_md5'] or digest(tmp,'sha256')!=rec['sha256']:raise ValueError('inventory hash mismatch')
        with tarfile.open(tmp,'r:*') as tar:
            cells=sorted(set((m.group(1),m.group(2)) for x in tar.getmembers() if (m:=re.search(r'(?:^|/)runs/(W[13])/(V(?:[0-9]|1[0-6]))/predictions/(?:validation|test)_P[1-4]\.parquet$',x.name))))
        for w,v in cells:
            result=out/f'{w}_{v}.parquet';receipt=out/f'{w}_{v}.json'
            if result.exists() or receipt.exists():raise ValueError('duplicate cell '+w+' '+v)
            subprocess.run([sys.executable,str(root/'tools/roc_auc_seed42_cell_20261216.py'),str(tmp),w,v,'--model','MANTIS_V2','--task','CQ','--seed','42','--out',str(result)],cwd=root,env=env,check=True)
            receipt.write_text(json.dumps({'archive':path,'source_sha256':rec['sha256'],'result_sha256':digest(result,'sha256'),'slices':40},indent=2),encoding='utf8');log('PASS '+w+' '+v)
        marker.write_text(json.dumps({'archive':path,'cells':cells,'source_sha256':rec['sha256']},indent=2),encoding='utf8');tmp.unlink();log('ARCHIVE VERIFIED '+str(idx))
    except Exception as e:log('ERROR '+path+' '+repr(e)+' retained archive');raise
if len(list(out.glob('W*_V*.parquet')))!=34:raise RuntimeError('expected 34 cells')
log('COMPLETE CQ Mantis W1/W3 seed42 34 cells')
