# -*- coding: utf-8 -*-
"""L0 registries required by PLAN v1.6 G0 (§2.3, §2.4, §5.5, §5.6, §6.10, §6.11, §12.3).

Each registry is a plain dict serialisable to YAML/JSON; ``write_registries`` writes them together
with a sha256 manifest so that run_manifest can reference exact versions. Values below are the
v1.6 decisions plus the operational decisions locked between 28/09 and 30/09/2026
(SPLIT_V2_2_OVERALL_CLOSURE, REPORT_LO_V3). Change them here, never inside experiment code.

Revision 2026-10-01 (registries_rev_2026-10-01), on top of 2026-09-30:
  * LABEL_ARTIFACTS['LO']  -> V3.1: courses without any observed attempt in a weighted assignment/exam component
                              excluded (no_scored_signal_in_course: 102 courses, 172,003 enrollments) [V3.1 §4];
                              cohort 2,605,423 / 711 courses; course score-ceiling table [V3.1 §5]; current-grade group [V3.1 §6].
  * SPLIT_REGISTRY['tasks']['LO'] -> split_version v3_1_scored_signal_excluded, blocks re-paired on the same calendar [V3.1 §8].
  * SAMPLING_STRATEGY      -> LO reference train pools under V3.1 (c0 only changes) [V3.1 §6.1].
  * PENDING_DECISIONS      -> 0, 1, 2, 3 closed (1 and 3 with a remainder); new items 6-8 opened.
Revision 2026-09-30 (registries_rev_2026-09-30):
  * LABEL_ARTIFACTS['LO']  -> catalog-normalised final_score contract V3 (REPORT_LO_V3 §1-§4, §7),
                              sensitivity set TEMPO_LEGACY_CLIP, 19-field label-proxy contract, cohort.
  * SPLIT_REGISTRY         -> shared CQ calendar, per-task split_version (CQ v2.2, LO v3_catalog_normalized),
                              QA22 as locked (label-end order + non-empty arms), two overlap metrics,
                              long-offering decision (keep units, context flags).
  * METRIC_DEF v1.1        -> cell-level small_support_flag (< 400), small_subgroup_flag kept, CLASS_ABSENT,
                              bootstrap / paired-bootstrap policy, checkpoint rule, prediction-level context columns.
  * SAMPLING_STRATEGY      -> unchanged IR10_K10; reference train-pool counts under LO V3 added (cap binds).
  * PENDING_DECISIONS      -> items still open on 2026-09-30; nothing in them is to be treated as locked.
Sources are tagged [CL §k] = REPORT_SPLIT_V2_2_OVERALL_CLOSURE_2026-09-30, [V3 §k] = REPORT_LO_V3 (30/09/2026),
[LO §k] = REPORT_LO_V2.2 (30/09/2026), [V3.1 §k] = REPORT_LO_V3_1 (01/10/2026), [PLAN §k] = Mo_ta_meta-dataset_v1.6.
"""
from __future__ import annotations

import json
import os
from typing import Dict, List, Optional

from release_core.runtime_config import BALANCERS as RUNTIME_BALANCERS
from release_core.runtime_config import EXTRA_TREES as RUNTIME_EXTRA_TREES
from release_core.runtime_config import MICE as RUNTIME_MICE
from release_core.runtime_config import MODEL as RUNTIME_MODEL
from release_core.contracts import RELEASE_SPECS

try:
    from .seeds import sha256_of, SEED_PREPROCESS
except ImportError:  # Supports ``python LO/registries.py`` as documented.
    from seeds import sha256_of, SEED_PREPROCESS

REGISTRY_REVISION = 'registries_rev_2026-11-10_d18_mantis_clean'

# ---------------------------------------------------------------------------------------------
# Pipeline registry V0–V16 (PLAN Table 7 / Table 14)
# ---------------------------------------------------------------------------------------------
IMPUTERS = [('NONE', 'V0'), ('MEDIAN', 'V1'), ('MEAN', 'V5'), ('EXTRATREES', 'V9'), ('MICE', 'V13')]
BALANCERS = ['NONE', 'CDSMOTE', 'SASMOTE', 'RADIUS_SMOTE']
IMPUTER_FAMILY = {'NONE': 'NONE', 'MEDIAN': 'UNIVARIATE', 'MEAN': 'UNIVARIATE',
                  'EXTRATREES': 'MULTIVARIATE_MODEL', 'MICE': 'MULTIVARIATE_MODEL'}

V0_FILL_RULE = {
    'rule_id': 'ZERO_RAW_PRE_TRANSFORM',
    'fill_value': 0.0,
    'fill_space': 'RAW',                      # RAW | POST_LOG | POST_SCALE
    'applies_to': 'OBSERVED_MISSING_ONLY',
    'future_unavailable': {'fill_value': 0.0, 'mask': 'M_available=0'},
    'note': 'Filled before log transform and RobustScaler; carries "no activity" semantics for counts; '
            'M_missing=1 keeps the cell distinguishable from a real zero.',
}
SAMPLING_STRATEGY = {
    # Decided 2026-09-27 (Phuong_an_sampling_strategy.docx): IR target with a per-class expansion cap.
    'primary': {'sampling_strategy_id': 'IR10_K10', 'type': 'IR_TARGET_WITH_CAP', 'ir_target': 10, 'max_expansion_per_class': 10,
                'rule': 'n_target_c = min(max(n_c, ceil(n_max / ir_target)), max_expansion_per_class * n_c); majority never undersampled',
                'decided_on': '2026-09-27', 'basis': 'Phuong_an_sampling_strategy.docx; tempo_fix.sampling.plan_targets'},
    'sensitivity': [
        {'sampling_strategy_id': 'IR5_K20', 'type': 'IR_TARGET_WITH_CAP', 'ir_target': 5, 'max_expansion_per_class': 20},
        {'sampling_strategy_id': 'IR20_K5', 'type': 'IR_TARGET_WITH_CAP', 'ir_target': 20, 'max_expansion_per_class': 5},
    ],
    # Targets are always recomputed from the real TRAIN pool of the window (sampling.targets_from_registry);
    # the counts below are the reference values used in the plan text and in the sampling note.
    'reference_train_pools': {
        'CQ': {'W1': {'c0': 1576716, 'c1': 19394, 'c2': 13166}, 'source': '[CL §7.5] CQ W1 train (block A), release V1 population 2,684,090'},
        'LO': {'W1': {'c0': 1782182, 'c1': 4720, 'c2': 655}, 'W2': {'c0': 1936554, 'c1': 5777, 'c2': 1907},
               'W3': {'c0': 2338176, 'c1': 5823, 'c2': 1925},
               'source': '[V3.1 §6.1] LO train pools under lo_final_score_catalog_normalized_v3_1 (c1, c2 identical to V3; '
                         'c0 smaller by the excluded courses); replaces the June 2026 counts (c0 2,947,015 / c1 8,886 / '
                         'c2 31,441) used in Phuong_an_sampling_strategy.docx'},
    },
    'v3_consequence': 'Under LO V3.1 the max_expansion_per_class = 10 cap binds for c1 and c2 in every window: post-sampling IR '
                      'is 37.8/272.1 (W1), 33.5/101.5 (W2), 40.2/121.5 (W3) for c1/c2 instead of approaching ir_target '
                      '[V3.1 §6.1]. The reason for the cap (synthetic share <= 90% of a class) is unchanged, so the primary '
                      'scheme is kept; the consequence table in PLAN §2.3 and the sampling note must be rewritten with these numbers.',
    'status': 'PRIMARY_CONFIRMED 2026-10-01 [V3.1 §6]',
}
MICE_PARAMS = {**RUNTIME_MICE,
               'internal_scaler': 'RobustScaler(train_only, inverse_transform_before_output)',
               'sparse_predictor_fallback': 'train_median (0 if all missing)',
               'fit_sample_rows': RUNTIME_MICE['fit_sample_rows'], 'report': 'trpool_post_fallback_rate'}
EXTRATREES_PARAMS = {**RUNTIME_EXTRA_TREES,
                      'source': 'TEMPO_extra_trees_light_baseline'}
BALANCER_PARAMS = {
    'CDSMOTE': {**RUNTIME_BALANCERS['CDSMOTE'], 'within_cluster_interpolation': True},
    'SASMOTE': dict(RUNTIME_BALANCERS['SASMOTE']),
    'RADIUS_SMOTE': dict(RUNTIME_BALANCERS['RADIUS_SMOTE']),
}


