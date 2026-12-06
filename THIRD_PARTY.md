# Third-party components

The code of this repository is licensed under the Apache License, Version 2.0 (`LICENSE`). That licence applies to the files written for this project only. This document lists what the code depends on or refers to, with the licence of each item as read from its own metadata or model card on 2026-12-06. None of these items is included in the repository.

## 1. Code directories: is any file copied or adapted from another project?

**How this was checked.** A static search of the tracked files for notices and provenance markers (copyright lines, SPDX identifiers, licence names, "adapted from", "copied from", "ported from", "derived from" with a source, repository and model-hub addresses, paper addresses), and a reading of the header of each module that implements a published method. It is not a similarity search against external code bases. No tracked file carries a copyright notice or licence name of another project. The findings per directory:

| Directory | Finding |
|---|---|
| `CQ/`, `LO/` | Label, feature, split, view and audit builders and the registries of the two tasks. No marker of external code. `CQ/model/*/config.py` and `LO/model/*/config.py` name pretrained models (section 3). |
| `tools/` | Operational, audit and delivery scripts. No marker of external code. `tools/m15_3seed/md_to_docx_m4.js` uses the npm package `docx` (MIT), which is not included. Two `.patch` files are differences against this repository's own `metamodel/`. |
| `modal_jobs/` | Entry points of the training jobs. They install the MOMENT library from its public repository at a fixed commit (section 3); no copied code. |
| `model/` | Recurrent models and a channel-independent PatchTST classifier, written for this project; the PatchTST module follows the published channel-independent contract (Nie et al., 2023) and says so in its text. No marker of copied code. A wrapper for MOMENT calls the MOMENT library (section 3). |
| `f3_mantis/` | Package written by the writing side of this project (its header says so) and integrated into the repository by the code team. It calls the `mantis-tsfm` library and loads the pretrained MantisV2 weights (section 3). No marker of copied code. |
| `imputation_core/`, `tempo_core/`, `metrics_core/`, `release_core/` | In-house code built on scikit-learn, NumPy, pandas, SciPy and PyArrow (section 2). No marker of external code. |
| `augmentation_core/` | In-house implementations of CD-SMOTE, Radius-SMOTE and a scalable multiclass SASMOTE. The SASMOTE module states that it implements the two defining operations of Kosolwattana et al. (2023) (visible-neighbour selection and random-forest self-inspection) and applies them one-vs-rest. No marker of copied code. |
| `metamodel/`, `tempo_fix/`, `checks/` | Packages written by the writing side of this project and committed unchanged from the delivered packages (the sha256 lists at the repository root). No notice of another project. |
| `tests/` | Tests of the code of this repository. No marker of external code. |

No file is excluded from the Apache-2.0 licence on the ground of foreign origin. If a file is later found to originate elsewhere, it is to be listed here with its source and original licence and its original notice kept.

## 2. Direct dependencies named in the requirements files

Sources: `imputation_core/requirements.txt`, `metamodel/requirements.txt`, `metrics_core/requirements.txt`. "Version of record" is the version in `requirements-meta.txt` (environment of record of the meta-level analysis). The licence is read from the metadata of the installed package when the installed version is the version of record; otherwise from the PyPI metadata of the version of record, as marked.

| Package | Required as | Version of record | Installed here | Licence | Source of the licence |
|---|---|---|---|---|---|
| `numpy` | imputation_core:>=1.26;metamodel:>=1.26;metrics_core:>=1.26 | 2.5.4 | 2.4.2 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | PyPI metadata of version 2.5.4 (installed 2.4.2 differs; its METADATA says: BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0) |
| `pandas` | imputation_core:>=2.2;metamodel:>=2.1 | 3.1.0 | 3.0.0 | BSD-3-Clause | PyPI metadata of version 3.1.0 (installed 3.0.0 differs; its METADATA says: BSD License) |
| `pyarrow` | imputation_core:>=16;metamodel:>=14 | 26.0.0 | 25.0.1 | Apache-2.0 | PyPI metadata of version 26.0.0 (installed 25.0.1 differs; its METADATA says: Apache-2.0) |
| `scikit-learn` | imputation_core:>=1.5;metamodel:>=1.3;metrics_core:>=1.5 | 1.9.1 | 1.8.0 | BSD-3-Clause | PyPI metadata of version 1.9.1 (installed 1.8.0 differs; its METADATA says: BSD-3-Clause) |
| `scipy` | metamodel:>=1.11 | 1.18.1 | 1.17.1 | BSD License | PyPI metadata of version 1.18.1 (installed 1.17.1 differs; its METADATA says: BSD License) |
| `joblib` | imputation_core:>=1.4 | 1.6.0 | 1.5.3 | BSD-3-Clause | PyPI metadata of version 1.6.0 (installed 1.5.3 differs; its METADATA says: BSD-3-Clause) |
| `pyyaml` | metamodel:>=6.0 | 6.0.3 | 6.0.3 | MIT | installed package: PyYAML-6.0.3.dist-info/METADATA, field License |
| `lightgbm` | metamodel:>=4.0 | 4.7.0 | 4.7.0 | MIT | installed package: lightgbm-4.7.0.dist-info/METADATA, field License-Expression |
| `optuna` | metamodel:>=3.4 | 5.0.0 | 5.0.0 | MIT License | installed package: optuna-5.0.0.dist-info/METADATA, Classifier lines "License ::" |
| `pytest` | metamodel:>=7 | 9.2.0 | 9.1.1 | MIT | PyPI metadata of version 9.2.0 (installed 9.1.1 differs; its METADATA says: MIT) |

