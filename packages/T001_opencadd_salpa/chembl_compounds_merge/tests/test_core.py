"""Unit tests for chembl_compounds_merge/core.py (no network calls)."""

import math
import os
import sys

import pandas as pd
import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import core  # noqa: E402


def test_convert_ic50_to_pic50_sanity():
    # 1 nM -> pIC50 = 9
    assert core.convert_ic50_to_pic50(1.0) == pytest.approx(9.0)
    # 1000 nM (1 uM) -> pIC50 = 6
    assert core.convert_ic50_to_pic50(1000.0) == pytest.approx(6.0)
    # 10 nM -> pIC50 = 8
    assert core.convert_ic50_to_pic50(10.0) == pytest.approx(8.0)


def test_convert_ic50_to_pic50_rejects_non_positive():
    with pytest.raises(ValueError):
        core.convert_ic50_to_pic50(0.0)
    with pytest.raises(ValueError):
        core.convert_ic50_to_pic50(-5.0)


def test_merge_and_pic50_inner_join_and_sort():
    bioactivities = pd.DataFrame(
        [
            {"molecule_chembl_id": "A", "IC50": 1.0, "units": "nM"},
            {"molecule_chembl_id": "B", "IC50": 1000.0, "units": "nM"},
            {"molecule_chembl_id": "C", "IC50": 10.0, "units": "nM"},
            {"molecule_chembl_id": "D", "IC50": 50.0, "units": "nM"},  # no SMILES → dropped
        ]
    )
    compounds = pd.DataFrame(
        [
            {"molecule_chembl_id": "A", "smiles": "c1ccccc1O"},
            {"molecule_chembl_id": "B", "smiles": "CCO"},
            {"molecule_chembl_id": "C", "smiles": "CCN"},
        ]
    )
    out = core.merge_and_pic50(bioactivities, compounds)
    assert list(out.columns) == ["molecule_chembl_id", "IC50", "units", "smiles", "pIC50"]
    assert len(out) == 3
    # Sort by pIC50 desc -> A (9), C (8), B (6)
    assert list(out["molecule_chembl_id"]) == ["A", "C", "B"]
    assert out.loc[0, "pIC50"] == pytest.approx(9.0)
    assert out.loc[2, "pIC50"] == pytest.approx(6.0)


def test_merge_and_pic50_empty_returns_empty_schema():
    out = core.merge_and_pic50(pd.DataFrame(), pd.DataFrame())
    assert list(out.columns) == ["molecule_chembl_id", "IC50", "units", "smiles", "pIC50"]
    assert out.empty


def test_merge_and_pic50_drops_bad_ic50():
    bioactivities = pd.DataFrame(
        [
            {"molecule_chembl_id": "A", "IC50": 1.0, "units": "nM"},
            {"molecule_chembl_id": "B", "IC50": 0.0, "units": "nM"},
            {"molecule_chembl_id": "C", "IC50": float("nan"), "units": "nM"},
        ]
    )
    compounds = pd.DataFrame(
        [
            {"molecule_chembl_id": "A", "smiles": "CCO"},
            {"molecule_chembl_id": "B", "smiles": "CCN"},
            {"molecule_chembl_id": "C", "smiles": "CCC"},
        ]
    )
    out = core.merge_and_pic50(bioactivities, compounds)
    assert set(out["molecule_chembl_id"]) == {"A"}


def test_draw_top_compounds_writes_png(tmp_path):
    rdkit = pytest.importorskip("rdkit")  # noqa: F841
    df = pd.DataFrame(
        [
            {"molecule_chembl_id": "A", "IC50": 1.0, "units": "nM",
             "smiles": "c1ccccc1O", "pIC50": 9.0},
            {"molecule_chembl_id": "B", "IC50": 10.0, "units": "nM",
             "smiles": "CCO", "pIC50": 8.0},
            {"molecule_chembl_id": "C", "IC50": 100.0, "units": "nM",
             "smiles": "CCN", "pIC50": 7.0},
        ]
    )
    out = tmp_path / "top.png"
    drawn = core.draw_top_compounds(df, top_n=3, image_size=100, out_path=str(out))
    assert drawn == 3
    assert out.exists()
    assert out.stat().st_size > 0


def test_fetch_compound_smiles_requires_client():
    try:
        import chembl_webresource_client  # noqa: F401
    except ImportError:
        pytest.skip("chembl_webresource_client not installed in this environment")
    assert callable(core.fetch_compound_smiles)
    # Empty input returns empty DF without hitting the network.
    out = core.fetch_compound_smiles([])
    assert out.empty
    assert list(out.columns) == ["molecule_chembl_id", "smiles"]
