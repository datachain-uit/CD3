"""Post-hoc, Modal-free audit facts for VastAI shared-checkpoint runs.

The runner consumes the compact immutable input tree and predictions written by
``vastai_train_shared.py``.  It never reloads a checkpoint or retrains a
model.  Its output is deliberately compact: all tables are Parquet facts that
can be copied back to the workstation or an L2 store without moving the
multi-gigabyte model inputs.

``canonical_s_leak`` is fit once per (window, real parent imputer) and then
joined to every derived/augmented pipeline.  This prevents augmentation from
changing the leakage diagnostic merely by adding synthetic TRAIN rows.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# The upload scripts place this file beside ``model/`` and ``metrics_core/``
# under ``/workspace/CD3/code``.  The same lookup also supports direct local
# execution from the repository's ``tools/`` directory.
PROJECT_ROOT = next(
    (candidate for candidate in (Path(__file__).resolve().parent, Path(__file__).resolve().parents[1])
     if (candidate / "model").is_dir() and (candidate / "metrics_core").is_dir()),
    None,
)
if PROJECT_ROOT is None:
    raise RuntimeError("Cannot locate sibling model/ and metrics_core/ packages.")
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from vastai_metadata_contract import PARENT_PIPELINES, load_download_manifest
except ModuleNotFoundError as exc:
    if exc.name != "vastai_metadata_contract":
        raise
    from tools.vastai_metadata_contract import PARENT_PIPELINES, load_download_manifest


CLASSES = {"CQ": ("warning", "average", "good"), "LO": ("I/D", "G", "E")}
REGIMES = {"CQ": "CQ_RAW_EARLY", "LO": "LO_FULL_EARLY"}
PHASES = ("P1", "P2", "P3", "P4")
SPLITS = ("VALIDATION", "TEST")


def _parse() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=tuple(CLASSES), required=True)
    parser.add_argument("--regime-name", default=None, help="feature_regime written to every table (default: the primary regime of the task)")
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True,
                        help="Root containing TASK/W{1..3}/V{0..16}/MODEL/seed=N")
    parser.add_argument("--audit-root", type=Path, required=True)
    parser.add_argument("--model-name", default="RNN")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--bootstrap-repetitions", type=int, default=2000)
    parser.add_argument("--allow-partial", action="store_true",
                        help="For smoke tests only; official exports require all 51 cells.")
    parser.add_argument("--s-leak-reference", type=Path,
                        help="csv/parquet with window_id, eval_split, phase_id, s_leak: the canonical table of the F1 grid (one value per "
                             "window x split x phase). The audit stops if any canonical s_leak differs by more than --s-leak-tolerance.")
    parser.add_argument("--s-leak-tolerance", type=float, default=1e-9)
    parser.add_argument("--s-leak-source", choices=("copy-reference", "check"), default="copy-reference",
                        help="copy-reference (default, request 2026-11-13 item 1.1 (a)): canonical s_leak and s_leak_probe_auc are copied from "
                             "--s-leak-reference; the fitted probe value is kept as a diagnostic (s_leak_refit, s_leak_refit_abs_diff) and its "
                             "deviation is written to the manifest. check: the fitted probe must match the reference within --s-leak-tolerance.")
    parser.add_argument("--probe-mode", choices=("deterministic_single_thread", "default_multithread"), default="deterministic_single_thread",
                        help="thread mode of the missingness probe fit; recorded in the manifest and in canonical_s_leak (probe_mode, probe_threads)")
    parser.add_argument("--skip-probe-refit", action="store_true",
                        help="2026-11-15: with --s-leak-reference and copy-reference, do not fit the missingness probe at all: canonical_s_leak is built straight from the reference table "
                             "(no refit diagnostic columns). s_leak is fixed by the reference, so the refit only served as a diagnostic.")
    parser.add_argument("--no-s-leak-reference", action="store_true",
                        help="explicit opt-out (only for the audit that PRODUCES a reference table); recorded in the manifest")
    parser.add_argument("--include-static-ablation", action="store_true",
                        help="Audit explicitly marked LO no-static ablations without a primary-grid contract.")
    return parser.parse_args()


def _label(task: str) -> str:
    return "CQ_label_final" if task == "CQ" else "LO_performance_label_3"


def _class_ids(values: pd.Series, task: str) -> np.ndarray:
    # Prediction artifacts encode targets as c0/c1/c2 to keep their schema
    # task-neutral, whereas input releases retain their human-readable labels.
    # Both are the same locked class order declared in ``CLASSES``.
    mapping = {name: index for index, name in enumerate(CLASSES[task])}
    mapping.update({f"c{index}": index for index in range(len(CLASSES[task]))})
    mapped = values.astype("string").map(mapping)
    if mapped.isna().any():
        raise ValueError(f"Unknown {task} labels: {sorted(values[mapped.isna()].astype(str).unique())}")
    return mapped.to_numpy(dtype="int64")


_LAYOUT_CTX: dict = {}


def _read_layout(run_dir: Path) -> dict:
    layout = json.loads((run_dir / "feature_layout.json").read_text(encoding="utf-8"))
    _LAYOUT_CTX["static_masks"] = list(layout.get("mask_static_columns", []))
    _LAYOUT_CTX["phase_bases"] = list(layout.get("mask_phase_bases", []))
    return layout


def _mask_matrix(frame: pd.DataFrame, phase: str, bases: list[str]) -> np.ndarray:
    columns = [f"missing__{base}_{phase}" for base in bases if f"missing__{base}_{phase}" in frame]
    _sm = set(_LAYOUT_CTX["static_masks"]); _pb = set(_LAYOUT_CTX["phase_bases"])
    columns += [column for column in frame if column in _sm]
    columns += [column for column in (f"phase_available_{phase}", f"video_observed_mask_{phase}",
                                      f"problem_observed_mask_{phase}", f"comment_observed_mask_{phase}")
                if column in frame and column[:-3] in _pb]
    values = frame.loc[:, columns].apply(pd.to_numeric, errors="coerce").fillna(0).to_numpy(dtype="float32")
    modality = [column for column in (f"video_observed_mask_{phase}", f"problem_observed_mask_{phase}",
                                      f"comment_observed_mask_{phase}") if column in frame and column[:-3] in _pb]
    zero_event = (frame.loc[:, modality].apply(pd.to_numeric, errors="coerce").fillna(0).sum(axis=1).eq(0)
                  .to_numpy(dtype="float32") if modality else np.zeros(len(frame), dtype="float32"))
    return np.column_stack((values, zero_event))


def _s_eff(frame: pd.DataFrame, bases: list[str]) -> tuple[float, float, float]:
    values = []
    for phase in PHASES:
        missing = [f"missing__{base}_{phase}" for base in bases if f"missing__{base}_{phase}" in frame]
        missing += [column for column in frame if column in set(_LAYOUT_CTX["static_masks"])]
        observed = 1.0 - frame.loc[:, missing].apply(pd.to_numeric, errors="coerce").fillna(1).to_numpy().mean() if missing else 1.0
        available = [column for column in (f"phase_available_{phase}", f"video_observed_mask_{phase}",
                                             f"problem_observed_mask_{phase}", f"comment_observed_mask_{phase}")
                     if column in frame and column[:-3] in set(_LAYOUT_CTX["phase_bases"])]
        availability = frame.loc[:, available].apply(pd.to_numeric, errors="coerce").fillna(0).to_numpy().mean() if available else 1.0
        effective = (observed * len(missing) + availability * len(available)) / max(len(missing) + len(available), 1)
        values.append((effective, observed, availability))
    return tuple(float(np.mean([row[index] for row in values])) for index in range(3))


def _run_dir(root: Path, task: str, window: str, pipeline: str, model: str, seed: int) -> Path:
    return root / task / window / pipeline / model / f"seed={seed}"


def _selected_runs(args: argparse.Namespace, release: dict) -> dict[tuple[str, str], Path]:
    selected: dict[tuple[str, str], Path] = {}
    for window in ("W1", "W2", "W3"):
        for index in range(17):
            pipeline = f"V{index}"
            path = _run_dir(args.run_root, args.task, window, pipeline, args.model_name, args.seed)
            manifest_path = path / "run_manifest.json"
            contract_path = path / "metadata_contract.json"
            if not manifest_path.is_file():
                continue
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if contract_path.is_file():
                contract = json.loads(contract_path.read_text(encoding="utf-8"))
            elif args.include_static_ablation:
                if (args.task != "LO" or manifest.get("run_purpose") != "EXPLORATORY_STATIC_ABLATION"
                        or manifest.get("static_ablation") != "no_static"):
                    raise ValueError(f"Not a declared LO no-static ablation: {path}")
                layout = _read_layout(path)
                if layout.get("static_columns") or layout.get("mask_static_columns"):
                    raise ValueError(f"Ablation still contains static columns: {path}")
                if not manifest.get("reference_layout_sha256"):
                    raise ValueError(f"Missing reference layout digest: {path}")
                source_hash = 'sha256:' + hashlib.sha256((args.data_root / 'download_manifest.json').read_bytes()).hexdigest()
                if manifest.get("input_download_manifest_sha256") != source_hash:
                    raise ValueError(f"Input manifest digest mismatch: {path}")
                if manifest.get("data_release_id") != release.get("data_release_id"):
                    raise ValueError(f"Data release identity mismatch: {path}")
                contract = {"release": {"release_id": manifest.get("release_id")}}
            else:
                continue
            if manifest.get("task") != args.task or manifest.get("window_id") != window or manifest.get("pipeline_id") != pipeline:
                raise ValueError(f"Run identity mismatch: {path}")
            if contract.get("release", {}).get("release_id") != release["release_id"]:
                raise ValueError(f"Release mismatch in {contract_path}")
            selected[(window, pipeline)] = path
    if not args.allow_partial and len(selected) != 51:
        missing = [f"{window}/{pipeline}" for window in ("W1", "W2", "W3") for pipeline in (f"V{i}" for i in range(17))
                   if (window, pipeline) not in selected]
        raise RuntimeError(f"Expected 51 immutable runs, found {len(selected)}; missing={missing}")
    if not selected:
        raise RuntimeError("No valid VastAI runs found")
    return selected


def _prediction(run_dir: Path, split: str, phase: str) -> pd.DataFrame:
    prefix = "validation" if split == "VALIDATION" else "test"
    path = run_dir / "predictions" / f"{prefix}_{phase}.parquet"
    frame = pd.read_parquet(path)
    required = {"y_true", "y_pred", "prob_c0", "prob_c1", "prob_c2"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Prediction lacks {sorted(missing)}: {path}")
    return frame


def _canonical_s_leak(args: argparse.Namespace, selected: dict[tuple[str, str], Path], deterministic: bool | None = None) -> pd.DataFrame:
    from metrics_core.evaluation import PROBE_CONFIG, fit_missingness_probe, probe_mode_record, score_missingness_probe_auc, s_leak_from_probe
    if deterministic is None:
        deterministic = getattr(args, "probe_mode", "deterministic_single_thread") != "default_multithread"
    mode = probe_mode_record(deterministic)

    records: list[dict] = []
    parent_pipelines = sorted(set(PARENT_PIPELINES.get(pipeline, pipeline) for _, pipeline in selected))
    for window in ("W1", "W2", "W3"):
        for parent in parent_pipelines:
            representative = next((path for (item_window, pipeline), path in selected.items()
                                   if item_window == window and PARENT_PIPELINES.get(pipeline, pipeline) == parent), None)
            if representative is None:
                continue
            layout = _read_layout(representative)
            bases = list(layout["dynamic_bases"])
            train = pd.read_parquet(args.data_root / "train" / window / parent / "train.parquet")
            train_y = _class_ids(train[_label(args.task)], args.task)
            x = np.concatenate([_mask_matrix(train, phase, bases) for phase in PHASES])
            y = np.concatenate([train_y] * len(PHASES))
            probe = fit_missingness_probe(x, y, seed=args.seed, deterministic=deterministic)
            probe_n_iter = int(np.max(probe[1].n_iter_)) if probe is not None else None
            for split in SPLITS:
                for phase in PHASES:
                    input_path = (args.data_root / "evaluation" / window / parent /
                                  ("validation.parquet" if split == "VALIDATION" else f"test_{phase}.parquet"))
                    frame = pd.read_parquet(input_path)
                    labels = _class_ids(frame[_label(args.task)], args.task)
                    auc = score_missingness_probe_auc(probe, _mask_matrix(frame, phase, bases), labels)
                    records.append({
                        "task": args.task, "feature_regime": REGIMES[args.task], "window_id": window,
                        "parent_pipeline": parent, "eval_split": split, "phase_id": phase,
                        "probe_seed": args.seed, "probe_fit_rows": int(len(y)), "s_leak_probe_n_eval": int(len(labels)),
                        "probe_fit_scope": "PARENT_IMPUTATION_REAL_TRAIN_POOLED_P1_P4",
                        "probe_score_scope": "PARENT_IMPUTATION_REAL_EVAL_PREFIX",
                        "s_leak_probe_auc": auc, "s_leak": s_leak_from_probe(auc),
                        "probe_solver": PROBE_CONFIG["solver"], "probe_tol": PROBE_CONFIG["tol"],
                        "probe_max_iter": PROBE_CONFIG["max_iter"], "probe_n_iter": probe_n_iter,
                        "probe_deterministic_single_thread": bool(deterministic), **mode,
                    })
    expected = len({window for window, _ in selected}) * len(parent_pipelines) * len(SPLITS) * len(PHASES)
    if len(records) != expected:
        raise RuntimeError(f"Canonical S_leak incomplete: expected {expected}, got {len(records)}")
    return pd.DataFrame(records)


def _slice_rows(frame: pd.DataFrame, *, task: str, window: str, pipeline: str, model: str,
                seed: int, split: str, phase: str, train_class_counts: np.ndarray,
                s_eff: float, s_leak: float) -> list[dict]:
    from metrics_core.evaluation import COMPOSITE_EPS, classification_metrics

    strict_col = f"temporal_strict_{phase}"
    if strict_col not in frame:
        raise ValueError(f"Prediction lacks {strict_col}; cannot produce STRICT/OVERLAP facts")
    flags = pd.to_numeric(frame[strict_col], errors="coerce")
    if flags.isna().any() or not flags.isin([0, 1]).all():
        raise ValueError(f"Prediction has null or invalid {strict_col}; cannot assign a temporal slice")
    for key in ("enrollment_id_hash", "enrollment_hash", "enrollment_id"):
        if key in frame:
            if frame[key].isna().any() or frame[key].duplicated().any():
                raise ValueError(f"Prediction has null or duplicate {key}")
            break
    rows = []
    for name, subset in (("ALL", frame),
                         ("STRICT", frame[flags == 1]),
                         ("OVERLAP", frame[flags == 0])):
        if subset.empty:
            continue
        probabilities = subset[["prob_c0", "prob_c1", "prob_c2"]].to_numpy(dtype=float)
        values = classification_metrics(_class_ids(subset["y_true"], task), probabilities,
                                        train_class_counts=train_class_counts, s_eff=s_eff, s_leak=s_leak)
        values["s_cal"] = max(0.0, 1.0 - float(values["ece"]))
        values["s_san_plus_v2"] = float(np.prod(np.clip([
            values["s_nan"], values["s_maj_jsd"], values["s_cal"], values["s_drift"],
            values["s_eff"], values["s_leak"]
        ], COMPOSITE_EPS, 1.0)) ** (1 / 6))
        rows.append({"task": task, "feature_regime": REGIMES[task], "window_id": window, "pipeline_id": pipeline,
                     "model_name": model, "seed": seed, "eval_split": split, "phase_id": phase,
                     "slice": name, **values})
    _assert_slice_partition(rows)
    return rows


def _assert_slice_partition(rows: list[dict]) -> None:
    """STRICT and OVERLAP partition ALL: their confusion matrices must add up to ALL's, cell by cell.

    The ALL row is checked against the sanity facts by the ingest; this is the complementary invariant for the
    two slices. This does not by itself detect duplicated predictions or null flags; those require separate
    input checks. Means of per-slice macro-F1 or balanced
    accuracy are not additive, so they cannot serve as this check.
    """
    by_name = {row["slice"]: np.asarray(row["confusion_matrix"], dtype=np.int64) for row in rows}
    if "ALL" not in by_name:
        raise ValueError("slice facts without an ALL row")
    parts = [by_name[name] for name in ("STRICT", "OVERLAP") if name in by_name]
    if not parts:
        return
    total = np.sum(parts, axis=0)
    if total.shape != by_name["ALL"].shape or not np.array_equal(total, by_name["ALL"]):
        raise ValueError("STRICT + OVERLAP confusion matrices do not add up to ALL: slices are not a partition")


def _run_facts(args: argparse.Namespace, selected: dict[tuple[str, str], Path], canonical: pd.DataFrame):
    from metrics_core.evaluation import COMPOSITE_EPS, classification_metrics
    from model.metrics import per_class_metric_records, stratified_bootstrap_per_class_ci

    sanity: list[dict] = []; slices: list[dict] = []; per_class: list[dict] = []; bootstrap: list[dict] = []; selection: list[dict] = []
    for (window, pipeline), run_dir in sorted(selected.items()):
        manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
        parent = PARENT_PIPELINES.get(pipeline, pipeline)
        layout = _read_layout(run_dir); bases = list(layout["dynamic_bases"])
        train = pd.read_parquet(args.data_root / "train" / window / parent / "train.parquet")
        train_y = _class_ids(train[_label(args.task)], args.task)
        train_counts = np.bincount(train_y, minlength=3)
        s_eff, observed_rate, availability_rate = _s_eff(train, bases)
        history = pd.read_parquet(run_dir / "train_history.parquet")
        score_col = "validation_macro_f1_mean_p1_p4"
        if score_col not in history:
            raise ValueError(f"Training history lacks {score_col}: {run_dir}")
        ordered = sorted(((float(row[score_col]), int(row["epoch"])) for _, row in history.iterrows()), reverse=True)
        best_score, best_epoch = ordered[0]; second = ordered[1][0] if len(ordered) > 1 else best_score
        margin = best_score - second
        selection.append({"task": args.task, "window_id": window, "pipeline_id": pipeline,
                          "model_name": args.model_name, "seed": args.seed, "best_epoch": int(manifest.get("best_epoch", best_epoch)),
                          "best_score": best_score, "selection_margin": margin, "checkpoint_count_evaluated": int(len(history)),
                          "n_checkpoints_within_margin": int((history[score_col].astype(float) >= best_score - margin - 1e-12).sum()),
                          "within_margin_rule": f"{score_col}>=best_score-selection_margin"})
        for split in SPLITS:
            for phase in PHASES:
                prediction = _prediction(run_dir, split, phase)
                y_true = _class_ids(prediction["y_true"], args.task)
                probabilities = prediction[["prob_c0", "prob_c1", "prob_c2"]].to_numpy(dtype=float)
                canonical_row = canonical[(canonical.window_id == window) & (canonical.parent_pipeline == parent) &
                                          (canonical.eval_split == split) & (canonical.phase_id == phase)]
                if len(canonical_row) != 1:
                    raise RuntimeError(f"Missing canonical S_leak for {window}/{parent}/{split}/{phase}")
                leak = canonical_row.iloc[0]
                values = classification_metrics(y_true, probabilities, train_class_counts=train_counts, s_eff=s_eff, s_leak=leak.s_leak)
                s_cal = max(0.0, 1.0 - float(values["ece"]))
                values["s_cal"] = s_cal
                values["s_san_plus_v2"] = float(np.prod(np.clip([
                    values["s_nan"], values["s_maj_jsd"], s_cal, values["s_drift"], values["s_eff"], values["s_leak"]
                ], COMPOSITE_EPS, 1.0)) ** (1 / 6))
                values["acctempo_m3"] = float((max(values["s_perf"], COMPOSITE_EPS) ** .6) *
                                               (max(values["s_san_plus"], COMPOSITE_EPS) ** .4))
                common = {"task": args.task, "feature_regime": REGIMES[args.task], "window_id": window,
                          "pipeline_id": pipeline, "parent_pipeline": parent, "model_name": args.model_name,
                          "seed": args.seed, "eval_split": split, "phase_id": phase,
                          "s_eff_definition_version": "model_input_mask_mean_v1",
                          "s_eff_train_source": "parent_imputation_train_unaugmented",
                          "s_eff_observed_rate": observed_rate, "s_eff_availability_rate": availability_rate,
                          "s_leak_probe_fit_once": True, **leak.to_dict()}
                sanity.append({**common, **values})
                predicted = probabilities.argmax(axis=1)
                for row in per_class_metric_records(y_true, predicted, np.arange(3), CLASSES[args.task], probabilities):
                    per_class.append({**common, **row})
                for row in stratified_bootstrap_per_class_ci(y_true, predicted, np.arange(3), CLASSES[args.task],
                                                              repetitions=args.bootstrap_repetitions, seed=args.seed):
                    bootstrap.append({**common, **row})
                slices.extend(_slice_rows(prediction, task=args.task, window=window, pipeline=pipeline,
                                          model=args.model_name, seed=args.seed, split=split, phase=phase,
                                          train_class_counts=train_counts, s_eff=s_eff, s_leak=leak.s_leak))
    return (pd.DataFrame(sanity), pd.DataFrame(slices), pd.DataFrame(per_class),
            pd.DataFrame(bootstrap), pd.DataFrame(selection))


def canonical_from_reference(args: argparse.Namespace, selected: dict[tuple[str, str], Path], reference: pd.DataFrame) -> pd.DataFrame:
    """canonical_s_leak without fitting the probe (--skip-probe-refit): one row per window x parent pipeline x split x phase, s_leak copied from the reference table,
    s_leak_probe_auc = 1 - s_leak / 2 (exact where s_leak < 1)."""
    keys = ["window_id", "eval_split", "phase_id"]
    ref = reference[keys + ["s_leak"]].drop_duplicates()
    if ref.duplicated(keys).any():
        raise RuntimeError("s_leak reference holds several values for one window x split x phase")
    lookup = {(r.window_id, r.eval_split, r.phase_id): float(r.s_leak) for r in ref.itertuples()}
    parent_pipelines = sorted(set(PARENT_PIPELINES.get(pipeline, pipeline) for _, pipeline in selected))
    records = []
    for window in ("W1", "W2", "W3"):
        for parent in parent_pipelines:
            if not any(item_window == window and PARENT_PIPELINES.get(pipeline, pipeline) == parent for (item_window, pipeline) in selected):
                continue
            for split in SPLITS:
                for phase in PHASES:
                    if (window, split, phase) not in lookup:
                        raise RuntimeError(f"s_leak reference lacks {window}/{split}/{phase}")
                    value = lookup[(window, split, phase)]
                    records.append({"task": args.task, "feature_regime": REGIMES[args.task], "window_id": window, "parent_pipeline": parent,
                                    "eval_split": split, "phase_id": phase, "probe_seed": 42, "s_leak": value,   # seed of the reference probe fit (value copied, not refitted)
                                    "s_leak_probe_auc": (1.0 - value / 2.0) if value < 1.0 else float("nan"),
                                    "s_leak_source": "REFERENCE_TABLE_COPY_NO_REFIT", "probe_fit_scope": "NOT_REFIT"})
    return pd.DataFrame(records)


def apply_reference_s_leak(canonical: pd.DataFrame, reference: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Request 2026-11-13 item 1.1 (a): s_leak is a property of (task, window, split, phase). Copy the reference value into ``s_leak`` and the matching
    ``s_leak_probe_auc`` (auc = 1 - s_leak / 2, exact where s_leak < 1; the refit auc is kept where the reference is 1), and keep the fitted probe
    value as a diagnostic. The package therefore equals the reference to 0.0; the refit deviation is reported, not hidden."""
    keys = ["window_id", "eval_split", "phase_id"]
    ref = reference[keys + ["s_leak"]].drop_duplicates()
    if ref.duplicated(keys).any():
        raise RuntimeError("s_leak reference holds several values for one window x split x phase")
    merged = canonical.merge(ref.rename(columns={"s_leak": "s_leak_reference"}), on=keys, how="left", validate="many_to_one")
    if merged["s_leak_reference"].isna().any():
        missing = merged.loc[merged["s_leak_reference"].isna(), keys].drop_duplicates().to_dict("records")
        raise RuntimeError(f"s_leak reference lacks cells: {missing[:6]}")
    out = merged.copy()
    out["s_leak_refit"] = merged["s_leak"]
    out["s_leak_probe_auc_refit"] = merged["s_leak_probe_auc"]
    out["s_leak_refit_abs_diff"] = (merged["s_leak"] - merged["s_leak_reference"]).abs()
    out["s_leak"] = merged["s_leak_reference"]
    auc_from_reference = 1.0 - merged["s_leak_reference"] / 2.0
    out["s_leak_probe_auc"] = auc_from_reference.where(merged["s_leak_reference"] < 1.0, merged["s_leak_probe_auc"])
    out["s_leak_source"] = "REFERENCE_TABLE_COPY"
    out = out.drop(columns=["s_leak_reference"])
    diff = out["s_leak_refit_abs_diff"]
    report = {"mode": "COPY_REFERENCE", "checked_cells": int(len(out)), "refit_max_abs_diff": float(diff.max()), "refit_mean_abs_diff": float(diff.mean()),
              "max_abs_diff": float((out["s_leak"] - merged["s_leak_reference"]).abs().max())}
    return out, report


