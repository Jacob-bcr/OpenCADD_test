"""
chembl_bioactivities core — pure Python logic, no BoCoFlow dependencies.

Provides:
- Live ChEMBL bioactivity queries (chembl_webresource_client)
- Frozen-CSV reading for reproducible/CI runs
- Shared cleaning: drop nulls, filter units, dedupe on molecule, rename
  standard_value -> IC50 / standard_units -> units
"""

import pandas as pd


BIOACTIVITY_FIELDS = (
    "activity_id",
    "assay_chembl_id",
    "assay_description",
    "assay_type",
    "molecule_chembl_id",
    "type",
    "standard_units",
    "relation",
    "standard_value",
    "target_chembl_id",
    "target_organism",
)


def fetch_bioactivities(
    target_chembl_id: str,
    activity_type: str = "IC50",
    units: str = "nM",
    relation: str = "=",
    assay_type: str = "B",
) -> pd.DataFrame:
    """Query ChEMBL's activity resource for a target, then clean the result."""
    from chembl_webresource_client.new_client import new_client

    api = new_client.activity
    records = api.filter(
        target_chembl_id=target_chembl_id,
        type=activity_type,
        relation=relation,
        assay_type=assay_type,
    ).only(*BIOACTIVITY_FIELDS)
    df = pd.DataFrame.from_records(records)
    return clean_bioactivities(df, units=units)


def load_frozen_bioactivities(
    path: str,
    target_chembl_id: str,
    units: str = "nM",
) -> pd.DataFrame:
    """Read a frozen bioactivities CSV (or zipped CSV) and filter it the same way.

    The file is expected to have the same column layout the live query produces;
    the talktorial's EGFR_bioactivities_CHEMBL27.csv.zip fits this.
    """
    df = pd.read_csv(path)
    if "target_chembl_id" in df.columns and target_chembl_id:
        df = df[df["target_chembl_id"] == target_chembl_id]
    return clean_bioactivities(df, units=units)


def clean_bioactivities(df: pd.DataFrame, units: str = "nM") -> pd.DataFrame:
    """Drop rows with any missing value, keep requested units, dedupe by molecule.

    Also renames standard_value -> IC50 and standard_units -> units to match the
    talktorial's downstream column names.
    """
    if df.empty:
        return df.reset_index(drop=True)

    df = df.dropna(axis=0, how="any")
    if "standard_units" in df.columns:
        df = df[df["standard_units"] == units]
    if "molecule_chembl_id" in df.columns:
        df = df.drop_duplicates("molecule_chembl_id", keep="first")

    rename_map = {}
    if "standard_value" in df.columns:
        rename_map["standard_value"] = "IC50"
    if "standard_units" in df.columns:
        rename_map["standard_units"] = "units"
    if rename_map:
        df = df.rename(columns=rename_map)

    if "IC50" in df.columns:
        df["IC50"] = pd.to_numeric(df["IC50"], errors="coerce")
        df = df.dropna(subset=["IC50"])
        df = df[df["IC50"] > 0]

    return df.reset_index(drop=True)
