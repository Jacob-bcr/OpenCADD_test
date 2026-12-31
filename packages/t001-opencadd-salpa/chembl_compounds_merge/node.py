"""
chembl_compounds_merge — BoCoFlow node wrapper.

Same logic as 1.0.1: fetch SMILES, merge, pIC50, top-N PNG.
Predecessor working_path is resolved through self.resolve_path() so the
rel:... form works on Windows (prior bug).
"""

import os
from datetime import datetime

import pandas as pd

from bocoflow_core.logger import log_message
from bocoflow_core.node import Node, NodeException, NodeResult

try:
    from bocoflow_core.stream_logger import stream_log
except ImportError:
    stream_log = lambda msg, **kw: log_message(msg)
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
    """Fetch SMILES, merge with bioactivities, compute pIC50, draw top-N."""

    category = "io"
    tags = ["chembl", "rdkit", "pic50", "cheminformatics"]

    OPTIONS = {
        "top_n": IntegerParameter(
            "Top N compounds to draw",
            default=3,
            docstring="Number of highest-pIC50 compounds to render in the grid image.",
        ),
        "image_size": IntegerParameter(
            "Per-molecule image size (px)",
            default=300,
            docstring="Edge length (pixels) of each molecule in the grid image.",
        ),
        "output_filename": StringParameter(
            "Output CSV filename",
            default="compounds.csv",
            docstring="Name of the merged compounds CSV written into the case folder.",
        ),
        "output_dir": FolderParameter(
            "Output Directory",
            docstring="Overrides the working path from the predecessor if set.",
        ),
    }

    def execute(self, predecessor_data, flow_vars):
        log_message("Starting execution of ChemblCompoundsMerge")
        stream_log("Starting compounds fetch & merge",
                   node_id=self.node_id, progress=0)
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
                raw_working_path = predecessor.get("working_path", "")
                if not raw_working_path:
                    raise NodeException(
                        "parameter",
                        "No working_path from predecessor and no Output "
                        "Directory override set.",
                    )
                working_path = self.resolve_path(raw_working_path)
            os.makedirs(working_path, exist_ok=True)

            top_n = int(flow_vars["top_n"].get_value() or 3)
            image_size = int(flow_vars["image_size"].get_value() or 300)
            output_filename = flow_vars["output_filename"].get_value() or "compounds.csv"

            bio_path = self.resolve_path(bioactivities_file)
            bioactivities = pd.read_csv(bio_path)
            if "IC50" not in bioactivities.columns and "standard_value" in bioactivities.columns:
                bioactivities = bioactivities.rename(columns={"standard_value": "IC50"})
            log_message(f"Loaded {len(bioactivities)} bioactivities from {bio_path}")
            stream_log(f"Loaded {len(bioactivities)} bioactivities",
                       node_id=self.node_id, progress=10)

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
            stream_log(
                f"Fetching canonical SMILES for {len(ids)} molecules "
                f"(batches of 100 with per-batch retry)",
                node_id=self.node_id, progress=15,
            )

            def _on_batch(rows_so_far: int, batch_idx: int, n_batches: int) -> None:
                pct = 15 + int(70 * batch_idx / max(n_batches, 1))
                stream_log(
                    f"Received SMILES batch {batch_idx}/{n_batches} "
                    f"({rows_so_far} rows so far)",
                    node_id=self.node_id, progress=pct,
                )

            def _on_retry(attempt: int, exc: BaseException, sleep_s: float) -> None:
                msg = (
                    f"ChEMBL transient error on SMILES batch (attempt {attempt}/3); "
                    f"retrying in {sleep_s:.0f}s "
                    f"({type(exc).__name__}: {str(exc)[:120]})"
                )
                log_message(msg)
                stream_log(msg, node_id=self.node_id, progress=20)

            def _on_resume(num_cached: int, num_total: int) -> None:
                msg = (
                    f"Resuming from smiles_cache.csv: {num_cached}/{num_total} "
                    "molecules already fetched; only the rest will be queried."
                )
                log_message(msg)
                stream_log(msg, node_id=self.node_id, progress=15)

            smiles_cache = os.path.join(working_path, "smiles_cache.csv")
            compounds = fetch_compound_smiles(
                ids,
                cache_path=smiles_cache,
                on_batch=_on_batch,
                on_retry=_on_retry,
                on_resume=_on_resume,
            )
            log_message(f"Received SMILES for {len(compounds)} molecules")

            merged = merge_and_pic50(bioactivities, compounds)
            csv_path = os.path.join(working_path, output_filename)
            merged.to_csv(csv_path, index=False)
            log_message(f"Wrote {len(merged)} merged compound rows to {csv_path}")
            stream_log(f"Merged + pIC50 computed for {len(merged)} compounds",
                       node_id=self.node_id, progress=90)

            image_path = ""
            num_drawn = 0
            if len(merged) > 0:
                image_path = os.path.join(working_path, "top_compounds.png")
                stream_log(f"Rendering top-{top_n} compounds",
                           node_id=self.node_id, progress=95)
                num_drawn = draw_top_compounds(merged, top_n, image_size, image_path)
                if num_drawn == 0:
                    image_path = ""
                else:
                    log_message(f"Drew top-{num_drawn} compounds to {image_path}")

            result.files["output"]["compounds"] = self.format_output_path(csv_path)
            if image_path:
                result.files["output"]["top_image"] = self.format_output_path(image_path)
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
            stream_log(result.message, node_id=self.node_id, progress=100)
            return result.to_json()

        except NodeException:
            raise
        except Exception as e:
            log_message(f"Error in ChemblCompoundsMerge: {e}")
            stream_log(f"Compounds merge failed: {e}",
                       node_id=self.node_id, progress=100)
            raise NodeException("chembl compounds merge", str(e))
