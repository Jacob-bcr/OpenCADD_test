## [0.0.5] — 2026-12-31

### Fixed
- **Revert pixi Python pin to `>=3.10,<3.13`.** The strict `python = "3.12.*"`
  introduced in 0.0.3 was meant to satisfy `salpa validate`'s E8 warning
  about bocoflow_core requiring 3.12, but on Windows it apparently
  prevented the env from resolving cleanly, which cascaded into
  "package 'chembl-target' is not installed" at run time. The looser
  range matches the restored v3 snapshot, which installs and runs
  without this issue. The E8 warning stays, but it's a theoretical
  failure (a Python *other than* 3.12 can't import bocoflow_core)
  rather than an actual one — pixi resolves to 3.12 inside the range.

## [0.0.4] — 2026-12-31

### Fixed
- **`repository` points at this fork, not upstream.** `package.toml`
  previously declared `repository = "https://github.com/BoundaryComputing/salpa-hub"`,
  which is the canonical upstream. The Salpa app may use that URL to
  validate the installed source; a mismatch between the files on disk
  and the declared canonical repo plausibly explains the
  `package 'chembl-target' is not installed` error from 0.0.3. Updated
  to `https://github.com/Jacob-bcr/OpenCADD_test`.

## [0.0.3] — 2026-12-31

### Fixed
- **Dependencies now visible to the Salpa app.** Each node's
  `meta.toml` declared its Python dependencies under
  `[package.dependencies]`, but the Salpa app only reads the top-level
  `[dependencies]` table. The tables are renamed so the app actually
  sees `chembl-webresource-client`, `pandas`, `rdkit` and `pillow` on
  the nodes that need them. This resolves the "package 'chembl-target'
  is not installed" error from 0.0.2.
- **Python pinned to `3.12.*`** in `pixi.toml`. The previous range
  `>=3.10,<3.13` could resolve to a Python where `bocoflow_core` is not
  importable, failing every node at import.

## [0.0.2] — 2026-12-31

### Fixed
- **Python indentation restored.** The 0.0.1 publish collapsed every
  multi-space run to a single space while scrubbing version suffixes,
  which flattened every `.py` file to one indent level and made every
  module unimportable. Files are restored from the last known-good
  commit and the version-scrub rewritten to only touch non-leading
  whitespace.
- **Bioactivity pagination no longer truncates on a short page.**
  `fetch_bioactivities` previously treated any ChEMBL page shorter than
  the requested `page_size` as end-of-data, which caused silent early
  exit when the upstream proxy returned a truncated response. The loop
  now advances by the number of rows actually received and stops only
  on an empty page or when `offset >= total`.

### Added
- **Resumable SMILES fetch in `chembl_compounds_merge`.** Successful
  batches are appended to `smiles_cache.csv` in the case folder as they
  arrive. A later run with the same working path loads the cache,
  skips already-fetched `molecule_chembl_id`s, and only queries the
  remainder — so a ChEMBL outage mid-run no longer forces a full
  re-fetch.

## [0.0.1] — 2026-12-31

Initial versionless baseline of the T001 OpenCADD Salpa port. Prior
version history was collapsed; see git log for the per-change record.
