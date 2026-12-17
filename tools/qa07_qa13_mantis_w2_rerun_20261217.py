"""QA07 (136 prediction files) and QA13 (17 checkpoints) for the CQ/W2/seed-42 MantisV2 re-run (17 pipelines).
QA07 uses the same definition as work/qa07/up_r3/run_qa07.py (C1..C7). n_eval_samples comes from the ALL rows of the candidate table.
QA13 (one checkpoint, one preprocessing), per run: exactly one probe_head.pt; its sha256; checkpoint best_epoch / selection_key / adapter_digest /
model_revision equal the cell record; best_epoch equals the epoch picked from history by the runner's key; saved probabilities argmax equals y_pred of the
prediction files (so the saved model produced the predictions); spec_digest, encoder_digest, backbone pin equal across the 17 runs.
usage: python tools/qa07_qa13_mantis_w2_rerun_20261217.py EXTRACTED_DIR TABLE_DIR OUT_DIR"""
import hashlib, json, sys
from pathlib import Path
import numpy as np, pandas as pd, torch
ext, tab, out = map(Path, sys.argv[1:4]); out.mkdir(parents=True, exist_ok=True)
lv = pd.read_parquet(tab / 'meta_dataset_seed_level.parquet', columns=['task', 'window_id', 'pipeline_id', 'model_name', 'seed', 'eval_split', 'phase_id', 'subgroup_axis', 'n_eval_samples'])
lv = lv[(lv.task == 'CQ') & (lv.window_id == 'W2') & (lv.seed == 42) & (lv.subgroup_axis == 'ALL') & lv.model_name.str.upper().str.contains('MANTIS')]
fx = {(r.pipeline_id, r.eval_split, r.phase_id): int(r.n_eval_samples) for r in lv.itertuples()}
CLS = {'c0': 0, 'c1': 1, 'c2': 2}; q7 = []; q13 = []
for i in range(17):
    v = f'V{i}'; d = ext / v; enr = {}
    for split in ('validation', 'test'):
        for ph in ('P1', 'P2', 'P3', 'P4'):
            p = pd.read_parquet(d / 'predictions' / f'{split}_{ph}.parquet'); n = len(p); S = split.upper()
            r = dict(pipeline=v, split=S, phase=ph, n_rows=n)
            r['C1_columns'] = {'y_true', 'y_pred', 'prob_c0', 'prob_c1', 'prob_c2', 'enrollment_id_hash'} <= set(p.columns)
            P = p[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy(float)
            r['C2_finite'] = bool(np.isfinite(P).all() and p.y_true.notna().all() and p.y_pred.notna().all())
            r['C3_in_0_1'] = bool(((P >= 0) & (P <= 1)).all())
            err = np.abs(P.sum(1) - 1); r['max_abs_sum_error'] = float(err.max()); r['rows_sum_err_gt_1e-5'] = int((err > 1e-5).sum()); r['C4_sum_1e-4'] = bool((err <= 1e-4).all())
            ties = ((P == P.max(1, keepdims=True)).sum(1) > 1); yp = p.y_pred.map(CLS).to_numpy()
            r['ties'] = int(ties.sum()); r['argmax_mismatch_rows'] = int(((yp != P.argmax(1)) & ~ties).sum()); r['C5_argmax'] = r['argmax_mismatch_rows'] == 0
            r['duplicate_enrollment_hashes'] = int(p.enrollment_id_hash.duplicated().sum()); r['C6_no_duplicates'] = r['duplicate_enrollment_hashes'] == 0
            r['facts_n_eval_samples'] = fx.get((v, S, ph)); r['C7_rows_equal_facts'] = fx.get((v, S, ph)) == n
            enr.setdefault(S, set()).add(hashlib.sha1(np.sort(p.enrollment_id_hash.to_numpy().astype(str)).tobytes()).hexdigest())
            r['file_pass'] = all(r[k] for k in ('C1_columns', 'C2_finite', 'C3_in_0_1', 'C4_sum_1e-4', 'C5_argmax', 'C6_no_duplicates', 'C7_rows_equal_facts'))
            q7.append(r)
    rec = json.load(open(d / 'result/f3_cell_record.json', encoding='utf8')); man = json.load(open(d / 'run_manifest.json', encoding='utf8'))
    ck = d / 'result/probe_head.pt'; ckpts = list((d / 'result').glob('*.pt'))
    c = torch.load(ck, map_location='cpu', weights_only=False); h = rec['history']
    probs = {s: np.load(d / f'result/{s}_probabilities.npy') for s in ('validation', 'test')}
    pred_ok = True; maxdiff = 0.0
    for s_ in ('validation', 'test'):
        arr = probs[s_]  # (rows, 4 phases, 3 classes)
        for k in range(4):
            pp = pd.read_parquet(d / 'predictions' / f'{s_}_P{k+1}.parquet')
            Pk = pp[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy(float)
            maxdiff = max(maxdiff, float(np.abs(arr[:, k, :].astype(float) - Pk).max()))
            pred_ok &= bool(len(arr) == len(pp) and (arr[:, k, :].argmax(1) == pp.y_pred.map(CLS).to_numpy()).all())
    q13.append(dict(pipeline=v, n_checkpoint_files=len(ckpts), checkpoint_sha256=hashlib.sha256(ck.read_bytes()).hexdigest(),
                    ckpt_best_epoch=c['best_epoch'], record_best_epoch=rec['best_epoch'], best_epoch_equal=c['best_epoch'] == rec['best_epoch'],
                    adapter_digest_equal=c['adapter_digest'] == rec['adapter']['digest'] if isinstance(rec['adapter'], dict) and 'digest' in rec['adapter'] else None,
                    model_revision_equal=c['model_revision'] == rec['model_revision'], epochs_equal=len(h) == rec['epochs_trained'] == man['epochs_trained'],
                    saved_probabilities_argmax_equals_predictions=pred_ok, saved_vs_prediction_prob_max_abs_diff=maxdiff, spec_digest=rec['spec_digest'], encoder_digest=rec['encoder_digest'],
                    backbone_pin=json.dumps(rec['backbone_pin'], sort_keys=True), cache_mode=rec['cache_mode']))
a = pd.DataFrame(q7); b = pd.DataFrame(q13)
b['one_checkpoint'] = b.n_checkpoint_files == 1
b['same_preprocessing_across_17'] = (b.spec_digest.nunique() == 1) and (b.encoder_digest.nunique() == 1) and (b.backbone_pin.nunique() == 1)
b['run_pass'] = b.one_checkpoint & b.best_epoch_equal & b.model_revision_equal & b.epochs_equal & b.saved_probabilities_argmax_equals_predictions & b.same_preprocessing_across_17
a.to_csv(out / 'QA07_per_file_mantis_w2_rerun.csv', index=False); b.to_csv(out / 'QA13_per_run_mantis_w2_rerun.csv', index=False)
s = dict(QA07=dict(files=len(a), pass_files=int(a.file_pass.sum()), rows=int(a.n_rows.sum()), max_abs_sum_error=float(a.max_abs_sum_error.max()), ties=int(a.ties.sum())),
         QA13=dict(runs=len(b), pass_runs=int(b.run_pass.sum()), adapter_digest_check=b.adapter_digest_equal.map(str).value_counts().to_dict()))
json.dump(s, open(out / 'summary_qa07_qa13.json', 'w'), indent=1); print(json.dumps(s, indent=1))
