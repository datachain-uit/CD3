# Release review of the repository branch `release-prep` (26/11/2026)

Scope: the tracked files of branch `release-prep` (base `acd11c1`, three commits added by this branch) and the tables of the meta-dataset release `CQ_LO_full_F1F2F3_seeds42_43_44_5subgroups_r2`. Nothing was deleted or rewritten; the branch is not merged and not tagged. The findings below are for the author to decide.

## 1. Machine paths, user name, keys and tokens in tracked files

Method: `git grep -I` on the tracked files of the branch. Counts are files, not lines.

| Pattern | Files | Where | Remark |
|---|---|---|---|
| Absolute Windows drive paths (`X:\` or `X:/` followed by a name) | 42 | `tools/` only (none in `docs/`, `meta_analysis/`, `checks/`, `tools/subgroups_phaseB/`, `tools/m15_3seed/` or `tools/mq08_dtype_finding/`): backup, upload and organisation scripts of 29/10–09/11/2026 (`tools/ops_20261109/` 5 files, about 25 `.ps1`/`.py` files of 29/10–05/11), `tools/vastai_audit_shared.py`, and three seed-43/44 M-18 builders (`tools/seed43_44_pipeline/m43_build_m18.py`, `m44_build_m18.py`, `m44_build_m18_repair.py`) | 63 lines in total. Scripts of phase B and C, and `tools/seed43_44_pipeline/tempo_paths.py`, read the work and repository roots from the environment variables `TEMPO_WORK_ROOT`, `TEMPO_REPO_ROOT` and `TEMPO_AUDIT44_ROOT`. |
| Local user name | 10 | `tools/backup_jobs_rclone_20261029.ps1`, `tools/backup_l0_modal_20261029.ps1`, `tools/check_cq_backup_duplicates_20261029.ps1`, `tools/organize_drive_remaining_20261029.ps1`, `tools/organize_drive_results_20261029.ps1`, `tools/upload_drive2_results_20261029.ps1`, `tools/verify_remove_partial_drive_copies_20261029.ps1`, `tools/ops_20261109/up_lo_parent.sh`, `up_lo_parent_w.sh`, `up_v8.sh` | The user name occurs in home-directory paths. Three scripts of `tools/ops_20261109/` also name the path of an SSH private-key file (the file itself is not in the repository). |
| Private keys, credentials files, `.env`, AWS configuration | 0 | none tracked | checked by file name and by content patterns (`AKIA…`, `ghp_…`, password, API key) |
| Salt values | 0 | none | the word *secret* appears in 13 files as the name of a Modal secret (`tempo-prediction-salt`), as a code comment or as a variable name; no salt value, 32-hex or longer, is assigned in any tracked file |
| Word *token* | 22 | model and feature code (tokenisation, token embeddings), registries | not credentials |
| E-mail address, GitHub user name | 0 | none | |

Not in the tracked tree but present in the working directory of the team (ignored by `.gitignore` or untracked): `.aws/`, `.codex/`, local result folders under `CQ/resuilt/` and `LO/resuilt/`, SSH-related scripts. They must stay untracked.

Recommended before publication (author to decide): remove or replace the home-directory paths and the key path in the ten files above; decide whether the old operational scripts (backup, Drive organisation, relay and launch scripts of October–November) belong in the public repository at all.

## 2. Files that carry team-internal text

`docs/` is tracked and public. It holds team reports and reply letters (`docs/12112026/`, `docs/13112026/`, `docs/20112026/`, `docs/21112026/`, and further folders on the base branch) written for the internal exchange with the writing side, with tables derived from the results. The author decides whether to keep, move or remove them. Deleting a file in a new commit does not remove it from the git history.

## 3. Learner-level data and identifiers in the meta-dataset tables

Read on `meta_dataset_seed_level.parquet`, `meta_dataset_seed_agg.parquet` and `meta_column_dictionary.csv` (roles: KEY 22, PROV 24, TARGET 168, X_STATE 98, X_VAL 75, X_CONTEXT 34, DIAG 36, DERIVED 25, QA 13, COST 12, UNASSIGNED 54):

- No column holds a user, enrollment, course, offering, teacher or school identifier. Columns whose names contain *enrollment* or *offering* (`tr_n_enrollments`, `ev_n_enrollments`, `tr_n_offerings`, `ev_n_offerings`) are counts of the evaluated cohort.
- Role KEY columns are experiment keys: task, window, pipeline, model, seed, split, phase, subgroup axis and value, and SHA-256 digests (`meta_obs_id`, `rec_group_id`, `run_id_after`, `run_group_id`, `run_id_before`) of experiment configurations. They are not derived from learner identifiers.
- Role PROV columns carry versions, objective definitions and backend names (for example `model_revision`, `execution_backend = vastai_portable_runner`); no host names, paths or tokens.
- The tables hold aggregated metrics per run, phase and subgroup. **Small class counts.** In `meta_dataset_seed_level.parquet`, 15,300 of the 73,440 rows have at least one class with one to nine evaluated samples (class 1 in 6,426 rows, class 2 in 10,710 rows, class 0 in none). These rows belong to subgroup slices and to validation slices; no row of the whole test slice is concerned. Every row has at least 8,615 evaluated samples in total. The column `small_subgroup_flag` is true in the 11,628 rows in which a class has fewer than five evaluated samples. The number of evaluated samples per cell (`n_eval_samples`) and the class supports are published in the tables. Decision of the author (06/12/2026): the counts are published without masking; the public tables are byte-identical to the accepted ones; the paragraph "Small class counts" of `README.md` (section 9) and `DATA-LICENSE.md` states this.

Not checked by this review: the per-sample prediction files (they carry salted hashes of enrollment identifiers and are not part of the release).

## 4. Source dataset and terms of use

The tracked tree contains the code that reads the source dataset and the registries that name it; the terms of use of the source dataset are not stored in the repository. The author needs to state the name, the licence and the conditions for derived data before the release is described as open data. The code team has not verified these terms.

## 5. Decisions left to the author

1. Licence of the code and of the data.
2. Date of the tag for the submitted version.
3. Whether a persistent identifier is obtained for the data.
4. What to do with `docs/` and with the old operational scripts of section 1.

## 6. What this branch adds

- Commit 1: `metamodel/` (0.3.1) and `tempo_fix/` (registry revision 2026-11-26b) from the delivered package, 120 files; the blobs equal the sha256 list `handoff_2026-11-26_tree_sha256.txt` (checked file by file); `.gitattributes` (`-text` for the two folders) keeps the bytes as delivered.
- Commit 2: `run_negative_control_r2.py`, `phaseC_frozen_configurations_r2.json`, `handoff_2026-11-26_tree_sha256.txt`, `checks/` (post hoc script and the reference tables of the writing side), `requirements-meta.txt`, `meta_analysis/README.md` (reproduction), `tools/mq08_dtype_finding/` (scripts of the 24/11/2026 dtype investigation) and `tools/m15_3seed/verify_m18_vs_facts_seed44.py` (per-cell check of the M-18 package).
- Not committed: the release tables and the results of the ten runs of phase C (see the release asset plan, `RELEASE_ASSETS_PLAN.md` at the repository root).

## 7. Update of 06/12/2026: review of every pushed commit (request of 05/12, A2)

Added lines of each commit, scanned for: absolute drive paths, home directories, the local user name, e-mail addresses, tokens and keys, private-key file paths, assigned salt values. The same patterns run on the tree before the clean-up of section 8 find 41 files with drive paths and 10 files with the home directory and user name, so the zero counts are not an artefact of the patterns (the key-file pattern did not match the older `ssh -i` lines; those files are listed in section 8).

| Commit | Branch | Added lines | Matches |
|---|---|---|---|
| `45294d5` | main | 314 | 0 |
| `9fc1fe5` | main | 13 | 0 |
| `b46ec9f` | release-prep | 27,831 | 0 |
| `f56bb82` | release-prep | 1,526 | 0 |
| `3174942` | release-prep | 52 | 0 |
| `48890d6` | release-prep | 23 | 0 |
| `67bccb2` | release-prep | 3,491 | 0 |
| `e21dfd0` | release-prep | 594 | 0 |
| `3165352` | release-prep | 1,253 | 0 |
| `f64cdd4` | release-prep | 421 | 0 |
| `ac520ed` | release-prep | 38 | 0 |
| `966283f` | release-prep | 7 | 0 |
| `d77ebba` | release-prep | 6,496 | 0 |
| `20b15a8` | release-prep | 2 | 0 |
| `554600b` | release-prep | 3 | 0 |

## 8. Update of 06/12/2026: clean-up of the public tree (E4) and venue neutrality (R1)

New commits only; nothing is rewritten, `main` is unchanged, the branch is not merged and not tagged. Files removed from this branch remain in the history and on `main`.

- Removed from the tree (commit `20b15a8`, 232 files): `docs/` (21 files); the shell, PowerShell and tmux configuration files of `tools/` and `tools/ops_20261109/` used for backup, storage organisation, relay and launch; and the Python scripts for clean-up, deployment, transfer, queueing and watching. All ten files named in section 1 are among the removed files, so no path had to be replaced in them.
- Kept on purpose: `tools/delivery_20261126/`, `tools/m15_3seed/`, `tools/mq08_dtype_finding/`, `tools/seed43_44_pipeline/`, `tools/subgroups_phaseB/` (reproduction and traceability), the `tools/vastai_*.sh` run entry points, and the runner `.py` files of `tools/ops_20261109/`. Some kept files mention names of removed scripts in comments or strings.
- Host addresses: `tools/seed43_44_pipeline/phaseB_orch.py` held the public addresses of rented machines; they are replaced by a placeholder (the file on `main` and in the history still holds them).
- `ssh` use: `cq_workers44.py`, `lo_workers44.py` and `tempo_paths.py` of `tools/seed43_44_pipeline/` run `ssh` between rented hosts; they name no key file of a person.
- Absolute drive paths: 41 files before, **14 files after** (14 lines), all under `tools/`: `audit_cq_label_view_consistency_20261031.py`, `audit_cq_primary_risk_set_v1.py`, `audit_lo_offering_bootstrap_grid_20261106.py`, `audit_lo_offering_bootstrap_pilot_20261106.py`, `audit_r21_s2_ledger_inventory_20261031.py`, `build_cq_patchtst_v0_current_r21_report.py`, `export_lo_s2_sampling_20261106.py`, `export_lo_split_evidence_20261106.py`, `generate_split_v22_overall_closure_report.py`, `inspect_c_storage_20261031.py`, `seed43_44_pipeline/m43_build_m18.py`, `m44_build_m18.py`, `m44_build_m18_repair.py`, `stage_r21_evidence_20261031.py`. No remaining file holds a home directory or the local user name.
- `tempo_fix/` replaced by the hand-over of 05/12 (commit `d77ebba`): 125 files, blobs equal to the delivered sha256 list; 48 tests pass.
- `tests/` (without `test_dedup_zstd_store.py`, whose library is not installed on the machine used) gives the same result before and after the clean-up: 92 passed, 3 failed, 16 errors, 1 skipped.

## 9. Update of 06/12/2026 (later the same day): the same clean-up applied to `main`

At the request of the code team, the two clean-up commits of section 8 were applied to `main` as new commits (`97ab16e`, `8f47518`; the same 232 files removed, the same placeholder in `phaseB_orch.py`). Sections 7 and 8 say that `main` is unchanged: that was true when they were written. `main` was not merged with `release-prep`, was not tagged and its history is not rewritten, so the removed files and host addresses remain readable in older commits.

On the tree of `main` after the commits: absolute drive paths 14 files (41 before), home directories 0, local user name 0, host addresses 0, venue scan 0 lines.

## 10. Update of 06/12/2026: licences, citation and release preparation (stage A)

Decisions of the author of 06/12/2026, as recorded here:

| Item | Decision |
|---|---|
| Licence of the code | Apache-2.0 (`LICENSE`, `NOTICE`) |
| Source data terms | the licence of the source-data repository: GPL-3.0 (verified on its GitHub page) |
| Licence of the released tables | the terms of the source data: GPL-3.0 (`DATA-LICENSE.md`, `licenses/GPL-3.0.txt`) |
| Merge of pull request 1 | ordinary merge commit (no squash, no rebase) |
| Release assets | option 1 of `RELEASE_ASSETS_PLAN.md` |
| Persistent identifier | needed; created on Zenodo in the author's account |
| Tag | December 2026; the author gives the date and the name |

Files added in stage A: `LICENSE`, `NOTICE`, `DATA-LICENSE.md`, `licenses/GPL-3.0.txt`, `THIRD_PARTY.md`, `CITATION.cff` and the section "Data and code availability" of `README.md`. `.gitattributes` keeps the bytes of `LICENSE` and `licenses/` as delivered.

Open points, left blank on purpose: the copyright line of `NOTICE`, the title, the author list and ORCIDs and the version of `CITATION.cff`, the SPDX identifier `GPL-3.0-only` of the tables, the name and date of the tag, and whether the results of the phase C runs and further packages go into the Release. Nothing is merged, tagged or released; no record is published.

The text files of the planned assets were scanned for storage identifiers and links, machine paths, e-mail addresses, the user name and venue names. `meta_release_manifest.json` holds 101 absolute machine paths in the `path` field of its `inputs_sha256` entries; the sha256 of each input is a separate field. For the release, those paths are replaced by `<local-root>/...`, which changes the sha256 of the manifest and of `sha256sums.txt` (the sha256 of both parquet tables is unchanged); the values in section "Release assets" of `RELEASE_ASSETS_PLAN.md` are those of the files as accepted.

Added lines of the four commits of 06/12/2026 (`0d23238`, `e46a570`, `80774f0`, `2ab0a3e`) were scanned with the same patterns as in section 7: absolute drive paths, home directories, user name, e-mail addresses, tokens and keys, key-file paths, salt values: no match. On the tree of `release-prep` after them: venue terms 0 lines, storage root identifier 0 files, drive links 0 files.

## 11. Update of 06/12/2026: result of check 52 and supplements (stage A)

Decisions of the author recorded here: copyright line `Copyright 2026 Thu Nguyen`; ORCID 0000-0002-0571-2117; tag `v1.0.0-rc.1` (pre-release), `v1.0.0` when accepted; licence of the tables `GPL-3.0-only`; two archive records (software, Apache-2.0; dataset, GPL-3.0-only) linked to each other; extra assets only in the dataset record; small counts not masked (section 3); the manifest with the 101 machine paths replaced and its `sha256sums.txt` replace the accepted ones (sha256 of the manifest `aeb81746...c4f151d`, of `sha256sums.txt` `3c862bb7...5952a68`).

Handling of the points of check 52:

| Point | Handling |
|---|---|
| S1 | The sentence on the smallest subgroup cells is replaced by the paragraph "Small class counts" in `README.md` section 9, section 3 of this file and the description of the archive records. |
| S2 | The release notes and `ASSETS_CHECKLIST.md` state that `sha256sums.txt` lists 36 files, of which four are among the six Release assets. |
| S3 | "five subgroup axes" reads "five subgroup slices" in the release notes. |
| S4 | The scan scripts contain the venue names they search for; they stay in the working folder and are not in the repository or the assets. |
| S5 | `THIRD_PARTY.md` states, for each package, the file of the installed package from which the licence was read. |
| S6 | The count "50 passed" in the pull-request description is that of the 06/12 handoff (`tempo_fix/tests`); it is updated when stage B runs the tests. |
| S7 | The next delivery of this file is taken from the head of the branch. |
| S8 | The full citation of the source-data paper, with the proceedings name, is in `README.md` section 9 and in the description of the archive records. |

Venue scan: the only line that matches the venue pattern in the tree is the full citation of the source-data paper in `README.md` (section 9), an exception the author accepted; any other match is a defect.

Not in the repository or the records: the code that generated the charts and tables of the report, and the writer-side scripts of the labelled analyses.

## 12. Update after check 53: archives per task, data record layout, staging check

Decisions of the author recorded here: the meta-dataset is released as two archives, `meta_dataset_r2_CQ.zip` and `meta_dataset_r2_LO.zip` (rows of one task of the two accepted tables, selected by the column `task`; no value recomputed), which replace the six loose Release assets; the data record holds eight files (five documents, `results_r2.zip`, the two archives) under one DOI; the scripts of two delivered packages live in this repository (`tools/delivery_20261126/static_layout_radius_b34/`, `tools/delivery_20261206/c2_catalog_coverage_label_linkage/export_c2.py`), not in the data record; affiliations of the creator and three keywords are added to the record metadata; the files of both records are checked on a draft Release of this repository before they go to the archive service.

The split is built and checked by `tools/delivery_20261208/split_meta_dataset_by_task/` (checks V1 to V7: row and column counts, names and types, cell-by-cell equality of the concatenated parts with the accepted tables, bitwise for floats, the 30 part files, the copied files, the statistics files of the writing side). Scans of the record, of the content of the two archives and of this tree: zero matches except the full citation of the source-data paper.

`THIRD_PARTY.md` describes the translation step of the comment-sentiment file as machine translation without naming a tool (point C7): the tool could not be established from any archived record.
