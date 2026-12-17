"""Independent verification of the CQ/W2 MantisV2 re-run delivery: re-derives the numbers stated in the reply from the tars and the package.
usage: python tools/verify_w2_delivery_20261217.py PACKAGE_DIR TARS_DIR V0_1212_PRED_DIR LETTER_MD SCRATCH_DIR"""
import glob, hashlib, json, os, re, shutil, subprocess, sys, tarfile
import numpy as np, pandas as pd
from sklearn.metrics import f1_score
P, TARS, V0OLD, LETTER, TMP = sys.argv[1:6]; P = P.rstrip('/') + '/'
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
res = []
FORBID = os.environ.get('VERIFY_FORBIDDEN_REGEX', '')  # regex of user names / hosts / addresses that must not appear; supplied by the caller
def chk(n, ok, d=''): res.append((n, bool(ok), d)); print(('PASS ' if ok else 'FAIL ') + n, d, flush=True)
m = json.load(open(P + 'release_candidate/meta_release_manifest.json', encoding='utf8'))
chk('seed_level sha = manifest', sha(P + 'release_candidate/meta_dataset_seed_level.parquet') == m['seed_level_sha256'])
chk('seed_agg sha = manifest', sha(P + 'release_candidate/meta_dataset_seed_agg.parquet') == m['seed_agg_sha256'])
L = pd.read_parquet(P + 'release_candidate/meta_dataset_seed_level.parquet')
chk('table dims 73440 x 561', L.shape == (73440, 561), str(L.shape))
sc = L[(L.task == 'CQ') & (L.window_id == 'W2') & (L.seed == 42) & L.model_name.str.upper().str.contains('MANTIS')]
chk('17 pipelines x 40 rows = 680', len(sc) == 680 and sc.pipeline_id.nunique() == 17)
t = sc[(sc.subgroup_axis == 'ALL') & (sc.eval_split == 'TEST')]
C = {'c0': 0, 'c1': 1, 'c2': 2}; bad = 0; nfile = 0; nrows = 0; maxerr = 0.0; argbad = 0; v0eq = None
for i in range(17):
    d = os.path.join(TMP, f'V{i}'); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    with tarfile.open(f'{TARS}/mantis_cq_W2_V{i}_seed42_rerun.tar.gz') as tf:
        tf.extractall(d, members=[x for x in tf.getmembers() if '/predictions/' in x.name or x.name.endswith('run_manifest.json')], filter='data')
    for k in range(1, 5):
        for sp in ('validation', 'test'):
            pr = pd.read_parquet(f'{d}/V{i}/predictions/{sp}_P{k}.parquet'); nfile += 1; nrows += len(pr)
            Pm = pr[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy(float); maxerr = max(maxerr, float(np.abs(Pm.sum(1) - 1).max()))
            argbad += int((Pm.argmax(1) != pr.y_pred.map(C).to_numpy()).sum())
            if sp == 'test':
                f = f1_score(pr.y_true.map(C), pr.y_pred.map(C), average='macro')
                v = t[(t.pipeline_id == f'V{i}') & (t.phase_id == f'P{k}')].macro_f1_after.iloc[0]
                bad += abs(f - v) > 1e-9
    if i == 0:
        v0eq = True; mx = 0.0
        for sp in ('validation', 'test'):
            for k in range(1, 5):
                x = pd.read_parquet(f'{d}/V0/predictions/{sp}_P{k}.parquet'); y = pd.read_parquet(f'{V0OLD}/predictions/{sp}_P{k}.parquet')
                v0eq &= x.y_pred.equals(y.y_pred); mx = max(mx, float(np.abs(x[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy() - y[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy()).max()))
        chk('V0 new vs 12/12 V0 re-run: labels equal and probabilities max diff 0', v0eq and mx == 0, f'max diff {mx}')
    shutil.rmtree(d, ignore_errors=True)
chk('136 prediction files, rows 24,545,756', nfile == 136 and nrows == 24545756, f'{nfile} files {nrows} rows')
chk('sum-of-probabilities error <= 1e-4 (max)', maxerr <= 1e-4, f'{maxerr:.3e}'); chk('y_pred = argmax everywhere', argbad == 0, f'{argbad} rows')
chk('Macro-F1 test (table) = recomputed from prediction files, 68 values', bad == 0, f'{int(bad)} mismatches')
b = pd.read_csv(P + 'QA_and_diff/bang_17_lan_chay.csv')
chk('17-row table = release table (4 dp)', all(abs(b.set_index('P').loc[f'V{i}', f'P{k}'] - t[(t.pipeline_id == f'V{i}') & (t.phase_id == f'P{k}')].macro_f1_after.iloc[0]) < 6e-5 for i in range(17) for k in range(1, 5)))
chk('hours 22.40 and kWh 1.289', abs(b.hours.sum() - 22.40) < 0.02 and abs(b.kwh.sum() - 1.289) < 0.002, f'{b.hours.sum():.2f} h, {b.kwh.sum():.3f} kWh')
o = pd.read_csv(P + 'QA_and_diff/qa_outcomes_release_r3_candidate_w2rerun.csv', encoding='utf-8-sig').set_index('check_id')
chk('QA table: QA07 1768, QA13 221, QA18 6248382, QA16 28 (official manifest)', tuple(o.loc[q, 'n_units_checked'] for q in ('QA07', 'QA13', 'QA18', 'QA16')) == (1768, 221, 6248382, 28))
chk('QA17 row is PARTIAL and code_commit is filled for every run row', o.loc['QA17', 'status'] == 'PARTIAL' and all(str(o.loc[q, 'code_commit']).strip() for q in o.index if o.loc[q, 'status'] != 'NOT_RUN'))
v0 = pd.read_csv(P + 'QA_and_diff/v0_vs_1212_rerun.csv'); chk('V0 comparison file: 8 files, labels equal, probability diff 0', len(v0) == 8 and v0.y_pred_equal.all() and (v0.prob_max_abs_diff == 0).all())
chk('QA statuses', all(o.loc[q, 'status'] == 'PASS' for q in ['QA%02d' % n for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16, 18, 19, 20, 22, 24)]) and o.loc['QA12', 'status'] == 'PARTIAL')
q = pd.read_csv(P + 'B8_meta/output_checks/meta_output_qa.csv'); chk('meta output QA 50/50 PASS', len(q) == 50 and (q.status == 'PASS').all())
pr_ = pd.read_csv(P + 'B8_meta/negative_control_5_permutations/permutation_results.csv'); dl = pr_.regret_delta_permuted_minus_original
chk('negative control: 60 rows, replay diff 0, mean -0.0029, range -0.0292..0.0055, 32 higher', len(pr_) == 60 and pr_.official_replay_abs_diff.abs().max() == 0 and round(dl.mean(), 4) == -0.0029 and round(dl.min(), 4) == -0.0292 and round(dl.max(), 4) == 0.0055 and int((dl > 0).sum()) == 32)
dc = pd.read_csv(P + 'QA_and_diff/diff_by_column.csv'); rr = pd.read_csv(P + 'QA_and_diff/rows_per_run.csv'); sl = dc[dc.table == 'meta_dataset_seed_level']
chk('diff report: 17 runs x 40 rows changed; 70,570 seed-level rows changed outside the 680 rows (69,210 outside the cell for all seeds), in 28 columns', (rr[rr.seed == 42].rows_changed == 40).all() and len(rr[rr.seed == 42]) == 17 and int(rr.rows_changed_outside_rerun_set.iloc[0]) == 70570 and int(rr.rows_changed_outside_cell_all_seeds.iloc[0]) == 69210 and int((sl.rows_changed_outside_rerun_set > 0).sum()) == 28)
chk('manifest states it supersedes the 12/12 candidate', 'supersedes_candidate' in m)
bad = 0
for l in open(P + 'SHA256SUMS.txt'):
    h, p = re.split(r' \*|  ', l.rstrip('\n'), maxsplit=1); bad += sha(P + p) != h
chk('package SHA256SUMS', bad == 0, f'{int(bad)} bad')
txt = open(LETTER, encoding='utf8').read()
chk('letter states 22,40 h / 1,289 kWh / 136 / 24.545.756 / 6.248.382', all(s in txt for s in ('22,40', '1,289', '136/136', '24.545.756', '6.248.382')))
sens = [f for f in glob.glob(P + '**/*', recursive=True) + [LETTER] if os.path.isfile(f) and f.endswith(('.md', '.csv', '.json', '.py', '.txt', '.log')) and FORBID and re.search(FORBID, open(f, encoding='utf8', errors='ignore').read())]
chk('forbidden strings absent from package text and letter' + ('' if FORBID else ' (no pattern supplied: not checked)'), not sens, str(sens[:3]))
pd.DataFrame(res, columns=['check', 'pass', 'detail']).to_csv(os.path.join(os.path.dirname(os.path.dirname(P.rstrip('/'))) if False else TMP, 'verify_results.csv'), index=False)
print(sum(r[1] for r in res), '/', len(res), 'PASS')
