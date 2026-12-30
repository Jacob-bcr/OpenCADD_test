"""
chembl_target core — pure Python logic, no BoCoFlow dependencies.

Provides:
- ChEMBL target lookup by UniProt accession (chembl_webresource_client)
- Filtering to single-protein targets
- CSV writing of the full target hit table
"""

from dataclasses import dataclass

import pandas as pd


TARGET_FIELDS = (
    "target_chembl_id",
    "organism",
    "pref_name",
    "target_type",
)


@dataclass
class TargetHit:
    """A single ChEMBL target hit, condensed for downstream use."""

    chembl_target_id: str
    pref_name: str
    organism: str
    target_type: str


def fetch_targets_by_uniprot(uniprot_id: str) -> pd.DataFrame:
    """Query ChEMBL for all targets linked to a UniProt accession.

    Returns a DataFrame of target_chembl_id, organism, pref_name, target_type.
    Raises ValueError if no targets are found.
    """
    # Imported lazily so unit tests and lint can load this module without the
    # chembl client installed (same pattern as pdbmdauto's core modules).
    from chembl_webresource_client.new_client import new_client

    api = new_client.target
    records = api.get(target_components__accession=uniprot_id).only(*TARGET_FIELDS)
    df = pd.DataFrame.from_records(records)
    if df.empty:
        raise ValueError(f"No ChEMBL targets found for UniProt accession {uniprot_id!r}.")
    return df


def pick_single_protein(df: pd.DataFrame) -> TargetHit:
    """Pick the first SINGLE PROTEIN row, falling back to row 0."""
    if "target_type" in df.columns:
        single = df[df["target_type"].str.upper() == "SINGLE PROTEIN"]
        row = single.iloc[0] if not single.empty else df.iloc[0]
    else:
        row = df.iloc[0]
    return TargetHit(
        chembl_target_id=str(row.get("target_chembl_id", "")),
        pref_name=str(row.get("pref_name", "")),
        organism=str(row.get("organism", "")),
        target_type=str(row.get("target_type", "")),
    )


def write_target_csv(df: pd.DataFrame, path: str) -> None:
    """Persist the target hit table to CSV."""
    df.to_csv(path, index=False)
