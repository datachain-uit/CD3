"""Prepare separate resource-fact candidate from rerun evidence; do not overwrite r3."""
import json
from pathlib import Path
import numpy as np
import pandas as pd

root = Path('work/mantis_w2_rerun')
out = Path('work/qa17_independent_20261215')
facts = pd.read_csv(root / 'facts/resource_per_run.csv')
mask = (facts.task == 'CQ') & (facts.window_id == 'W2') & (facts.model_name == 'MANTIS_V2') & (facts.seed == 42)
assert mask.sum() == 17 and set(facts.loc[mask, 'pipeline_id']) == {f'V{i}' for i in range(17)}
mapping = {'energy_measurement_type':'energy_measurement_type', 'energy_gpu_estimated_kwh':'energy_gpu_estimated_kwh', 'energy_sample_count':'energy_sample_count', 'energy_sample_attempt_count':'energy_sample_attempt_count', 'energy_missing_sample_rate':'energy_missing_sample_rate', 'energy_sampling_duration_s':'energy_sampling_duration_s', 'energy_boundary':'energy_boundary'}
for i in facts.index[mask]:
    run = root / 'extracted' / facts.at[i, 'pipeline_id']
    record = json.loads((run / 'result/f3_cell_record.json').read_text(encoding='utf8'))
    manifest = json.loads((run / 'run_manifest.json').read_text(encoding='utf8'))
    history = record['history']
    assert len(history) == record['epochs_trained'] == manifest['epochs_trained']
    values = [float(h['train_seconds']) for h in history]
    assert all(np.isfinite(v) and v >= 0 for v in values)
    facts.at[i, 'train_seconds'] = sum(values)
    facts.at[i, 'elapsed_seconds'] = float(manifest['elapsed_seconds'])
    energy = manifest.get('gpu_energy') or {}
    for dest, src in mapping.items():
        if src not in energy:
            raise ValueError(f"{facts.at[i, 'pipeline_id']}: missing {src}")
        facts.at[i, dest] = energy[src]
    assert facts.at[i, 'train_seconds'] <= facts.at[i, 'elapsed_seconds'] + 1e-9
out.mkdir(parents=True, exist_ok=True)
facts.to_csv(out / 'resource_per_run_proposed_correction.csv', index=False)
print('Proposed facts only; 17/17 runs read from rerun history and manifest; no release modified.')