def build_pipeline_registry(sampling: Dict = SAMPLING_STRATEGY['primary']) -> List[Dict]:
    rows = []
    vid = 0
    for imp, imp_only in IMPUTERS:
        for bal in BALANCERS:
            if imp == 'NONE' and bal != 'NONE':
                continue                       # SMOTE needs NaN-free data (PLAN §2.3)
            pid = f'V{vid}'
            name = 'V0-Raw' if pid == 'V0' else f'{pid}-' + '-'.join(
                x for x in (imp.title().replace('Extratrees', 'ExtraTrees').replace('Mice', 'MICE'),
                            {'NONE': '', 'CDSMOTE': 'CDSMOTE', 'SASMOTE': 'SASMOTE', 'RADIUS_SMOTE': 'RadiusSMOTE'}[bal]) if x)
            imputer_params = {'NONE': V0_FILL_RULE, 'MEDIAN': {'strategy': 'median'}, 'MEAN': {'strategy': 'mean'},
                              'EXTRATREES': EXTRATREES_PARAMS, 'MICE': MICE_PARAMS}[imp]
            balancer_params = None if bal == 'NONE' else {**BALANCER_PARAMS[bal], **sampling}
            row = {
                'pipeline_id': pid, 'pipeline_name': name, 'imputer': imp, 'balancer': bal,
                'imputer_family': IMPUTER_FAMILY[imp], 'balancer_family': 'NONE' if bal == 'NONE' else 'SMOTE_VARIANT',
                'is_no_intervention': int(pid == 'V0'), 'has_imputation': int(imp != 'NONE'), 'has_balancing': int(bal != 'NONE'),
                # N10: an imputer-only cell is its own completed parent.  V0
                # is still the ``before_ref`` baseline, while every balanced
                # child points to the corresponding imputer-only parent.
                'before_ref': 'V0', 'imputer_only_ref': pid if bal == 'NONE' else imp_only,
                'fit_scope': 'TRAIN_POOLED_P1_P4', 'impute_scope': 'OBSERVED_MISSING_ONLY',
                'v0_fill_rule': V0_FILL_RULE['rule_id'], 'seed_preprocess': SEED_PREPROCESS,
                'synthetic_phase_rule': 'SAME_PHASE_ONLY', 'synthetic_mask_rule': 'INTERSECTION_OF_PARENTS',
                'sampling_strategy_id': None if bal == 'NONE' else sampling['sampling_strategy_id'],
                'imputer_params': imputer_params, 'balancer_params': balancer_params,
            }
            row['imputer_params_hash'] = sha256_of(imputer_params)
            row['balancer_params_hash'] = sha256_of(balancer_params) if balancer_params else None
            rows.append(row)
            vid += 1
    assert vid == 17, vid
    return rows


def validate_pipeline_registry(rows: List[Dict]) -> None:
    ids = [r['pipeline_id'] for r in rows]
    assert ids == [f'V{i}' for i in range(17)], ids
    by = {r['pipeline_id']: r for r in rows}
    # PLAN Table 14 mapping
    expect = {'V2': 'V1', 'V3': 'V1', 'V4': 'V1', 'V6': 'V5', 'V7': 'V5', 'V8': 'V5', 'V10': 'V9', 'V11': 'V9',
              'V12': 'V9', 'V14': 'V13', 'V15': 'V13', 'V16': 'V13', 'V1': 'V1', 'V5': 'V5', 'V9': 'V9', 'V13': 'V13', 'V0': 'V0'}
    for k, v in expect.items():
        assert by[k]['imputer_only_ref'] == v, (k, by[k]['imputer_only_ref'], v)


# ---------------------------------------------------------------------------------------------
# Model registry (PLAN Table 8, §2.4; v1.6: selection metric, mandatory channels)
# ---------------------------------------------------------------------------------------------
INPUT_CHANNELS = ['X', 'M_missing', 'M_available', 'delta_t', 'phase_id', 'observed_length']
# Static branch contract (review 2026-10-17).  model.data.fit_layout selects static inputs by exclusion, so the
# registry must say which numeric non-phase columns are allowed to reach the tensor, what they mean, when they are
# known, and at which grain they vary.  ``grain`` = COURSE means the column is constant inside a course and the set
# of such columns is a course fingerprint; SEEN/UNSEEN course slices measure how much of the model's signal is that
# fingerprint.  Dispositions: IN_TENSOR (allowed input), CONTEXT_ONLY (report column, never an input; rename to
# context__<name> in the views), EXCLUDE (never an input).  ``timeline_source`` and ``window_duration_seconds`` are
# completed historical-layout runs included ``timeline_source``.  It is now
# context-only for every new layout; existing runs remain historical evidence
# and are never silently relabelled.
STATIC_FEATURE_CONTRACT = {
    'contract_id': 'static_feature_contract_lo_v2_point_in_time',
    'enforcement': 'tools/audit_static_columns.py --strict plus model.data.fit_layout allowlist enforcement',
    'fields': {
        'ex_counts': {'definition': 'Number of exercise resources in the course catalog.', 'available': 'catalog, at enrollment',
                      'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'gender': {'definition': 'Enrollment-profile demographic code.', 'available': 'enrollment profile',
                   'grain': 'USER', 'disposition': 'IN_TENSOR'},
        'resource_count': {'definition': 'Number of distinct course resources in the catalog.', 'available': 'catalog, at enrollment',
                           'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'teacher_count': {'definition': 'Distinct teachers linked to the course.', 'available': 'catalog, at enrollment',
                          'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'teacher_bio_coverage': {'definition': 'Share of linked teachers with a biography.', 'available': 'catalog, at enrollment',
                                 'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'teacher_avg_bio_length_chars': {'definition': 'Mean biography length of linked teachers.', 'available': 'catalog, at enrollment',
                                         'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'teacher_org_count': {'definition': 'Distinct teacher organisations linked to the course.', 'available': 'catalog, at enrollment',
                              'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'school_count': {'definition': 'Distinct schools linked to the course.', 'available': 'catalog, at enrollment',
                         'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'school_bio_coverage': {'definition': 'Share of linked schools with a biography.', 'available': 'catalog, at enrollment',
                                'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'school_avg_bio_length_chars': {'definition': 'Mean biography length of linked schools.', 'available': 'catalog, at enrollment',
                                        'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'school_motto_coverage': {'definition': 'Share of linked schools with a motto.', 'available': 'catalog, at enrollment',
                                  'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'school_avg_motto_length_chars': {'definition': 'Mean motto length of linked schools.', 'available': 'catalog, at enrollment',
                                          'grain': 'COURSE', 'disposition': 'IN_TENSOR'},
        'timeline_source': {'definition': 'Provenance of the schedule used for the offering (course timeline, global template, '
                                          'enrollment-anchored proxy); a materialisation choice, not a learner attribute.',
                            'available': 'when the timeline is selected', 'grain': 'OFFERING',
                            'disposition': 'CONTEXT_ONLY', 'status': 'closed 2026-10-25; excluded from new model layouts'},
        'window_duration_seconds': {'definition': 'offering_end_date minus enrollment time under the recorded schedule '
                                                  '(the same quantity that defines the P1-P4 cutoffs).',
                                    'available': 'at enrollment, schedule-derived', 'grain': 'ENROLLMENT',
                                    'disposition': 'IN_TENSOR', 'note': 'enrollment-timing feature; state it in the paper'},
        'split_rule_version': {'definition': 'Release bookkeeping identifier of the split algorithm.', 'available': 'n/a',
                               'grain': 'RELEASE', 'disposition': 'EXCLUDE', 'status': 'excluded by model.data since e17ae6e'},
    },
    'course_fingerprint_fields': ['ex_counts', 'resource_count', 'teacher_count', 'teacher_bio_coverage',
                                  'teacher_avg_bio_length_chars', 'teacher_org_count', 'school_count', 'school_bio_coverage',
                                  'school_avg_bio_length_chars', 'school_motto_coverage', 'school_avg_motto_length_chars'],
    'note': 'The COURSE-grain fields may encode a course fingerprint. Their point-in-time availability and actual '
            'constancy require verification; the static-only probe and SEEN/UNSEEN slices are diagnostics, not '
            'proof of causality or of the absence of leakage.',
}
COMMON_HPARAMS = {'hparam_config_id': 'HP_RNN_FAMILY_v1', 'loss_name': 'cross_entropy', 'class_weighting': 'NONE',
                  'lr': RUNTIME_MODEL['learning_rate'], 'batch_size': RUNTIME_MODEL['batch_size'],
                  'max_epochs': RUNTIME_MODEL['max_epochs'], 'early_stopping_patience': RUNTIME_MODEL['patience'],
                  'selection_metric': 'MEAN_PHASE_MACRO_F1', 'selection_tiebreak': 'MEAN_PHASE_CROSS_ENTROPY_MIN',
                  'selection_log': ['selection_margin', 'selected_epoch', 'n_checkpoints_within_margin'],
                  'amp_dtype': 'bfloat16'}
