"""Release r3, B-2: columns of the older fact schema for the 204 re-run CQ seed-42 recurrent runs.

In release r2 these columns (accuracy, weighted F1, ROC-AUC macro OvR, per-class F1/precision/recall/support, cross entropy,
calibration_bins, w2_strict_share) are filled only on the 8 160 rows of CQ seed-42 RNN/LSTM/GRU/BILSTM, because those runs were
first exported with the older fact schema. B-2 recomputes every column of these rows, so they are computed here from the stored
predictions with the definitions of tools/subgroups_phaseB/build_subgroup_facts.py (legacy_cols), for the ALL row and the four
seen/unseen rows of every run, split and phase. Output: work/r3_asm/legacy/<FAM>.parquet, keys window/pipeline/split/phase/axis/value.
usage: python tools/r3_legacy_cols.py --salt-file FILE [FAM ...]"""
import argparse, hashlib, os, shutil, subprocess, sys, tarfile
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from metrics_core.evaluation import classification_metrics  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument('--salt-file', required=True); ap.add_argument('fams', nargs='*'); a = ap.parse_args()
RC = ['rclone', '--drive-root-folder-id', os.environ['TEMPO_DRIVE_ROOT_ID']]
SRC = 'CQ/L1_runs/S3_model/seed=42/r3_rerun_20261210/CQ'
OUT = REPO / 'work/r3_asm/legacy'; OUT.mkdir(parents=True, exist_ok=True)
TMP = REPO / 'work/r3_legacy_tmp'
salt = Path(a.salt_file).read_bytes().decode('utf-8').rstrip('\n')
flags = pd.read_parquet(REPO / 'work/phaseB/seen_flags_CQ.parquet', columns=['window_id', 'split_name', 'phase_id', 'enrollment_id', 'seen_learner', 'seen_course'])
view = pd.read_parquet(next((REPO / 'downloads/raw_views_20261108/CQ/phase_views_v2_2').glob('*.parquet')), columns=['window', 'split', 'CQ_label_final'])
CLS = ('warning', 'average', 'good')
counts = {w: np.bincount(view[(view.window == w) & (view.split == 'train')].CQ_label_final.astype(str).map({c: i for i, c in enumerate(CLS)}).dropna().astype(int), minlength=3) for w in ('W1', 'W2', 'W3')}
del view

def legacy(y, P, strict, w):
    v = classification_metrics(y, P, train_class_counts=counts[w], s_eff=1.0, s_leak=1.0)
    cm = np.array([list(x) for x in v['confusion_matrix']], dtype=float); n = cm.sum(); d = np.diag(cm); sup = cm.sum(1); pred = cm.sum(0)
    prec = np.divide(d, pred, out=np.zeros(3), where=pred > 0); rec = np.divide(d, sup, out=np.zeros(3), where=sup > 0)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros(3), where=(prec + rec) > 0)
    try: auc = float(roc_auc_score(y, P, multi_class='ovr', average='macro', labels=[0, 1, 2]))
    except ValueError: auc = float('nan')
    ss = float(np.mean(strict)) if len(strict) else float('nan')
    return {'accuracy': float(d.sum() / n), 'f1_weighted': float((f1 * sup).sum() / n), 'per_class_f1': f1.tolist(), 'per_class_precision': prec.tolist(),
            'per_class_recall': rec.tolist(), 'per_class_support': sup.tolist(), 'roc_auc_macro_ovr': auc, 'cross_entropy': float(v['log_loss']),
            'calibration_bins': 15, 'w2_strict_share': ss if w == 'W2' else float('nan')}

for FAM in (a.fams or ['RNN', 'LSTM', 'GRU', 'BILSTM']):
    if (OUT / f'{FAM}.parquet').exists(): print(FAM, 'done'); continue
    rows = []
    for W in ('W1', 'W2', 'W3'):
        cache = {}
        for V in [f'V{i}' for i in range(17)]:
            d = TMP / 'dl'; shutil.rmtree(d, ignore_errors=True)
            subprocess.run(RC + ['copy', f'gdrive:{SRC}/{W}/{V}/{FAM}/seed=42', str(d), '-q'], check=True)
            with tarfile.open(d / 'run.tar.gz') as t:
                for m in t.getmembers():
                    if not (m.isfile() and m.name.startswith('./predictions/')): continue
                    split, phase = Path(m.name).stem.split('_'); split = split.upper()
                    p = pd.read_parquet(t.extractfile(m))
                    key = (split, phase)
                    if key not in cache:
                        f = flags[(flags.window_id == W) & (flags.split_name == split) & (flags.phase_id == phase)]
                        h = f.enrollment_id.astype(str).map(lambda e: hashlib.sha256(f'{salt}|{e}'.encode()).hexdigest())
                        cache[key] = pd.DataFrame({'l': f.seen_learner.to_numpy(), 'c': f.seen_course.to_numpy()}, index=h.to_numpy())
                    fl = cache[key].reindex(p.enrollment_id_hash.to_numpy())
                    assert not fl.isna().any().any(), (W, V, m.name)
                    y = p.y_true.map({'c0': 0, 'c1': 1, 'c2': 2}).to_numpy(); P = p[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy(float)
                    st = p[f'temporal_strict_{phase}'].to_numpy(float) if f'temporal_strict_{phase}' in p else np.array([])
                    base = {'window_id': W, 'pipeline_id': V, 'model_name': FAM, 'seed': 42, 'eval_split': split, 'phase_id': phase}
                    rows.append({**base, 'subgroup_axis': 'ALL', 'subgroup_value': 'ALL', **legacy(y, P, st, W)})
                    for axis, col in (('LEARNER', fl.l.to_numpy()), ('COURSE', fl.c.to_numpy())):
                        for val, flag in (('SEEN', 1), ('UNSEEN', 0)):
                            sel = col == flag
                            if sel.sum() == 0 or len(np.unique(y[sel])) < 2: continue   # SLICE_EMPTY / ONE_CLASS: no metrics, as in the builder
                            rows.append({**base, 'subgroup_axis': axis, 'subgroup_value': val, **legacy(y[sel], P[sel], st[sel] if len(st) else st, W)})
        print(FAM, W, 'rows', len(rows), flush=True)
    pd.DataFrame(rows).to_parquet(OUT / f'{FAM}.parquet', index=False)
shutil.rmtree(TMP, ignore_errors=True)
print('ALL LEGACY DONE')
