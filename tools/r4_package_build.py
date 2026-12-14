"""R4 package: pairing of every R4 run with the primary V0 run of release r3, s_leak / s_eff reference per regime, layout summary, per-regime tables.
Inputs: work/r4_asm/final/<REGIME>/, work/r4_asm/in/<REGIME>/facts (sanity_components.csv, resource_per_run.csv), release r3 table. Output: work/r4_pack/."""
import json, shutil, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]; W = ROOT / 'work/r4_asm'; OUT = ROOT / 'work/r4_pack'
R3 = pd.read_parquet(ROOT / 'work/r3_asm/CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r3/meta_dataset_seed_level.parquet')
REGS = ['CQ_ONLY_LABEL_PROXIES', 'CQ_NO_ASSESSMENT_SCORE', 'CQ_NO_CATALOG_COVERAGE', 'CQ_NO_COMMENT', 'LO_NO_CURRENT_GRADE', 'LO_NO_VIDEO_COVERAGE', 'LO_NO_COMMENT']
K = ['task', 'window_id', 'model_name', 'seed', 'eval_split', 'phase_id', 'subgroup_axis', 'subgroup_value']
M = ['macro_f1_after', 's_perf_after', 's_san_plus_after', 's_san_plus_v2_after', 'acctempo_m3_after', 'acctempo_m4_after', 's_eff_after', 's_leak_after', 'ece_after', 'time_train_s_after', 'time_run_total_s_after', 'energy_gpu_run_kwh_after']
M = [c for c in M if c in R3.columns]
prim = R3[R3.pipeline_id == 'V0'][K + M].drop_duplicates(K)
for d in ('tables', 'pairing', 'reference'): (OUT / d).mkdir(parents=True, exist_ok=True)
pairs, sleak, lay, summ = [], [], [], []
for R in REGS:
    f = W / 'final' / R
    if not (f / 'meta_dataset_seed_level.parquet').exists(): print('missing', R); continue
    (OUT / 'tables' / R).mkdir(exist_ok=True)
    for n in ('meta_dataset_seed_level', 'meta_dataset_seed_agg'): shutil.copy(f / f'{n}.parquet', OUT / 'tables' / R / f'{n}.parquet')
    shutil.copy(f / 'build_report.json', OUT / 'tables' / R / 'build_report.json')
    a = pd.read_parquet(f / 'meta_dataset_seed_level.parquet', columns=K + M + ['pipeline_id', 'feature_regime'])
    m = a.merge(prim, on=K, how='left', suffixes=('_r4', '_primary'))
    for c in M: m[c + '_diff'] = m[c + '_r4'] - m[c + '_primary']
    m.insert(0, 'regime', R); pairs.append(m)
    ok = m.macro_f1_after_primary.notna().mean()
    summ.append({'regime': R, 'rows': len(a), 'rows_with_primary_pair': int(m.macro_f1_after_primary.notna().sum()), 'pair_share': float(ok)})
    for p in sorted((W / 'in' / R / 'facts').glob('*_seed*/sanity_components.csv')):
        s = pd.read_csv(p, usecols=['task', 'feature_regime', 'window_id', 'model_name', 'seed', 'eval_split', 'phase_id', 's_eff', 's_eff_observed_rate', 's_eff_availability_rate', 's_leak', 's_leak_probe_auc', 'probe_fit_rows', 's_leak_probe_n_eval']).drop_duplicates()
        sleak.append(s)
    for p in sorted((W / 'in' / R / 'facts').glob('*_seed*/resource_per_run.csv')):
        r = pd.read_csv(p, usecols=['task', 'model_name', 'window_id', 'seed', 'feature_layout_sha256', 'gpu', 'elapsed_seconds', 'train_seconds']); r.insert(0, 'regime', R); lay.append(r)
pair = pd.concat(pairs, ignore_index=True); pair.to_parquet(OUT / 'pairing/r4_vs_primary_V0_r3.parquet', index=False)
pair[pair.subgroup_axis == 'ALL'].to_csv(OUT / 'pairing/r4_vs_primary_V0_r3_ALL_rows.csv', index=False)
sl = pd.concat(sleak, ignore_index=True); sl.to_csv(OUT / 'reference/s_eff_s_leak_by_run.csv', index=False)
sl.drop(columns=['model_name']).drop_duplicates(['feature_regime', 'window_id', 'eval_split', 'phase_id', 's_leak']).to_csv(OUT / 'reference/s_leak_reference_by_regime.csv', index=False)
ly = pd.concat(lay, ignore_index=True); ly.to_csv(OUT / 'reference/layout_sha_and_machine_by_run.csv', index=False)
chk = ly.groupby('regime').agg(runs=('seed', 'size'), distinct_layout_sha=('feature_layout_sha256', 'nunique'), gpus=('gpu', lambda x: ','.join(sorted(set(x))))).reset_index()
chk.to_csv(OUT / 'reference/layout_check_per_regime.csv', index=False); pd.DataFrame(summ).to_csv(OUT / 'pairing/pairing_coverage.csv', index=False)
print(chk.to_string()); print(pd.DataFrame(summ).to_string())