MODEL_REGISTRY = [
    {'model_name': 'CQ_PARTIAL_TRIAD', 'model_tier': 'F0_REFERENCE', 'model_family': 'DETERMINISTIC', 'variant_role': 'REFERENCE', 'task': 'CQ'},
    {'model_name': 'LO_HEURISTIC_PROGRESS_GRADE', 'model_tier': 'F0_REFERENCE', 'model_family': 'DETERMINISTIC', 'variant_role': 'REFERENCE', 'task': 'LO'},
    {'model_name': 'RNN', 'model_tier': 'F1_RECURRENT', 'model_family': 'RNN', 'variant_role': 'PRIMARY'},
    {'model_name': 'LSTM', 'model_tier': 'F1_RECURRENT', 'model_family': 'LSTM', 'variant_role': 'PRIMARY'},
    {'model_name': 'GRU', 'model_tier': 'F1_RECURRENT', 'model_family': 'GRU', 'variant_role': 'ROBUSTNESS'},
    {'model_name': 'BILSTM', 'model_tier': 'F1_RECURRENT', 'model_family': 'LSTM', 'variant_role': 'ROBUSTNESS'},
    {'model_name': 'PATCHTST', 'model_tier': 'F2_TS_TRANSFORMER', 'model_family': 'PATCHTST', 'variant_role': 'PRIMARY',
     'max_seq_len': 4, 'patch_len': 2, 'patch_stride': 1, 'transformer_layers': 2, 'attention_heads': 4, 'd_model': 128,
     'channel_mixing': False, 'channel_aggregation': 'flatten_after_shared_encoder',
     'model_revision': 'patchtst_channel_independent_v2_1_math_sdp',
     # Decision 23 / 27-10-2026: D23 is retained as a sensitivity pilot.
     # The primary F2 grid stays on the originally registered v2 optimizer
     # protocol; do not infer v3 from the two pilot TEST evaluations.
     'optimisation_protocol': {'protocol_id': 'HP_PATCHTST_CHANNEL_INDEPENDENT_v2',
                               'learning_rate': 1e-3, 'warmup_epochs': 0,
                               'gradient_clip_norm': None, 'run_purpose': 'PRIMARY_GRID',
                               'status': 'LOCKED 2026-10-27'},
     'attention_backend': 'math_sdp__scoped_to_encoder_call__flash_and_mem_efficient_rejected_for_large_BxC',
     'implementation_note': 'each dynamic channel is patched and Transformer-encoded independently with shared weights; '
                            'the classification head receives concatenated post-encoder channel embeddings and static features'},
    {'model_name': 'MANTIS_V2', 'model_tier': 'F3_TS_FOUNDATION', 'model_family': 'MANTIS', 'variant_role': 'EXPLORATORY',
     'is_pretrained': 1, 'finetune_mode': 'LINEAR_PROBE', 'encoder_frozen': 1,
     'pretrained_repo': 'paris-noah/MantisV2', 'pretrained_revision': '8f6ca35cb54ab14b120618943c6fca5ddf5a76a6',
     'library_revision': 'mantis-tsfm==1.1.0', 'return_transf_layer': 2, 'output_token': 'combined',
     'input_encoding': 'PCA8_PER_PHASE_THEN_LINEAR_RESIZE_512_v1', 'interp_len': 512,
     'weight_loading': 'strict key-by-key load of the pinned snapshot (state dict 4,188,690 values); run_cell refuses a random-weight backbone',
     'channel_adapter': {'method': 'PCA_ACROSS_CHANNELS', 'n_components': 8, 'standardize': True, 'fit_rows': 'REAL_TRAIN_ROWS_ONLY',
                         'sample_rows_max': 1000000, 'sample_seed': 20260922},
     'constant_series_guard': 'instance normalisation returns exact zeros when std <= 1e-6 * (|mean| + 1e-6) over the resized series',
     'embedding_reduction': 'concatenate_component_embeddings (8 x 512)',
     'embedding_cache': {'level_A': 'per (task, window, imputer pipeline, adapter digest): REAL TRAIN, VALIDATION, TEST',
                         'level_B': 'per (task, window, balanced pipeline, master seed): SYNTHETIC TRAIN rows only',
                         'fallback': 'CELL_TRAIN when the real rows of a balanced cell differ from the imputer-only TRAIN',
                         'dtype': 'float16'},
     'model_revision': 'mantisv2_frozen_linear_probe_v1_pca8_interp512',
     'param_count_backbone_total': 4188672, 'param_count_backbone_used': 2214144,
     'licence': 'Apache-2.0 (PyPI package; model-card metadata at the pinned revision)',
     'pretraining_data': 'synthetic only (CauKer, 2 million series), so no overlap with MOOCCubeX is possible',
     'references': [
         'Feofanov et al., Mantis: Lightweight Foundation Model for Time Series Classification, ICML 2026, PMLR 306:30692-30719',
         'Feofanov et al., MantisV2, arXiv:2602.17868 (2026)'],
     # max_seq_len / patch_len / patch_stride removed on 2026-11-09 (request D4): they describe PatchTST patching and mean nothing for
     # the frozen Mantis encoder (the package spec keeps them for its frozen spec_digest).
     },
]
# MOMENT rows retired on 2026-11-06 (decision 37): no F3 cell was run or read, the family_smoke/family_screen runs of 548d4d4
# never entered L2. Kept for history only; they are not exported and not part of MODEL_REGISTRY.
RETIRED_MODEL_ROWS = [
    {'model_name': 'MOMENT_SMALL', 'model_tier': 'F3_TS_FOUNDATION', 'model_family': 'MOMENT', 'variant_role': 'RETIRED_2026-11-06', 'is_pretrained': 1,
     'finetune_mode': 'LINEAR_PROBE', 'pretrained_repo': 'AutonLab/MOMENT-1-small', 'pretrained_revision': '43ee05b',
     'library_revision': 'momentfm @ 38f7310', 'input_encoding': 'PHASE_AS_PATCH_REPEAT_v1_1', 'revin_statistics_fusion': True,
     'constant_channel_guard': 'zero_input_when_prefix_std_below_1e-6_relative',
     'embedding_reduction': 'mean_over_channels_then_mean_over_observed_patches',
     'model_revision': 'moment_frozen_linear_probe_v2_1_phase_patch'},
    {'model_name': 'MOMENT_BASE', 'model_tier': 'F3_TS_FOUNDATION', 'model_family': 'MOMENT', 'variant_role': 'RETIRED_2026-11-06', 'is_pretrained': 1,
     'finetune_mode': 'LINEAR_PROBE', 'pretrained_repo': 'AutonLab/MOMENT-1-base', 'pretrained_revision': 'b0ae575',
     'library_revision': 'momentfm @ 38f7310', 'input_encoding': 'PHASE_AS_PATCH_REPEAT_v1_1', 'revin_statistics_fusion': True,
     'constant_channel_guard': 'zero_input_when_prefix_std_below_1e-6_relative',
     'embedding_reduction': 'mean_over_channels_then_mean_over_observed_patches',
     'model_revision': 'moment_frozen_linear_probe_v2_1_phase_patch'},
]
for _m in MODEL_REGISTRY:
    if _m['model_tier'] != 'F0_REFERENCE':
        _m.update({'input_channels': INPUT_CHANNELS, 'uses_mask_channels': 1, 'uses_delta_t': 1, 'uses_phase_id': 1,
                   'uses_observed_length': 1, 'identifier_embeddings': 0, **COMMON_HPARAMS})
        if _m['model_name'] == 'PATCHTST':
            _m.update({
                'hparam_config_id': 'HP_PATCHTST_CHANNEL_INDEPENDENT_v2',
                'patch_len': 2, 'patch_stride': 1, 'transformer_layers': 2,
                'attention_heads': 4, 'prefix_padding': 'RIGHT_ZERO_WITH_SEPARATE_PATCH_MASK',
                'channel_mixing': False, 'channel_aggregation': 'flatten_after_shared_encoder',
                'attention_backend': 'math_sdp__scoped_to_encoder_call__flash_and_mem_efficient_rejected_for_large_BxC',
                # The registered 2,048-row optimisation batch is split into
                # four 512-row micro-batches on a 24 GB L4; gradients are
                # accumulated before one optimiser step.  These fields are
                # part of the manifest-validation contract.
                'optimisation_batch_size': COMMON_HPARAMS['batch_size'],
                'micro_batch_size': 512,
                'accumulation_steps': 4,
            })
        elif _m['model_name'] == 'MANTIS_V2':
            _m.update({
                'hparam_config_id': 'HP_MANTISV2_FROZEN_LINEAR_PROBE_v1_pca8',
                'finetune_mode': 'LINEAR_PROBE', 'encoder_frozen': 1,
                'backbone_repo': 'paris-noah/MantisV2',
                'backbone_requested_revision': '8f6ca35cb54ab14b120618943c6fca5ddf5a76a6',
                'weight_decay': 1e-5, 'dropout': 0.3,
                'prefix_padding': 'NONE__PHASE_STEPS_PCA8_THEN_LINEAR_RESIZE_512',
            })

