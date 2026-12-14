"""R4: regime-dependent S0 state columns, group 1 (cell accounting from the missing masks) for any feature regime, with a parity gate on the primary regime.

The code is a parametrised re-implementation of the logic of tools/compute_s0_prefix_masks_20261108.py (TRAIN/prefix cell counts, incomplete-history ratio, missing/label
mutual information) and tools/subgroups_phaseB/compute_s0_v5_eval_masks.py (VALIDATION/TEST per subgroup), where the set of mask columns is the one of the regime
(feature_layout.json: mask_dynamic_columns + mask_static_columns) instead of every `missing__*` column of the frame. With regime = PRIMARY (all columns) it must
reproduce the S0 v5 profile; see work/r4_s0/parity_primary_vs_v5.csv.

usage: python tools/r4_s0_regime.py TASK REGIME [--cells] [--parity]   (REGIME = PRIMARY or a regime name with work/r4_s0/layouts/<REGIME>.json)
"""
import json, re, sys
from pathlib import Path
import numpy as np, pandas as pd, pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]; W = ROOT / 'work/r4_s0'
TREES = {'CQ': W / 'cq_tree', 'LO': ROOT / 'work/lo_tar/x/LO_V3_1_clean_grain_seed42'}
LABEL = {'CQ': ('CQ_label_final', {'warning': 0, 'average': 1, 'good': 2}), 'LO': ('LO_performance_label_3', {'I/D': 0, 'G': 1, 'E': 2})}
PHASE = re.compile(r'^(.*)_P([1-4])$')
SUBS = [('ALL', 'ALL'), ('LEARNER', 'SEEN'), ('LEARNER', 'UNSEEN'), ('COURSE', 'SEEN'), ('COURSE', 'UNSEEN')]
KINDS = ('video', 'problem', 'comment')


def modality(stem):
    for group, prefixes in [('video', ('segment_', 'video_', 'watch_', 'avg_playback', 'fast_forward', 'unique_video', 'most_common_hour')),
                            ('problem', ('problem_', 'exercise_', 'score_', 'correct_', 'incorrect_', 'attempts_', 'submit_')),
                            ('comment', ('comment_', 'positive_', 'negative_', 'neutral_', 'avg_comment', 'min_comment', 'max_comment'))]:
        if stem.startswith(prefixes):
            return group
    return None


def allowed_masks(regime):
    if regime == 'PRIMARY':
        return None
    lay = json.loads((W / 'layouts' / f'{regime}.json').read_text(encoding='utf-8'))
    return set(lay['mask_dynamic_columns']) | set(lay['mask_static_columns']), lay


def mask_set(names, allowed):
    masks = [n for n in names if n.startswith('missing__') and (allowed is None or n in allowed)]
    if allowed is not None:
        missing = allowed - set(masks)
        if missing:
            raise ValueError(f'regime mask columns absent from the frame: {sorted(missing)[:5]}')
    parsed = []
    for n in masks:
        m = PHASE.match(n.removeprefix('missing__'))
        parsed.append((int(m.group(2)), modality(m.group(1))) if m else (0, None))
    return masks, parsed


def mutual_info(ones, classes, n):
    if n == 0:
        return None
    result = np.zeros(ones.shape[1], dtype=np.float64)
    for c in range(3):
        for value in (0, 1):
            joint = ones[c] if value else classes[c] - ones[c]
            row = ones.sum(axis=0) if value else n - ones.sum(axis=0)
            good = (joint > 0) & (row > 0) & (classes[c] > 0)
            result[good] += (joint[good] / n) * np.log((joint[good] * n) / (row[good] * classes[c]))
    return float(result.max()) if len(result) else None


