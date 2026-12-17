"""Freeze ten registered option sets against the metric-recovery release identity."""
from pathlib import Path
import hashlib,json,os,shlex,subprocess,sys
root=Path(__file__).resolve().parents[1];pkg=root/'tmp/metamodel_handoff_20261121'
release=root/'work/meta_release_metric_recovery_20261216'
prior=root/'work/b8_reference_20261215/phaseC_frozen_configurations_r3.json'
manifest=json.loads((release/'meta_release_manifest.json').read_text(encoding='utf8'))
spec=json.loads(prior.read_text(encoding='utf8')); spec['source_release_id']=spec['release_id']; spec['release_id']=manifest['meta_release_id']
spec['source_config_sha256']=hashlib.sha256(prior.read_bytes()).hexdigest()
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
env['PYTHONNOUSERSITE']='1'
tree=root/'docs/23112026/review_moi_20261123/_build/handoff_2026-11-21_tree_sha256.txt';checked=0
for line in tree.read_text(encoding='utf8').splitlines():
    expected,path=line.split('  ',1)
    if path.startswith('metamodel/'):
        if hashlib.sha256((pkg/path).read_bytes()).hexdigest()!=expected:raise ValueError('runner tree mismatch '+path)
        checked+=1
if checked!=21 or len(spec['runs'])!=10:raise ValueError('runner or config coverage')
for c in spec['runs']:
    c['source_r3_digest']=c['mm_config_sha256']
    cmd=[sys.executable,'-m','metamodel.cli','run','--meta','x','--out','x','--release-id',spec['release_id']]+shlex.split(spec['common_options'])+shlex.split(c['flags'])+['--digest-only']
    c['mm_config_sha256']=json.loads(subprocess.run(cmd,cwd=pkg,env=env,capture_output=True,text=True,check=True).stdout)['mm_config_sha256']
out=release/'phaseC_frozen_configurations_metric_recovery.json'
if out.exists():raise FileExistsError(out)
out.write_text(json.dumps(spec,indent=2),encoding='utf8')
print('frozen',len(spec['runs']),'configs; metamodel files verified',checked)
