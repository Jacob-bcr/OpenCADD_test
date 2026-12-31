"""Unit tests for chembl_target/core.py (v2) — no network calls."""

import os
import sys

import pandas as pd
import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import core  # noqa: E402


def _make_df(rows):
    return pd.DataFrame(rows)


def test_select_fields_defaults_only():
    sel, dropped = core.select_fields(list(core.TARGET_FIELDS_DEFAULT), "")
    assert set(sel) == set(core.TARGET_FIELDS_DEFAULT)
    assert dropped == []


def test_select_fields_required_forced_on_even_when_not_ticked():
    sel, _ = core.select_fields([], "")
    for required in core.TARGET_FIELDS_REQUIRED:
        assert required in sel


def test_select_fields_merges_extras():
    sel, dropped = core.select_fields(
        list(core.TARGET_FIELDS_DEFAULT), "tax_id, score"
    )
    assert "tax_id" in sel
    assert "score" in sel
    assert dropped == []


def test_select_fields_drops_unknown_extras():
    sel, dropped = core.select_fields(
        list(core.TARGET_FIELDS_DEFAULT), "not_a_field, pref_name, ; ,foo_bar"
    )
    assert "pref_name" in sel
    assert "not_a_field" in dropped
    assert "foo_bar" in dropped
    assert "not_a_field" not in sel


def test_select_fields_whitespace_and_semicolon_separators():
    sel, dropped = core.select_fields([], "  score ;  tax_id , ,")
    assert "score" in sel
    assert "tax_id" in sel
    assert dropped == []


def test_select_fields_no_duplicates():
    sel, _ = core.select_fields(
        ["target_chembl_id", "target_chembl_id", "organism"],
        "organism, target_chembl_id",
    )
    assert sel.count("target_chembl_id") == 1
    assert sel.count("organism") == 1


def test_pick_single_protein_prefers_single_protein_row():
    df = _make_df(
        [
            {"target_chembl_id": "CHEMBL999", "pref_name": "fusion", "organism": "H.s.", "target_type": "PROTEIN COMPLEX"},
            {"target_chembl_id": "CHEMBL203", "pref_name": "EGFR", "organism": "H.s.", "target_type": "SINGLE PROTEIN"},
        ]
    )
    hit = core.pick_single_protein(df)
    assert hit.chembl_target_id == "CHEMBL203"


def test_pick_single_protein_without_target_type_column():
    df = _make_df([{"target_chembl_id": "CHEMBL888", "pref_name": "x", "organism": "H.s."}])
    hit = core.pick_single_protein(df)
    assert hit.chembl_target_id == "CHEMBL888"


def test_write_target_csv_roundtrip(tmp_path):
    df = _make_df([{"target_chembl_id": "CHEMBL203", "pref_name": "EGFR"}])
    path = tmp_path / "t.csv"
    core.write_target_csv(df, str(path))
    reread = pd.read_csv(path)
    assert reread.loc[0, "target_chembl_id"] == "CHEMBL203"


def test_fetch_targets_by_uniprot_requires_client():
    try:
        import chembl_webresource_client  # noqa: F401
    except ImportError:
        pytest.skip("chembl_webresource_client not installed")
    assert callable(core.fetch_targets_by_uniprot)
