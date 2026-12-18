"""QA16 on the final release folder: recompute every hash the manifest and the QA17 delivery state.
usage: python qa16_final_integrity.py FINAL_DIR OUT_CSV [TARS_DIR]
Checks: the two table hashes and the two metric-evidence hashes named in meta_release_manifest.json; the 17 re-run tar hashes (manifest field
mantis_w2_rerun.tars_sha256) when TARS_DIR is given; SHA256SUMS.txt of the QA17 delivery. The root SHA256SUMS.txt is checked by the caller (sha256sum -c)."""
import hashlib, json, re, sys
import pandas as pd
F = sys.argv[1].rstrip('/') + '/'; OUT = sys.argv[2]; TARS = sys.argv[3] if len(sys.argv) > 3 else None
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
rows = []
def add(scope, f, exp, act): rows.append(dict(scope=scope, file=f, expected=exp, actual=act, match=(exp == act)))
man = json.load(open(F + 'meta_release_manifest.json', encoding='utf8'))
add('manifest status', 'status', 'ACCEPTED', man['status'])
for key, f in (('seed_level_sha256', 'meta_dataset_seed_level.parquet'), ('seed_agg_sha256', 'meta_dataset_seed_agg.parquet')): add('manifest table hash', f, man[key], sha(F + f))
for key, f in (('metric_evidence_summary_sha256', 'summary.json'), ('metrics_seed_sha256', 'metrics_seed.parquet')): add('manifest evidence hash', f, man[key], sha(F + 'B_metric_recovery_evidence/' + f))
if TARS:
    for v, h in man['mantis_w2_rerun']['tars_sha256'].items(): add('manifest re-run tar hash', f'mantis_cq_W2_{v}_seed42_rerun.tar.gz', h, sha(f'{TARS}/mantis_cq_W2_{v}_seed42_rerun.tar.gz'))
q = F + 'QA17/qa17_delivery_20261217/'
for l in open(q + 'SHA256SUMS.txt', encoding='utf8'):
    h, f = re.split(r' \*|  ', l.rstrip('\n'), maxsplit=1); add('QA17 delivery SHA256SUMS.txt', f, h, sha(q + f))
D = pd.DataFrame(rows); D.to_csv(OUT, index=False)
print(D.groupby('scope').match.agg(['size', 'sum']).to_string()); print('QA16', 'PASS' if D.match.all() else 'FAIL', len(D), int(D.match.sum()))
