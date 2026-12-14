"""R4: subgroup rows (5 subgroups) of the V0 runs of a regime, on this PC. One unit = (regime, model, seed) = 3 runs (W1-W3).
Per unit: download the 3 run archives of the regime from the shared drive (only the 8 prediction files are kept), the facts package of the unit
(sanity_components.csv = ALL rows, from r4_facts_regimes.py), run tools/subgroups_phaseB/build_subgroup_facts.py with --regime, upload the unit folder
with rclone check, remove the temporary files. Root folder id from TEMPO_DRIVE_ROOT_ID; salt files are read, never printed.
usage: python tools/r4_subgroups_local.py --salt-cq FILE --salt-lo FILE REGIME [REGIME ...]"""
import argparse, json, os, shutil, subprocess, sys, tarfile, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser(); ap.add_argument('--salt-cq', required=True); ap.add_argument('--salt-lo', required=True)
ap.add_argument('--tmp', default=str(REPO / 'work/r4_sub_tmp')); ap.add_argument('regimes', nargs='+')
a = ap.parse_args()
_rid = os.environ.get('TEMPO_DRIVE_ROOT_ID') or open('/root/.tempo_root').read().strip()
RC = ['rclone', '--drive-root-folder-id', _rid]
SRC = 'cross_task_meta/r4_regimes_20261210'
FACTS = 'cross_task_meta/work_in_progress/r4_package_20261212/facts'
DEST = 'gdrive:cross_task_meta/work_in_progress/r4_package_20261212/subgroups'
OUT = REPO / 'work/r4_sub'; OUT.mkdir(parents=True, exist_ok=True)
LOG = open(OUT / 'run.log', 'a', encoding='utf-8')
def log(m): LOG.write(time.strftime('%Y-%m-%dT%H:%M:%S ') + m + '\n'); LOG.flush(); print(m, flush=True)

for REG in a.regimes:
    task = REG.split('_')[0]; salt = a.salt_cq if task == 'CQ' else a.salt_lo
    for FAM in ('RNN', 'LSTM', 'GRU', 'BILSTM'):
        for seed in (42, 43, 44):
            name = f'{REG}_{FAM}_seed{seed}'; unit = OUT / name
            if (unit / 'summary.json').exists() and json.loads((unit / 'summary.json').read_text()).get('status', '').startswith('PASS'):
                continue
            tmp = Path(a.tmp) / name; shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
            for W in ('W1', 'W2', 'W3'):
                d = tmp / '_dl'; shutil.rmtree(d, ignore_errors=True)
                subprocess.run(RC + ['copy', f'gdrive:{SRC}/{REG}/{task}/{W}/V0/{FAM}/seed={seed}/run.tar.gz', str(d), '-q'], check=True)
                dst = tmp / W / 'V0'; dst.mkdir(parents=True, exist_ok=True)
                with tarfile.open(d / 'run.tar.gz') as t:
                    for m in t.getmembers():
                        if m.isfile() and m.name.startswith('./predictions/'):
                            m.name = Path(m.name).name; t.extract(m, dst)
                assert len(list(dst.glob('*.parquet'))) == 8, (name, W)
            shutil.rmtree(tmp / '_dl', ignore_errors=True)
            while subprocess.run(RC + ['lsf', f'gdrive:{FACTS}/{REG}/{FAM}_seed{seed}/sha256sums.txt'], capture_output=True, text=True).stdout.strip() == '': time.sleep(120)   # wait for the facts package of the unit
            facts = tmp / 'facts'; subprocess.run(RC + ['copy', f'gdrive:{FACTS}/{REG}/{FAM}_seed{seed}', str(facts), '--include', 'sanity_components.csv', '-q'], check=True)
            r = subprocess.run([sys.executable, str(REPO / 'tools/subgroups_phaseB/build_subgroup_facts.py'), '--task', task, '--model', FAM, '--seed', str(seed),
                                '--pred-glob', f'{tmp.as_posix()}/{{W}}/{{V}}/{{split}}_{{P}}.parquet', '--facts', str(facts / 'sanity_components.csv'),
                                '--salt-files', salt, '--out', str(unit), '--pipelines', 'V0', '--regime', REG], cwd=REPO, capture_output=True, text=True,
                               env=dict(os.environ, PYTHONIOENCODING='utf-8'))
            s = json.loads((unit / 'summary.json').read_text()) if (unit / 'summary.json').exists() else {}
            log(f"{name} builder rc={r.returncode} status={s.get('status')} rows={s.get('rows')}/{s.get('expected_rows')} " + (r.stderr[-400:] if r.returncode else ''))
            if r.returncode or not str(s.get('status', '')).startswith('PASS'):
                log(f'{name} STOP: builder did not pass'); raise SystemExit(1)
            subprocess.run(RC + ['copy', str(unit), f'{DEST}/{name}', '-q'], check=True)
            chk = subprocess.run(RC + ['check', str(unit), f'{DEST}/{name}', '--one-way'], capture_output=True, text=True)
            log(f'{name} uploaded check_rc={chk.returncode}')
            shutil.rmtree(tmp, ignore_errors=True)
log('SUBGROUPS DONE ' + ' '.join(a.regimes))
