# T001 OpenCADD Pipeline — walkthrough

This document mirrors the bundled template `t001-opencadd-pipeline.json` step by step.
For the plain-language introduction, read [`../TUTORIAL.md`](../TUTORIAL.md); for the formal
scope and references, [`../README.md`](../README.md). Here we describe each step's inputs,
outputs, parameters and expected behaviour.

The template has **three steps** laid out left to right at 300 px spacing. Each step runs in
the shared pixi environment `t001_opencadd_salpa`. Every intermediate file is written to
disk, under `<working directory>/t001_opencadd/<case_name>/`. The default `case_name` is the
UniProt ID in lower case.

## Inputs at load

The template declares one input: the UniProt ID on step 1. An application that reads
`template_info.inputs` asks for it when a workflow is made from the template; applications
that ignore the declaration keep the default `P00533` (human EGFR).

| Step | Parameter | Default | Notes |
|------|-----------|---------|-------|
| 1 | *UniProt ID* | `P00533` | Any UniProt accession. The template's declared input. |
| 1 | *Case Name* | *(empty)* | Falls back to the UniProt ID in lower case. |
| 1 | *Output Directory* | `rel:t001_opencadd` | Relative to the workflow's working path. |
| 2 | *Activity Type* | `IC50` | Standard activity type filter. |
| 2 | *Standard Units* | `nM` | Units filter. |
| 2 | *Assay Type* | `B` | B = binding assay (talktorial default). |
| 2 | *Use frozen dataset* | `false` | On → read from CSV below instead of ChEMBL. |
| 2 | *Frozen dataset file* | *(empty)* | Used only when *Use frozen dataset* is on. |
| 3 | *Top N compounds to draw* | `3` | Compounds to render in the grid PNG. |
| 3 | *Per-molecule image size (px)* | `300` | RDKit grid cell edge. |
| 3 | *Output CSV filename* | `compounds.csv` | Merged output. |

## Step 1 — ChEMBL Target Lookup

**Node:** `chembl_target` (class `ChemblTarget`).

**Inputs:** none from predecessors.

**Behaviour:** queries ChEMBL for every target whose component accession matches the given
UniProt ID. Writes the full hit table as `target_info.csv`. Picks the first `SINGLE PROTEIN`
row and passes its `target_chembl_id` downstream; if no row is of that type, the first row is
used instead.

**Outputs:**

- `target_info.csv` — columns `target_chembl_id, organism, pref_name, target_type`.
- Data to the next step: `case_name, uniprot_id, chembl_target_id, target_name,
  target_organism, target_type, working_path`.

**What to confirm:** the selected `chembl_target_id` matches the expectation for the target.
For P00533 the pipeline picks `CHEMBL203` (Epidermal growth factor receptor erbB1, Homo
sapiens).

## Step 2 — ChEMBL Bioactivities

**Node:** `chembl_bioactivities` (class `ChemblBioactivities`).

**Inputs:** data from step 1 (`chembl_target_id`, `working_path`, `case_name`).

**Behaviour:** two modes.

- *Live* (default): queries ChEMBL's `activity` resource with
  `target_chembl_id=<id>`, `type=IC50`, `relation==`, `assay_type=B`.
- *Frozen*: reads the user-supplied CSV (or CSV.zip). The rest of the cleanup is the same.

In both modes the cleanup is identical: drop rows with any missing value; keep rows whose
`standard_units` equals the chosen units (default `nM`); drop duplicates on
`molecule_chembl_id`, keeping the first; rename `standard_value → IC50`,
`standard_units → units`; drop rows with `IC50 ≤ 0`.

**Outputs:**

- `bioactivities.csv` in the case folder.
- Data to the next step: `case_name, chembl_target_id, uniprot_id, target_name,
  bioactivities_file, num_activities, working_path`.

**What to confirm:** for EGFR (CHEMBL203, live ChEMBL at time of writing) step 2 typically
returns on the order of 5 000 rows. A number of a few hundred suggests the activity filter is
too strict (e.g. units set to µM instead of nM); zero rows suggests the target has no IC50
data at all in binding assays.

## Step 3 — ChEMBL Compounds & Merge

**Node:** `chembl_compounds_merge` (class `ChemblCompoundsMerge`).

**Inputs:** data from step 2 (`bioactivities_file`, `working_path`, `case_name`).

**Behaviour:**

1. Load `bioactivities.csv`; collect unique `molecule_chembl_id` values.
2. Batch query ChEMBL's `molecule` resource for canonical SMILES
   (`molecule_chembl_id__in=<list>`).
3. Inner-join compound SMILES with bioactivities on `molecule_chembl_id`.
4. Compute `pIC50 = 9 - log10(IC50)` (IC50 in nM).
5. Sort by pIC50 descending; keep columns `molecule_chembl_id, IC50, units, smiles, pIC50`.
6. Write the merged table to `compounds.csv`.
7. Render the top-N (default 3) compounds as a grid PNG via
   `rdkit.Chem.Draw.MolsToGridImage` and save as `top_compounds.png`.

**Outputs:**

- `compounds.csv` — the final data product.
- `top_compounds.png` — the top-N depiction.
- Data: `case_name, chembl_target_id, compounds_file, top_image, num_compounds,
  num_top_drawn, working_path`.

**What to confirm:**

- `num_compounds` is close to `num_activities` from step 2. A substantial drop means many
  bioactivity rows had no canonical SMILES in ChEMBL — rare, but possible for very old
  compounds or retracted entries.
- pIC50 values are in a plausible range (roughly 3 to 11). pIC50 > 11 means IC50 < 10 pM,
  which is physically possible but rare; a column full of them would indicate a unit
  mismatch upstream.
- Opening `top_compounds.png` should show three distinct chemical structures with their
  ChEMBL IDs and pIC50 values beneath. If only two cells are filled and one is blank, one of
  the top-3 SMILES failed to parse; the CSV is still correct.

## End state

After a successful run the case folder looks like this (for the P00533 default):

```
t001_opencadd/p00533/
├── target_info.csv       # step 1
├── bioactivities.csv     # step 2
├── compounds.csv         # step 3
└── top_compounds.png     # step 3
```

The pipeline is deterministic given a fixed ChEMBL release; across releases, the row counts
may drift by a few percent as new assays or molecules are added. For run-to-run
reproducibility in a test suite or a cited study, enable *Use frozen dataset* on step 2.