def assert_s_leak_matches_reference(canonical: pd.DataFrame, reference: pd.DataFrame, tolerance: float = 1e-9) -> dict:
    """s_leak is a property of (task, window, split, phase): every canonical value must equal the reference table within ``tolerance``
    (check 38). Raises RuntimeError listing the worst cells; returns a small report for the audit manifest."""
    keys = ["window_id", "eval_split", "phase_id"]
    ref = reference[keys + ["s_leak"]].drop_duplicates()
    if ref.duplicated(keys).any():
        raise RuntimeError("s_leak reference holds several values for one window x split x phase")
    merged = canonical.merge(ref, on=keys, how="left", suffixes=("", "_reference"))
    if merged["s_leak_reference"].isna().any():
        missing = merged.loc[merged["s_leak_reference"].isna(), keys].drop_duplicates().to_dict("records")
        raise RuntimeError(f"s_leak reference lacks cells: {missing[:6]}")
    diff = (merged["s_leak"] - merged["s_leak_reference"]).abs()
    report = {"checked_cells": int(len(merged)), "tolerance": tolerance, "max_abs_diff": float(diff.max())}
    if (diff > tolerance).any():
        worst = merged.assign(abs_diff=diff).sort_values("abs_diff", ascending=False).head(5)[keys + ["s_leak", "s_leak_reference", "abs_diff"]]
        raise RuntimeError(f"canonical s_leak differs from the reference by up to {report['max_abs_diff']:.3e} (> {tolerance:g}); "
                           f"the probe is not reproducible in this environment:\n{worst.to_string(index=False)}")
    return report


