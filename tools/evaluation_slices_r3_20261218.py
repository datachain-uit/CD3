"""Recompute the ALL / STRICT / OVERLAP evaluation-slice rows (74-column schema of the 26/11/2026 delivery) of the CQ seed-42 runs that were re-run in release r3.
Slice metrics come from the saved prediction files with metrics_core.evaluation.classification_metrics (the function of the subgroup facts builder,
tools/subgroups_phaseB/build_subgroup_facts.py); s_eff and s_leak are copied from the run's row of the r3 seed-level table. STRICT = temporal_strict_<phase> == 1, OVERLAP == 0.
usage: python tools/evaluation_slices_r3_20261218.py --old OLD_PARQUET --r3 R3_SEED_LEVEL --out DIR [--mantis-tars DIR] [--drive-root-id ID] [--workers 4]
       [--only MODEL:W:V,...] [--validate-unchanged V1,V2,...]  (the second mode recomputes pipelines whose predictions are unchanged and compares every column with the old rows)"""
import argparse, glob, hashlib, io, json, os, subprocess, sys, tarfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from metrics_core.evaluation import COMPOSITE_EPS, classification_metrics

ap = argparse.ArgumentParser()
ap.add_argument('--old', required=True); ap.add_argument('--r3', required=True); ap.add_argument('--out', required=True)
ap.add_argument('--mantis-tars'); ap.add_argument('--drive-root-id', default=os.environ.get('TEMPO_DRIVE_ROOT_ID', ''))
ap.add_argument('--workers', type=int, default=4); ap.add_argument('--only'); ap.add_argument('--validate-unchanged')
ap.add_argument('--view-glob', default='downloads/raw_views_20261108/CQ/phase_views_v2_2/*.parquet')
args = ap.parse_args()
OUT = Path(args.out); (OUT / 'runs').mkdir(parents=True, exist_ok=True)
CL = ('warning', 'average', 'good'); SPLITS = (('VALIDATION', 'validation'), ('TEST', 'test')); PHASES = ('P1', 'P2', 'P3', 'P4'); SLICES = ('ALL', 'STRICT', 'OVERLAP')
view = pd.read_parquet(glob.glob(args.view_glob)[0], columns=['window', 'split', 'CQ_label_final'])
counts = {w: np.bincount(view[(view.window == w) & (view.split == 'train')]['CQ_label_final'].astype(str).map({c: i for i, c in enumerate(CL)}).dropna().astype(int), minlength=3) for w in ('W1', 'W2', 'W3')}
del view
old = pd.read_parquet(args.old)
K = ['model_name', 'window_id', 'pipeline_id', 'eval_split', 'phase_id', 'slice']
r3 = pd.read_parquet(args.r3, columns=None)
r3 = r3[(r3.task == 'CQ') & (r3.seed == 42) & (r3.subgroup_axis == 'ALL')].set_index(['model_name', 'window_id', 'pipeline_id', 'eval_split', 'phase_id'])

def metric_row(y, probs, w, s_eff, s_leak):
    v = classification_metrics(y, probs, train_class_counts=counts[w], s_eff=s_eff, s_leak=s_leak)
    v['s_cal'] = max(0.0, 1.0 - float(v['ece']))
    v['s_san_plus_v2'] = float(np.prod(np.clip([v['s_nan'], v['s_maj_jsd'], v['s_cal'], v['s_drift'], v['s_eff'], v['s_leak']], COMPOSITE_EPS, 1.0)) ** (1 / 6))
    v['acctempo_m3'] = float((max(v['s_perf'], COMPOSITE_EPS) ** .6) * (max(v['s_san_plus'], COMPOSITE_EPS) ** .4))
    v['acctempo_m4'] = float((max(v['s_perf'], COMPOSITE_EPS) ** .6) * (max(v['s_san_plus_v2'], COMPOSITE_EPS) ** .4))
    return v

def read_members(opener, prefix):
    got = {}
    with opener() as tf:
        for m in tf:
            n = m.name.lstrip('./')
            if '/predictions/' in '/' + n and n.endswith('.parquet') and m.isfile():
                stem = Path(n).stem
                if stem.split('_')[0] in ('validation', 'test') and stem.split('_')[1] in PHASES:
                    got[stem] = tf.extractfile(m).read()
    return got

