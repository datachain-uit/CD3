"""QA14 on release r3 (reviewer reply 14/12/2026, section 2.1).

The six sanity tests of QA14 (script section 3.5: prefix nesting, label identity, split identity, future perturbation, cutoff equality, cardinality) are tests of the
shared input pipeline (event tables -> phase features -> views), not of any model run. They are executed by the Databricks notebook of package qa14_six_tests_full_run_20261206
(qa14_full_run.py, SAMPLE_PCT = 100, read-only). This script (a) compares a fresh full run of that notebook with the 05/12 run (42 rows, 14 input digests) and
(b) binds the 204 re-run CQ seed-42 runs of release r3 to the same inputs through their run manifests (release id, data release id, download-manifest digest,
split/phase/dictionary/label versions, scenario, layout digest). usage: python tools/qa14_sanity_r3.py <old_results.csv> <new_results.csv> <old_inputs.csv> <new_inputs.csv> <manifests_dir> <out_dir>"""
import glob, json, sys
from collections import Counter
from pathlib import Path
import pandas as pd
old_r, new_r, old_i, new_i, mdir, out = sys.argv[1:7]; out = Path(out); out.mkdir(parents=True, exist_ok=True)
o, n = pd.read_csv(old_r), pd.read_csv(new_r); k = ['test_no', 'task', 'detail']
m = o.merge(n, on=k, suffixes=('_05_12', '_new'), how='outer', indicator=True)
m['same_n_checked'] = m.n_checked_05_12 == m.n_checked_new; m['same_violations'] = m.n_violations_05_12 == m.n_violations_new
m.drop(columns=['run_id_05_12', 'run_id_new', 'spark_version_05_12', 'spark_version_new', 'sample_pct_05_12', 'sample_pct_new'], errors='ignore').to_csv(out / 'qa14_results_05_12_vs_new_run.csv', index=False)
io, inn = pd.read_csv(old_i), pd.read_csv(new_i); mi = io.merge(inn, on='input', suffixes=('_05_12', '_new'), how='outer')
mi['sha256_equal'] = mi.sha256_05_12 == mi.sha256_new; mi.to_csv(out / 'qa14_inputs_05_12_vs_new_run.csv', index=False)
fields = ['release_id', 'data_release_id', 'input_download_manifest_sha256', 'split_registry_id', 'split_version', 'phase_version', 'feature_dictionary_version', 'label_rule_version',
          'label_threshold_set', 'scenario', 'static_layout_policy', 'static_feature_contract_id', 'reference_layout_sha256', 'feature_layout_sha256', 'run_purpose', 'protocol', 'seed', 'task']
rows = []
for f in sorted(glob.glob(str(Path(mdir) / '**' / '*.json'), recursive=True)):
    mf = json.load(open(f)); rows.append({'window_id': mf['window_id'], 'pipeline_id': mf['pipeline_id'], 'model_name': mf['model_name'], **{x: mf.get(x) for x in fields},
                                         'validation_path': mf.get('input_paths', {}).get('validation')})
r = pd.DataFrame(rows); ref = {x: Counter(r[x].fillna('<null>').astype(str)).most_common(1)[0][0] for x in fields}
for x in fields: r[f'{x}_equals_reference'] = r[x].fillna('<null>').astype(str) == ref[x]
r.to_csv(out / 'qa14_binding_per_run_204.csv', index=False)
u = r.groupby('model_name').agg(runs=('seed', 'size'), **{f'all_{x}_identical': (f'{x}_equals_reference', 'all') for x in fields}).reset_index()
u.insert(0, 'unit', 'CQ|' + u.model_name + '|seed42'); u.to_csv(out / 'qa14_binding_per_unit.csv', index=False)
summ = {'new_run_rows': int(len(n)), 'rows_matched_with_05_12': int((m._merge == 'both').sum()), 'rows_only_one_side': int((m._merge != 'both').sum()), 'violations_new_run': int(n.n_violations.sum()),
        'violations_05_12': int(o.n_violations.sum()), 'rows_with_different_n_checked': int((~m.same_n_checked).sum()), 'rows_with_different_violations': int((~m.same_violations).sum()),
        'inputs': int(len(mi)), 'inputs_with_equal_sha256': int(mi.sha256_equal.sum()), 'runs_bound': int(len(r)), 'reference_values': ref,
        'runs_with_any_field_different': int((~r[[f'{x}_equals_reference' for x in fields]].all(axis=1)).sum()), 'new_run_id': str(n.run_id.iloc[0]), 'old_run_id': str(o.run_id.iloc[0]), 'new_spark_version': str(n.spark_version.iloc[0])}
json.dump(summ, open(out / 'summary.json', 'w'), indent=1, ensure_ascii=False); print(json.dumps(summ, ensure_ascii=False)[:1500])