def train_block(task, regime):
    """tr_* cell accounting per (window, phase) from the TRAIN V0 frame."""
    allowed = allowed_masks(regime); allowed = allowed[0] if allowed else None
    label, cmap = LABEL[task]; rows = []
    for window in ('W1', 'W2', 'W3'):
        path = TREES[task] / f'train/{window}/V0/train.parquet'; pf = pq.ParquetFile(path)
        masks, parsed = mask_set(pf.schema_arrow.names, allowed)
        need = list(dict.fromkeys(masks + [f'{k}_observed_mask_P{i}' for k in KINDS for i in range(1, 5)] + [label]))
        sel = {k: np.array([i for i, (p, _) in enumerate(parsed) if p == 0 or p <= k], dtype=int) for k in range(1, 5)}
        acc = {k: dict(rows=0, missing=0, structural=0, incomplete=0, ones=np.zeros((3, len(masks)), np.int64), classes=np.zeros(3, np.int64)) for k in range(1, 5)}
        for batch in pf.iter_batches(batch_size=32768, columns=need):
            f = batch.to_pandas(); arr = f[masks].to_numpy(dtype=np.int8, copy=False); n = len(f)
            lab = f[label].map(cmap).to_numpy(dtype=np.int8)
            for k in range(1, 5):
                a = acc[k]; cur = arr[:, sel[k]]
                a['rows'] += n; a['missing'] += int(cur.sum(dtype=np.int64)); a['incomplete'] += int(cur.any(axis=1).sum())
                for ph in range(1, k + 1):
                    for kind in KINDS:
                        idx = [i for i, (p, m) in enumerate(parsed) if p == ph and m == kind]
                        if idx:
                            unavailable = f[f'{kind}_observed_mask_P{ph}'].to_numpy() == 0
                            a['structural'] += int(unavailable.sum()) * len(idx)
                for c in range(3):
                    s = lab == c; a['classes'][c] += int(s.sum()); a['ones'][c] += arr[s].sum(axis=0, dtype=np.int64)
        per_phase = {k: sum(p == k for p, _ in parsed) for k in range(1, 5)}
        for k in range(1, 5):
            a = acc[k]; n = a['rows']; total = n * len(masks); unav = n * sum(per_phase[j] for j in range(k + 1, 5))
            elig = total - unav - a['structural']
            rows.append(dict(task=task, window_id=window, phase_id=f'P{k}', n_masks=len(masks), tr_n_enrollments=n, tr_n_cells_total=total, tr_n_cells_unavailable=unav,
                             tr_n_cells_structural_absence=a['structural'], tr_n_cells_observed_eligible=elig, tr_n_cells_observed_missing=a['missing'],
                             tr_n_cells_observed_value=elig - a['missing'], tr_missing_rate=a['missing'] / elig if elig else np.nan,
                             tr_unavailable_rate=unav / total if total else np.nan, tr_structural_absence_rate=a['structural'] / total if total else np.nan,
                             tr_incomplete_history_ratio=a['incomplete'] / n, tr_missing_label_mi_max=mutual_info(a['ones'][:, sel[k]], a['classes'], n)))
    return pd.DataFrame(rows)


