# TEMPO CQ/LO experiment pipeline

This repository organizes the CQ/LO pipeline for phase-based P1--P4 data
creation, imputation, class balancing, recurrent-model training, and
reproducible artifact/fact storage. The two tasks remain separated under
`CQ/` and `LO/`.

## 1. Source layout

```text
CQ/Feature_extraction/          # CQ: label, feature, split, view, audit
LO/Feature_extraction_LO/       # LO: label, feature, split, view, audit
modal_jobs/                     # Modal entry points
README.md                        # this run guide
```

## 2. Prerequisites

Use Python 3.12+ and authenticate the desired Modal account:

```powershell
python -m modal setup
python -m modal profile current
```

The repository never stores a personal Databricks path. In the Databricks job
or notebook, set the Volume roots before running CQ/LO Spark code:

```python
import os

os.environ["TEMPO_OUTPUT_BASE"] = "/Volumes/<catalog>/<schema>/<volume>/preprocessed"
os.environ["TEMPO_RAW_BASE"] = "/Volumes/<catalog>/<schema>/<volume>/raw"
```

`PROJECT_ROOT` is optional when executing an uploaded `.py` file. For copied
notebook cells, set it to the repository subproject that contains `common/`:

```python
os.environ["PROJECT_ROOT"] = "/Workspace/.../CQ/Feature_extraction"
# or
os.environ["PROJECT_ROOT"] = "/Workspace/.../LO/Feature_extraction_LO"
```

Do not commit a filled runtime-path file; keep it in the job/notebook
environment.

Scripts under `tools/` that read or write the shared result storage with `rclone` take the root folder id of that storage from the environment variable
`TEMPO_DRIVE_ROOT_ID` (or, where a script has a `--root-id` argument, from that argument). The value is not stored in the repository; a script stops with a message
when it is not set.

## 3. Stage S0 -- label, split, and phase views (Databricks/Spark)

Run this stage separately for CQ and LO. Upload the relevant
`CQ/Feature_extraction/` or `LO/Feature_extraction_LO/` folder with its
`common/`, `config/`, `labels/`, `features/`, and `views/` children intact.

Recommended order:

1. Build the task label from `labels/build_cq_labels.py` or
   `labels/build_lo_labels.py`.
2. Build or select the frozen split registry in `views/`.
3. Materialize the matching phase views and P1--P4 TEST prefixes.
4. Run the release-specific label/split audits before treating a registry as
   locked.

The version folders under `views/` and `labels/` are navigation maps. The
executable entry points remain at the parent directory until a release is
frozen and all Databricks commands have been migrated together.

Current release contracts:

| Task | `release_id` | Split / phase release | Input feature regime |
|---|---|---|
| CQ | `CQ_V2_2` | `v2_2` / `wide_prefix_v2_2` | `CQ_RAW_EARLY` |
| LO | `LO_V3_1` | `v3_1` / `wide_prefix_v3_1` | `LO_FULL_EARLY` |

## 4. Stage S0 profile and S1 imputation (Modal)

Materialize the input profile once per task after its views are frozen:

```powershell
python -X utf8 -m modal run .\modal_jobs\imputation_app.py --mode s0 --task CQ --release-id CQ_V2_2 --seed 20260922
python -X utf8 -m modal run .\modal_jobs\imputation_app.py --mode s0 --task LO --release-id LO_V3_1 --seed 20260922
```

Then run each input pipeline for each required window. `--test-phase ALL`
creates P1--P4 TEST prefixes. `fit-sample-rows 0` means all TRAIN rows;
MICE is normally sampled because it is iterative and expensive.

```powershell
# V0: deterministic constant fill plus missingness masks
python -X utf8 -m modal run .\modal_jobs\imputation_app.py --task CQ --release-id CQ_V2_2 --window W1 --test-phase ALL --variant v0 --fit-sample-rows 0 --seed 20260922

# V1, V5, V9: full-TRAIN estimators
python -X utf8 -m modal run .\modal_jobs\imputation_app.py --task CQ --window W1 --test-phase ALL --variant median      --fit-sample-rows 0 --seed 20260922
python -X utf8 -m modal run .\modal_jobs\imputation_app.py --task CQ --window W1 --test-phase ALL --variant mean        --fit-sample-rows 0 --seed 20260922
python -X utf8 -m modal run .\modal_jobs\imputation_app.py --task CQ --window W1 --test-phase ALL --variant extra_trees --fit-sample-rows 0 --seed 20260922

# V13: MICE; transform applies to all rows, fit is sampled.
python -X utf8 -m modal run .\modal_jobs\imputation_app.py --task CQ --window W1 --test-phase ALL --variant mice --fit-sample-rows 1000000 --seed 20260922
```

