"""Build the two per-task archives of the meta-dataset (rows of one task of the two accepted tables; no value is recomputed).

Usage: python build_parts.py <release_dir> <colstats_dir> <out_dir> <qa_outcomes_csv>
  release_dir: folder with the accepted release files (the two tables, meta_column_dictionary.csv, the manifest, qa_outcomes_release_r2_v5.csv, seed_level_parts/)
  colstats_dir: folder of column_statistics_r2_by_part (four csv files, README.md, SHA256SUMS.txt)
  qa_outcomes_csv: the accepted table of check outcomes (copied as qa_outcomes_release_r2_v5.csv)
  out_dir: folder that receives meta_dataset_r2_CQ.zip and meta_dataset_r2_LO.zip (and the unpacked folders)
"""
import hashlib, json, shutil, sys, zipfile
from pathlib import Path
import pyarrow as pa, pyarrow.compute as pc, pyarrow.parquet as pq

REL, CST, OUT, QA = (Path(a) for a in sys.argv[1:5])
TASKS = ['CQ', 'LO']
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
tabs = {'seed_level': REL / 'meta_dataset_seed_level.parquet', 'seed_agg': REL / 'meta_dataset_seed_agg.parquet'}
src_sha = {k: sha(v) for k, v in tabs.items()}
tables = {k: pq.read_table(v) for k, v in tabs.items()}
parts_manifest = json.loads((REL / 'seed_level_parts' / 'parts_manifest.json').read_text(encoding='utf-8'))
README = """# Meta-dataset r2, part {T}

This folder holds the rows of task {T} of the two tables of the meta-dataset release `CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r2`, with the files that go with them.
It is one of two parts (`CQ`: early course-quality prediction; `LO`: early learning-outcome prediction). The parts are selections of rows by the column `task`; no value was recomputed.

## Files

| File | Content |
|---|---|
| `meta_dataset_seed_level_{T}.parquet` | {n1:,} rows, {c1} columns: the rows with `task == '{T}'` of `meta_dataset_seed_level.parquet` (one row per run, phase and subgroup slice) |
| `meta_dataset_seed_agg_{T}.parquet` | {n2:,} rows, {c2:,} columns: the rows with `task == '{T}'` of `meta_dataset_seed_agg.parquet` (aggregated over seeds) |
| `seed_level_parts/` | the {np} part files of the seed-level table that belong to {T}, copied byte for byte, and `parts_manifest.json` that lists these {np} files |
| `meta_column_dictionary.csv` | dictionary of the columns (byte-identical to the release) |
| `meta_release_manifest.json` | manifest of the release (byte-identical to the file of the data record: machine paths replaced) |
| `qa_outcomes_release_r2_v5.csv` | results of the quality checks, version 5 (byte-identical) |
| `column_statistics_seed_level_{T}.csv`, `column_statistics_seed_agg_{T}.csv` | per-column statistics of the two tables of this part ({c1} and {c2:,} rows); see below |
| `PART_MANIFEST.json` | release id, task, selection rule, sha256 of the two source tables, rows and columns of the two tables of the part, sha256 of every file of this folder except `PART_MANIFEST.json` and `SHA256SUMS.txt`, version of the parquet writer |
| `SHA256SUMS.txt` | sha256 of every file of this folder except itself |

## How to read

The parquet files keep the column order and the data types of the source tables. `pandas.read_parquet(...)` or `pyarrow.parquet.read_table(...)` reads them. To rebuild a complete table, concatenate the table of this part and the table of the other part: the result equals the table of the release `meta_dataset_seed_level.parquet` (sorted by `meta_obs_id`) or `meta_dataset_seed_agg.parquet` (sorted by the eight key columns `task`, `window_id`, `pipeline_id`, `model_name`, `eval_split`, `phase_id`, `subgroup_axis`, `subgroup_value`), cell by cell.

## Per-column statistics

The two `column_statistics_*` tables describe each column of the two tables of this part. The columns are described in the file `README.md` of the package of the statistics, reproduced here:

{CS}

## See also

`README_DATA.md` of the data record (layout of the record, source data, differences from the accepted packages) and the licence in `DATA-LICENSE.md` (GNU General Public License v3.0 only).
"""
OUT.mkdir(parents=True, exist_ok=True)
for T in TASKS:
    d = OUT / f'meta_dataset_r2_{T}'
    if d.exists(): shutil.rmtree(d)
    (d / 'seed_level_parts').mkdir(parents=True)
    sel = {}
    for k, t in tables.items():
        m = pc.equal(t['task'], pa.scalar(T)); sel[k] = t.filter(m)
        pq.write_table(sel[k], d / f'meta_dataset_{k}_{T}.parquet', compression='snappy', row_group_size=len(sel[k]))
    plist = [p for p in parts_manifest['parts'] if p['file'].startswith(T + '__')]
    for p in plist: shutil.copyfile(REL / 'seed_level_parts' / p['file'], d / 'seed_level_parts' / p['file'])
    pm = dict(parts_manifest); pm['parts'] = plist
    (d / 'seed_level_parts' / 'parts_manifest.json').write_text(json.dumps(pm, indent=2) + '\n', encoding='utf-8', newline='\n')
    shutil.copyfile(REL / 'meta_column_dictionary.csv', d / 'meta_column_dictionary.csv'); shutil.copyfile(QA, d / 'qa_outcomes_release_r2_v5.csv')
    shutil.copyfile(REL / 'meta_release_manifest.json', d / 'meta_release_manifest.json')
    for k in ('seed_level', 'seed_agg'): shutil.copyfile(CST / f'column_statistics_{k}_{T}.csv', d / f'column_statistics_{k}_{T}.csv')
    cs_readme = (CST / 'README.md').read_text(encoding='utf-8').strip().replace('\n#', '\n####').replace('# ', '### ', 1) if False else (CST / 'README.md').read_text(encoding='utf-8').strip()
    cs_readme = '\n'.join('> ' + l if l else '>' for l in cs_readme.splitlines())
    (d / 'README.md').write_text(README.format(T=T, n1=sel['seed_level'].num_rows, c1=sel['seed_level'].num_columns, n2=sel['seed_agg'].num_rows, c2=sel['seed_agg'].num_columns, np=len(plist), CS=cs_readme), encoding='utf-8', newline='\n')
    files = sorted(p for p in d.rglob('*') if p.is_file())
    pm_json = {'release_id': 'CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r2', 'task': T, 'selection_rule': "rows with column `task` equal to the task name; no value recomputed; column order and data types as in the source tables",
               'source_tables': {k: {'file': tabs[k].name, 'sha256': src_sha[k], 'rows': tables[k].num_rows, 'columns': tables[k].num_columns} for k in tabs},
               'part_tables': {k: {'file': f'meta_dataset_{k}_{T}.parquet', 'rows': sel[k].num_rows, 'columns': sel[k].num_columns} for k in sel},
               'parquet_writer': {'library': 'pyarrow', 'version': pa.__version__, 'compression': 'snappy'}, 'sha256_of_files': {p.relative_to(d).as_posix(): sha(p) for p in files}}
    (d / 'PART_MANIFEST.json').write_text(json.dumps(pm_json, indent=2) + '\n', encoding='utf-8', newline='\n')
    files = sorted(p for p in d.rglob('*') if p.is_file() and p.name != 'SHA256SUMS.txt')
    (d / 'SHA256SUMS.txt').write_text(''.join(f'{sha(p)}  {p.relative_to(d).as_posix()}\n' for p in files), encoding='utf-8', newline='\n')
    zp = OUT / f'meta_dataset_r2_{T}.zip'
    with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(p for p in d.rglob('*') if p.is_file()):
            zi = zipfile.ZipInfo(f'{d.name}/{p.relative_to(d).as_posix()}', date_time=(2026, 12, 8, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o644 << 16
            z.writestr(zi, p.read_bytes())
    print(T, sel['seed_level'].num_rows, sel['seed_level'].num_columns, sel['seed_agg'].num_rows, sel['seed_agg'].num_columns, len(plist), zp.stat().st_size)
