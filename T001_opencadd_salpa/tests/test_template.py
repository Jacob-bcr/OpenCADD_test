"""Smoke tests for the bundled workflow template."""

import json
import os
from pathlib import Path


PKG_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = PKG_ROOT / "workflows" / "t001-opencadd-pipeline.json"


def _load_template():
    with open(TEMPLATE_PATH) as f:
        return json.load(f)


def test_template_parses_as_json():
    data = _load_template()
    assert data["version"] == "2.0"


def test_template_declares_three_nodes_two_edges():
    data = _load_template()
    assert data["metadata"]["nodeCount"] == 3
    assert data["metadata"]["edgeCount"] == 2
    assert len(data["graph"]["nodes"]) == 3
    assert len(data["graph"]["links"]) == 2


def test_template_node_order_is_target_bio_merge():
    data = _load_template()
    keys = [n["node_key"] for n in data["graph"]["nodes"]]
    assert keys == ["ChemblTarget", "ChemblBioactivities", "ChemblCompoundsMerge"]


def test_template_links_form_a_chain():
    data = _load_template()
    links = data["graph"]["links"]
    nodes = {n["node_id"]: n["node_key"] for n in data["graph"]["nodes"]}
    chain = [nodes[links[0]["source"]], nodes[links[0]["target"]], nodes[links[1]["target"]]]
    assert chain == ["ChemblTarget", "ChemblBioactivities", "ChemblCompoundsMerge"]
    assert links[0]["target"] == links[1]["source"]


def test_template_declares_uniprot_id_input():
    data = _load_template()
    inputs = data["template_info"]["inputs"]
    assert len(inputs) == 1
    assert inputs[0]["option"] == "uniprot_id"
    assert inputs[0]["kind"] == "uniprot_id"


def test_template_default_uniprot_is_p00533():
    data = _load_template()
    target_node = next(
        n for n in data["graph"]["nodes"] if n["node_key"] == "ChemblTarget"
    )
    assert target_node["options"]["uniprot_id"] == "P00533"


def test_every_node_runs_in_shared_env():
    data = _load_template()
    for node in data["graph"]["nodes"]:
        assert node["ENVIRONMENT"]["type"] == "pixi"
        assert node["ENVIRONMENT"]["name"] == "t001_opencadd_salpa"


def test_every_node_status_configured():
    """Every step should be stored as configured — no step needs setup before running."""
    data = _load_template()
    for node in data["graph"]["nodes"]:
        assert node["status"] == "configured"
    for model in data["react"]["layers"][1]["models"].values():
        assert model["options"]["status"] == "configured"


def test_package_toml_lists_all_three_nodes():
    pkg_toml = PKG_ROOT / "package.toml"
    text = pkg_toml.read_text()
    for name in ("chembl_target", "chembl_bioactivities", "chembl_compounds_merge"):
        assert name in text


def test_every_node_has_meta_and_core_and_node_py():
    for name in ("chembl_target", "chembl_bioactivities", "chembl_compounds_merge"):
        node_dir = PKG_ROOT / name
        assert (node_dir / "meta.toml").exists(), f"{name}/meta.toml missing"
        assert (node_dir / "core.py").exists(), f"{name}/core.py missing"
        assert (node_dir / "node.py").exists(), f"{name}/node.py missing"


def test_node_classes_match_meta_toml():
    """The class_name in each meta.toml must appear in that node's node.py."""
    for name, class_name in (
        ("chembl_target", "ChemblTarget"),
        ("chembl_bioactivities", "ChemblBioactivities"),
        ("chembl_compounds_merge", "ChemblCompoundsMerge"),
    ):
        node_py = (PKG_ROOT / name / "node.py").read_text()
        assert f"class {class_name}(Node)" in node_py, (
            f"{name}/node.py does not define {class_name}"
        )
        meta = (PKG_ROOT / name / "meta.toml").read_text()
        assert f'class_name = "{class_name}"' in meta