Repeat the commands with `--task LO` and `--window W1`, `W2`, or `W3`. The
pipeline mapping is fixed:

| Pipeline | Meaning |
|---|---|
| `V0` | constant fill + masks |
| `V1` | median |
| `V5` | mean |
| `V9` | ExtraTrees |
| `V13` | MICE |

## 5. Stage S2 augmentation (TRAIN only)

Augmentation reads the full P1--P4 TRAIN sequence from its parent imputation
run. Validation and all TEST prefixes remain real, unmodified data.

```powershell
# Example: CQ/W1, median parent V1, CDSMOTE -> V2
python -X utf8 -m modal run .\modal_jobs\augmentation_app.py `
  --task CQ --release-id CQ_V2_2 --window W1 --phase P4 --parent-pipeline V1 --method CDSMOTE --seed 42

# Status check without writing any data
python -X utf8 -m modal run .\modal_jobs\augmentation_app.py `
  --mode status_all_windows --task CQ --balance-pipelines V2,V6,V10,V14 --seed 42
```

| Parent input | CDSMOTE | SASMOTE | RadiusSMOTE |
|---|---:|---:|---:|
| median `V1` | `V2` | `V3` | `V4` |
| mean `V5` | `V6` | `V7` | `V8` |
| ExtraTrees `V9` | `V10` | `V11` | `V12` |
| MICE `V13` | `V14` | `V15` | `V16` |

Valid methods are `CDSMOTE`, `SASMOTE`, and `RADIUS_SMOTE`.

## 6. Stage S3 models and sanity facts

Run a single reproducible cell directly:

```powershell
python -X utf8 -m modal run .\modal_jobs\model_app.py `
  --task CQ --window W1 --pipeline-id V0 --model-name RNN --seed 42 `
  --release-id CQ_V2_2

python -X utf8 -m modal run .\modal_jobs\model_sanity_app.py `
  --task CQ --window W1 --pipeline-id V0 --model-name RNN --seed 42 `
  --release-id CQ_V2_2
```

For LO, use `--release-id LO_V3_1`. The release specification, rather than a
caller-supplied directory or split string, determines the exact input paths.

The recommended launcher runs model then sanity for every planned cell and
records local logs. Start small; `grid` can be expensive.

```powershell
# Official one-cell pilot
.\modal_jobs\run_model_grid.ps1 -Task CQ -Mode pilot -Seeds 42

# Explicit one-window grid, one model, one seed
.\modal_jobs\run_model_grid.ps1 `
  -Task CQ -Mode grid -Windows W1 -Pipelines V0,V1,V5,V9,V13 `
  -Models RNN -Seeds 42 -ReleaseId CQ_V2_2
```

Default recurrent configuration uses L4 GPU, bf16 AMP, maximum 50 epochs,
early stopping, and seed 42. Valid model names are `RNN`, `LSTM`, `GRU`, and
`BILSTM`.

## 7. Outputs and verification

Artifacts are organized by immutable release:

```text
meta_release=imputation-v1/
├── L0_registry/  # input/split/schema/environment/run registries
├── L1_runs/      # immutable imputation, augmentation, model artifacts
├── L2_facts/     # metrics, sanity, calibration, drift, resource facts
└── L3_meta/      # later aggregated meta-dataset
```

Before comparing pipelines, verify all of the following from each manifest:

- matching task, `split_version`, `phase_version`, and label rule;
- `run_status: SUCCESS` and no remaining numeric nulls after imputation;
- augmentation has `validation_test_touched: false`;
- model predictions, probability matrices, confusion matrices, metrics and
  sanity facts exist for VALIDATION and TEST/P1--P4;
- compare predictive quality primarily with AccTEMPO, then Macro-F1 and
  calibration/resource facts.

Use the dedicated export jobs only after a complete experiment slice:

```powershell
python -X utf8 -m modal run .\modal_jobs\export_cq_rnn_facts.py
python -X utf8 -m modal run .\modal_jobs\export_lo_rnn_facts.py
```

## 8. Safe Git workflow

