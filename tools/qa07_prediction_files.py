"""QA07 on stored sample-level predictions (streaming: one run at a time).
Definition used (ours, because the wording of QA07 of the writer-side scenario is not in the repository; the repository only carries the QA07 note
"sum of probabilities = 1 and y_pred_index = argmax" of the r3 QA table): per prediction file
  C1 columns y_true, y_pred, prob_c0, prob_c1, prob_c2, enrollment_id_hash exist
  C2 no NaN/inf in probabilities, y_true, y_pred
  C3 every probability in [0, 1]
  C4 |sum(prob) - 1| <= 1e-4 on every row (tolerance of the QA table); max error reported; also count of rows over 1e-5
  C5 y_pred = argmax(prob) on every row without tie (ties counted separately and not failed)
  C6 no duplicate enrollment_id_hash
  C7 number of rows = n_eval_samples of the ALL row of the facts package (same window, pipeline, split, phase)
Observation only (no pass/fail): the four phases of one run and split have the same enrollment set.
usage: python run_qa07.py r3|r4"""
import hashlib, json, os, shutil, subprocess, sys, tarfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; ROOT = __import__('os').environ['TEMPO_DRIVE_ROOT_ID']; RC = ['rclone', '--drive-root-folder-id', ROOT]
MODE = sys.argv[1]; OUT = HERE / f'out_{MODE}'; OUT.mkdir(exist_ok=True); TMP = HERE / 'tmp' / MODE; TMP.mkdir(parents=True, exist_ok=True)
CLS = {'c0': 0, 'c1': 1, 'c2': 2}
if MODE == 'r3':
    runs = [dict(unit=f'CQ_{m}_seed42', regime='CQ_RAW_EARLY', task='CQ', W=w, V=v, M=m, seed=42, src=f'gdrive:CQ/L1_runs/S3_model/seed=42/r3_rerun_20261210/CQ/{w}/{v}/{m}/seed=42/run.tar.gz', facts=HERE / f'facts/r3_{m}.csv') for m in ('RNN', 'LSTM', 'GRU', 'BILSTM') for w in ('W1', 'W2', 'W3') for v in [f'V{i}' for i in range(17)]]
else:
    runs = []
    for R in ('CQ_ONLY_LABEL_PROXIES', 'CQ_NO_ASSESSMENT_SCORE', 'CQ_NO_CATALOG_COVERAGE', 'CQ_NO_COMMENT', 'LO_NO_CURRENT_GRADE', 'LO_NO_VIDEO_COVERAGE', 'LO_NO_COMMENT'):
        t = R.split('_')[0]
        for m in ('RNN', 'LSTM', 'GRU', 'BILSTM'):
            for s in (42, 43, 44):
                for w in ('W1', 'W2', 'W3'):
                    runs.append(dict(unit=f'{R}_{m}_seed{s}', regime=R, task=t, W=w, V='V0', M=m, seed=s, src=f'gdrive:cross_task_meta/r4_regimes_20261210/{R}/{t}/{w}/V0/{m}/seed={s}/run.tar.gz', facts=HERE / f'facts/r4/{R}/{m}_seed{s}/sanity_components.csv'))
facts_cache = {}
def facts_of(p):
    if p not in facts_cache:
        f = pd.read_csv(p, usecols=['window_id', 'pipeline_id', 'eval_split', 'phase_id', 'n_eval_samples']); facts_cache[p] = {(r.window_id, r.pipeline_id, r.eval_split, r.phase_id): int(r.n_eval_samples) for r in f.itertuples()}
    return facts_cache[p]
