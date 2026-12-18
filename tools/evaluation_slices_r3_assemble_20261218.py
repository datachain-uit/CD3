"""Assemble the CQ seed-42 evaluation_slices file for release r3 from the 26/11/2026 file and the recomputed rows of the 221 re-run runs, and run the checks.
usage: python tools/evaluation_slices_r3_assemble_20261218.py --old OLD --r3 R3_SEED_LEVEL --runs DIR_WITH_RUN_PARQUETS --out OUT_DIR"""
import argparse, ast, glob, hashlib, json
from pathlib import Path
import numpy as np, pandas as pd
ap = argparse.ArgumentParser(); ap.add_argument('--old', required=True); ap.add_argument('--r3', required=True); ap.add_argument('--runs', required=True); ap.add_argument('--out', required=True)
args = ap.parse_args(); OUT = Path(args.out); OUT.mkdir(parents=True, exist_ok=True)
K = ['model_name', 'window_id', 'pipeline_id', 'eval_split', 'phase_id', 'slice']
old = pd.read_parquet(args.old); cols = list(old.columns)
new = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(args.runs + '/*.parquet')) if not Path(f).name.startswith('validate_')], ignore_index=True)
assert len(new) == 5304 and not new.duplicated(K).any(), len(new)
idx = old.reset_index().merge(new[K], on=K, how='inner')['index'].to_numpy(); assert len(idx) == 5304
out = old.copy()
nu = new.set_index(K); ou = old.set_index(K)
metric_cols = [c for c in cols if c in new.columns and c not in K]
for c in metric_cols:
    vals = nu.loc[ou.index[idx], c].to_numpy()
    if c == 'confusion_matrix':
        col = out['confusion_matrix'].to_numpy(dtype=object).copy()
        for j, i in enumerate(idx):
            cell = np.empty(3, dtype=object)
            for t, r in enumerate(ast.literal_eval(vals[j])): cell[t] = np.array(r, dtype=np.int64)
            col[i] = cell
        out['confusion_matrix'] = col
    else: out.iloc[idx, out.columns.get_loc(c)] = pd.Series(vals).astype(out[c].dtype if out[c].dtype.kind in 'fiub' else object).to_numpy() if out[c].dtype.kind in 'fiub' else vals
rec = out.model_name.isin(['RNN', 'LSTM', 'GRU', 'BILSTM']).to_numpy(); sel = np.zeros(len(out), bool); sel[idx] = True
sha = nu.loc[ou.index[idx], '_prediction_sha256'].to_numpy()
r = out.index[sel & rec]
out.loc[sel & rec, 'probability_metric_origin'] = 'RECOMPUTED_R3_SAVED_PREDICTION'
out.loc[sel & rec, 'prediction_sha256'] = pd.Series(sha, index=out.index[sel]).loc[r].to_numpy()
for a, b in (('audit_log_loss', 'log_loss'), ('audit_brier', 'brier'), ('audit_ece', 'ece'), ('audit_pr_auc_macro', 'pr_auc_macro')): out.loc[sel & rec, a] = out.loc[sel & rec, b]
out.loc[sel, 'source_package'] = 'release_r3: recomputed from the saved prediction files of the run (tools/evaluation_slices_r3_20261218.py)'
out.loc[sel, 'schema_version'] = 'r3_recomputed_slices_v1;ncols=74'
for c in cols: out[c] = out[c].astype(old[c].dtype) if str(old[c].dtype) not in ('object',) else out[c]
out = out[cols]
f = OUT / 'evaluation_slices__CQ__seed42.parquet'; out.to_parquet(f, index=False)
# ---- checks
res = []
def chk(n, ok, d=''): res.append(dict(check=n, status='PASS' if ok else 'FAIL', detail=d)); print(('PASS ' if ok else 'FAIL'), n, d, flush=True)
chk('columns: 74, same names and order as the 26/11 file', list(out.columns) == cols and len(cols) == 74)
chk('rows: 7344 (six models x 1224)', len(out) == 7344 and (out.model_name.value_counts() == 1224).all())
chk('keys unchanged and in the same row order', out[K].equals(old[K]))
chk('rows replaced: 5304 (204 B-1 runs x 24 = 4896; 17 Mantis W2 runs x 24 = 408)', int(sel.sum()) == 5304 and int((sel & rec).sum()) == 4896)
keep = ~sel
chk('2040 rows not re-run identical to the 26/11 file (all 74 columns)', int(keep.sum()) == 2040 and out[keep].reset_index(drop=True).astype(str).equals(old[keep].reset_index(drop=True).astype(str)))
r3 = pd.read_parquet(args.r3); r3 = r3[(r3.task == 'CQ') & (r3.seed == 42) & (r3.subgroup_axis == 'ALL')].set_index(['model_name', 'window_id', 'pipeline_id', 'eval_split', 'phase_id'])
allrows = out[sel & (out.slice == 'ALL').to_numpy()]
ref = r3.loc[pd.MultiIndex.from_frame(allrows[['model_name', 'window_id', 'pipeline_id', 'eval_split', 'phase_id']])]
chk('(i) ALL-slice macro_f1 equals macro_f1_after of the r3 seed-level ALL row, 1768 rows', len(allrows) == 1768 and float(np.abs(allrows.macro_f1.to_numpy(float) - ref.macro_f1_after.to_numpy(float)).max()) < 1e-9, f"max abs diff {float(np.abs(allrows.macro_f1.to_numpy(float) - ref.macro_f1_after.to_numpy(float)).max()):.2e}")
cmp = {}
for c in ('balanced_acc', 'mcc', 'kappa', 'gmean', 'log_loss', 'brier', 'ece', 's_perf', 's_nan', 's_maj_jsd', 's_ent', 's_drift', 's_eff', 's_leak', 's_san_plus', 's_cal', 's_san_plus_v2', 'acctempo_m3', 'acctempo_m4'):
    for cand in (c + '_after', {'balanced_acc': 'balanced_accuracy_after', 'kappa': 'cohen_kappa_after', 'gmean': 'gmean_recall_after', 'log_loss': 'multiclass_nll_after', 'brier': 'multiclass_brier_after', 'ece': 'top_label_ece_15_after'}.get(c, '#')):
        if cand in ref.columns:
            x = pd.to_numeric(allrows[c], errors='coerce').to_numpy(float); y = pd.to_numeric(ref[cand], errors='coerce').to_numpy(float)
            cmp[c] = float(np.nanmax(np.abs(x - y))); break
