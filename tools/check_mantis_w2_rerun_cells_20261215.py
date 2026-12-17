"""Check 17 locally extracted CQ/W2 rerun cells without exporting predictions."""
from pathlib import Path
import hashlib
import json
import pandas as pd
import pyarrow.parquet as pq

root = Path('work/mantis_w2_rerun')
out = Path('work/qa17_independent_20261215')
results = []
for i in range(17):
    v = f'V{i}'
    folder = root/'extracted'/v
    record = json.loads((folder/'result/f3_cell_record.json').read_text(encoding='utf8'))
    manifest = json.loads((folder/'run_manifest.json').read_text(encoding='utf8'))
    pred = [folder/'predictions'/f'{split}_{phase}.parquet' for split in ('validation','test') for phase in ('P1','P2','P3','P4')]
    counts = [pq.ParquetFile(p).metadata.num_rows for p in pred]
    runspec = (record.get('task'), record.get('window'), record.get('pipeline'), record.get('seed'), record.get('model_name'))
    assert runspec == ('CQ', 'W2', v, 42, 'MANTIS_V2')
    assert (folder/'COMPLETE').is_file()
    assert len(record['history']) == record['epochs_trained'] == manifest['epochs_trained']
    assert record['cache_mode'] in ('LEVEL_A', 'LEVEL_A_PLUS_B')
    assert all(x > 0 for x in counts)
    assert all(x == counts[0] for x in counts[:4]) and all(x == counts[4] for x in counts[4:])
    results.append({'pipeline':v, 'cache_mode':record['cache_mode'], 'epochs':record['epochs_trained'], 'best_epoch':record['best_epoch'], 'prediction_files':len(pred), 'validation_rows_per_phase':counts[0], 'test_rows_per_phase':counts[4], 'spec_digest':record.get('spec_digest'), 'encoder_digest':record.get('encoder_digest'), 'manifest_sha256':hashlib.sha256((folder/'run_manifest.json').read_bytes()).hexdigest(), 'status':'PASS'})
frame = pd.DataFrame(results)
assert frame.spec_digest.nunique() == frame.encoder_digest.nunique() == 1
out.mkdir(parents=True, exist_ok=True)
frame.to_csv(out/'mantis_w2_cell_inventory.csv', index=False)
print('cells',len(frame),'prediction_files',frame.prediction_files.sum(),'all_specs_equal',True,'all_status',frame.status.value_counts().to_dict())
