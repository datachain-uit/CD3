"""Process PatchTST seed44 source inventory with strict archive/member verification."""
from pathlib import Path
from datetime import datetime,timezone
import ctypes,hashlib,json,os,re,shutil,subprocess,sys,tarfile,time

task=sys.argv[1].upper();wait_pid=int(sys.argv[2])
if task not in ('CQ','LO'):raise ValueError('task must be CQ or LO')
root=Path(__file__).resolve().parents[1]
out=root/f'work/seed_metrics_recovery_20261216/{task.lower()}_patchtst_seed44';out.mkdir(parents=True,exist_ok=True)
inv=root/f'work/seed_metrics_recovery_20261216/{task.lower()}_patch_seed44_source_inventory.json'
drive='1GWiedVROrxp8jvGbd0xmvVmWriZUkpOn'
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
def log(s):
    with (out/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
def hashfile(path,algorithm):
    h=hashlib.new(algorithm)
    with path.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
def process_alive(pid):
    k=ctypes.WinDLL('kernel32',use_last_error=True);k.OpenProcess.argtypes=[ctypes.c_uint,ctypes.c_int,ctypes.c_uint];k.OpenProcess.restype=ctypes.c_void_p
    k.GetExitCodeProcess.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint)];k.CloseHandle.argtypes=[ctypes.c_void_p]
    h=k.OpenProcess(0x1000,False,pid)
    if not h:return False
    code=ctypes.c_uint();ok=k.GetExitCodeProcess(h,ctypes.byref(code));k.CloseHandle(h)
    return bool(ok and code.value==259)
previous=root/f'work/seed_metrics_recovery_20261216/{task.lower()}_patchtst_seed43/progress.log'
log(f'QUEUED until {task} PatchTST seed43 controller {wait_pid} completes')
while process_alive(wait_pid):time.sleep(30)
if not previous.is_file() or f'COMPLETE {task} PatchTST seed43 51 cells' not in previous.read_text(encoding='utf8'):
    raise RuntimeError('previous PatchTST controller did not complete; no new downloads started')
inventory=json.loads(inv.read_text(encoding='utf8'))['archives']
if len(inventory)!=(18 if task=='CQ' else 34):raise ValueError('unexpected inventory size')
base=f'gdrive:{task}/L1_runs/S3_model/seed=44/primary/family=PATCHTST/'+('patchtst_seed44_cells_20261116' if task=='CQ' else 'patchtst_seed44_20261117')
queue=[]
for rec in inventory:
    name=Path(rec['drive_path']).name
    if task=='LO' and name=='lo_patchtst_seed44_V2_host40077.tar':continue
    queue.append({'remote':base+'/'+name,'name':name,'md5':rec['drive_md5'],'bytes':rec['bytes']})
if task=='LO':
    recovered='gdrive:LO/L1_runs/S3_model/seed=44/recovered/patchtst_v2_w1_20261124/lo_patchtst_seed44_V2_W1_recovered_20261124.tar'
    info=json.loads(subprocess.run(['rclone','lsjson',recovered,'--drive-root-folder-id',drive,'--stat','--hash'],capture_output=True,text=True,check=True).stdout)
    queue.append({'remote':recovered,'name':info['Name'],'md5':info['Hashes']['md5'],'bytes':info['Size']})
log(f'START {task} PatchTST seed44 inventory={len(queue)}; truncated tar excluded')
for rec in queue:
    name=rec['name'];marker=out/(name+'.receipt.json')
    if marker.exists():continue
    if shutil.disk_usage(root).free<rec['bytes']+3*1024**3:raise RuntimeError('insufficient disk; safe stop')
    tmp=out/(name+'.download');log('FETCH '+name)
    try:
        subprocess.run(['rclone','copyto',rec['remote'],str(tmp),'--drive-root-folder-id',drive,'--checksum'],check=True)
        if hashfile(tmp,'md5').lower()!=rec['md5'].lower():raise ValueError('source inventory MD5 mismatch')
        pat=re.compile(r'(?:^|/)'+task+r'/(W[123])/(V(?:[0-9]|1[0-6]))/(PATCHTST)/seed=44/predictions/(validation|test)_(P[1-4])\.parquet$')
        cellmembers={}
        with tarfile.open(tmp,'r:*') as tar:
            for m in tar.getmembers():
                match=pat.search(m.name.lstrip('./'))
                if not match or not m.isfile():continue
                w,v,model,split,phase=match.groups(); key=(w,v,model)
                h=hashlib.sha256();f=tar.extractfile(m)
                for block in iter(lambda:f.read(4*1024*1024),b''):h.update(block)
                member_key=f'{split}_{phase}'
                if member_key in cellmembers.setdefault(key,{}):raise ValueError('duplicate prediction member')
                cellmembers[key][member_key]=h.hexdigest()
        if not cellmembers:raise ValueError('no prediction cells')
        for (w,v,m),member_hashes in sorted(cellmembers.items()):
            if len(member_hashes)!=8:raise ValueError(f'incomplete cell {w} {v}: {len(member_hashes)} files')
            result=out/f'{m}_{w}_{v}.parquet';receipt=out/f'{m}_{w}_{v}.json'
            if result.exists() != receipt.exists():raise RuntimeError('partial result '+str(result))
            if result.exists():
                prior=json.loads(receipt.read_text(encoding='utf8'))
                if prior['prediction_sha256']!=member_hashes:raise ValueError('duplicate cell has different prediction bytes '+w+' '+v)
            else:
                subprocess.run([sys.executable,str(root/'tools/roc_auc_cell_generic_20261216.py'),str(tmp),w,v,'--model',m,'--task',task,'--seed','44','--out',str(result)],cwd=root,env=env,check=True)
                receipt.write_text(json.dumps({'task':task,'seed':44,'model':m,'window':w,'pipeline':v,'archive':name,'archive_md5':rec['md5'],'prediction_sha256':member_hashes,'result_sha256':hashlib.sha256(result.read_bytes()).hexdigest(),'slices':40},indent=2),encoding='utf8')
            log('PASS '+m+' '+w+' '+v)
        marker.write_text(json.dumps({'archive':name,'md5':rec['md5'],'cells':len(cellmembers)},indent=2),encoding='utf8')
        tmp.unlink();log('ARCHIVE VERIFIED '+name)
    except Exception as e:log('ERROR '+name+' '+repr(e)+'; retained download, stopped');raise
count=len(list(out.glob('*.parquet')))
if count!=51:raise ValueError(f'expected 51 cells, got {count}')
log(f'COMPLETE {task} PatchTST seed44 51 cells')
