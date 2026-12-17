"""Summaries of what changed between two runs of the ten meta configurations: mean_regret differences per config and hypothesis status changes.
usage: python tools/summarize_meta_run_changes_20261217.py OLD_RUNS_DIR NEW_RUNS_DIR OUT_DIR"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
old, new, out = map(Path, sys.argv[1:4])
cfgs = ['full_main_cal_time', 'full_sens_v1', 'full_sens_energy', 'full_sens_conservative', 'full_obj_perf', 'full_obj_macrof1', 'var_all_only_main', 'var_task_pooled_main', 'var_all_rows_baselines_main', 'var_drop_small_main']
K = ['protocol', 'fold_id', 'strategy', 'feature_set']; rm = []; hy = []
for c in cfgs:
    a = pd.read_parquet(old / c / 'mm_metrics.parquet'); b = pd.read_parquet(new / c / 'mm_metrics.parquet')
    m = a.merge(b, on=K, suffixes=('_o', '_n'), how='outer', indicator=True)
    both = m[m._merge == 'both']; d = (both.mean_regret_n - both.mean_regret_o)
    rm.append(dict(config=c, rows_old=len(a), rows_new=len(b), rows_matched=len(both), median_abs_diff=float(d.abs().median()), max_abs_diff=float(d.abs().max()),
                   frac_rows_changed=float((d.abs() > 1e-12).mean()), max_abs_diff_CQ=float(d[both.fold_id.str.startswith('CQ')].abs().max()) if both.fold_id.str.startswith('CQ').any() else np.nan,
                   max_abs_diff_LO=float(d[both.fold_id.str.startswith('LO')].abs().max()) if both.fold_id.str.startswith('LO').any() else np.nan))
    ha = pd.read_parquet(old / c / 'mm_hypotheses.parquet'); hb = pd.read_parquet(new / c / 'mm_hypotheses.parquet')
    hk = [k for k in ['analysis_role', 'protocol', 'task_scope', 'hypothesis', 'comparison', 'fold_id'] if k in ha.columns]
    mh = ha.merge(hb, on=hk, suffixes=('_o', '_n'), how='outer', indicator='mrg')
    for r in mh.itertuples():
        so, sn = getattr(r, 'status_o', None), getattr(r, 'status_n', None); po, pn = getattr(r, 'supported_o', None), getattr(r, 'supported_n', None)
        if r.mrg != 'both' or str(so) != str(sn) or str(po) != str(pn):
            hy.append(dict(config=c, **{k: getattr(r, k) for k in hk}, merge=r.mrg, status_old=so, status_new=sn, supported_old=po, supported_new=pn,
                           estimate_old=getattr(r, 'estimate_o', np.nan), estimate_new=getattr(r, 'estimate_n', np.nan)))
pd.DataFrame(rm).to_csv(out / 'meta_mean_regret_change_by_config.csv', index=False)
pd.DataFrame(hy).to_csv(out / 'meta_hypothesis_status_changes.csv', index=False)
print(pd.DataFrame(rm).to_string()); print(len(hy), 'hypothesis rows with a changed status/supported flag')
