"""R4: assemble the seed-level and seed-aggregate tables of one regime (V0 runs, 4 models x 3 seeds) with the release r2/r3 assembler (metamodel 0.3.0).
Inputs per regime (from the shared drive, fetched beforehand into work/r4_asm/in/<REGIME>/{facts,sub}): facts packages (sanity_components.csv, resource_per_run.csv)
and subgroup units (subgroup_components.parquet). State features: the S0 v5 profile of the primary regime of the task relabelled to the regime, ONLY so that the assembler
runs; every column that comes from the state profile is blanked afterwards by tools/r4_finalize.py with the reason that the state features were not recomputed
for the regime. usage: python tools/r4_assemble.py REGIME"""
import json, subprocess, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; PKG = ROOT / 'tmp/metamodel_handoff_20261121'; W = ROOT / 'work/r4_asm'
REG = sys.argv[1]; TASK = REG.split('_')[0]; IN = W / 'in' / REG; OUT = W / REG
STATE = ROOT / 'CQ/resuilt/m13a_s0_profile_20261122_v5_dtypefix/s0_profile.parquet'; CTX = ROOT / 'CQ/resuilt/m13b_z_m_delivery_20261109_v2/z_m.csv'
F0 = ROOT / 'CQ/resuilt/f0_cq_partial_triad_20261108/f0_cq_partial_triad.csv'
PRIMARY = {'CQ': 'CQ_RAW_EARLY', 'LO': 'LO_FULL_EARLY'}[TASK]
KEYS = {'CQ': ['task=CQ', 'label_rule_version=cq_vector_proximity_v1_zero_activity_policy', 'label_threshold_set=CQ_VECTOR_PROXIMITY_PRIMARY_V1'],
        'LO': ['task=LO', 'label_rule_version=lo_final_score_catalog_normalized_v3_1', 'label_threshold_set=CATALOG_NORMALIZED_PRIMARY_V3_1__EXCLUDE_NO_SCORED_SIGNAL']}[TASK] + [f'feature_regime={REG}']
st = pd.read_parquet(STATE); st = st[(st.task == TASK) & (st.feature_regime == PRIMARY)].copy(); st['feature_regime'] = REG
(W / 'state').mkdir(parents=True, exist_ok=True); sp = W / 'state' / f'state_{REG}.parquet'; st.to_parquet(sp, index=False)
units = [(f, s) for f in ('RNN', 'LSTM', 'GRU', 'BILSTM') for s in (42, 43, 44)]
def exact(csv):   # the assembler reads csv with pandas' default (fast) float parser, which can be 1 ulp off: hand it parquet read with the exact parser
    out = csv.with_suffix('.parquet'); pd.read_csv(csv, float_precision='round_trip', low_memory=False).to_parquet(out, index=False); return out
facts = [IN / 'facts' / f'{f}_seed{s}' / 'sanity_components.csv' for f, s in units] + [IN / 'sub' / f'{REG}_{f}_seed{s}' / 'subgroup_components.parquet' for f, s in units]
res = [IN / 'facts' / f'{f}_seed{s}' / 'resource_per_run.csv' for f, s in units]
for p in facts + res: assert p.exists(), p
facts = [exact(p) if p.suffix == '.csv' else p for p in facts]; res = [exact(p) for p in res]
cmd = [sys.executable, '-m', 'metamodel.cli', 'assemble', '--facts', *map(str, facts), '--resources', *map(str, res), '--state', str(sp), '--model-context', str(CTX)]
if TASK == 'CQ': cmd += ['--f0', str(F0)]
for k in KEYS: cmd += ['--key', k]
cmd += ['--registry', str(PKG / 'tempo_fix/examples/registries_v1.6'), '--planned-seeds', '42', '43', '44', '--release-id', f'{TASK}_R4_{REG}', '--require-subgroups', '--out', str(OUT)]
OUT.mkdir(parents=True, exist_ok=True)
with (W / f'assemble_{REG}.log').open('w', encoding='utf-8') as log:
    p = subprocess.run(cmd, cwd=PKG, stdout=log, stderr=subprocess.STDOUT)
print('assemble exit', p.returncode)
