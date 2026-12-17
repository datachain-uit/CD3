"""Recover CQ F1 seed44 ROC-AUC from multiple-run Drive tars, with MD5 gates."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,re,shutil,subprocess,sys,tarfile
root=Path(__file__).resolve().parents[1];out=root/'work/seed_metrics_recovery_20261216/lo_f1_seed44';out.mkdir(parents=True,exist_ok=True)
drive='1GWiedVROrxp8jvGbd0xmvVmWriZUkpOn';remote='gdrive:LO/L1_runs/S3_model/seed=44/primary/family=F1_RECURRENT/f1_recurrent_seed44_20261115'
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
def log(s):
    with (out/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
def hashfile(path):
    h=hashlib.md5()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
listing=json.loads(subprocess.run(['rclone','lsjson',remote,'--drive-root-folder-id',drive,'--files-only','--hash'],capture_output=True,text=True,check=True).stdout)
archives=[x for x in listing if re.fullmatch(r'f1_lo_seed44_(RNN|LSTM|GRU|BILSTM)_W[123](?:_p[123])?_host17429\.tar',x['Name'])]
if len(archives)!=30:raise ValueError('Expected 30 archives; found '+str(len(archives)))
archives.sort(key=lambda x:x['Name']);log('START scope=LO F1 seed44 30 source archives; fail-closed')
for item in archives:
    name=item['Name'];marker=out/(name+'.receipt.json')
    if marker.exists():continue
    if shutil.disk_usage(root).free < item['Size']+3*1024**3:raise RuntimeError('insufficient disk, retained previous evidence')
    dest=out/(name+'.download');log('FETCH '+name)
    try:
        expected=item.get('Hashes',{}).get('md5')
        if not expected:raise ValueError('missing Drive MD5')
        subprocess.run(['rclone','copyto',remote+'/'+name,str(dest),'--drive-root-folder-id',drive,'--checksum'],check=True)
        if hashfile(dest).lower()!=expected.lower():raise ValueError('archive MD5 mismatch')
        with tarfile.open(dest,'r:*') as tar:
            paths=[m.name.lstrip('./') for m in tar.getmembers() if m.isfile()]
        pat=re.compile(r'^LO/(W[123])/(V(?:[0-9]|1[0-6]))/(RNN|LSTM|GRU|BILSTM)/seed=44/predictions/(?:validation|test)_P[1-4]\.parquet$')
        cells=sorted(set((m.group(1),m.group(2),m.group(3)) for p in paths if (m:=pat.match(p))))
        if not cells:raise ValueError('no prediction cells in archive')
        outputs=[]
        for w,v,m in cells:
            result=out/f'{m}_{w}_{v}.parquet'; rec=out/f'{m}_{w}_{v}.json'
            if result.exists() != rec.exists():raise RuntimeError('incomplete existing output '+str(result))
            if result.exists():
                prior=json.loads(rec.read_text(encoding='utf8'))
                if prior['archive']!=name or prior['archive_md5']!=expected:raise ValueError('duplicate cell from another archive')
            else:
                subprocess.run([sys.executable,str(root/'tools/roc_auc_cell_generic_20261216.py'),str(dest),w,v,'--model',m,'--task','LO','--seed','44','--out',str(result)],cwd=root,env=env,check=True)
                rec.write_text(json.dumps({'task':'LO','seed':44,'model':m,'window':w,'pipeline':v,'archive':name,'archive_md5':expected,'result_sha256':hashlib.sha256(result.read_bytes()).hexdigest(),'slices':40},indent=2),encoding='utf8')
            outputs.append(result.name);log('PASS '+m+' '+w+' '+v)
        marker.write_text(json.dumps({'archive':name,'md5':expected,'cells':outputs},indent=2),encoding='utf8')
        dest.unlink();log('ARCHIVE VERIFIED '+name)
    except Exception as e:
        log('ERROR '+name+' '+repr(e)+'; archive retained, stopped');raise
count=len(list(out.glob('*.parquet')))
if count!=204:raise RuntimeError(f'expected 204 cells, got {count}')
log('COMPLETE LO F1 seed44 204 cells; other task/families not included')