# Locked on 2026-10-12 after the F2/F3 code review.  This is intentionally
# separate from MODEL_REGISTRY: it declares execution scope, not architecture.
TEMPORAL_FAMILY_POLICY = {
    'status': 'LOCKED 2026-10-12',
    'determinism_pilot': {
        'required': True,
        'task': 'CQ', 'window_id': 'W1', 'pipeline_ids': ['V0'], 'seed': 42,
        'repetitions': 2,
        'families': ['PATCHTST'],
        'acceptance': 'probability/prediction checksum, metrics, best_epoch, and manifest identity must agree',
    },
    'F2_PATCHTST': {
        'role': 'PRIMARY', 'scope': 'FULL_GRID',
        'pipelines': [f'V{i}' for i in range(17)], 'windows': ['W1', 'W2', 'W3'], 'master_seeds': [42, 43, 44],
        'implementation': 'channel_independent_shared_encoder__flatten_after_shared_encoder',
        'seed42_optimisation_protocol': {
            'protocol_id': 'HP_PATCHTST_CHANNEL_INDEPENDENT_v2', 'learning_rate': 1e-3,
            'warmup_epochs': 0, 'gradient_clip_norm': None, 'run_purpose': 'PRIMARY_GRID',
            'decision': 'LOCKED 2026-10-27; D23 v3 remains sensitivity evidence after W3 failed the registered curve criterion',
        },
    },
    'F3_MANTIS_V2': {
        'models': ['MANTIS_V2'], 'role': 'EXPLORATORY', 'scope': 'AFTER_F2_COMPLETE (full release, phase 2; decision 36)',
        'pipelines': ['V0', 'V1', 'V5', 'V9', 'V13', 'V2', 'V6', 'V10', 'V14', 'V3', 'V7', 'V11', 'V15'],
        'sensitivity_pipeline_ids': ['V4', 'V8', 'V12', 'V16'],
        'windows': ['W1', 'W2', 'W3'], 'master_seeds': [42, 43, 44],
        'seeds': 'master seeds of the full release (MATCH_MASTER_SEED)',
        'requires': ['frozen embedding cache (level A per imputer, level B per balanced pipeline x seed)',
                     'determinism pilot CQ/W1/V0/seed 42 x 2 and LO/W1/V0/seed 42 x 2 (check 37)',
                     'cost pilot before the core is scheduled (check 37 (c))'],
        'requires_frozen_embedding_cache': True,
        'radius_smote_policy': 'excluded_from_core__sensitivity_only_due_to_registered_fallback_warning',
        'export': 'separate folder, variant_role EXPLORATORY; never pooled into primary tables or hypothesis tests',
        'replaces': 'MOMENT_SMALL (exploratory) and MOMENT_BASE (deferred), decision 37 of 2026-11-06',
    },
    'F3_MOMENT_RETIRED': {'role': 'RETIRED', 'retired_on': '2026-11-06', 'decision': 37, 'replaced_by': 'F3_MANTIS_V2'},
}

# ---------------------------------------------------------------------------------------------
# Metric, sanity, AccTEMPO and recommendation definitions
# ---------------------------------------------------------------------------------------------
METRIC_DEF = {
    'metric_def_version': 'metric_def_v1.3',
    # D-18 (author ratification of 2026-10-24, registered 2026-10-25): objective names for METRIC_DEF v1.3; the exporter column of
    # AccTEMPO_M3^(cal) is acctempo_m4 = clip(S_perf, 1e-3)^0.6 x clip(S_san+ v2, 1e-3)^0.4.
    'v1_3_change_2026-10-24': {'authority': 'author ratification D-18 of 2026-10-24 (AUTHOR_RATIFICATIONS_2026_10_24); registered here on '
                      '2026-10-25',
         'names': {'acctempo_m3': 'AccTEMPO_M3 (S_san+ v1): pre-registered primary of the meta-dataset, kept as the '
                                  'sensitivity objective of every paper test',
                   'acctempo_m3_cal': 'AccTEMPO_M3^(cal) = clip(S_perf, 1e-3)^0.6 x clip(S_san+ v2, 1e-3)^0.4 (S_san+ v2: '
                                      's_cal replaces s_ent); exporter column acctempo_m4 (5b14052); the composite objective '
                                      'of the paper'},
         'objectives': {'PAPER_COMPOSITE_CAL': 'acctempo_m3_cal',
                        'PAPER_PERF_AXIS': 's_perf',
                        'META_PRIMARY_M3_V1': 'acctempo_m3',
                        'SECONDARY_MACRO_F1': 'macro_f1'},
         'default_objective': 'PAPER_COMPOSITE_CAL',
         'hypothesis_objectives': {'H1': 'PAPER_COMPOSITE_CAL',
                                   'H2': 'PAPER_COMPOSITE_CAL',
                                   'H3': 'PAPER_COMPOSITE_CAL',
                                   'H4': 'PAPER_COMPOSITE_CAL',
                                   'H5': 'PAPER_COMPOSITE_CAL',
                                   'H6': 'PAPER_COMPOSITE_CAL',
                                   'H7': 'PAPER_COMPOSITE_CAL vs SECONDARY_MACRO_F1',
                                   'H8': 'PAPER_COMPOSITE_CAL'},
         'sensitivity_objective': 'META_PRIMARY_M3_V1',
         'trend_and_ranking_rule': 'phase trends (P1 -> P4) and family or pipeline rankings in the paper are read on S_perf, '
                                   'macro-F1 and balanced accuracy; both composites are printed next to them; neither '
                                   'composite carries a W2 trend (s_leak of the V0 parent falls 0.232 -> 0.019 on CQ TEST '
                                   'W2)',
         'disclosure': 'the Method section states that the composite objective was changed after the seed-42 F1 results were '
                       'read (hedging reward of s_ent); the meta-dataset keeps v1 as pre-registered',
         'code_mirror': 'metamodel.contracts.OBJECTIVES / HYPOTHESIS_OBJECTIVES / SENSITIVITY_OBJECTIVE (v0.2.0) use the '
                        'same names; CQ/registries.CQ_METRIC_AND_QA23_POLICY (5b14052) records the same rule for the team; '
                        'metrics_core still computes acctempo_m3 only (M3^(cal) is derived in the exporters)',
         'evidence_2026-10-25': 'per-pipeline means over 12 window x phase cells (CQ TEST, R4): M3 spans 0.63-0.70 within '
                                'every family while M3^(cal) spans 0.737-0.747 and macro-F1 0.704-0.726; balanced minus '
                                'imputation-only pipelines: M3 +0.055 to +0.060, M3^(cal) +0.002 to +0.003, macro-F1 +0.001 '
                                'to +0.003; Spearman(M3^(cal), S_perf) 0.94-0.98, Spearman(M3^(cal), macro-F1) 0.79-0.87, '
                                'Spearman(M3, M3^(cal)) 0.54-0.66'},
    'acctempo_m4_export_note_2026-10-23': 'acctempo_m4 = clip(S_perf, 1e-3)^0.6 x clip(S_san+_v2, 1e-3)^0.4 with S_san+_v2 = geometric mean of (s_nan, s_maj_jsd, s_cal, s_drift, s_eff, s_leak), computed read-only in tools/export_cq_recurrent_grid_report.py and build_cq_current_recurrent_patchtst_report.py (5b14052), not in metrics_core; it is the sensitivity composite of CQ_METRIC_AND_QA23_POLICY. M4 removes the hedging term but keeps s_leak, which for the V0 parent at W2 falls 0.232 (P1) -> 0.019 (P4) on TEST (identical for PatchTST and the recurrent V0 cells), so M4 also falls P1 -> P4 on W2 while macro-F1 rises; phase trends are read from S_perf / macro-F1 / balanced accuracy only, composites are reported next to them',
    'class_index': {'CQ': {'c0': 'W', 'c1': 'A', 'c2': 'G'}, 'LO': {'c0': 'ID', 'c1': 'G', 'c2': 'E'}},
    'risk_class': 'c0',
    'majority_class': {'CQ': 'c0', 'LO': 'c0'},   # both tasks: the risk class is the majority class ([CL §7.5], [V3 §6])
    'macro_policy': 'FIXED_K_CLASSES',       # macro averages over all K classes (absent class -> NULL/CLASS_ABSENT)
    'zero_division': 'NULL',
    'core_metrics': ['acctempo_m3', 's_perf', 'macro_f1', 'balanced_acc', 'mcc', 'kappa', 'pr_auc_macro', 'gmean'],
    'extended_metrics': ['accuracy', 'weighted_f1', 'roc_auc_macro_ovr', 'log_loss', 'brier', 'ece'],
    'ece_bins': 15, 'ece_type': 'top_label', 'probability_clip': 1e-12, 'prob_sum_tolerance': 1e-4,
    'per_class': ['precision', 'recall', 'specificity', 'f1', 'gmean', 'ap', 'support', 'predicted_count'],
    'bootstrap': {'B': 2000, 'unit': 'ENROLLMENT', 'ci': 0.95},
    'probability_reporting': {
        'LO_W2': ['log_loss', 'pr_auc_macro'],
        'rule': 'report beside macro_f1; PR-AUC macro is NULL/CLASS_ABSENT if a required class is absent',
    },
    'offering_cluster_bootstrap': {
        'rule': 'when n_offerings_with_class <= 2, additionally resample whole offerings with replacement',
        'B': 2000, 'ci': 0.95, 'unit': 'OFFERING',
        'report': 'report alongside enrollment bootstrap; never substitute the latter',
        'known_cells': ['LO W1 TEST E', 'LO W3 TEST G'],
    },
    # --- support and uncertainty policy locked 30/09/2026 ([CL §6], [V3 §6]; thresholds from Danh_gia_Split_V2.2_closure) ---
    'support_flags': {
        'small_support_flag': {'rule': 'n_support < 400', 'granularity': 'cell = (task, window, phase, eval_split, subgroup, class); '
                               'applies to the TEMPORAL STRICT/OVERLAP slice and to every mandatory subgroup',
                               'rationale': '95% CI of a proportion near 0.5 wider than +/-5 points',
                               'effect': 'per-class metrics kept, always reported with bootstrap CI; never used alone as pipeline evidence'},
        'small_subgroup_flag': {'rule': 'n_g < 30 or any class support < 5', 'source': '[PLAN §2.5]', 'kept_separately': True},
        'class_absent': {'rule': 'per-class metrics NULL with null_reason = CLASS_ABSENT; never 0 or interpolated'},
    },
    'pipeline_comparison': {'rule': 'paired_bootstrap_delta, B = 2000, unit ENROLLMENT; mandatory for every LO W2/W3 cell and '
                                    'for every cell with small_support_flag = 1'},
    'checkpoint_selection': {'metric': 'MEAN_PHASE_MACRO_F1', 'split': 'VALIDATION', 'tiebreak': 'MEAN_PHASE_CROSS_ENTROPY_MIN',
                             'log': ['selection_margin', 'selected_epoch', 'n_checkpoints_within_margin'],
                             'note': 'LO W1 TEST class E comes from a single offering (1,000 of 1,000 E; G 525 in TEST, '
                                     'E 252 / G 532 in VALIDATION per SPLIT_REGISTRY block_classes) [V3 §6, §8]; read '
                                     'selection_margin before interpreting LO W1',
                             'margin_note': 'selection_margin = best - second-best epoch score (model_app); the derived '
                                            'n_checkpoints_within_margin is therefore 2 by construction and carries no '
                                            'information; report the margin value itself'},
    'prediction_level_context_columns': ['timeline_source', 'duration_days', 'long_offering_flag', 'label_threshold_set',
                                         'n_offerings_with_class'],
    'long_offering_flag': {'rule': 'offering duration > 270 days', 'source': '[CL §8], [V3 §8]',
                           'use': 'report-only stratification; not a filter; not a new mandatory subgroup'},
    'sanity_reporting': {'rule': 'S_san+ v1 and s_cal-based v2 reported side by side in every cell; the v1 s_ent component '
                                 'sits at the eps floor on 99.8-99.9%-majority slices (LO W2/W3), so v2 is the informative lens there'},
}
S_SAN_FORMULA = {
    'v1': {'s_san_formula_version': 's_san_v1_jsd_base2_six_components',
           'components': ['s_nan', 's_maj_jsd', 's_ent', 's_drift', 's_eff', 's_leak'], 'aggregation': 'geometric_mean',
           's_eps_floor': 1e-3, 'jsd_base': 2,
           's_ent': '1 - min(|median(h_i) - 0.5| / 0.5, 1), h_i normalised entropy',
           's_eff': 'mean(mask) on unaugmented parent-imputation real TRAIN, pooled P1-P4; inherited by augmented variants',
           's_leak': '1 - 2*max(AUC_probe - 0.5, 0); probe = multinomial logistic regression (L2, C=1.0) on missingness '
                     'indicators only; fit once on unaugmented parent-imputation real TRAIN pooled P1-P4; '
                     'evaluate on real parent evaluation prefix per (eval_split, phase); record n_fit, n_eval, eval_split',
           's_drift_reference': 'TRAIN real class distribution before balancing (trpool_class_count)',
           's_maj_jsd_reference': 'true class distribution of the evaluated slice'},
    'v2': {'s_san_formula_version': 's_san_v2_calibration', 'components': ['s_nan', 's_maj_jsd', 's_cal', 's_drift', 's_eff', 's_leak'],
           'aggregation': 'geometric_mean', 's_eps_floor': 1e-3, 's_cal': '1 - ECE_15 (top-label, 15 equal-width bins)'},
}
ACCTEMPO_DEF = {'acctempo_def_version': 'acctempo_m3_v1.1', 'alpha': 0.6, 'beta': 0.4, 'acctempo_eps_floor': 1e-3,
                'primary_s_san_version': 'v1', 'also_compute': ['v2'],
                'report_rule': 'v1 is the preregistered primary comparison; v2 is reported only as a calibration sensitivity analysis',
                'bootstrap_rule': 'S_perf, s_nan, s_maj_jsd, s_ent/s_cal, s_drift recomputed per resample; s_eff, s_leak fixed (run-level)',
                'decision_status': 'LOCKED 2026-10-05; primary v1, v2 auxiliary sensitivity'}
