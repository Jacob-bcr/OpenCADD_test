"""
chembl_target core (v3) — pure Python logic, no BoCoFlow dependencies.

Field selection is parametrised. TARGET_FIELDS_DEFAULT reproduces v1's set;
TARGET_FIELDS_OPTIONAL are extras exposed in the UI as off-by-default
checkboxes; TARGET_FIELDS_KNOWN is the allowlist used to drop unknown names
typed in the 'Extra fields' textbox. TARGET_FIELDS_REQUIRED is force-enabled
regardless of UI state so downstream code can always find the identifier.
"""

from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

try:
    from .net_utils import retry_transient
except ImportError:
    from net_utils import retry_transient


TARGET_FIELDS_REQUIRED: Tuple[str, ...] = ("target_chembl_id",)

TARGET_FIELDS_DEFAULT: Tuple[str, ...] = (
    "target_chembl_id",
    "organism",
    "pref_name",
    "target_type",
)

TARGET_FIELDS_OPTIONAL: Tuple[str, ...] = (
    "species_group_flag",
    "cross_references",
    "target_components",
    "score",
)

TARGET_FIELDS_KNOWN: Tuple[str, ...] = tuple(
    sorted(set(TARGET_FIELDS_DEFAULT) | set(TARGET_FIELDS_OPTIONAL) | {"tax_id"})
)


@dataclass
class TargetHit:
    chembl_target_id: str
    pref_name: str
    organism: str
    target_type: str


def select_fields(
    checked: Iterable[str],
    extras_raw: str,
    known: Sequence[str] = TARGET_FIELDS_KNOWN,
    required: Sequence[str] = TARGET_FIELDS_REQUIRED,
) -> Tuple[List[str], List[str]]:
    """Merge checkbox selections with the free-text extras, drop unknowns.

    Returns (selected_fields, dropped_unknowns). The caller logs dropped names.
    Required fields are always present in selected_fields even if absent from
    the input.
    """
    known_set = set(known)
    selected: List[str] = []
    seen: set = set()

    for name in list(required) + list(checked):
        name = (name or "").strip()
        if name and name in known_set and name not in seen:
            selected.append(name)
            seen.add(name)

    dropped: List[str] = []
    for raw in (extras_raw or "").replace(";", ",").split(","):
        name = raw.strip()
        if not name:
            continue
        if name not in known_set:
            dropped.append(name)
            continue
        if name not in seen:
            selected.append(name)
            seen.add(name)

    return selected, dropped


def fetch_targets_by_uniprot(
    uniprot_id: str,
    fields: Sequence[str] = TARGET_FIELDS_DEFAULT,
    on_retry: Optional[Callable[[int, BaseException, float], None]] = None,
) -> pd.DataFrame:
    """Query ChEMBL for all targets linked to a UniProt accession.

    The SPORE schema fetch happens inside `chembl_webresource_client.new_client`
    at import time, so we retry the whole import+query sequence. `on_retry` is
    forwarded to the retry helper so callers can log the wait to the UI.
    """
    def _run() -> pd.DataFrame:
        from chembl_webresource_client.new_client import new_client

        api = new_client.target
        records = api.get(target_components__accession=uniprot_id).only(*fields)
        return pd.DataFrame.from_records(records)

    df = retry_transient(_run, on_retry=on_retry)
    if df.empty:
        raise ValueError(f"No ChEMBL targets found for UniProt accession {uniprot_id!r}.")
    return df


def pick_single_protein(df: pd.DataFrame) -> TargetHit:
    """Pick the first SINGLE PROTEIN row, falling back to row 0."""
    if "target_type" in df.columns:
        single = df[df["target_type"].astype(str).str.upper() == "SINGLE PROTEIN"]
        row = single.iloc[0] if not single.empty else df.iloc[0]
    else:
        row = df.iloc[0]
    return TargetHit(
        chembl_target_id=str(row.get("target_chembl_id", "")),
        pref_name=str(row.get("pref_name", "")),
        organism=str(row.get("organism", "")),
        target_type=str(row.get("target_type", "")),
    )


def write_target_csv(df: pd.DataFrame, path: str) -> None:
    df.to_csv(path, index=False)
