# Split of the meta-dataset into two per-task archives

- `build_parts.py <release_dir> <colstats_dir> <out_dir> <qa_outcomes_csv>`: builds `meta_dataset_r2_CQ.zip` and `meta_dataset_r2_LO.zip` (rows of one task of the two accepted tables, the 15 seed-level part files of the task, copies of three files, two per-column statistics tables of the writing side, `PART_MANIFEST.json`, `README.md`, `SHA256SUMS.txt`). No value is recomputed.
- `verify_parts.py <release_dir> <archives_dir> <colstats_dir> [--tmp <dir>]`: checks V1 to V7 (row and column counts; names, order and types; concatenation of the two parts equals the accepted tables cell by cell, bitwise for floats; the 30 part files against the accepted sha256 list; copied files; the four statistics files against the sha256 list of the writer package). Exit code 0 if all pass.
- Both read nothing from the machine except the folders given as arguments.
