"""Portable VastAI runner for the locked shared-checkpoint temporal protocol.

This intentionally does not import Modal.  It consumes the compact tree made
by ``download_*_vastai_inputs.ps1`` and trains one registered architecture
(F1 recurrent, F2 PatchTST or F3 MOMENT-Small) with the same prefix-safe
``model.shared_phase`` implementation as S3.  The run manifest records the
execution backend, GPU, library versions and the model revision so that a
VastAI cell can be told apart from (and compared with) a Modal L4 cell.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

# ``model.shared_phase.seed_everything`` enables torch.use_deterministic_algorithms(True);
# on CUDA that requires a fixed cuBLAS workspace, set before the first CUDA call.
# The Modal image sets the same value (modal_jobs/model_app.py).
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")

import numpy as np
import pandas as pd
import torch

SCRIPT_PATH = Path(__file__).resolve()
# Locally this runner lives in ``tools/`` beside ``model/`` at project root;
# the portable upload places both directly in ``/workspace/CD3/code``.
PROJECT_ROOT = next(
    (candidate for candidate in (SCRIPT_PATH.parent, SCRIPT_PATH.parents[1])
     if (candidate / "model").is_dir()),
    None,
)
if PROJECT_ROOT is None:
    raise RuntimeError("Cannot locate sibling model/ package for VastAI runner.")
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from model.architectures import ARCHITECTURE_METADATA
from model.data import fit_layout, static_contract_id
from model.energy import GpuPowerSampler
from model.shared_phase import evaluate_test_prefix, train_shared_checkpoint
from vastai_metadata_contract import (augmentation_source_seed, build_contract, detect_runner_git_commit, load_download_manifest,
                                      train_relative_candidates, write_contract)

try:  # ``resource`` is available in the Linux VastAI container, not Windows.
    import resource
except ModuleNotFoundError:  # pragma: no cover - local CLI/help convenience.
    resource = None


# Registered S3 hardware (Meta-Dataset-Report v1.8.1 Appendix D3: bf16 AMP on NVIDIA L4).  A rented
# VastAI instance is only comparable with the Modal L4 cells when it exposes the same GPU model; any
# other device must be an explicit, recorded exception.
EXPECTED_GPU = "NVIDIA L4"
HPARAMS = {"hidden_size": 128, "num_layers": 1, "dropout": 0.3, "learning_rate": 1e-3, "weight_decay": 1e-5}

PARENTS = {"V2": "V1", "V3": "V1", "V4": "V1", "V6": "V5", "V7": "V5", "V8": "V5",
           "V10": "V9", "V11": "V9", "V12": "V9", "V14": "V13", "V15": "V13", "V16": "V13"}
CLASSES = {"CQ": ("warning", "average", "good"), "LO": ("I/D", "G", "E")}


def role_seed(master: int, role: str, *, task: str, window: str, pipeline: str, model: str) -> int:
    value = f"{master}|{role}|{task}|{window}|{pipeline}|{model}".encode("utf-8")
    return int(hashlib.sha256(value).hexdigest()[:8], 16) % (2**31 - 1)


def prediction_frame(prediction: dict, source: pd.DataFrame, *, salt: str, common: dict) -> pd.DataFrame:
    ids = source["enrollment_id"].astype("string")
    frame = pd.DataFrame({
        **common,
        "enrollment_id_hash": ids.map(lambda value: hashlib.sha256(f"{salt}|{value}".encode()).hexdigest()),
        "y_true": [f"c{x}" for x in prediction["y_true"]],
        "y_pred": [f"c{x}" for x in prediction["y_pred"]],
    })
    for index in range(prediction["probabilities"].shape[1]):
        frame[f"prob_c{index}"] = prediction["probabilities"][:, index]
    for column in ("offering_id", "timeline_source", "course_id", "context__temporal_strict_P1",
                   "context__temporal_strict_P2", "context__temporal_strict_P3", "context__temporal_strict_P4"):
        if column in source:
            frame[column.removeprefix("context__")] = source[column].to_numpy()
    return frame


def parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=("CQ", "LO"), required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--window", choices=("W1", "W2", "W3"), required=True)
    parser.add_argument("--pipeline-id", choices=tuple(f"V{i}" for i in range(17)), required=True)
    parser.add_argument("--model-name", choices=("RNN", "LSTM", "GRU", "BILSTM", "PATCHTST", "MOMENT_SMALL"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--batch-size", type=int, default=2048,
                        help="Registered optimisation batch (2048).")
    parser.add_argument("--accumulation-steps", type=int, default=1,
                        help="Split each optimisation batch into micro-batches before one optimiser step.")
    parser.add_argument("--augmentation-seed-policy", choices=("match_model_seed", "fixed"), default="match_model_seed",
                        help="Balanced TRAIN must use the S2 artefact of this model seed unless fixed is registered.")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--max-epochs", type=int, default=50,
                        help="Epoch cap; use 1 only for environment smoke tests.")
    parser.add_argument("--patience", type=int, default=5,
                        help="Validation early-stopping patience; capped to max_epochs.")
    parser.add_argument("--learning-rate", type=float, default=None,
                        help="Override the registered architecture learning rate for an explicitly labelled pilot.")
    parser.add_argument("--warmup-epochs", type=int, default=0,
                        help="Linear per-update warm-up duration. Must be pre-registered for primary runs.")
    parser.add_argument("--gradient-clip-norm", type=float, default=None,
                        help="Optional global gradient-norm cap. Must be pre-registered for primary runs.")
    parser.add_argument("--run-purpose", choices=("PRIMARY_GRID", "STABILITY_PILOT_D23", "EXPLORATORY_STATIC_ABLATION", "R4_REGIME_CONTROL", "R4_CODE_PATH_CHECK"),
                        default="PRIMARY_GRID", help="Explicitly separates diagnostics from a primary grid.")
    parser.add_argument("--prediction-salt", default=os.environ.get("TEMPO_PREDICTION_SALT", ""))
    parser.add_argument("--static-ablation", choices=("none", "no_static", "gender_duration"), default="none",
                        help="Exploratory LO ablation; never merge these runs into the primary grid.")
    parser.add_argument("--static-layout-policy", choices=("current", "historical_reference"), default="current",
                        help="Use the current locked static contract, or a supplied historical layout for an explicitly "
                             "matched cross-family replication.")
    parser.add_argument("--reference-layout", type=Path, default=None,
                        help="Historical layout JSON for matched static ablation.")
    parser.add_argument("--expected-gpu", default=EXPECTED_GPU,
                        help="GPU name that torch must report; the registered S3 hardware is NVIDIA L4.")
    parser.add_argument("--allow-gpu-mismatch", action="store_true",
                        help="Run on a different GPU anyway; the manifest records it and the cell is not "
                             "comparable with L4 cells for time/energy facts.")
    # R4 (2026-12-10): feature-regime control runs. A regime drops whole dynamic bases (their four phase variants and their
    # missing-value masks); the static block and the modality masks stay as in the primary run of the same model and seed.
    parser.add_argument("--feature-regime", default=None, help="name of the R4 regime (default: the primary regime of the task)")
    parser.add_argument("--regime-drop-bases", default="", help="comma-separated dynamic bases removed from the layout")
    # CQ_ONLY_LABEL_PROXIES (2026-12-10 supplementary guidance, A.2): keep only the listed dynamic bases and static columns.
    parser.add_argument("--regime-keep-bases", default="", help="comma-separated dynamic bases kept (all others removed)")
    parser.add_argument("--regime-keep-static", default="", help="comma-separated static columns kept (all others removed)")
    parser.add_argument("--regime-definition-source", choices=("LOCKED_DICTIONARY", "LOCKED_REGISTRY", "DEFINED_2026_12_10", "PRIMARY"), default="PRIMARY")
    parser.add_argument("--regime-defined-on", default=None)
    parser.add_argument("--expect-dynamic-bases", type=int, default=None, help="stop unless the layout has exactly this many dynamic bases")
    parser.add_argument("--expect-static-columns", type=int, default=None, help="stop unless the layout has exactly this many static columns")
    parser.add_argument("--energy-sampling-interval-seconds", type=float, default=1.0,
                        help="NVML GPU-power sampling period for an energy estimate; <=0 disables sampling.")
    return parser.parse_args()


def execution_provenance(args: argparse.Namespace) -> dict:
    cuda = torch.cuda.is_available()
    properties = torch.cuda.get_device_properties(0) if cuda else None
    gpu = torch.cuda.get_device_name(0) if cuda else None
    if cuda and gpu != args.expected_gpu and not args.allow_gpu_mismatch:
        raise RuntimeError(f"GPU {gpu!r} differs from the registered S3 hardware {args.expected_gpu!r}; "
                           "pass --allow-gpu-mismatch to record an explicit exception.")
    return {
        "execution_backend": "vastai_portable_runner",
        "gpu": gpu, "gpu_count": torch.cuda.device_count() if cuda else 0,
        "gpu_total_memory_gb": round(properties.total_memory / 1024 ** 3, 2) if properties else None,
        "cuda_capability": f"{properties.major}.{properties.minor}" if properties else None,
        "gpu_matches_registered_hardware": (gpu == args.expected_gpu) if cuda else None,
        "torch_version": torch.__version__, "cuda_version": torch.version.cuda,
        "cudnn_version": torch.backends.cudnn.version() if cuda else None,
        "cublas_workspace_config": os.environ.get("CUBLAS_WORKSPACE_CONFIG"),
        "deterministic_algorithms": True,
    }


def main() -> None:
    args = parse()
    if not args.prediction_salt:
        raise ValueError("Set TEMPO_PREDICTION_SALT once for all VastAI comparison runs, or pass --prediction-salt.")
    output = args.output_root / args.task / args.window / args.pipeline_id / args.model_name / f"seed={args.seed}"
    if (output / 'run_manifest.json').exists():
        raise FileExistsError(f"Refusing to overwrite run: {output}")
    architecture = args.model_name.lower()
    if args.warmup_epochs < 0:
        raise ValueError("--warmup-epochs must be non-negative")
    if args.gradient_clip_norm is not None and args.gradient_clip_norm <= 0:
        raise ValueError("--gradient-clip-norm must be positive when supplied")
    hparams = dict(HPARAMS)
    if args.learning_rate is not None:
        if args.learning_rate <= 0:
            raise ValueError("--learning-rate must be positive when supplied")
        hparams["learning_rate"] = args.learning_rate
    provenance = execution_provenance(args)
    moment_snapshot = None
    moment_cache_dir = None
    if architecture.startswith("moment_"):
        from model.architectures import prepare_moment_snapshot
        moment_cache_dir = os.environ.get("MOMENT_CACHE_DIR", "/workspace/.cache/moment")
        moment_snapshot = prepare_moment_snapshot(architecture, cache_dir=moment_cache_dir)
    parent = PARENTS.get(args.pipeline_id, args.pipeline_id)
    if args.accumulation_steps < 1 or args.batch_size % args.accumulation_steps:
        raise ValueError("--accumulation-steps must be >= 1 and divide --batch-size")
    candidates = train_relative_candidates(args.window, args.pipeline_id, args.seed)
    train_relative = next((relative for relative in candidates if (args.data_root / relative).is_file()), candidates[-1])
    train_path = args.data_root / train_relative
    download_manifest, remote_paths, download_manifest_sha256 = load_download_manifest(
        args.data_root, task=args.task
    )
    seed_augmentation = augmentation_source_seed(remote_paths.get(train_relative)) if args.pipeline_id != parent else None
    if args.pipeline_id != parent:
        if seed_augmentation is None:
            raise ValueError(f"balanced TRAIN {train_relative} has no S2 seed in its download-manifest remote path")
        if args.augmentation_seed_policy == "match_model_seed" and seed_augmentation != args.seed:
            raise ValueError(f"MATCH_MASTER_SEED violated: {train_relative} comes from S2 seed {seed_augmentation}, "
                             f"cell master seed is {args.seed}")
    evaluation = args.data_root / "evaluation" / args.window / parent
    validation_path = evaluation / "validation.parquet"
    test_paths = {phase: evaluation / f"test_{phase}.parquet" for phase in ("P1", "P2", "P3", "P4")}
    missing = [str(path) for path in (train_path, validation_path, *test_paths.values()) if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing downloaded VastAI inputs: {missing}")

    started = time.perf_counter()
    train, validation = pd.read_parquet(train_path), pd.read_parquet(validation_path)
    tests = {phase: pd.read_parquet(path) for phase, path in test_paths.items()}
    energy_sampler = None
    if args.energy_sampling_interval_seconds > 0:
        # Sampling NVML power is observational only. It cannot alter RNG state,
        # model tensors, data order or deterministic-kernel selection.  The
        # window starts after the parquet reads, like the Modal GpuEnergyMeter
        # (training, selection and all prefix inference; no idle loading time).
        energy_sampler = GpuPowerSampler(interval_seconds=args.energy_sampling_interval_seconds).start()
    classes = CLASSES[args.task]
    label = "CQ_label_final" if args.task == "CQ" else "LO_performance_label_3"
    unseen = set(train[label].astype(str).unique()).difference(classes)
    if unseen:
        raise ValueError(f"Unexpected labels in TRAIN: {sorted(unseen)}")
    layout = fit_layout(train, task=args.task, phase_id="P4", use_masks=True)
    if args.static_ablation != "none":
        if args.task != "LO" or args.reference_layout is None:
            raise ValueError("Static ablation requires LO and --reference-layout")
        reference = json.loads(args.reference_layout.read_text(encoding="utf-8"))
        for name in ("dynamic_bases", "mask_dynamic_columns", "mask_phase_bases"):
            if tuple(reference.get(name, [])) != getattr(layout, name):
                raise ValueError(f"Historical layout differs in {name}; ablation cannot isolate static inputs")
        selected = () if args.static_ablation == 'no_static' else ('gender', 'window_duration_seconds')
        missing = set(selected).difference(reference['static_columns'])
        if missing:
            raise ValueError(f"Reference static layout missing {sorted(missing)}")
        masks = tuple(c for c in reference['mask_static_columns'] if c.removeprefix('missing__') in selected)
        layout = replace(layout, static_columns=selected, mask_static_columns=masks)
    elif args.static_layout_policy == "historical_reference":
        if args.reference_layout is None:
            raise ValueError("historical_reference requires --reference-layout")
        reference = json.loads(args.reference_layout.read_text(encoding="utf-8"))
        for name in ("dynamic_bases", "mask_dynamic_columns", "mask_phase_bases"):
            if tuple(reference.get(name, [])) != getattr(layout, name):
                raise ValueError(f"Historical layout differs in {name}; cannot make a matched replication")
        static = tuple(reference.get("static_columns", []))
        masks = tuple(reference.get("mask_static_columns", []))
        missing = set(static).union(masks).difference(train.columns)
        if missing:
            raise ValueError(f"Historical layout columns missing from TRAIN: {sorted(missing)}")
        nonnumeric = [column for column in (*static, *masks)
                      if not pd.api.types.is_numeric_dtype(train[column])]
        if nonnumeric:
            raise ValueError(f"Historical layout columns are not numeric: {nonnumeric}")
        layout = replace(layout, static_columns=static, mask_static_columns=masks)
    drop = tuple(x for x in args.regime_drop_bases.split(",") if x)
    if drop:
        absent = sorted(set(drop).difference(layout.dynamic_bases))
        if absent:
            raise ValueError(f"regime drops bases that are not in the layout: {absent}")
        masks_dropped = {f"missing__{base}_{phase}" for base in drop for phase in ("P1", "P2", "P3", "P4")}
        layout = replace(layout, dynamic_bases=tuple(x for x in layout.dynamic_bases if x not in drop),
                         mask_dynamic_columns=tuple(x for x in layout.mask_dynamic_columns if x not in masks_dropped))
        if any(x in masks_dropped for x in layout.mask_dynamic_columns):
            raise ValueError("a mask of a dropped base is still in the layout")
    keep = tuple(x for x in args.regime_keep_bases.split(",") if x)
    keep_static = tuple(x for x in args.regime_keep_static.split(",") if x)
    if (keep or keep_static) and drop:
        raise ValueError("--regime-keep-* and --regime-drop-bases are exclusive")
    if keep:
        absent = sorted(set(keep).difference(layout.dynamic_bases))
        if absent:
            raise ValueError(f"regime keeps bases that are not in the layout: {absent}")
        drop = tuple(x for x in layout.dynamic_bases if x not in keep)
        masks_kept = {f"missing__{base}_{phase}" for base in keep for phase in ("P1", "P2", "P3", "P4")}
        layout = replace(layout, dynamic_bases=tuple(x for x in layout.dynamic_bases if x in keep),
                         mask_dynamic_columns=tuple(x for x in layout.mask_dynamic_columns if x in masks_kept))
    if keep_static:
        absent = sorted(set(keep_static).difference(layout.static_columns))
        if absent:
            raise ValueError(f"regime keeps static columns that are not in the layout: {absent}")
        layout = replace(layout, static_columns=tuple(x for x in layout.static_columns if x in keep_static),
                         mask_static_columns=tuple(x for x in layout.mask_static_columns
                                                   if x.removeprefix("missing__") in keep_static))
    if args.expect_dynamic_bases is not None and len(layout.dynamic_bases) != args.expect_dynamic_bases:
        raise ValueError(f"layout has {len(layout.dynamic_bases)} dynamic bases, expected {args.expect_dynamic_bases}")
    if args.expect_static_columns is not None and len(layout.static_columns) != args.expect_static_columns:
        raise ValueError(f"layout has {len(layout.static_columns)} static columns, expected {args.expect_static_columns}")
    model_seed = role_seed(args.seed, "model", task=args.task, window=args.window,
                           pipeline=args.pipeline_id, model=args.model_name)
    loader_seed = role_seed(args.seed, "dataloader", task=args.task, window=args.window,
                            pipeline=args.pipeline_id, model=args.model_name)
    trained, runtime = train_shared_checkpoint(
        layout=layout, classes=classes, train_frame=train, validation_frame=validation,
        architecture=architecture, seed=model_seed, dataloader_seed=loader_seed,
        batch_size=args.batch_size, workers=args.workers, max_epochs=args.max_epochs,
        patience=min(args.patience, args.max_epochs), accumulation_steps=args.accumulation_steps,
        **hparams, warmup_epochs=args.warmup_epochs, gradient_clip_norm=args.gradient_clip_norm,
        moment_cache_dir=moment_cache_dir, moment_snapshot=(moment_snapshot or {}).get("snapshot"),
    )
    output.mkdir(parents=True, exist_ok=True)
    torch.save(trained["checkpoint"], output / "model.pt")
    pd.DataFrame(trained["history"]).to_parquet(output / "train_history.parquet", index=False)
    feature_layout_payload = json.dumps(layout.as_dict(), indent=2)
    (output / "feature_layout.json").write_text(feature_layout_payload, encoding="utf-8")
    feature_layout_sha256 = "sha256:" + hashlib.sha256(feature_layout_payload.encode("utf-8")).hexdigest()

    metrics = []
    prediction_root = output / "predictions"
    prediction_root.mkdir(parents=True, exist_ok=True)
    for phase, prediction in trained["validation_predictions"].items():
        common = {"task": args.task, "window_id": args.window, "pipeline_id": args.pipeline_id,
                  "model_name": args.model_name, "seed": args.seed, "eval_split": "VALIDATION", "phase_id": phase}
        prediction_frame(prediction, validation, salt=args.prediction_salt, common=common).to_parquet(
            prediction_root / f"validation_{phase}.parquet", index=False
        )
        metrics.append({**common, **trained["validation_metrics"][phase]})
    for phase, frame in tests.items():
        metric, prediction = evaluate_test_prefix(runtime["model"], frame, layout, classes, phase,
                                                  args.batch_size, args.workers, runtime["device"])
        common = {"task": args.task, "window_id": args.window, "pipeline_id": args.pipeline_id,
                  "model_name": args.model_name, "seed": args.seed, "eval_split": "TEST", "phase_id": phase}
        prediction_frame(prediction, frame, salt=args.prediction_salt, common=common).to_parquet(
            prediction_root / f"test_{phase}.parquet", index=False
        )
        metrics.append({**common, **metric})
    pd.DataFrame(metrics).to_parquet(output / "metrics_overall.parquet", index=False)
    energy = (energy_sampler.stop() if energy_sampler is not None else {
        "energy_boundary": "GPU_ONLY", "energy_measurement": "NOT_MEASURED",
        "energy_measurement_type": "DISABLED", "energy_gpu_estimated_kwh": None,
        "energy_gpu_run_kwh": None, "energy_sampling_interval_seconds": None,
        "energy_sample_count": 0, "energy_sample_attempt_count": 0,
        "energy_missing_sample_rate": 1.0, "energy_sampling_duration_s": None,
        "energy_null_reason": "SAMPLING_DISABLED", "nvml_gpu_name": None,
    })
    manifest = {
        "runner": "tools/vastai_train_shared.py", "protocol": "shared_checkpoint_prefix_safe_v2_4",
        "static_ablation": args.static_ablation,
        "static_layout_policy": args.static_layout_policy,
        "static_feature_contract_id": static_contract_id(args.task),
        "reference_layout_sha256": ('sha256:' + hashlib.sha256(args.reference_layout.read_bytes()).hexdigest()) if args.reference_layout else None,
        "feature_layout_sha256": feature_layout_sha256,
        "run_purpose": "EXPLORATORY_STATIC_ABLATION" if args.static_ablation != 'none' else args.run_purpose,
        "runner_git_commit": detect_runner_git_commit(SCRIPT_PATH),
        "feature_regime": args.feature_regime, "regime_definition_source": args.regime_definition_source,
        "regime_defined_on": args.regime_defined_on, "regime_dropped_bases": list(drop),
        "regime_kept_bases": list(keep), "regime_kept_static_columns": list(keep_static),
        "layout_n_dynamic_bases": len(layout.dynamic_bases), "layout_n_static_columns": len(layout.static_columns),
        "task": args.task, "window_id": args.window, "pipeline_id": args.pipeline_id,
        "parent_pipeline": parent, "model_name": args.model_name, "architecture": architecture,
        "model_revision": ARCHITECTURE_METADATA[architecture]["model_revision"],
        "architecture_metadata": ARCHITECTURE_METADATA[architecture],
        **hparams, "warmup_epochs": args.warmup_epochs, "gradient_clip_norm": args.gradient_clip_norm,
        "seed": args.seed, "seed_model": model_seed, "seed_dataloader": loader_seed,
        "seed_augmentation": seed_augmentation, "augmentation_seed_policy": args.augmentation_seed_policy,
        "batch_size": args.batch_size, "micro_batch_size": trained["micro_batch_size"],
        "accumulation_steps": trained["accumulation_steps"], "max_epochs": args.max_epochs,
        "early_stopping_patience": min(args.patience, args.max_epochs),
        "precision_policy": "cuda_bfloat16_logits_loss_float32", "best_epoch": trained["best_epoch"],
        "pretrained_backbone": moment_snapshot,
        "train_rows": len(train), "validation_rows": len(validation),
        "test_rows": {phase: len(frame) for phase, frame in tests.items()},
        "input_paths": {"train": str(train_path), "validation": str(validation_path),
                        **{phase: str(path) for phase, path in test_paths.items()}},
        # Persist the validated release identity in the primary receipt as well
        # as metadata_contract.json.  This prevents a report from having to
        # infer release identity post hoc from a portable input path.
        **{key: download_manifest.get(key) for key in (
            "release_id", "data_release_id", "split_registry_id", "split_version", "phase_version",
            "feature_dictionary_version", "label_rule_version", "label_threshold_set", "scenario",
        )},
        "input_download_manifest_sha256": download_manifest_sha256,
        "elapsed_seconds": time.perf_counter() - started,
        "peak_ram_mb": (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
                        if resource is not None else None),
        **provenance, **energy,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (output / "run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    # A separate, deterministic sidecar preserves complete release lineage without
    # making the execution manifest depend on a local download layout.
    if args.static_ablation == 'none':
        write_contract(build_contract(task=args.task, data_root=args.data_root, run_dir=output,
                                      manifest=manifest, runner_path=SCRIPT_PATH, train_relative=train_relative),
                       output / "metadata_contract.json")
    else:
        manifest['input_download_manifest_sha256'] = 'sha256:' + hashlib.sha256((args.data_root / 'download_manifest.json').read_bytes()).hexdigest()
        (output / 'run_manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
