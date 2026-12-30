"""
chembl_target — BoCoFlow node wrapper.

Looks up a ChEMBL target by UniProt accession. The talktorial T001 pattern:
UniProt ID -> list of ChEMBL targets -> first SINGLE PROTEIN hit.

Input: optional predecessor data (unused; node 1).
Output: target_info.csv + data (chembl_target_id, target_name, organism,
working_path, case_name) consumed by chembl_bioactivities.
"""

import os
from datetime import datetime

from bocoflow_core.logger import log_message
from bocoflow_core.node import Node, NodeException, NodeResult
from bocoflow_core.parameters import (
    FolderParameter,
    StringParameter,
)

try:
    from .core import (
        fetch_targets_by_uniprot,
        pick_single_protein,
        write_target_csv,
    )
except ImportError:
    # node_runner puts the node's directory on sys.path and imports node.py as a
    # top-level module, so there is no package for `.core` to be relative to.
    try:
        from core import (
            fetch_targets_by_uniprot,
            pick_single_protein,
            write_target_csv,
        )
    except ImportError:
        # Server environment: chembl client not installed. OPTIONS still load.
        fetch_targets_by_uniprot = pick_single_protein = write_target_csv = None


class ChemblTarget(Node):
    """Look up a ChEMBL target by UniProt accession.

    The node queries ChEMBL for every target linked to the given UniProt
    accession, keeps the full hit table on disk as ``target_info.csv`` and
    passes the first SINGLE PROTEIN hit's identifier downstream.

    Input: ignored (this is a source node).
    Output: ``target_info.csv`` plus data: case_name, uniprot_id,
    chembl_target_id, target_name, target_organism, working_path.
    """

    category = "io"
    tags = ["chembl", "target", "uniprot", "cheminformatics"]

    OPTIONS = {
        "uniprot_id": StringParameter(
            "UniProt ID",
            default="P00533",
            docstring=(
                "UniProt accession of the target to look up in ChEMBL. "
                "Default P00533 is human EGFR, the talktorial T001 demo target."
            ),
        ),
        "case_name": StringParameter(
            "Case Name",
            default="",
            docstring=(
                "Identifier for this case. Leave empty to use the UniProt ID in "
                "lower case. Everything downstream writes under this folder."
            ),
        ),
        "output_dir": FolderParameter(
            "Output Directory",
            docstring=(
                "Base directory. The node writes to "
                "<output_dir>/t001_opencadd/<case_name>/."
            ),
        ),
    }

    def execute(self, predecessor_data, flow_vars):
        log_message("Starting execution of ChemblTarget")
        try:
            result = NodeResult()
            result.metadata["execution_time"] = datetime.now().isoformat()

            uniprot_id = (flow_vars["uniprot_id"].get_value() or "P00533").strip().upper()
            case_name = (flow_vars["case_name"].get_value() or "").strip()
            output_dir = self.resolve_path(flow_vars["output_dir"].get_value() or ".")

            if not case_name:
                case_name = uniprot_id.lower()

            case_dir = os.path.join(output_dir, "t001_opencadd", case_name)
            os.makedirs(case_dir, exist_ok=True)

            log_message(f"Querying ChEMBL for UniProt accession {uniprot_id}")
            df = fetch_targets_by_uniprot(uniprot_id)
            hit = pick_single_protein(df)

            csv_path = os.path.join(case_dir, "target_info.csv")
            write_target_csv(df, csv_path)
            log_message(
                f"Wrote {len(df)} target rows to {csv_path}; "
                f"selected {hit.chembl_target_id} ({hit.pref_name})"
            )

            result.files["output"]["target_info"] = self.format_output_path(csv_path)
            result.data.update(
                {
                    "case_name": case_name,
                    "uniprot_id": uniprot_id,
                    "chembl_target_id": hit.chembl_target_id,
                    "target_name": hit.pref_name,
                    "target_organism": hit.organism,
                    "target_type": hit.target_type,
                    "working_path": self.format_output_path(case_dir),
                }
            )
            result.success = True
            result.message = (
                f"Target {hit.chembl_target_id} ({hit.pref_name}) selected "
                f"from {len(df)} hits for UniProt {uniprot_id}."
            )
            return result.to_json()

        except NodeException:
            raise
        except Exception as e:
            log_message(f"Error in ChemblTarget: {e}")
            raise NodeException("chembl target lookup", str(e))
