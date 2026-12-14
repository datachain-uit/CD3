"""R4: bring the assembled regime tables (tools/r4_assemble.py) to the 561-column seed-level and 1 797-column seed-aggregate schema of release r3, blank the columns
that depend on the feature set of the regime and were NOT recomputed (state-profile cells/missing/sparsity/drift columns), and write null reasons.
Regime-invariant state columns (enrollment counts, label counts, split dates, history span, overlap share) are kept: same data, labels and split as the primary regime.
The null_reason_map of each row starts from the map of the matching primary-regime row of release r3 (same task, model, seed, window, split, phase, subgroup, V0);
cells blanked here get the code R4_REGIME_STATE_NOT_RECOMPUTED. Cells without any reason are listed in the report.
usage: python tools/r4_finalize.py REGIME [REGIME ...]   -> work/r4_asm/final/<REGIME>/"""
import fnmatch, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]; W = ROOT / 'work/r4_asm'
R3 = ROOT / 'work/r3_asm/CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r3'
STATE = pd.read_parquet(ROOT / 'CQ/resuilt/m13a_s0_profile_20261122_v5_dtypefix/s0_profile.parquet')
KEEP = {'tr_n_enrollments', 'ev_n_enrollments', 'tr_imbalance_ratio', 'tr_minority_ratio', 'tr_class_entropy_norm', 'tr_n_offerings', 'ev_n_offerings', 'tr_class_count_c0',
        'tr_class_count_c1', 'tr_class_count_c2', 'has_prev_phase', 'tr_minority_ratio_prev', 'tr_minority_ratio_delta_p1', 'tr_minority_ratio_delta_prev', 'ev_train_overlap_share',
        'days_train_end_to_test_start', 'train_history_span_days', 'tr_incomplete_history_ratio', 'task', 'feature_regime', 'window_id', 'phase_id', 'cohort', 'eval_split', 'subgroup_axis', 'subgroup_value'}
BLANK = [c for c in STATE.columns if not c.endswith('_reason') and c not in KEEP]
CODE = 'R4_REGIME_STATE_NOT_RECOMPUTED'
G3CODE = 'R4_REGIME_STATE_GROUP3_DEPENDS_ON_DROPPED_BASE'   # event-count columns whose source counts (segment/problem/comment) are bases the regime drops
NOBINCODE = 'R4_REGIME_STATE_NO_FROZEN_BIN_SCHEME'
KEYS = ['task', 'window_id', 'pipeline_id', 'model_name', 'seed', 'eval_split', 'phase_id', 'subgroup_axis', 'subgroup_value']
r3 = {n: pd.read_parquet(R3 / f'{n}.parquet') for n in ('meta_dataset_seed_level', 'meta_dataset_seed_agg')}
def js(frame):
    for col in frame.columns[frame.dtypes == 'object']:
        frame[col] = frame[col].map(lambda v: json.dumps(v.tolist() if hasattr(v, 'tolist') else v) if isinstance(v, (list, tuple)) or hasattr(v, 'tolist') else v)
    return frame

import re
def per_class_reason(row, col):
    """null reason of the per-class columns, rules inferred from and checked against the r3 table (reproduce its null_reason_map on 100 % of a 30 000-row sample)"""
    m = re.match(r'c(\d)_(precision|recall|specificity|gmean|ap|f1)_(before|after|imp_only|delta|delta_imp|delta_bal)$', col)
    if not m: return None
    k, met, sfx = m.groups()
    if sfx.startswith('delta'): return 'INPUT_NULL_PROPAGATED'
    sup = row[f'c{k}_support']
    if met in ('recall', 'specificity', 'gmean', 'ap'): return 'CLASS_ABSENT'
    if met == 'precision': return 'CLASS_ABSENT' if sup == 0 else 'UNDEFINED_ZERO_DENOMINATOR'
    return 'INPUT_NULL_PROPAGATED' if (pd.isna(row[f'c{k}_recall_{sfx}']) or pd.isna(row[f'c{k}_precision_{sfx}'])) else 'UNDEFINED_ZERO_DENOMINATOR'

def covered(col, rmap):
    return col in rmap or any('*' in k and fnmatch.fnmatch(col, k) for k in rmap)
