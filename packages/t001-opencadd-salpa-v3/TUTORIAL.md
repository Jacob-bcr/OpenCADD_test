# T001 OpenCADD v3 — Tutorial

If you've used the v1 package, v3 is a superset: everything you did in v1
still works with the defaults, and three new knobs let you ask ChEMBL for
things v1 hard-coded away.

## Running the bundled workflow

1. Open `workflows/t001-opencadd-pipeline-v3.json` in Salpa.
2. Set the UniProt ID if you want something other than `P00533` (EGFR).
3. Click Run.

The pipeline writes a case folder under `<working directory>/t001_opencadd/<uniprot_id lower-case>/`:

```
target_info.csv       # step 1
bioactivities.csv     # step 2
compounds.csv         # step 3
top_compounds.png     # step 3
```

For the default target (EGFR) the top three compounds by pIC50 land in the PNG.

## New knobs

### Step 1 — pick which target fields come back

The ChEMBL `target` resource exposes many fields; v1 always fetched four
(`target_chembl_id`, `organism`, `pref_name`, `target_type`). In v3 those
four are checkboxes you can un-tick (except `target_chembl_id`, which is
required downstream and force-enabled). Four more are available as off-by-default
checkboxes:

- `species_group_flag`
- `cross_references`
- `target_components`
- `score`

Anything else ChEMBL supports can go in **Extra fields** as a comma-separated
list. Unknown names are logged and dropped — they never crash the node.

### Step 2 — pick which bioactivity fields come back

Same pattern. The eleven v1 fields are default-on checkboxes; four extras are
off-by-default:

- `pchembl_value`
- `data_validity_comment`
- `upper_value`
- `canonical_smiles`

Tip: ticking `canonical_smiles` on step 2 doesn't let you skip step 3 —
step 3 still fetches SMILES through the `molecule` resource to pick up
anything step 2 missed. But the extra column is written to
`bioactivities.csv` so you can inspect it.

### Step 2 — pick which relations to keep

`relation` in ChEMBL marks whether the reported value is an exact
measurement (`=`) or a bound (`<`, `>`, etc.). The talktorial and v1 use
only `=`. v3 gives you a checkbox per relation so you can broaden the filter:

- `=` (default **on**)
- `<`, `<=`, `>`, `>=`, `~` (default **off**)

If you tick more than one, the ChEMBL query uses `relation__in=<list>`.

### Step 2 — override the target ID

By default step 2 uses the `chembl_target_id` that step 1 passed along.
If you fill the **ChEMBL target ID (override)** field with something like
`CHEMBL203`, step 2 uses that instead. Handy for re-running step 2 with
a different filter without re-running step 1.

## Troubleshooting

- **"Unknown field 'foo' — dropped"** in the log. Expected — you typed
  `foo` into *Extra fields* and ChEMBL doesn't have a field by that name
  on that resource. The run continues with the valid fields.
- **No bioactivities come back.** Usually the units filter is too strict,
  or the target has data only under `nM` while you asked for `uM`. Check
  `bioactivities.csv` is non-empty, and the log line that prints the
  resolved ChEMBL target ID.
- **The relation checkbox list added a zero-row relation.** ChEMBL doesn't
  always have, say, `>>` rows for your target; ticking it adds the filter
  but no rows will be returned for it. Harmless.
