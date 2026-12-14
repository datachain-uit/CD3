"""Release r3, B-6: write the release folder from the tables built by r3_build_release.py and r3_b4_reasons_roles.py.

Same file layout as release r2: meta_dataset_seed_level.parquet, meta_dataset_seed_agg.parquet, meta_column_dictionary.csv, seed_level_parts/
(30 parts below 10 MB with parts_manifest.json), meta_release_manifest.json, RUN_LOG.md, sha256sums.txt. The release folder of r2 is not touched.
Output: work/r3_asm/CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r3 (the release id of r2 with r2 replaced by r3)."""
import hashlib, json, shutil
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]; W = ROOT / 'work/r3_asm'
RID = 'CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r3'
OUT = W / RID
if OUT.exists(): shutil.rmtree(OUT)
OUT.mkdir(); parts = OUT / 'seed_level_parts'; parts.mkdir()
def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda: f.read(4 << 20), b''): h.update(b)
    return h.hexdigest()
seed = pd.read_parquet(W / 'b4/out/meta_dataset_seed_level.parquet')
agg = pd.read_parquet(W / 'release_r3/meta_dataset_seed_agg.parquet')
assert seed.shape == (73440, 561) and len(agg) == 24480
# B-3 (LO seed-42 recurrent, ALL rows): the four columns of the older fact schema (multiclass_nll, top_label_ece_15, multiclass_brier, cross_entropy)
# carried values of an older implementation (probability clip 1e-7, float32). The release columns log_loss_after, ece_after, brier_after were checked
# against a recomputation from the stored predictions with the current metric code (phase-B builder summaries of the four units: max difference 7e-18,
# 0 and 0), so the older-schema columns are set to those verified values.
_m = (seed.task == 'LO') & (seed.seed == 42) & seed.model_name.isin(['RNN', 'LSTM', 'GRU', 'BILSTM']) & (seed.subgroup_axis == 'ALL')
b3 = []
for c, r in (('multiclass_nll', 'log_loss_after'), ('top_label_ece_15', 'ece_after'), ('multiclass_brier', 'brier_after'), ('cross_entropy', 'log_loss_after')):
    old_v = seed.loc[_m, c].astype(float).copy(); seed.loc[_m, c] = seed.loc[_m, r].astype(float)
    b3.append({'column': c, 'rows': int(_m.sum()), 'set_from': r, 'max_abs_change': float((old_v - seed.loc[_m, c]).abs().max())})
pd.DataFrame(b3).to_csv(W / 'b3_lo_seed42_legacy_columns.csv', index=False)
seed.to_parquet(OUT / 'meta_dataset_seed_level.parquet', index=False); agg.to_parquet(OUT / 'meta_dataset_seed_agg.parquet', index=False)
dic = pd.read_csv(W / 'b4/out/meta_column_dictionary.csv'); assert (dic.role == 'UNASSIGNED').sum() == 0 and set(dic.column_name) == set(seed.columns)
dic.to_csv(OUT / 'meta_column_dictionary.csv', index=False)
index, rebuilt = [], []
for (task, axis, value, s), g in seed.groupby(['task', 'subgroup_axis', 'subgroup_value', 'seed'], sort=True, dropna=False):
    name = f'{task}__{axis}__{value}__seed{s}.parquet'; p = parts / name
    g.to_parquet(p, index=False)
    if p.stat().st_size >= 10_000_000: raise ValueError(f'part exceeds 10MB: {name} {p.stat().st_size}')
    index.append({'file': name, 'rows': len(g), 'bytes': p.stat().st_size, 'sha256': sha(p)}); rebuilt.append(pd.read_parquet(p))
assert len(index) == 30
joined = pd.concat(rebuilt, ignore_index=True).sort_values('meta_obs_id').reset_index(drop=True)
pd.testing.assert_frame_equal(joined, seed.sort_values('meta_obs_id').reset_index(drop=True), check_dtype=False, check_exact=True)
(parts / 'parts_manifest.json').write_text(json.dumps({'parts': index, 'reconstructed_exact': True}, indent=2) + '\n', encoding='utf8')
r2 = json.loads((W / 'r2ref/meta_release_manifest.json').read_text(encoding='utf8'))
def _rp(p):
    p = str(p).replace('\\', '/')
    p = p.replace('D:/audit44/asm_inputs/seed43', 'work/r3_asm/seed43_facts').replace('D:/audit44/facts44', 'work/r3_asm/seed44_facts')
    return p.split('myself/')[-1]
inputs = {k: {'path': _rp(v['path']), 'sha256': v['sha256']} for k, v in r2['inputs_sha256'].items()}
new_in = json.loads((W / 'CQ_assemble_inputs.json').read_text(encoding='utf8'))['sha256']
for k in [k for k in inputs if k.startswith('CQ_fact_') or k.startswith('CQ_resource_')]: del inputs[k]
i = 0
for p, h in new_in.items():
    p = p.replace('\\', '/').split('myself/')[-1]
    if 'meta_release' in p or p.endswith(('s0_profile.parquet', 'z_m.csv', 'f0_cq_partial_triad.csv')): continue
    inputs[f'CQ_input_{i:02d}'] = {'path': p, 'sha256': h}; i += 1
manifest = {'meta_release_id': RID, 'created_at_utc': datetime.now(timezone.utc).isoformat(), 'n_rows_seed_level': len(seed), 'n_rows_seed_agg': len(agg),
            'subgroups': {'|'.join(k): int(v) for k, v in seed.groupby(['subgroup_axis', 'subgroup_value']).size().items()},
            'children': {'CQ': sha(W / 'CQ_3seed_v2/meta_release_manifest.json'), 'LO': r2['children']['LO']},
            'inputs_sha256': inputs, 's0_v5_sha256': r2['s0_v5_sha256'],
            'supersedes_release': 'CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r2 (kept unchanged)',
            'b3_note': 'LO seed 42 RNN/LSTM/GRU/BILSTM, ALL rows (1632): multiclass_nll, top_label_ece_15, multiclass_brier, cross_entropy set to the verified recomputed values (b3_lo_seed42_legacy_columns.csv)', 'r3_scope': 'CQ seed 42 RNN, LSTM, GRU, BILSTM (204 re-run runs, 8160 rows): facts, subgroup rows and cost columns re-computed; column roles and null reasons (B-4) written for all rows'}
(OUT / 'meta_release_manifest.json').write_text(json.dumps(manifest, indent=2, default=str) + '\n', encoding='utf8')
(OUT / 'RUN_LOG.md').write_text('# Release r3\n\nr2 tables with the CQ seed-42 RNN, LSTM, GRU and BILSTM rows (204 runs, 8,160 rows; aggregate rows of the four models) replaced by the re-run with the 11-column static layout.\n'
    'Rows that differ from r2 (columns other than null_reason_map): 9,792 seed-level rows = the 8,160 re-run rows + 1,632 LO seed-42 rows (four recurrent models, subgroup ALL, B-3: multiclass_nll, cross_entropy, top_label_ece_15, multiclass_brier); aggregate table: only the 8,160 re-run rows. Every other row equals r2. null_reason_map differs in all rows (B-4). The 54 columns without a role got their role from the errata of r2 (roles v2); every NULL cell without a reason got its reason code.\n', encoding='utf8')
(OUT / 'sha256sums.txt').write_text(''.join(f'{sha(p)}  {p.relative_to(OUT).as_posix()}\n' for p in sorted(OUT.rglob('*')) if p.is_file() and p.name != 'sha256sums.txt'), encoding='utf8')
print('RELEASE r3 READY', len(seed), len(agg), len(index), 'parts')
