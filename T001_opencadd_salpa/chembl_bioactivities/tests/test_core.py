"""Unit tests for chembl_bioactivities/core.py (no network calls)."""

import os
import sys

import pandas as pd
import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import core  # noqa: E402


def _raw_rows():
    """Rows in the shape ChEMBL's activity resource returns."""
    return [
        {
            "activity_id": 1,
            "assay_chembl_id": "CHEMBL_A1",
            "assay_description": "binding IC50",
            "assay_type": "B",
            "molecule_chembl_id": "CHEMBL63786",
            "type": "IC50",
            "standard_units": "nM",
            "relation": "=",
            "standard_value": 0.75,
            "target_chembl_id": "CHEMBL203",
            "target_organism": "Homo sapiens",
        },
        {
            "activity_id": 2,
            "assay_chembl_id": "CHEMBL_A2",
            "assay_description": "binding IC50",
            "assay_type": "B",
            "molecule_chembl_id": "CHEMBL63786",  # duplicate molecule
            "type": "IC50",
            "standard_units": "nM",
            "relation": "=",
            "standard_value": 1.2,
            "target_chembl_id": "CHEMBL203",
            "target_organism": "Homo sapiens",
        },
        {
            "activity_id": 3,
            "assay_chembl_id": "CHEMBL_A3",
            "assay_description": "binding IC50 uM",
            "assay_type": "B",
            "molecule_chembl_id": "CHEMBL53711",
            "type": "IC50",
            "standard_units": "uM",  # wrong units — should be dropped
            "relation": "=",
            "standard_value": 0.5,
            "target_chembl_id": "CHEMBL203",
            "target_organism": "Homo sapiens",
        },
        {
            "activity_id": 4,
            "assay_chembl_id": "CHEMBL_A4",
            "assay_description": "missing value",
            "assay_type": "B",
            "molecule_chembl_id": "CHEMBL999",
            "type": "IC50",
            "standard_units": "nM",
            "relation": "=",
            "standard_value": None,  # missing — should be dropped
            "target_chembl_id": "CHEMBL203",
            "target_organism": "Homo sapiens",
        },
        {
            "activity_id": 5,
            "assay_chembl_id": "CHEMBL_A5",
            "assay_description": "binding IC50",
            "assay_type": "B",
            "molecule_chembl_id": "CHEMBL888",
            "type": "IC50",
            "standard_units": "nM",
            "relation": "=",
            "standard_value": 42.0,
            "target_chembl_id": "CHEMBL203",
            "target_organism": "Homo sapiens",
        },
    ]


def test_clean_bioactivities_dedupe_and_filter_units():
    df = pd.DataFrame(_raw_rows())
    cleaned = core.clean_bioactivities(df, units="nM")
    # 5 raw rows -> drop missing (1) -> drop uM (1) -> dedupe (1) = 2 rows
    assert len(cleaned) == 2
    assert set(cleaned["molecule_chembl_id"]) == {"CHEMBL63786", "CHEMBL888"}
    # standard_value renamed to IC50, standard_units renamed to units
    assert "IC50" in cleaned.columns
    assert "units" in cleaned.columns
    assert "standard_value" not in cleaned.columns
    assert (cleaned["units"] == "nM").all()


def test_clean_bioactivities_drops_non_positive():
    rows = _raw_rows()
    rows[0]["standard_value"] = 0  # should be dropped
    df = pd.DataFrame(rows)
    cleaned = core.clean_bioactivities(df, units="nM")
    assert "CHEMBL63786" not in set(cleaned["molecule_chembl_id"])


def test_clean_bioactivities_empty_input_returns_empty():
    df = pd.DataFrame(columns=["molecule_chembl_id", "standard_value", "standard_units"])
    cleaned = core.clean_bioactivities(df)
    assert cleaned.empty


def test_load_frozen_bioactivities_filters_by_target(tmp_path):
    rows = _raw_rows()
    rows.append(dict(rows[-1], activity_id=99, molecule_chembl_id="OTHER",
                     target_chembl_id="CHEMBL_OTHER"))
    path = tmp_path / "frozen.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    out = core.load_frozen_bioactivities(str(path), "CHEMBL203", units="nM")
    assert (out["target_chembl_id"] == "CHEMBL203").all()
    assert "OTHER" not in set(out["molecule_chembl_id"])


def test_fetch_bioactivities_requires_client():
    try:
        import chembl_webresource_client  # noqa: F401
    except ImportError:
        pytest.skip("chembl_webresource_client not installed in this environment")
    assert callable(core.fetch_bioactivities)
