"""
chembl_bioactivities — BoCoFlow node wrapper.

Fetches bioactivity records for a ChEMBL target (from the predecessor node)
and writes a cleaned bioactivities.csv into the case folder. Supports an
optional frozen-dataset mode for reproducible runs (talktorial T001's
"Freeze bioactivity data to ChEMBL 27" step).
"""

import os
from datetime import datetime

from bocoflow_core.logger import log_message
from bocoflow_core.node import Node, NodeException, NodeResult
from bocoflow_core.parameters import (
    BooleanParameter,
    FileParameterEdit,
    FolderParameter,
    StringParameter,
)

try:
    from .core import fetch_bioactivities, load_frozen_bioactivities
except ImportError:
    try:
        from core import fetch_bioactivities, load_frozen_bioactivities
    except ImportError:
        fetch_bioactivities = load_frozen_bioactivities = None


class ChemblBioactivities(Node):
    """Fetch and filter ChEMBL bioactivities for the target from the predecessor.

    Output columns after cleaning match the talktorial: activity_id,
    assay_chembl_id, assay_description, assay_type, molecule_chembl_id,
    type, relation, target_chembl_id, target_organism, IC50, units.

    Input: predecessor data from chembl_target (chembl_target_id,
    working_path, case_name).
    Output: bioactivities.csv plus data (bioactivities_file,
    num_activities, working_path, case_name, chembl_target_id).
    """

    category = "io"
    tags = ["chembl", "bioactivity", "ic50", "cheminformatics"]

    OPTIONS = {
        "activity_type": StringParameter(
            "Activity Type",
            default="IC50",
            docstring="Standard activity type to filter on (talktorial default: IC50).",
        ),
        "units": StringParameter(
            "Standard Units",
            default="nM",
            docstring="Standard units to keep (talktorial default: nM).",
        ),
        "assay_type": StringParameter(
            "Assay Type",
            default="B",
            docstring=(
                "Assay type code (B = binding assay, F = functional, etc.). "
                "The talktorial uses B."
            ),
        ),
        "use_frozen_data": BooleanParameter(
            "Use frozen dataset",
            default=False,
            docstring=(
                "When on, read bioactivities from the local CSV/CSV.zip below "
                "instead of querying ChEMBL. Mirrors the talktorial's ChEMBL 27 "
                "frozen file (EGFR_bioactivities_CHEMBL27.csv.zip) for "
                "reproducible runs."
            ),
        ),
        "frozen_data_file": FileParameterEdit(
            "Frozen dataset file",
            docstring=(
                "Path to a frozen bioactivities CSV (or zipped CSV). Only used "
                "when 'Use frozen dataset' is on."
            ),
        ),
        "output_dir": FolderParameter(
            "Output Directory",
            docstring=(
                "Overrides the working path from the predecessor if set. Leave "
                "empty to reuse the case folder created by ChEMBL Target Lookup."
            ),
        ),
    }

    def execute(self, predecessor_data, flow_vars):
        log_message("Starting execution of ChemblBioactivities")
        try:
            result = NodeResult()
            result.metadata["execution_time"] = datetime.now().isoformat()

            predecessor = (
                predecessor_data[0]
                if predecessor_data and predecessor_data[0]
                else {}
            )
            chembl_target_id = predecessor.get("chembl_target_id")
            if not chembl_target_id:
                raise NodeException(
                    "parameter",
                    "No chembl_target_id in predecessor data. Connect this node "
                    "after ChEMBL Target Lookup.",
                )
            case_name = predecessor.get("case_name", "target")

            # Resolve the working directory.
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

            activity_type = flow_vars["activity_type"].get_value() or "IC50"
            units = flow_vars["units"].get_value() or "nM"
            assay_type = flow_vars["assay_type"].get_value() or "B"
            use_frozen = bool(flow_vars["use_frozen_data"].get_value())
            frozen_file = flow_vars["frozen_data_file"].get_value()

            if use_frozen:
                if not frozen_file:
                    raise NodeException(
                        "parameter",
                        "'Use frozen dataset' is on but no file was given.",
                    )
                frozen_path = self.resolve_path(frozen_file)
                if not os.path.exists(frozen_path):
                    raise NodeException(
                        "parameter",
                        f"Frozen bioactivities file not found: {frozen_path}",
                    )
                log_message(f"Reading frozen bioactivities from {frozen_path}")
                df = load_frozen_bioactivities(
                    frozen_path, chembl_target_id, units=units
                )
            else:
                log_message(
                    f"Querying ChEMBL for {activity_type} bioactivities "
                    f"against {chembl_target_id} (units={units}, assay={assay_type})"
                )
                df = fetch_bioactivities(
                    chembl_target_id,
                    activity_type=activity_type,
                    units=units,
                    assay_type=assay_type,
                )

            csv_path = os.path.join(working_path, "bioactivities.csv")
            df.to_csv(csv_path, index=False)
            log_message(f"Wrote {len(df)} bioactivity rows to {csv_path}")

            result.files["output"]["bioactivities"] = self.format_output_path(csv_path)
            result.data.update(
                {
                    "case_name": case_name,
                    "chembl_target_id": chembl_target_id,
                    "uniprot_id": predecessor.get("uniprot_id", ""),
                    "target_name": predecessor.get("target_name", ""),
                    "bioactivities_file": self.format_output_path(csv_path),
                    "num_activities": int(len(df)),
                    "working_path": self.format_output_path(working_path),
                }
            )
            result.success = True
            result.message = (
                f"Collected {len(df)} {activity_type} bioactivities "
                f"({units}) for {chembl_target_id}."
            )
            return result.to_json()

        except NodeException:
            raise
        except Exception as e:
            log_message(f"Error in ChemblBioactivities: {e}")
            raise NodeException("chembl bioactivities", str(e))
