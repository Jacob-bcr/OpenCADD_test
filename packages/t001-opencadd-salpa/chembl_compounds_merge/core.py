"""
chembl_compounds_merge core — stable across versions.

Fetch canonical SMILES, merge with bioactivity IC50 rows, compute pIC50,
render top-N grid image via RDKit.
"""

from dataclasses import dataclass
import math
import os
from typing import Callable, Iterable, List, Optional

import pandas as pd

try:
    from .net_utils import retry_transient
except ImportError:
    from net_utils import retry_transient


DEFAULT_SMILES_BATCH_SIZE = 100


@dataclass
class MergeOutputs:
    compounds_csv: str
    image_file: str
    num_compounds: int
    num_top_drawn: int


def _load_smiles_cache(cache_path: Optional[str]) -> pd.DataFrame:
    """Read a prior SMILES cache CSV if it exists; empty frame otherwise."""
    empty = pd.DataFrame(columns=["molecule_chembl_id", "smiles"])
    if not cache_path or not os.path.exists(cache_path):
        return empty
    try:
        df = pd.read_csv(cache_path)
    except Exception:
        return empty
    if "molecule_chembl_id" not in df.columns or "smiles" not in df.columns:
        return empty
    df = df.dropna(subset=["molecule_chembl_id", "smiles"])
    df["molecule_chembl_id"] = df["molecule_chembl_id"].astype(str)
    return df.drop_duplicates(subset=["molecule_chembl_id"], keep="first")


def _append_smiles_cache(cache_path: str, rows: List[dict]) -> None:
    if not rows:
        return
    parent = os.path.dirname(cache_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    write_header = not os.path.exists(cache_path)
    pd.DataFrame(rows).to_csv(cache_path, mode="a", index=False, header=write_header)


def fetch_compound_smiles(
    molecule_ids: Iterable[str],
    batch_size: int = DEFAULT_SMILES_BATCH_SIZE,
    cache_path: Optional[str] = None,
    on_batch: Optional[Callable[[int, int, int], None]] = None,
    on_retry: Optional[Callable[[int, BaseException, float], None]] = None,
    on_resume: Optional[Callable[[int, int], None]] = None,
) -> pd.DataFrame:
    """Fetch canonical SMILES for a list of molecule_chembl_ids in batches.

    The id list is sliced into chunks of `batch_size`; each chunk's query
    runs under `retry_transient`. `on_batch(rows_so_far, batch_index,
    num_batches)` is called after every successful batch (the node emits
    stream_log from it). `on_retry` is forwarded to the retry helper.

    Resumability: when `cache_path` is given, SMILES rows are appended to
    it as each batch succeeds. On a later call with the same cache file,
    molecules already in the cache are skipped and the cached rows are
    merged into the return value — so a ChEMBL outage mid-run no longer
    forces a full re-fetch. `on_resume(num_cached, num_total)` fires once
    before any network work when a non-empty cache is loaded.
    """
    ids: List[str] = [str(i) for i in molecule_ids if i is not None]
    if not ids:
        return pd.DataFrame(columns=["molecule_chembl_id", "smiles"])

    cached = _load_smiles_cache(cache_path)
    cached_ids = set(cached["molecule_chembl_id"].tolist())
    if cached_ids and on_resume is not None:
        try:
            on_resume(len(cached_ids), len(ids))
        except Exception:
            pass

    remaining = [i for i in ids if i not in cached_ids]
    batches = [remaining[i:i + batch_size] for i in range(0, len(remaining), batch_size)]
    new_rows: List[dict] = []

    def _fetch_one_batch(batch: List[str]) -> List[dict]:
        from chembl_webresource_client.new_client import new_client

        api = new_client.molecule
        records = api.filter(molecule_chembl_id__in=batch).only(
            "molecule_chembl_id", "molecule_structures"
        )
        out: List[dict] = []
        for rec in records:
            structures = rec.get("molecule_structures") or {}
            smiles = structures.get("canonical_smiles") if structures else None
            if smiles:
                out.append(
                    {"molecule_chembl_id": rec["molecule_chembl_id"], "smiles": smiles}
                )
        return out

    rows_so_far = len(cached_ids)
    for idx, batch in enumerate(batches, start=1):
        batch_rows = retry_transient(
            lambda b=batch: _fetch_one_batch(b), on_retry=on_retry
        )
        new_rows.extend(batch_rows)
        if cache_path:
            _append_smiles_cache(cache_path, batch_rows)
        rows_so_far += len(batch_rows)
        if on_batch is not None:
            try:
                on_batch(rows_so_far, idx, len(batches))
            except Exception:
                pass

    if cached_ids:
        combined = pd.concat([cached, pd.DataFrame(new_rows)], ignore_index=True)
        return combined.drop_duplicates(subset=["molecule_chembl_id"], keep="first")
    return pd.DataFrame(new_rows, columns=["molecule_chembl_id", "smiles"])


def convert_ic50_to_pic50(ic50_nM: float) -> float:
    value = float(ic50_nM)
    if value <= 0:
        raise ValueError(f"IC50 must be positive to compute pIC50 (got {value}).")
    return 9.0 - math.log10(value)


def merge_and_pic50(bioactivities: pd.DataFrame, compounds: pd.DataFrame) -> pd.DataFrame:
    if bioactivities.empty or compounds.empty:
        return pd.DataFrame(
            columns=["molecule_chembl_id", "IC50", "units", "smiles", "pIC50"]
        )

    bio_cols = ["molecule_chembl_id", "IC50"]
    if "units" in bioactivities.columns:
        bio_cols.append("units")
    merged = pd.merge(
        bioactivities[bio_cols],
        compounds[["molecule_chembl_id", "smiles"]],
        on="molecule_chembl_id",
        how="inner",
    )
    merged["IC50"] = pd.to_numeric(merged["IC50"], errors="coerce")
    merged = merged.dropna(subset=["IC50", "smiles"])
    merged = merged[merged["IC50"] > 0]
    merged["pIC50"] = merged["IC50"].apply(convert_ic50_to_pic50)
    if "units" not in merged.columns:
        merged["units"] = "nM"
    merged = merged[["molecule_chembl_id", "IC50", "units", "smiles", "pIC50"]]
    return merged.sort_values("pIC50", ascending=False).reset_index(drop=True)


def draw_top_compounds(df: pd.DataFrame, top_n: int, image_size: int, out_path: str) -> int:
    from rdkit import Chem
    from rdkit.Chem import Draw

    top = df.head(top_n)
    mols = []
    legends = []
    for row in top.itertuples():
        mol = Chem.MolFromSmiles(row.smiles)
        if mol is None:
            continue
        mols.append(mol)
        legends.append(f"{row.molecule_chembl_id}\npIC50={row.pIC50:.2f}")

    if not mols:
        return 0

    img = Draw.MolsToGridImage(
        mols,
        molsPerRow=min(len(mols), 3),
        subImgSize=(image_size, image_size),
        legends=legends,
        useSVG=False,
    )
    img.save(out_path)
    return len(mols)
