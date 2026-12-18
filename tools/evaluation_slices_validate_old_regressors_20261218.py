"""Check of the slice formula for the four recurrent models: recompute the ALL/STRICT/OVERLAP rows of some CQ seed-42 runs from the OLD saved prediction files
(preserved packages of 20/10/2026, the predictions the 26/11/2026 rows were built from) and compare every metric column with the 26/11/2026 rows.
usage: python tools/evaluation_slices_validate_old_regressors_20261218.py --old OLD_PARQUET --out DIR [--pipelines V0,V6,V13] [--windows W1,W2,W3]   (env TEMPO_DRIVE_ROOT_ID)"""
import argparse, glob, io, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from metrics_core.evaluation import COMPOSITE_EPS, classification_metrics
from model.metrics import calibration_metrics
from sklearn.metrics import average_precision_score
ap = argparse.ArgumentParser(); ap.add_argument('--old', required=True); ap.add_argument('--out', required=True)
ap.add_argument('--pipelines', default='V0,V6,V13'); ap.add_argument('--windows', default='W1,W2,W3'); ap.add_argument('--workers', type=int, default=4)
args = ap.parse_args(); OUT = Path(args.out); OUT.mkdir(parents=True, exist_ok=True)
BASE = 'gdrive:CQ/L1_runs/S3_model/seed=42/historical/preserved_packages_20261029/'
ROOTS = {'RNN': 'cq_rnn_historical_layout_batch2048_seed42_20261020/CQ', 'LSTM': 'cq_lstm_batch2048_full_20261018/lstm/CQ', 'GRU': 'cq_recurrent_batch2048_seed42_20261019/gru/CQ', 'BILSTM': 'cq_recurrent_batch2048_seed42_20261019/bilstm/CQ'}
CL = ('warning', 'average', 'good'); PHASES = ('P1', 'P2', 'P3', 'P4')
view = pd.read_parquet(glob.glob('downloads/raw_views_20261108/CQ/phase_views_v2_2/*.parquet')[0], columns=['window', 'split', 'CQ_label_final'])
counts = {w: np.bincount(view[(view.window == w) & (view.split == 'train')]['CQ_label_final'].astype(str).map({c: i for i, c in enumerate(CL)}).dropna().astype(int), minlength=3) for w in ('W1', 'W2', 'W3')}
old = pd.read_parquet(args.old); K = ['model_name', 'window_id', 'pipeline_id', 'eval_split', 'phase_id', 'slice']
def metric_row(y, probs, w, s_eff, s_leak):   # identical to tools/evaluation_slices_r3_20261218.py
    v = classification_metrics(y, probs, train_class_counts=counts[w], s_eff=s_eff, s_leak=s_leak)
    v['s_cal'] = max(0.0, 1.0 - float(v['ece']))
    v['s_san_plus_v2'] = float(np.prod(np.clip([v['s_nan'], v['s_maj_jsd'], v['s_cal'], v['s_drift'], v['s_eff'], v['s_leak']], COMPOSITE_EPS, 1.0)) ** (1 / 6))
    v['acctempo_m3'] = float((max(v['s_perf'], COMPOSITE_EPS) ** .6) * (max(v['s_san_plus'], COMPOSITE_EPS) ** .4))
    v['acctempo_m4'] = float((max(v['s_perf'], COMPOSITE_EPS) ** .6) * (max(v['s_san_plus_v2'], COMPOSITE_EPS) ** .4))
    return v
