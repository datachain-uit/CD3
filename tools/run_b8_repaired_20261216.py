"""Run the ten frozen B8 configurations with bounded local concurrency."""
import hashlib, json, os, shlex, subprocess, sys, time
from datetime import datetime, timezone
from pathlib import Path

root=Path(__file__).resolve().parents[1]
pkg=root/'tmp/metamodel_handoff_20261121'
release=root/'work/r3_verified_candidate_20261216_v3'
spec=root/'work/b8_reference_20261215/phaseC_frozen_configurations_r3.json'
preflight=root/'work/qa17_independent_20261215/b8_r3_preflight.json'
qa=release/'qa17/summary.json'
out=root/'work/b8_r3_repaired_20261216'
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''): h.update(b)
    return h.hexdigest()
frozen=json.loads(spec.read_text(encoding='utf8'))
check=json.loads(preflight.read_text(encoding='utf8'))
patch=json.loads((release/'patch_report.json').read_text(encoding='utf8'))
assert check['pass'] and check['spec_sha256']==digest(spec) and len(frozen['runs'])==10
for name,record in patch.items():
    assert record['outside_scope_identical'] and record['patched_rows']==680
    assert digest(release/(name+'.parquet'))==record['sha256']
qa_report=json.loads(qa.read_text(encoding='utf8'))
for level in ('seed_level','seed_agg'):
    assert set(qa_report['checks'][level]['status_counts']) <= {'PASS','NOT_CHECKABLE'}
assert all(x['status']=='PASS' for x in qa_report['checks']['cost_cross_checks'])
out.mkdir(parents=True,exist_ok=False)
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'): env[k]='1'
env['PYTHONNOUSERSITE']='1'
meta=release/'meta_dataset_seed_agg.parquet'
(out/'input_sha256.json').write_text(json.dumps({'spec':digest(spec),'seed_level':digest(release/'meta_dataset_seed_level.parquet'),'seed_agg':digest(meta),'patch_report':digest(release/'patch_report.json'),'preflight':digest(preflight),'max_concurrent_runs':1},indent=2),encoding='utf8')
(out/'frozen_configurations_r3.json').write_bytes(spec.read_bytes())
with (out/'pip_freeze.txt').open('w',encoding='utf8') as f: subprocess.run([sys.executable,'-m','pip','freeze'],stdout=f,check=True)
def log(message):
    with (out/'progress.log').open('a',encoding='utf8') as f: f.write(datetime.now(timezone.utc).isoformat()+' '+message+'\n')
log('PREFLIGHT PASS; starting ten frozen configurations sequentially, one CPU thread each')
for c in frozen['runs']:
    name=c['name']; start=time.monotonic(); log('START '+name)
    cmd=[sys.executable,str(root/'tools/subgroups_phaseB/run_metamodel_single_core.py'),'0','run','--meta',str(meta),'--out',str(out/name),'--release-id',frozen['release_id']]+shlex.split(frozen['common_options'])+shlex.split(c['flags'])+['--expect-digest',c['mm_config_sha256'],'--progress']
    with (out/(name+'.stdout.log')).open('w',encoding='utf8') as so, (out/(name+'.stderr.log')).open('w',encoding='utf8') as se:
        result=subprocess.run(cmd,cwd=pkg,env=env,stdout=so,stderr=se)
    log(f'END {name} rc={result.returncode} seconds={time.monotonic()-start:.1f}')
    if result.returncode: log('STOPPED: resolve failure before continuing'); raise SystemExit(result.returncode)
log('ALL TEN FINISHED; output QA and packaging still required')