def eval_block(task, regime, flags_path):
    """ev_* / evpool_* cell accounting per (window, split, phase, subgroup) from the evaluation V0 frames."""
    allowed = allowed_masks(regime); allowed = allowed[0] if allowed else None
    flags = pd.read_parquet(flags_path, columns=['window_id', 'split_name', 'phase_id', 'enrollment_id', 'seen_learner', 'seen_course'])
    lookup = {k: d.set_index('enrollment_id')[['seen_learner', 'seen_course']] for k, d in flags.groupby(['window_id', 'split_name', 'phase_id'], sort=False)}
    del flags; rows = []
    for window in ('W1', 'W2', 'W3'):
        for split in ('VALIDATION', 'TEST'):
            for k in (1, 2, 3, 4):
                path = TREES[task] / f'evaluation/{window}/V0/' / ('validation.parquet' if split == 'VALIDATION' else f'test_P{k}.parquet')
                pf = pq.ParquetFile(path); masks, parsed = mask_set(pf.schema_arrow.names, allowed)
                cols = ['enrollment_id'] + masks + [f'{m}_observed_mask_P{p}' for m in KINDS for p in range(1, 5)]
                selected = np.array([i for i, (p, _) in enumerate(parsed) if p == 0 or p <= k]); future = sum(p > k for p, _ in parsed)
                acc = {s: dict(n=0, missing=0, structural=0, pool_missing=0, pool_structural=0) for s in SUBS}
                for batch in pf.iter_batches(batch_size=16000, columns=cols):
                    f = batch.to_pandas(); fl = lookup[(window, split, f'P{k}')].reindex(f.enrollment_id)
                    if fl.isna().any().any():
                        raise ValueError(f'{task}/{window}/{split}/P{k}: incomplete flag join')
                    arr = f[masks].to_numpy(dtype=np.int8, copy=False)
                    structural = np.zeros(len(f), np.int32); pool_structural = np.zeros(len(f), np.int32)
                    for ph in range(1, 5):
                        for kind in KINDS:
                            cnt = sum(p == ph and m == kind for p, m in parsed)
                            if cnt:
                                un = f[f'{kind}_observed_mask_P{ph}'].to_numpy() == 0
                                pool_structural += un * cnt
                                if ph <= k:
                                    structural += un * cnt
                    miss = arr[:, selected].sum(axis=1, dtype=np.int32); pool_miss = arr.sum(axis=1, dtype=np.int32)
                    for axis, value in SUBS:
                        s = np.ones(len(f), bool) if axis == 'ALL' else fl['seen_' + axis.lower()].to_numpy() == int(value == 'SEEN')
                        a = acc[(axis, value)]; a['n'] += int(s.sum()); a['missing'] += int(miss[s].sum()); a['structural'] += int(structural[s].sum())
                        a['pool_missing'] += int(pool_miss[s].sum()); a['pool_structural'] += int(pool_structural[s].sum())
                for (axis, value), a in acc.items():
                    n = a['n']; total = n * len(masks); unav = n * future; elig = total - unav - a['structural']
                    row = dict(task=task, window_id=window, eval_split=split, phase_id=f'P{k}', subgroup_axis=axis, subgroup_value=value, ev_n_enrollments=n, ev_n_cells_total=total,
                               ev_n_cells_unavailable=unav, ev_n_cells_structural_absence=a['structural'], ev_n_cells_observed_eligible=elig, ev_n_cells_observed_missing=a['missing'],
                               ev_n_cells_observed_value=elig - a['missing'], ev_missing_rate=a['missing'] / elig if elig else np.nan)
                    if split == 'VALIDATION' and k < 4:
                        pe = total - a['pool_structural']
                        row.update(evpool_n_cells_total=total, evpool_n_cells_unavailable=0, evpool_n_cells_structural_absence=a['pool_structural'], evpool_n_cells_observed_eligible=pe,
                                   evpool_n_cells_observed_missing=a['pool_missing'], evpool_n_cells_observed_value=pe - a['pool_missing'],
                                   evpool_missing_rate=a['pool_missing'] / pe if pe > 0 else np.nan)
                    rows.append(row)
                print(json.dumps(dict(task=task, window=window, split=split, phase=k)), flush=True)
    return pd.DataFrame(rows)


RAW = ROOT / 'downloads/raw_views_20261108'
VIEWS = {'CQ': 'CQ/phase_views_v2_2', 'LO': 'LO/phase_views_v3_1_scored_signal_excluded'}


