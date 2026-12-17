"""Compare the ten frozen meta-model configurations of two runs: digests, files, shapes, numeric differences, plus fold/row coverage.
usage: python tools/compare_meta_runs_20261217.py OLD_RUNS_DIR NEW_RUNS_DIR OUT_DIR"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
old, new, out = map(Path, sys.argv[1:4]); out.mkdir(parents=True, exist_ok=True)
FILES = ['mm_metrics', 'mm_metrics_joint', 'mm_metrics_secondary', 'mm_hypotheses', 'mm_recommendations', 'mm_recommendations_secondary', 'mm_run_registry',
         'mm_negative_control', 'mm_fold_composition', 'mm_cost_basis', 'mm_feature_importance', 'mm_predictions', 'mm_split_manifest']
names = [r['name'] for r in json.load(open(new / 'frozen_configurations.json', encoding='utf8'))['runs']]
rows = []; dig = []; cov = []
for c in names:
    o, n = old / c, new / c
    dig.append(dict(config=c, digest_old=(o / 'mm_config_sha256.txt').read_text().split()[0], digest_new=(n / 'mm_config_sha256.txt').read_text().split()[0]))
    for f in FILES:
        po, pn = o / f'{f}.parquet', n / f'{f}.parquet'
        if not (po.exists() and pn.exists()):
            rows.append(dict(config=c, file=f, status='missing_' + ('old' if not po.exists() else 'new'))); continue
        a, b = pd.read_parquet(po), pd.read_parquet(pn)
        r = dict(config=c, file=f, rows_old=len(a), rows_new=len(b), cols_equal=list(a.columns) == list(b.columns))
        if len(a) != len(b) or not r['cols_equal']:
            r['status'] = 'shape_differs'; rows.append(r); continue
        num = [x for x in a.columns if a[x].dtype.kind in 'fiu' and b[x].dtype.kind in 'fiu']
        d = [float(np.nanmax(np.abs(a[x].to_numpy(float) - b[x].to_numpy(float)))) if len(a) else 0.0 for x in num]
        r['max_abs_numeric_diff'] = max(d) if d else 0.0
        r['numeric_cols_differing'] = int(sum(v > 0 for v in d))
        oth = [x for x in a.columns if x not in num]
        r['non_numeric_cells_differing'] = int(sum(int((a[x].astype(str) != b[x].astype(str)).sum()) for x in oth))
        r['status'] = 'identical' if r['max_abs_numeric_diff'] == 0 and r['non_numeric_cells_differing'] == 0 else 'differs'
        rows.append(r)
    reg = pd.read_parquet(n / 'mm_run_registry.parquet')
    cov.append(dict(config=c, registry_rows=len(reg), protocols=sorted(reg.protocol.unique()), folds=int(reg[['protocol', 'fold_id']].drop_duplicates().shape[0]),
                    strategies=int(reg.strategy.nunique())))
D = pd.DataFrame(dig); D['match'] = D.digest_old == D.digest_new
pd.DataFrame(rows).to_csv(out / 'meta_runs_output_differences.csv', index=False); D.to_csv(out / 'meta_runs_digests.csv', index=False)
pd.DataFrame(cov).to_csv(out / 'meta_runs_coverage.csv', index=False)
print(D.to_string()); print(pd.DataFrame(rows).groupby('status').size())