def check(run):
    rid = f"{run['unit']}|{run['W']}|{run['V']}"; d = TMP / hashlib.md5(rid.encode()).hexdigest()[:12]; shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
    subprocess.run(RC + ['copyto', run['src'], str(d / 'run.tar.gz'), '-q'], check=True)
    rows = []; enr = {}
    fx = facts_of(run['facts'])
    with tarfile.open(d / 'run.tar.gz') as t:
        for m in t.getmembers():
            if not (m.isfile() and m.name.startswith('./predictions/') and m.name.endswith('.parquet')): continue
            stem = Path(m.name).stem; sp, ph = stem.split('_'); split = 'VALIDATION' if sp == 'validation' else 'TEST'
            p = pd.read_parquet(t.extractfile(m)); n = len(p)
            need = {'y_true', 'y_pred', 'prob_c0', 'prob_c1', 'prob_c2', 'enrollment_id_hash'}; c1 = need <= set(p.columns)
            r = dict(run=rid, regime=run['regime'], unit=run['unit'], window=run['W'], pipeline=run['V'], model=run['M'], seed=run['seed'], split=split, phase=ph, n_rows=n, C1_columns=c1)
            if c1:
                P = p[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy(float)
                r['C2_finite'] = bool(np.isfinite(P).all() and p.y_true.notna().all() and p.y_pred.notna().all())
                r['C3_in_0_1'] = bool(((P >= 0) & (P <= 1)).all())
                err = np.abs(P.sum(1) - 1); r['max_abs_sum_error'] = float(np.nanmax(err)); r['rows_sum_err_gt_1e-5'] = int((err > 1e-5).sum())
                r['C4_sum_1e-4'] = bool((err <= 1e-4).all())
                mx = P.max(1, keepdims=True); ties = ((P == mx).sum(1) > 1); am = P.argmax(1); yp = p.y_pred.map(CLS).to_numpy()
                r['ties'] = int(ties.sum()); r['argmax_mismatch_rows'] = int(((yp != am) & ~ties).sum()); r['argmax_mismatch_on_ties'] = int(((yp != am) & ties).sum())
                r['C5_argmax'] = bool(r['argmax_mismatch_rows'] == 0 and not pd.isna(yp).any())
                r['duplicate_enrollment_hashes'] = int(p.enrollment_id_hash.duplicated().sum()); r['C6_no_duplicates'] = r['duplicate_enrollment_hashes'] == 0
                exp = fx.get((run['W'], run['V'], split, ph)); r['facts_n_eval_samples'] = exp; r['C7_rows_equal_facts'] = bool(exp == n)
                enr.setdefault(split, {})[ph] = hashlib.sha1(np.sort(p.enrollment_id_hash.to_numpy().astype(str)).tobytes()).hexdigest()
            r['file_pass'] = bool(all(r.get(k, False) for k in ('C1_columns', 'C2_finite', 'C3_in_0_1', 'C4_sum_1e-4', 'C5_argmax', 'C6_no_duplicates', 'C7_rows_equal_facts')))
            rows.append(r)
    obs = {sp: len(set(v.values())) == 1 for sp, v in enr.items()}
    for r in rows: r['obs_same_enrollments_across_phases_in_split'] = obs.get(r['split'])
    shutil.rmtree(d, ignore_errors=True); return rows
done = OUT / 'per_file_partial.csv'; res = []; t0 = time.time()
with ThreadPoolExecutor(3) as ex:
    for i, rr in enumerate(ex.map(check, runs)):
        res += rr
        if i % 10 == 0: pd.DataFrame(res).to_csv(done, index=False); print(i + 1, '/', len(runs), round(time.time() - t0), 's', flush=True)
df = pd.DataFrame(res); df.to_csv(OUT / f'QA07_per_file_{MODE}.csv', index=False)
S = {'mode': MODE, 'runs_checked': int(df.run.nunique()), 'runs_expected': len(runs), 'files_checked': int(len(df)), 'files_expected': len(runs) * 8, 'files_pass': int(df.file_pass.sum()), 'files_fail': int((~df.file_pass).sum()),
     'runs_with_failure': int(df[~df.file_pass].run.nunique()), 'rows_checked': int(df.n_rows.sum()), 'max_abs_sum_error': float(df.max_abs_sum_error.max()), 'rows_sum_err_gt_1e-5': int(df['rows_sum_err_gt_1e-5'].sum()),
     'ties_rows': int(df.ties.sum()), 'argmax_mismatch_rows': int(df.argmax_mismatch_rows.sum()), 'argmax_mismatch_on_ties': int(df.argmax_mismatch_on_ties.sum()), 'duplicate_hash_rows': int(df.duplicate_enrollment_hashes.sum()),
     'files_rows_ne_facts': int((~df.C7_rows_equal_facts).sum()), 'observation_files_with_different_enrollments_across_phases': int((df.obs_same_enrollments_across_phases_in_split == False).sum()),
     'failures_by_check': {c: int((~df[c]).sum()) for c in ('C1_columns', 'C2_finite', 'C3_in_0_1', 'C4_sum_1e-4', 'C5_argmax', 'C6_no_duplicates', 'C7_rows_equal_facts')}}
(OUT / f'QA07_summary_{MODE}.json').write_text(json.dumps(S, indent=1), encoding='utf-8'); print(json.dumps(S, indent=1))
