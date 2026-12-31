# T001 OpenCADD Pipeline (v3) — walkthrough

The v3 template mirrors v1's three-step layout and defaults to the same output.
This document documents only what changed; for the foundational walkthrough
read [v1's walkthrough](../../T001_opencadd_salpa/workflows/t001-opencadd-pipeline.md).

Each step runs in the shared pixi environment `t001_opencadd_salpa_v3`
(distinct from v1's `t001_opencadd_salpa`). Both can coexist.

## Inputs at load

Unchanged: one declared input, *UniProt ID* on step 1. Default `P00533`.

## Step 1 — ChEMBL Target Lookup (v3)

**Node:** `chembl_target` / `ChemblTarget`.

**What's new in v3:**

- Eight `Field: <name>` checkboxes: four default-on, four default-off.
- `Extra fields (comma-separated)` textbox for anything else.

**Behavioural guarantee:** `target_chembl_id` is force-enabled. Unknown
names in *Extra fields* are **logged** (one line per name) and **dropped** —
they never raise.

**Default `.only(...)` selection** (= v1 behaviour):

```
target_chembl_id, organism, pref_name, target_type
```

## Step 2 — ChEMBL Bioactivities (v3)

**Node:** `chembl_bioactivities` / `ChemblBioactivities`.

**What's new in v3:**

- `ChEMBL target ID (override)` StringParameter. Empty → use predecessor;
  filled → use this instead.
- Six `Keep relation '<rel>'` checkboxes (`=`, `<`, `<=`, `>`, `>=`, `~`).
  Default: only `=` is ticked. Single-relation runs still use
  `relation=<rel>`; multi-relation runs use `relation__in=[…]`.
- Fifteen `Field: <name>` checkboxes: eleven default-on, four default-off.
- `Extra fields (comma-separated)` textbox.

**Behavioural guarantees:**

- `molecule_chembl_id`, `standard_value`, `standard_units`, `relation`
  are force-enabled (cleanup needs them). The log says which force-enabled
  entries had been unticked.
- Unknown field names in *Extra fields* are logged and dropped — no error.
- Unknown relation strings (shouldn't happen from the UI) are silently
  dropped by `select_relations`; empty selection falls back to `["="]`.

**Default fields** = v1's set:

```
activity_id, assay_chembl_id, assay_description, assay_type,
molecule_chembl_id, type, standard_units, relation, standard_value,
target_chembl_id, target_organism
```

## Step 3 — ChEMBL Compounds & Merge (v3)

**Node:** `chembl_compounds_merge` / `ChemblCompoundsMerge`.

**What's new in v3:** nothing user-visible. Internally v3 inherits v1
1.0.1's path-resolution fix (the predecessor's `working_path` is passed
through `self.resolve_path` before `os.makedirs`), so the `rel:…` form
works on Windows.

## End state

Same as v1:

```
t001_opencadd/<case_name>/
├── target_info.csv       # step 1
├── bioactivities.csv     # step 2
├── compounds.csv         # step 3
└── top_compounds.png     # step 3
```

With v3's defaults the file contents match v1's bit-for-bit (given the same
ChEMBL release).
