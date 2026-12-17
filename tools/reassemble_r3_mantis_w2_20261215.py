"""Rebuild CQ child and combined r3 from fully verified W2 facts and subgroups."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import pandas as pd

root = Path(__file__).resolve().parents[1]
src = root/'work/r3_asm/CQ_assemble_inputs.json'
rerun = root/'work/mantis_w2_subgroups_rebuilt_20261215_v2'
evidence = root/'work/qa17_independent_20261215'
out = root/'work/r3_verified_candidate_20261215'
if out.exists():
    raise FileExistsError('Candidate exists; preserve previous attempt')
q = json.loads((rerun/'summary.json').read_text(encoding='utf8'))
if q.get('status') not in ('PASS','PASS_WITH_REPORTED_DIFFS') or q.get('rows') != 544:
    raise ValueError('Subgroup verification failed; no assembly')
inp = json.loads(src.read_text(encoding='utf8'))
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''): h.update(b)
    return h.hexdigest()
for path, expected in inp['sha256'].items():
    if not Path(path).is_file() or sha(path)!=expected:
        raise ValueError('Recorded input missing or hash changed: '+str(path))
old_sub = next(Path(p) for p in inp['facts'] if 'CQ_MANTIS_V2_seed42_subgroups_20261121' in p)
previous = pd.read_parquet(old_sub)
new = pd.read_parquet(rerun/'subgroup_components.parquet')
assert len(previous)==1632 and len(new)==544 and set(new.window_id)=={'W2'}
joined = pd.concat([previous[previous.window_id!='W2'],new],ignore_index=True)
keys = ['window_id','pipeline_id','eval_split','phase_id','subgroup_axis','subgroup_value']
assert len(joined)==1632 and not joined.duplicated(keys).any()
out.mkdir(parents=True)
combined = out/'CQ_MANTIS_seed42_subgroups.csv'
joined.to_csv(combined,index=False)
facts=[]
for x in inp['facts']:
    if 'cq_mantis_v2_v0_v16_full_facts_20261109_r3' in x and x.endswith('sanity_components.csv'):
        facts.append(evidence/'sanity_components_proposed_correction.csv')
    elif 'CQ_MANTIS_V2_seed42_subgroups_20261121' in x:
        facts.append(combined)
    else:
        facts.append(Path(x))
res=[]
for x in inp['resources']:
    if 'cq_mantis_v2_v0_v16_full_facts_20261109_r3' in x and x.endswith('resource_per_run.csv'):
        res.append(evidence/'resource_per_run_proposed_correction.csv')
    else:
        res.append(Path(x))
assert len(facts)==37 and len(res)==19
paths=list(inp['sha256'])
def only(s):
    found=[Path(x) for x in paths if s in x]
    if len(found)!=1: raise ValueError(f'Not unique: {s}')
    return found[0]
state,ctx,f0=only('m13a_s0_profile_20261122_v5_dtypefix'),only('m13b_z_m_delivery_20261109_v2'),only('f0_cq_partial_triad_20261108')
pkg=root/'tmp/metamodel_handoff_20261121'
child=out/'CQ_3seed'
keys_default=['task=CQ','label_rule_version=cq_vector_proximity_v1_zero_activity_policy','label_threshold_set=CQ_VECTOR_PROXIMITY_PRIMARY_V1','feature_regime=CQ_RAW_EARLY']
cmd=[sys.executable,'-m','metamodel.cli','assemble','--facts',*map(str,facts),'--resources',*map(str,res),'--state',str(state),'--model-context',str(ctx),'--f0',str(f0)]
for k in keys_default: cmd+=['--key',k]
cmd+=['--registry',str(pkg/'tempo_fix/examples/registries_v1.6'),'--planned-seeds','42','43','44','--release-id','CQ_V2_2_full_seeds42_43_44','--require-subgroups','--out',str(child)]
(out/'inputs_sha256.json').write_text(json.dumps({str(x.relative_to(root)):sha(x) for x in facts+res+[state,ctx,f0]},indent=2),encoding='utf8')
with (out/'CQ_assemble.log').open('w',encoding='utf8') as log:
    process=subprocess.run(cmd,cwd=pkg,stdout=log,stderr=subprocess.STDOUT)
if process.returncode: raise SystemExit(f'CQ assembly failed: {process.returncode}; inspect CQ_assemble.log')
m=json.loads((child/'meta_release_manifest.json').read_text(encoding='utf8'))
assert m['n_rows_seed_level']==36720 and m['n_rows_seed_agg']==12240 and m['subgroup_report']['ok']
prior=root/'work/r3_asm/deliv/release_r3'
for name in ('meta_dataset_seed_level','meta_dataset_seed_agg'):
    base=pd.read_parquet(prior/f'{name}.parquet')
    cq=pd.read_parquet(child/f'{name}.parquet')
    lo=base[base.task=='LO']
    assert len(cq)==len(lo)
    merged=pd.concat([cq,lo],ignore_index=True)
    assert len(merged)==2*len(cq)
    merged.to_parquet(out/f'{name}.parquet',index=False)
print('Candidate assembled; next: validate every QA flag and compare to prior before meta.')
