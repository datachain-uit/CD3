"""Release r3, B-2: add the older-schema columns (tools/r3_legacy_cols.py) to the B-2 facts (ALL rows) and subgroup packages of
the 204 re-run CQ seed-42 recurrent runs; written as parquet next to the inputs (facts_legacy.parquet, subgroup_legacy.parquet)."""
from pathlib import Path
import numpy as np, pandas as pd
W = Path(__file__).resolve().parents[1] / 'work/r3_asm'
K = ['window_id', 'pipeline_id', 'eval_split', 'phase_id']
LEG = ['accuracy', 'f1_weighted', 'roc_auc_macro_ovr', 'per_class_f1', 'per_class_precision', 'per_class_recall', 'per_class_support', 'cross_entropy', 'calibration_bins', 'w2_strict_share']
for F in ('RNN', 'LSTM', 'GRU', 'BILSTM'):
    lg = pd.read_parquet(W / f'legacy/{F}.parquet')
    f = pd.read_csv(W / f'r3_seed42/{F}/sanity_components.csv', low_memory=False)
    al = lg[lg.subgroup_axis == 'ALL'][K + LEG]
    m = f.merge(al, on=K, how='left', validate='one_to_one'); assert m.accuracy.notna().all() and len(m) == len(f) == 408
    assert (m.cross_entropy - m.log_loss).abs().max() < 1e-12
    m.to_parquet(W / f'r3_seed42/{F}/facts_legacy.parquet', index=False)
    s = pd.read_parquet(W / f'r3_sub/CQ_{F}_seed42_r3/subgroup_components.parquet')
    sg = lg[lg.subgroup_axis != 'ALL'][K + ['subgroup_axis', 'subgroup_value'] + LEG]
    ms = s.merge(sg, on=K + ['subgroup_axis', 'subgroup_value'], how='left', validate='one_to_one')
    ok = ms.slice_status == 'OK'
    assert len(ms) == len(s) == 1632 and ms.loc[ok, 'accuracy'].notna().all(), F
    ms.loc[~ok, 'calibration_bins'] = np.nan
    ms.to_parquet(W / f'r3_sub/CQ_{F}_seed42_r3/subgroup_legacy.parquet', index=False)
    print(F, 'facts', len(m), 'subgroup rows', len(ms), 'not OK slices', int((~ok).sum()))
