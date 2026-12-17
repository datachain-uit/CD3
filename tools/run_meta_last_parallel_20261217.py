"""Run the last queued meta configuration on one free core."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,shlex,shutil,subprocess,sys,time
root=Path(__file__).resolve().parents[1];pkg=root/'tmp/metamodel_handoff_20261121';release=root/'work/meta_release_metric_recovery_20261216';out=root/'work/meta_runs_metric_recovery_20261216'
spec=release/'phaseC_frozen_configurations_metric_recovery.json';f=json.loads(spec.read_text(encoding='utf8'));meta=release/'meta_dataset_seed_agg.parquet';manifest=json.loads((release/'meta_release_manifest.json').read_text(encoding='utf8'))
h=hashlib.sha256()
with meta.open('rb') as s:
    for b in iter(lambda:s.read(4*1024*1024),b''):h.update(b)
assert h.hexdigest()==manifest['seed_agg_sha256'] and f['release_id']==manifest['meta_release_id']
assert shutil.disk_usage(root).free>=3*1024**3
c=next(x for x in f['runs'] if x['name']=='var_drop_small_main');name=c['name']
if (out/name).exists() or (out/(name+'.stdout.log')).exists():raise FileExistsError(name)
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
env['PYTHONNOUSERSITE']='1'
def log(s):
    with (out/'parallel_progress.log').open('a',encoding='utf8') as p:p.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
cmd=[sys.executable,str(root/'tools/subgroups_phaseB/run_metamodel_single_core.py'),'2','run','--meta',str(meta),'--out',str(out/name),'--release-id',f['release_id']]+shlex.split(f['common_options'])+shlex.split(c['flags'])+['--expect-digest',c['mm_config_sha256'],'--progress']
log('START '+name+' core_index=2; two other configurations continue independently');start=time.monotonic()
with (out/(name+'.stdout.log')).open('x',encoding='utf8') as so,(out/(name+'.stderr.log')).open('x',encoding='utf8') as se:
    p=subprocess.run(cmd,cwd=pkg,env=env,stdout=so,stderr=se)
log(f'END {name} rc={p.returncode} seconds={time.monotonic()-start:.1f}')
raise SystemExit(p.returncode)
