"""
chembl_compounds_merge core — pure Python logic, no BoCoFlow dependencies.

Provides:
- Fetching canonical SMILES for a list of molecule_chembl_ids
- Merging compound SMILES with bioactivity IC50 rows
- pIC50 computation (9 - log10(IC50 [nM]))
- Top-N grid image rendering via RDKit
"""

from dataclasses import dataclass
import math
from typing import Iterable, List

import pandas as pd


@dataclass
class MergeOutputs:
    compounds_csv: str
    image_file: str
    num_compounds: int
    num_top_drawn: int


def fetch_compound_smiles(molecule_ids: Iterable[str]) -> pd.DataFrame:
    """Fetch canonical SMILES for a list of molecule_chembl_ids.

    Returns a DataFrame with columns molecule_chembl_id, smiles.
    Rows without a canonical SMILES in the record are dropped.
    """
    from chembl_webresource_client.new_client import new_client

    ids: List[str] = [str(i) for i in molecule_ids if i is not None]
    if not ids:
        return pd.DataFrame(columns=["molecule_chembl_id", "smiles"])

    api = new_client.molecule
    records = api.filter(molecule_chembl_id__in=ids).only(
        "molecule_chembl_id", "molecule_structures"
    )
    rows = []
    for rec in records:
        structures = rec.get("molecule_structures") or {}
        smiles = structures.get("canonical_smiles") if structures else None
        if smiles:
            rows.append(
                {
                    "molecule_chembl_id": rec["molecule_chembl_id"],
                    "smiles": smiles,
                }
            )
    return pd.DataFrame(rows)


def convert_ic50_to_pic50(ic50_nM: float) -> float:
    """pIC50 = 9 - log10(IC50 [nM]). Raises ValueError for non-positive input."""
    value = float(ic50_nM)
    if value <= 0:
        raise ValueError(f"IC50 must be positive to compute pIC50 (got {value}).")
    return 9.0 - math.log10(value)


def merge_and_pic50(
    bioactivities: pd.DataFrame, compounds: pd.DataFrame
) -> pd.DataFrame:
    """Inner-merge on molecule_chembl_id, compute pIC50, sort by pIC50 desc.

    Returns columns: molecule_chembl_id, IC50, units, smiles, pIC50.
    """
    if bioactivities.empty or compounds.empty:
        return pd.DataFrame(
            columns=["molecule_chembl_id", "IC50", "units", "smiles", "pIC50"]
        )

    bio_cols = ["molecule_chembl_id", "IC50"]
    if "units" in bioactivities.columns:
        bio_cols.append("units")
    merged = pd.merge(
        bioactivities[bio_cols],
        compounds[["molecule_chembl_id", "smiles"]],
        on="molecule_chembl_id",
        how="inner",
    )
    merged["IC50"] = pd.to_numeric(merged["IC50"], errors="coerce")
    merged = merged.dropna(subset=["IC50", "smiles"])
    merged = merged[merged["IC50"] > 0]
    merged["pIC50"] = merged["IC50"].apply(convert_ic50_to_pic50)
    if "units" not in merged.columns:
        merged["units"] = "nM"
    merged = merged[["molecule_chembl_id", "IC50", "units", "smiles", "pIC50"]]
    return merged.sort_values("pIC50", ascending=False).reset_index(drop=True)


def draw_top_compounds(
    df: pd.DataFrame, top_n: int, image_size: int, out_path: str
) -> int:
    """Render top-N compounds by pIC50 as a grid PNG via RDKit.

    Returns the number of molecules actually drawn (may be less than top_n if
    the DataFrame is smaller or if some SMILES fail to parse).
    """
    from rdkit import Chem
    from rdkit.Chem import Draw

    top = df.head(top_n)
    mols = []
    legends = []
    for row in top.itertuples():
        mol = Chem.MolFromSmiles(row.smiles)
        if mol is None:
            continue
        mols.append(mol)
        legends.append(f"{row.molecule_chembl_id}\npIC50={row.pIC50:.2f}")

    if not mols:
        return 0

    img = Draw.MolsToGridImage(
        mols,
        molsPerRow=min(len(mols), 3),
        subImgSize=(image_size, image_size),
        legends=legends,
        useSVG=False,
    )
    # MolsToGridImage can return a PIL.Image or an IPython-renderable object
    # depending on RDKit version; both expose .save().
    img.save(out_path)
    return len(mols)
