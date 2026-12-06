# Licence of the released data tables

The tables released with this work are derived from the source dataset MOOCCubeX (see the section "Data and code availability" of `README.md`).
The repository of the source dataset is released under the GNU General Public License v3.0 (SPDX identifier `GPL-3.0`, as shown on its GitHub page).
The released tables are therefore released under the same licence:

- Licence: GNU General Public License, version 3 only, SPDX identifier `GPL-3.0-only` [AUTHOR TO CONFIRM the identifier].
- Full text: `licenses/GPL-3.0.txt`.

## Files covered

| File | Content |
|---|---|
| `meta_dataset_seed_level.parquet` | meta-dataset, one row per run, phase and subgroup slice (73,440 rows) |
| `meta_dataset_seed_agg.parquet` | meta-dataset aggregated over seeds (24,480 rows) |
| `meta_column_dictionary.csv` | dictionary of the columns of the two tables |
| `meta_release_manifest.json` | manifest of the release (inputs with their sha256) |
| `sha256sums.txt` | sha256 of the files of the release |
| `qa_outcomes_release_r2_v5.csv` | results of the quality checks of the release (version 5) |

The files are attached to the release of the tag; they are not stored in the git history.

## Scope

This licence applies to the files listed above only. It does not apply to the code of this repository, which is licensed under the Apache License,
Version 2.0 (`LICENSE`). The raw source data and every table at the level of individual learners are not part of the release.
