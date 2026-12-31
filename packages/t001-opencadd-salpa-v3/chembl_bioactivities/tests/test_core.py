"""Unit tests for chembl_bioactivities/core.py (v2) — no network calls."""

import os
import sys

import pandas as pd
import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

import core  # noqa: E402


def _raw_rows():
    return [
        {
            "activity_id": 1, "assay_chembl_id": "A1", "assay_description": "x",
            "assay_type": "B", "molecule_chembl_id": "M1", "type": "IC50",
            "standard_units": "nM", "relation": "=", "standard_value": 0.75,
            "target_chembl_id": "T", "target_organism": "H.s.",
        },
        {
            "activity_id": 2, "assay_chembl_id": "A2", "assay_description": "x",
            "assay_type": "B", "molecule_chembl_id": "M1", "type": "IC50",
            "standard_units": "nM", "relation": "=", "standard_value": 1.2,
            "target_chembl_id": "T", "target_organism": "H.s.",
        },
        {
            "activity_id": 3, "assay_chembl_id": "A3", "assay_description": "x",
            "assay_type": "B", "molecule_chembl_id": "M2", "type": "IC50",
            "standard_units": "uM", "relation": "=", "standard_value": 0.5,
            "target_chembl_id": "T", "target_organism": "H.s.",
        },
        {
            "activity_id": 4, "assay_chembl_id": "A4", "assay_description": "x",
            "assay_type": "B", "molecule_chembl_id": "M3", "type": "IC50",
            "standard_units": "nM", "relation": "<", "standard_value": 42.0,
            "target_chembl_id": "T", "target_organism": "H.s.",
        },
        {
            "activity_id": 5, "assay_chembl_id": "A5", "assay_description": "x",
            "assay_type": "B", "molecule_chembl_id": "M4", "type": "IC50",
            "standard_units": "nM", "relation": "=", "standard_value": 7.5,
            "target_chembl_id": "T", "target_organism": "H.s.",
        },
    ]


def test_select_fields_defaults():
    sel, dropped, forced = core.select_fields(list(core.BIOACTIVITY_FIELDS_DEFAULT), "")
    assert set(core.BIOACTIVITY_FIELDS_REQUIRED).issubset(set(sel))
    assert dropped == []
    assert forced == []


def test_select_fields_forces_required_when_unticked():
    sel, _, forced = core.select_fields(["activity_id"], "")
    assert "molecule_chembl_id" in sel
    assert "standard_value" in sel
    assert "standard_units" in sel
    assert "relation" in sel
    assert "molecule_chembl_id" in forced
    assert "standard_value" in forced


def test_select_fields_drops_unknown_extras():
    sel, dropped, _ = core.select_fields(
        list(core.BIOACTIVITY_FIELDS_DEFAULT),
        "pchembl_value, not_a_real_field,  canonical_smiles ",
    )
    assert "pchembl_value" in sel
    assert "canonical_smiles" in sel
    assert "not_a_real_field" in dropped
    assert "not_a_real_field" not in sel


def test_select_relations_defaults_to_equals_when_empty():
    assert core.select_relations([]) == ["="]


def test_select_relations_dedupes_and_validates():
    assert core.select_relations(["=", "=", "<", "foo", ""]) == ["=", "<"]


def test_select_relations_all():
    out = core.select_relations(list(core.RELATIONS_KNOWN))
    assert out == list(core.RELATIONS_KNOWN)


def test_clean_bioactivities_filters_units_and_dedupes():
    df = pd.DataFrame(_raw_rows())
    cleaned = core.clean_bioactivities(df, units="nM", relations=["="])
    # Keep nM + relation '=' rows. M1 dedupes, M3 dropped (relation '<'),
    # M2 dropped (uM). Remaining: M1 (first), M4.
    assert set(cleaned["molecule_chembl_id"]) == {"M1", "M4"}
    assert "IC50" in cleaned.columns
    assert (cleaned["units"] == "nM").all()


def test_clean_bioactivities_multi_relation_keeps_less_than():
    df = pd.DataFrame(_raw_rows())
    cleaned = core.clean_bioactivities(df, units="nM", relations=["=", "<"])
    assert set(cleaned["molecule_chembl_id"]) == {"M1", "M3", "M4"}


def test_load_frozen_filters_by_target(tmp_path):
    rows = _raw_rows()
    rows.append(dict(rows[-1], activity_id=99, molecule_chembl_id="OTHER",
                     target_chembl_id="T_OTHER"))
    path = tmp_path / "frozen.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    out = core.load_frozen_bioactivities(str(path), "T", units="nM", relations=["="])
    assert "OTHER" not in set(out["molecule_chembl_id"])
    assert (out["target_chembl_id"] == "T").all()


def test_activity_filter_kwargs_single_vs_multi_relation():
    k1 = core._activity_filter_kwargs("CHEMBL203", "IC50", "B", ["="])
    assert k1["relation"] == "="
    assert "relation__in" not in k1
    k2 = core._activity_filter_kwargs("CHEMBL203", "IC50", "B", ["=", "<"])
    assert k2["relation__in"] == ["=", "<"]
    assert "relation" not in k2


def test_fetch_bioactivities_requires_client():
    try:
        import chembl_webresource_client  # noqa: F401
    except ImportError:
        pytest.skip("chembl_webresource_client not installed")
    assert callable(core.fetch_bioactivities)
