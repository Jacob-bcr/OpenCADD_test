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
