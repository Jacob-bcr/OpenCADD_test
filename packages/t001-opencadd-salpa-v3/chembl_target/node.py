"""
chembl_target (v3) — BoCoFlow node wrapper.

Extends v1 with a BooleanParameter per ChEMBL target field plus an
'Extra fields' textbox. Unknown names are logged and dropped — never raised.
"""

import os
from datetime import datetime

from bocoflow_core.logger import log_message
from bocoflow_core.node import Node, NodeException, NodeResult

try:
    from bocoflow_core.stream_logger import stream_log
except ImportError:
    stream_log = lambda msg, **kw: log_message(msg)
from bocoflow_core.parameters import (
    BooleanParameter,
    FolderParameter,
    StringParameter,
)

try:
    from .core import (
        TARGET_FIELDS_DEFAULT,
        TARGET_FIELDS_OPTIONAL,
        fetch_targets_by_uniprot,
        pick_single_protein,
        select_fields,
        write_target_csv,
    )
except ImportError:
    try:
        from core import (
            TARGET_FIELDS_DEFAULT,
            TARGET_FIELDS_OPTIONAL,
            fetch_targets_by_uniprot,
            pick_single_protein,
            select_fields,
            write_target_csv,
        )
    except ImportError:
        TARGET_FIELDS_DEFAULT = (
            "target_chembl_id",
            "organism",
            "pref_name",
            "target_type",
        )
        TARGET_FIELDS_OPTIONAL = (
            "species_group_flag",
            "cross_references",
            "target_components",
            "score",
        )
        fetch_targets_by_uniprot = pick_single_protein = write_target_csv = None
        select_fields = None


def _field_options():
    opts = {}
    for name in TARGET_FIELDS_DEFAULT:
        opts[f"field_{name}"] = BooleanParameter(
            f"Field: {name}",
            default=True,
            docstring=(
                f"Include the '{name}' field in the ChEMBL target .only(...) "
                "selection. Default on (matches v1)."
            ),
        )
    for name in TARGET_FIELDS_OPTIONAL:
        opts[f"field_{name}"] = BooleanParameter(
            f"Field: {name}",
            default=False,
            docstring=(
                f"Include the '{name}' field in the ChEMBL target .only(...) "
                "selection. Default off."
            ),
        )
    return opts


class ChemblTarget(Node):
    """Look up a ChEMBL target by UniProt accession, with selectable fields."""

    category = "io"
    tags = ["chembl", "target", "uniprot", "cheminformatics"]

    OPTIONS = {
        "uniprot_id": StringParameter(
            "UniProt ID",
            default="P00533",
            docstring=(
                "UniProt accession of the target to look up in ChEMBL. "
                "Default P00533 is human EGFR."
            ),
        ),
        "case_name": StringParameter(
            "Case Name",
            default="",
            docstring=(
                "Identifier for this case. Empty = use UniProt ID lower-case."
            ),
        ),
        "output_dir": FolderParameter(
            "Output Directory",
            docstring=(
                "Base directory. Writes to <output_dir>/t001_opencadd/<case_name>/."
            ),
        ),
        **_field_options(),
        "extra_fields": StringParameter(
            "Extra fields (comma-separated)",
            default="",
            docstring=(
                "Additional ChEMBL target fields to include in .only(...). "
                "Comma- or semicolon-separated. Unknown names are logged and "
                "dropped; they never cause an error."
            ),
        ),
    }

    def execute(self, predecessor_data, flow_vars):
        log_message("Starting execution of ChemblTarget (v3)")
        stream_log("Starting ChEMBL target lookup", node_id=self.node_id, progress=0)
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

            checked = []
            for name in list(TARGET_FIELDS_DEFAULT) + list(TARGET_FIELDS_OPTIONAL):
                key = f"field_{name}"
                if key in flow_vars and bool(flow_vars[key].get_value()):
                    checked.append(name)
            extras_raw = flow_vars["extra_fields"].get_value() or ""
            fields, dropped = select_fields(checked, extras_raw)
            if dropped:
                log_message(
                    "Unknown target field(s) ignored (not in ChEMBL schema): "
                    + ", ".join(dropped)
                )
                stream_log(
                    "Dropped unknown target field(s): " + ", ".join(dropped),
                    node_id=self.node_id, progress=10,
                )
            log_message(
                f"Querying ChEMBL for UniProt {uniprot_id} with fields: {fields}"
            )
            stream_log(
                f"Querying ChEMBL for UniProt {uniprot_id}",
                node_id=self.node_id, progress=20,
            )

            def _on_retry(attempt: int, exc: BaseException, sleep_s: float) -> None:
                msg = (
                    f"ChEMBL responded with a transient error on attempt {attempt}/3; "
                    f"retrying in {sleep_s:.0f}s ({type(exc).__name__}: {str(exc)[:120]})"
                )
                log_message(msg)
                stream_log(msg, node_id=self.node_id, progress=25 + attempt * 10)

            df = fetch_targets_by_uniprot(uniprot_id, fields=fields, on_retry=_on_retry)
            stream_log(
                f"Received {len(df)} target rows from ChEMBL",
                node_id=self.node_id, progress=70,
            )
            hit = pick_single_protein(df)

            csv_path = os.path.join(case_dir, "target_info.csv")
            write_target_csv(df, csv_path)
            log_message(
                f"Wrote {len(df)} target rows to {csv_path}; "
                f"selected {hit.chembl_target_id} ({hit.pref_name})"
            )
            stream_log(
                f"Selected {hit.chembl_target_id} ({hit.pref_name})",
                node_id=self.node_id, progress=95,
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
            stream_log(result.message, node_id=self.node_id, progress=100)
            return result.to_json()

        except NodeException:
            raise
        except Exception as e:
            log_message(f"Error in ChemblTarget (v3): {e}")
            stream_log(f"ChEMBL target lookup failed: {e}",
                       node_id=self.node_id, progress=100)
            raise NodeException("chembl target lookup", str(e))
