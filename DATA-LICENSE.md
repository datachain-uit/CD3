# Licence of the released data tables

Copyright 2026 Thu Nguyen

The tables released with this work are derived from the source dataset MOOCCubeX (see the section "Data and code availability" of `README.md`).
The repository of the source dataset is released under the GNU General Public License v3.0 (SPDX identifier `GPL-3.0`, as shown on its GitHub page).
The released tables are therefore released under the same licence:

- Licence: GNU General Public License, version 3 only, SPDX identifier `GPL-3.0-only`.
- Full text: `licenses/GPL-3.0.txt`.

## Files covered

The data archive record holds eight files; the folders under `results/` hold 609 files.

| Content | Files |
|---|---|
| Documents | `README_DATA.md`, `DATA-LICENSE.md`, `GPL-3.0.txt`, `SHA256SUMS_RECORD.txt`, `CHANGES_FROM_ACCEPTED.json` |
| Meta-dataset, one archive per task | `meta_dataset_r2_CQ.zip`, `meta_dataset_r2_LO.zip`: the rows of one task of `meta_dataset_seed_level.parquet` (36,720 rows) and `meta_dataset_seed_agg.parquet` (12,240 rows), the fifteen part files of the seed-level table, the column dictionary, the release manifest, the quality-check table and two tables of per-column statistics |
| Analysis tables | `results_r2.zip`: the folder `results/` with the two complete meta-dataset tables (73,440 and 24,480 rows), the column dictionary, the manifest, `sha256sums.txt`, `RUN_LOG.md`, the 30 parts of the seed-level table, the results of the ten runs of the meta-level analysis, the negative-control re-runs, the per-class and slice tables of three seeds, the static-layout tables, the tables of correlation with the label by phase and the quality-check table; no script |

## Small class counts

**Small class counts.** The public tables are the accepted tables without any masking. In `meta_dataset_seed_level.parquet`, 15,300 of the 73,440 rows have at least one class with one to nine evaluated samples (class 1 in 6,426 rows, class 2 in 10,710 rows, class 0 in none). These rows belong to subgroup slices and to validation slices; no row of the whole test slice is concerned. In these rows the per-class metrics of the small class (recall, precision, F1 and the other `c{k}_*` columns) rest on fewer than ten samples and should not be read on their own. Every row has at least 8,615 evaluated samples in total. The column `small_subgroup_flag` is true in the 11,628 rows in which a class has fewer than five evaluated samples.

## Scope

This licence applies to the files of the data archive record only. It does not apply to the code of this repository, which is licensed under the Apache License,
Version 2.0 (`LICENSE`). The raw source data and every table at the level of individual learners are not part of the release.

The three course-level tables that the processing and label scripts read (`course.csv`, `course_limit.csv` and `course_ScoreStruct.csv`) were prepared by the research team in an earlier study (TEMPO-DQ) and are reused. They are not redistributed with this repository or with the data record.
