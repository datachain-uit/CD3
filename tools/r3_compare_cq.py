"""Release r3, B-6 check: compare the re-assembled CQ seed-level and seed-agg tables with release r2.
Expect: same columns and rows; every row outside CQ seed-42 RNN/LSTM/GRU/BILSTM identical; report per column the rows changed."""
import json, sys
import numpy as np, pandas as pd
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
R2 = ROOT / 'work/r3_asm/r2ref'
NEW = ROOT / 'work/r3_asm/CQ_3seed_v2'
REC = ('RNN', 'LSTM', 'GRU', 'BILSTM')
out = {}
for name, key in (('meta_dataset_seed_level', 'meta_obs_id'), ('meta_dataset_seed_agg', None)):
    a = pd.read_parquet(R2 / f'{name}.parquet'); a = a[a.task == 'CQ']
    b = pd.read_parquet(NEW / f'{name}.parquet')
    for col in b.columns[b.dtypes == 'object']:   # the release stores lists as json strings
        b[col] = b[col].map(lambda v: json.dumps(v.tolist() if hasattr(v, 'tolist') else v) if isinstance(v, (list, tuple)) or hasattr(v, 'tolist') else v)
    r = {'rows_r2': len(a), 'rows_new': len(b), 'cols_only_r2': sorted(set(a.columns) - set(b.columns)), 'cols_only_new': sorted(set(b.columns) - set(a.columns))}
    ks = key if key else [c for c in ('task', 'window_id', 'pipeline_id', 'model_name', 'eval_split', 'phase_id', 'subgroup_axis', 'subgroup_value', 'cohort') if c in a.columns]
    if isinstance(ks, str): ks = [ks]
    a = a.set_index(ks).sort_index(); b = b.set_index(ks).sort_index()
    r['keys_equal'] = bool(a.index.equals(b.index))
    common = [c for c in a.columns if c in b.columns]
    seedcol = 'seed' if 'seed' in a.columns else None
    target = (a.reset_index().model_name.isin(REC).to_numpy()) & ((a.reset_index()[seedcol] == 42).to_numpy() if seedcol else np.ones(len(a), bool))
    changed_outside, changed_inside = {}, {}
    if r['keys_equal']:
        for c in common:
            x, y = a[c], b[c]
            if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
                d = ~((x.astype(float) - y.astype(float)).abs().le(1e-12) | (x.isna() & y.isna()))
            else:
                d = ~((x.astype(str) == y.astype(str)) | (x.isna() & y.isna()))
            d = d.to_numpy()
            if (d & ~target).any(): changed_outside[c] = int((d & ~target).sum())
            if (d & target).any(): changed_inside[c] = int((d & target).sum())
    r['target_rows'] = int(target.sum()); r['columns_changed_outside_target'] = changed_outside
    r['n_columns_changed_in_target'] = len(changed_inside); r['columns_changed_in_target'] = changed_inside
    out[name] = r
    print(name, json.dumps({k: v for k, v in r.items() if k != 'columns_changed_in_target'}, default=str)[:1500])
(NEW.parent / 'compare_r2_r3_CQ.json').write_text(json.dumps(out, indent=1, default=str), encoding='utf-8')
