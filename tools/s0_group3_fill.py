"""R4 S0 group-3 columns: fill with the primary-regime values where the code shows independence of the regime layout (see work/qa22_s0g3/README.md).
Variant 'conservative' (default): time columns for all 7 regimes; event columns only where all three event bases (segment_count, problem_count, comment_count) are in the regime layout.
Variant 'author_definition': all four columns for all 7 regimes (reviewer 14/12 section 2.4: keep the definition of the main release for all seven regimes)."""
import json, sys
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parents[1]; PRIM = pd.read_parquet(ROOT / 'CQ/resuilt/m13a_s0_profile_20261122_v5_dtypefix/s0_profile.parquet')
PROF = ROOT / 'work/r4_s0/pack/profiles'; LAY = ROOT / 'work/r4_s0/pack/layouts'
KEY = ['task', 'window_id', 'phase_id', 'cohort', 'eval_split', 'subgroup_axis', 'subgroup_value']
TIME = ['ev_mean_observed_length', 'ev_mean_observed_fraction']; EVENT = ['tr_zero_activity_ratio', 'tr_mean_events_per_enrollment']
BASES = ('segment_count', 'problem_count', 'comment_count')
REGS = ['CQ_ONLY_LABEL_PROXIES', 'CQ_NO_ASSESSMENT_SCORE', 'CQ_NO_CATALOG_COVERAGE', 'CQ_NO_COMMENT', 'LO_NO_CURRENT_GRADE', 'LO_NO_VIDEO_COVERAGE', 'LO_NO_COMMENT']
rows = []
for variant in ('conservative', 'author_definition'):
    out = ROOT / 'work/r4_s0/pack' / ('profiles_group3' if variant == 'conservative' else 'profiles_group3_author_definition'); out.mkdir(parents=True, exist_ok=True)
    for R in REGS:
        task = R.split('_')[0]; prof = pd.read_parquet(PROF / f's0_profile_{R}.parquet'); b = set(json.load(open(LAY / f'{R}.json'))['dynamic_bases'])
        missing = [e for e in BASES if e not in b]
        cols = TIME + (EVENT if (variant == 'author_definition' or not missing) else [])
        P = PRIM[PRIM.task == task][KEY + cols + [c + '_reason' for c in cols if c + '_reason' in PRIM.columns]]
        assert P.duplicated(KEY).sum() == 0
        merged = prof[KEY].merge(P, on=KEY, how='left', validate='one_to_one'); assert len(merged) == len(prof)
        nn = {c: int(merged[c].notna().sum()) for c in cols}; assert all(v == len(prof) for v in nn.values()), nn
        new = prof.copy()
        for c in cols + [c + '_reason' for c in cols if c + '_reason' in merged.columns]:
            new[c] = merged[c].to_numpy()
        new.to_parquet(out / f's0_profile_{R}.parquet', index=False)
        rows.append({'variant': variant, 'regime': R, 'event_bases_missing_from_layout': ';'.join(missing), 'filled_columns': ';'.join(cols), 'blank_group3_columns': ';'.join([c for c in TIME + EVENT if c not in cols]), 'rows': len(new)})
pd.DataFrame(rows).to_csv(ROOT / 'work/qa22_s0g3/group3_fill_plan.csv', index=False); print(pd.DataFrame(rows).to_string())
