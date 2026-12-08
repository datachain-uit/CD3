"""Check of the split of the meta-dataset into two per-task archives (V1 to V7).

Usage: python verify_parts.py <release_dir> <archives_dir> <colstats_dir> [--tmp <dir>]
  release_dir: accepted release files (two tables, meta_column_dictionary.csv, meta_release_manifest.json of the record, sha256sums.txt, seed_level_parts/)
  archives_dir: folder with meta_dataset_r2_CQ.zip and meta_dataset_r2_LO.zip (they are unpacked into a temporary folder)
  colstats_dir: package of the per-column statistics (SHA256SUMS.txt and the four csv files)
Exit code 0 if all checks pass. Every check prints PASS or FAIL with the numbers."""
import hashlib, json, shutil, sys, tempfile, zipfile
from pathlib import Path
import numpy as np, pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq

REL, ARC, CST = (Path(a) for a in sys.argv[1:4])
TMP = Path(sys.argv[sys.argv.index('--tmp') + 1]) if '--tmp' in sys.argv else Path(tempfile.mkdtemp())
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
bad = []
def res(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + (' | ' + detail if detail else ''), flush=True)
    if not ok: bad.append(name)
TASKS = ['CQ', 'LO']
dirs = {}
for T in TASKS:
    d = TMP / f'meta_dataset_r2_{T}'
    if d.exists(): shutil.rmtree(d)
    with zipfile.ZipFile(ARC / f'meta_dataset_r2_{T}.zip') as z: z.extractall(TMP)
    dirs[T] = d
src = {k: pq.read_table(REL / f'meta_dataset_{k}.parquet') for k in ('seed_level', 'seed_agg')}
part = {(k, T): pq.read_table(dirs[T] / f'meta_dataset_{k}_{T}.parquet') for k in src for T in TASKS}
# V1
exp = {'seed_level': (36720, 561), 'seed_agg': (12240, 1797)}
ok = all((part[(k, T)].num_rows, part[(k, T)].num_columns) == exp[k] for k in src for T in TASKS)
res('V1 rows and columns of the four tables', ok, '; '.join(f'{k}_{T}={part[(k, T)].num_rows}x{part[(k, T)].num_columns}' for k in src for T in TASKS))
res('V1 rows of the two source tables', (src['seed_level'].num_rows, src['seed_agg'].num_rows) == (73440, 24480), f"{src['seed_level'].num_rows}, {src['seed_agg'].num_rows}")
# V2
ok = True
for k in src:
    for T in TASKS:
        a, b = src[k].schema, part[(k, T)].schema
        same = a.names == b.names and all(x.type == y.type for x, y in zip(a, b))
        ok &= same
res('V2 column names, order and types equal to the source tables', ok)
# V3, V4
def same_column(a, b):
    a, b = a.combine_chunks() if isinstance(a, pa.ChunkedArray) else a, b.combine_chunks() if isinstance(b, pa.ChunkedArray) else b
    if a.type != b.type or len(a) != len(b): return False
    if not a.is_null().equals(b.is_null()): return False
    if pa.types.is_floating(a.type):
        x = np.ascontiguousarray(a.fill_null(0).to_numpy(zero_copy_only=False)); y = np.ascontiguousarray(b.fill_null(0).to_numpy(zero_copy_only=False))
        return x.dtype == y.dtype and bool(np.array_equal(x.view(np.uint8), y.view(np.uint8)))
    if pa.types.is_null(a.type): return True
    return bool(a.equals(b))
def check_merge(k, keys, label):
    cat = pa.concat_tables([part[(k, T)] for T in TASKS])
    s = src[k]
    def order(t):
        idx = pc.sort_indices(t, sort_keys=[(c, 'ascending') for c in keys]); return t.take(idx)
    s2, c2 = order(s), order(cat)
    n_bad = [n for n in s.column_names if not same_column(s2[n], c2[n])]
    n_keys = s.group_by(keys).aggregate([]).num_rows
    res(label, not n_bad and s2.num_rows == c2.num_rows and n_keys == s.num_rows, f'{len(n_bad)} columns differ' + (f': {n_bad[:5]}' if n_bad else '') + f'; distinct keys {n_keys} of {s.num_rows} rows')
check_merge('seed_level', ['meta_obs_id'], 'V3 seed-level tables of the two parts concatenated and sorted by meta_obs_id equal the accepted table, cell by cell (bitwise for floats)')
check_merge('seed_agg', ['task', 'window_id', 'pipeline_id', 'model_name', 'eval_split', 'phase_id', 'subgroup_axis', 'subgroup_value'], 'V4 aggregated tables of the two parts concatenated and sorted by the eight key columns equal the accepted table, cell by cell')
# V5
listed = {}
for line in (REL / 'sha256sums.txt').read_text(encoding='utf-8').splitlines():
    if line.strip(): h, n = line.split(None, 1); listed[n.strip().lstrip('*')] = h
n_ok = n_tot = 0
for T in TASKS:
    for p in sorted((dirs[T] / 'seed_level_parts').glob('*.parquet')):
        n_tot += 1; n_ok += listed.get('seed_level_parts/' + p.name) == sha(p)
    pm = json.loads((dirs[T] / 'seed_level_parts' / 'parts_manifest.json').read_text(encoding='utf-8'))
    files_here = sorted(p.name for p in (dirs[T] / 'seed_level_parts').glob('*.parquet'))
    res(f'V5 parts_manifest of {T} lists exactly the {len(files_here)} part files and their sha256', [x['file'] for x in pm['parts']] == files_here and all(x['sha256'] == sha(dirs[T] / 'seed_level_parts' / x['file']) for x in pm['parts']))
res('V5 the 30 part files equal the sha256 of the accepted sha256sums.txt', n_tot == 30 and n_ok == 30, f'{n_ok}/{n_tot}')
# V6
ok = True; det = []
for T in TASKS:
    for n, s_ in (('meta_column_dictionary.csv', REL / 'meta_column_dictionary.csv'), ('meta_release_manifest.json', REL / 'meta_release_manifest.json')):
        e = sha(dirs[T] / n) == sha(s_); ok &= e; det.append(f'{T}/{n}:{e}')
res('V6 copied files equal their sources (dictionary, manifest)', ok, ' '.join(det))
qa = [REL.parent.parent / 'GD5_meta_release_r2_qa_outcomes_v5_20261128' / 'team' / 'qa_outcomes_release_r2.csv']
if qa[0].exists(): res('V6 qa_outcomes equals its source', all(sha(dirs[T] / 'qa_outcomes_release_r2_v5.csv') == sha(qa[0]) for T in TASKS))
else: print('NOTE V6 qa_outcomes source not found next to the release folder; compare by hand')
# V7
lst = {}
for line in (CST / 'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
    if line.strip(): h, n = line.split(None, 1); lst[n.strip().lstrip('*')] = h
ok = True; det = []
for T in TASKS:
    for k in ('seed_level', 'seed_agg'):
        n = f'column_statistics_{k}_{T}.csv'; e = lst.get(n) == sha(dirs[T] / n); ok &= e; det.append(f'{n}:{e}')
res('V7 four statistics files equal the sha256 of the writer package', ok, ' '.join(det))
# own lists
for T in TASKS:
    ok = True
    for line in (dirs[T] / 'SHA256SUMS.txt').read_text(encoding='utf-8').splitlines():
        h, n = line.split(None, 1); ok &= sha(dirs[T] / n.strip()) == h
    res(f'own SHA256SUMS.txt of {T} matches its folder', ok)
print('ALL PASS' if not bad else f'FAILED: {len(bad)}')
sys.exit(1 if bad else 0)
