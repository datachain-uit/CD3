"""Column-wise diff of two release candidates (seed-level and agg) plus a per-run table for CQ/W2/seed42."""
import sys, pandas as pd, numpy as np
old_dir, new_dir, out = sys.argv[1:4]
KEY = ['task','feature_regime','window_id','pipeline_id','model_name','seed','eval_split','phase_id',
       'subgroup_axis','subgroup_value','cohort','label_rule_version','label_threshold_set']
def _norm(x):
    if x.dtype == object:
        return x.map(lambda v: repr(np.asarray(v).tolist()) if isinstance(v, (list, tuple, np.ndarray)) else v)
    return x
def same(x, y):
    x, y = _norm(x), _norm(y)
    if x.dtype.kind == 'f' or y.dtype.kind == 'f':
        xf = pd.to_numeric(x, errors='coerce'); yf = pd.to_numeric(y, errors='coerce')
        return (xf == yf) | (xf.isna() & yf.isna())
    return (x.astype(object) == y.astype(object)) | (x.isna() & y.isna())
rows = []; perrun = []
for name in ('meta_dataset_seed_level', 'meta_dataset_seed_agg'):
    a = pd.read_parquet(f'{old_dir}/{name}.parquet'); b = pd.read_parquet(f'{new_dir}/{name}.parquet')
    key = [c for c in KEY if c in a.columns and c in b.columns]
    assert not a.duplicated(key).any() and not b.duplicated(key).any()
    m = a.merge(b, on=key, how='outer', suffixes=('_o','_n'), indicator=True)
    assert (m._merge == 'both').all(), m._merge.value_counts().to_dict()
    cell_all_seeds = (m.task == 'CQ') & (m.window_id == 'W2') & (m.model_name.str.upper().str.contains('MANTIS'))
    scope = cell_all_seeds & (m.seed == 42) if 'seed' in m.columns else cell_all_seeds  # the re-run set: (CQ, W2, MantisV2, seed 42); the aggregate table has no seed
    for c in [c for c in a.columns if c not in key]:
        if c + '_o' not in m or c + '_n' not in m: continue
        d = ~same(m[c+'_o'], m[c+'_n'])
        if d.any():
            both = pd.to_numeric(m.loc[d, c+'_o'].astype(object), errors='coerce').astype(float) - pd.to_numeric(m.loc[d, c+'_n'].astype(object), errors='coerce').astype(float)
            rows.append(dict(table=name, column=c, rows_changed=int(d.sum()), rows_changed_in_rerun_set=int((d & scope).sum()),
                             rows_changed_outside_rerun_set=int((d & ~scope).sum()), rows_changed_outside_cell_all_seeds=int((d & ~cell_all_seeds).sum()), max_abs_diff=float(both.abs().max()) if both.notna().any() else np.nan))
        if name == 'meta_dataset_seed_level':
            pass
    if name == 'meta_dataset_seed_level':
        chg = pd.Series(False, index=m.index)
        for c in [c for c in a.columns if c not in key and c+'_o' in m]:
            chg |= ~same(m[c+'_o'], m[c+'_n'])
        g = m[scope].assign(chg=chg[scope]).groupby(['pipeline_id','seed']).agg(rows=('chg','size'), rows_changed=('chg','sum')).reset_index()
        g['rows_changed_outside_rerun_set'] = int(chg[~scope].sum()); g['rows_changed_outside_cell_all_seeds'] = int(chg[~cell_all_seeds].sum())
        perrun = g
pd.DataFrame(rows).sort_values(['table','rows_changed'], ascending=[True, False]).to_csv(f'{out}/diff_by_column.csv', index=False)
perrun.to_csv(f'{out}/rows_per_run.csv', index=False)
print(pd.DataFrame(rows).groupby('table').agg(cols=('column','size'), outside=('rows_changed_outside_rerun_set','sum')))
print(perrun[perrun.seed == 42].to_string())