EXPERIMENT_SEEDS = {
    'master_seeds': [42, 43, 44],
    'augmentation_policy': 'MATCH_MASTER_SEED',
    'rule': 'use the S2 balanced TRAIN artifact whose augmentation seed matches the model master seed; seed-42 artifacts remain valid for seed-42 runs',
    'role_seeds': {
        'seed_model / seed_dataloader': 'int(sha256("{master}|{role}|{task}|{window}|{pipeline_id}|{model_name}")[:8], 16) mod (2**31 - 1), independent per cell (modal_jobs/model_app._role_seed)',
        'seed_sampler = seed_augmentation': 'model master seed for balanced pipelines; None for pipelines without a balancer',
        'seed_preprocess': SEED_PREPROCESS,
        'supersedes': 'PLAN v1.6 §3.1 H(seed, role) = sha256("{seed}:{role}")[:4 bytes] and H(0, "preprocess"); never used by a materialized artifact',
    },
    'run_id_fields': 'seed, augmentation_seed and parent_augmentation_run_id are part of the hashed model run config',
    'status': 'LOCKED D-32 2026-11-04; supersedes fixed-seed-42 policy for new multi-seed runs',
}
REC_RULE = {'rec_rule_version': 'rec_v1.1', 'rec_objective': 'TEST_ACCTEMPO_M3_DELTA', 'rec_eps': 0.005,
            'secondary_objective': 'TEST_MACRO_F1_DELTA', 'utility_lambda_grid': [0, 0.01, 0.02, 0.05],
            'cost_basis': 'ENERGY_IF_MEASURED_ELSE_TIME',
            'cost_basis_rule': 'energy_gpu_run_kwh_ratio when every candidate in the rec_group has a MEASURED value; '
                               'otherwise time_run_total_s_ratio; never mixed inside a rec_group'}

