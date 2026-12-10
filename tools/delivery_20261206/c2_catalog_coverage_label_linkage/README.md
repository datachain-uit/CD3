# C2: catalogue coverage and label linkage by phase

`export_c2.py` builds the tables of the package `c2_catalog_coverage_label_linkage_20261206` (correlation of the catalogue-coverage features with the label, by slice and phase) from the QA tables of the release. It is the version with machine paths replaced: the input folder is read from `TEMPO_WORK_ROOT` (it holds `qa4/` and `b2v3/`) and the output folder from `TEMPO_OUT_DIR`. The tables produced by the delivered run are in the data record, folder `results/GD6_delivery_receipts_and_checks_20261206/team/c2_catalog_coverage_label_linkage_20261206/`.

| Script | sha256 |
|---|---|
| `export_c2.py` (this version) | `b1a2df989e5f072d4e4fe7c9171e9f49f3bf290e2f4f5451e07da531796d91b6` |
| `export_c2.py` as delivered, before the machine paths were replaced | `5df221f3b01de5af5b24755ad727b9cd21d368cdc59b1d3eb14b4b2286812f0c` |
