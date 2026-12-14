"""QA13 ("một checkpoint, một preprocessing") on stored run archives, file level. For every run archive (release r3 re-run: 204 runs; R4: 252 runs) only the first
members of run.tar.gz are streamed (model.pt, train_history.parquet, feature_layout.json); nothing is stored. Per run:
 - sha256 of model.pt (the single checkpoint file of the run);
 - the checkpoint's embedded layout equals feature_layout.json (the preprocessing/layout the run used), and its best_epoch equals the epoch selected from train_history.parquet
   by the runner's rule (max (mean_validation_macro_f1_p1_p4, -mean_validation_cross_entropy_p1_p4), model/shared_phase.py);
 - feature_layout.json sha256 (compare with resource_per_run.feature_layout_sha256 of the facts package).
The runner trains once, restores the best state once (model/shared_phase.py:219), predicts the four validation prefixes from that model (:220-221), saves that state as model.pt
(:222-227; tools/vastai_train_shared.py:262) and predicts the four test phases with the same model object (tools/vastai_train_shared.py:278-281).
usage: python tools/qa13_checkpoint_per_run.py OUT_DIR   (python with torch; env TEMPO_DRIVE_ROOT_ID)"""
import hashlib, io, json, os, subprocess, sys, tarfile, time
from pathlib import Path
import pandas as pd, torch

OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
RC = ['rclone', '--drive-root-folder-id', os.environ['TEMPO_DRIVE_ROOT_ID']]
B1 = pd.read_csv(Path(__file__).resolve().parents[1] / 'work/r3_asm/B1_runs_204.csv')
MODELS = ['RNN', 'LSTM', 'GRU', 'BILSTM']
jobs = []
for M in MODELS:
    for W in ('W1', 'W2', 'W3'):
        for i in range(17):
            jobs.append(('r3', 'CQ', W, f'V{i}', M, 42, f'CQ/L1_runs/S3_model/seed=42/r3_rerun_20261210/CQ/{W}/V{i}/{M}/seed=42/run.tar.gz'))
for R in ('CQ_ONLY_LABEL_PROXIES', 'CQ_NO_ASSESSMENT_SCORE', 'CQ_NO_CATALOG_COVERAGE', 'CQ_NO_COMMENT', 'LO_NO_CURRENT_GRADE', 'LO_NO_VIDEO_COVERAGE', 'LO_NO_COMMENT'):
    T = R.split('_')[0]
    for M in MODELS:
        for W in ('W1', 'W2', 'W3'):
            for s in (42, 43, 44):
                jobs.append((R, T, W, 'V0', M, s, f'cross_task_meta/r4_regimes_20261210/{R}/{T}/{W}/V0/{M}/seed={s}/run.tar.gz'))
done = {}
f = OUT / 'qa13_per_run.csv'
if f.exists(): done = {tuple(r) for r in pd.read_csv(f)[['scope', 'task', 'window_id', 'pipeline_id', 'model_name', 'seed']].itertuples(index=False)}
rows = []; ALLROWS = []
def one(job):
    scope, task, W, V, M, s, path = job
    p = subprocess.Popen(RC + ['cat', f'gdrive:{path}'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    got = {}; names = []
    try:
        with tarfile.open(fileobj=p.stdout, mode='r|gz') as t:
            for m in t:
                names.append(m.name)
                if m.isfile() and m.name in ('./model.pt', './train_history.parquet', './feature_layout.json', 'model.pt', 'train_history.parquet', 'feature_layout.json'):
                    got[m.name.lstrip('./')] = t.extractfile(m).read()
                if any(n.startswith(('./predictions', 'predictions')) for n in names): break
                if len(got) == 3: break
    finally:
        p.kill(); p.wait()
    r = {'scope': scope, 'task': task, 'window_id': W, 'pipeline_id': V, 'model_name': M, 'seed': s, 'members_seen_before_predictions': ';'.join(n for n in names if not n.startswith(('./predictions', 'predictions')) and n not in ('.', './'))}
    if 'model.pt' not in got or 'feature_layout.json' not in got: r['verdict'] = 'MISSING_MEMBER'; return r
    ck = torch.load(io.BytesIO(got['model.pt']), map_location='cpu', weights_only=False)
    lay = json.loads(got['feature_layout.json'])
    if 'train_history.parquet' in got:   # member order of the archive: R4 archives hold the history before the predictions; the r3 re-run archives hold it after (not read: best_epoch is then compared with B1_runs_204.csv)
        h = pd.read_parquet(io.BytesIO(got['train_history.parquet']))
        key = list(zip(h['validation_macro_f1_mean_p1_p4'], -h['validation_cross_entropy_mean_p1_p4']))
        sel = int(h['epoch'].iloc[max(range(len(key)), key=lambda i: key[i])]); nh = len(h)
    else:
        b1 = B1[(B1.window_id == W) & (B1.pipeline_id == V) & (B1.model_name == M)]
        sel = int(b1.best_epoch.iloc[0]) if len(b1) == 1 else None; nh = int(b1.epochs_run.iloc[0]) if len(b1) == 1 else None
    r.update({'model_pt_sha256': hashlib.sha256(got['model.pt']).hexdigest(), 'model_pt_bytes': len(got['model.pt']), 'feature_layout_sha256': 'sha256:' + hashlib.sha256(got['feature_layout.json']).hexdigest(),
              'ckpt_best_epoch': int(ck['best_epoch']), 'history_selected_epoch': sel, 'n_epochs_in_history': nh, 'best_epoch_reference': 'train_history' if 'train_history.parquet' in got else 'B1_runs_204.csv', 'layout_in_ckpt_equals_file': ck['layout'] == lay,
              'ckpt_selection_objective': ck.get('selection_objective'), 'ckpt_state_scope': str(ck.get('checkpoint_state_scope'))})
    r['verdict'] = 'OK' if (r['layout_in_ckpt_equals_file'] and r['ckpt_best_epoch'] == sel) else 'MISMATCH'
    return r
t0 = time.time()
from concurrent.futures import ThreadPoolExecutor
todo = [j for j in jobs if tuple(j[:6]) not in done]
def safe(job):
    try: return one(job)
    except Exception as e: return {'scope': job[0], 'task': job[1], 'window_id': job[2], 'pipeline_id': job[3], 'model_name': job[4], 'seed': job[5], 'verdict': 'ERROR', 'error': str(e)[:200]}
with ThreadPoolExecutor(max_workers=int(os.environ.get('QA13_WORKERS', '6'))) as pool:
    for n, r in enumerate(pool.map(safe, todo)):
        rows.append(r)
        if len(rows) >= 12:
            ALLROWS.extend(rows); rows = []
            print(n + 1, len(todo), round(time.time() - t0), flush=True); pd.DataFrame(ALLROWS).to_csv(f.with_suffix('.partial.csv'), index=False)
ALLROWS.extend(rows); pd.DataFrame(ALLROWS).to_csv(f, index=False)
print('DONE')
