"""
chembl_compounds_merge — BoCoFlow node wrapper.

Reads bioactivities.csv (from chembl_bioactivities), fetches canonical SMILES
for every molecule, merges the tables, computes pIC50 = 9 - log10(IC50 [nM]),
writes the final compounds CSV and renders the top-N compounds by pIC50 as a
grid PNG. Equivalent to the last two sections of TeachOpenCADD T001.
"""

import os
from datetime import datetime

import pandas as pd

from bocoflow_core.logger import log_message
from bocoflow_core.node import Node, NodeException, NodeResult
from bocoflow_core.parameters import (
    FolderParameter,
    IntegerParameter,
    StringParameter,
)

try:
    from .core import (
        draw_top_compounds,
        fetch_compound_smiles,
        merge_and_pic50,
    )
except ImportError:
    try:
        from core import (
            draw_top_compounds,
            fetch_compound_smiles,
            merge_and_pic50,
        )
    except ImportError:
        draw_top_compounds = fetch_compound_smiles = merge_and_pic50 = None


class ChemblCompoundsMerge(Node):
    """Fetch SMILES, merge with bioactivities, compute pIC50, draw top-N.

    Input: predecessor data from chembl_bioactivities (bioactivities_file,
    working_path, case_name, chembl_target_id).
    Output: ``<output_filename>`` (default compounds.csv) and
    ``top_compounds.png`` in the case folder, plus data (compounds_file,
    top_image, num_compounds, working_path, case_name).
    """

    category = "io"
    tags = ["chembl", "rdkit", "pic50", "cheminformatics"]

    OPTIONS = {
        "top_n": IntegerParameter(
            "Top N compounds to draw",
            default=3,
            docstring=(
                "Number of highest-pIC50 compounds to render in the grid "
                "image. Fewer are drawn if the dataset is smaller."
            ),
        ),
        "image_size": IntegerParameter(
            "Per-molecule image size (px)",
            default=300,
            docstring="Edge length (pixels) of each molecule in the grid image.",
        ),
        "output_filename": StringParameter(
            "Output CSV filename",
            default="compounds.csv",
            docstring=(
                "Name of the merged compounds CSV written into the case folder."
            ),
        ),
        "output_dir": FolderParameter(
            "Output Directory",
            docstring=(
                "Overrides the working path from the predecessor if set. Leave "
                "empty to reuse the case folder."
            ),
        ),
    }

    def execute(self, predecessor_data, flow_vars):
        log_message("Starting execution of ChemblCompoundsMerge")
        try:
            result = NodeResult()
            result.metadata["execution_time"] = datetime.now().isoformat()

            predecessor = (
                predecessor_data[0]
                if predecessor_data and predecessor_data[0]
                else {}
            )
            bioactivities_file = predecessor.get("bioactivities_file")
            if not bioactivities_file:
                raise NodeException(
                    "parameter",
                    "No bioactivities_file in predecessor data. Connect this "
                    "node after ChEMBL Bioactivities.",
                )
            case_name = predecessor.get("case_name", "target")
            chembl_target_id = predecessor.get("chembl_target_id", "")

            override = (flow_vars["output_dir"].get_value() or "").strip()
            if override:
                working_path = self.resolve_path(override)
            else:
                working_path = predecessor.get("working_path", "")
                if not working_path:
                    raise NodeException(
                        "parameter",
                        "No working_path from predecessor and no Output Directory "
                        "override set.",
                    )
            os.makedirs(working_path, exist_ok=True)

            top_n = int(flow_vars["top_n"].get_value() or 3)
            image_size = int(flow_vars["image_size"].get_value() or 300)
            output_filename = (
                flow_vars["output_filename"].get_value() or "compounds.csv"
            )

            bio_path = self.resolve_path(bioactivities_file)
            bioactivities = pd.read_csv(bio_path)
            if "IC50" not in bioactivities.columns and "standard_value" in bioactivities.columns:
                bioactivities = bioactivities.rename(
                    columns={"standard_value": "IC50"}
                )
            log_message(f"Loaded {len(bioactivities)} bioactivities from {bio_path}")

            ids = (
                bioactivities["molecule_chembl_id"].dropna().unique().tolist()
                if "molecule_chembl_id" in bioactivities.columns
                else []
            )
            if not ids:
                raise NodeException(
                    "execution",
                    "No molecule_chembl_id values in the bioactivities CSV.",
                )
            log_message(f"Fetching canonical SMILES for {len(ids)} molecules")
            compounds = fetch_compound_smiles(ids)
            log_message(f"Received SMILES for {len(compounds)} molecules")

            merged = merge_and_pic50(bioactivities, compounds)
            csv_path = os.path.join(working_path, output_filename)
            merged.to_csv(csv_path, index=False)
            log_message(f"Wrote {len(merged)} merged compound rows to {csv_path}")

            image_path = ""
            num_drawn = 0
            if len(merged) > 0:
                image_path = os.path.join(working_path, "top_compounds.png")
                num_drawn = draw_top_compounds(merged, top_n, image_size, image_path)
                if num_drawn == 0:
                    image_path = ""
                else:
                    log_message(
                        f"Drew top-{num_drawn} compounds to {image_path}"
                    )

            result.files["output"]["compounds"] = self.format_output_path(csv_path)
            if image_path:
                result.files["output"]["top_image"] = self.format_output_path(
                    image_path
                )
            result.data.update(
                {
                    "case_name": case_name,
                    "chembl_target_id": chembl_target_id,
                    "compounds_file": self.format_output_path(csv_path),
                    "top_image": self.format_output_path(image_path) if image_path else "",
                    "num_compounds": int(len(merged)),
                    "num_top_drawn": int(num_drawn),
                    "working_path": self.format_output_path(working_path),
                }
            )
            result.success = True
            result.message = (
                f"Wrote {len(merged)} compounds with pIC50; "
                f"top-{num_drawn} drawn to top_compounds.png."
                if num_drawn
                else f"Wrote {len(merged)} compounds with pIC50; no image drawn."
            )
            return result.to_json()

        except NodeException:
            raise
        except Exception as e:
            log_message(f"Error in ChemblCompoundsMerge: {e}")
            raise NodeException("chembl compounds merge", str(e))
