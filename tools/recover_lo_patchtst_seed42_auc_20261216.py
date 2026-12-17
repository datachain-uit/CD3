"""Recover LO PatchTST seed42 V1-V16 AUC using locked source archive inventory."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,re,shutil,subprocess,sys,tarfile
root=Path(__file__).resolve().parents[1];out=root/'work/seed_metrics_recovery_20261216/lo_patchtst_seed42';out.mkdir(parents=True,exist_ok=True)
drive='1GWiedVROrxp8jvGbd0xmvVmWriZUkpOn';inv=json.loads((root/'LO/resuilt/lo_patchtst_v0_v16_full_facts_20261109_r2/source_inventory.json').read_text(encoding='utf8'))['archives']
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
def log(s):
    with (out/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
def digest(path,name):
    h=hashlib.new(name)
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
log(f'START LO PatchTST seed42 V1-V16 inventory={len(inv)}')
for i,rec in enumerate(inv):
    marker=out/f'archive_{i:02d}.json'
    if marker.exists():continue
    path=rec['drive_path'].replace('LO/L1_runs/S3_model/staging_incoming/','LO/L1_runs/S3_model/seed=42/primary/family=PATCHTST/',1)
    if path==rec['drive_path']:raise ValueError('unknown inventory path')
    if shutil.disk_usage(root).free<rec['bytes']+3*1024**3:raise RuntimeError('insufficient disk')
    tmp=out/f'archive_{i:02d}.download.tar.gz';log('FETCH '+path)
    try:
        subprocess.run(['rclone','copyto','gdrive:'+path,str(tmp),'--drive-root-folder-id',drive,'--checksum'],check=True)
        if digest(tmp,'md5')!=rec['drive_md5'] or digest(tmp,'sha256')!=rec['sha256']:raise ValueError('inventory hash mismatch')
        pat=re.compile(r'(?:^|/)(?:LO/)?(W[123])/(V(?:[1-9]|1[0-6]))/PATCHTST/seed=42/predictions/(validation|test)_(P[1-4])\.parquet$')
        members={}
        with tarfile.open(tmp,'r:*') as tar:
            for entry in tar.getmembers():
                m=pat.search(entry.name.lstrip('./'))
                if not m or not entry.isfile():continue
                w,v,split,phase=m.groups();h=hashlib.sha256();f=tar.extractfile(entry)
                for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
                key=(w,v);s=split+'_'+phase
                if s in members.setdefault(key,{}):raise ValueError('duplicate prediction member')
                members[key][s]=h.hexdigest()
        if not members:raise ValueError('archive contains no eligible predictions')
        for (w,v),hashes in sorted(members.items()):
            if len(hashes)!=8:raise ValueError('incomplete run '+w+' '+v)
            result=out/f'{w}_{v}.parquet';receipt=out/f'{w}_{v}.json'
            if result.exists() != receipt.exists():raise ValueError('partial result '+w+' '+v)
            if receipt.exists():
                if json.loads(receipt.read_text(encoding='utf8'))['prediction_sha256']!=hashes:raise ValueError('conflicting source predictions '+w+' '+v)
                continue
            subprocess.run([sys.executable,str(root/'tools/roc_auc_seed42_cell_20261216.py'),str(tmp),w,v,'--model','PATCHTST','--task','LO','--seed','42','--out',str(result)],cwd=root,env=env,check=True)
            receipt.write_text(json.dumps({'archive':path,'archive_sha256':rec['sha256'],'prediction_sha256':hashes,'result_sha256':digest(result,'sha256'),'slices':40},indent=2),encoding='utf8');log('PASS '+w+' '+v)
        marker.write_text(json.dumps({'archive':path,'cells':[list(k) for k in members]},indent=2),encoding='utf8');tmp.unlink();log('ARCHIVE VERIFIED '+str(i))
    except Exception as e:log('ERROR '+path+' '+repr(e)+' retained archive');raise
count=len([p for p in out.glob('W*_V*.parquet') if not p.stem.endswith('_V0')])
if count!=48:raise ValueError(f'expected 48 V1-V16 cells, found {count}')
log('COMPLETE LO PatchTST seed42 V1-V16 48 cells; V0 handled separately')
