"""Recover CQ PatchTST V1-V16 seed42 from SHA-256-locked inventory archives."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,re,shutil,subprocess,sys,tarfile
root=Path(__file__).resolve().parents[1];out=root/'work/seed_metrics_recovery_20261216/cq_patchtst_seed42';out.mkdir(parents=True,exist_ok=True)
drive='1GWiedVROrxp8jvGbd0xmvVmWriZUkpOn';remote='gdrive:CQ/L1_runs/S3_model/seed=42/primary/family=PATCHTST'
inv=[]
for p in ('CQ/resuilt/cq_patchtst_v0_v6_full_facts_20261103_r2/source_inventory.json','CQ/resuilt/cq_patchtst_v7_v16_full_facts_20261109_r2/source_inventory.json'):
    inv.extend(x for x in json.loads((root/p).read_text(encoding='utf8')) if 'archive' in x)
if len(inv)!=16:raise ValueError('expected 16 V1-V16 archive inventory entries')
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
def log(s):
    with (out/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
def digest(path,name):
    h=hashlib.new(name)
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
log('LIST source archives')
listing=json.loads(subprocess.run(['rclone','lsjson',remote,'--drive-root-folder-id',drive,'-R','--files-only','--hash'],capture_output=True,text=True,check=True).stdout)
log(f'START CQ PatchTST seed42 V1-V16, inventory={len(inv)}')
for rec in inv:
    v=rec['version'];name=Path(rec['archive']).name;marker=out/(v+'.archive.json')
    if marker.exists():continue
    candidates=[x for x in listing if x['Name']==name and x.get('Hashes',{}).get('sha256',rec['sha256'])==rec['sha256']]
    if len(candidates)!=1:raise ValueError(f'{v} archive candidates: {len(candidates)}')
    item=candidates[0]
    if shutil.disk_usage(root).free<item['Size']+3*1024**3:raise RuntimeError('insufficient disk')
    tmp=out/(v+'.download.tar.gz');log('FETCH '+v)
    try:
        subprocess.run(['rclone','copyto',remote+'/'+item['Path'],str(tmp),'--drive-root-folder-id',drive,'--checksum'],check=True)
        if digest(tmp,'sha256')!=rec['sha256']:raise ValueError('inventory SHA-256 mismatch')
        pat=re.compile(r'(?:^|/)CQ/(W[123])/'+v+r'/PATCHTST/seed=42/predictions/(?:validation|test)_P[1-4]\.parquet$')
        with tarfile.open(tmp,'r:*') as tar:cells=sorted(set(m.group(1) for x in tar.getmembers() if (m:=pat.search(x.name.lstrip('./')))))
        if cells!=['W1','W2','W3']:raise ValueError('expected three windows: '+str(cells))
        for w in cells:
            result=out/f'{w}_{v}.parquet';receipt=out/f'{w}_{v}.json'
            if result.exists() != receipt.exists():raise ValueError('partial result '+w+' '+v)
            if not result.exists():
                subprocess.run([sys.executable,str(root/'tools/roc_auc_seed42_cell_20261216.py'),str(tmp),w,v,'--model','PATCHTST','--task','CQ','--seed','42','--out',str(result)],cwd=root,env=env,check=True)
                receipt.write_text(json.dumps({'archive':item['Path'],'archive_sha256':rec['sha256'],'result_sha256':digest(result,'sha256'),'slices':40},indent=2),encoding='utf8');log('PASS '+w+' '+v)
        marker.write_text(json.dumps({'source':item['Path'],'sha256':rec['sha256'],'windows':cells},indent=2),encoding='utf8');tmp.unlink()
    except Exception as e:log('ERROR '+v+' '+repr(e)+' retained archive');raise
if len([p for p in out.glob('W*_V*.parquet') if not p.stem.endswith('_V0')])!=48:raise ValueError('V1-V16 incomplete')
log('COMPLETE CQ PatchTST seed42 V1-V16 48 cells; V0 handled separately')
