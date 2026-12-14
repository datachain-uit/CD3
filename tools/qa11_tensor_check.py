"""QA11 (reviewer 14/12/2026, 2.2 b): direct check on the stored model-input tensors of the five pipelines without balancing (V0, V1, V5, V9, V13).
Definition used (documented in the README): a cell is protocol-unavailable when it belongs to a phase block P<k> with k > j in the prefix test view test_P<j>
(imputation_core/meta_storage.py dq_profile: `visible = PHASES[:phase_index(phase)]` for split test; imputation_core/wide_imputation.py WideImputer.transform writes zeros for
blocks not in `observed`). In the stored tensors the flag is phase_available_P<k> = 0 and video/problem/comment_observed_mask_P<k> = 0.
For every unavailable value cell we check (i) the value equals the fixed constant 0.0, (ii) the value of the same cell in test_P4 of the same row is not reproduced
(count of cells equal to the P4 value, split into P4 value = 0 and P4 value != 0). Masks missing__<col> of unavailable cells and the phase flags are checked to be 0.
Rows of test_P<j> and test_P4 are aligned by a hash of all non-phase columns (ids, static columns, label); alignment must be a bijection.
usage: python tools/qa11_tensor_check.py <lo_tree_root> <cq_tree_root> <out_dir>   (tree root holds evaluation/W?/V?/test_P?.parquet)"""
import json, re, sys
from pathlib import Path
import numpy as np, pandas as pd

LO, CQ, OUT = (Path(a) for a in sys.argv[1:4]); OUT.mkdir(parents=True, exist_ok=True)
PH = re.compile(r'^(?P<stem>.+)_P(?P<k>[1-4])$'); FLAG = re.compile(r'^(phase_available|video_observed_mask|problem_observed_mask|comment_observed_mask)_P[1-4]$')
rows = []
for task, root in (('LO', LO), ('CQ', CQ)):
    for W in ('W1', 'W2', 'W3'):
        for V in ('V0', 'V1', 'V5', 'V9', 'V13'):
            d = root / 'evaluation' / W / V
            if not (d / 'test_P4.parquet').exists(): rows.append({'task': task, 'window': W, 'pipeline': V, 'status': 'MISSING_FILES'}); continue
            p4 = pd.read_parquet(d / 'test_P4.parquet'); cols = list(p4.columns)
            val = [c for c in cols if PH.match(c) and not c.startswith(('missing__', 'context__')) and not FLAG.match(c)]   # context__* = audit-only provenance, not model tensors (wide_imputation.py)
            msk = [c for c in cols if c.startswith('missing__') and PH.match(c)]
            flg = [c for c in cols if FLAG.match(c)]; stat = [c for c in cols if not PH.match(c)]
            h4 = pd.util.hash_pandas_object(p4[stat], index=False).to_numpy(); assert len(np.unique(h4)) == len(h4), ('P4 key not unique', task, W, V)
            idx4 = pd.Series(np.arange(len(h4)), index=h4)
            for j in (1, 2, 3):
                pj = pd.read_parquet(d / f'test_P{j}.parquet'); assert list(pj.columns) == cols
                hj = pd.util.hash_pandas_object(pj[stat], index=False).to_numpy(); ok = len(np.unique(hj)) == len(hj) and set(hj) == set(h4)
                pos = idx4.reindex(hj).to_numpy() if ok else None
                fv = [c for c in val if int(PH.match(c).group('k')) > j]; fm = [c for c in msk if int(PH.match(c).group('k')) > j]; ff = [c for c in flg if int(PH.match(c).group('k')) > j]
                A = pj[fv].to_numpy(dtype='float64'); n = len(pj)
                nan_c = np.isnan(A); first = A[0]; dev_const = int(((A != first[None, :]) & ~(nan_c & np.isnan(first)[None, :])).sum())   # cells different from the column's own constant
                nz_cols = [c for c, v in zip(fv, first) if not (v == 0)]
                rec = {'task': task, 'window': W, 'pipeline': V, 'test_view': f'test_P{j}', 'status': 'OK', 'rows': n, 'unavailable_value_columns': len(fv),
                       'cells_checked': int(A.size), 'cells_nan': int(nan_c.sum()), 'cells_not_equal_own_column_constant': dev_const, 'cells_not_equal_0': int((A != 0).sum()),
                       'columns_with_nonzero_constant': ';'.join(f'{c}={first[fv.index(c)]:g}' for c in nz_cols),
                       'distinct_values_in_cells': int(len(np.unique(A))),
                       'mask_cells_checked': int(n * len(fm)), 'mask_cells_not_0': int((pj[fm].to_numpy() != 0).sum()),
                       'flag_cells_checked': int(n * len(ff)), 'flag_cells_not_0': int((pj[ff].to_numpy() != 0).sum()), 'alignment_with_P4_bijective': bool(ok)}
                if ok:
                    B = p4[fv].to_numpy(dtype='float64')[pos]; eq = (A == B)
                    catm = np.array([c in nz_cols for c in fv]); numm = ~catm
                    rec.update({'cells_equal_to_P4_value': int(eq.sum()), 'cells_P4_value_nonzero': int((B != 0).sum()),
                                'numeric_cells': int(numm.sum() * n), 'numeric_cells_equal_to_P4_value_with_P4_value_nonzero': int((eq[:, numm] & (B[:, numm] != 0)).sum()),
                                'categorical_cells': int(catm.sum() * n), 'categorical_cells_equal_to_P4_code': int(eq[:, catm].sum()), 'categorical_cells_different_from_P4_code': int((~eq[:, catm]).sum())})
                rows.append(rec)
            print(task, W, V, 'done', flush=True)
df = pd.DataFrame(rows); df.to_csv(OUT / 'qa11_tensor_check_by_view.csv', index=False)
ok = df[df.status == 'OK']
agg = ok.groupby('task').agg(views=('rows', 'size'), cells_checked=('cells_checked', 'sum'), cells_nan=('cells_nan', 'sum'), cells_not_equal_own_column_constant=('cells_not_equal_own_column_constant', 'sum'), cells_not_equal_0=('cells_not_equal_0', 'sum'),
      mask_cells_not_0=('mask_cells_not_0', 'sum'), flag_cells_not_0=('flag_cells_not_0', 'sum'), cells_equal_to_P4_value=('cells_equal_to_P4_value', 'sum'),
      numeric_cells=('numeric_cells', 'sum'), numeric_cells_equal_to_P4_value_with_P4_value_nonzero=('numeric_cells_equal_to_P4_value_with_P4_value_nonzero', 'sum'), categorical_cells=('categorical_cells', 'sum'), categorical_cells_equal_to_P4_code=('categorical_cells_equal_to_P4_code', 'sum'), categorical_cells_different_from_P4_code=('categorical_cells_different_from_P4_code', 'sum'), max_distinct_values_in_cells=('distinct_values_in_cells', 'max')).reset_index()
agg.to_csv(OUT / 'qa11_tensor_check_by_task.csv', index=False)
summary = {'views_expected': 2 * 3 * 5 * 3, 'views_checked': int(len(ok)), 'missing': int((df.status != 'OK').sum()), 'alignment_all_bijective': bool(ok.alignment_with_P4_bijective.all()),
           'by_task': agg.to_dict('records')}
(OUT / 'summary.json').write_text(json.dumps(summary, indent=1, default=int), encoding='utf-8'); print(json.dumps(summary, indent=1, default=int)[:1500])
