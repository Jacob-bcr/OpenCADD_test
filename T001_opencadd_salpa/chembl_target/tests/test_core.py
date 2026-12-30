"""Unit tests for chembl_target/core.py (no network calls)."""

import os
import sys

import pandas as pd
import pytest

# node_runner-style import: put the node's dir on sys.path and import core.
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import core  # noqa: E402


def _make_df(rows):
    return pd.DataFrame(rows)


def test_pick_single_protein_prefers_single_protein_row():
    df = _make_df(
        [
            {"target_chembl_id": "CHEMBL999", "pref_name": "fusion", "organism": "H.s.", "target_type": "PROTEIN COMPLEX"},
            {"target_chembl_id": "CHEMBL203", "pref_name": "EGFR", "organism": "H.s.", "target_type": "SINGLE PROTEIN"},
            {"target_chembl_id": "CHEMBL111", "pref_name": "orth", "organism": "M.m.", "target_type": "SINGLE PROTEIN"},
        ]
    )
    hit = core.pick_single_protein(df)
    assert hit.chembl_target_id == "CHEMBL203"
    assert hit.pref_name == "EGFR"
    assert hit.target_type == "SINGLE PROTEIN"


def test_pick_single_protein_falls_back_to_first_row():
    df = _make_df(
        [
            {"target_chembl_id": "CHEMBL888", "pref_name": "cplx", "organism": "H.s.", "target_type": "PROTEIN COMPLEX"},
            {"target_chembl_id": "CHEMBL777", "pref_name": "fam", "organism": "H.s.", "target_type": "PROTEIN FAMILY"},
        ]
    )
    hit = core.pick_single_protein(df)
    assert hit.chembl_target_id == "CHEMBL888"


def test_write_target_csv_roundtrip(tmp_path):
    df = _make_df(
        [
            {"target_chembl_id": "CHEMBL203", "pref_name": "EGFR", "organism": "H.s.", "target_type": "SINGLE PROTEIN"},
        ]
    )
    path = tmp_path / "target_info.csv"
    core.write_target_csv(df, str(path))
    reread = pd.read_csv(path)
    assert reread.loc[0, "target_chembl_id"] == "CHEMBL203"


def test_fetch_targets_by_uniprot_requires_client():
    """Without the chembl client installed the import fails; skip in that case."""
    try:
        import chembl_webresource_client  # noqa: F401
    except ImportError:
        pytest.skip("chembl_webresource_client not installed in this environment")
    # If the client IS installed, we don't make a real network call here; just
    # confirm the function is defined and callable.
    assert callable(core.fetch_targets_by_uniprot)
