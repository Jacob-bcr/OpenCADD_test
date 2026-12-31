# T001 OpenCADD — Salpa port (v2)

Three-node Salpa/BoCoFlow port of TeachOpenCADD Talktorial T001, "Compound
activity data acquisition from ChEMBL". This v2 package extends the v1 release
with field-level `.only(...)` checklists, overridable target and relation
filters, and the path-resolution fix that v1 1.0.1 shipped.

## Scope

Given a UniProt accession (default `P00533`, human EGFR), the pipeline
reproduces the talktorial's full recipe:

1. Look up the ChEMBL target by UniProt accession; pick the first SINGLE
   PROTEIN hit.
2. Query ChEMBL for the target's activity records; filter to the chosen
   activity type / units / relation(s) / assay type; drop missing rows;
   dedupe per molecule.
3. Fetch canonical SMILES for every molecule; inner-join with step 2 on
   `molecule_chembl_id`; compute pIC50 = 9 − log₁₀(IC50 [nM]); sort
   descending; write the merged CSV; render the top-N compounds as a grid
   PNG via RDKit.

All files are written to `<working directory>/t001_opencadd/<case_name>/`.
The default `case_name` is the UniProt ID in lower case.

## What changed from v1

Everything is additive. A fresh v2 install configured with defaults produces
the exact same output as v1.

| Area | v1 | v2 |
|------|----|----|
| Target `.only()` fields | fixed 4-field set | 4 default-on + 4 default-off checkboxes + `Extra fields` textbox |
| Bioactivity `.only()` fields | fixed 11-field set | 11 default-on + 4 default-off checkboxes + `Extra fields` textbox |
| Relation filter | hard-coded `=` | checkbox per relation; default only `=` |
| Target override on step 2 | none (predecessor only) | optional `chembl_target_id` override |
| Path resolution | **bug:** `rel:...` not resolved on nodes 2/3 | fixed |
| Required-for-cleanup fields | not enforced | force-on + log line if user unticked |

Unknown field names typed into `Extra fields` are silently dropped with a log
line — the node never raises on an unknown field name.

## Node summary

| # | Name (module) | Class | Writes |
|---|---------------|-------|--------|
| 1 | `chembl_target` | `ChemblTarget` | `target_info.csv` |
| 2 | `chembl_bioactivities` | `ChemblBioactivities` | `bioactivities.csv` |
| 3 | `chembl_compounds_merge` | `ChemblCompoundsMerge` | `compounds.csv` + `top_compounds.png` |

See [`TUTORIAL.md`](TUTORIAL.md) for the plain-language walkthrough and
[`workflows/t001-opencadd-pipeline-v2.md`](workflows/t001-opencadd-pipeline-v2.md)
for the per-step reference.

## Coexistence with v1

The shared pixi environment for v2 is `t001_opencadd_salpa_v2`, distinct from
v1's `t001_opencadd_salpa`. Installing both packages into the same Salpa Hub
is safe; each runs out of its own environment.

## References

- TeachOpenCADD T001:
  https://projects.volkamerlab.org/teachopencadd/talktorials/T001_query_chembl.html
- ChEMBL web resource client:
  https://github.com/chembl/chembl_webresource_client
