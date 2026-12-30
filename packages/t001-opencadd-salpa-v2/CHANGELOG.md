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
- Shared environment is named `t001_opencadd_salpa_v2`, distinct from v1. Both
  packages can coexist in the same Hub install.
- `TARGET_FIELDS` and `BIOACTIVITY_FIELDS` constants in `core.py` are the
  single source of truth for the checkboxes exposed in `node.py` — adding a
  field is a one-line change.
- `.only()` call shape is `.only(*selected_fields)` — the client treats
  unknown field names as no-ops (returns rows without those keys), so dropping
  unknowns in `node.py` before the call is defence-in-depth, not strictly
  required.
