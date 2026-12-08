import hashlib, os, re, sys
from pathlib import Path
import pandas as pd
WORK = Path(os.environ['TEMPO_WORK_ROOT'])  # folder that holds qa4/ and b2v3/ (not part of the record)
QA4 = WORK / 'qa4'; EV = WORK / 'b2v3/qa_outcomes_release_r2_v5_20261128/evidence'
OUT = Path(os.environ['TEMPO_OUT_DIR'])  # output folder
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
aud = pd.read_csv(QA4 / 'qa23_fullrows/qa23_audit_by_feature.csv')
FAM = {'LO': ['video_catalog_coverage', 'problem_catalog_coverage', 'problem_score_catalog_coverage', 'commented_resource_catalog_coverage'],
       'CQ': ['video_catalog_coverage', 'commented_resource_catalog_coverage']}
TARGET = {'CQ': 'CQ_proximity_final', 'LO': 'performance_score'}
base = aud.column_name.map(lambda c: re.sub(r'_P[1-4]$', '', c))
suffixed = aud.column_name.str.match(r'.*_P[1-4]$')
keep = pd.Series([b in FAM[t] for t, b in zip(aud.task, base)], index=aud.index)
print('family rows without _Pk suffix:', int((keep & ~suffixed).sum()))
x = aud[keep & suffixed].copy()
x['target'] = x.task.map(TARGET)
x = x.rename(columns={'window_id': 'window', 'phase_id': 'phase', 'column_name': 'column', 'n_obs': 'n_non_null'})
x = x[['task', 'window', 'phase', 'column', 'n_non_null', 'spearman_rho', 'nmi', 'target']].sort_values(['task', 'window', 'phase', 'column'])
x.to_csv(OUT / 'catalog_coverage_label_linkage_by_slice.csv', index=False, lineterminator='\n')
# coverage: every (task, window, phase, family, variant) combination
g = x.assign(family=x.column.str.replace(r'_P[1-4]$', '', regex=True)).groupby(['task', 'window', 'phase', 'family']).size().unstack(fill_value=0)
print(g.to_string())
print('rows', len(x), 'slices', x[['task', 'window', 'phase']].drop_duplicates().shape[0])
# acceptance: every family row of the delivered qa23_detail_columns.csv has the same rho and NMI here
d = pd.read_csv(EV / 'qa23_detail_columns.csv')
db = d.column_name.str.replace(r'_P[1-4]$', '', regex=True)
d = d[[b in FAM[t] and bool(re.match(r'.*_P[1-4]$', c)) for t, b, c in zip(d.task, db, d.column_name)]]
m = d.merge(x, left_on=['task', 'window_id', 'phase_id', 'column_name'], right_on=['task', 'window', 'phase', 'column'], how='left', suffixes=('_d', '_x'))
missing = int(m['column'].isna().sum())
diff_rho = int(((m.spearman_rho_d - m.spearman_rho_x).abs() > 1e-12).sum()); diff_nmi = int(((m.nmi_d - m.nmi_x).abs() > 1e-12).sum())
print(f'acceptance: delivered family rows {len(d)}, missing {missing}, rho differs {diff_rho}, nmi differs {diff_nmi}')
assert len(d) and missing == diff_rho == diff_nmi == 0
(OUT / 'acceptance_check.csv').write_text(f'delivered_family_rows,missing,rho_differs,nmi_differs\n{len(d)},{missing},{diff_rho},{diff_nmi}\n', newline='\n')
summary = x.groupby('task').column.nunique().to_dict()
(OUT / 'README.md').write_text(f"""# C2: liên hệ với nhãn theo pha của các họ cột tỷ số danh mục

- Ngày: 06/12/2026. Người chạy: đội code. Máy: máy làm việc của đội code (Windows). Commit của cây mã: `ac520ed` (nhánh `release-prep`).
- Chỉ xuất lại từ kết quả của lần kiểm QA23 đã chạy trên toàn bộ dòng TRAIN; **không tính mới**.

## File

- `catalog_coverage_label_linkage_by_slice.csv`: {len(x)} dòng; cột `task, window, phase, column, n_non_null, spearman_rho, nmi, target`.
  Hàng: LO (`video_catalog_coverage`, `problem_catalog_coverage`, `problem_score_catalog_coverage`, `commented_resource_catalog_coverage`) và CQ (`video_catalog_coverage`, `commented_resource_catalog_coverage`), mọi biến thể `_P1`–`_P4` có trong view của lát đó, 3 window × 4 pha mỗi task. Ở pha Pk view chỉ có biến thể `_P1`–`_Pk`.
- `acceptance_check.csv`: mọi dòng của `qa23_detail_columns.csv` (bản đã giao, bằng chứng của bảng QA bản 5) thuộc các họ này có trong bảng với cùng ρ và NMI ({len(d)} dòng, 0 thiếu, 0 khác).
- `export_c2.py`: script xuất.
- Biến đích: CQ = `CQ_proximity_final`; LO = `performance_score`.

## Nguồn (sha256)

- `qa4/qa23_fullrows/qa23_audit_by_feature.csv`: `{sha(QA4 / 'qa23_fullrows/qa23_audit_by_feature.csv')}`
- `qa23_detail_columns.csv`: `{sha(EV / 'qa23_detail_columns.csv')}`
""", encoding='utf-8', newline='\n')
import shutil; shutil.copy2(__file__, OUT / 'export_c2.py')
(OUT / 'SHA256SUMS.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(OUT.iterdir()) if p.name != 'SHA256SUMS.txt'), newline='\n')