chk('other ALL-slice metrics equal the r3 seed-level "_after" columns (where the table has the column)', all(v < 1e-6 for v in cmp.values()), json.dumps({k: float(f'{v:.1e}') for k, v in cmp.items()}))
o2 = old.set_index(K); n2 = out.set_index(K)
chk('(iii) n_eval_samples of every re-run slice equals the 26/11 file', bool((n2.loc[o2.index[idx], 'n_eval_samples'].to_numpy() == o2.iloc[idx].n_eval_samples.to_numpy()).all()))
ss = out[sel].copy(); g = ss.groupby(['model_name', 'window_id', 'pipeline_id', 'eval_split', 'phase_id'])
chk('STRICT + OVERLAP samples = ALL samples in every run/split/phase', bool(g.apply(lambda d: d[d.slice != 'ALL'].n_eval_samples.sum() == d[d.slice == 'ALL'].n_eval_samples.iloc[0]).all()))
def cm(s): return np.array(json.loads(s.replace('\n', ' ').replace('array(', '').replace(')', '').replace('  ', ' ').replace(' ', ',').replace(',,', ',').replace('[,', '[').replace(',]', ']'))) if isinstance(s, str) else None
num = [c for c in metric_cols if c not in ('confusion_matrix',) and out[c].dtype.kind in 'fiub']
nanmask_new = out.iloc[idx][num].isna().to_numpy(); nanmask_old = old.iloc[idx][num].isna().to_numpy()
inf_new = int(np.isinf(out.iloc[idx][[c for c in num if out[c].dtype.kind == 'f']].to_numpy(float)).sum())
chk('empty/NaN pattern of the recomputed rows equals that of the same rows in the 26/11 file, and no infinite value', bool((nanmask_new == nanmask_old).all()) and inf_new == 0, f'{int(nanmask_new.sum())} empty cells, {int((nanmask_new != nanmask_old).sum())} differences, {inf_new} infinite')
pd.DataFrame(res).to_csv(OUT / 'checks.csv', index=False)
tab = out.groupby(['model_name', 'slice']).size().unstack().assign(total=lambda d: d.sum(axis=1)); tab.to_csv(OUT / 'rows_by_model_and_slice.csv')
tab2 = out.assign(replaced=sel).groupby('model_name').replaced.agg(['size', 'sum']).rename(columns={'size': 'rows', 'sum': 'rows_recomputed'}); tab2.to_csv(OUT / 'rows_by_model_recomputed.csv')
print(tab, tab2, sep='\n'); print('sha256', hashlib.sha256(f.read_bytes()).hexdigest())
