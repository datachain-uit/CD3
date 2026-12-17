"""Read-only preflight of frozen B8 r3 meta configurations and source tree."""
import hashlib
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

root=Path(__file__).resolve().parents[1]
pkg=root/'tmp/metamodel_handoff_20261121'
spec=root/'work/b8_reference_20261215/phaseC_frozen_configurations_r3.json'
tree=root/'docs/23112026/review_moi_20261123/_build/handoff_2026-11-21_tree_sha256.txt'
config=json.loads(spec.read_text(encoding='utf8'))
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
checked=0
for line in tree.read_text(encoding='utf8').splitlines():
    expected,path=line.split('  ',1)
    if path.startswith('metamodel/'):
        if sha(pkg/path)!=expected: raise ValueError('tree hash mismatch: '+path)
        checked+=1
assert checked > 0 and len(config['runs'])==10
env=os.environ.copy()
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'): env[key]='1'
env['PYTHONNOUSERSITE']='1'
out=[]
for c in config['runs']:
    cmd=[sys.executable,'-m','metamodel.cli','run','--meta','x','--out','x','--release-id',config['release_id']]+shlex.split(config['common_options'])+shlex.split(c['flags'])+['--digest-only']
    p=subprocess.run(cmd,cwd=pkg,env=env,capture_output=True,text=True,check=True)
    actual=json.loads(p.stdout)['mm_config_sha256']
    out.append({'name':c['name'],'expected':c['mm_config_sha256'],'actual':actual,'match':actual==c['mm_config_sha256']})
path=root/'work/qa17_independent_20261215/b8_r3_preflight.json'
path.write_text(json.dumps({'tree_files_verified':checked,'spec_sha256':sha(spec),'configs':out,'pass':all(x['match'] for x in out)},indent=2),encoding='utf8')
print('tree_files',checked,'config_match',sum(x['match'] for x in out),'/',len(out))
if not all(x['match'] for x in out): raise SystemExit(1)