Commit source, contracts, version maps, and Markdown documentation. Do not
commit Modal downloads, parquet artifacts, logs, credentials, or runtime
paths.

```powershell
git add README.md CQ LO modal_jobs
git status
```

Review `git status` before every commit, especially after downloads or report
exports.

## 9. Data and code availability

**Source data.** The experiments use the MOOCCubeX dataset (Knowledge Engineering Group, Tsinghua University):

> Jifan Yu, Yuquan Wang, Qingyang Zhong, Gan Luo, Yiming Mao, Kai Sun, Wenzheng Feng, Wei Xu, Shulin Cao, Kaisheng Zeng, Zijun Yao, Lei Hou, Yankai Lin, Peng Li, Jie Zhou, Bin Xu, Juanzi Li, Jie Tang, and Maosong Sun. 2021. MOOCCubeX: A Large Knowledge-centered Repository for Adaptive Learning in MOOCs. In Proceedings of the 30th ACM International Conference on Information & Knowledge Management (CIKM '21), pages 4643–4652. https://doi.org/10.1145/3459637.3482010

The data are obtained from the repository of the dataset, https://github.com/THU-KEG/MOOCCubeX, which is released under GPL-3.0.
**The raw data and every table at the level of individual learners are not released again by this work**; readers obtain them from the source.

**Archive records.** The work is archived in two linked records: a code record (the source code of the tagged version) and a data record (the data release and the analysis tables). Their DOIs will be added here when they exist.

**Released tables.** The data release `CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r2` holds aggregated results of the model runs: metrics per run, phase and subgroup slice,
and the experiment configuration of each row. It holds no user, enrollment, course, offering, teacher or school identifier (see `release_review.md`, section 3).
The number of evaluated samples of each cell is published.

**Small class counts.** The public tables are the accepted tables without any masking. In `meta_dataset_seed_level.parquet`, 15,300 of the 73,440 rows have at least one class with one to nine evaluated samples (class 1 in 6,426 rows, class 2 in 10,710 rows, class 0 in none). These rows belong to subgroup slices and to validation slices; no row of the whole test slice is concerned. In these rows the per-class metrics of the small class (recall, precision, F1 and the other `c{k}_*` columns) rest on fewer than ten samples and should not be read on their own. Every row has at least 8,615 evaluated samples in total. The column `small_subgroup_flag` is true in the 11,628 rows in which a class has fewer than five evaluated samples.

The meta-dataset is one set with two parts, one for early course-quality prediction (CQ) and one for early learning-outcome prediction (LO). It is provided as two archives, `meta_dataset_r2_CQ.zip` and `meta_dataset_r2_LO.zip`, which are the assets attached to the release of the tagged version (they are not stored in the git history). Each archive holds the rows of one task of the two tables (`meta_dataset_seed_level.parquet`, 36,720 rows per task; `meta_dataset_seed_agg.parquet`, 12,240 rows per task), the fifteen part files of the seed-level table of the task, the column dictionary, the release manifest, the quality-check table `qa_outcomes_release_r2_v5.csv` and two tables of per-column statistics, with its own `README.md`, `PART_MANIFEST.json` and `SHA256SUMS.txt`. The data record also holds `results_r2.zip`, the analysis tables, with the two complete tables (73,440 and 24,480 rows).

`sha256sums.txt` of the release folder (inside `results_r2.zip`) lists 36 files: the two complete tables, the dictionary, the manifest, `RUN_LOG.md` and the 31 files of `seed_level_parts/`; it does not list the archives or the quality-check table. The checksums of the archives are in `SHA256SUMS_RECORD.txt` of the data record.

**Licences.** The code is licensed under the Apache License, Version 2.0 (`LICENSE`, `NOTICE`). The released tables follow the terms of the source data and are
released under `GPL-3.0-only` (`DATA-LICENSE.md`, full text in `licenses/GPL-3.0.txt`). Third-party components used by the code and their licences are listed in `THIRD_PARTY.md`.

**Checking the files.** `sha256sums.txt` lists the sha256 of each file of the release. `handoff_2026-12-06_tree_sha256.txt` and `handoff_2026-11-26_tree_sha256.txt` list the sha256 of the delivered packages
in this repository; `python run_negative_control_r2.py check` compares the tree with them (see `meta_analysis/README.md`).

**Citation.** See `CITATION.cff`. A persistent identifier of the release will be added here when it exists.