# ---------------------------------------------------------------------------------------------
# Label artifacts (PLAN Table 4; LO replaced by the V3 catalog-normalised contract on 30/09/2026)
# ---------------------------------------------------------------------------------------------
LO_PROXY_CONTRACT = {
    # 19 canonical fields [V3 §4]; every canonical field and every _P1.._P4 variant has is_label_proxy = 1 and is
    # excluded from imputer predictors and from model input in every LO regime. Four names marked in
    # ``names_to_confirm`` are inferred from the group description in [V3 §4] and must be checked against
    # final_score_contract_audit_v3_catalog_normalized/proxy_feature_contract before feature_dictionary_v1 is locked.
    'contract_id': 'lo_proxy_contract_v3',
    'canonical_fields': {
        'score_weights': ['performance_score', 'video_weight', 'assignment_weight', 'exam_weight', 'course_weight_total'],
        'video': ['watched_videos', 'video_counts', 'watch_percent', 'video_catalog_coverage'],
        'problem': ['assignment_problem_catalog_count', 'exam_problem_catalog_count',
                    'assignment_best_correct_sum', 'exam_best_correct_sum',
                    'assignment_ratio_catalog', 'exam_ratio_catalog',
                    'problem_catalog_coverage', 'problem_score_catalog_coverage'],
        'sensitivity': ['tempo_legacy_unclipped_score', 'tempo_legacy_score_clipped'],
    },
    'n_canonical_fields': 19,
    'verified_problem_fields': ['assignment_problem_catalog_count', 'exam_problem_catalog_count',
                                'assignment_best_correct_sum', 'exam_best_correct_sum'],
    'phase_variants_rule': 'any canonical field with suffix _P1, _P2, _P3, _P4 (or the pipeline equivalent) inherits is_label_proxy = 1',
    'exclusion_scope': ['imputer_predictors (QA21)', 'model input of LO_FULL_EARLY, LO_NO_CURRENT_GRADE, LO_NO_PROGRESS'],
    'audit_artifact': 'final_score_contract_audit_v3_1_scored_signal_excluded/{label_semantics_contract, proxy_feature_contract, '
                      'exclusion_reason_summary, score_range_by_profile}',
    'audit_status': 'verified against the V3.1 final-score contract; all 19 fields are label proxies and are excluded from imputer/model predictors',
    'current_grade_group': {'status': 'LOCKED 2026-10-01 [V3.1 §6]',
                            'columns': ['score_sum', 'score_mean', 'score_std', 'score_fraction_mean', 'score_fraction_std',
                                        'correct_problem_count', 'incorrect_problem_count', 'correct_ratio', 'correct_ratio_std'],
                            'regimes': {'LO_FULL_EARLY': 'included', 'LO_NO_CURRENT_GRADE': 'removed', 'LO_NO_PROGRESS': 'per PLAN §2.6'},
                            'regimes_status_2026_12_10': {'LO_NO_PROGRESS': 'planned, not run: no column list was locked; the R4 control run uses LO_NO_VIDEO_COVERAGE (drops unique_video_count and video_catalog_coverage, the progress term of the label) instead'},
                            'note': 'attempt-level, not catalog-normalised; problem_score_catalog_coverage stays a label proxy in every '
                                    'regime; QA23 (Spearman |rho|, NMI vs final_score) is run per phase on this group and reported'},
}
LABEL_ARTIFACTS = {
    'CQ': {'label_rule_version': RELEASE_SPECS['CQ_V2_2']['label_rule_version'],
           'label_threshold_set': RELEASE_SPECS['CQ_V2_2']['label_threshold_set'],
           'label_threshold_set_alias': 'PRIMARY (PLAN v1.6 name; not a manifest value)',
           'score': 'cq_score_g_final = 1 - TRIAD_distance_final/sqrt(3) (alias CQ_proximity_final)',
           'thresholds': {'W': '< 0.10', 'A': '[0.10, 0.30)', 'G': '>= 0.30'},
           'invalid_component_policy': 'NULL with exclusion_reason; never coerced to W',
           'population': {'n_enrollments': 2684090, 'source': 'release V1 (REPORT_CQ_V1); [CL §8.3] distinct enrollment 2,684,090',
                          'class_counts': {'c0': 2582414, 'c1': 56129, 'c2': 45547}}},
    'LO': {
        'label_rule_version': RELEASE_SPECS['LO_V3_1']['label_rule_version'],
        'label_threshold_set': RELEASE_SPECS['LO_V3_1']['label_threshold_set'],
        'label_threshold_set_alias': 'CATALOG_NORMALIZED_PRIMARY_V3 (registry name until 2026-10-04; not a manifest value)',
        'v3_1_change': 'same formula and bands as V3; courses without any observed attempt in every weighted assignment/exam '
                       'component are excluded with reason no_scored_signal_in_course (102 courses, 172,003 enrollments) [V3.1 §4]',
        'label_field': 'LO_performance_label_3', 'score_field': 'performance_score',
        'score_semantics': 'activity_derived_weighted_score',
        'final_grade_claim': 'not_an_independently_observed_final_grade',
        'formula': 'performance_score = video_weight*watch_percent + assignment_weight*assignment_ratio_catalog '
                   '+ exam_weight*exam_ratio_catalog',
        'components': {
            'watch_percent': 'min(1, watched_videos / video_counts)',
            'assignment_ratio_catalog': 'sum over catalog assignment problems of best automatic correct ratio '
                                        '(best score / full score over attempts) / catalog assignment problem count; unattempted = 0',
            'exam_ratio_catalog': 'same rule over catalog exam problems; unattempted = 0',
            'exam_problem_rule': 'exam problems = problems of the last hierarchical chapter when the course has exam_weight; '
                                 'every other problem is an assignment problem [LO §5]',
            'weights': 'course_limit.csv (video, assignment, exam); weight total must equal 100',
        },
        'structural_bound': [0.0, 100.0],
        'thresholds': {'ID': '[0, 60)', 'G': '[60, 85)', 'E': '[85, 100]'},
        'monotone_in_performance': True,
        'sensitivity_sets': {
            'TEMPO_LEGACY_CLIP': {'rule': 'legacy attempt-level score (exam component = sum of correct ratios over attempted exam '
                                          'problems, not normalised) clipped at 100; same bands', 'role': 'SENSITIVITY_ONLY',
                                  'note': 'reproduces the CD2/TEMPO prevalence regime; identical to the 2026-09-30 morning label '
                                          'except for the clip'},
        },
        'superseded_versions': [
            {'label_rule_version': 'lo_operational_performance_v1', 'reason': 'exam component unbounded (sum of correct ratios), '
             'score > 100 kept as E; 21,141 enrollments > 100 [LO §8]'},
            {'label_rule_version': 'lo_final_score_sourcefaithful_v2', 'reason': 'score > 100 mapped to I/D: non-monotone in '
             'performance (Danh_gia_LO_V2.2_nhan.docx §2); replaced by V3 [V3 §2]'},
            {'label_rule_version': 'lo_final_score_catalog_normalized_v3', 'reason': 'kept courses with no scored signal at all '
             '(profile EXAM max 0.000); replaced by V3.1 after the course-ceiling audit [V3.1 §4, §5]'},
        ],
        'cohort': {
            'raw_enrollments': 11807090, 'eligible_enrollments': 2605423, 'eligible_share_of_raw': 0.22067, 'eligible_courses': 711,
            'class_counts': {'c0': 2596424, 'c1': 6996, 'c2': 2003},
            'exclusion_reasons': {'missing_course_limit_weights': {'enrollments': 8615401, 'courses': 3610},
                                  'missing_assignment_problem_catalog': {'enrollments': 200140, 'courses': 159},
                                  'no_scored_signal_in_course': {'enrollments': 172003, 'courses': 102,
                                                                 'rule': 'no observed attempt in every weighted assignment/exam component'},
                                  'nonpositive_course_weight_total': {'enrollments': 134618, 'courses': 102},
                                  'course_weight_total_not_100': {'enrollments': 69729, 'courses': 16},
                                  'missing_exam_problem_catalog': {'enrollments': 9776, 'courses': 1}},
            'source': '[V3.1 §4]',
            'technical_exclusions_inside_assigned_slices': {
                # label rows that carry a rolling block but are not label-eligible; outside the split population [V3.1 §9]
                'by_slice_and_reason': {'A': {'missing_assignment_problem_catalog': 37, 'course_weight_total_not_100': 154,
                                              'missing_exam_problem_catalog': 943, 'nonpositive_course_weight_total': 1},
                                        'T1': {'missing_assignment_problem_catalog': 1},
                                        'T2': {'missing_assignment_problem_catalog': 2453, 'course_weight_total_not_100': 361,
                                               'missing_exam_problem_catalog': 55, 'nonpositive_course_weight_total': 6},
                                        'T3': {'missing_assignment_problem_catalog': 8946, 'course_weight_total_not_100': 4980,
                                               'missing_exam_problem_catalog': 61, 'nonpositive_course_weight_total': 10}},
                'total': 18008},
        },
        'course_score_ceiling': {
            # course_score_ceiling_observed = highest PRIMARY score observed in the course [V3.1 §5]
            'ceiling_below_60': {'courses': 493, 'enrollments': 1668604, 'share_of_cohort': 0.64043},
            'ceiling_below_85': {'courses': 675, 'enrollments': 2372394, 'share_of_cohort': 0.91056},
            'remaining_no_scored_signal_candidates': 0,
            'decision': 'no automatic drop of low-ceiling courses [V3.1 §5]',
            'implication': 'class G can only occur in 218 courses (936,819 enrollments, 35.96%), class E in 36 courses '
                           '(233,029 enrollments, 8.94%). The catalog-denominator audit found active ratios p50=0.900 and p90=1.000 '
                           'in the <60 band; retain V3.1 rather than construct V3.2.',
        },
        'score_range_by_profile': {
            # [V3.1 §7] after the no_scored_signal exclusion; profile EXAM no longer exists
            'VIDEO': {'eligible': 7377, 'min': 0.0, 'max': 25.806, 'E': 0, 'G': 0},
            'ASSIGNMENT+EXAM': {'eligible': 76661, 'min': 0.0, 'max': 100.0, 'E': 220, 'G': 150},
            'ASSIGNMENT': {'eligible': 15069, 'min': 0.0, 'max': 100.0, 'E': 28, 'G': 25},
            'VIDEO+ASSIGNMENT': {'eligible': 887408, 'min': 0.0, 'max': 90.0, 'E': 4, 'G': 623},
            'VIDEO+ASSIGNMENT+EXAM': {'eligible': 1618809, 'min': 0.0, 'max': 97.198, 'E': 1751, 'G': 6198},
            'VIDEO+EXAM': {'eligible': 99, 'min': 0.0, 'max': 5.0, 'E': 0, 'G': 0},
            'removed_by_no_scored_signal': {'EXAM': 31334, 'VIDEO+ASSIGNMENT+EXAM': 117389, 'VIDEO+ASSIGNMENT': 22097,
                                            'VIDEO+EXAM': 922, 'ASSIGNMENT': 200, 'ASSIGNMENT+EXAM': 61, 'total': 172003},
        },
        'proxy_contract': LO_PROXY_CONTRACT,
        'invalid_component_policy': 'enrollment not label-eligible -> excluded with proxy_exclusion_reason; never coerced to ID',
    },
}