def zero_block(task, regime, flags_path):
    """Zero-cell counts (raw, unscaled phase views; same convention as compute_s0_v5_eval_zero.py: a cell is zero if the raw value is 0 and its modality is observed).
    TRAIN: tr_n_cells_observed_zero per (window, phase); VALIDATION/TEST: ev_/evpool_ per subgroup."""
    allowed = allowed_masks(regime); allowed = allowed[0] if allowed else None
    names_in = pq.ParquetFile(TREES[task] / 'evaluation/W1/V0/validation.parquet').schema_arrow.names
    masks, _ = mask_set(names_in, allowed); stems = [n.removeprefix('missing__') for n in masks]
    view = sorted((RAW / VIEWS[task]).glob('part-*.parquet')); assert len(view) == 1
    raw_names = set(pq.ParquetFile(view[0]).schema_arrow.names); fields = []
    for name in stems:
        m = PHASE.match(name); phase = int(m.group(2)) if m else 0; stem = m.group(1) if m else name; source = name; transform = None
        if stem in ('most_common_hour_sin', 'most_common_hour_cos'):
            source = f'most_common_hour_P{phase}' if phase else 'most_common_hour'; transform = 'sin' if stem.endswith('_sin') else 'cos'
        if source not in raw_names:
            raise ValueError(f'{task}: no raw source for {name}')
        fields.append((source, phase, modality(stem), transform))
    columns = list(dict.fromkeys(['window', 'split', 'enrollment_id'] + [f[0] for f in fields] + [f'{m}_observed_mask_P{k}' for m in KINDS for k in range(1, 5)]))
    flags = pd.read_parquet(flags_path, columns=['window_id', 'split_name', 'phase_id', 'enrollment_id', 'seen_learner', 'seen_course'])
    lookup = {k: d.set_index('enrollment_id')[['seen_learner', 'seen_course']] for k, d in flags.groupby(['window_id', 'split_name', 'phase_id'], sort=False)}; del flags
    tr = {}; ev = {}
    def zphase(d):
        zp = np.zeros((5, len(d)), np.int32)
        for source, phase, group, transform in fields:
            v = pd.to_numeric(d[source], errors='coerce').to_numpy(dtype=float)
            if transform == 'sin': v = np.sin(2 * np.pi * v / 24)
            if transform == 'cos': v = np.cos(2 * np.pi * v / 24)
            z = v == 0
            if group and phase: z &= d[f'{group}_observed_mask_P{phase}'].fillna(0).to_numpy() != 0
            zp[phase] += z
        return zp
    sources = [('view', view[0])] + [(f'test{k}', sorted((RAW / f'{task}_test/P{k}').glob('part-*.parquet'))[0]) for k in range(1, 5)]
    for tag, path in sources:
        for batch in pq.ParquetFile(path).iter_batches(batch_size=16000, columns=columns):
            frame = batch.to_pandas(); frame['split'] = frame['split'].str.lower()
            for window in ('W1', 'W2', 'W3'):
                d = frame[frame.window == window]
                if d.empty: continue
                zp = zphase(d)
                for splt in (('train', 'validation') if tag == 'view' else ('test',)):
                    g = d.split.to_numpy() == splt
                    if not g.any(): continue
                    dd = d[g]; z = zp[:, g]
                    for k in (range(1, 5) if tag == 'view' else [int(tag[-1])]):
                        zk = z[:k + 1].sum(axis=0); zfull = z.sum(axis=0)
                        if splt == 'train':
                            tr[(window, k)] = tr.get((window, k), 0) + int(zk.sum()); continue
                        fl = lookup[(window, splt.upper(), f'P{k}')].reindex(dd.enrollment_id)
                        if fl.isna().any().any(): raise ValueError(f'{task}/{window}/{splt}/P{k}: missing flag')
                        for axis, value in SUBS:
                            sel = np.ones(len(dd), bool) if axis == 'ALL' else fl['seen_' + axis.lower()].to_numpy() == int(value == 'SEEN')
                            a = ev.setdefault((window, splt.upper(), f'P{k}', axis, value), [0, 0]); a[0] += int(zk[sel].sum()); a[1] += int(zfull[sel].sum())
        print(json.dumps(dict(task=task, source=tag)), flush=True)
    trdf = pd.DataFrame([dict(task=task, window_id=w, phase_id=f'P{k}', tr_n_cells_observed_zero=v) for (w, k), v in tr.items()])
    evdf = pd.DataFrame([dict(task=task, window_id=w, eval_split=s, phase_id=p, subgroup_axis=a, subgroup_value=v, ev_n_cells_observed_zero=c[0],
                              evpool_n_cells_observed_zero=c[1] if s == 'VALIDATION' and p != 'P4' else np.nan) for (w, s, p, a, v), c in ev.items()])
    return trdf, evdf


