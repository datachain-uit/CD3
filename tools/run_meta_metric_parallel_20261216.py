"""Continue locked metric-recovery configurations in two one-core worker slots."""
from pathlib import Path
from datetime import datetime,timezone
from concurrent.futures import ThreadPoolExecutor
import ctypes,hashlib,json,os,queue,shlex,shutil,subprocess,sys,threading,time
root=Path(__file__).resolve().parents[1];pkg=root/'tmp/metamodel_handoff_20261121';release=root/'work/meta_release_metric_recovery_20261216';out=root/'work/meta_runs_metric_recovery_20261216'
spec=release/'phaseC_frozen_configurations_metric_recovery.json'; frozen=json.loads(spec.read_text(encoding='utf8'))
manifest=json.loads((release/'meta_release_manifest.json').read_text(encoding='utf8')); hashes=json.loads((out/'input_sha256.json').read_text(encoding='utf8'))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
assert len(frozen['runs'])==10 and frozen['release_id']==manifest['meta_release_id']
assert hashes['seed_agg']==sha(release/'meta_dataset_seed_agg.parquet') and hashes['config']==sha(spec)
assert (out/'full_main_cal_time').is_dir()
items=frozen['runs'][1:]
if any((out/c['name']).exists() or (out/(c['name']+'.stdout.log')).exists() for c in items):raise FileExistsError('a remaining configuration already exists; reconcile before parallel launch')
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
env['PYTHONNOUSERSITE']='1'
class MemoryStatus(ctypes.Structure):
    _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong),('total_phys',ctypes.c_ulonglong),('avail_phys',ctypes.c_ulonglong),('total_page',ctypes.c_ulonglong),('avail_page',ctypes.c_ulonglong),('total_virt',ctypes.c_ulonglong),('avail_virt',ctypes.c_ulonglong),('avail_extended',ctypes.c_ulonglong)]
def available():
    x=MemoryStatus();x.length=ctypes.sizeof(x)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(x)):raise ctypes.WinError()
    return x.avail_phys
lock=threading.Lock();stop=threading.Event();tasks=queue.Queue()
for c in items:tasks.put(c)
def log(s):
    with lock:
        with (out/'parallel_progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
def worker(core):
    while not stop.is_set():
        try:c=tasks.get_nowait()
        except queue.Empty:return
        name=c['name']
        try:
            while available()<3*1024**3:
                if stop.wait(30):return
            if shutil.disk_usage(root).free<3*1024**3:
                log('STOP insufficient disk before '+name);stop.set();return
            cmd=[sys.executable,str(root/'tools/subgroups_phaseB/run_metamodel_single_core.py'),str(core),'run','--meta',str(release/'meta_dataset_seed_agg.parquet'),'--out',str(out/name),'--release-id',frozen['release_id']]+shlex.split(frozen['common_options'])+shlex.split(c['flags'])+['--expect-digest',c['mm_config_sha256'],'--progress']
            log(f'START {name} core_index={core}');start=time.monotonic()
            with (out/(name+'.stdout.log')).open('x',encoding='utf8') as so,(out/(name+'.stderr.log')).open('x',encoding='utf8') as se:
                result=subprocess.run(cmd,cwd=pkg,env=env,stdout=so,stderr=se)
            log(f'END {name} rc={result.returncode} seconds={time.monotonic()-start:.1f}')
            if result.returncode:stop.set();return
        except Exception as e:
            log('ERROR '+name+' '+repr(e));stop.set();return
        finally:tasks.task_done()
log('START two one-core workers; original full_main_cal_time continues separately on core index 0')
with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(worker,(1,2)))
if stop.is_set():log('STOPPED pending jobs require investigation');raise SystemExit(1)
log('NINE CONFIGURATIONS COMPLETE; verify separately the original full_main_cal_time and final QA')
