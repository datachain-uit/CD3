"""Release r3, B-6 (CQ child): re-assemble the CQ three-seed tables with the release r2 builder and inputs, with only the
CQ seed-42 recurrent facts, resources and subgroup rows replaced by the B-1 re-run (B-2 packages).

Same command as tools/subgroups_phaseB/assemble_release_5subgroups_20261122.py (metamodel 0.3.0 in tmp/metamodel_handoff_20261121,
cwd = that folder), same S0 v5 profile, model context, F0 table, keys, registry and planned seeds. Every other input is checked
against the sha256 recorded in the r2 release manifest before the run. The assembly is compared with the r2 CQ child afterwards
(tools/r3_compare_cq.py); the built-in --compare-all-with check is expected to report the replaced rows.
usage: python tools/r3_assemble_cq.py"""
import hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / 'tmp/metamodel_handoff_20261121'
W = ROOT / 'work/r3_asm'
R2 = ROOT / 'CQ/resuilt/meta_release_CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r2/meta_release_manifest.json'
OUT = W / 'CQ_3seed_v2'
FAM = ('RNN', 'LSTM', 'GRU', 'BILSTM')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def local(p):
    p = p.replace('\\', '/').replace('D:/audit44/asm_inputs/seed43', str(W / 'seed43_facts')).replace('D:/audit44/facts44', str(W / 'seed44_facts'))
    return Path(p) if Path(p).is_absolute() else ROOT / p

ins = json.loads(R2.read_text(encoding='utf-8'))['inputs_sha256']
facts, res = [], []
for k in sorted((k for k in ins if k.startswith('CQ_fact_')), key=lambda k: int(k.rsplit('_', 1)[1])):
    p = ins[k]['path'].replace('\\', '/')
    if p.endswith('cq_r4_with_regime_macro.parquet'):
        facts += [W / f'r3_seed42/{f}/facts_legacy.parquet' for f in FAM]; continue
    if any(f'/CQ_{f}_seed42_subgroups_' in p for f in FAM):
        f = next(f for f in FAM if f'/CQ_{f}_seed42_subgroups_' in p); facts.append(W / f'r3_sub/CQ_{f}_seed42_r3/subgroup_legacy.parquet'); continue
    lp = local(p); assert sha(lp) == ins[k]['sha256'], k; facts.append(lp)
for k in sorted((k for k in ins if k.startswith('CQ_resource_')), key=lambda k: int(k.rsplit('_', 1)[1])):
    p = ins[k]['path'].replace('\\', '/')
    if p.endswith('upload_staging/m09/r4/cq_resource_per_run.parquet'):
        res += [W / f'r3_seed42/{f}/resource_per_run.csv' for f in FAM]; continue
    lp = local(p); assert sha(lp) == ins[k]['sha256'], k; res.append(lp)
state, ctx, f0 = (local(ins[k]['path']) for k in ('state', 'context', 'f0_cq'))
for k, p in (('state', state), ('context', ctx), ('f0_cq', f0)):
    assert sha(p) == ins[k]['sha256'], k
assert len(facts) == 34 + 3 and len(res) == 16 + 3, (len(facts), len(res))
keys = ['task=CQ', 'label_rule_version=cq_vector_proximity_v1_zero_activity_policy', 'label_threshold_set=CQ_VECTOR_PROXIMITY_PRIMARY_V1', 'feature_regime=CQ_RAW_EARLY']
cmd = [sys.executable, '-m', 'metamodel.cli', 'assemble', '--facts', *map(str, facts), '--resources', *map(str, res), '--state', str(state), '--model-context', str(ctx), '--f0', str(f0)]
for k in keys: cmd += ['--key', k]
cmd += ['--registry', str(PKG / 'tempo_fix/examples/registries_v1.6'), '--planned-seeds', '42', '43', '44', '--release-id', 'CQ_V2_2_full_seeds42_43_44',
        '--require-subgroups', '--out', str(OUT)]
OUT.mkdir(parents=True, exist_ok=True)
(W / 'CQ_assemble_inputs.json').write_text(json.dumps({'facts': [str(x) for x in facts], 'resources': [str(x) for x in res],
    'sha256': {str(x): sha(x) for x in facts + res + [state, ctx, f0]}}, indent=1), encoding='utf-8')
with (W / 'CQ_assemble.log').open('w', encoding='utf-8') as log:
    p = subprocess.run(cmd, cwd=PKG, stdout=log, stderr=subprocess.STDOUT)
print('assemble exit', p.returncode)
