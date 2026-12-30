# T001_opencadd_salpa — ChEMBL compound-activity acquisition, in three Salpa nodes

> **New to Salpa, or coming from the notebook?** Start with [`TUTORIAL.md`](TUTORIAL.md): the same
> pipeline in plain language, with a worked EGFR example. This README is the formal reference —
> scope, methodology, node table, outputs, references — and the two are kept apart on purpose.

A three-node port of [TeachOpenCADD Talktorial T001](https://projects.volkamerlab.org/teachopencadd/)
to the Salpa / BoCoFlow package format. Given a UniProt accession, the pipeline retrieves
compound–IC50 pairs for the corresponding ChEMBL target, converts IC50 to pIC50, and persists
the final table and a top-N depiction.

## Overview

`t001_opencadd_salpa` provides the same data-acquisition recipe as the TeachOpenCADD T001 notebook
and its KNIME counterpart, condensed from ~30 KNIME nodes into **three** Salpa nodes. Each node
runs in one shared, version-pinned environment provisioned by [pixi](https://pixi.sh); every
intermediate product is written to disk for inspection.

## Scope and intended use

The package covers the compound-activity *acquisition* stage that precedes any CADD study on
small-molecule inhibitors of a given target: the lookup of a biological target in ChEMBL from its
UniProt accession, retrieval and filtering of IC50 bioactivities, retrieval of the corresponding
canonical SMILES, join on `molecule_chembl_id`, and conversion to pIC50. The end product is a
single CSV with one row per compound, suitable as the input to filtering, similarity search,
clustering or machine-learning talktorials (T002–T010 in the TeachOpenCADD series).

Two scope limits apply. Only bioactivities of standard type **IC50** and units **nM** with
relation **=** on **binding** assays are kept, matching the talktorial; other activity types
(Ki, Kd, EC50) and units require a parameter change on node 2. And the frozen-dataset mode
reads one CSV the user supplies; nothing is bundled with this package to avoid redistributing
ChEMBL dumps.

## Methodology

The pipeline is organised into three stages, each a single Salpa node.

**1. Target lookup (ChEMBL).** The ChEMBL web resource client is queried for every target whose
components match the given UniProt accession. The result table is persisted; the first
`SINGLE PROTEIN` hit's `target_chembl_id` is passed downstream. For P00533 (human EGFR) the
selected target is CHEMBL203.

**2. Bioactivity retrieval and cleaning.** The activity resource is filtered to the target,
standard type IC50, relation `=`, standard units nM, binding assay. Rows with any missing value
are dropped, duplicates on `molecule_chembl_id` are removed keeping the first, `standard_value`
is renamed to `IC50` and `standard_units` to `units`. The talktorial's reproducibility step
("Freeze bioactivity data to ChEMBL 27") is exposed as a *Use frozen dataset* parameter: when
on, the node reads a user-supplied CSV (or CSV.zip) instead of the live API.

**3. Compound retrieval, merge, pIC50, depiction.** For every `molecule_chembl_id` the molecule
resource is queried for `molecule_structures`, from which `canonical_smiles` is extracted. The
compound table is inner-joined with the bioactivity table on `molecule_chembl_id`;
pIC50 = 9 − log₁₀(IC50 [nM]) is appended; rows are sorted by pIC50 descending. The top-N (default 3)
are rendered as a grid PNG via RDKit (`Draw.MolsToGridImage`).

## Pipeline nodes

| # | Node | Function | Primary tool |
|---|------|----------|--------------|
| 1 | ChEMBL Target Lookup | Resolve a UniProt accession to a ChEMBL target ID | chembl-webresource-client |
| 2 | ChEMBL Bioactivities | Fetch IC50 bioactivities for the target; clean and dedupe | chembl-webresource-client, pandas |
| 3 | ChEMBL Compounds & Merge | Fetch SMILES; merge with bioactivities; compute pIC50; draw top-N | chembl-webresource-client, RDKit, pandas |

## Example workflow (EGFR, UniProt P00533)

The bundled template `workflows/t001-opencadd-pipeline.json` is a three-step pipeline configured
for human EGFR. It takes no required inputs — the UniProt ID default `P00533` is baked in — and
runs end-to-end against the live ChEMBL web service. Outputs land under
`<working directory>/t001_opencadd/p00533/`.

```
p00533/
├── target_info.csv       # step 1 — all ChEMBL target hits for P00533
├── bioactivities.csv     # step 2 — cleaned IC50 rows for CHEMBL203
├── compounds.csv         # step 3 — merged table with SMILES and pIC50
└── top_compounds.png     # step 3 — top-3 compounds by pIC50
```

The template declares the UniProt ID as its input (`template_info.inputs`), so an application
that reads the declaration asks for it when a workflow is made from the template. The
walkthrough, `workflows/t001-opencadd-pipeline.md`, describes every step's inputs, outputs and
parameters.

### Measured run times

End-to-end run time is dominated by two live ChEMBL queries on step 2 (bioactivities) and step 3
(compound SMILES in one batched `molecule_chembl_id__in` call). For P00533 / CHEMBL203 on a
domestic network connection the full pipeline typically runs in **1–3 minutes**; the frozen-dataset
mode on step 2 cuts that to under 30 s.

## Outputs and interpretation

All files are written under `<working directory>/t001_opencadd/<case_name>/`. `<case_name>`
defaults to the UniProt ID in lower case (so `p00533/` for the example).

- `target_info.csv` — the full list of ChEMBL target hits returned for the UniProt accession,
  with ChEMBL ID, preferred name, organism and target type. The row the pipeline selected is
  the first `SINGLE PROTEIN` hit.
- `bioactivities.csv` — cleaned IC50 rows, one per molecule. Columns match the talktorial:
  `activity_id, assay_chembl_id, assay_description, assay_type, molecule_chembl_id, type,
  relation, target_chembl_id, target_organism, IC50, units`.
- `compounds.csv` — the end product. Columns: `molecule_chembl_id, IC50, units, smiles, pIC50`,
  sorted by pIC50 descending.
- `top_compounds.png` — top-N compounds by pIC50 as a grid image (RDKit). The image is a
  reviewer's aid; the structured data is in `compounds.csv`.

Recommended validation: row counts in `bioactivities.csv` and `compounds.csv` are close (every
cleaned bioactivity should have a SMILES; small losses are normal when a few ChEMBL molecules
lack canonical SMILES); pIC50 values are plausibly distributed between 3 and 11; no row has
`IC50 <= 0`.

## Requirements and platform support

Supported on Linux (x86-64 and ARM64), macOS (Intel and Apple Silicon) and native Windows. All
dependencies except `chembl_webresource_client` are conda-forge packages available on every
platform; the client itself is installed from PyPI. No GROMACS, no WSL2 fallback required —
unlike pdbmdauto. Live-query mode needs network access; frozen-dataset mode does not.

## References

Cite each tool according to its own guidance.

- **ChEMBL** — Gaulton, A., *et al.* (2017). *The ChEMBL database in 2017.* Nucleic Acids Research
  45(D1), D945–D954. https://doi.org/10.1093/nar/gkw1074
- **ChEMBL web services** — Davies, M., *et al.* (2015). *ChEMBL web services: streamlining access
  to drug discovery data and utilities.* Nucleic Acids Research 43(W1), W612–W620.
  https://doi.org/10.1093/nar/gkv352
- **RDKit** — Landrum, G. *RDKit: Open-Source Cheminformatics.* https://www.rdkit.org
- **TeachOpenCADD** — Sydow, D., Morger, A., Driller, M., Volkamer, A. (2019). *TeachOpenCADD: a
  teaching platform for computer-aided drug design using open source packages and data.*
  Journal of Cheminformatics 11, 29. https://doi.org/10.1186/s13321-019-0351-x
- **pIC50 / IC50 primer** — https://en.wikipedia.org/wiki/IC50

---

_Part of the Salpa Hub. Licensed under MIT; the third-party tools it invokes are installed, not
redistributed — see `NOTICE` and the Hub's `LICENSING.md`._
