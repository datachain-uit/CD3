"""Compare two runs of the same MantisV2 cell (labels, Macro-F1 test P1-P4, best epoch, epochs).
usage: python tools/compare_v0_rerun_20261217.py RUN_DIR_A RUN_DIR_B LABEL_A LABEL_B OUT_CSV
RUN_DIR holds predictions/*.parquet and result/f3_cell_record.json (extracted run directory)."""
import json, sys
import numpy as np, pandas as pd
from sklearn.metrics import f1_score
a, b, la, lb, out = sys.argv[1:6]; C = {'c0': 0, 'c1': 1, 'c2': 2}; rows = []
for sp in ('validation', 'test'):
    for k in range(1, 5):
        x = pd.read_parquet(f'{a}/predictions/{sp}_P{k}.parquet'); y = pd.read_parquet(f'{b}/predictions/{sp}_P{k}.parquet')
        same_ids = x.enrollment_id_hash.equals(y.enrollment_id_hash)
        P = ['prob_c0', 'prob_c1', 'prob_c2']
        rows.append(dict(split=sp, phase=f'P{k}', n_rows_a=len(x), n_rows_b=len(y), enrollment_hash_equal=same_ids, y_true_equal=x.y_true.equals(y.y_true), y_pred_equal=x.y_pred.equals(y.y_pred),
                         label_agreement=float((x.y_pred.to_numpy() == y.y_pred.to_numpy()).mean()), prob_max_abs_diff=float(np.abs(x[P].to_numpy(float) - y[P].to_numpy(float)).max()),
                         macro_f1_a=float(f1_score(x.y_true.map(C), x.y_pred.map(C), average='macro')), macro_f1_b=float(f1_score(y.y_true.map(C), y.y_pred.map(C), average='macro'))))
R = pd.DataFrame(rows); R['macro_f1_diff'] = R.macro_f1_b - R.macro_f1_a
ra = json.load(open(f'{a}/result/f3_cell_record.json', encoding='utf8')); rb = json.load(open(f'{b}/result/f3_cell_record.json', encoding='utf8'))
S = pd.DataFrame([dict(item='best_epoch', a=ra['best_epoch'], b=rb['best_epoch']), dict(item='epochs_trained', a=ra['epochs_trained'], b=rb['epochs_trained']),
                  dict(item='selection_key', a=json.dumps(ra['selection_key']), b=json.dumps(rb['selection_key'])), dict(item='cache_mode', a=ra['cache_mode'], b=rb['cache_mode']),
                  dict(item='spec_digest', a=ra['spec_digest'][:16], b=rb['spec_digest'][:16]), dict(item='encoder_digest', a=ra['encoder_digest'][:16], b=rb['encoder_digest'][:16])])
S.columns = ['item', la, lb]; R = R.rename(columns={'n_rows_a': f'n_rows_{la}', 'n_rows_b': f'n_rows_{lb}', 'macro_f1_a': f'macro_f1_{la}', 'macro_f1_b': f'macro_f1_{lb}'})
R.to_csv(out, index=False); S.to_csv(out.replace('.csv', '_cell_record.csv'), index=False)
print(R.to_string()); print(S.to_string())
print('ALL IDENTICAL' if R.y_pred_equal.all() and (R.prob_max_abs_diff == 0).all() and S.iloc[:2].apply(lambda r: r.iloc[1] == r.iloc[2], axis=1).all() else 'DIFFERENT')
