"""R4 (CQ regimes): facts of the V0 runs of one regime, with the seed 43/44 F1 pipeline (vastai_audit_regime.py = vastai_audit_shared.py with the
run's own feature_layout for the missing-mask columns and a --regime-name; cohort audit; facts package; `_r2` format), on the GPU host that ran them.
Per regime: the s_leak reference of the regime is fit once (seed 42, first model, deterministic single-thread probe, same configuration as the
main-grid reference) and copied to every other (model, seed) unit; probe fields (probe_fit_rows, s_leak_probe_n_eval, probe_score_scope) come from it.
usage: r4_facts_regimes.py REGIME [MODEL ...]"""
import hashlib, json, os, shutil, subprocess, sys, tarfile, time
from pathlib import Path
import pandas as pd

REPO = Path('/root/CD3'); PY = '/root/venv/bin/python'; SALT = Path('/root/.r4_salt')
RID = open('/root/.tempo_root').read().strip(); RC = ['rclone', '--drive-root-folder-id', RID]
SRC = 'cross_task_meta/r4_regimes_20261210'
DEST = 'gdrive:cross_task_meta/work_in_progress/r4_package_20261212/facts'
REGIME = sys.argv[1]; MODELS = sys.argv[2:] or ['RNN', 'LSTM', 'GRU', 'BILSTM']
TASK = REGIME.split('_')[0]; TIER = 'F1_RECURRENT'                      # CQ_* or LO_* regimes
DATA = Path('/root/olp/CQ') if REGIME == 'CQ_ONLY_LABEL_PROXIES' else Path(f'/root/data/{TASK}')
COHORT_DATA = Path(f'/root/data/{TASK}')
if TASK == 'LO': SALT = Path('/root/.r4_salt_lo')                     # salt of the host that ran the LO R4 runs
WORK = Path(f'/root/r4facts/{REGIME}'); WORK.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, PYTHONPATH=str(REPO), PYTHONIOENCODING='utf-8')
LOG = open('/root/r4facts/r4facts.log', 'a')
def log(m): LOG.write(time.strftime('%Y-%m-%dT%H:%M:%S ') + f'{REGIME} ' + m + '\n'); LOG.flush()
def run(cmd):
    r = subprocess.run([str(c) for c in cmd], cwd=REPO, env=env, capture_output=True, text=True)
    if r.returncode: log('FAILED ' + ' '.join(map(str, cmd))[:300] + ' :: ' + (r.stdout + r.stderr)[-1200:]); raise SystemExit(1)
    return r
def save(df, d, name): df.to_parquet(d / f'{name}.parquet', index=False); df.to_csv(d / f'{name}.csv', index=False, lineterminator='\n')
def fetch(model, seed):
    runs = WORK / f'{model}_s{seed}' / 'runs'
    if (runs.parent / 'EXTRACTED').exists(): return runs
    for W in ('W1', 'W2', 'W3'):
        dst = runs / TASK / W / 'V0' / model / f'seed={seed}'; dst.mkdir(parents=True, exist_ok=True)
        tmp = WORK / 'tmp'; shutil.rmtree(tmp, ignore_errors=True)
        subprocess.run(RC + ['copy', f'gdrive:{SRC}/{REGIME}/{TASK}/{W}/V0/{model}/seed={seed}/run.tar.gz', str(tmp), '-q'], check=True)
        with tarfile.open(tmp / 'run.tar.gz') as t: t.extractall(dst)
        assert (dst / 'run_manifest.json').exists() and len(list((dst / 'predictions').glob('*.parquet'))) == 8, str(dst)
    shutil.rmtree(WORK / 'tmp', ignore_errors=True); (runs.parent / 'EXTRACTED').write_text('ok')
    return runs
def audit(runs, model, seed, out, ref_csv=None):
    cmd = [PY, 'tools/vastai_audit_regime.py', '--task', TASK, '--regime-name', REGIME, '--data-root', DATA, '--run-root', runs, '--audit-root', out, '--model-name', model,
           '--seed', seed, '--bootstrap-repetitions', '2000', '--allow-partial']
    if ref_csv is None: cmd += ['--no-s-leak-reference']                       # fits the regime's probe (deterministic single-thread), writes canonical_s_leak
    else: cmd += ['--s-leak-reference', ref_csv, '--s-leak-source', 'copy-reference', '--skip-probe-refit', '--probe-mode', 'default_multithread']
    run(cmd)

