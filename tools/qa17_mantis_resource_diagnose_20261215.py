"""Read-only comparison of per-run resource facts with rerun records."""
import json
from pathlib import Path
import pandas as pd

root = Path('work/mantis_w2_rerun')
facts = pd.read_csv(root / 'facts/resource_per_run.csv')
facts = facts[(facts.task == 'CQ') & (facts.window_id == 'W2') & (facts.model_name == 'MANTIS_V2') & (facts.seed == 42)]
old = pd.read_csv('docs/20112026/tables/resource_per_run.csv')
old = old[(old.task == 'CQ') & (old.window_id == 'W2') & (old.model_name == 'MANTIS_V2') & (old.seed == 42)]
rows = []
for i in range(17):
    v = f'V{i}'
    row = facts[facts.pipeline_id == v]
    if len(row) != 1:
        raise ValueError(f'{v}: expected one fact')
    row = row.iloc[0]
    prior = old[old.pipeline_id == v]
    if len(prior) != 1:
        raise ValueError(f'{v}: expected one historical resource row')
    prior = prior.iloc[0]
    path = root / 'extracted' / v
    record = json.loads((path / 'result/f3_cell_record.json').read_text(encoding='utf8'))
    manifest = json.loads((path / 'run_manifest.json').read_text(encoding='utf8'))
    gpu = manifest.get('gpu_energy') or {}
    history = record['history']
    train = sum(float(h['train_seconds']) for h in history)
    epoch = sum(float(h['epoch_seconds']) for h in history)
    rows.append({'pipeline_id': v, 'epoch_count': len(history), 'history_train_seconds': train, 'history_epoch_seconds': epoch,
                 'fact_train_seconds': row.train_seconds, 'manifest_elapsed_seconds': manifest['elapsed_seconds'],
                 'fact_elapsed_seconds': row.elapsed_seconds, 'manifest_sampling_duration_s': gpu.get('energy_sampling_duration_s'),
                 'fact_sampling_duration_s': row.energy_sampling_duration_s,
                 'historical_train_seconds': prior.time_train_s,
                 'train_matches_historical': abs(row.train_seconds - prior.time_train_s) < 1e-6,
                 'fact_energy_kwh': row.energy_gpu_estimated_kwh,
                 'manifest_energy_kwh': gpu.get('energy_gpu_estimated_kwh'),
                 'historical_energy_kwh': prior.energy_kwh,
                 'train_seconds_diff': row.train_seconds - train,
                 'fact_train_gt_run': row.train_seconds > row.elapsed_seconds + 1e-9})
out = Path('work/qa17_independent_20261215')
out.mkdir(parents=True, exist_ok=True)
d = pd.DataFrame(rows)
d.to_csv(out / 'mantis_w2_resource_comparison.csv', index=False)
print(d.to_string(index=False))
