"""Build isolated r3 cost correction and validate seed aggregation against baseline."""
from pathlib import Path
import hashlib
import json
import sys
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tmp/metamodel_handoff_20261121'))
from metamodel import assemble as A
from metamodel import contracts as C

src = ROOT/'work/mantis_w2_rerun/release_r3'
proposal = ROOT/'work/qa17_independent_20261215/resource_per_run_proposed_correction.csv'
out = ROOT/'work/r3_cost_repair_candidate_20261215'
out.mkdir(parents=True, exist_ok=True)
seed = pd.read_parquet(src/'meta_dataset_seed_level.parquet')
agg = pd.read_parquet(src/'meta_dataset_seed_agg.parquet')
scope = (seed.task == 'CQ') & (seed.window_id == 'W2') & (seed.model_name == 'MANTIS_V2')
ss = seed.loc[scope].copy()
assert len(ss) == 2040 and set(ss.seed) == {42,43,44}
old = agg[(agg.task == 'CQ') & (agg.window_id == 'W2') & (agg.model_name == 'MANTIS_V2')].copy()
assert len(old) == 680
opts = dict(planned_seeds=(42,43,44), objective_stem='acctempo_m3_cal', energy_measured_types=('MEASURED','NVML_COUNTER'))
baseline = A.aggregate_seeds(ss, **opts)
keys = [x for x in C.KEY_FIELDS if x != 'seed']
assert len(baseline) == len(old) and set(baseline.columns) == set(old.columns)
baseline = baseline.set_index(keys).sort_index()
old = old.set_index(keys).sort_index()
assert baseline.index.equals(old.index)
bad = []
for col in old.columns:
    a,b = baseline[col],old[col]
    if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
        av,bv = pd.to_numeric(a,errors='coerce').to_numpy(dtype=float),pd.to_numeric(b,errors='coerce').to_numpy(dtype=float)
        if not np.allclose(av,bv,rtol=1e-10,atol=1e-10,equal_nan=True): bad.append(col)
    elif not a.fillna('<NULL>').astype(str).equals(b.fillna('<NULL>').astype(str)):
        bad.append(col)
if bad:
    (out/'baseline_aggregation_mismatch.json').write_text(json.dumps(bad,indent=2),encoding='utf8')
    raise ValueError(f'Baseline aggregator does not reproduce candidate: {len(bad)} columns; see mismatch file')

facts = pd.read_csv(proposal)
facts = facts[(facts.task=='CQ')&(facts.window_id=='W2')&(facts.seed==42)&(facts.model_name=='MANTIS_V2')]
times = facts.set_index('pipeline_id').train_seconds.to_dict()
assert set(times)=={f'V{i}' for i in range(17)}
change = scope & (seed.seed==42)
assert change.sum()==680
seed.loc[change,'time_train_s_after'] = seed.loc[change,'pipeline_id'].map(times).astype(float)
seed.loc[change,'time_train_s_before'] = float(times['V0'])
seed.loc[change,'time_train_s_ratio'] = seed.loc[change,'time_train_s_after']/float(times['V0'])
seed.loc[change,'time_train_s_delta'] = seed.loc[change,'time_train_s_after']-float(times['V0'])
updated = A.aggregate_seeds(seed.loc[scope].copy(),**opts).set_index(keys).sort_index()
assert updated.index.equals(old.index)
different = []
for col in old.columns:
    a,b = updated[col],old[col]
    if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
        av,bv = pd.to_numeric(a,errors='coerce').to_numpy(dtype=float),pd.to_numeric(b,errors='coerce').to_numpy(dtype=float)
        same = np.allclose(av,bv,rtol=1e-10,atol=1e-10,equal_nan=True)
    else: same = a.fillna('<NULL>').astype(str).equals(b.fillna('<NULL>').astype(str))
    if not same: different.append(col)
unexpected = [x for x in different if not x.startswith('time_train_s_')]
if unexpected: raise ValueError(f'Unexpected changed aggregate columns: {unexpected}')
target = (agg.task=='CQ')&(agg.window_id=='W2')&(agg.model_name=='MANTIS_V2')
keyed = agg.loc[target].set_index(keys)
keyed.update(updated[different])
for col in different:
    agg.loc[target,col] = keyed[col].to_numpy()
seed.to_parquet(out/'meta_dataset_seed_level.parquet',index=False)
agg.to_parquet(out/'meta_dataset_seed_agg.parquet',index=False)
report={'status':'candidate_only','baseline_aggregation':'PASS','seed_rows_updated':int(change.sum()),'agg_rows_updated':len(updated),'agg_columns_updated':different,'source_resource':str(proposal.relative_to(ROOT)),'source_resource_sha256':hashlib.sha256(proposal.read_bytes()).hexdigest()}
(out/'repair_report.json').write_text(json.dumps(report,indent=2),encoding='utf8')
print(json.dumps(report,indent=2))