Container images of the Modal jobs and the environment of record also use the packages below (not named in the requirements files):

| Package | Required as | Version of record | Installed here | Licence | Source of the licence |
|---|---|---|---|---|---|
| `torch` | also in the environment of record | 2.14.1+cpu | 2.11.0 | BSD-3-Clause | installed package: torch-2.11.0.dist-info/METADATA, field License (version 2.11.0; the PyPI metadata of the version of record could not be read) |
| `transformers` | runtime image: | - | not installed | Apache 2.0 License | PyPI metadata of version 5.26.0 |
| `huggingface-hub` | runtime image: | - | not installed | Apache-2.0 | PyPI metadata of version 2.6.0 |
| `nvidia-ml-py` | runtime image: | - | not installed | BSD | PyPI metadata of version 13.615.71 |
| `modal` | runtime image: | - | 1.5.5 | Apache-2.0 | installed package: modal-1.5.5.dist-info/METADATA, field License-Expression |

`requirements-meta.txt` lists the other packages of the environment of record (36 lines); their licences are not reproduced here.

## 3. Models and libraries loaded at run time (not in the repository)

| Item | Pinned in the code | Licence | How read |
|---|---|---|---|
| MantisV2 pretrained weights, `paris-noah/MantisV2` | revision `8f6ca35c…` | Apache-2.0 | model card at the pinned revision (Hugging Face API) |
| MOMENT-1-small weights, `AutonLab/MOMENT-1-small` | revision `43ee05b` | MIT | model card at the pinned revision |
| MOMENT-1-base weights, `AutonLab/MOMENT-1-base` | revision `b0ae575` | MIT | model card at the pinned revision |
| MOMENT library (`momentfm`), installed from `moment-timeseries-foundation-model/moment` | commit `38f7310a…` | MIT (Copyright 2024 Auton Lab, Carnegie Mellon University) | `LICENSE` file at the pinned commit |
| `mantis-tsfm` library | version 1.1.0 | Apache-2.0 | PyPI metadata of the version |
| Sentiment model `cardiffnlp/twitter-roberta-base-sentiment` (scored the comments; see the paragraph below) | revision not recorded; the model has had no commit since 2023-01-20 (head `daefdd1f…`) | **not stated**: the model card has no licence field, its text has no licence statement and the repository has no licence file | model card, metadata and file list read on 2026-12-06 at `https://huggingface.co/cardiffnlp/twitter-roberta-base-sentiment` |
| `googletrans` (Python library that translated the comments; see the paragraph below) | version not recorded | MIT (PyPI classifier of the project; latest release 4.0.2) | PyPI metadata read on 2026-12-06; the library is an unofficial client of the Google Translate web service (its own summary) |

The weights are downloaded by the jobs from the model hub; they are not stored here.

**Comment-sentiment file.** One feature table (`comment_phase_features`) was built from a file of scores of the comments of the source data. The file was produced by another party and reused by the code team, so the repository holds no script, log, date or name of the person who ran it. As stated by the code team (a statement passed on, not a record of a run): the comments were translated to English with the Python library `googletrans`, and the translated text was scored with the model `cardiffnlp/twitter-roberta-base-sentiment` (three scores: negative, neutral, positive). The script that produced the file, its date and the versions of the library and of the model are not recorded. The file is not in the repository and is not part of the release. The features that come from it are the eleven columns `avg_positive_score`, `avg_negative_score`, `avg_neutral_score`, `positive_score_std`, `negative_score_std`, `neutral_score_std`, `positive_comment_count`, `neutral_comment_count`, `negative_comment_count`, `positive_comment_ratio` and `negative_comment_ratio`, and, through the translated text, `avg_comment_length_chars`, `min_comment_length_chars`, `max_comment_length_chars` and `comment_length_std_chars`; they are model inputs in the six model families of both tasks.

## 4. Source dataset

The raw data come from the MOOCCubeX repository (Knowledge Engineering Group, Tsinghua University), released under GPL-3.0 (see `DATA-LICENSE.md` and the section "Data and code availability" of `README.md`). The raw data and learner-level tables are not part of this repository or of the release.