S0 = {'CQ': ROOT / 'CQ/resuilt/s0_current_cq_20261108/L2_facts/task=CQ', 'LO': ROOT / 'LO/resuilt/s0_current_lo_modal_20261108/L2_facts'}
PREFLIGHT = ROOT / 'CQ/resuilt/s0_v5_subgroup_preflight_20261122'
NOT_SKETCHED = {'context__temporal_strict', 'gender', 'most_common_day'}     # in the layout of every regime incl. primary, never in the S0 distribution sketch


def _flags(path):
    f = pd.read_parquet(path, columns=['window_id', 'split_name', 'phase_id', 'enrollment_id', 'seen_learner', 'seen_course'])
    return {k: d.set_index('enrollment_id')[['seen_learner', 'seen_course']] for k, d in f.groupby(['window_id', 'split_name', 'phase_id'], sort=False)}


def jsd_block(task, regime, flags_path):
    """drift_tr_ev_jsd_mean per (window, split, phase, subgroup): mean over the regime's features of the JSD between the locked TRAIN sketch and the evaluation slice
    (logic of compute_s0_v5_eval_jsd.py). Blank (returns None) when some feature of the regime has no locked bin scheme (ONLY_LABEL_PROXIES: the label-proxy columns were never sketched)."""
    allowed = allowed_masks(regime)
    names = None
    if allowed:
        lay = allowed[1]; names = set(lay['dynamic_bases']) | set(lay['static_columns'])
    hour_mapping = json.loads((PREFLIGHT / 's0_hour_bin_mapping.json').read_text(encoding='utf8'))
    lookup = _flags(flags_path); train = {}
    for w in ('W1', 'W2', 'W3'):
        for k in range(1, 5):
            z = pd.read_parquet(S0[task] / f'window_id={w}/phase_id=P{k}/distribution_sketch.parquet'); z = z[(z.split == 'TRAIN') & (z.value_status == 'observed')]
            for row in z.itertuples():
                train[(w, k, row.feature_key)] = (np.array(json.loads(row.bin_edges_json), dtype=float), np.array(json.loads(row.bin_counts_json), dtype=float))
    features = sorted(set(k[2] for k in train))
    if names is not None:
        unsketched = (names - NOT_SKETCHED) - set(features)
        if unsketched:
            return None, sorted(unsketched)
        features = [f for f in features if f in names]
    views = sorted((RAW / VIEWS[task]).glob('part-*.parquet')); schema = set(pq.ParquetFile(views[0]).schema_arrow.names); source = {}
    for feature in features:
        base = 'most_common_hour' if feature in ('most_common_hour_sin', 'most_common_hour_cos') else feature
        if base + '_P1' in schema: source[feature] = [(f'{base}_P{k}', k) for k in range(1, 5)]
        elif base in schema: source[feature] = [(base, 0)]
        else: raise ValueError(f'no raw source for {feature}')
    cols = list(dict.fromkeys(['window', 'split', 'enrollment_id'] + [n for v in source.values() for n, _ in v] + [f'{g}_observed_mask_P{k}' for g in KINDS for k in range(1, 5)]))
    counts = {}
    inputs = [('VALIDATION', None, views)] + [('TEST', k, sorted((RAW / f'{task}_test/P{k}').glob('part-*.parquet'))) for k in range(1, 5)]
    for split, only, paths in inputs:
        for path in paths:
            for batch in pq.ParquetFile(path).iter_batches(batch_size=12000, columns=cols):
                frame = batch.to_pandas()
                for w in ('W1', 'W2', 'W3'):
                    d = frame[(frame.window == w) & frame.split.str.upper().eq(split)]
                    if d.empty: continue
                    for k in ([only] if only else range(1, 5)):
                        fl = lookup[(w, split, f'P{k}')].reindex(d.enrollment_id)
                        if fl.isna().any().any(): raise ValueError('flag join failed')
                        sels = {(a, v): (np.ones(len(d), bool) if a == 'ALL' else fl['seen_' + a.lower()].to_numpy() == int(v == 'SEEN')) for a, v in SUBS}
                        for feature in features:
                            item = train.get((w, k, feature))
                            if item is None: continue
                            edges, _ = item
                            for col, ph in source[feature]:
                                if ph > k: continue
                                values = pd.to_numeric(d[col], errors='coerce').to_numpy(dtype=float)
                                hours = values.copy() if feature == 'most_common_hour_sin' else None
                                if feature == 'most_common_hour_sin': values = np.sin(2 * np.pi * values / 24)
                                if feature == 'most_common_hour_cos': values = np.cos(2 * np.pi * values / 24)
                                valid = ~np.isnan(values); group = modality(feature)
                                if group and ph: valid &= d[f'{group}_observed_mask_P{ph}'].fillna(0).to_numpy() != 0
                                values = np.clip(values, edges[0], edges[-1])
                                bins = np.clip(np.searchsorted(edges, values, side='right') - 1, 0, len(edges) - 2)
                                if hours is not None:
                                    archived = hour_mapping[f'{task}|{w}']; present = np.isfinite(hours)
                                    bins[present] = np.asarray(archived['bin_by_hour'], dtype=int)[hours[present].astype(int)]
                                for a, v in SUBS:
                                    counts.setdefault((w, split, k, a, v, feature), np.zeros(len(edges) - 1, np.int64))[:] += np.bincount(bins[valid & sels[(a, v)]], minlength=len(edges) - 1)
        print(json.dumps(dict(task=task, jsd_split=split, phase=only or 'ALL')), flush=True)
    accum = {}
    for (w, split, k, a, v, feature), obs in counts.items():
        _, ref = train[(w, k, feature)]
        if not ref.sum() or not obs.sum(): continue
        p, q = ref / ref.sum(), obs / obs.sum(); mid = (p + q) / 2
        jsd = .5 * np.sum(np.where(p > 0, p * np.log2(p / np.maximum(mid, 1e-12)), 0)) + .5 * np.sum(np.where(q > 0, q * np.log2(q / np.maximum(mid, 1e-12)), 0))
        accum.setdefault((w, split, k, a, v), []).append(float(jsd))
    return pd.DataFrame([dict(task=task, window_id=w, eval_split=s, phase_id=f'P{k}', subgroup_axis=a, subgroup_value=v, drift_tr_ev_jsd_mean=float(np.mean(z)), jsd_n_features=len(z))
                         for (w, s, k, a, v), z in accum.items()]), []


