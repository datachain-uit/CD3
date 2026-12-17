"""Recover two V0 cells from checksum-verified standardized loose files."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json,os,shutil,subprocess,sys,tarfile
root=Path(__file__).resolve().parents[1];out=root/'work/seed_metrics_recovery_20261216/cq_patchtst_seed42';out.mkdir(parents=True,exist_ok=True)
stage=root/'work/seed_metrics_recovery_20261216/cq_patch_v0_loose_stage';stage.mkdir(parents=True,exist_ok=True)
drive='1GWiedVROrxp8jvGbd0xmvVmWriZUkpOn'
base='gdrive:CQ/L1_runs/S3_model/seed=42/primary/family=PATCHTST/cq_patchtst_v0_current_20261102/runs/CQ'
env=os.environ.copy()
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','LOKY_MAX_CPU_COUNT'):env[k]='1'
def log(x):
    with (stage/'progress.log').open('a',encoding='utf8') as f:f.write(datetime.now(timezone.utc).isoformat()+' '+x+'\n')
for w in ('W1','W2','W3'):
    result=out/f'{w}_V0.parquet';receipt=out/f'{w}_V0.json'
    if result.exists() and receipt.exists():continue
    if result.exists() or receipt.exists():raise ValueError('partial output '+w)
    source=base+f'/{w}/V0/PATCHTST/seed=42';target=stage/w
    if shutil.disk_usage(root).free<3*1024**3:raise RuntimeError('insufficient disk')
    log('FETCH '+w)
    subprocess.run(['rclone','copy',source,str(target),'--drive-root-folder-id',drive,'--include','/predictions/**','--include','/run_manifest.json','--checksum'],check=True)
    subprocess.run(['rclone','check',source,str(target),'--drive-root-folder-id',drive,'--include','/predictions/**','--include','/run_manifest.json','--checksum'],check=True)
    files=list((target/'predictions').glob('*.parquet'))
    if len(files)!=8 or not (target/'run_manifest.json').is_file():raise ValueError('incomplete standardized source')
    archive=stage/(w+'.tar')
    with tarfile.open(archive,'w') as t:
        for p in files+[target/'run_manifest.json']:
            t.add(p,arcname=f'CQ/{w}/V0/PATCHTST/seed=42/{p.relative_to(target).as_posix()}')
    subprocess.run([sys.executable,str(root/'tools/roc_auc_seed42_cell_20261216.py'),str(archive),w,'V0','--model','PATCHTST','--task','CQ','--seed','42','--out',str(result)],cwd=root,env=env,check=True)
    receipt.write_text(json.dumps({'source':source,'verification':'rclone check --checksum','files':8,'result_sha256':hashlib.sha256(result.read_bytes()).hexdigest()},indent=2),encoding='utf8');log('PASS '+w)
    if target.resolve().parent!=stage.resolve() or archive.resolve().parent!=stage.resolve():raise RuntimeError('unexpected temporary path')
    shutil.rmtree(target);archive.unlink()
log('COMPLETE CQ PatchTST V0 W1/W2/W3')