def main() -> None:
    from metrics_core.evaluation import PROBE_CONFIG, probe_environment, probe_mode_record
    args = _parse()
    if args.regime_name:
        REGIMES[args.task] = args.regime_name
    if args.s_leak_reference is None and not args.no_s_leak_reference:
        raise SystemExit("--s-leak-reference FILE is required (or --no-s-leak-reference for the audit that produces the reference)")
    download, _, download_hash = load_download_manifest(args.data_root, task=args.task)
    selected = _selected_runs(args, download)
    root = args.audit_root / args.task / args.model_name / f"seed={args.seed}"
    root.mkdir(parents=True, exist_ok=True)
    if args.skip_probe_refit and (args.s_leak_reference is None or args.s_leak_source != "copy-reference"):
        raise SystemExit("--skip-probe-refit needs --s-leak-reference and --s-leak-source copy-reference")
    canonical = None if args.skip_probe_refit else _canonical_s_leak(args, selected)
    if args.s_leak_reference is not None:
        ref_path = args.s_leak_reference
        reference = pd.read_parquet(ref_path) if ref_path.suffix == ".parquet" else pd.read_csv(ref_path)
        leak_check = {"checked": True, "reference_file": ref_path.name, "reference_sha256": hashlib.sha256(ref_path.read_bytes()).hexdigest()}
        if args.skip_probe_refit:
            canonical = canonical_from_reference(args, selected, reference)
            leak_check.update({"mode": "COPY_REFERENCE_NO_REFIT", "checked_cells": int(len(canonical)), "refit_max_abs_diff": None, "refit_mean_abs_diff": None, "max_abs_diff": 0.0})
        elif args.s_leak_source == "copy-reference":
            canonical, copy_report = apply_reference_s_leak(canonical, reference)
            leak_check.update(copy_report)
            leak_check.update(assert_s_leak_matches_reference(canonical, reference, 1e-9))
        else:
            leak_check.update({"mode": "CHECK_REFIT", **assert_s_leak_matches_reference(canonical, reference, args.s_leak_tolerance)})
    else:
        leak_check = {"checked": False, "reason": "NO_REFERENCE_OPT_OUT"}
    sanity, slices, per_class, bootstrap, selection = _run_facts(args, selected, canonical)
    outputs = {
        "canonical_s_leak": canonical, "sanity_components": sanity, "evaluation_slices": slices,
        "metrics_per_class": per_class, "bootstrap_metrics_per_class": bootstrap,
        "checkpoint_selection": selection,
    }
    for name, frame in outputs.items():
        frame.to_parquet(root / f"{name}.parquet", index=False)
    metadata = {
        "audit_schema_version": "vastai_posthoc_audit_v1", "task": args.task,
        "model_name": args.model_name, "seed": args.seed, "release_id": download["release_id"],
        "data_release_id": download["data_release_id"], "input_download_manifest_sha256": download_hash,
        "runs": len(selected), "bootstrap_repetitions": args.bootstrap_repetitions,
        "rows": {name: int(len(frame)) for name, frame in outputs.items()},
        "probe_config": PROBE_CONFIG, "probe_environment": probe_environment(), "s_leak_check": leak_check,
        **probe_mode_record(args.probe_mode != "default_multithread"),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    (root / "audit_manifest.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({**metadata, "output": str(root)}, indent=2), flush=True)


if __name__ == "__main__":
    main()
