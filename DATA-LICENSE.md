# Licence of the released data tables

Copyright 2026 Thu Nguyen

The tables released with this work are derived from the source dataset MOOCCubeX (see the section "Data and code availability" of `README.md`).
The repository of the source dataset is released under the GNU General Public License v3.0 (SPDX identifier `GPL-3.0`, as shown on its GitHub page).
The released tables are therefore released under the same licence:

- Licence: GNU General Public License, version 3 only, SPDX identifier `GPL-3.0-only`.
- Full text: `licenses/GPL-3.0.txt`.

## Files covered

The data archive record holds the following content; the six files marked (R) are also attached to the Release of the tagged version.

| Content | Files |
|---|---|
| Release tables (R) | `meta_dataset_seed_level.parquet` (73,440 rows), `meta_dataset_seed_agg.parquet` (24,480 rows) |
| Release documents (R) | `meta_column_dictionary.csv`, `meta_release_manifest.json`, `sha256sums.txt`, `qa_outcomes_release_r2_v5.csv` |
| Files of the release folder not attached to the Release | `RUN_LOG.md` and the folder `seed_level_parts/` (30 parts of the seed-level table and `parts_manifest.json`) |
| Results of the ten runs of the meta-level analysis, the negative-control re-runs, the per-class and slice tables of three seeds, the static-layout table, the tables of correlation with the label by phase, and the analysis tables of the study | folders under `results/` of the data record |

## Small class counts

**Small class counts.** The public tables are the accepted tables without any masking. In `meta_dataset_seed_level.parquet`, 15,300 of the 73,440 rows have at least one class with one to nine evaluated samples (class 1 in 6,426 rows, class 2 in 10,710 rows, class 0 in none). These rows belong to subgroup slices and to validation slices; no row of the whole test slice is concerned. In these rows the per-class metrics of the small class (recall, precision, F1 and the other `c{k}_*` columns) rest on fewer than ten samples and should not be read on their own. Every row has at least 8,615 evaluated samples in total. The column `small_subgroup_flag` is true in the 11,628 rows in which a class has fewer than five evaluated samples.

## Scope

This licence applies to the files of the data archive record only. It does not apply to the code of this repository, which is licensed under the Apache License,
Version 2.0 (`LICENSE`). The raw source data and every table at the level of individual learners are not part of the release.
