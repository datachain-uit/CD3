"""Sample-level prediction evidence for the 36 sampled runs of notice 18/12/2026 (item 3).
For each run: fetch the source archive (checksum-verified against the receipt of the metric recovery), read the 8 prediction files, add the two cohort columns
(seen_learner, seen_course) by matching the salted enrollment hash to the cohort flags, drop the identifier, and write one parquet per file.
Checks per run: row count equals n_eval_samples of the ALL row of the release table; each slice count equals n_eval_samples of its slice row; macro OvR ROC-AUC
of the five slices recomputed from the NEW file equals roc_auc_macro_ovr_after of the release table (empty when a class is absent).
usage: python tools/sample_pred_evidence_20261218.py SAMPLE_CSV OUT_DIR [--dry-run]   (env TEMPO_REPO_ROOT; rclone remote 'gdrive'; env TEMPO_DRIVE_ROOT_ID)"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tarfile
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.metrics import roc_auc_score

ROOT = Path(os.environ.get('TEMPO_REPO_ROOT', Path(__file__).resolve().parents[1]))
REL = ROOT / 'work/r3_w2_delivery_20261217/release_r3_final_20261218/meta_dataset_seed_level.parquet'
REC = ROOT / 'work/seed_metrics_recovery_20261216'
DRIVE = os.environ['TEMPO_DRIVE_ROOT_ID']
SALT_FILES = [ROOT / 'CQ/resuilt/private/.vastai_cq_prediction_salt', ROOT / 'CQ/resuilt/private/.cq_matched_replay_prediction_salt', ROOT / 'CQ/resuilt/private/.mantis_w2_rerun_20261215_salt',
              ROOT / 'downloads/private/cq_patchtst_prediction_salt', ROOT / 'downloads/private/lo_grid_prediction_salt', ROOT / 'downloads/private/lo_replay_protocol27_prediction_salt']
RECDIR = {('CQ', 'F'): {43: 'cq_f1_seed43', 44: 'cq_f1_seed44'}, ('LO', 'F'): {43: 'lo_f1_seed43', 44: 'lo_f1_seed44'},
          ('CQ', 'P'): {43: 'cq_patchtst_seed43', 44: 'cq_patchtst_seed44'}, ('LO', 'P'): {43: 'lo_patchtst_seed43', 44: 'lo_patchtst_seed44'},
          ('CQ', 'M'): {42: 'cq_mantis_w2_seed42', 43: 'cq_mantis_seed43', 44: 'cq_mantis_seed44'}, ('LO', 'M'): {42: 'lo_mantis_seed42', 43: 'lo_mantis_seed43', 44: 'lo_mantis_seed44'}}
BASE = {('CQ', 'P', 43): 'CQ/L1_runs/S3_model/seed=43/primary/family=PATCHTST/patchtst_seed43_cells_20261112', ('CQ', 'P', 44): 'CQ/L1_runs/S3_model/seed=44/primary/family=PATCHTST/patchtst_seed44_cells_20261116',
        ('LO', 'P', 43): 'LO/L1_runs/S3_model/seed=43/primary/family=PATCHTST/patchtst_seed43_cells_20261114', ('LO', 'P', 44): 'LO/L1_runs/S3_model/seed=44/primary/family=PATCHTST/patchtst_seed44_20261117',
        ('CQ', 'F', 44): 'CQ/L1_runs/S3_model/seed=44/primary/family=F1_RECURRENT/f1_recurrent_seed44_20261115', ('LO', 'F', 44): 'LO/L1_runs/S3_model/seed=44/primary/family=F1_RECURRENT/f1_recurrent_seed44_20261115',
        ('CQ', 'M', 43): 'CQ/L1_runs/S3_model/seed=43/primary/family=MANTIS_V2/mantis_v2_seed43_exploratory_20261111', ('LO', 'M', 43): 'LO/L1_runs/S3_model/seed=43/primary/family=MANTIS_V2/mantis_v2_seed43_exploratory_20261113',
        ('CQ', 'M', 44): 'CQ/L1_runs/S3_model/seed=44/primary/family=MANTIS_V2/mantis_v2_seed44_exploratory_20261116', ('LO', 'M', 44): 'LO/L1_runs/S3_model/seed=44/primary/family=MANTIS_V2/mantis_v2_seed44_exploratory_20261118',
        ('LO', 'M', 42): 'LO/L1_runs/S3_model/seed=42/primary/family=MANTIS_V2/mantis_v2_seed42_exploratory_20261109'}
FAM = lambda m: 'M' if m == 'MANTIS_V2' else 'P' if m == 'PATCHTST' else 'F'
CLS = {'c0': 0, 'c1': 1, 'c2': 2}

def resolve(r):
    """-> dict(remote or local archive, expected md5, receipt)"""
    t, m, w, v, s = r['task'], r['model'], r['window'], r['pipeline'], int(r['seed']); f = FAM(m)
    d = REC / RECDIR[(t, f)][s]; rp = d / (f'{m}_{w}_{v}.json' if f != 'M' else (f'{v}.json' if (t, s) == ('CQ', 42) else f'{w}_{v}.json')); rec = json.loads(rp.read_text(encoding='utf8'))
    if f == 'M' and s == 42 and t == 'CQ': return dict(local=ROOT / 'work/mantis_w2_rerun' / f'mantis_cq_W2_{v}_seed42_rerun.tar.gz', rec=rec, source=f'CQ/L1_runs/S3_model/seed=42/r3_mantis_w2_rerun_20261215/mantis_cq_W2_{v}_seed42_rerun.tar.gz', md5=None)
    if f == 'F' and s == 43: return dict(remote=rec['remote'].replace('gdrive:', ''), rec=rec, source=rec['remote'].replace('gdrive:', ''), md5=rec['drive_md5'])
    if f == 'M': p = BASE[(t, f, s)] + '/' + rec['remote']; return dict(remote=p, rec=rec, source=p, md5=rec['drive_md5'])
    p = BASE[(t, f, s)] + '/' + rec['archive']; return dict(remote=p, rec=rec, source=p, md5=rec['archive_md5'])

def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as fh:
        for b in iter(lambda: fh.read(8 << 20), b''): h.update(b)
    return h.hexdigest()
def sha(b): return hashlib.sha256(b).hexdigest()

def members_of(tar, r, rec_model):
    t, w, v, s = r['task'], r['window'], r['pipeline'], int(r['seed']); prefix = f'{t}/{w}/{v}/{rec_model}/seed={s}/predictions/'
    want = tuple('/' + prefix + x + '_' + p + '.parquet' for x in ('validation', 'test') for p in ('P1', 'P2', 'P3', 'P4'))
    ms = [m for m in tar.getmembers() if ('/' + m.name.lstrip('./')).endswith(want)]
    if not ms and rec_model == 'MANTIS_V2':
        names = [m.name.lstrip('./') for m in tar.getmembers()]
        base = f'runs/{w}/{v}/' if f'runs/{w}/{v}/run_manifest.json' in names else f'{v}/'  # per-cell result archive or the re-run archive of the CQ/W2 cell
        mf = next((m for m in tar.getmembers() if m.name.lstrip('./') == base + 'run_manifest.json'), None)
        if mf is None: raise ValueError('Mantis run manifest missing')
        rec = json.load(tar.extractfile(mf))
        for k, val in (('task', t), ('window', w), ('pipeline', v), ('seed', s)):
            if rec.get(k) != val: raise ValueError('Mantis manifest mismatch ' + k)
        ms = [m for m in tar.getmembers() if m.name.lstrip('./').startswith(base + 'predictions/') and re.search(r'/predictions/(validation|test)_P[1-4]\.parquet$', m.name)]
    if len(ms) != 8: raise ValueError(f'expected 8 prediction members, found {len(ms)}')
    return ms

def load_salts():
    out = []; seen = set()
    for p in SALT_FILES:
        if p.is_file():
            s = p.read_bytes().decode('utf8').rstrip('\n'); h = hashlib.sha256(s.encode()).digest()
            if h not in seen: out.append(s); seen.add(h)
    return out

def auc(y, p):
    if len(np.unique(y)) < 3: return None
    try:
        a = float(roc_auc_score(y, p, multi_class='ovr', average='macro', labels=[0, 1, 2])); return a if np.isfinite(a) else None
    except ValueError: return None

def build_run(r, archive, out_dir, rel, flags_cache, salts):
    t, m, w, v, s = r['task'], r['model'], r['window'], r['pipeline'], int(r['seed']); inv = []; ver = []
    if t not in flags_cache: flags_cache[t] = pd.read_parquet(ROOT / f'work/phaseB/seen_flags_{t}.parquet', columns=['window_id', 'split_name', 'phase_id', 'enrollment_id', 'seen_learner', 'seen_course'])
    flags = flags_cache[t]; flags = flags[flags.window_id == w]
    with tarfile.open(archive, 'r:*') as tar:
        for mem in members_of(tar, r, m):
            raw = tar.extractfile(mem).read(); stem = Path(mem.name).stem; split, phase = stem.split('_'); SP = split.upper()
            pred = pd.read_parquet(__import__('io').BytesIO(raw)); sub = flags[(flags.split_name == SP) & (flags.phase_id == phase)]
            if pred.enrollment_id_hash.duplicated().any(): raise ValueError('duplicate prediction hash')
            ph = set(pred.enrollment_id_hash)
            ok = [x for x in salts if all(hashlib.sha256(f'{x}|{e}'.encode()).hexdigest() in ph for e in sub.enrollment_id.astype(str).head(100))]
            if len(ok) != 1: raise ValueError(f'salt matches {len(ok)} for {SP} {phase}')
            hh = sub.enrollment_id.astype(str).map(lambda e: hashlib.sha256(f'{ok[0]}|{e}'.encode()).hexdigest())
            sub = sub.assign(_h=hh.values)[['_h', 'seen_learner', 'seen_course']]
            merged = pred.merge(sub, left_on='enrollment_id_hash', right_on='_h', how='left', validate='one_to_one')
            if merged[['seen_learner', 'seen_course']].isna().any().any(): raise ValueError('unmatched cohort rows')
            if len(merged) != len(pred): raise ValueError('merge changed the row count')
            res = merged[['y_true', 'y_pred', 'prob_c0', 'prob_c1', 'prob_c2', 'seen_learner', 'seen_course']].copy()
            for c in ('prob_c0', 'prob_c1', 'prob_c2', 'y_true', 'y_pred'):
                if res[c].dtype != pred[c].dtype: raise ValueError('dtype changed ' + c)
            name = f'{t}_{m}_{w}_{v}_seed{s}_{split}_{phase}.parquet'; path = out_dir / name; res.to_parquet(path, index=False)
            back = pd.read_parquet(path); y = back.y_true.map(CLS).to_numpy(); P = back[['prob_c0', 'prob_c1', 'prob_c2']].to_numpy()
            rr = rel[(rel.window_id == w) & (rel.pipeline_id == v) & (rel.seed == s) & (rel.eval_split == SP) & (rel.phase_id == phase)]
            n_ok = None
            for axis, val, col in (('ALL', 'ALL', None), ('LEARNER', 'SEEN', 'seen_learner'), ('LEARNER', 'UNSEEN', 'seen_learner'), ('COURSE', 'SEEN', 'seen_course'), ('COURSE', 'UNSEEN', 'seen_course')):
                msk = np.ones(len(back), bool) if col is None else (back[col].to_numpy() == (1 if val == 'SEEN' else 0))
                ref = rr[(rr.subgroup_axis == axis) & (rr.subgroup_value == val)]
                if len(ref) != 1: raise ValueError('release row missing for ' + axis + val)
                exp_auc = ref.roc_auc_macro_ovr_after.iloc[0]; got = auc(y[msk], P[msk]); n = int(msk.sum())
                same = (got is None and pd.isna(exp_auc)) or (got is not None and not pd.isna(exp_auc) and abs(got - float(exp_auc)) <= 1e-9)
                ver.append(dict(file=name, split=SP, phase=phase, axis=axis, value=val, n_rows=n, n_eval_release=int(ref.n_eval_samples.iloc[0]), n_match=n == int(ref.n_eval_samples.iloc[0]),
                                auc_new=got, auc_release=None if pd.isna(exp_auc) else float(exp_auc), auc_match=bool(same), class_absent=len(np.unique(y[msk])) < 3))
            inv.append(dict(file=name, rows=len(res), sha256=sha(path.read_bytes()), source_member=mem.name.lstrip('./'), source_member_sha256=sha(raw)))
    return inv, ver

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('sample_csv'); ap.add_argument('out_dir'); ap.add_argument('--dry-run', action='store_true'); ap.add_argument('--resume', action='store_true', help='keep the runs already in inventory.csv and process only the others'); a = ap.parse_args()
    out = Path(a.out_dir); out.mkdir(parents=True, exist_ok=True); runs = pd.read_csv(a.sample_csv).to_dict('records')
    plan = [(r, resolve(r)) for r in runs]
    if a.dry_run:
        for r, p in plan: print(r['task'], r['model'], r['window'], r['pipeline'], r['seed'], '->', p['source'])
        return
    rel = pd.read_parquet(REL, columns=['task', 'window_id', 'pipeline_id', 'model_name', 'seed', 'eval_split', 'phase_id', 'subgroup_axis', 'subgroup_value', 'n_eval_samples', 'roc_auc_macro_ovr_after'])
    salts = load_salts(); flags_cache = {}; inv_all = []; ver_all = []; failed = []; tmp = out / '_download'; tmp.mkdir(exist_ok=True)
    if a.resume and (out / 'inventory.csv').exists():
        inv_all = pd.read_csv(out / 'inventory.csv').to_dict('records'); ver_all = pd.read_csv(out / 'verification_slices.csv').to_dict('records')
        have = {x['run'] for x in inv_all}; plan = [(r, p) for r, p in plan if f"{r['task']}_{r['model']}_{r['window']}_{r['pipeline']}_seed{r['seed']}" not in have]
    for r, p in plan:
        key = f"{r['task']}_{r['model']}_{r['window']}_{r['pipeline']}_seed{r['seed']}"
        try:
            relm = rel[(rel.task == r['task']) & (rel.model_name == r['model'])]
            if 'local' in p: archive = p['local']; delete = False
            else:
                archive = tmp / Path(p['remote']).name; delete = True
                if not archive.exists():
                    if shutil.disk_usage(out).free < 4 * 1024 ** 3: raise RuntimeError('less than 4 GiB free')
                    subprocess.run(['rclone', 'copyto', 'gdrive:' + p['remote'], str(archive), '--drive-root-folder-id', DRIVE, '--checksum'], check=True)
                if p['md5'] and md5(archive).lower() != p['md5'].lower(): raise ValueError('archive MD5 differs from the receipt')
            inv, ver = build_run(r, archive, out, relm, flags_cache, salts)
            for x in inv: x.update(run=key, source_archive=p['source'], source_archive_md5=p['md5'])
            inv_all += inv; ver_all += ver
            print('OK', key, len(inv), flush=True)
        except Exception as e:
            failed.append(dict(run=key, error=repr(e)[:300])); print('FAIL', key, repr(e)[:200], flush=True)
        finally:
            if 'remote' in p:
                nxt = [Path(q['remote']).name for rr, q in plan[plan.index((r, p)) + 1:] if 'remote' in q]
                f = tmp / Path(p['remote']).name
                if f.exists() and f.name not in nxt: f.unlink()
        pd.DataFrame(inv_all).to_csv(out / 'inventory.csv', index=False); pd.DataFrame(ver_all).to_csv(out / 'verification_slices.csv', index=False); pd.DataFrame(failed).to_csv(out / 'failed_runs.csv', index=False)
    shutil.rmtree(tmp, ignore_errors=True)

if __name__ == '__main__': main()
