"""Output QA of the ten frozen meta-model configurations (new run) against the frozen file and the previous run's structure.
usage: python tools/qa_meta_runs_20261217.py OLD_RUNS_DIR NEW_RUNS_DIR OUT_CSV"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
old, new, out = map(Path, sys.argv[1:4])
fz = json.load(open(new / 'frozen_configurations.json', encoding='utf8'))['runs']
rows = []
def add(c, check, ok, detail): rows.append(dict(config=c, check=check, status='PASS' if ok else 'FAIL', detail=detail))
for r in fz:
    c = r['name']; n, o = new / c, old / c
    dig = (n / 'mm_config_sha256.txt').read_text().split()[0]
    cfg = json.load(open(n / 'mm_config.json', encoding='utf8'))
    add(c, 'digest_equals_frozen', dig == r['mm_config_sha256'], dig[:12])
    req = ['mm_metrics', 'mm_hypotheses', 'mm_predictions', 'mm_run_registry', 'mm_negative_control', 'mm_split_manifest', 'mm_recommendations', 'mm_fold_composition']
    add(c, 'required_files_present', all((n / f'{x}.parquet').exists() for x in req), ','.join(x for x in req if not (n / f'{x}.parquet').exists()) or 'all')
    reg, rego = pd.read_parquet(n / 'mm_run_registry.parquet'), pd.read_parquet(o / 'mm_run_registry.parquet')
    kf = lambda d: set(map(tuple, d[['protocol', 'fold_id']].drop_duplicates().to_numpy()))
    add(c, 'folds_equal_previous_run', kf(reg) == kf(rego), f'{len(kf(reg))} folds')
    add(c, 'registry_rows_equal_previous', len(reg) == len(rego), f'{len(reg)} vs {len(rego)}')
    m = pd.read_parquet(n / 'mm_metrics.parquet')
    add(c, 'mean_regret_finite', bool(np.isfinite(m.mean_regret.to_numpy(float)).all()), f'{len(m)} rows')
    add(c, 'metrics_config_digest_column', bool((m.config_sha256 == dig).all()), 'all rows carry the digest')
    p, po = pd.read_parquet(n / 'mm_predictions.parquet'), pd.read_parquet(o / 'mm_predictions.parquet')
    add(c, 'prediction_rows_equal_previous', len(p) == len(po), f'{len(p)} vs {len(po)}')
    nc = pd.read_parquet(n / 'mm_negative_control.parquet'); col = [x for x in nc.columns if 'mq08' in x.lower() and 'pass' in x.lower()]
    add(c, 'mq08_flag_present', bool(col), f'{nc[col[0]].sum()}/{len(nc)} folds pass' if col else 'no flag column')
    sp = pd.read_parquet(n / 'mm_split_manifest.parquet'); spo = pd.read_parquet(o / 'mm_split_manifest.parquet')
    add(c, 'split_manifest_equal_previous', sp.shape == spo.shape and sp.astype(str).equals(spo.astype(str)) if list(sp.columns) == list(spo.columns) else False, f'{sp.shape}')
D = pd.DataFrame(rows); D.to_csv(out, index=False); print(D.groupby(['check', 'status']).size().unstack(fill_value=0).to_string())
print(D[D.status == 'FAIL'].to_string())
