"""Unit tests for chembl_compounds_merge/core.py (v3) — no network calls."""

import os
import sys

import pandas as pd
import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import core  # noqa: E402


def test_convert_ic50_to_pic50_sanity():
    assert core.convert_ic50_to_pic50(1.0) == pytest.approx(9.0)
    assert core.convert_ic50_to_pic50(1000.0) == pytest.approx(6.0)


def test_convert_ic50_to_pic50_rejects_non_positive():
    with pytest.raises(ValueError):
        core.convert_ic50_to_pic50(0.0)


def test_merge_and_pic50_inner_join_and_sort():
    bioactivities = pd.DataFrame(
        [
            {"molecule_chembl_id": "A", "IC50": 1.0, "units": "nM"},
            {"molecule_chembl_id": "B", "IC50": 1000.0, "units": "nM"},
            {"molecule_chembl_id": "C", "IC50": 10.0, "units": "nM"},
            {"molecule_chembl_id": "D", "IC50": 50.0, "units": "nM"},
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
    assert list(out["molecule_chembl_id"]) == ["A", "C", "B"]


def test_merge_and_pic50_empty_returns_empty_schema():
    out = core.merge_and_pic50(pd.DataFrame(), pd.DataFrame())
    assert out.empty
    assert list(out.columns) == ["molecule_chembl_id", "IC50", "units", "smiles", "pIC50"]


def test_draw_top_compounds_writes_png(tmp_path):
    pytest.importorskip("rdkit")
    df = pd.DataFrame(
        [
            {"molecule_chembl_id": "A", "IC50": 1.0, "units": "nM",
             "smiles": "c1ccccc1O", "pIC50": 9.0},
            {"molecule_chembl_id": "B", "IC50": 10.0, "units": "nM",
             "smiles": "CCO", "pIC50": 8.0},
        ]
    )
    out = tmp_path / "top.png"
    drawn = core.draw_top_compounds(df, top_n=2, image_size=100, out_path=str(out))
    assert drawn == 2
    assert out.exists()


def test_fetch_compound_smiles_requires_client():
    try:
        import chembl_webresource_client  # noqa: F401
    except ImportError:
        pytest.skip("chembl_webresource_client not installed")
    out = core.fetch_compound_smiles([])
    assert out.empty
