"""Release r3, B-4: column roles (QA19) and null reasons (QA18) written into the r3 tables.

Roles: the 54 UNASSIGNED columns of the r2 dictionary get the role of the errata of release r2 (version 2 of the roles file: the eight evpool_*
columns are DIAG, decision Q-59; the other 46 roles as proposed in the first errata). Null reasons: the structural rules of the r2 errata
(errata_e/build_null_errata.py of tools/delivery_20261126) are evaluated on the r3 seed-level table, with one change: the "older facts
schema" package is now only the LO seed-42 recurrent package, because the CQ seed-42 recurrent rows were re-run with the current schema.
Every NULL cell without a reason that a rule explains gets its reason code in the null_reason_map of its row. Cells no rule explains are listed.
Inputs: work/r3_asm/b4/{meta_dataset_seed_level.parquet, meta_column_dictionary.csv, build_null_errata_r2.py, release_r2_errata_column_roles_v2.csv}.
Output: work/r3_asm/b4/out/{meta_dataset_seed_level.parquet, meta_column_dictionary.csv, b4_null_reason_summary.csv, b4_unexplained_cells.csv}."""
import json, os, re, sys
from pathlib import Path
import numpy as np, pandas as pd

B = Path(__file__).resolve().parents[1] / 'work/r3_asm/b4'
OUTD = B / 'out'; OUTD.mkdir(exist_ok=True)
src = (B / 'build_null_errata_r2.py').read_text(encoding='utf-8')
src = src.replace("old = (seed == 42) & (tier == 'F1_RECURRENT')", "old = (seed == 42) & (tier == 'F1_RECURRENT') & (task == 'LO')")
assert "& (task == 'LO')" in src
src = src.replace("Wcov.to_pickle(OUT + '_overlay_cov.pkl')", "")
os.environ['RELEASE_DIR'] = str(B) + '/'; os.environ['OUT_DIR'] = str(OUTD) + '/'
g = {'__name__': '__r3_b4__', '__file__': str(B / 'build_null_errata_r2.py')}
exec(compile(src, 'build_null_errata_r2.py', 'exec'), g)
df, Wd, spec, cand, N = g['df'], g['Wd'], g['spec'], g['cand'], g['N']
T = g['T']
# per-cell codes
nrm = df.null_reason_map.fillna('{}').to_numpy()
add = [dict() for _ in range(N)]
unexpl = []
summ = []
for c in cand:
    if c not in spec:
        unexpl.append((c, int(Wd[c].sum()), 'no rule')); continue
    w = Wd[c].to_numpy(); covered = np.zeros(N, bool); code_of = np.full(N, None, dtype=object)
    for code, m in spec[c]['parts']:
        m = T(m); take = w & m & ~covered; code_of[take] = code; covered |= m
    left = w & ~covered
    if left.any(): unexpl.append((c, int(left.sum()), 'rule does not cover'))
    for i in np.flatnonzero(w & covered): add[i][c] = code_of[i]
    summ.append({'column_name': c, 'cells_without_reason_before': int(w.sum()), 'cells_given_a_reason': int((w & covered).sum()), 'cells_still_without_reason': int(left.sum()),
                 'rule_family': spec[c]['family'], 'codes': '|'.join(sorted({v for v in code_of if v}))})
new_map = []
cache = {}
for i in range(N):
    key = (nrm[i], tuple(sorted(add[i].items())))
    if key not in cache:
        mp = json.loads(nrm[i]) if nrm[i] else {}
        mp.update(add[i]); cache[key] = json.dumps(mp, ensure_ascii=False, sort_keys=True)
    new_map.append(cache[key])
out = df.copy(); out['null_reason_map'] = new_map
out.to_parquet(OUTD / 'meta_dataset_seed_level.parquet', index=False)
pd.DataFrame(summ).to_csv(OUTD / 'b4_null_reason_summary.csv', index=False)
pd.DataFrame(unexpl, columns=['column_name', 'cells', 'why']).to_csv(OUTD / 'b4_unexplained_cells.csv', index=False)
# roles
dic = pd.read_csv(B / 'meta_column_dictionary.csv')
roles = pd.read_csv(B / 'release_r2_errata_column_roles_v2.csv')
rr = dict(zip(roles.column_name, roles.proposed_role))
un = dic.role.eq('UNASSIGNED')
assert set(dic.column_name[un]) == set(rr), (len(set(dic.column_name[un])), len(rr))
dic.loc[un, 'role'] = dic.loc[un, 'column_name'].map(rr)
dic.to_csv(OUTD / 'meta_column_dictionary.csv', index=False)
print('roles assigned', int(un.sum()), '| cells given a reason', int(sum(len(a) for a in add)), '| unexplained columns', len(unexpl), unexpl[:8])
