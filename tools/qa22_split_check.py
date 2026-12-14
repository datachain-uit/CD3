"""QA22 (split label-time order and evaluation size) with the repo function tempo_fix/split_v2.qa22 on the split registries of CQ V2.2 and LO V3.1.
Inputs (read-only): the window-level registries split_registry_cq_v2_2.csv and split_registry_lo_v3_1.csv (L0_registry/registry/split/split_registry_20261108)
and, for agreement, the earlier evidence tables (CQ m07_split_evidence_received_20261107/split_registry.csv, LO lo_split_evidence_20261106/split_registry_source.csv).
Per (task x window): (1) qa22 on the registry table as stored (end_order_ok is the producer's value); (2) qa22 with end_order_ok RECOMPUTED from stored dates
(tau_w <= min_evaluation_end_utc: tau_w is the latest TRAIN offering_end_date, min_evaluation_end_utc the earliest VALIDATION/TEST offering_end_date).
The function and the registry are not modified; nothing is inferred from other releases. usage: python tools/qa22_split_check.py"""
import hashlib, json, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'work/rp'))
from tempo_fix import split_v2
SRC = split_v2.__file__
OUT = ROOT / 'work/qa22_s0g3'; OUT.mkdir(parents=True, exist_ok=True)
REG = {'CQ': ROOT / 'work/qa22_s0g3/reg/CQ/split_registry_20261108/split_registry_cq_v2_2.csv', 'LO': ROOT / 'work/qa22_s0g3/reg/LO/split_registry_20261108/split_registry_lo_v3_1.csv'}
EARLIER = {'CQ': ROOT / 'CQ/resuilt/m07_split_evidence_received_20261107/split_registry.csv', 'LO': ROOT / 'LO/resuilt/lo_split_evidence_20261106/split_registry_source.csv'}
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
rows = []; summary = {'qa22_function': 'tempo_fix/split_v2.py::qa22', 'split_v2_sha256': sha(SRC), 'tasks': {}}
for task in ('CQ', 'LO'):
    for kind, path in (('registry_20261108', REG[task]), ('earlier_evidence', EARLIER[task])):
        r = pd.read_csv(path); a = r.rename(columns={'n_enrollments_validation': 'n_enrollments_val'}).copy()
        a['tau_w_d'] = pd.to_datetime(a['tau_w']); a['min_eval_end_d'] = pd.to_datetime(a['min_evaluation_end_utc'])
        stored_ok, d_stored = split_v2.qa22(a)
        b = a.copy(); b['end_order_ok_stored'] = b['end_order_ok']; b['end_order_ok'] = b['tau_w_d'] <= b['min_eval_end_d']
        recomp_ok, d_rec = split_v2.qa22(b)
        for i, w in a.iterrows():
            rows.append({'task': task, 'registry': kind, 'registry_sha256': sha(path), 'window_id': w['window_id'], 'split_version': w.get('split_version'),
                         'tau_w': w['tau_w'], 'min_evaluation_end_utc': w['min_evaluation_end_utc'], 'n_enrollments_val': int(w['n_enrollments_val']), 'n_enrollments_test': int(w['n_enrollments_test']),
                         'end_order_ok_stored': bool(w['end_order_ok']), 'end_order_ok_recomputed_from_dates': bool(b.loc[i, 'end_order_ok']),
                         'qa22_ok_function_on_stored': bool(d_stored.loc[i, 'qa22_ok']), 'qa22_ok_function_on_recomputed': bool(d_rec.loc[i, 'qa22_ok']), 'qa22_ok_producer_column': bool(w['qa22_ok'])})
        summary['tasks'][f'{task}:{kind}'] = {'registry_sha256': sha(path), 'passed_function_on_stored': bool(stored_ok), 'passed_function_on_recomputed': bool(recomp_ok), 'windows': int(len(a))}
df = pd.DataFrame(rows); df.to_csv(OUT / 'qa22_per_task_window.csv', index=False)
summary['all_pass_primary_registry'] = bool(df[df.registry == 'registry_20261108'][['qa22_ok_function_on_stored', 'qa22_ok_function_on_recomputed']].all().all())
summary['producer_vs_function_agree'] = bool((df.qa22_ok_function_on_stored == df.qa22_ok_producer_column).all())
(OUT / 'qa22_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
print(df[['task', 'registry', 'window_id', 'tau_w', 'min_evaluation_end_utc', 'n_enrollments_val', 'n_enrollments_test', 'end_order_ok_stored', 'end_order_ok_recomputed_from_dates', 'qa22_ok_function_on_stored', 'qa22_ok_function_on_recomputed']].to_string()); print(json.dumps(summary, indent=1))