# ---------------------------------------------------------------------------------------------
# Split registry: shared CQ calendar, per-task split_version (locked 29-30/09/2026)
# ---------------------------------------------------------------------------------------------
SPLIT_REGISTRY = {
    'scheme_version': 'v2_family_shared_calendar',
    'scenario': 'hybrid',
    'scheme': 'A = offerings ending on or before a_boundary (CQ anchor: earliest 60% CQ enrollments by offering_end_date); '
              'future pool cut at explicit calendar boundaries into T1, T2, T3; inside each slice whole units are paired '
              'into VALIDATION/TEST blocks (T1->B,C; T2->D,E; T3->F,G) with tempo_fix.split_v2._greedy_pair_split',
    'unit': 'offering_id x timeline_source; a unit is never split across blocks; an enrollment belongs to exactly one block',
    'windows': {'W1': ['A', 'B', 'C'], 'W2': ['A+B+C', 'D', 'E'], 'W3': ['A+B+C+D+E', 'F', 'G']},
    'calendar': {
        'anchor_task': 'CQ',
        'a_boundary': '2020-07-31', 'slice_boundaries': {'T1': '2020-09-13', 'T2': '2020-12-31', 'T3': '2022-01-18'},
        'tau_w': {'W1': '2020-07-31', 'W2': '2020-09-13', 'W3': '2020-12-31'},
        'slice_calendar_days': {'T1': 44, 'T2': 109, 'T3': 383},
        'source': '[CL §2 boundaries], [V3 §5 tau_w]; both tasks use the same four dates',
    },
    'temporal_rule': 'LABEL_TIME_ORDERING: tau_w = latest TRAIN offering_end_date <= earliest VALIDATION/TEST offering_end_date '
                     'in every window',
    'qa22': {'hard': ['end_order_ok', 'eval_size_ok'], 'min_eval_enrollments': 1,
             'reported_only': ['ev_train_overlap_share', 'p1_cutoff_overlap_share', 'days_train_end_to_test_start',
                               'temporal_strict_share_P1_P4'],
             'revised_on': '2026-09-28', 'locked_on': '2026-09-30',
             'reason': 'SPLIT_V2_QA_INCIDENT_REPORT: concurrent offerings make any start-date purge remove 90-100% of the '
                       'evaluation sets; overlap is inherent to MOOC data and is analysed as a slice'},
    'overlap_metrics': {
        'ev_train_overlap_share': 'share of evaluation enrollments whose offering_start_date < tau_w (offering-start based) [CL §3]',
        'p1_cutoff_overlap_share': '1 - temporal_strict_share(P1, split): share whose P1 cutoff < tau_w [CL §3]',
        'rule': 'both columns are kept; neither replaces the other',
    },
    'purge_mode': 'NONE',
    'sensitivity_exclusions': ['TEST_SIDE_PURGE', 'TRAIN_EMBARGO'],
    'embargo_gap_days': 0,
    'temporal_slice': {'subgroup_axis': 'TEMPORAL', 'values': ['STRICT', 'OVERLAP'],
                       'rule': 'STRICT when cutoff_k(e) = enroll_time + q_k*(offering_end_date - enroll_time) >= tau_w; computed per '
                               '(enrollment, phase) from stored predictions; reported for every run and every phase P1-P4; '
                               'not part of the five mandatory meta-model subgroups; empty slice -> NULL with SLICE_EMPTY'},
    'long_offering': {'decision': 'KEEP_UNITS', 'decided_on': '2026-09-30', 'source': '[V3 §8]',
                      'threshold_days': 270,
                      'context_columns': ['timeline_source', 'duration_days', 'long_offering_flag'],
                      'no_new_mandatory_subgroup': True,
                      'evidence': {'course_specific_timeline': {'p50': 121, 'p90': 345, 'max': 506, 'enrollment_share_gt_270d': 0.01457},
                                   'global_template_fallback': {'p50': 127, 'p90': 426, 'max': 481, 'enrollment_share_gt_270d': 0.55124},
                                   'enrollment_anchored_proxy': {'p50': 152, 'p90': 212, 'max': 212, 'enrollment_share_gt_270d': 0.0}}},
    'tasks': {
        'CQ': {'split_version': 'v2_2', 'registry_id': 'split_registry_v2_2_overlap_audit_v1_r2', 'pairing': 'balanced',
               'population': 2684090, 'label_rule_version': 'cq_vector_proximity_v1_zero_activity_policy',
               'blocks': {'A': 1609276, 'B': 175689, 'C': 178095, 'D': 180485, 'E': 180482, 'F': 180032, 'G': 180031},
               'qa22': {'W1': 'PASS', 'W2': 'PASS', 'W3': 'PASS'},
               'assignment_qa': {'multi_block_enrollments': 0, 'multi_split_per_window': 0, 'multi_block_units': 0, 'unmapped': 0},
               'status': 'LOCKED', 'source': '[CL §2, §7.5, §8.3]'},
        'LO': {'split_version': 'v3_1', 'registry_id': 'split_registry_v3_1_scored_signal_excluded_overlap_audit_v1',
               'pairing': 'rarest_first', 'population': 2605423, 'label_rule_version': 'lo_final_score_catalog_normalized_v3_1',
               'blocks': {'A': 1787557, 'B': 78090, 'C': 78591, 'D': 200842, 'E': 200844, 'F': 129426, 'G': 130073},
               'block_classes': {'A': {'c0': 1782182, 'c1': 4720, 'c2': 655}, 'B': {'c0': 77306, 'c1': 532, 'c2': 252},
                                 'C': {'c0': 77066, 'c1': 525, 'c2': 1000}, 'D': {'c0': 200812, 'c1': 23, 'c2': 7},
                                 'E': {'c0': 200810, 'c1': 23, 'c2': 11}, 'F': {'c0': 129283, 'c1': 94, 'c2': 49},
                                 'G': {'c0': 128965, 'c1': 1079, 'c2': 29}},
               'qa22': {'W1': 'PASS', 'W2': 'PASS', 'W3': 'PASS'},
               'assignment_qa': {'multi_block_enrollments': 0, 'multi_split_per_window': 0, 'multi_block_units': 0, 'unmapped': 0,
                                 'note': 'source audits available; refresh against the V3.1 release after materialize [V3.1 §13]'},
               'superseded': ['v2_2_reference (label lo_operational_performance_v1)',
                              'v2.2.sourcefaithful (label lo_final_score_sourcefaithful_v2)',
                              'v3_catalog_normalized (label lo_final_score_catalog_normalized_v3)'],
               'relation_to_cq': 'same calendar, same unit rule, different population and label; distinct split_version by design',
               'single_offering_cells': {'W1_TEST_c2': '1,000 of 1,000 E from the top-E offering of T1 (79.87% of 1,252)',
                                         'W3_TEST_c1': '1,074 of 1,079 G from the top-G offering of T3'},
               'status': 'LOCKED by the experiment team 2026-10-01; V3.1 retained after catalog-denominator audit',
               'source': '[V3.1 §6.1, §8]'},
    },
    'evaluation_windows': {'CQ': {'primary': ['W1', 'W2', 'W3']},
                           'LO': {'primary': ['W1'], 'exploratory': ['W2', 'W3'],
                                  'reason': 'LO W2 minority support 7-23 per split, LO W3 E 29-49 and TEST G 99.5% from one '
                                            'offering [V3 §6, §8]; all windows are still run so the meta-dataset is complete',
                                  'status': 'CONFIRMED 2026-10-01 [V3.1 §6]'}},
    'run_manifest_required': ['scenario', 'split_version', 'split_registry_id', 'parent_manifest_id', 'parent_audit_ids',
                              'code_hash', 'config_hash', 'seed', 'label_rule_version', 'label_threshold_set'],
}

