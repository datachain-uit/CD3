"""B-2 (release r3), subgroup rows of the 204 re-run CQ seed-42 recurrent runs, on this PC.

Per model family: download the 51 run archives of the re-run from the shared drive, keep only the 8 prediction files of each run
(layout <tmp>/<W>/<V>/<split>_<P>.parquet), download the facts package of the family (sanity_components.csv, the ALL rows),
run tools/subgroups_phaseB/build_subgroup_facts.py (same builder as the release, seen flags rebuilt and checked against the
accepted QA), upload the unit folder to the shared drive with rclone check, remove the temporary files.
Root folder id from TEMPO_DRIVE_ROOT_ID; the prediction salt of the re-run host from --salt-file (not printed).
usage: python tools/r3_b2_subgroups_local.py --salt-file FILE [FAM ...]"""
import argparse, json, os, shutil, subprocess, sys, tarfile, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(); ap.add_argument('--salt-file', required=True); ap.add_argument('--tmp', default=str(REPO / 'work/r3_b2_tmp')); ap.add_argument('fams', nargs='*')
a = ap.parse_args()
RC = ['rclone', '--drive-root-folder-id', os.environ['TEMPO_DRIVE_ROOT_ID']]
SRC = 'CQ/L1_runs/S3_model/seed=42/r3_rerun_20261210/CQ'
PKG = 'CQ/L2_facts/fact_exports/cq_f1_recurrent_v0_v16_full_facts_seed42_r3_20261211'
DEST = 'gdrive:cross_task_meta/work_in_progress/r3_20261210/B2_subgroups'
OUT = REPO / 'work/r3_b2_subgroups'; OUT.mkdir(parents=True, exist_ok=True)
LOG = open(OUT / 'run.log', 'a', encoding='utf-8')
def log(m): LOG.write(time.strftime('%Y-%m-%dT%H:%M:%S ') + m + '\n'); LOG.flush(); print(m, flush=True)

for FAM in (a.fams or ['RNN', 'LSTM', 'GRU', 'BILSTM']):
    unit = OUT / f'CQ_{FAM}_seed42_r3'
    if (unit / 'summary.json').exists() and json.loads((unit / 'summary.json').read_text()).get('status', '').startswith('PASS'):
        log(f'{FAM} already done'); continue
    tmp = Path(a.tmp) / FAM; shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    for W in ('W1', 'W2', 'W3'):
        for V in [f'V{i}' for i in range(17)]:
            d = tmp / '_dl'; shutil.rmtree(d, ignore_errors=True)
            subprocess.run(RC + ['copy', f'gdrive:{SRC}/{W}/{V}/{FAM}/seed=42', str(d), '-q'], check=True)
            dst = tmp / W / V; dst.mkdir(parents=True, exist_ok=True)
            with tarfile.open(d / 'run.tar.gz') as t:
                for m in t.getmembers():
                    if m.isfile() and m.name.startswith('./predictions/'):
                        m.name = Path(m.name).name; t.extract(m, dst)
            assert len(list(dst.glob('*.parquet'))) == 8, (W, V)
    shutil.rmtree(tmp / '_dl', ignore_errors=True)
    facts = tmp / 'facts'; subprocess.run(RC + ['copy', f'gdrive:{PKG}/{FAM}', str(facts), '--include', 'sanity_components.csv', '-q'], check=True)
    log(f'{FAM} predictions and facts ready')
    r = subprocess.run([sys.executable, str(REPO / 'tools/subgroups_phaseB/build_subgroup_facts.py'), '--task', 'CQ', '--model', FAM, '--seed', '42',
                        '--pred-glob', f'{tmp.as_posix()}/{{W}}/{{V}}/{{split}}_{{P}}.parquet', '--facts', str(facts / 'sanity_components.csv'),
                        '--salt-files', a.salt_file, '--out', str(unit)], cwd=REPO, capture_output=True, text=True,
                       env=dict(os.environ, PYTHONIOENCODING='utf-8'))
    s = json.loads((unit / 'summary.json').read_text()) if (unit / 'summary.json').exists() else {}
    log(f"{FAM} builder rc={r.returncode} status={s.get('status')} rows={s.get('rows')}/{s.get('expected_rows')} " + (r.stderr[-300:] if r.returncode else ''))
    if r.returncode or not str(s.get('status', '')).startswith('PASS'):
        log(f'{FAM} STOP: builder did not pass'); raise SystemExit(1)
    subprocess.run(RC + ['copy', str(unit), f'{DEST}/CQ_{FAM}_seed42_r3', '-q'], check=True)
    chk = subprocess.run(RC + ['check', str(unit), f'{DEST}/CQ_{FAM}_seed42_r3', '--one-way'], capture_output=True, text=True)
    log(f'{FAM} uploaded check_rc={chk.returncode}')
    shutil.rmtree(tmp, ignore_errors=True)
log('ALL SUBGROUPS DONE')
