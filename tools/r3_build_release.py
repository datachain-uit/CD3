"""Release r3, B-6: release r2 tables with the CQ seed-42 RNN/LSTM/GRU/BILSTM rows replaced by the re-assembly of the B-1 re-run.
seed level: the 8 160 rows of CQ x seed 42 x {RNN, LSTM, GRU, BILSTM} come from work/r3_asm/CQ_3seed_v2, every other row is the r2 row;
seed agg: the rows of CQ x {RNN, LSTM, GRU, BILSTM} come from the re-assembly (they aggregate seed 42), every other row is the r2 row.
Columns and their order are those of r2 (561 / r2 agg); list columns are stored as JSON strings as in r2. Output: work/r3_asm/release_r3."""
import json
from pathlib import Path
import pandas as pd
W = Path(__file__).resolve().parents[1] / 'work/r3_asm'
OUT = W / 'release_r3'; OUT.mkdir(exist_ok=True)
REC = ['RNN', 'LSTM', 'GRU', 'BILSTM']
def js(frame):
    for col in frame.columns[frame.dtypes == 'object']:
        frame[col] = frame[col].map(lambda v: json.dumps(v.tolist() if hasattr(v, 'tolist') else v) if isinstance(v, (list, tuple)) or hasattr(v, 'tolist') else v)
    return frame
rep = {}
for name, sel_new in (('meta_dataset_seed_level', lambda d: (d.task == 'CQ') & (d.seed == 42) & d.model_name.isin(REC)),
                      ('meta_dataset_seed_agg', lambda d: (d.task == 'CQ') & d.model_name.isin(REC))):
    r2 = pd.read_parquet(W / f'r2ref/{name}.parquet')
    new = js(pd.read_parquet(W / f'CQ_3seed_v2/{name}.parquet'))
    keep = ~sel_new(r2); take = new[sel_new(new)]
    missing = [c for c in r2.columns if c not in take.columns]
    for c in missing: take[c] = pd.NA
    take = take[r2.columns]
    for c in r2.columns:                      # dtypes as in r2
        try: take[c] = take[c].astype(r2[c].dtype)
        except (TypeError, ValueError): pass
    out = pd.concat([r2[keep], take], ignore_index=True)
    order = {k: i for i, k in enumerate(r2['meta_obs_id' if 'meta_obs_id' in r2 else r2.columns[0]])}
    keycol = 'meta_obs_id' if name.endswith('level') else 'meta_obs_id_agg'
    if keycol in r2:
        pos = {k: i for i, k in enumerate(r2[keycol])}
        assert set(out[keycol]) == set(pos), name
        out = out.iloc[out[keycol].map(pos).argsort()].reset_index(drop=True)
    assert out.shape == r2.shape, (name, out.shape, r2.shape)
    out.to_parquet(OUT / f'{name}.parquet', index=False)
    rep[name] = {'rows': len(out), 'columns': out.shape[1], 'rows_replaced': int(len(take)), 'rows_kept_from_r2': int(keep.sum()), 'columns_null_in_replaced_rows_added': missing}
    print(name, json.dumps(rep[name])[:600])
(OUT / 'build_report.json').write_text(json.dumps(rep, indent=1), encoding='utf-8')
