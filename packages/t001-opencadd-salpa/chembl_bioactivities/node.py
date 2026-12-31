"""
chembl_bioactivities — BoCoFlow node wrapper.

 adds: field-level .only() checklist + Extra fields textbox, per-relation
checklist (default only '='), and an optional chembl_target_id override.
Required-for-cleanup fields are force-enabled; path-resolution bug fixed.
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
    FileParameterEdit,
    FolderParameter,
    StringParameter,
)

try:
    from .core import (
        BIOACTIVITY_FIELDS_DEFAULT,
        BIOACTIVITY_FIELDS_OPTIONAL,
        RELATIONS_KNOWN,
        fetch_bioactivities,
        load_frozen_bioactivities,
        select_fields,
        select_relations,
    )
except ImportError:
    try:
        from core import (
            BIOACTIVITY_FIELDS_DEFAULT,
            BIOACTIVITY_FIELDS_OPTIONAL,
            RELATIONS_KNOWN,
            fetch_bioactivities,
            load_frozen_bioactivities,
            select_fields,
            select_relations,
        )
    except ImportError:
        BIOACTIVITY_FIELDS_DEFAULT = (
            "activity_id",
            "assay_chembl_id",
            "assay_description",
            "assay_type",
            "molecule_chembl_id",
            "type",
            "standard_units",
            "relation",
            "standard_value",
            "target_chembl_id",
            "target_organism",
        )
        BIOACTIVITY_FIELDS_OPTIONAL = (
            "pchembl_value",
            "data_validity_comment",
            "upper_value",
            "canonical_smiles",
        )
        RELATIONS_KNOWN = ("=", "<", "<=", ">", ">=", "~")
        fetch_bioactivities = load_frozen_bioactivities = None
        select_fields = select_relations = None


def _relation_key(rel: str) -> str:
    """Build a safe option key for a relation string (= -> rel_eq, etc.)."""
    mapping = {"=": "rel_eq", "<": "rel_lt", "<=": "rel_le",
               ">": "rel_gt", ">=": "rel_ge", "~": "rel_tilde"}
    return mapping.get(rel, "rel_" + "".join(c if c.isalnum() else "_" for c in rel))


def _field_options():
    opts = {}
    for name in BIOACTIVITY_FIELDS_DEFAULT:
        opts[f"field_{name}"] = BooleanParameter(
            f"Field: {name}",
            default=True,
            docstring=(
                f"Include the '{name}' field in the ChEMBL activity .only(...). "
                "Default on (default)."
            ),
        )
    for name in BIOACTIVITY_FIELDS_OPTIONAL:
        opts[f"field_{name}"] = BooleanParameter(
            f"Field: {name}",
            default=False,
            docstring=(
                f"Include the '{name}' field in the ChEMBL activity .only(...). "
                "Default off."
            ),
        )
    return opts


def _relation_options():
    opts = {}
    for rel in RELATIONS_KNOWN:
        key = _relation_key(rel)
        opts[key] = BooleanParameter(
            f"Keep relation '{rel}'",
            default=(rel == "="),
            docstring=(
                f"Keep ChEMBL activity rows whose relation is '{rel}'. "
                "Default: only '=' is on."
            ),
        )
    return opts


class ChemblBioactivities(Node):
    """Fetch and filter ChEMBL bioactivities; with field & relation picks."""

    category = "io"
    tags = ["chembl", "bioactivity", "ic50", "cheminformatics"]

    OPTIONS = {
        "activity_type": StringParameter(
            "Activity Type",
            default="IC50",
            docstring="Standard activity type (talktorial default: IC50).",
        ),
        "units": StringParameter(
            "Standard Units",
            default="nM",
            docstring="Standard units to keep (talktorial default: nM).",
        ),
        "assay_type": StringParameter(
            "Assay Type",
            default="B",
            docstring="Assay type code (B = binding, F = functional).",
        ),
        "chembl_target_id_override": StringParameter(
            "ChEMBL target ID (override)",
            default="",
            docstring=(
                "Leave blank to use the target from the predecessor "
                "(ChEMBL Target Lookup). Fill it to override, or to run "
                "this node standalone if step 1 isn't available (e.g. "
                "during a ChEMBL outage). Example: CHEMBL203 for EGFR."
            ),
        ),
        "use_frozen_data": BooleanParameter(
            "Use frozen dataset",
            default=False,
            docstring="Read a bundled CSV instead of querying ChEMBL.",
        ),
        "frozen_data_file": FileParameterEdit(
            "Frozen dataset file",
            docstring="Path to a frozen bioactivities CSV. Used only when 'Use frozen dataset' is on.",
        ),
        "output_dir": FolderParameter(
            "Output Directory",
            docstring="Overrides the predecessor's working path if set.",
        ),
        **_relation_options(),
        **_field_options(),
        "extra_fields": StringParameter(
            "Extra fields (comma-separated)",
            default="",
            docstring=(
                "Additional ChEMBL activity fields to include in .only(...). "
                "Comma- or semicolon-separated. Unknown names are logged and "
                "dropped; they never cause an error."
            ),
        ),
    }

    def execute(self, predecessor_data, flow_vars):
        log_message("Starting execution of ChemblBioactivities")
        stream_log("Starting ChEMBL bioactivities fetch",
                   node_id=self.node_id, progress=0)
        try:
            result = NodeResult()
            result.metadata["execution_time"] = datetime.now().isoformat()

            predecessor = (
                predecessor_data[0]
                if predecessor_data and predecessor_data[0]
                else {}
            )
            override_target = (
                flow_vars["chembl_target_id_override"].get_value() or ""
            ).strip()
            predecessor_target = predecessor.get("chembl_target_id", "")
            chembl_target_id = override_target or predecessor_target
            if not chembl_target_id:
                raise NodeException(
                    "parameter",
                    "No chembl_target_id in predecessor data and no manual "
                    "override set. Either connect this node after ChEMBL "
                    "Target Lookup, or fill 'ChEMBL target ID (override)'.",
                )
            if override_target:
                source = "manual override"
            else:
                source = "predecessor"
            branch_msg = (
                f"Using ChEMBL target {chembl_target_id} (from {source})"
            )
            log_message(branch_msg)
            stream_log(branch_msg, node_id=self.node_id, progress=5)
            if override_target and predecessor_target and override_target != predecessor_target:
                log_message(
                    f"Override differs from predecessor "
                    f"({predecessor_target}); using override."
                )

            case_name = predecessor.get("case_name", chembl_target_id.lower())

            override_dir = (flow_vars["output_dir"].get_value() or "").strip()
            if override_dir:
                working_path = self.resolve_path(override_dir)
            else:
                raw_working_path = predecessor.get("working_path", "")
                if not raw_working_path:
                    raise NodeException(
                        "parameter",
                        "No working_path from predecessor and no Output "
                        "Directory override set.",
                    )
                working_path = self.resolve_path(raw_working_path)
            os.makedirs(working_path, exist_ok=True)

            activity_type = flow_vars["activity_type"].get_value() or "IC50"
            units = flow_vars["units"].get_value() or "nM"
            assay_type = flow_vars["assay_type"].get_value() or "B"
            use_frozen = bool(flow_vars["use_frozen_data"].get_value())
            frozen_file = flow_vars["frozen_data_file"].get_value()

            checked_rels = []
            for rel in RELATIONS_KNOWN:
                key = _relation_key(rel)
                if key in flow_vars and bool(flow_vars[key].get_value()):
                    checked_rels.append(rel)
            relations = select_relations(checked_rels)
            log_message(f"Relations kept: {relations}")

            checked = []
            for name in list(BIOACTIVITY_FIELDS_DEFAULT) + list(BIOACTIVITY_FIELDS_OPTIONAL):
                key = f"field_{name}"
                if key in flow_vars and bool(flow_vars[key].get_value()):
                    checked.append(name)
            extras_raw = flow_vars["extra_fields"].get_value() or ""
            fields, dropped, forced = select_fields(checked, extras_raw)
            if dropped:
                log_message(
                    "Unknown bioactivity field(s) ignored (not in ChEMBL schema): "
                    + ", ".join(dropped)
                )
            if forced:
                log_message(
                    "Fields required by cleanup force-enabled despite checkbox "
                    "state: " + ", ".join(forced)
                )
            log_message(f"Using ChEMBL target {chembl_target_id}; fields={fields}")
            bioact_cache = os.path.join(working_path, "bioactivities_raw_cache.csv")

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
                stream_log(f"Reading frozen file {os.path.basename(frozen_path)}",
                           node_id=self.node_id, progress=40)
                df = load_frozen_bioactivities(
                    frozen_path, chembl_target_id, units=units, relations=relations
                )
            else:
                log_message(
                    f"Querying ChEMBL for {activity_type} bioactivities against "
                    f"{chembl_target_id} (units={units}, assay={assay_type})"
                )
                stream_log(
                    f"Querying ChEMBL for {activity_type} on {chembl_target_id} "
                    f"(page size 100 with per-page retry)",
                    node_id=self.node_id, progress=15,
                )

                def _on_page(rows_so_far: int, next_offset: int,
                             total: "int | None") -> None:
                    if total:
                        pct = 15 + int(70 * min(next_offset / total, 1.0))
                        msg = f"Fetched {rows_so_far} / {total} rows"
                    else:
                        pct = min(85, 15 + rows_so_far // 50)
                        msg = f"Fetched {rows_so_far} rows (total unknown)"
                    stream_log(msg, node_id=self.node_id, progress=pct)

                def _on_retry(attempt: int, exc: BaseException, sleep_s: float) -> None:
                    msg = (
                        f"ChEMBL transient error on attempt {attempt}/3; "
                        f"retrying in {sleep_s:.0f}s "
                        f"({type(exc).__name__}: {str(exc)[:120]})"
                    )
                    log_message(msg)
                    stream_log(msg, node_id=self.node_id, progress=20)

                def _on_resume(cached_count: int) -> None:
                    msg = (
                        f"Resuming from on-disk cache: {cached_count} rows "
                        f"already saved; fetch will continue from offset {cached_count}"
                    )
                    log_message(msg)
                    stream_log(msg, node_id=self.node_id, progress=15)

                df = fetch_bioactivities(
                    chembl_target_id,
                    activity_type=activity_type,
                    units=units,
                    relations=relations,
                    assay_type=assay_type,
                    fields=fields,
                    cache_path=bioact_cache,
                    on_page=_on_page,
                    on_retry=_on_retry,
                    on_resume=_on_resume,
                )

            csv_path = os.path.join(working_path, "bioactivities.csv")
            df.to_csv(csv_path, index=False)
            log_message(f"Wrote {len(df)} bioactivity rows to {csv_path}")
            stream_log(f"Wrote {len(df)} cleaned rows to bioactivities.csv",
                       node_id=self.node_id, progress=95)

            # The raw cache is a resume aid, not a durable output.
            # Only delete it on a clean full fetch (not on frozen-data runs,
            # where the cache was never written in the first place).
            try:
                if os.path.exists(bioact_cache):
                    os.remove(bioact_cache)
                    log_message(f"Removed resume cache {bioact_cache}")
            except Exception as e:
                log_message(f"Could not remove resume cache: {e}")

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
                    "relations_used": relations,
                }
            )
            result.success = True
            result.message = (
                f"Collected {len(df)} {activity_type} bioactivities ({units}) "
                f"for {chembl_target_id} with relations {relations}."
            )
            stream_log(result.message, node_id=self.node_id, progress=100)
            return result.to_json()

        except NodeException:
            raise
        except Exception as e:
            log_message(f"Error in ChemblBioactivities: {e}")
            stream_log(f"ChEMBL bioactivities failed: {e}",
                       node_id=self.node_id, progress=100)
            raise NodeException("chembl bioactivities", str(e))