def run(job):
    m, w, v = job; rows = []
    for split, sp in (('VALIDATION', 'validation'), ('TEST', 'test')):
        for ph in PHASES:
            raw = subprocess.run(['rclone', 'cat', f'{BASE}{ROOTS[m]}/{w}/{v}/seed=42/predictions/{sp}_{ph}.parquet', '--drive-root-folder-id', os.environ['TEMPO_DRIVE_ROOT_ID']], capture_output=True, check=True).stdout
            p = pd.read_parquet(io.BytesIO(raw)); y = p.y_true.map({'c0': 0, 'c1': 1, 'c2': 2}).to_numpy(); pr = p[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy(float); st = p[f'temporal_strict_{ph}'].to_numpy()
            a = old[(old.model_name == m) & (old.window_id == w) & (old.pipeline_id == v) & (old.eval_split == split) & (old.phase_id == ph) & (old.slice == 'ALL')].iloc[0]
            for sl, mask in (('ALL', np.ones(len(p), bool)), ('STRICT', st == 1), ('OVERLAP', st == 0)):
                yy, pp = y[mask], pr[mask]; cal = calibration_metrics(yy, pp, np.arange(3)); pres = np.unique(yy)
                ap_ = float(np.mean([average_precision_score((yy == c).astype(int), pp[:, c]) for c in range(3) if np.any(yy == c)])) if len(pres) >= 2 else np.nan
                rows.append(dict(model_name=m, window_id=w, pipeline_id=v, eval_split=split, phase_id=ph, slice=sl, **metric_row(yy, pp, w, float(a.s_eff), float(a.s_leak)), _n=int(mask.sum()),
                                 _mc_log_loss=cal['multiclass_nll'], _mc_brier=cal['multiclass_brier'], _mc_ece=cal['top_label_ece_15'], _mc_pr_auc=ap_))
    return pd.DataFrame(rows)
jobs = [(m, w, v) for m in ROOTS for w in args.windows.split(',') for v in args.pipelines.split(',')]
with ThreadPoolExecutor(args.workers) as ex: new = pd.concat(list(ex.map(run, jobs)), ignore_index=True)
new['confusion_matrix'] = new.confusion_matrix.map(lambda c: [list(map(int, r)) for r in c])
mm = old.merge(new, on=K, suffixes=('_o', '_n')); print('rows compared', len(mm))
bad = {}; maxd = {}
for c in new.columns:
    if c in K or c.startswith('_') or c + '_o' not in mm: continue
    a, b = mm[c + '_o'], mm[c + '_n']
    if c == 'confusion_matrix':
        d = np.array([np.array([list(r) for r in x]).tolist() != y for x, y in zip(a, b)]); bad[c] = int(d.sum()); continue
    x = pd.to_numeric(a, errors='coerce').to_numpy(float); y = pd.to_numeric(b, errors='coerce').to_numpy(float)
    diff = np.where(np.isnan(x) & np.isnan(y), 0.0, np.abs(x - y)); diff = np.where(np.isnan(diff), np.inf, diff)
    for sl in ('ALL', 'STRICT', 'OVERLAP'):
        sel = (mm.slice == sl).to_numpy(); maxd[(c, sl)] = float(diff[sel].max()) if sel.any() else 0.0
res = pd.DataFrame([dict(column=c, slice=s, max_abs_diff=d) for (c, s), d in maxd.items()]); res.to_csv(OUT / 'column_max_abs_diff_by_slice.csv', index=False)
print('confusion_matrix mismatches', bad.get('confusion_matrix'))
print(res.pivot(index='column', columns='slice', values='max_abs_diff').assign(worst=lambda d: d.max(axis=1)).sort_values('worst', ascending=False).head(12).to_string())
print('n_eval_samples equal:', bool((mm.n_eval_samples_o == mm._n).all()))
for mc, oc in (('_mc_log_loss', 'log_loss'), ('_mc_brier', 'brier'), ('_mc_ece', 'ece'), ('_mc_pr_auc', 'pr_auc_macro')):
    d = (pd.to_numeric(mm[oc + '_o'], errors='coerce') - mm[mc]).abs()
    print('old', oc, 'vs model convention (model.metrics.calibration_metrics): max abs diff by slice', {sl: float(np.nanmax(d[(mm.slice == sl).to_numpy()])) for sl in ('ALL', 'STRICT', 'OVERLAP')})
print('STRICT/OVERLAP max diff over all columns:', float(res[res.slice != 'ALL'].max_abs_diff.max()), ' ALL max diff:', float(res[res.slice == 'ALL'].max_abs_diff.max()))
