"""Independently check QA17 units/domains on a specified candidate, read-only.

Outputs a new evidence directory; never mutates the candidate release. The
separate historical cost-identity checks remain required for final acceptance.
"""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import re
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

parser = argparse.ArgumentParser()
parser.add_argument('--release', required=True)
parser.add_argument('--dictionary', required=True)
parser.add_argument('--units-dir', required=True)
parser.add_argument('--out', required=True)
args = parser.parse_args()
release, ud, out = Path(args.release), Path(args.units_dir), Path(args.out)
out.mkdir(parents=True, exist_ok=True)
eps = 1e-9

def sha(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def structured(x, domain):
    try:
        if domain == '9 integers >= 0' and isinstance(x, str) and 'array(' in x:
            pattern = r'\s*\[\s*array\(\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]\)\s*array\(\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]\)\s*array\(\[\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\]\)\s*\]\s*'
            return re.fullmatch(pattern, x) is not None
        try:
            v = json.loads(x)
        except (ValueError, TypeError):
            v = ast.literal_eval(x)
        if domain == 'JSON object':
            return isinstance(v, dict)
        if domain == '9 integers >= 0':
            if isinstance(v, list) and len(v) == 3 and all(isinstance(z, list) and len(z) == 3 for z in v):
                v = [y for z in v for y in z]
            return isinstance(v, list) and len(v) == 9 and all(isinstance(z, (int, float)) and not isinstance(z, bool) and np.isfinite(z) and z >= 0 and z == int(z) for z in v)
        if not isinstance(v, list):
            return False
        if domain.startswith('JSON list of 3') and len(v) != 3:
            return False
        for z in v:
            if z is None and 'or null' in domain:
                continue
            if not isinstance(z, (int, float)) or isinstance(z, bool) or not np.isfinite(z) or z < -eps:
                return False
            if 'integer' in domain and z != int(z):
                return False
            if '[0, 1]' in domain and z > 1 + eps:
                return False
        return True
    except (ValueError, TypeError, SyntaxError, OverflowError):
        return False

def numeric_ok(series, domain):
    n = pd.to_numeric(series, errors='coerce').to_numpy(dtype=float)
    good = np.isfinite(n)
    if domain.startswith('integer'):
        good &= np.abs(n - np.rint(n)) <= eps
        domain = domain.replace('integer, ', '').replace('integer,', '').strip()
    if domain in ('integer', 'finite'):
        return good
    if domain.startswith('x in '):
        vals = [float(x) for x in re.findall(r'(?<![A-Za-z])\d+(?:\.\d+)?', domain.split(' or ')[0])]
        return good & np.any(np.abs(n[:, None] - np.asarray(vals)[None, :]) <= eps, axis=1)
    m = re.fullmatch(r'(-?\d+(?:\.\d+)?)(<=|<)x(<=|<)(-?\d+(?:\.\d+)?)', domain)
    if m:
        lo, lop, hip, hi = m.groups()
        good &= (n >= float(lo) - eps) if lop == '<=' else (n > float(lo))
        good &= (n <= float(hi) + eps) if hip == '<=' else (n < float(hi))
        return good
    m = re.fullmatch(r'x(>=|>)((-?\d+)(?:\.\d+)?)', domain)
    if m:
        op, val = m.group(1), float(m.group(2))
        return good & ((n >= val - eps) if op == '>=' else (n > val))
    raise ValueError('Unknown domain: ' + domain)

units = {}
summary = {'source_sha256': {}, 'checks': {}, 'limitation': 'Aggregate statistics are checked for domains and units; ratio/delta identities are tested on seed-level rows, not derived from aggregated summaries.'}
for name, unit_file in [('seed_level','units_seed_level_561.csv'), ('seed_agg','units_seed_agg_1797.csv')]:
    path = release / ('meta_dataset_' + name + '.parquet')
    unit_path = ud / unit_file
    summary['source_sha256'][str(path)] = sha(path)
    summary['source_sha256'][str(unit_path)] = sha(unit_path)
    u = pd.read_csv(unit_path, keep_default_na=False)
    names = pq.ParquetFile(path).schema_arrow.names
    if len(set(names)) != len(names) or u.column_name.duplicated().any() or set(names) != set(u.column_name):
        raise ValueError(name + ': schema/units mismatch or duplicate')
    units[name] = u
    frame = pq.read_table(path).to_pandas()
    records = []
    by_name = u.set_index('column_name')
    for col in names:
        row = by_name.loc[col]
        domain, unit = str(row['value_domain']), str(row['unit'])
        s = frame[col].dropna()
        if len(s) == 0:
            bad = 0
            status = 'NOT_CHECKABLE'
        elif domain == 'text, no numeric domain':
            bad = int(sum(not isinstance(x, str) for x in s))
            status = 'PASS' if bad == 0 else 'FAIL'
        elif domain.startswith('JSON') or domain == '9 integers >= 0':
            bad = int(sum(not structured(x, domain) for x in s))
            status = 'PASS' if bad == 0 else 'FAIL'
        else:
            bad = int((~numeric_ok(s, domain)).sum())
            status = 'PASS' if bad == 0 else 'FAIL'
        unit_ok = not (col.endswith('_s') and unit != 's' or col.endswith('_kwh') and unit != 'kWh')
        if not unit_ok:
            status = 'FAIL'
        records.append({'table': name, 'column_name': col, 'unit': unit, 'value_domain': domain, 'n_nonnull': len(s), 'n_outside_domain': bad, 'suffix_unit_match': unit_ok, 'status': status})
    result = pd.DataFrame(records)
    result.to_csv(out / ('qa17_' + name + '.csv'), index=False)
    summary['checks'][name] = {'rows': len(frame), 'columns': len(names), 'status_counts': result.status.value_counts().to_dict()}
    if name == 'seed_level':
        checks = []
        def record(label, mask, valid):
            n = int(mask.sum())
            failed = int((~valid[mask]).sum())
            checks.append({'check': label, 'n_checked': n, 'n_fail': failed, 'status': 'NOT_CHECKABLE' if not n else ('FAIL' if failed else 'PASS')})
        for side in ('after', 'before'):
            a, b = frame[f'time_train_s_{side}'], frame[f'time_run_total_s_{side}']
            mask = a.notna() & b.notna()
            record(f'train_le_total_{side}', mask, a <= b + eps)
        for base in ('time_train_s', 'time_run_total_s', 'energy_gpu_run_kwh'):
            a, b = frame[f'{base}_after'], frame[f'{base}_before']
            ratio, delta = frame[f'{base}_ratio'], frame[f'{base}_delta']
            mask = a.notna() & b.notna() & ratio.notna() & (b != 0)
            record(base + '_ratio', mask, (a / b - ratio).abs() <= eps * ratio.abs().clip(lower=1))
            mask = a.notna() & b.notna() & delta.notna()
            record(base + '_delta', mask, (a - b - delta).abs() <= eps * (a.abs() + b.abs()).clip(lower=1))
        for side in ('after', 'before'):
            energy, seconds = frame[f'energy_gpu_run_kwh_{side}'], frame[f'time_run_total_s_{side}']
            mask = energy.notna() & seconds.notna() & (seconds > 0)
            power = energy * 3.6e6 / seconds
            record(f'implied_gpu_power_10_100_W_{side}', mask, (power >= 10) & (power <= 100))
        cross = pd.DataFrame(checks)
        cross.to_csv(out / 'qa17_cost_cross_checks.csv', index=False)
        summary['checks']['cost_cross_checks'] = checks

d = pd.read_csv(args.dictionary, keep_default_na=False)
u = units['seed_level'][['column_name','unit','value_domain']]
if d.column_name.duplicated().any() or set(d.column_name) != set(u.column_name):
    raise ValueError('dictionary mismatch')
d = d.drop(columns=[c for c in ('unit','value_domain') if c in d.columns]).merge(u, on='column_name', how='left', validate='one_to_one', sort=False)
d.to_csv(out / 'meta_column_dictionary_with_units.csv', index=False)
summary['source_sha256'][args.dictionary] = sha(Path(args.dictionary))
(out / 'summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False) + '\n', encoding='utf8')
print(json.dumps(summary, indent=2, ensure_ascii=False))
