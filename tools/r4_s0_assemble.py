"""R4: assemble the recomputed regime-dependent S0 columns (tools/r4_s0_regime.py outputs in work/r4_s0/out) into a 240-row profile per regime, and the parity table of the
PRIMARY regime against the existing S0 v5 profile. Regime-invariant columns keep the primary values; group-3 columns (per-enrollment activity) stay blank with a reason.
usage: python tools/r4_s0_assemble.py [REGIME ...]    (no argument: PRIMARY parity for CQ and LO, then every regime with complete outputs)"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]; W = ROOT / 'work/r4_s0'; O = W / 'out'
S = pd.read_parquet(ROOT / 'CQ/resuilt/m13a_s0_profile_20261122_v5_dtypefix/s0_profile.parquet')
KEY = ['task', 'window_id', 'eval_split', 'phase_id', 'subgroup_axis', 'subgroup_value']
CELLS = ['n_cells_total', 'n_cells_unavailable', 'n_cells_structural_absence', 'n_cells_observed_eligible', 'n_cells_observed_value', 'n_cells_observed_missing', 'n_cells_observed_zero']
TRAIN_ONLY = ['tr_incomplete_history_ratio', 'tr_missing_label_mi_max']
GROUP3 = ['tr_zero_activity_ratio', 'tr_mean_events_per_enrollment', 'ev_mean_observed_length', 'ev_mean_observed_fraction']
REASON3 = 'R4_REGIME_STATE_GROUP3_PENDING_AUTHOR_DEFINITION'
LAYOUT_COUNT = lambda r: None


def build(task, regime):
    tag = f'{task}_{regime}'
    base = S[S.task == task].copy().reset_index(drop=True)
    trn = pd.read_parquet(O / f'train_{tag}.parquet'); zt = pd.read_parquet(O / f'zero_train_{tag}.parquet')
    ev = pd.read_parquet(O / f'eval_{tag}.parquet'); ze = pd.read_parquet(O / f'zero_eval_{tag}.parquet')
    tr = trn.merge(zt, on=['task', 'window_id', 'phase_id'], validate='one_to_one')
    el = tr.tr_n_cells_observed_eligible
    tr['tr_observed_zero_rate'] = tr.tr_n_cells_observed_zero / el
    tr['tr_sparsity_cell'] = (tr.tr_n_cells_observed_zero + tr.tr_n_cells_observed_missing) / el
    ev = ev.merge(ze, on=KEY, how='left', validate='one_to_one', suffixes=('', '_z'))
    for c in ('ev_n_cells_observed_zero', 'evpool_n_cells_observed_zero'):
        ev[c] = ev.pop(c + '_z') if c + '_z' in ev else ev[c]
    for part, cols in ((tr, None),):
        pass
    out = base.copy(); out['feature_regime'] = regime
    # TRAIN-level columns: same for every row of (window, phase)
    tcols = ['tr_' + c for c in CELLS] + ['tr_missing_rate', 'tr_unavailable_rate', 'tr_structural_absence_rate', 'tr_observed_zero_rate', 'tr_sparsity_cell'] + TRAIN_ONLY
    m = out[['task', 'window_id', 'phase_id']].merge(tr[['task', 'window_id', 'phase_id'] + tcols], on=['task', 'window_id', 'phase_id'], how='left')
    for c in tcols: out[c] = m[c].to_numpy()
    # pooled TRAIN facts = full trajectory = P4 values of the window
    p4 = tr[tr.phase_id == 'P4'].set_index('window_id')
    for c in ['missing_rate', 'unavailable_rate', 'structural_absence_rate', 'observed_zero_rate', 'sparsity_cell'] + CELLS:
        out['trpool_' + c] = out.window_id.map(p4['tr_' + c]).to_numpy()
    # features
    if regime != 'PRIMARY':
        lay = json.loads((W / 'layouts' / f'{regime}.json').read_text(encoding='utf-8'))
        out['tr_n_features_seq'] = len(lay['dynamic_bases']); out['tr_n_features_static'] = len(lay['static_columns']); out['tr_n_features_total'] = len(lay['dynamic_bases']) + len(lay['static_columns'])
    # evaluation-level columns
    ecols = ['ev_' + c for c in CELLS] + ['ev_missing_rate', 'evpool_n_cells_total', 'evpool_n_cells_structural_absence', 'evpool_n_cells_observed_eligible', 'evpool_n_cells_observed_value',
                                          'evpool_n_cells_observed_missing', 'evpool_n_cells_observed_zero', 'evpool_missing_rate', 'evpool_n_cells_unavailable']
    ecols = [c for c in ecols if c in ev.columns]
    m = out[KEY].merge(ev[KEY + ecols], on=KEY, how='left', validate='one_to_one')
    for c in ecols: out[c] = m[c].to_numpy()
    # reference null pattern: ALL / VALIDATION / P1-P3 has no exact zero count in the accepted profile (kept blank)
    blank_zero = (out.subgroup_axis == 'ALL') & (out.eval_split == 'VALIDATION') & out.phase_id.isin(['P1', 'P2', 'P3'])
    out.loc[blank_zero, 'ev_n_cells_observed_zero'] = np.nan
    # drift
    out['drift_tr_ev_jsd_mean'] = np.nan; out['drift_tr_ev_psi_mean'] = np.nan; out['drift_phase_prev_psi_mean'] = np.nan
    jp = O / f'jsd_{tag}.parquet'
    if jp.exists():
        j = pd.read_parquet(jp); m = out[KEY].merge(j[KEY + ['drift_tr_ev_jsd_mean']], on=KEY, how='left'); out['drift_tr_ev_jsd_mean'] = m.drift_tr_ev_jsd_mean.to_numpy()
    pp = O / f'psi_{tag}.parquet'
    if pp.exists():
        p = pd.read_parquet(pp); m = out[KEY].merge(p[KEY + ['drift_tr_ev_psi_mean', 'drift_phase_prev_psi_mean']], on=KEY, how='left')
        out['drift_tr_ev_psi_mean'] = m.drift_tr_ev_psi_mean.to_numpy(); out['drift_phase_prev_psi_mean'] = m.drift_phase_prev_psi_mean.to_numpy()
    # derived temporal columns (missing rate; minority ratio is label-based and stays)
    k = ['task', 'window_id', 'eval_split', 'subgroup_axis', 'subgroup_value']
    o = out.sort_values('phase_id'); out['tr_missing_rate_prev'] = o.groupby(k).tr_missing_rate.shift().reindex(out.index)
    out['tr_missing_rate_delta_prev'] = out.tr_missing_rate - out.tr_missing_rate_prev
    p1 = out[out.phase_id == 'P1'].set_index(k).tr_missing_rate
    out['tr_missing_rate_delta_p1'] = [r.tr_missing_rate - p1.loc[(r.task, r.window_id, r.eval_split, r.subgroup_axis, r.subgroup_value)] for r in out.itertuples()]
    return out


COMPARE = ['tr_' + c for c in CELLS] + ['tr_missing_rate', 'tr_unavailable_rate', 'tr_structural_absence_rate', 'tr_observed_zero_rate', 'tr_sparsity_cell'] + TRAIN_ONLY + \
          ['trpool_' + c for c in ['missing_rate', 'unavailable_rate', 'structural_absence_rate', 'observed_zero_rate', 'sparsity_cell'] + CELLS] + \
          ['ev_' + c for c in CELLS] + ['ev_missing_rate', 'evpool_n_cells_total', 'evpool_n_cells_structural_absence', 'evpool_n_cells_observed_eligible', 'evpool_n_cells_observed_value',
           'evpool_n_cells_observed_missing', 'evpool_n_cells_observed_zero', 'evpool_missing_rate', 'drift_tr_ev_jsd_mean', 'drift_tr_ev_psi_mean', 'drift_phase_prev_psi_mean',
           'tr_missing_rate_prev', 'tr_missing_rate_delta_prev', 'tr_missing_rate_delta_p1']


def parity():
    rows = []
    for task in ('CQ', 'LO'):
        a = build(task, 'PRIMARY'); ref = S[S.task == task].reset_index(drop=True)
        m = a.merge(ref, on=KEY, suffixes=('_new', '_ref'), validate='one_to_one')
        for c in COMPARE:
            if c + '_new' not in m: continue
            x, y = m[c + '_new'].astype(float), m[c + '_ref'].astype(float)
            both = x.notna() & y.notna(); d = float((x - y).abs().max()) if both.any() else 0.0
            rows.append(dict(task=task, column=c, rows_compared=len(m), rows_both_nonnull=int(both.sum()), null_pattern_equal=bool((x.isna() == y.isna()).all()),
                             rows_null_only_in_new=int((x.isna() & y.notna()).sum()), rows_null_only_in_reference=int((x.notna() & y.isna()).sum()), max_abs_diff=d))
    df = pd.DataFrame(rows); df['status'] = np.where(df.null_pattern_equal & (df.max_abs_diff < 1e-9), 'PASS', np.where((df.rows_null_only_in_new == 0) & (df.max_abs_diff < 1e-9) | (df.rows_null_only_in_reference == 0) & (df.max_abs_diff < 1e-9), 'PASS_VALUES_NULL_PATTERN_DIFFERS', 'FAIL'))
    df.to_csv(W / 'parity_primary_vs_v5.csv', index=False); return df


if __name__ == '__main__':
    if len(sys.argv) == 1 or sys.argv[1] == '--parity':
        df = parity(); print(df.groupby(['task', 'status']).size()); print(df[df.status != 'PASS'].to_string())
    else:
        for regime in sys.argv[1:]:
            task = regime.split('_')[0]; out = build(task, regime)
            for c in GROUP3: out[c] = np.nan; out[c + '_reason'] = REASON3
            out.to_parquet(W / f's0_profile_{regime}.parquet', index=False); print(regime, len(out), 'rows')