def fetch(model, w, v):
    if model == 'MANTIS_V2':
        path = f'{args.mantis_tars}/mantis_cq_W2_{v}_seed42_rerun.tar.gz'
        src = f'mantis_cq_W2_{v}_seed42_rerun.tar.gz'
        return read_members(lambda: tarfile.open(path, 'r:gz'), None), src
    src = f'CQ/L1_runs/S3_model/seed=42/r3_rerun_20261210/CQ/{w}/{v}/{model}/seed=42/run.tar.gz'
    p = subprocess.Popen(['rclone', 'cat', f'gdrive:{src}', '--drive-root-folder-id', args.drive_root_id], stdout=subprocess.PIPE)
    try:
        got = read_members(lambda: tarfile.open(fileobj=p.stdout, mode='r|gz'), None)
    finally:
        p.stdout.close(); p.wait()
    return got, src

def process(model, w, v):
    target = OUT / 'runs' / f'{model}_{w}_{v}.parquet'
    if target.exists() and not args.validate_unchanged:
        return model, w, v, 'cached'
    got, src = fetch(model, w, v)
    if len(got) != 8: raise RuntimeError(f'{model} {w} {v}: {len(got)} prediction files')
    rows = []; files = []
    for split, sp in SPLITS:
        for ph in PHASES:
            raw = got[f'{sp}_{ph}']; p = pd.read_parquet(io.BytesIO(raw))
            files.append(dict(model=model, window=w, pipeline=v, file=f'{sp}_{ph}.parquet', source=src, rows=len(p), sha256=hashlib.sha256(raw).hexdigest()))
            ref = r3.loc[(model, w, v, split, ph)]
            if len(p) != int(ref.n_eval_samples): raise RuntimeError(f'{model} {w} {v} {split} {ph}: rows {len(p)} != {int(ref.n_eval_samples)}')
            y = p.y_true.map({'c0': 0, 'c1': 1, 'c2': 2}).to_numpy(); pr = p[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy(float)
            st = p[f'temporal_strict_{ph}'].to_numpy()
            if not np.isin(st, [0, 1]).all(): raise RuntimeError('invalid strict flag')
            s_eff, s_leak = float(ref.s_eff_after), float(ref.s_leak_after)
            for sl, mask in (('ALL', np.ones(len(p), bool)), ('STRICT', st == 1), ('OVERLAP', st == 0)):
                vals = metric_row(y[mask], pr[mask], w, s_eff, s_leak)
                rows.append(dict(model_name=model, window_id=w, pipeline_id=v, eval_split=split, phase_id=ph, slice=sl, **vals,
                                 _n=int(mask.sum()), _prediction_sha256=files[-1]['sha256'], _ev=float(vals['macro_f1']) if sl == 'ALL' else None))
    res = pd.DataFrame(rows); res['confusion_matrix'] = res.confusion_matrix.map(str)
    res.to_parquet(OUT / 'runs' / (target.name if not args.validate_unchanged else f'validate_{target.name}'), index=False)
    pd.DataFrame(files).to_csv(OUT / 'runs' / (target.stem + '_files.csv'), index=False)
    return model, w, v, 'done'

if args.validate_unchanged:
    jobs = [('MANTIS_V2', 'W2', v) for v in args.validate_unchanged.split(',')]
else:
    runs = old[old.slice == 'ALL'][['model_name', 'window_id', 'pipeline_id']].drop_duplicates()
    sel = runs[runs.model_name.isin(['RNN', 'LSTM', 'GRU', 'BILSTM']) | ((runs.model_name == 'MANTIS_V2') & (runs.window_id == 'W2'))]
    jobs = [tuple(r) for r in sel.itertuples(index=False, name=None)]
    if args.only: jobs = [j for j in jobs if ':'.join(j) in args.only.split(',')]
print('jobs', len(jobs), flush=True)
with ThreadPoolExecutor(args.workers) as ex:
    futs = {ex.submit(process, *j): j for j in jobs}
    for f in as_completed(futs):
        print(f.result() if not f.exception() else ('ERROR', futs[f], repr(f.exception())), flush=True)