def psi(ref, cmp_):
    rn, cn = ref[~np.isnan(ref)], cmp_[~np.isnan(cmp_)]
    edges = np.unique(np.quantile(rn, np.linspace(.1, .9, 9))) if len(rn) else np.array([])
    def dist(v, n):
        c = np.bincount(np.searchsorted(edges, v, side='right'), minlength=len(edges) + 1).astype(float) if len(v) else np.zeros(len(edges) + 1)
        return np.append(c, n - len(v)) / max(n, 1)
    p, q = np.clip(dist(rn, len(ref)), 1e-6, None), np.clip(dist(cn, len(cmp_)), 1e-6, None); p, q = p / p.sum(), q / q.sum()
    return float(np.sum((p - q) * np.log(p / q)))


def psi_block(task, regime, flags_path):
    """drift_tr_ev_psi_mean / drift_phase_prev_psi_mean: mean over the regime's phased raw bases (logic of compute_s0_v5_eval_psi.py)."""
    allowed = allowed_masks(regime); allowed = allowed[0] if allowed else None
    lookup = _flags(flags_path); view = sorted((RAW / VIEWS[task]).glob('part-*.parquet'))[0]
    tests = {k: sorted((RAW / f'{task}_test/P{k}').glob('part-*.parquet'))[0] for k in range(1, 5)}
    schema = pq.ParquetFile(view).schema_arrow.names
    masks, _ = mask_set(pq.ParquetFile(TREES[task] / 'evaluation/W1/V0/validation.parquet').schema_arrow.names, allowed)
    stems = [n.removeprefix('missing__') for n in masks if n.removeprefix('missing__') in schema]
    bases = sorted({PHASE.match(x).group(1) for x in stems if PHASE.match(x)}); accum = {}
    for base in bases:
        cols = [f'{base}_P{k}' for k in range(1, 5)]
        if not all(c in schema for c in cols): continue
        v = pq.read_table(view, columns=['window', 'split', 'enrollment_id'] + cols).to_pandas()
        tt = {k: pq.read_table(tests[k], columns=['window', 'split', 'enrollment_id', cols[k - 1]]).to_pandas() for k in range(1, 5)}
        for window in ('W1', 'W2', 'W3'):
            tr = v[(v.window == window) & (v.split == 'train')]; va = v[(v.window == window) & (v.split == 'validation')]
            te = {k: tt[k][(tt[k].window == window) & (tt[k].split == 'test')] for k in range(1, 5)}; selected = {}
            for split, frames in [('VALIDATION', {k: va for k in range(1, 5)}), ('TEST', te)]:
                for k, d in frames.items():
                    fl = lookup[(window, split, f'P{k}')].reindex(d.enrollment_id)
                    if fl.isna().any().any(): raise ValueError('flags mismatch')
                    vals = pd.to_numeric(d[cols[k - 1]], errors='coerce').to_numpy(dtype=float)
                    for axis, value in SUBS:
                        m = np.ones(len(d), bool) if axis == 'ALL' else fl['seen_' + axis.lower()].to_numpy() == int(value == 'SEEN'); selected[(split, k, axis, value)] = vals[m]
                for k in range(1, 5):
                    ref = pd.to_numeric(tr[cols[k - 1]], errors='coerce').to_numpy(dtype=float)
                    for axis, value in SUBS:
                        cur = selected[(split, k, axis, value)]; a = accum.setdefault((window, split, f'P{k}', axis, value), {'tr_ev': [], 'prev': []})
                        if len(cur): a['tr_ev'].append(psi(ref, cur))
                        if k > 1:
                            prev = selected[(split, k - 1, axis, value)]
                            if len(cur) and len(prev): a['prev'].append(psi(prev, cur))
        print(json.dumps(dict(task=task, psi_base=base)), flush=True)
    return pd.DataFrame([dict(task=task, window_id=w, eval_split=s, phase_id=p, subgroup_axis=a, subgroup_value=v,
                              drift_tr_ev_psi_mean=float(np.mean(z['tr_ev'])) if z['tr_ev'] else np.nan,
                              drift_phase_prev_psi_mean=float(np.mean(z['prev'])) if z['prev'] else np.nan, psi_n_features=len(z['tr_ev'])) for (w, s, p, a, v), z in accum.items()])


