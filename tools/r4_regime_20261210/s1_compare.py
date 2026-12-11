"""Compare a rebuilt S1 V0 output with the main-grid V0 input, file by file, on the common columns.

Rows are compared in file order after checking that the id-code columns agree row by row.
Writes one csv row per (window, split) and per column group to the output file.
"""
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument('--rebuilt', required=True)      # .../<mode>/<W>
ap.add_argument('--grid', required=True)         # /root/data/CQ
ap.add_argument('--window', required=True)
ap.add_argument('--mode', required=True)
ap.add_argument('--out', required=True)
a = ap.parse_args()
TOL = 1e-6
rows = []
for split in ('train', 'validation', 'test_P1', 'test_P2', 'test_P3', 'test_P4'):
    g = Path(a.grid) / ('train' if split == 'train' else 'evaluation') / a.window / 'V0' / f'{split}.parquet'
    r = Path(a.rebuilt) / f'{split}.parquet'
    G = pd.read_parquet(g); Rb = pd.read_parquet(r)
    common = [c for c in G.columns if c in Rb.columns]
    only_grid = [c for c in G.columns if c not in Rb.columns]
    only_rebuilt = [c for c in Rb.columns if c not in G.columns]
    ids = [c for c in common if c.endswith('_id_code')]
    id_ok = len(G) == len(Rb) and all((G[c].values == Rb[c].values).all() for c in ids)
    n_bad_rows = 0; max_dev = 0.0; worst = ''
    bad = np.zeros(len(G), dtype=bool) if len(G) == len(Rb) else None
    if bad is not None:
        for c in common:
            x, y = G[c], Rb[c]
            if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
                xv = x.to_numpy(dtype='float64'); yv = y.to_numpy(dtype='float64')
                both_nan = np.isnan(xv) & np.isnan(yv)
                d = np.where(both_nan, 0.0, np.abs(xv - yv))
                d = np.where(np.isnan(d), np.inf, d)
                if d.size and d.max() > max_dev:
                    max_dev = float(d.max()); worst = c
                bad |= d > TOL
            else:
                eq = (x.astype('string').fillna('<NA>').values == y.astype('string').fillna('<NA>').values)
                if not eq.all():
                    max_dev = float('inf'); worst = c
                bad |= ~eq
        n_bad_rows = int(bad.sum())
    rows.append({'mode': a.mode, 'window': a.window, 'split': split, 'rows_grid': len(G), 'rows_rebuilt': len(Rb),
                 'id_codes_equal': id_ok, 'n_id_code_columns': len(ids), 'n_common_columns': len(common),
                 'columns_only_in_grid': ';'.join(only_grid), 'columns_only_in_rebuilt': ';'.join(only_rebuilt),
                 'rows_compared': len(G) if bad is not None else 0, 'rows_over_1e-6': n_bad_rows,
                 'max_abs_deviation': max_dev, 'column_of_max_deviation': worst})
    print(json.dumps(rows[-1])[:400], flush=True)
out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows).to_csv(out, index=False)
