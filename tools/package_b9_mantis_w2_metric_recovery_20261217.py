"""Package the B9 temperature check for the revised CQ Mantis W2/V0 cell."""
from pathlib import Path
import hashlib,json,platform
from importlib.metadata import version
import pandas as pd
root=Path(__file__).resolve().parents[1]
out=root/'work/b9_mantis_w2_metric_recovery_20261217'; out.mkdir(parents=True,exist_ok=True)
csv=out/'R3b_temperature_check.csv';summary=out/'R3b_summary.json'
d=pd.read_csv(csv);s=json.loads(summary.read_text(encoding='utf8'))
assert len(d)==24 and d.phase_id.nunique()==4 and set(d['T'])=={.5,.75,1.,1.5,2.,3.}
assert s['runs']==1 and s['run_phase_rows_at_T1']==4 and not s['issues']
assert all(v['rows_over_1e-9']==0 for v in s['check_T1_vs_release'].values())
assert s['macro_f1_max_change_over_T']==0.0
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()
code=root/'work/b9/out/r3b_temperature_check.py'
rel=root/'work/meta_release_metric_recovery_20261216/meta_dataset_seed_level.parquet'
pred=root/'work/mantis_w2_rerun/extracted/V0/predictions'
sanity=root/'tmp/metamodel_handoff_20261121/tempo_fix/sanity.py'
sources={'code':{'path':str(code.relative_to(root)),'sha256':sha(code)},'sanity_code':{'path':str(sanity.relative_to(root)),'sha256':sha(sanity)},'runtime':{'python':platform.python_version(),'numpy':version('numpy'),'pandas':version('pandas'),'pyarrow':version('pyarrow'),'scikit_learn':version('scikit-learn')},'release':{'path':str(rel.relative_to(root)),'sha256':sha(rel)},'predictions':[]}
for phase in ('P1','P2','P3','P4'):
    p=pred/f'test_{phase}.parquet';sources['predictions'].append({'phase':phase,'sha256':sha(p),'rows':int(len(pd.read_parquet(p,columns=['y_true'])))})
(out/'provenance.json').write_text(json.dumps(sources,indent=2),encoding='utf8')
(out/'README.md').write_text('# Kiểm nhiệt độ B9 – CQ Mantis W2 V0 seed 42\n\nKiểm trên TEST/ALL, bốn phase và sáu nhiệt độ 0,5; 0,75; 1; 1,5; 2; 3. Không huấn luyện lại. T=1 đối chiếu release ứng viên bổ sung độ đo, không phải release r2. Bốn phase đều khớp sáu độ đo trong ngưỡng 1e-9; Macro-F1 không đổi theo nhiệt độ. Phạm vi này chỉ là một run, không thay thế toàn bộ kiểm R3/B9. Không đưa prediction cấp mẫu vào gói.\n',encoding='utf8')
(out/'SHA256SUMS.txt').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(out.iterdir()) if p.is_file() and p.name!='SHA256SUMS.txt'),encoding='utf8')
print('PASS 1 run, 4 phases, 24 rows; provenance and hashes recorded')
