## [3.0.0] — 2026-12-30

### Added
- **Resilience to transient ChEMBL outages.** A new `net_utils.py` in each
  node directory exposes `retry_transient()` — 3 attempts with 2s/4s/8s
  exponential backoff on `HttpBadGateway` / `HttpServiceUnavailable` /
  `HttpGatewayTimeout` (typed from `chembl_webresource_client.http_errors`),
  `requests` `ConnectionError` / `Timeout` / `ChunkedEncodingError`, and a
  string-match fallback that catches the module-import
  `Exception("Error getting schema … status 504 …")` raised by
  `chembl_webresource_client.new_client`.
- **Chunked bioactivity fetch.** `fetch_bioactivities` now slices the
  query into pages of 100 rows (configurable at the function level, not
  exposed as a node option) and retries each page independently via
  `retry_transient`. A 504 on page 23 no longer loses pages 1–22; only
  that one page re-fetches. `on_page(rows_so_far, next_offset,
  total)` and `on_retry` callbacks let the node stream per-page progress
  to the UI.
- **Chunked compound-SMILES fetch.** `fetch_compound_smiles` now splits
  the id list into batches of 100 and queries one batch at a time under
  `retry_transient`, with the same callback shape.
- **Running progress logs.** All three nodes now import
  `bocoflow_core.stream_logger.stream_log` (with a graceful fallback to
  `log_message`) and emit progress milestones throughout execution —
  starting state, per-page counts on live queries, retries, output
  writes. Matches pdbmdauto's log-visibility pattern.
- **Retry progress visible in the UI.** When a page fails and backs off,
  a stream_log line appears in the node's log pane naming the exception
  type, the retry attempt and the wait time before the next try.

### Changed
- `fetch_bioactivities(...)` signature gained three optional kwargs:
  `page_size=100`, `on_page=None`, `on_retry=None`. Existing callers
  (e.g. v3 1.0 tests) work unchanged.
- `fetch_compound_smiles(...)` signature gained three optional kwargs:
  `batch_size=100`, `on_batch=None`, `on_retry=None`.
- `fetch_targets_by_uniprot(...)` signature gained one optional kwarg:
  `on_retry=None`. The whole import+query sequence now runs inside
  `retry_transient`, so the module-load schema fetch is also retried.
- Clarified the *ChEMBL target ID (override)* docstring on step 2 to
  state that leaving it blank uses the predecessor and filling it lets
  you run step 2 standalone during a ChEMBL outage. On every run the
  node streams a "Using CHEMBL203 (from predecessor)" or
  "(from manual override)" log line so the active source is obvious.

### Not changed
- Template JSON is unchanged — no new user-facing options, and defaults
  still reproduce v1's behaviour.

## [2.0.0] — 2026-12-30

Second-generation port of TeachOpenCADD Talktorial T001, built on top of the v1
package and intended to live alongside it (different shared pixi environment,
different Hub registry name).

### Added
- **Field-level `.only(...)` checklists on steps 1 and 2.** Every common ChEMBL
  field is a `BooleanParameter`; defaults reproduce v1's selection exactly so a
  fresh install behaves like v1. Advanced users can tick extras (e.g.
  `pchembl_value`, `canonical_smiles`, `target_components`, `cross_references`)
  without editing the node.
- **Escape-hatch `Extra fields` textbox** on both steps. Comma-separated field
  names are merged with the checklist. **Unknown names are silently dropped
  with a log line** — they never raise.
- **Relation checklist** on step 2. One `BooleanParameter` per relation
  (`=`, `<`, `<=`, `>`, `>=`, `~`). Default: only `=` is ticked (matches
  the talktorial and v1). Tick any combination to broaden the filter.
- **Overridable ChEMBL target ID** on step 2. Fill
  *ChEMBL target ID (override)* to point the query at a target other than the
  one from the predecessor — e.g. for a quick re-run without re-running step 1.
- Required bookkeeping fields (`molecule_chembl_id`, `standard_value`,
  `standard_units`, `relation`) are force-enabled regardless of checkbox state,
  with a log line when the user had unticked them. The pipeline can't be
  broken from the UI.

### Fixed (inherited from v1 1.0.1)
- Nodes 2 and 3 resolve the predecessor's `working_path` through
  `self.resolve_path(...)` before `os.makedirs`. The `rel:...` colon broke
  `os.makedirs` on Windows (`WinError 267`) and created a literal
  `rel:t001_opencadd` folder on Linux.

### Design notes
- Shared environment is named `t001_opencadd_salpa_v3`, distinct from v1. Both
  packages can coexist in the same Hub install.
- `TARGET_FIELDS` and `BIOACTIVITY_FIELDS` constants in `core.py` are the
  single source of truth for the checkboxes exposed in `node.py` — adding a
  field is a one-line change.
- `.only()` call shape is `.only(*selected_fields)` — the client treats
  unknown field names as no-ops (returns rows without those keys), so dropping
  unknowns in `node.py` before the call is defence-in-depth, not strictly
  required.
