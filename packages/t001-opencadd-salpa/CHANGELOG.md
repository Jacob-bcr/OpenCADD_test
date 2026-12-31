## [0.0.6] — 2026-12-31

### Removed
- **`packages/t001-opencadd-salpa-v3/`** and its registry/workflow
  entries. The snapshot was restored in 871db0e to A/B-compare against
  the current package while chasing the "chembl-target not installed"
  error. That error turned out to be stale Salpa desktop-app state
  from an earlier broken install — closing and re-opening the app
  cleared it on 0.0.5, no code change required. The v3 snapshot is no
  longer needed; git history still has it at tag-free commit 871db0e.

## [0.0.5] — 2026-12-31

### Note
- The pixi Python pin was reverted from `"3.12.*"` back to
  `">=3.10,<3.13"` here, but in hindsight that was not the fix — the
  user had been running against stale Salpa-app state the whole time.
  A full app close + reopen cleared the "chembl-target not installed"
  error. The looser pin is kept because it matches the salpa-validate
  guidance less strictly and the stricter one wasn't buying anything
  real.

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