ref_dir = WORK / 'reference'; ref_csv = ref_dir / f's_leak_reference_{REGIME}.csv'
if not ref_csv.exists():
    m0 = MODELS[0]; runs = fetch(m0, 42); out = WORK / f'{m0}_s42' / 'audit_ref'
    audit(runs, m0, 42, out)
    can = pd.read_parquet(out / TASK / m0 / 'seed=42' / 'canonical_s_leak.parquet'); ref_dir.mkdir(parents=True, exist_ok=True)
    can.to_csv(ref_csv, index=False, lineterminator='\n'); log(f's_leak reference fit: {len(can)} rows')
ref_all = pd.read_csv(ref_csv)
K = ['task', 'window_id', 'parent_pipeline', 'eval_split', 'phase_id']
ref = ref_all[K + ['probe_fit_rows', 's_leak_probe_n_eval', 'probe_score_scope']].drop_duplicates()
for FAM in MODELS:
    for seed in (42, 43, 44):
        BASE = WORK / f'{FAM}_s{seed}'; PKG = WORK / 'pkg' / f'{FAM}_seed{seed}'
        if (PKG / 'sha256sums.txt').exists(): log(f'{FAM} {seed} already built'); continue
        runs = fetch(FAM, seed); OUT = BASE / 'audit'
        if not (OUT / 'DONE').exists():
            audit(runs, FAM, seed, OUT, ref_csv); (OUT / 'DONE').write_text('ok'); log(f'{FAM} {seed} audit done')
        co = BASE / 'cohort_out' / 'V0'
        if not (co / 'summary.json').is_file():
            run([PY, 'tools/audit_prediction_course_cohort.py', '--data-root', COHORT_DATA, '--model-root', runs, '--output-root', co, '--task', TASK, '--pipeline-id', 'V0',
                 '--model-name', FAM, '--seed', seed, '--prediction-salt-file', SALT])
        log(f'{FAM} {seed} cohort done')
        run([PY, 'tools/build_facts_package_r4.py', '--kind', 'patchtst', '--task', TASK, '--model', FAM, '--seed', seed, '--audit-roots', OUT,
             '--cohort-roots', BASE / 'cohort_out', '--std-roots', runs, '--out', PKG])
        d = PKG
        san = pd.read_csv(d / 'sanity_components.csv', low_memory=False)
        san = san.drop(columns=[c for c in ('probe_fit_rows', 's_leak_probe_n_eval', 'probe_score_scope', 'model_tier', 'variant_role', 'run_purpose') if c in san.columns])
        san = san.merge(ref, on=K, how='left', validate='many_to_one'); assert int(san.probe_fit_rows.isna().sum()) == 0
        san['probe_fit_rows_source'] = 'REGIME_REFERENCE_PROBE_FIT_SEED42'; san['model_tier'] = TIER; san['variant_role'] = None; san['run_purpose'] = 'R4_REGIME_CONTROL'
        save(san, d, 'sanity_components')
        ck = pd.read_csv(d / 'checkpoint_selection.csv', low_memory=False)
        ck = ck.drop(columns=[c for c in ('model_tier', 'variant_role', 'run_purpose') if c in ck.columns]); ck['model_tier'] = TIER; ck['variant_role'] = None; ck['run_purpose'] = 'R4_REGIME_CONTROL'
        save(ck, d, 'checkpoint_selection')
        # package size check, then keep the facts and drop the runs of this unit
        shutil.rmtree(BASE / 'runs', ignore_errors=True)
        (BASE / 'EXTRACTED').unlink(missing_ok=True); shutil.rmtree(BASE / 'audit' / TASK, ignore_errors=True) if False else None
        subprocess.run(RC + ['copy', str(PKG), f'{DEST}/{REGIME}/{FAM}_seed{seed}', '-q'], check=True)
        log(f'{FAM} {seed} package built and uploaded')
log('REGIME DONE')
