"""Run the ten locked meta-model option sets on the new candidate, one at a time."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,shlex,shutil,subprocess,sys,time
root=Path(__file__).resolve().parents[1];pkg=root/'tmp/metamodel_handoff_20261121'
release=root/'work/meta_release_metric_recovery_20261216'
spec=release/'phaseC_frozen_configurations_metric_recovery.json'
prior=root/'work/b8_reference_20261215/phaseC_frozen_configurations_r3.json'
out=root/'work/meta_runs_metric_recovery_20261216'
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
frozen=json.loads(spec.read_text(encoding='utf8'));old=json.loads(prior.read_text(encoding='utf8'))
manifest=json.loads((release/'meta_release_manifest.json').read_text(encoding='utf8'))
qa=json.loads((release/'qa17/summary.json').read_text(encoding='utf8'))
smoke=root/'work/meta_metric_recovery_smoke_20261216'
assert (smoke/'mm_run_registry.parquet').is_file() or (smoke/'mm_run_registry.csv').is_file(), 'smoke output missing'
import pandas as pd
smoke_registry=pd.read_parquet(smoke/'mm_run_registry.parquet')
assert len(smoke_registry)==32 and smoke_registry.status.eq('OK').all(), 'smoke registry failed'
assert json.loads((release/'subgroup_qa.json').read_text(encoding='utf8'))['ok']
assert frozen['release_id']==manifest['meta_release_id'] and frozen['source_config_sha256']==sha(prior)
assert frozen['common_options']==old['common_options'] and len(frozen['runs'])==len(old['runs'])==10
assert all((x['name'],x['flags'],x['source_r3_digest'])==(y['name'],y['flags'],y['mm_config_sha256']) for x,y in zip(frozen['runs'],old['runs']))
for name in ('seed_level','seed_agg'):
    assert sha(release/f'meta_dataset_{name}.parquet')==manifest[f'{name}_sha256']
    assert set(qa['checks'][name]['status_counts']) <= {'PASS','NOT_CHECKABLE'}
assert all(x['status']=='PASS' for x in qa['checks']['cost_cross_checks'])
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
env['PYTHONNOUSERSITE']='1'
tree=root/'docs/23112026/review_moi_20261123/_build/handoff_2026-11-21_tree_sha256.txt';n=0
for line in tree.read_text(encoding='utf8').splitlines():
    expected,path=line.split('  ',1)
    if path.startswith('metamodel/'):
        if sha(pkg/path)!=expected:raise ValueError('runner tree mismatch '+path)
        n+=1
assert n==21
for c in frozen['runs']:
    cmd=[sys.executable,'-m','metamodel.cli','run','--meta','x','--out','x','--release-id',frozen['release_id']]+shlex.split(frozen['common_options'])+shlex.split(c['flags'])+['--digest-only']
    if json.loads(subprocess.run(cmd,cwd=pkg,env=env,capture_output=True,text=True,check=True).stdout)['mm_config_sha256']!=c['mm_config_sha256']:
        raise ValueError('digest mismatch '+c['name'])
out.mkdir(parents=True,exist_ok=False)
(out/'input_sha256.json').write_text(json.dumps({'release_id':frozen['release_id'],'seed_agg':sha(release/'meta_dataset_seed_agg.parquet'),'seed_level':sha(release/'meta_dataset_seed_level.parquet'),'manifest':sha(release/'meta_release_manifest.json'),'qa17':sha(release/'qa17/summary.json'),'config':sha(spec),'runner_tree':sha(tree),'max_concurrent_runs':1},indent=2),encoding='utf8')
(out/'frozen_configurations.json').write_bytes(spec.read_bytes())
with (out/'pip_freeze.txt').open('w',encoding='utf8') as f:subprocess.run([sys.executable,'-m','pip','freeze'],stdout=f,check=True)
def log(s):
    with (out/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+s+'\n')
log('PREFLIGHT PASS: candidate identity, input hashes, QA17, smoke, 21 source files, ten option sets; sequential')
for c in frozen['runs']:
    name=c['name'];start=time.monotonic();log('START '+name)
    if shutil.disk_usage(root).free<3*1024**3:
        log('STOPPED: less than 3 GiB free before '+name);raise SystemExit(1)
    cmd=[sys.executable,str(root/'tools/subgroups_phaseB/run_metamodel_single_core.py'),'0','run','--meta',str(release/'meta_dataset_seed_agg.parquet'),'--out',str(out/name),'--release-id',frozen['release_id']]+shlex.split(frozen['common_options'])+shlex.split(c['flags'])+['--expect-digest',c['mm_config_sha256'],'--progress']
    with (out/(name+'.stdout.log')).open('w',encoding='utf8') as so,(out/(name+'.stderr.log')).open('w',encoding='utf8') as se:
        p=subprocess.run(cmd,cwd=pkg,env=env,stdout=so,stderr=se)
    log(f'END {name} rc={p.returncode} seconds={time.monotonic()-start:.1f}')
    if p.returncode:log('STOPPED: investigate failure');raise SystemExit(p.returncode)
log('ALL TEN FINISHED; final QA and delivery still required')