report = {}
for REG in sys.argv[1:]:
    out = W / 'final' / REG; out.mkdir(parents=True, exist_ok=True); rep = {}
    for name in ('meta_dataset_seed_level', 'meta_dataset_seed_agg'):
        ref = r3[name]; new = js(pd.read_parquet(W / REG / f'{name}.parquet'))
        added = [c for c in ref.columns if c not in new.columns]; extra = [c for c in new.columns if c not in ref.columns]
        assert not extra, extra
        kk0 = [k for k in KEYS if k in new.columns and k != 'seed']
        prim = ref[(ref.task == new.task.iloc[0]) & (ref.pipeline_id == 'V0') & ((ref.seed == 43) if 'seed' in ref.columns else True)]
        prim = prim.drop_duplicates(kk0)[kk0 + added]
        new = pd.concat([new.reset_index(drop=True), new[kk0].merge(prim, on=kk0, how='left')[added].reset_index(drop=True)], axis=1)   # older-schema columns as in the primary V0 rows
        new = new[ref.columns]
        for c in ref.columns:
            try: new[c] = new[c].astype(ref[c].dtype)
            except (TypeError, ValueError): pass
        blank = [c for c in BLANK if c in new.columns]
        filled, group3, nobin = [], [], []
        PROF = ROOT / 'work/r4_s0/pack/profiles_group3' / f's0_profile_{REG}.parquet'
        if PROF.exists():   # state features recomputed for the regime (tools/r4_s0_regime.py, parity-gated on the primary regime): fill them, keep the rest blank
            prof = pd.read_parquet(PROF); pk = [k for k in ('window_id', 'phase_id', 'eval_split', 'subgroup_axis', 'subgroup_value') if k in new.columns and k in prof.columns]
            filled = [c for c in blank if c in prof.columns and prof[c].notna().any()]
            G3 = ('tr_zero_activity_ratio', 'tr_mean_events_per_enrollment', 'ev_mean_observed_length', 'ev_mean_observed_fraction')
            group3 = [c for c in blank if c in G3 and c in prof.columns and prof[c].isna().all()]; nobin = [c for c in blank if c in prof.columns and prof[c].isna().all() and not c.endswith('_reason') and c not in G3]
            cols = filled + [c + '_reason' for c in filled if c + '_reason' in prof.columns and c + '_reason' in new.columns]
            mg = new[pk].merge(prof[pk + cols].drop_duplicates(pk), on=pk, how='left'); assert len(mg) == len(new)
            for c in cols:
                if c in filled and new[c].dtype.kind in 'iub': new[c] = new[c].astype('float64')
                if c.endswith('_reason'): new[c] = new[c].astype(object)
                new[c] = mg[c].to_numpy()
            blank = [c for c in blank if c not in filled]
            rep[name + '_state_columns_filled_from_recomputed_profile'] = len(filled); rep[name + '_group3_blank'] = group3; rep[name + '_blank_no_frozen_bin_scheme'] = nobin
        for c in blank:
            if new[c].dtype.kind in 'iub': new[c] = new[c].astype('float64')
            new[c] = np.nan if new[c].dtype.kind == 'f' else None
        if 'null_reason_map' in new.columns:
            base = ref[[k for k in KEYS if k in ref.columns] + ['null_reason_map']].copy()
            base = base[(base.pipeline_id == 'V0')] if 'pipeline_id' in base else base
            kk = [k for k in KEYS if k in new.columns and k in base.columns]
            base = base[base.task == new.task.iloc[0]].drop_duplicates(kk)
            # the primary row of the same cell
            m = new[kk].merge(base, on=kk, how='left')
            for c in blank:
                if c + '_reason' in new.columns: new[c + '_reason'] = new[c + '_reason'].astype(object)
            maps = []; unexpl = {}
            for i, row in new.iterrows():
                pm = json.loads(m.null_reason_map.iloc[i]) if isinstance(m.null_reason_map.iloc[i], str) else {}
                for c in blank:
                    code = G3CODE if c in group3 else (NOBINCODE if c in nobin else CODE)
                    pm[c] = code
                    if c + '_reason' in new.columns: new.at[i, c + '_reason'] = code
                for c in added:
                    if pd.isna(row[c]) and not covered(c, pm): pm[c] = 'NOT_IN_SOURCE_PACKAGE'
                maps.append(pm)
                for c in new.columns[new.loc[i].isna().to_numpy()]:
                    if c == 'null_reason_map' or c.endswith('_reason') or covered(c, pm): continue
                    pr = per_class_reason(new.loc[i], c) if name.endswith('level') else None
                    if pr: pm[c] = pr
                    else: unexpl[c] = unexpl.get(c, 0) + 1
            new['null_reason_map'] = [json.dumps(p, sort_keys=True) for p in maps]
            rep[name + '_cells_without_reason_by_column'] = unexpl
        new.to_parquet(out / f'{name}.parquet', index=False)
        rep[name] = {'rows': len(new), 'columns': new.shape[1], 'columns_added_null_older_schema': len(added), 'state_columns_blanked': len(blank)}
    (out / 'build_report.json').write_text(json.dumps(rep, indent=1), encoding='utf-8'); report[REG] = rep
    print(REG, json.dumps({k: v for k, v in rep.items() if not k.endswith('by_column')}), 'unexplained:', {k: sum(v.values()) for k, v in rep.items() if k.endswith('by_column')})
