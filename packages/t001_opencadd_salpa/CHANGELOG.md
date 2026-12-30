## [1.0.0] — 2026-12-30

Initial release. Three-node Salpa/BoCoFlow port of TeachOpenCADD Talktorial T001
(ChEMBL compound-activity data acquisition).

### Added
- `chembl_target` — look up a ChEMBL target by UniProt accession; writes
  `target_info.csv` and passes the first SINGLE PROTEIN hit downstream.
  Default UniProt ID P00533 (human EGFR).
- `chembl_bioactivities` — query ChEMBL for IC50 bioactivities of the target,
  filter to the chosen units (default nM) and binding assays, dedupe by
  molecule and write `bioactivities.csv`. Optional *Use frozen dataset* mode
  reads a bundled CSV/CSV.zip instead, matching the talktorial's "Freeze to
  ChEMBL 27" step.
- `chembl_compounds_merge` — fetch canonical SMILES for every molecule, merge
  with the bioactivities, compute pIC50 (= 9 − log₁₀(IC50 [nM])), write the
  final compounds CSV and render the top-N compounds by pIC50 as a grid PNG
  via RDKit.
- `workflows/t001-opencadd-pipeline.json` — bundled three-node pipeline;
  running it against the default (P00533) reproduces the talktorial's EGFR
  compound list.
- `workflows/t001-opencadd-pipeline.md` — walkthrough with inputs, outputs
  and interpretation per step.
- `tests/` — core-logic tests per node plus one package-level test.

### Design notes
- The KNIME workflow uses ~30 nodes for the same recipe; this package condenses
  it to 3 by merging per-API-call cleanup (Column Filter / Rename / Resorter /
  Row Filter / Math Formula etc.) into each node's `core.py`.
- Each node's `core.py` has no bocoflow import, so it is unit-testable without
  the runtime.
