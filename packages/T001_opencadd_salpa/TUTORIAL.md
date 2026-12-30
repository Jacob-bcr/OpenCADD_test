# From a UniProt ID to a table of compounds with pIC50, without the API glue

**Who this is for:** you have a biological target — a UniProt accession — and you want a clean
list of small-molecule compounds known to bind it, each tagged with how potent it is on a
log scale. No prior cheminformatics knowledge assumed. Every acronym is defined the first time
it appears.

**Time:** one to three minutes on a laptop, once the environment is installed. Live mode needs
a network connection to query ChEMBL.

> Prefer the formal version? `README.md` is the methods-section treatment: scope, per-stage
> methodology, node table, references. This page is the plain-language one.

---

## What it does

You give it a UniProt accession. It gives you back a CSV with one row per compound that was
tested against that protein in a public assay, holding a SMILES string (the compound's chemical
structure, one line of text) and a pIC50 score (how strong its inhibitory effect is, logged so
that higher means more potent). Plus a PNG showing the top three compounds drawn as chemical
diagrams.

## When you'd use it

- You want to start a CADD (computer-aided drug design) study on a target and need a benchmark
  list of known binders.
- You want the input dataset for a similarity search, a clustering exercise or a machine-learning
  model, same as the next TeachOpenCADD talktorials (T002–T010).
- You want to see what each API call returns, on a well-studied target (EGFR), before running it
  on yours.

You would **not** use it for binding modes other than inhibition measured as IC50 in nanomolar
units on binding assays — Ki, Kd, EC50 require a parameter change.

## The idea, in plain terms

ChEMBL is a public database of bioactivity measurements: for every compound that someone has
tested on a protein target, there is a row saying "compound X at concentration Y did Z to
target T". The database identifies targets by its own IDs (CHEMBL203 for EGFR), compounds by
other IDs (CHEMBL63786) and makes everything queryable through a web service.

Four translation steps happen in this pipeline.

- **UniProt → ChEMBL target.** Biologists know proteins by UniProt accessions (P00533 is the
  canonical ID for human EGFR). ChEMBL knows them by its own IDs. Node 1 asks the service "which
  of your targets corresponds to this UniProt ID?" and picks the most straightforward answer.
- **Target → list of bioactivities.** For that target, ChEMBL stores thousands of measurements.
  Node 2 pulls the subset that is IC50 (half-maximal inhibitory concentration), in nanomolar
  (nM), from binding assays, with an exact equality (relation `=`, not `>` or `<`). It also
  drops rows with missing fields and duplicates on the compound ID — a compound that was tested
  more than once is kept once.
- **Molecule IDs → SMILES.** The bioactivity table identifies compounds by ChEMBL ID. To do
  anything chemical with them (draw them, compare them, filter them) you need the SMILES: a
  text representation of the chemical structure. Node 3 fetches one canonical SMILES per
  molecule.
- **IC50 → pIC50.** IC50 values span many orders of magnitude (1 nM is very strong, 10 µM is
  weak), so people work on a log scale. pIC50 = 9 − log₁₀(IC50 [nM]). A 1 nM inhibitor has
  pIC50 = 9; a 1 µM one has pIC50 = 6.

Then node 3 joins the compound and activity tables on `molecule_chembl_id`, sorts by pIC50 and
draws the top three.

## Your own target

The example uses UniProt P00533 (human EGFR). To run this on your target, change the *UniProt ID*
on node 1. Everything downstream follows — the ChEMBL target is re-looked-up, the bioactivities
re-queried, the compounds re-fetched. The case folder is named after the UniProt ID, so a
second run on P35968 (VEGFR2) would write under `t001_opencadd/p35968/` next to the EGFR
folder.

If your target has no IC50 data (some do not), node 2 will succeed with zero rows and node 3
will write an empty compounds.csv and skip the image. That is a signal to look at the ChEMBL
page for your target and choose a different activity type on node 2.

## Reproducibility

Live ChEMBL changes over time: a run today and a run next year may give slightly different
numbers of compounds as new assays are deposited. If you need a run to come out the same twice
— to compare with a published study, or in continuous integration — turn on *Use frozen
dataset* on node 2 and point it at a bundled CSV (the TeachOpenCADD repo ships one for EGFR as
`EGFR_bioactivities_CHEMBL27.csv.zip`). The rest of the pipeline is otherwise unchanged; node 3
still fetches live SMILES, which are stable, but the bioactivities are frozen.

## Reading the outputs

- Open `compounds.csv` first. One row per compound; the leftmost row is the strongest binder.
- `bioactivities.csv` is the step-2 intermediate; it is useful if node 3 came back with far
  fewer rows (it means ChEMBL could not provide SMILES for some molecules).
- `target_info.csv` is a sanity check; the row the pipeline picked is the first `SINGLE PROTEIN`
  row, and you can see which other entries existed (fusions, chimeras, orthologues).
- `top_compounds.png` shows the three best compounds as chemical diagrams — a reviewer's aid.
  All structured data is in `compounds.csv`.

## What this doesn't do

- No filtering by Lipinski's rule of five, molecular weight, logP, etc. — that is the next
  talktorial (T002).
- No descriptor computation or fingerprinting — those are T003–T004.
- No activity-type other than IC50 in nM. Parameter changes extend this, but the defaults
  match the talktorial.
- No handling of bound ligands or cofactors; this is purely tabular data about compounds. For
  protein-structure preparation see the `pdbmdauto` package next door.