if __name__ == '__main__':
    task, regime = sys.argv[1], sys.argv[2]; out = W / 'out'; out.mkdir(exist_ok=True)
    import os
    if regime == 'CQ_ONLY_LABEL_PROXIES' and os.environ.get('R4_OLP_TREE'):   # input tree of this regime (main-grid V0 + 38 proxy columns), rebuilt locally and sha-checked against the original host tree
        TREES['CQ'] = Path(os.environ['R4_OLP_TREE'])
    flags = ROOT / f'work/phaseB/seen_flags_{task}.parquet'
    if '--train' in sys.argv or '--all' in sys.argv:
        train_block(task, regime).to_parquet(out / f'train_{task}_{regime}.parquet', index=False)
    if '--eval' in sys.argv or '--all' in sys.argv:
        eval_block(task, regime, flags).to_parquet(out / f'eval_{task}_{regime}.parquet', index=False)
    if '--zero' in sys.argv or '--all' in sys.argv:
        t_, e_ = zero_block(task, regime, flags); t_.to_parquet(out / f'zero_train_{task}_{regime}.parquet', index=False); e_.to_parquet(out / f'zero_eval_{task}_{regime}.parquet', index=False)
    if '--drift' in sys.argv or '--all' in sys.argv:
        j_, why = jsd_block(task, regime, flags)
        if j_ is None: (out / f'jsd_blank_{task}_{regime}.json').write_text(json.dumps({'regime': regime, 'features_without_locked_bin_scheme': why}, indent=1))
        else: j_.to_parquet(out / f'jsd_{task}_{regime}.parquet', index=False)
        psi_block(task, regime, flags).to_parquet(out / f'psi_{task}_{regime}.parquet', index=False)
    print('DONE', task, regime)
