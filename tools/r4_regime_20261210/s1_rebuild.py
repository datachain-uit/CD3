"""Re-run the S1 V0 step of the main CQ grid on the archived phase views.

mode=primary : unchanged code (commit 98e772f, implementation sha256:f1c5db29...); output must equal the main-grid V0 input.
mode=proxies : same code, but the 19 label-proxy columns of the locked dictionary are kept (CQ_ONLY_LABEL_PROXIES input).
"""
import argparse, json, re, sys, time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--code', required=True)
ap.add_argument('--views', required=True)
ap.add_argument('--test-views', required=True)
ap.add_argument('--window', required=True)
ap.add_argument('--mode', choices=('primary', 'proxies'), required=True)
ap.add_argument('--out', required=True)
a = ap.parse_args()
sys.path.insert(0, a.code)
import imputation_core.wide_imputation as wi
from imputation_core.meta_storage import implementation_version

EXPECTED_IMPL = 'sha256:f1c5db29f0a4495d0b1d0574bf2a0820c90b3ff7a026515c9a7eb9ae418f4c1e'
impl = implementation_version()
if impl != EXPECTED_IMPL:
    raise SystemExit(f'implementation version {impl} != release {EXPECTED_IMPL}')

KEEP = {f'{b}_P{k}' for b in ('score_fraction_mean', 'score_fraction_std', 'correct_ratio', 'correct_ratio_std') for k in range(1, 5)}
KEEP |= {'teacher_bio_coverage', 'school_bio_coverage', 'school_motto_coverage'}
if a.mode == 'proxies':
    orig = wi.CQ_LABEL_PROXY_RE

    class _Keep19:
        def search(self, name):
            return None if name in KEEP else orig.search(name)
    wi.CQ_LABEL_PROXY_RE = _Keep19()

out = Path(a.out) / a.mode / a.window
out.mkdir(parents=True, exist_ok=True)
t0 = time.time()
train = wi._read(Path(a.views), [('window', '=', a.window), ('split', '=', 'train')])
validation = wi._read(Path(a.views), [('window', '=', a.window), ('split', '=', 'validation')])
tests = {p: wi._read(Path(a.test_views) / p, [('window', '=', a.window), ('split', '=', 'test')]) for p in wi.PHASES}
for f in (train, validation, *tests.values()):
    if 'label_threshold_set' not in f.columns:
        f['label_threshold_set'] = 'CQ_VECTOR_PROXIMITY_PRIMARY_V1'
pipe = wi.WideImputer('CQ', 'v0', wi.fit_sample_rows_for_variant('v0', 1_000_000), 20260922).fit(train)
audit = {'mode': a.mode, 'window': a.window, 'implementation_version': impl,
         'rows': {'train': len(train), 'validation': len(validation), **{f'test_{p}': len(x) for p, x in tests.items()}},
         'kept_proxy_columns': sorted(KEEP) if a.mode == 'proxies' else [],
         'dynamic_bases': list(pipe.dynamic_bases), 'static_columns': list(pipe.static_columns),
         'mask_columns': list(pipe.mask_columns), 'categorical': list(pipe.categorical)}
for name, frame in (('train', train), ('validation', validation)):
    r, _ = pipe.transform(frame)
    r.to_parquet(out / f'{name}.parquet', index=False)
for p, frame in tests.items():
    r, _ = pipe.transform(frame, max_test_phase=p)
    r.to_parquet(out / f'test_{p}.parquet', index=False)
audit['seconds'] = round(time.time() - t0, 1)
(out / 'rebuild_audit.json').write_text(json.dumps(audit, indent=2))
print('DONE', a.mode, a.window, audit['seconds'])
