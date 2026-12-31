## [0.0.12] — 2026-12-31

### Changed
- **Delete `bioactivities_raw_cache.csv` on a successful run.** The raw
  cache is a resume aid, not a durable output; keeping it around after a
  clean finish just clutters `working_path`. `node.py` now removes it
  right after `bioactivities.csv` is written (frozen-data runs are
  unaffected — they never create the cache).

## [0.0.11] — 2026-12-31

### Changed
- **`fetch_bioactivities`: fresh queryset per chunk + on-disk resume.**
  Two independent fixes in `chembl_bioactivities/core.py`:
  1. Each chunk now rebuilds its own `QuerySet` via `_make_qs()` and
     slices it once (`qs_fresh[offset:offset+page_size]`). That slice is
     the queryset's *first* slice, so `set_page_size(100)` is honoured
     and the client fetches 100 rows per HTTP call instead of falling
     back to its ~20-row default on subsequent slices. Expected wall
     time for a ~177k-row EGFR fetch: ~5× faster than 0.0.10.
  2. Every successful chunk is appended to a raw-rows CSV at
     `working_path/bioactivities_raw_cache.csv`. On re-run, that cache
     is loaded first and the live fetch resumes at `len(cached)` — so a
     retry-exhausted or user-cancelled fetch picks up where it left off
     instead of starting over.

### Added
- `fetch_bioactivities(..., cache_path=..., on_resume=...)` parameters.
  `node.py` wires `cache_path` to the per-job working path and emits a
  stream_log line via `_on_resume` when cached rows are picked up.

## [0.0.10] — 2026-12-31

### Fixed
- **Retry on HTTP 500 from ChEMBL.** The `retry_transient` helper in
  `net_utils.py` only classified 502/503/504 as transient. A real
  response from EBI under load returns a 500 with an HTML error page
  ("There was a technical error / currently unavailable"), raised by
  `chembl_webresource_client` as `HttpApplicationError`. That wasn't in
  our retryable set, so the fetch died on the first 500 instead of
  backing off and retrying.
  - Added `HttpApplicationError` to the typed retry list.
  - Added `"status 500"`, `"Error: 500"`, `"technical error"`, and
    `"currently unavailable"` to the string-match fallback so the EBI
    HTML error page is recognized even if the typed import isn't
    available.
- Same fix applied in all three nodes (`net_utils.py` is copied into
  each node directory).

## [0.0.9] — 2026-12-31

### Changed
- **`DEFAULT_PAGE_SIZE` 500 → 100.** User testing against EGFR (~177k
  rows) showed that `qs.set_page_size(500)` only takes effect on the
  *first* slice — `chembl_webresource_client` ignores it on subsequent
  `qs[a:b]` calls and drops back to its default ~20 rows per internal
  HTTP call, no matter what slice width we ask for. So a bigger
  `page_size` only grows the first-call payload (and its 504 risk)
  without helping the long tail of the fetch. 100 keeps the first
  slice small and behaves the same as 500 everywhere after.

### Known limitation
- A proper end-to-end speed-up for very large targets needs us to
  bypass the client's sliced access entirely and paginate by calling
  `activity.json?limit=1000&offset=…` directly. Not done here; see the
  updated docstring in `core.fetch_bioactivities`.

## [0.0.8] — 2026-12-31

### Fixed
- **Revert from direct-iteration back to chunked slicing with per-chunk
  retry.** The 0.0.7 approach wrapped the entire stream in one
  `retry_transient` block, so a mid-run 504 wasted every row collected
  so far. On a 177k-row EGFR fetch this surfaced as "5 minutes in, first
  504, zero data retained". Restoring the slicing loop means a transient
  5xx only costs the current chunk.

### Changed
- **`DEFAULT_PAGE_SIZE` 1000 → 500.** ChEMBL's 1000-row ceiling turned
  out to be too aggressive for the first call on large targets (first
  call at `offset=0, limit=1000` was 504-ing on EGFR). 500 is a middle
  ground: still ~25× fewer round-trips than the pre-set_page_size
  default, but small enough that the server tends to answer inside
  gateway-timeout limits.
- Kept `qs.set_page_size(page_size)` from 0.0.7 so each of our slices
  matches one HTTP call — that's where the actual speed-up came from.

## [0.0.7] — 2026-12-31

### Changed
- **`fetch_bioactivities` speed-up.** Two changes aimed at the slow 20-rows-
  at-a-time behaviour observed when streaming large result sets from ChEMBL:
  1. Call `qs.set_page_size(page_size)` on the queryset so each internal
     API round-trip pulls the full batch instead of the client's default
     ~20 rows.
  2. Iterate the queryset directly (`for rec in qs: ...`) instead of
     slicing it per chunk — the slicing pattern was fighting the client's
     internal pager and returning truncated pages after the first slice.
- **`DEFAULT_PAGE_SIZE` raised 100 → 1000** (ChEMBL's hard cap). Progress
  is now reported every 1000 records via a new `PROGRESS_EVERY` constant.

Together these should bring large EGFR-sized fetches (~177k rows) from
"many hours" into the "a few minutes" range, dominated by ChEMBL's own
per-call latency.

### Trade-off
- Retry granularity: the whole iteration is wrapped in one `retry_transient`
  block instead of per-page retries. A transient 5xx mid-stream now causes a
  restart of the whole fetch, up to the retry limit. Acceptable because the
  bigger page size means ~50× fewer round-trips overall, and the old loop was
  too slow to finish anyway.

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