# ---------------------------------------------------------------------------------------------
# Open decisions on 2026-09-30 (nothing here is locked; indices are referenced above)
# ---------------------------------------------------------------------------------------------
PENDING_DECISIONS = [
    {'id': 0, 'topic': 'LO courses with no scored signal', 'status': 'CLOSED 2026-10-01',
     'resolution': 'excluded with reason no_scored_signal_in_course (102 courses, 172,003 enrollments); LO re-paired as '
                   'v3_1_scored_signal_excluded; no remaining candidates [V3.1 §4, §5, §8]'},
    {'id': 1, 'topic': 'LO current-grade column group and the four inferred proxy field names', 'status': 'CLOSED_PARTIAL 2026-10-01',
     'resolution': 'current-grade group locked (9 columns) [V3.1 §6]; the four problem-field names remain open as item 7'},
    {'id': 2, 'topic': 'proxy_exclusion_reason per slice for the 18,008 ineligible rows', 'status': 'CLOSED 2026-10-01',
     'resolution': 'table by slice and reason recorded in LABEL_ARTIFACTS.LO.cohort.technical_exclusions_inside_assigned_slices [V3.1 §9]'},
    {'id': 3, 'topic': 'IR10_K10 PRIMARY; LO evaluation windows; probability metric for LO W2', 'status': 'CLOSED_PARTIAL 2026-10-01',
     'resolution': 'IR10_K10 and W1-primary / W2-W3-exploratory confirmed [V3.1 §6]; the probability-based metric for W2 '
                   '(log_loss or pr_auc_macro) was not addressed and is carried into item 8'},
    {'id': 4, 'topic': 'balancer parameters', 'status': 'CLOSED 2026-10-04',
     'resolution': 'registry records the implemented CDSMOTE cluster, SASMOTE inspector, and absolute scaled Radius-SMOTE parameters; '
                   'all three use primary IR10_K10 with an expansion cap of 10'},
    {'id': 5, 'topic': 'AccTEMPO primary S_san+ version v1 vs v2', 'blocks': ['mm_config lock'], 'needs': '24-cell component table of the V0 runs'},
    {'id': 6, 'topic': 'LO catalog denominator: 493/711 courses (64.0% of enrollments) have an observed ceiling < 60 and 675 courses '
                       '(91.1%) < 85 [V3.1 §5]. Reading (i): true completion pattern, V3.1 final. Reading (ii): catalogs contain problems '
                       'never offered in the offering, so the catalog-normalised ratios are capped for everyone; then V3.2 = same '
                       'formula with the course-level active catalog (problems with >= 1 attempt by anyone in the course) as denominator',
     'diagnostic': 'per course: catalog assignment/exam problem counts vs problems ever attempted by anyone; ceiling band; plus the '
                   'share of enrollments in courses with ceiling >= 60 / >= 85 per slice A/T1/T2/T3 (decomposes the T1 vs T2/T3 contrast)',
     'blocks': ['LO model runs', 'PLAN Table 4 text', 'temporal-drift claims for LO'], 'does_not_block': ['LO materialize', 'S0', 'P0', 'imputation'],
     'cost_if_ii': 'label V3.2, re-pair on the same calendar, QA22, views regenerated; imputers unaffected except W2/W3 train membership'},
    {'id': 7, 'topic': 'exact names of the four problem fields in the 19-field proxy contract (catalog counts and best-correct sums '
                       'for assignment and exam)', 'blocks': ['feature_dictionary_v1 (LO part)'], 'needs': 'proxy_feature_contract artifact'},
    {'id': 8, 'topic': 'reporting policy additions: (a) probability-based metric for LO W2 (log_loss or pr_auc_macro) next to macro-F1; '
                       '(b) offering-cluster bootstrap CI (resample offerings) for cells with n_offerings_with_class <= 2 '
                       '(LO W1 TEST class E, LO W3 TEST class G)', 'blocks': ['METRIC_DEF v1.2'], 'needs': 'author confirmation'},
]

# V3.1 closure addendum, approved after the catalog-denominator audit.  Keep
# the historical declarations above for provenance, but export their resolved
# forms to every JSON/YAML registry consumer.
PENDING_DECISIONS = [item for item in PENDING_DECISIONS if item['id'] not in {1, 3, 5, 6, 7, 8, 9, 11, 12}]
PENDING_DECISIONS.extend([
    {'id': 1, 'topic': 'LO current-grade group and exact proxy field names', 'status': 'CLOSED 2026-10-01',
     'resolution': 'current-grade group locked (9 columns); verified fields: assignment_problem_catalog_count, '
                   'exam_problem_catalog_count, assignment_best_correct_sum, exam_best_correct_sum'},
    {'id': 3, 'topic': 'IR10_K10, LO evaluation windows, probability metric for LO W2', 'status': 'CLOSED 2026-10-01',
     'resolution': 'IR10_K10 and W1-primary/W2-W3-exploratory retained; W2 reports log_loss and pr_auc_macro beside macro_f1'},
    {'id': 6, 'topic': 'LO catalog denominator diagnostic', 'status': 'CLOSED 2026-10-01',
     'resolution': 'active catalog ratio in the <60 band is p50=0.900 and p90=1.000; retain V3.1 and do not construct V3.2'},
    {'id': 7, 'topic': 'Exact problem proxy field names', 'status': 'CLOSED 2026-10-01',
     'resolution': 'assignment_problem_catalog_count, exam_problem_catalog_count, assignment_best_correct_sum, exam_best_correct_sum'},
    {'id': 8, 'topic': 'Probability and clustered-uncertainty reporting', 'status': 'CLOSED 2026-10-01',
     'resolution': 'LO W2: log_loss + pr_auc_macro. When n_offerings_with_class<=2, also report offering-cluster bootstrap B=2000, CI=95%; applies to LO W1 TEST E and LO W3 TEST G'},
    {'id': 5, 'topic': 'AccTEMPO primary S_san+ version v1 vs v2', 'status': 'CLOSED 2026-10-05',
     'resolution': 'v1 is primary; v2/s_cal is reported only as a calibration sensitivity analysis. Every result table also publishes S_perf and all sanity components.'},
    {'id': 9, 'topic': 'augmentation seed policy', 'status': 'CLOSED updated 2026-11-04 D-32',
     'resolution': 'match augmentation seed to model master seed for new multi-seed runs; seed-42 results remain unchanged.'},
    {'id': 10, 'topic': 'full F1 grid and legacy LO result eligibility', 'status': 'CLOSED 2026-10-05',
     'resolution': 'run the full registered architecture/pipeline/seed grid after L4 acceptance; the 51 pre-lineage LO cells remain quarantined and are ineligible for comparison, export, or meta-observation assembly.'},
    {'id': 11, 'topic': 'F2/F3 experiment scope', 'status': 'CLOSED 2026-10-12',
     'resolution': 'F2 PATCHTST is PRIMARY and uses the full V0-V16 × W1-W3 × master-seed 42/43/44 grid. '
                   'F3 MOMENT_SMALL is deferred until F2 completion; it then uses the registered 13-pipeline subset with a frozen embedding cache; '
                   'MOMENT_BASE is deferred from GĐ1.'},
    {'id': 12, 'topic': 'PatchTST implementation/identity', 'status': 'CLOSED 2026-10-12',
     'resolution': 'Use channel-independent PatchTST with shared patch projection/Transformer weights per dynamic channel and '
                   'concatenate post-encoder channel embeddings only in the task head; deterministic Math-SDP is scoped to the PatchTST encoder call; '
                   'revision patchtst_channel_independent_v2_1_math_sdp.'},
    {'id': 19, 'topic': 'LO static-feature policy for new layouts', 'status': 'CLOSED 2026-10-25',
     'resolution': 'retain only registered P1-available catalog/enrollment context and window_duration_seconds; '
                   'exclude split_rule_version and timeline_source as provenance/context-only. Historical-layout runs retain '
                   'their recorded layout for comparability and are not silently reinterpreted. Static-only and V0/V8 '
                   'ablation results are descriptive evidence, not a reason to alter completed runs.'},
])


def validate_release_alignment() -> None:
    """Keep exported registry identifiers equal to worker-validated release specs."""
    for release_id, spec in RELEASE_SPECS.items():
        task = spec['task']
        label, split = LABEL_ARTIFACTS[task], SPLIT_REGISTRY['tasks'][task]
        for key in ('label_rule_version', 'label_threshold_set'):
            if label[key] != spec[key]:
                raise ValueError(
                    f'{release_id}: LABEL_ARTIFACTS[{task!r}][{key!r}]={label[key]!r} '
                    f'!= RELEASE_SPECS {spec[key]!r}'
                )
        if split['split_version'] != spec['split_version'] or split['registry_id'] != spec['split_registry_id']:
            raise ValueError(f'{release_id}: SPLIT_REGISTRY identifiers differ from RELEASE_SPECS')
        if split['label_rule_version'] != spec['label_rule_version']:
            raise ValueError(f'{release_id}: SPLIT_REGISTRY label_rule_version differs from RELEASE_SPECS')


def all_registries() -> Dict[str, object]:
    pipes = build_pipeline_registry()
    validate_pipeline_registry(pipes)
    validate_release_alignment()
    return {'pipeline_registry': pipes, 'model_registry': MODEL_REGISTRY, 'metric_def': METRIC_DEF,
            's_san_formula': S_SAN_FORMULA, 'acctempo_def': ACCTEMPO_DEF, 'rec_rule': REC_RULE,
            'label_artifacts': LABEL_ARTIFACTS, 'split_registry': SPLIT_REGISTRY, 'sampling_strategy': SAMPLING_STRATEGY,
            'experiment_seeds': EXPERIMENT_SEEDS, 'temporal_family_policy': TEMPORAL_FAMILY_POLICY,
            'static_feature_contract': STATIC_FEATURE_CONTRACT, 'pending_decisions': PENDING_DECISIONS}


def write_registries(outdir: str) -> Dict[str, str]:
    """Write every registry as YAML (if PyYAML available) and JSON, plus registry_manifest.json with sha256."""
    os.makedirs(outdir, exist_ok=True)
    regs = all_registries()
    manifest = {'registry_revision': REGISTRY_REVISION}
    try:
        import yaml  # type: ignore
    except Exception:  # pragma: no cover
        yaml = None
    for name, obj in regs.items():
        with open(os.path.join(outdir, f'{name}.json'), 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        if yaml is not None:
            with open(os.path.join(outdir, f'{name}.yaml'), 'w', encoding='utf-8') as f:
                yaml.safe_dump(obj, f, allow_unicode=True, sort_keys=False)
        manifest[name] = sha256_of(obj)
    with open(os.path.join(outdir, 'registry_manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)
    return manifest


if __name__ == '__main__':  # pragma: no cover
    import sys
    print(json.dumps(write_registries(sys.argv[1] if len(sys.argv) > 1 else 'registries_out'), indent=2))
